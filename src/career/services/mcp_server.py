"""MCP facade over the canonical career CLI.

The server is deliberately dependency-free: JSON-RPC 2.0 over the MCP
streamable-HTTP transport implemented with the standard library. Every
capability runs through ``scripts/career_cli.py`` in a subprocess, so this
module can never bypass workflow gates, the SQLite authority or the harness
approval flow. No shell is used: arguments are passed as an argv list.

Run it with::

    ./scripts/python.sh scripts/career_cli.py mcp serve --port 8765
"""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import json
import os
import queue
import re
import subprocess
import sys
import threading
import time
import uuid
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlsplit

from career.paths import CAREER_STATE, OUTPUTS, ROOT

SERVER_NAME = "career-mcp"
SERVER_VERSION = "0.1.0"
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8765
DEFAULT_MAX_PARALLEL = 1
DEFAULT_JOB_TIMEOUT = 3600
DEFAULT_WAIT_SECONDS = 60
MAX_BODY_BYTES = 1_000_000
SUPPORTED_PROTOCOLS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
LATEST_PROTOCOL = SUPPORTED_PROTOCOLS[0]

APPLICATION_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{2,119}$")
SENSITIVE_MARKERS = (".env", "credential", "token", "secret")

INSTRUCTIONS = (
    "Fachada do sistema de candidaturas. Use career_request para qualquer "
    "pedido em linguagem natural (analisar vaga, gerar CV, status, Notion, "
    "email). Extração, análise e geração podem passar de um minuto: use "
    "wait_seconds=180; se voltar um job_id, acompanhe com career_job_status. "
    "Vagas salvas do LinkedIn usam career_saved_jobs; career_status lista o "
    "tracker interno de candidaturas ja processadas, nao as vagas salvas. "
    "career_route apenas classifica, sem executar. Toda execução passa pelo "
    "harness canônico; aprovações humanas continuam obrigatórias."
)


class ToolError(RuntimeError):
    """A tool failed in a way the model should see as tool output."""


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, default=str) + "\n",
        encoding="utf-8",
    )
    os.replace(tmp, path)


def compact(
    value: Any,
    *,
    depth: int = 5,
    max_items: int = 15,
    max_string: int = 1200,
) -> Any:
    """Shrink a harness payload before it reaches the model context."""
    if depth <= 0:
        return "..."
    if isinstance(value, str):
        if len(value) <= max_string:
            return value
        return value[:max_string] + f"... [{len(value)} chars]"
    if isinstance(value, dict):
        return {
            str(key): compact(item, depth=depth - 1, max_items=max_items, max_string=max_string)
            for key, item in list(value.items())[:max_items]
        }
    if isinstance(value, (list, tuple)):
        return [
            compact(item, depth=depth - 1, max_items=max_items, max_string=max_string)
            for item in list(value)[:max_items]
        ]
    return value


def _tail(path: Path, limit: int) -> str:
    if limit <= 0 or not path.exists():
        return ""
    try:
        data = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    return data[-limit:]


def cli_command(*args: str) -> list[str]:
    return [sys.executable, str(ROOT / "scripts" / "career_cli.py"), *args]


def _run_cli(args: list[str], *, timeout: float) -> dict[str, Any]:
    try:
        completed = subprocess.run(
            cli_command(*args),
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=timeout,
            env={**os.environ, "PYTHONUNBUFFERED": "1"},
        )
    except subprocess.TimeoutExpired as exc:
        raise ToolError(f"comando canônico excedeu {timeout:.0f}s: {' '.join(args[:3])}") from exc
    except OSError as exc:
        raise ToolError(f"não foi possível executar o CLI canônico: {exc}") from exc

    stdout = completed.stdout.strip()
    payload: Any = None
    if stdout:
        try:
            payload = json.loads(stdout)
        except json.JSONDecodeError:
            payload = {"raw_stdout": stdout[-2000:]}
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "").strip().splitlines()
        reason = detail[-1][:400] if detail else f"exit_code={completed.returncode}"
        result = {
            "error": "canonical_command_failed",
            "reason": reason,
            "exit_code": completed.returncode,
        }
        if payload is not None:
            result["payload"] = payload
        raise ToolError(json.dumps(compact(result), ensure_ascii=False))
    if payload is None:
        raise ToolError("comando canônico não retornou JSON")
    return payload


def run_harness_route(message: str) -> dict[str, Any]:
    return _run_cli(["harness", "route", "--message", message, "--channel", "mcp"], timeout=60)


