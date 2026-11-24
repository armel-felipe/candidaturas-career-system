#!/usr/bin/env python3
"""Durable worker entrypoint for asynchronous HarnessSupervisor dispatch."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from _bootstrap import bootstrap

ROOT = bootstrap()

from career.utils import read_json, utc_now_iso, write_json
from telegram_harness_adapter import _dispatch_lock, _lease_alive, process_message
from career.services.application_context import canonical_database
from career.services.harness_command_store import HarnessCommandStore


_TERMINAL_WORKER_STATUSES = frozenset({
    "completed", "blocked", "awaiting_input", "awaiting_approval", "ready"
})


def _heartbeat_once(
    dispatch_dir: Path,
    *,
    command_id: str = "",
    worker_id: str = "",
    command_store: HarnessCommandStore | None = None,
) -> bool:
    """Publish worker liveness and renew the authoritative SQLite claim."""
    status_path = dispatch_dir / "status.json"
    try:
        status = read_json(status_path)
    except (OSError, TypeError, ValueError):
        return False
    if not isinstance(status, dict) or status.get("status") in _TERMINAL_WORKER_STATUSES:
        return False
    status["last_progress_at"] = utc_now_iso()
    try:
        status["heartbeat_count"] = int(status.get("heartbeat_count") or 0) + 1
    except (TypeError, ValueError):
        status["heartbeat_count"] = 1
    write_json(status_path, status)
    lease_path = dispatch_dir / "lease.json"
    if lease_path.is_file():
        try:
            lease = read_json(lease_path)
        except (OSError, TypeError, ValueError):
            lease = {}
        if isinstance(lease, dict):
            lease["last_progress_at"] = status["last_progress_at"]
            lease["expires_at"] = (
                datetime.now(timezone.utc) + timedelta(hours=2)
            ).isoformat()
            write_json(lease_path, lease)
    if command_id and worker_id and command_store is not None:
        return command_store.renew(command_id, worker_id=worker_id) is not None
    return True


def _completed_reply(result: dict, final_status: str, original_message: str) -> str | None:
    """Provide a deterministic user reply when a specialist omitted text."""
    if final_status != "completed" or not isinstance(result, dict):
        return None
    nested = result.get("result")
    if not isinstance(nested, dict):
        return None

    # ``process_message`` returns a transport envelope around the supervisor
    # envelope, which in turn may contain the specialist result.  The worker
    # must inspect the innermost execution payload before deciding that a
    # completed task has no user-facing reply.
    for _ in range(4):
        if any(key in nested for key in ("step", "stages", "application_id", "requested_steps")):
            break
        child = nested.get("result")
        if not isinstance(child, dict):
            break
        nested = child

    step = str(nested.get("step") or "").strip()
    if not step:
        stages = nested.get("stages")
        if isinstance(stages, list):
            completed_stages = [
                item
                for item in stages
                if isinstance(item, dict)
                and str(item.get("status") or "") == "completed"
            ]
            if completed_stages:
                step = str(completed_stages[-1].get("step") or "").strip()

    if step == "cv":
        return "O CV foi gerado, validado e entregue."
    if step == "onedrive":
        return "O CV existente foi entregue ao OneDrive."
    if step == "notion-update":
        match = re.search(r"\bregistro\s+(\d+)\b", original_message or "", re.IGNORECASE)
        record = f" {match.group(1)}" if match else ""
        return f"A atualização do registro{record} no Notion foi concluída."

    active_intake = nested.get("active_intake")
    if isinstance(active_intake, dict):
        application_id = str(
            nested.get("application_id") or active_intake.get("application_id") or ""
        ).strip()
        if application_id:
            company = str(active_intake.get("company") or "").strip()
            role = str(active_intake.get("role") or "").strip()
            identity = " | ".join(item for item in (role, company) if item)
            resume_payload = nested.get("resume")
            resume_action = (
                str(resume_payload.get("action") or "").strip()
                if isinstance(resume_payload, dict)
                else ""
            )
            next_action = str(
                nested.get("next_required_step")
                or resume_action
                or "consultar o estado canônico"
            ).strip()
            suffix = f" ({identity})" if identity else ""
            return (
                f"Retomei a candidatura {application_id}{suffix}. "
                f"O próximo passo canônico é `{next_action}`."
            )
    return None


def _execution_scope(worker_root: Path, request: dict, result: dict) -> dict:
    """Merge the durable specialist scope into the pre-LLM dispatch scope."""
    scope = dict(request.get("scope") or {})
    nested = result.get("result") if isinstance(result, dict) else None
    specialist_request = nested.get("request") if isinstance(nested, dict) else None
    request_json = (
        specialist_request.get("request_json")
        if isinstance(specialist_request, dict)
        else None
    )
    if isinstance(request_json, str) and request_json.strip():
        path = Path(request_json)
        if not path.is_absolute():
            path = worker_root / path
        try:
            specialist_payload = read_json(path)
        except (OSError, ValueError):
            specialist_payload = {}
        for key in ("application_id", "run_id", "node_id"):
            if not str(scope.get(key) or "").strip() and specialist_payload.get(key):
                scope[key] = specialist_payload[key]
    return scope


def run_worker(dispatch_dir: Path) -> dict:
    """Run the already-owned worker without holding the dispatch lock.

    The dispatcher serializes worker creation.  Once the worker marks durable
    state as ``running``, duplicate hooks must be able to read that state
    immediately rather than wait for a long specialist execution.
    """
    return _run_worker_locked(dispatch_dir)


def _run_worker_locked(dispatch_dir: Path) -> dict:
    request_path = dispatch_dir / "request.json"
    status_path = dispatch_dir / "status.json"
    result_path = dispatch_dir / "result.json"
    lease_path = dispatch_dir / "lease.json"
    if not request_path.is_file():
        return _blocked(
            dispatch_dir,
            "dispatch_request_missing",
            request_path=str(request_path),
        )
    request = read_json(request_path)
    command_id = str(request.get("command_id") or "").strip()
    command_store = None
    command = None
    if command_id:
        worker_root = dispatch_dir.parent
        for parent in dispatch_dir.parents:
            if parent.name == ".career-state":
                worker_root = parent.parent
                break
        command_store = HarnessCommandStore(canonical_database(root=worker_root))
        command = command_store.claim(
            command_id, worker_id=f"hermes-harness-{os.getpid()}"
        )
        if command is None:
            # Another live worker owns the command.  This is not a canonical
            # block: it is an idempotent duplicate delivery.
            return {
                "status": "awaiting_agent",
                "request_id": request.get("message_id"),
                "message_id": request.get("message_id"),
                "command_id": command_id,
                "next_state": "awaiting_agent",
            }
        if str(command.get("status") or "") in _TERMINAL_WORKER_STATUSES:
            persisted = _command_payload(command)
            return {**persisted, "command_id": command_id}
    if command_id:
        # The command claim above is the concurrency/lease boundary.  The
        # legacy status and PID files are deliberately not consulted: stale
        # mirrors must not be able to block a valid SQLite command.
        status = {"status": "queued"}
        lease = {}
    else:
        if not status_path.is_file():
            return _blocked(dispatch_dir, "dispatch_request_missing")
        status = read_json(status_path)
        if str(status.get("status") or "") in _TERMINAL_WORKER_STATUSES:
            return read_json(result_path) if result_path.is_file() else status
        if str(status.get("status") or "") == "running":
            return _blocked(dispatch_dir, "dispatch_reentrancy")
        if not lease_path.is_file():
            return _blocked(dispatch_dir, "dispatch_lease_missing")
        lease = read_json(lease_path)
        try:
            lease_pid = int(lease.get("pid") or 0)
        except (TypeError, ValueError):
            lease_pid = 0
        if lease_pid != os.getpid():
            return _blocked(
                dispatch_dir,
                "dispatch_lease_owner_mismatch",
                lease_pid=lease_pid,
                worker_pid=os.getpid(),
            )
        if not _lease_alive(lease):
            return _blocked(dispatch_dir, "dispatch_lease_expired")
    lease = {
        **lease,
        "owner": f"harness-worker-{os.getpid()}",
        "pid": os.getpid(),
        "state": "running",
        "claimed_at": utc_now_iso(),
    }
    write_json(lease_path, lease)
    running = {
        "status": "running",
        "request_id": request.get("message_id"),
        "message_id": request.get("message_id"),
        "started_at": utc_now_iso(),
        "decision": request.get("decision") or "block",
        "dispatch_action": request.get("dispatch_action") or "awaiting_agent",
        "next_state": "running",
        "scope": request.get("scope") or {},
    }
    write_json(status_path, running)
    worker_id = f"hermes-harness-{os.getpid()}"
    heartbeat_stop = threading.Event()
    try:
        heartbeat_interval = max(
            1.0, float(os.environ.get("HARNESS_HEARTBEAT_INTERVAL_SECONDS", "15"))
        )
    except (TypeError, ValueError):
        heartbeat_interval = 15.0

    def heartbeat_loop() -> None:
        while not heartbeat_stop.wait(heartbeat_interval):
            if not _heartbeat_once(
                dispatch_dir,
                command_id=command_id,
                worker_id=worker_id,
                command_store=command_store,
            ):
                break

    _heartbeat_once(
        dispatch_dir,
        command_id=command_id,
        worker_id=worker_id,
        command_store=command_store,
    )
    heartbeat_thread = threading.Thread(
        target=heartbeat_loop, name="harness-worker-heartbeat", daemon=True
    )
    heartbeat_thread.start()
    try:
        worker_root = dispatch_dir.parent
        for parent in dispatch_dir.parents:
            if parent.name == ".career-state":
                worker_root = parent.parent
                break
        _load_project_dotenv(worker_root)
        process_kwargs = {
            "message_id": str(request.get("message_id") or ""),
            "execute": True,
            "runtime_context": request.get("runtime_context")
            if isinstance(request.get("runtime_context"), dict)
            else None,
            "root": worker_root,
        }
        if isinstance(request.get("conversation_history"), list):
            process_kwargs["conversation_history"] = request["conversation_history"]
        result = process_message(str(request.get("message") or ""), **process_kwargs)
        payload = (
            result.get("result")
            if isinstance(result, dict) and isinstance(result.get("result"), dict)
            else {}
        )
        reported_status = payload.get("status") or (
            result.get("status") if isinstance(result, dict) else None
        )
        if not isinstance(reported_status, str) or not reported_status.strip():
            return _blocked(
                dispatch_dir,
                "dispatch_worker_invalid_status",
                observed_status=reported_status,
            )
        final_status = reported_status.strip()
        if final_status == "awaiting_agent" or final_status not in _TERMINAL_WORKER_STATUSES:
            return _blocked(
                dispatch_dir,
                "dispatch_worker_invalid_status",
                observed_status=final_status,
            )
        reply_text = result.get("reply_text") if isinstance(result, dict) else None
        if final_status == "ready" and not reply_text:
            nested = result.get("result") if isinstance(result, dict) else {}
            serial = nested.get("serial_stage") if isinstance(nested, dict) else {}
            next_stage = str(serial.get("next_stage") or "próxima etapa") if isinstance(serial, dict) else "próxima etapa"
            reply_text = f"A etapa atual foi concluída. O fluxo está pronto para {next_stage}."
        if final_status == "awaiting_approval" and not reply_text:
            reply_text = (
                "A atualização do Notion foi preparada e está aguardando a "
                "confirmação de escrita."
            )
        if not isinstance(reply_text, str) or not reply_text.strip():
            nested_result = result.get("result") if isinstance(result, dict) else None
            if isinstance(nested_result, dict):
                for key in ("reply_text", "display_text"):
                    nested_reply = nested_result.get(key)
                    if isinstance(nested_reply, str) and nested_reply.strip():
                        reply_text = nested_reply
                        break
        if not isinstance(reply_text, str) or not reply_text.strip():
            reply_text = _completed_reply(
                result,
                final_status,
                str(request.get("message") or ""),
            )
        if not isinstance(reply_text, str) or not reply_text.strip():
            return _blocked(
                dispatch_dir,
                "dispatch_worker_missing_reply",
                deliver_reply=True,
                error="a execução terminou sem texto de resposta ao usuário",
                observed_status=final_status,
            )
        delivery = {"status": "not_required"}
        if isinstance(reply_text, str) and reply_text.strip():
            try:
                delivery = _deliver_reply(reply_text.strip())
            except Exception as exc:
                delivery = {
                    "status": "failed",
                    "error": f"{type(exc).__name__}: {exc}"[:500],
                }
        persisted = {
            "status": final_status,
            "request_id": request.get("message_id"),
            "message_id": request.get("message_id"),
            "completed_at": utc_now_iso(),
            "result": result,
            "decision": request.get("decision") or "block",
            "dispatch_action": request.get("dispatch_action") or "awaiting_agent",
            "next_state": final_status,
            "scope": _execution_scope(worker_root, request, result),
            "reply_text": reply_text.strip() if isinstance(reply_text, str) and reply_text.strip() else None,
            "delivery": delivery,
            "command_id": command_id or None,
        }
        if command_store is not None:
            command_store.finish(
                command_id,
                status=final_status,
                result=persisted,
                reply_text=persisted.get("reply_text"),
            )
        write_json(result_path, persisted)
        write_json(status_path, {key: value for key, value in persisted.items() if key != "result"})
        lease_path.unlink(missing_ok=True)
        return persisted
    except SystemExit as exc:
        return _blocked(
            dispatch_dir,
            "dispatch_worker_failed",
            deliver_reply=True,
            error_type=type(exc).__name__,
            error=str(exc)[:500] or f"worker exited with code {exc.code!r}",
        )
    except Exception as exc:
        return _blocked(
            dispatch_dir,
            "dispatch_worker_failed",
            deliver_reply=True,
            error_type=type(exc).__name__,
            error=f"{type(exc).__name__}: {exc}"[:500],
        )
    finally:
        heartbeat_stop.set()
        heartbeat_thread.join(timeout=2)


def _command_payload(command: dict) -> dict:
    raw = command.get("result_json")
    if isinstance(raw, str) and raw.strip():
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass
    return {
        "status": command.get("status"),
        "reply_text": command.get("reply_text"),
        "blocker_reason": command.get("blocker_reason"),
    }


def _deliver_reply(reply_text: str) -> dict:
    """Send a completed harness reply through the current Hermes profile."""
    if not reply_text or not reply_text.strip():
        return {"status": "not_required"}
    hermes_bin = Path(sys.executable).with_name("hermes")
    if hermes_bin.is_file():
        command = [str(hermes_bin)]
    else:
        hermes_on_path = shutil.which("hermes")
        command = [hermes_on_path] if hermes_on_path else [sys.executable, "-m", "hermes_cli.main"]
    command.extend(["send", "--to", "telegram", "--file", "-", "--quiet"])
    delivery_env = dict(os.environ)
    profile_name = str(delivery_env.get("CAREER_HERMES_PROFILE_NAME") or "").strip()
    hermes_home = Path(delivery_env.get("HERMES_HOME") or Path.home() / ".hermes")
    if profile_name and not (hermes_home.parent.name == "profiles" and hermes_home.name == profile_name):
        delivery_env["HERMES_HOME"] = str(hermes_home / "profiles" / profile_name)
    completed = subprocess.run(
        command,
        input=reply_text,
        text=True,
        capture_output=True,
        timeout=60,
        check=False,
        env=delivery_env,
    )
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "unknown delivery error").strip()
        raise RuntimeError(f"Hermes Telegram delivery failed: {detail[:400]}")
    return {"status": "sent"}


def _load_project_dotenv(root: Path) -> None:
    """Load project credentials when the worker cwd is outside the workspace."""
    env_path = root / ".env"
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if key.startswith("export "):
            key = key[7:].strip()
        if key and key not in os.environ:
            os.environ[key] = value.strip().strip('"').strip("'")


def _blocked(dispatch_dir: Path, reason: str, *, deliver_reply: bool = False, **extra) -> dict:
    request = {}
    try:
        request = read_json(dispatch_dir / "request.json")
    except Exception:
        pass
    payload = {
        "status": "blocked",
        "request_id": request.get("message_id") or dispatch_dir.name,
        "message_id": request.get("message_id") or dispatch_dir.name,
        "blocker_reason": reason,
        "completed_at": utc_now_iso(),
        "decision": request.get("decision") or "block",
        "dispatch_action": request.get("dispatch_action") or "awaiting_agent",
        "next_state": "blocked",
        "scope": request.get("scope") or {},
        **extra,
    }
    if deliver_reply:
        error = str(payload.get("error") or "erro não especificado").strip()
        reply_text = (
            "Não foi possível concluir o processamento desta mensagem. "
            f"O worker foi bloqueado ({reason}): {error}"
        )
        payload["reply_text"] = reply_text
        try:
            payload["delivery"] = _deliver_reply(reply_text)
        except Exception as exc:
            payload["delivery"] = {
                "status": "failed",
                "error": f"{type(exc).__name__}: {exc}"[:500],
            }
    command_id = str(request.get("command_id") or "").strip()
    if command_id:
        worker_root = dispatch_dir.parent
        for parent in dispatch_dir.parents:
            if parent.name == ".career-state":
                worker_root = parent.parent
                break
        try:
            HarnessCommandStore(canonical_database(root=worker_root)).finish(
                command_id,
                status="blocked",
                result=payload,
                reply_text=payload.get("reply_text"),
            )
        except Exception as exc:
            # Preserve the original operational error.  A database failure is
            # reported in the file mirror for diagnostics, but is never
            # allowed to replace the worker's concrete blocker reason.
            payload["command_persistence_error"] = f"{type(exc).__name__}: {exc}"[:500]
    write_json(dispatch_dir / "result.json", payload)
    write_json(dispatch_dir / "status.json", payload)
    (dispatch_dir / "lease.json").unlink(missing_ok=True)
    return payload


if __name__ == "__main__":  # pragma: no cover
    parser = argparse.ArgumentParser()
    parser.add_argument("--dispatch-dir", required=True)
    args = parser.parse_args()
    result = run_worker(Path(args.dispatch_dir))
    raise SystemExit(0 if result.get("status") in {"completed", "awaiting_input", "awaiting_agent"} else 1)
