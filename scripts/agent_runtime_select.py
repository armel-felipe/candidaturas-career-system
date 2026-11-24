#!/usr/bin/env python3
"""Select one Telegram gateway runtime for the candidaturas project."""

from __future__ import annotations

import fcntl
import base64
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


PROJECT = Path("/opt/agent-projects/candidaturas")
HERMES_SERVICE = "candidaturas-hermes-bot.service"
OPENCODE_SERVICE = "candidaturas-opencode-telegram.service"
LEGACY_CONNECTOR_SERVICE = "opencode-telegram-connector.service"
HERMES_CONTAINER = "hermes-vagas-bot-01"
OPENCODE_BOT_HEALTH_URL = "http://127.0.0.1:3100/health"
OPENCODE_API_URL = "http://127.0.0.1:49374"
OPENCODE_SERVICE_JSON = Path("/root/.config/opencode/service.json")
DATABASE = PROJECT / "control-plane" / "career.db"
STATE_DIR = Path("/var/lib/candidaturas-runtime")
MODE_FILE = STATE_DIR / "mode"
STARTED_FILE = STATE_DIR / "started_at"
LOCK_FILE = Path("/run/lock/candidaturas-runtime.lock")


class RuntimeErrorSafe(RuntimeError):
    pass


def _command(args: list[str], *, check: bool = True, timeout: float = 30) -> subprocess.CompletedProcess[str]:
    try:
        result = subprocess.run(args, text=True, capture_output=True, timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RuntimeErrorSafe(f"command_failed:{args[0]}") from exc
    if check and result.returncode:
        raise RuntimeErrorSafe(f"command_failed:{args[0]}:exit={result.returncode}")
    return result


def _unit_active(unit: str) -> bool:
    result = _command(["systemctl", "show", "--property=ActiveState", "--value", unit], check=False)
    state = result.stdout.strip()
    if result.returncode or state not in {"active", "inactive"}:
        raise RuntimeErrorSafe(f"systemd_state_unknown:{unit}")
    return state == "active"


def _hermes_active() -> bool:
    result = _command(["docker", "inspect", "-f", "{{.State.Running}}", HERMES_CONTAINER], check=False)
    if result.returncode == 0 and result.stdout.strip().lower() in {"true", "false"}:
        return result.stdout.strip().lower() == "true"
    if result.returncode and "no such object" in result.stderr.lower():
        return False
    raise RuntimeErrorSafe("hermes_container_state_unknown")


def _mode() -> str | None:
    try:
        value = MODE_FILE.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return None
    if value not in {"hermes", "opencode", "both"}:
        raise RuntimeErrorSafe("runtime_mode_state_invalid")
    return value


def _started_at() -> datetime:
    try:
        return datetime.fromisoformat(STARTED_FILE.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        # Without an activation timestamp, every persisted active row is treated
        # as live until an operator establishes a known runtime state.
        return datetime.min.replace(tzinfo=timezone.utc)


def _write_state(mode: str) -> None:
    STATE_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
    now = datetime.now(timezone.utc).isoformat()
    for target, value in ((MODE_FILE, mode + "\n"), (STARTED_FILE, now + "\n")):
        fd, name = tempfile.mkstemp(prefix=f".{target.name}.", dir=STATE_DIR)
        tmp = Path(name)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(value)
                handle.flush()
                os.fsync(handle.fileno())
            os.chmod(tmp, 0o600)
            os.replace(tmp, target)
        finally:
            tmp.unlink(missing_ok=True)


def _opencode_api_get(pathname: str) -> dict:
    try:
        password = json.loads(OPENCODE_SERVICE_JSON.read_text(encoding="utf-8"))["password"]
    except (OSError, KeyError, json.JSONDecodeError) as exc:
        raise RuntimeErrorSafe("opencode_service_credentials_unavailable; refusing runtime switch") from exc
    credentials = base64.b64encode(f"opencode:{password}".encode("utf-8")).decode("ascii")
    request = Request(f"{OPENCODE_API_URL}{pathname}")
    request.add_header("Authorization", f"Basic {credentials}")
    try:
        with urlopen(request, timeout=6) as response:
            payload = json.loads(response.read(1_000_000))
    except (OSError, URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise RuntimeErrorSafe("opencode_session_status_unavailable; refusing runtime switch") from exc
    if not isinstance(payload, dict):
        raise RuntimeErrorSafe("opencode_session_status_invalid; refusing runtime switch")
    return payload


def _active_project_sessions() -> list[str]:
    query = urlencode({"directory": str(PROJECT)})
    payload = _opencode_api_get(f"/api/session/active?{query}")
    sessions = payload.get("data")
    if not isinstance(sessions, dict):
        raise RuntimeErrorSafe("opencode_session_status_invalid; refusing runtime switch")
    return [str(session_id) for session_id, status in sessions.items()
            if not isinstance(status, dict) or status.get("type") != "idle"]


def _active_cell_runs() -> dict[str, int]:
    if not DATABASE.is_file():
        raise RuntimeErrorSafe(f"control_database_missing:{DATABASE}")
    try:
        db = sqlite3.connect(f"file:{DATABASE}?mode=ro", uri=True, timeout=5)
        db.row_factory = sqlite3.Row
        tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        required = {"application_runs", "cell_nodes"}
        if not required.issubset(tables):
            raise RuntimeErrorSafe("control_database_schema_incomplete; refusing runtime switch")
        since = _started_at().astimezone(timezone.utc).isoformat()
        active = {"application_runs": 0, "cell_nodes": 0}
        active["application_runs"] = db.execute(
                "SELECT count(*) FROM application_runs "
                "WHERE lower(status) IN ('running','reserved') AND updated_at >= ?",
                (since,),
            ).fetchone()[0]
        active["cell_nodes"] = db.execute(
                "SELECT count(*) FROM cell_nodes "
                "WHERE lower(status) IN ('running','reserved') "
                "AND (updated_at >= ? OR (reservation_expires_at IS NOT NULL AND reservation_expires_at > ?))",
                (since, datetime.now(timezone.utc).isoformat()),
            ).fetchone()[0]
        db.close()
        return active
    except sqlite3.Error as exc:
        raise RuntimeErrorSafe("control_database_unreadable; refusing runtime switch") from exc


def _assert_no_active_work(*, current_mode: str | None) -> None:
    runs = _active_cell_runs()
    if any(runs.values()):
        raise RuntimeErrorSafe(f"active_cell_runs:{runs}; refusing runtime switch")
    connector_active = _unit_active(OPENCODE_SERVICE)
    if connector_active or current_mode == "opencode":
        try:
            sessions = _active_project_sessions()
        except RuntimeErrorSafe:
            if connector_active or _opencode_bot_healthy():
                raise
            sessions = []
        if sessions:
            raise RuntimeErrorSafe(f"active_opencode_sessions:{len(sessions)}; refusing runtime switch")
    if current_mode == "hermes" and _hermes_active():
        recent = _command(["docker", "logs", "--since", "2m", HERMES_CONTAINER], check=False)
        if recent.returncode:
            raise RuntimeErrorSafe("hermes_recent_activity_unavailable; refusing runtime switch")
        if recent.stdout or recent.stderr:
            raise RuntimeErrorSafe("recent_hermes_activity; wait until the current turn finishes")


def _opencode_bot_healthy() -> bool:
    try:
        with urlopen(OPENCODE_BOT_HEALTH_URL, timeout=4) as response:
            payload = json.loads(response.read(64_000))
    except (OSError, URLError, TimeoutError, json.JSONDecodeError):
        return False
    if not isinstance(payload, dict) or payload.get("status") != "healthy":
        return False
    checks = payload.get("checks")
    opencode = checks.get("opencode") if isinstance(checks, dict) else None
    return isinstance(opencode, dict) and opencode.get("healthy") is True


def assert_opencode_start() -> int:
    # The legacy connector and the v2 bot share the same Telegram token, so only
    # one of them may serve vagas_bot_02 at a time.
    if _unit_active(OPENCODE_SERVICE):
        raise RuntimeErrorSafe("opencode_telegram_gateway_active; refusing legacy connector start")
    return 0


def assert_hermes_start() -> int:
    # Coexistence is intentional: vagas_bot_01 (Hermes) and vagas_bot_02
    # (OpenCode) are different bots and must not block each other.
    return 0


def _stop_hermes() -> None:
    if not _hermes_active():
        return
    if _unit_active("candidaturas-hermes-bot.service"):
        _command(["systemctl", "stop", "candidaturas-hermes-bot.service"])
        if _hermes_active():
            raise RuntimeErrorSafe("hermes_gateway_did_not_stop")
        return
    _command(["docker", "update", "--restart=no", HERMES_CONTAINER])
    _command(["docker", "stop", "--time", "30", HERMES_CONTAINER])
    if _hermes_active():
        raise RuntimeErrorSafe("hermes_gateway_did_not_stop")


def _start_hermes() -> None:
    _command(["systemctl", "start", HERMES_SERVICE], timeout=180)
    if not _hermes_active():
        raise RuntimeErrorSafe("hermes_gateway_did_not_start")


def status() -> int:
    hermes = _hermes_active()
    opencode = _unit_active(OPENCODE_SERVICE)
    healthy = opencode and _opencode_bot_healthy()
    print(f"bot_01_hermes={'active' if hermes else 'inactive'}")
    print(f"bot_02_opencode={'active' if opencode else 'inactive'}")
    if opencode:
        print(f"opencode_bot_health={'healthy' if healthy else 'unhealthy'}")
    if hermes and healthy:
        print("coexistence=ok")
        return 0
    print("coexistence=degraded; bot_01_hermes and bot_02_opencode are both expected to run")
    return 2


def select(mode: str) -> int:
    if mode not in {"hermes", "opencode", "both"}:
        raise RuntimeErrorSafe("usage: candidaturas-runtime select hermes|opencode|both")

    if mode == "both":
        _start_hermes()
        _command(["systemctl", "start", OPENCODE_SERVICE], timeout=120)
        for _ in range(20):
            if _unit_active(OPENCODE_SERVICE) and _opencode_bot_healthy():
                if not _hermes_active():
                    raise RuntimeErrorSafe("hermes_gateway_did_not_start")
                _write_state("both")
                print("selected=both")
                return 0
            time.sleep(1)
        raise RuntimeErrorSafe("opencode_bot_or_server_unhealthy")

    current = _mode()
    if current == mode and ((_hermes_active() and not _unit_active(OPENCODE_SERVICE))
                            if mode == "hermes" else (_unit_active(OPENCODE_SERVICE) and not _hermes_active())):
        print(f"already_selected={mode}")
        return 0
    _assert_no_active_work(current_mode=current)

    if mode == "opencode":
        _stop_hermes()
        try:
            _command(["systemctl", "start", OPENCODE_SERVICE], timeout=120)
            for _ in range(20):
                if _unit_active(OPENCODE_SERVICE) and _opencode_bot_healthy():
                    if _hermes_active():
                        raise RuntimeErrorSafe("both_gateways_active_after_opencode_start")
                    _write_state("opencode")
                    print("selected=opencode")
                    return 0
                time.sleep(1)
            raise RuntimeErrorSafe("opencode_bot_or_server_unhealthy")
        except Exception:
            _command(["systemctl", "stop", OPENCODE_SERVICE], check=False)
            _start_hermes()
            _write_state("hermes")
            raise

    _command(["systemctl", "stop", OPENCODE_SERVICE], check=False)
    if _unit_active(OPENCODE_SERVICE):
        raise RuntimeErrorSafe("opencode_bot_did_not_stop; Hermes was not started")
    _start_hermes()
    _write_state("hermes")
    print("selected=hermes")
    return 0


def shutdown() -> int:
    _command(["systemctl", "stop", OPENCODE_SERVICE], check=False)
    _command(["systemctl", "stop", LEGACY_CONNECTOR_SERVICE], check=False)
    _stop_hermes()
    print("runtime_gateways_stopped")
    return 0


def main(argv: list[str]) -> int:
    STATE_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
    # ExecStartPre invokes these read-only guards while the selector itself may
    # hold the transition lock across systemctl start. They must not reacquire it.
    if argv == ["assert-opencode-start"]:
        return assert_opencode_start()
    if argv == ["assert-hermes-start"]:
        return assert_hermes_start()
    LOCK_FILE.parent.mkdir(mode=0o755, parents=True, exist_ok=True)
    with LOCK_FILE.open("a+", encoding="utf-8") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        if argv == ["status"]:
            return status()
        if argv == ["restore"]:
            restored_mode = _mode() or "both"
            # A systemd restore runs after boot, when no pre-reboot agent turn
            # can still be executing. Rebase stale database statuses to this
            # gateway generation before restoring its selected mode.
            _write_state(restored_mode)
            return select(restored_mode)
        if argv == ["shutdown"]:
            return shutdown()
        if len(argv) == 2 and argv[0] == "select":
            return select(argv[1])
    raise RuntimeErrorSafe("usage: candidaturas-runtime status|select hermes|select opencode|select both|restore|shutdown")


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except RuntimeErrorSafe as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)