def run_harness_handle(message: str) -> dict[str, Any]:
    return _run_cli(["harness", "handle", "--message", message, "--channel", "mcp"], timeout=3600)


class JobManager:
    """Serialized background execution of ``harness handle`` jobs."""

    def __init__(
        self,
        *,
        root: Path = ROOT,
        max_parallel: int = DEFAULT_MAX_PARALLEL,
        timeout: float = DEFAULT_JOB_TIMEOUT,
        runner: Callable[[str], dict[str, Any]] | None = None,
    ) -> None:
        self.root = Path(root)
        self.jobs_dir = self.root / CAREER_STATE.name / "mcp" / "jobs"
        self.jobs_dir.mkdir(parents=True, exist_ok=True)
        self.timeout = float(timeout)
        self.runner = runner or run_harness_handle
        self._queue: queue.Queue[str] = queue.Queue()
        self._jobs: dict[str, dict[str, Any]] = {}
        self._events: dict[str, threading.Event] = {}
        self._lock = threading.Lock()
        for index in range(max(1, int(max_parallel))):
            worker = threading.Thread(
                target=self._worker,
                name=f"career-mcp-job-{index}",
                daemon=True,
            )
            worker.start()

    # -- persistence -------------------------------------------------
    def _path(self, job_id: str) -> Path:
        return self.jobs_dir / job_id / "job.json"

    def _persist(self, job: dict[str, Any]) -> None:
        _atomic_write_json(self._path(job["job_id"]), job)

    # -- public API --------------------------------------------------
    def start(self, message: str) -> dict[str, Any]:
        job_id = f"job_{uuid.uuid4().hex[:12]}"
        job = {
            "kind": "career_mcp_job",
            "job_id": job_id,
            "message": message,
            "status": "queued",
            "channel": "mcp",
            "created_at": _utc_now(),
            "started_at": None,
            "finished_at": None,
            "exit_code": None,
            "error": None,
            "result": None,
        }
        with self._lock:
            self._jobs[job_id] = job
            self._events[job_id] = threading.Event()
        self._persist(job)
        self._queue.put(job_id)
        return dict(job)

    def get(self, job_id: str) -> dict[str, Any]:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is not None:
                return dict(job)
        path = self._path(job_id)
        if not path.exists():
            raise ToolError(f"job desconhecido: {job_id}")
        return json.loads(path.read_text(encoding="utf-8"))

    def wait(self, job_id: str, seconds: float) -> dict[str, Any]:
        event = self._events.get(job_id)
        if event is not None:
            event.wait(max(0.0, float(seconds)))
        return self.get(job_id)

    def tail(self, job_id: str, limit: int) -> str:
        job_dir = self.jobs_dir / job_id
        return _tail(job_dir / "stderr.log", limit)

    # -- worker ------------------------------------------------------
    def _worker(self) -> None:
        while True:
            job_id = self._queue.get()
            try:
                self._execute(job_id)
            finally:
                self._queue.task_done()

    def _execute(self, job_id: str) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
        if job is None:
            return
        job_dir = self.jobs_dir / job_id
        job_dir.mkdir(parents=True, exist_ok=True)
        job["status"] = "running"
        job["started_at"] = _utc_now()
        self._persist(job)

        started = time.monotonic()
        try:
            result = self.runner(job["message"])
        except ToolError as exc:
            job["status"] = "failed"
            job["error"] = str(exc)[:2000]
        except Exception as exc:  # noqa: BLE001 - job boundary must never kill the worker
            job["status"] = "failed"
            job["error"] = f"{type(exc).__name__}: {exc}"[:2000]
        else:
            job["status"] = "completed"
            job["result"] = compact(result, depth=12, max_items=30, max_string=2000)
        job["finished_at"] = _utc_now()
        job["elapsed_seconds"] = round(time.monotonic() - started, 2)
        self._persist(job)
        with self._lock:
            event = self._events.get(job_id)
        if event is not None:
            event.set()


# ---------------------------------------------------------------------------
# Project reads
# ---------------------------------------------------------------------------


def _application_dir(application_id: str) -> Path:
    value = str(application_id or "").strip()
    if not APPLICATION_ID_RE.match(value):
        raise ToolError("application_id inválido")
    directory = CAREER_STATE / "applications_v2" / value
    if not directory.is_dir():
        raise ToolError(f"candidatura não encontrada: {value}")
    return directory


def _safe_read_target(application_id: str, name: str) -> Path:
    raw = str(name or "").strip()
    if not raw:
        raise ToolError("name é obrigatório para ler um artefato")
    if any(marker in raw.lower() for marker in SENSITIVE_MARKERS):
        raise ToolError("arquivo bloqueado pela política de artefatos")
    relative = Path(raw)
    if relative.is_absolute() or ".." in relative.parts:
        raise ToolError("caminho de artefato inválido")
    if relative.parts[0] == OUTPUTS.name:
        candidates = [(OUTPUTS, Path(*relative.parts[1:]))]
    else:
        app_dir = _application_dir(application_id)
        candidates = [(app_dir, relative), (OUTPUTS, relative)]
    for base, subpath in candidates:
        candidate = (base / subpath).resolve()
        root = base.resolve()
        if root not in candidate.parents and candidate != root:
            raise ToolError("caminho de artefato fora da candidatura")
        if candidate.is_file():
            return candidate
    raise ToolError(f"artefato não encontrado: {raw}")


def _as_int(value: Any, default: int, *, minimum: int, maximum: int) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        parsed = default
    return max(minimum, min(parsed, maximum))


def _artifact_row(path: Path, base: Path) -> dict[str, Any]:
    stat = path.stat()
    return {
        "name": path.relative_to(base).as_posix(),
        "bytes": stat.st_size,
        "modified_at": datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat(),
    }


def list_artifacts(application_id: str) -> list[dict[str, Any]]:
    directory = _application_dir(application_id)
    rows: list[dict[str, Any]] = []
    for path in sorted(directory.iterdir()):
        if path.is_file() and not any(m in path.name.lower() for m in SENSITIVE_MARKERS):
            rows.append(_artifact_row(path, directory))
    derived = directory / "derived"
    if derived.is_dir():
        for path in sorted(derived.glob("*.json")):
            rows.append(_artifact_row(path, directory))
    identity_path = directory / "identity.json"
    if identity_path.exists():
        try:
            identity = json.loads(identity_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            identity = {}
        tokens = [
            str(identity.get("company") or "").lower(),
            str(identity.get("role") or "").lower(),
        ]
        if any(tokens) and OUTPUTS.is_dir():
            for path in sorted(OUTPUTS.glob("*")):
                if not path.is_file():
                    continue
                name = path.name.lower()
                if any(token and token.split()[0] in name for token in tokens[:1]):
                    rows.append(_artifact_row(path, OUTPUTS))
    return rows[:40]


def read_artifact(application_id: str, name: str, max_chars: int) -> dict[str, Any]:
    path = _safe_read_target(application_id, name)
    data = path.read_bytes()
    payload: dict[str, Any] = {
        "path": str(path),
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
    }
    suffix = path.suffix.lower()
    if suffix in {".md", ".json", ".txt", ".yaml", ".yml"}:
        text = data.decode("utf-8", errors="replace")
        payload["truncated"] = len(text) > max_chars
        payload["content"] = text[:max_chars]
    else:
        payload["content"] = None
        payload["note"] = "binário: use o path para abrir/entregar"
    return payload


def application_status(application_id: str | None, query: str | None, limit: int) -> dict[str, Any]:
    if application_id:
        directory = _application_dir(application_id)
        state: dict[str, Any] = {}
        state_path = directory / "state.json"
        if state_path.exists():
            try:
                state = json.loads(state_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                state = {}
        return {
            "application_id": application_id,
            "stage": state.get("stage"),
            "stage_status": state.get("stage_status"),
            "updated_at": state.get("updated_at"),
            "last_execution": compact(state.get("last_execution"), depth=3, max_items=8),
            "artifacts": [row["name"] for row in list_artifacts(application_id)][:25],
        }

    payload = _run_cli(["applications", "list-active"], timeout=90)
    rows = payload.get("applications") if isinstance(payload, dict) else []
    rows = rows if isinstance(rows, list) else []
    needle = str(query or "").strip().casefold()
    if needle:
        rows = [
            row
            for row in rows
            if needle in str(row.get("company") or "").casefold()
            or needle in str(row.get("role") or "").casefold()
            or needle in str(row.get("application_id") or "").casefold()
        ]
    limited = [
        {
            "application_id": row.get("application_id"),
            "company": row.get("company"),
            "role": row.get("role"),
            "updated_at": row.get("updated_at"),
        }
        for row in rows[: max(1, min(int(limit or 10), 50))]
    ]
    return {"count": len(rows), "applications": limited}


# ---------------------------------------------------------------------------
# MCP tool registry
# ---------------------------------------------------------------------------

TOOLS: list[dict[str, Any]] = [
    {
        "name": "career_request",
        "description": (
            "Executa um pedido do projeto em linguagem natural pelo harness canônico "
            "(analisar vaga, gerar CV, status, Notion). Retorna o resultado se terminar "
            "dentro de wait_seconds; caso contrário devolve job_id para career_job_status."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "message": {"type": "string", "description": "Pedido em linguagem natural."},
                "wait_seconds": {
                    "type": "integer",
                    "minimum": 0,
                    "maximum": 300,
                    "description": "Tempo máximo de espera síncrona (padrão 20).",
                },
            },
            "required": ["message"],
        },
    },
    {
        "name": "career_route",
        "description": "Classifica um pedido sem executar nada (intenção, confiança e próximo passo).",
        "inputSchema": {
            "type": "object",
            "properties": {"message": {"type": "string"}},
            "required": ["message"],
        },
    },
    {
        "name": "career_job_status",
        "description": "Consulta um job de career_request: estado, resultado compacto e tail do log.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "job_id": {"type": "string"},
                "tail_chars": {"type": "integer", "minimum": 0, "maximum": 8000},
            },
            "required": ["job_id"],
        },
    },
    {
        "name": "career_saved_jobs",
        "description": (
            "Lista as vagas salvas no LinkedIn (Jobs Tracker), atualizando a extração "
            "autenticada. Use esta tool para 'vagas salvas', 'minhas vagas', 'saved jobs'. "
            "Não confundir com career_status, que lista o tracker interno."
        ),
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "career_status",
        "description": (
            "Lista o tracker interno de candidaturas já processadas (não as vagas "
            "salvas do LinkedIn) ou detalha uma candidatura por application_id, "
            "incluindo stage e artefatos disponíveis."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "application_id": {"type": "string"},
                "query": {"type": "string", "description": "Filtro por empresa, cargo ou id."},
                "limit": {"type": "integer", "minimum": 1, "maximum": 50},
            },
        },
    },
    {
        "name": "career_read_artifact",
        "description": (
            "Lista ou lê um artefato da candidatura (fit_map.json, job_description.md, "
            "cv_content.json, derived/*.json) ou um arquivo de outputs/. Binários retornam "
            "apenas metadados e o path."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "application_id": {"type": "string"},
                "name": {
                    "type": "string",
                    "description": "Nome relativo. Omitido lista os artefatos disponíveis.",
                },
                "max_chars": {"type": "integer", "minimum": 0, "maximum": 12000},
            },
            "required": ["application_id"],
        },
    },
]


class McpContext:
    """Tool dispatch shared by every HTTP request."""

    def __init__(self, *, manager: JobManager, token: str | None = None) -> None:
        self.manager = manager
        self.token = (token or "").strip() or None

    def tool_result(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if name == "career_request":
            message = str(arguments.get("message") or "").strip()
            if not message:
                raise ToolError("message é obrigatório")
            wait_seconds = _as_int(
                arguments.get("wait_seconds", DEFAULT_WAIT_SECONDS),
                DEFAULT_WAIT_SECONDS,
                minimum=0,
                maximum=300,
            )
            job = self.manager.start(message[:8000])
            job = self.manager.wait(job["job_id"], float(wait_seconds))
            if job.get("status") in {"queued", "running"}:
                return {
                    "status": "running",
                    "job_id": job["job_id"],
                    "message": "execução em andamento; consulte career_job_status",
                }
            return compact(job, depth=12, max_items=30, max_string=2000)
        if name == "career_route":
            message = str(arguments.get("message") or "").strip()
            if not message:
                raise ToolError("message é obrigatório")
            decision = run_harness_route(message[:8000])
            return compact(decision, depth=4, max_items=12, max_string=600)
        if name == "career_job_status":
            job_id = str(arguments.get("job_id") or "").strip()
            if not job_id:
                raise ToolError("job_id é obrigatório")
            if not re.fullmatch(r"job_[A-Za-z0-9]{6,64}", job_id):
                raise ToolError("job_id inválido")
            job = self.manager.get(job_id)
            payload = compact(job, depth=12, max_items=30, max_string=2000)
            payload["log_tail"] = self.manager.tail(
                job_id, _as_int(arguments.get("tail_chars", 1200), 1200, minimum=0, maximum=8000)
            )
            return payload
        if name == "career_saved_jobs":
            job = self.manager.start("lista minhas vagas salvas no linkedin")
            job = self.manager.wait(job["job_id"], DEFAULT_WAIT_SECONDS)
            if job.get("status") in {"queued", "running"}:
                return {
                    "status": "running",
                    "job_id": job["job_id"],
                    "message": "extração em andamento; consulte career_job_status",
                }
            return compact(job, depth=12, max_items=30, max_string=2000)
        if name == "career_status":
            return application_status(
                str(arguments.get("application_id") or "").strip() or None,
                str(arguments.get("query") or "").strip() or None,
                _as_int(arguments.get("limit", 10), 10, minimum=1, maximum=50),
            )
        if name == "career_read_artifact":
            application_id = str(arguments.get("application_id") or "").strip()
            if not application_id:
                raise ToolError("application_id é obrigatório")
            name_arg = str(arguments.get("name") or "").strip()
            if not name_arg:
                return {
                    "application_id": application_id,
                    "artifacts": list_artifacts(application_id),
                }
            return read_artifact(
                application_id,
                name_arg,
                _as_int(arguments.get("max_chars", 3000), 3000, minimum=0, maximum=12000),
            )
        raise ToolError(f"tool desconhecida: {name}")


# ---------------------------------------------------------------------------
# HTTP transport
# ---------------------------------------------------------------------------


def _is_local_host(host: str) -> bool:
    value = (host or "").strip().strip("[]").lower()
    if not value:
        return False
    if value in {"localhost"} or value.endswith(".local") or value.endswith(".ts.net"):
        return True
    try:
        address = ipaddress.ip_address(value)
    except ValueError:
        return False
    if address.is_loopback or address.is_private:
        return True
    return address in ipaddress.ip_network("100.64.0.0/10")


def _allowed_origin(origin: str) -> bool:
    extra = os.environ.get("CAREER_MCP_ALLOWED_ORIGINS", "")
    allowed = {item.strip() for item in extra.split(",") if item.strip()}
    if origin in allowed:
        return True
    try:
        parts = urlsplit(origin)
    except ValueError:
        return False
    # The WebUI may be served from a LAN or Tailscale address, so the origin
    # check accepts private networks; public internet origins stay blocked.
    return parts.scheme in {"http", "https"} and _is_local_host(parts.hostname or "")


class McpHandler(BaseHTTPRequestHandler):
    server_version = f"{SERVER_NAME}/{SERVER_VERSION}"
    protocol_version = "HTTP/1.1"

    # -- helpers -----------------------------------------------------
    def _cors(self) -> None:
        origin = self.headers.get("Origin")
        if origin and _allowed_origin(origin):
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
        elif not origin:
            self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "content-type, authorization, mcp-session-id, mcp-protocol-version, last-event-id")
        self.send_header("Access-Control-Allow-Methods", "POST, GET, OPTIONS")
        self.send_header("Access-Control-Expose-Headers", "mcp-session-id, mcp-protocol-version")

    def _send_json(self, status: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self._cors()
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _send_empty(self, status: int) -> None:
        self.send_response(status)
        self.send_header("Content-Length", "0")
        self._cors()
        self.end_headers()

    def log_message(self, fmt: str, *args: Any) -> None:  # noqa: A003 - stdlib signature
        sys.stderr.write(f"[{SERVER_NAME}] {self.address_string()} {fmt % args}\n")

    @property
    def context(self) -> McpContext:
        return self.server.context  # type: ignore[attr-defined]

    def _authorized(self) -> bool:
        token = self.context.token
        if not token:
            return True
        header = self.headers.get("Authorization", "")
        if not header.startswith("Bearer "):
            return False
        return hmac.compare_digest(header[len("Bearer "):].strip(), token)

    def _origin_ok(self) -> bool:
        origin = self.headers.get("Origin")
        return not origin or _allowed_origin(origin)

    # -- verbs -------------------------------------------------------
    def do_OPTIONS(self) -> None:  # noqa: N802 - stdlib hook
        self._send_empty(204)

    def do_GET(self) -> None:  # noqa: N802 - stdlib hook
        if urlsplit(self.path).path.rstrip("/") in {"", "/health"}:
            self._send_json(200, {"status": "ok", "server": SERVER_NAME, "version": SERVER_VERSION})
            return
        self.send_response(405)
        self.send_header("Allow", "POST, OPTIONS")
        self.send_header("Content-Length", "0")
        self._cors()
        self.end_headers()

    def do_POST(self) -> None:  # noqa: N802 - stdlib hook
        if not self._origin_ok():
            self._send_json(403, {"error": "origin_not_allowed"})
            return
        if not self._authorized():
            self._send_json(401, {"error": "unauthorized"})
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            self._send_json(400, {"error": "invalid_content_length"})
            return
        if length <= 0 or length > MAX_BODY_BYTES:
            self._send_json(413 if length > MAX_BODY_BYTES else 400, {"error": "invalid_body"})
            return
        raw = self.rfile.read(length)
        try:
            request = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._send_json(400, {"error": "invalid_json"})
            return
        if not isinstance(request, dict):
            self._send_json(400, {"error": "invalid_request"})
            return

        request_id = request.get("id")
        method = str(request.get("method") or "")
        params = request.get("params") if isinstance(request.get("params"), dict) else {}

        if request_id is None:
            # JSON-RPC notification (notifications/initialized, cancelled...).
            self._send_empty(202)
            return

        try:
            result = self._dispatch(method, params)
        except _MethodNotFound:
            self._send_json(200, {
                "jsonrpc": "2.0",
                "id": request_id,
                "error": {"code": -32601, "message": f"method not found: {method}"},
            })
            return
        except ToolError as exc:
            self._send_json(200, self._result(request_id, {
                "content": [{"type": "text", "text": str(exc)}],
                "isError": True,
            }))
            return
        except Exception as exc:  # noqa: BLE001 - protocol boundary
            self._send_json(200, {
                "jsonrpc": "2.0",
                "id": request_id,
                "error": {"code": -32603, "message": f"{type(exc).__name__}: {exc}"[:400]},
            })
            return
        self._send_json(200, self._result(request_id, result))

    # -- JSON-RPC ----------------------------------------------------
    @staticmethod
    def _result(request_id: Any, result: dict[str, Any]) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": request_id, "result": result}

    def _dispatch(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        if method == "initialize":
            requested = str(params.get("protocolVersion") or "")
            version = requested if requested in SUPPORTED_PROTOCOLS else LATEST_PROTOCOL
            return {
                "protocolVersion": version,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
                "instructions": INSTRUCTIONS,
            }
        if method == "ping":
            return {}
        if method == "tools/list":
            return {"tools": TOOLS}
        if method == "tools/call":
            name = str(params.get("name") or "")
            arguments = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}
            payload = self.context.tool_result(name, arguments)
            return {
                "content": [
                    {"type": "text", "text": json.dumps(payload, ensure_ascii=False, default=str)}
                ],
                "structuredContent": payload,
                "isError": False,
            }
        raise _MethodNotFound(method)


class _MethodNotFound(Exception):
    pass


def build_server(
    host: str = DEFAULT_HOST,
    port: int = DEFAULT_PORT,
    *,
    token: str | None = None,
    manager: JobManager | None = None,
    max_parallel: int = DEFAULT_MAX_PARALLEL,
) -> ThreadingHTTPServer:
    server = ThreadingHTTPServer((host, int(port)), McpHandler)
    server.daemon_threads = True
    server.context = McpContext(  # type: ignore[attr-defined]
        manager=manager or JobManager(max_parallel=max_parallel),
        token=token,
    )
    return server


def serve(
    host: str | None = None,
    port: int | None = None,
    *,
    token: str | None = None,
    max_parallel: int | None = None,
) -> int:
    resolved_host = (host or os.environ.get("CAREER_MCP_HOST") or DEFAULT_HOST).strip()
    resolved_port = int(port or os.environ.get("CAREER_MCP_PORT") or DEFAULT_PORT)
    resolved_token = token if token is not None else os.environ.get("CAREER_MCP_TOKEN")
    resolved_parallel = int(
        max_parallel or os.environ.get("CAREER_MCP_MAX_PARALLEL") or DEFAULT_MAX_PARALLEL
    )
    server = build_server(
        resolved_host,
        resolved_port,
        token=resolved_token,
        max_parallel=resolved_parallel,
    )
    bound_host, bound_port = server.server_address[:2]
    sys.stderr.write(
        f"[{SERVER_NAME}] listening on http://{bound_host}:{bound_port}/mcp "
        f"(auth={'bearer' if resolved_token else 'none'}, jobs={resolved_parallel})\n"
    )
    sys.stderr.flush()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.shutdown()
        server.server_close()
    return 0
