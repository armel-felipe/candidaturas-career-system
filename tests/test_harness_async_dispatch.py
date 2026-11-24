import json
import io
import os
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import hermes_harness_context_hook as hook
import hermes_harness_dispatch_worker as worker
import telegram_harness_adapter as adapter
from reconcile_harness_dispatches import reconcile_dispatches
from career.services.application_context import canonical_database
from career.services.harness_command_store import HarnessCommandStore
from career.utils import read_json, write_json


class _FakeWorkerProcess:
    def __init__(self, command, *, env, start_new_session):
        self.pid = os.getpid()
        self.command = command
        self.env = env
        self.start_new_session = start_new_session


def _payload(message_id="m1", profile_id="vagas_bot_01", **overrides):
    payload = {
        "message_id": message_id,
        "message": "analise a vaga",
        "session_id": "session-1",
        "turn_id": "turn-1",
        "runtime_context": {
            "runtime": "hermes",
            "profile_id": profile_id,
            "session_id": "session-1",
            "turn_id": "turn-1",
            "application_id": "app-1",
            "run_id": "run-1",
        },
    }
    payload.update(overrides)
    return payload


@pytest.mark.parametrize("profile_id", ["vagas_bot_01", "vagas_bot_02"])
def test_pre_llm_dispatch_returns_without_waiting_for_pipeline(
    tmp_path, monkeypatch, profile_id
):
    started = []

    def slow_worker(command, **kwargs):
        started.append((command, kwargs))
        return _FakeWorkerProcess(command, **kwargs)

    monkeypatch.setattr(adapter.subprocess, "Popen", slow_worker)
    began = time.monotonic()
    result = adapter.dispatch_harness_job(
        _payload(profile_id=profile_id), root=tmp_path
    )
    elapsed = time.monotonic() - began

    assert elapsed < 5
    assert result["status"] == "awaiting_agent"
    assert result["message_id"] == "m1"
    assert result["request_id"] == "m1"
    assert result["worker_started"] is True
    assert result["decision"] == "block"
    assert result["scope"]["application_id"] == "app-1"
    assert result["next_state"] == "awaiting_agent"
    assert started[0][1]["start_new_session"] is True
    assert started[0][1]["env"]["CAREER_HARNESS_SUBAGENT"] == "1"

    envelope = adapter._dispatch_dir(tmp_path, "m1")
    assert (envelope / "request.json").is_file()
    assert (envelope / "status.json").is_file()
    assert (envelope / "lease.json").is_file()
    request = json.loads((envelope / "request.json").read_text(encoding="utf-8"))
    assert request["runtime_context"]["application_id"] == "app-1"
    assert request["runtime_context"]["run_id"] == "run-1"
    assert request["decision"] == "block"
    assert request["scope"]["application_id"] == "app-1"


@pytest.mark.parametrize("profile_id", ["vagas_bot_01", "vagas_bot_02"])
def test_duplicate_message_id_reuses_one_worker(tmp_path, monkeypatch, profile_id):
    started = []

    def fake_popen(command, **kwargs):
        started.append(command)
        return _FakeWorkerProcess(command, **kwargs)

    monkeypatch.setattr(adapter.subprocess, "Popen", fake_popen)
    first = adapter.dispatch_harness_job(
        _payload(profile_id=profile_id), root=tmp_path
    )
    second = adapter.dispatch_harness_job(
        _payload(profile_id=profile_id), root=tmp_path
    )

    assert len(started) == 1
    assert first["request_id"] == second["request_id"] == "m1"
    assert second["status"] == "awaiting_agent"
    assert second["worker_started"] is False
    assert second["deduplicated"] is True


def test_duplicate_message_id_keeps_original_scope(tmp_path, monkeypatch):
    def fake_popen(command, **kwargs):
        return _FakeWorkerProcess(command, **kwargs)

    monkeypatch.setattr(adapter.subprocess, "Popen", fake_popen)
    adapter.dispatch_harness_job(_payload(), root=tmp_path)
    replay = _payload(
        runtime_context={
            **_payload()["runtime_context"],
            "application_id": "ignored-app",
            "run_id": "ignored-run",
        },
    )

    result = adapter.dispatch_harness_job(replay, root=tmp_path)

    assert result["scope"]["application_id"] == "app-1"
    assert result["scope"]["run_id"] == "run-1"


def test_dispatch_persists_idempotent_command_before_starting_worker(tmp_path, monkeypatch):
    def fake_popen(command, **kwargs):
        return _FakeWorkerProcess(command, **kwargs)

    monkeypatch.setattr(adapter.subprocess, "Popen", fake_popen)
    first = adapter.dispatch_harness_job(_payload(), root=tmp_path)
    replay = adapter.dispatch_harness_job(_payload(), root=tmp_path)
    store = HarnessCommandStore(canonical_database(root=tmp_path))
    command = store.get(first["command_id"])

    assert first["command_id"]
    assert replay["command_id"] == first["command_id"]
    assert command["application_id"] == "app-1"
    assert command["profile_id"] == "vagas_bot_01"


def test_dispatch_runs_active_stall_watchdog_before_enqueuing(monkeypatch, tmp_path):
    calls = []

    def diagnose(self, **kwargs):
        calls.append(kwargs)
        return {"status": "completed", "diagnosed": 0, "commands": []}

    monkeypatch.setattr(HarnessCommandStore, "diagnose_stalled", diagnose)
    monkeypatch.setattr(
        adapter.subprocess,
        "Popen",
        lambda command, **kwargs: _FakeWorkerProcess(command, **kwargs),
    )

    result = adapter.dispatch_harness_job(
        _payload(message_id="watchdog-m1"), root=tmp_path
    )

    assert result["status"] == "awaiting_agent"
    assert calls == [{"stale_after_seconds": 300, "limit": 100}]


def test_response_cache_key_isolated_by_profile_and_session(tmp_path):
    first = adapter._message_cache_path(
        tmp_path, stable_id="same-telegram-id",
        runtime_context={"runtime": "hermes", "profile_id": "vagas_bot_01", "session_id": "chat-1"},
    )
    second = adapter._message_cache_path(
        tmp_path, stable_id="same-telegram-id",
        runtime_context={"runtime": "hermes", "profile_id": "vagas_bot_02", "session_id": "chat-1"},
    )
    third = adapter._message_cache_path(
        tmp_path, stable_id="same-telegram-id",
        runtime_context={"runtime": "hermes", "profile_id": "vagas_bot_01", "session_id": "chat-2"},
    )

    assert first != second
    assert first != third


@pytest.mark.parametrize("profile_id", ["vagas_bot_01", "vagas_bot_02"])
def test_dispatch_stale_lease_is_structured_blocked_without_new_worker(
    tmp_path, monkeypatch, profile_id
):
    def fail_popen(*_args, **_kwargs):
        raise AssertionError("stale dispatch must not start another worker")

    monkeypatch.setattr(adapter.subprocess, "Popen", fail_popen)
    dispatch_dir = adapter._dispatch_dir(tmp_path, "m1")
    dispatch_dir.mkdir(parents=True)
    write_json(
        dispatch_dir / "request.json", _payload(profile_id=profile_id)
    )
    write_json(dispatch_dir / "status.json", {"status": "running", "request_id": "m1"})
    write_json(
        dispatch_dir / "lease.json",
        {
            "owner": "dead-worker",
            "pid": 999999,
            "acquired_at": "2000-01-01T00:00:00+00:00",
            "expires_at": "2000-01-01T00:00:01+00:00",
        },
    )

    result = adapter.dispatch_harness_job(
        _payload(profile_id=profile_id), root=tmp_path
    )

    assert result["status"] == "blocked"
    assert result["blocker_reason"] in {"dispatch_lease_expired", "dispatch_worker_dead"}
    assert json.loads((dispatch_dir / "status.json").read_text())["status"] == "blocked"


def test_reconcile_marks_old_running_dispatch_without_live_lease(tmp_path):
    from datetime import UTC, datetime, timedelta

    dispatch_root = tmp_path / "dispatches"
    dispatch_dir = dispatch_root / "orphan"
    dispatch_dir.mkdir(parents=True)
    now = datetime.now(UTC)
    write_json(
        dispatch_dir / "status.json",
        {
            "status": "running",
            "started_at": (now - timedelta(seconds=600)).isoformat(),
            "scope": {"profile_id": "bot01", "application_id": "app-1"},
        },
    )
    write_json(dispatch_dir / "request.json", {"message_id": "m1"})

    report = reconcile_dispatches(
        dispatch_root, older_than_seconds=300, dry_run=False, now=now
    )

    status = json.loads((dispatch_dir / "status.json").read_text())
    assert report["reconciled"] == 1
    assert status["status"] == "blocked"
    assert status["blocker_reason"] == "dispatch_orphaned"
    assert (dispatch_dir / "request.json").is_file()


def test_reconcile_does_not_touch_live_dispatch(tmp_path):
    from datetime import UTC, datetime, timedelta

    dispatch_root = tmp_path / "dispatches"
    dispatch_dir = dispatch_root / "live"
    dispatch_dir.mkdir(parents=True)
    now = datetime.now(UTC)
    write_json(
        dispatch_dir / "status.json",
        {"status": "running", "started_at": (now - timedelta(seconds=600)).isoformat()},
    )
    write_json(
        dispatch_dir / "lease.json",
        {"expires_at": (now + timedelta(seconds=600)).isoformat()},
    )

    report = reconcile_dispatches(
        dispatch_root, older_than_seconds=300, dry_run=False, now=now
    )

    assert report["skipped_live"] == 1
    assert json.loads((dispatch_dir / "status.json").read_text())["status"] == "running"


def test_reconcile_does_not_touch_active_sqlite_command(tmp_path):
    from datetime import UTC, datetime, timedelta

    dispatch_root = tmp_path / "dispatches"
    dispatch_dir = dispatch_root / "active-command"
    dispatch_dir.mkdir(parents=True)
    now = datetime.now(UTC)
    write_json(
        dispatch_dir / "status.json",
        {
            "status": "running",
            "started_at": (now - timedelta(seconds=600)).isoformat(),
        },
    )
    write_json(
        dispatch_dir / "request.json",
        {"command_id": "hcmd-live", "message_id": "m1"},
    )

    report = reconcile_dispatches(
        dispatch_root,
        older_than_seconds=300,
        dry_run=False,
        now=now,
        command_status=lambda command_id: "running" if command_id == "hcmd-live" else None,
    )

    assert report["skipped_active"] == 1
    assert json.loads((dispatch_dir / "status.json").read_text())["status"] == "running"


@pytest.mark.parametrize("profile_id", ["vagas_bot_01", "vagas_bot_02"])
def test_worker_executes_outside_hook_and_persists_completed(
    tmp_path, monkeypatch, profile_id
):
    dispatch_dir = tmp_path / "dispatch"
    dispatch_dir.mkdir()
    write_json(dispatch_dir / "request.json", _payload(profile_id=profile_id))
    write_json(
        dispatch_dir / "status.json",
        {"status": "awaiting_agent", "request_id": "m1", "message_id": "m1"},
    )
    write_json(
        dispatch_dir / "lease.json",
        {"owner": "worker", "pid": os.getpid(), "expires_at": "2099-01-01T00:00:00+00:00"},
    )
    calls = []

    def fake_process(message, **kwargs):
        calls.append((message, kwargs))
        return {"status": "completed", "result": {"status": "completed"}}

    monkeypatch.setattr(worker, "process_message", fake_process)
    result = worker.run_worker(dispatch_dir)

    assert result["status"] == "blocked"
    assert result["blocker_reason"] == "dispatch_worker_missing_reply"
    assert result["reply_text"]
    assert calls == [("analise a vaga", {
        "message_id": "m1",
        "execute": True,
        "runtime_context": _payload(profile_id=profile_id)["runtime_context"],
        "root": Path(tmp_path),
    })]
    persisted = json.loads((dispatch_dir / "result.json").read_text(encoding="utf-8"))
    assert persisted["status"] == "blocked"
    assert json.loads((dispatch_dir / "status.json").read_text())["status"] == "blocked"
    assert not (dispatch_dir / "lease.json").exists()


def test_worker_rejects_missing_lease_before_pipeline(tmp_path, monkeypatch):
    dispatch_dir = tmp_path / "dispatch"
    dispatch_dir.mkdir()
    write_json(dispatch_dir / "request.json", _payload())
    write_json(dispatch_dir / "status.json", {"status": "awaiting_agent", "request_id": "m1"})
    monkeypatch.setattr(worker, "process_message", lambda *_args, **_kwargs: (_ for _ in ()).throw(
        AssertionError("worker must validate lease before executing")
    ))

    result = worker.run_worker(dispatch_dir)

    assert result["status"] == "blocked"
    assert result["blocker_reason"] == "dispatch_lease_missing"


def test_worker_reentrancy_is_blocked(tmp_path):
    dispatch_dir = tmp_path / "dispatch"
    dispatch_dir.mkdir()
    write_json(dispatch_dir / "request.json", _payload())
    write_json(dispatch_dir / "status.json", {"status": "running", "request_id": "m1"})
    write_json(dispatch_dir / "lease.json", {"owner": "other", "pid": os.getpid()})

    result = worker.run_worker(dispatch_dir)

    assert result["status"] == "blocked"
    assert result["blocker_reason"] == "dispatch_reentrancy"


def test_context_hook_dispatches_without_executing_pipeline(monkeypatch, capsys, tmp_path):
    captured = {}

    def fake_dispatch(payload):
        captured["payload"] = payload
        return {
            "status": "awaiting_agent",
            "message_id": payload["message_id"],
            "request_id": payload["message_id"],
            "worker_started": True,
            "application_id": "app-1",
            "run_id": "run-1",
        }

    def forbidden_process(*_args, **_kwargs):
        raise AssertionError("pre-LLM hook must not execute the pipeline")

    monkeypatch.setattr(hook, "ROOT", tmp_path)
    monkeypatch.setattr(hook, "should_intercept", lambda _message: True)
    monkeypatch.setattr(hook, "dispatch_harness_job", fake_dispatch, raising=False)
    monkeypatch.setattr(hook, "process_message", forbidden_process, raising=False)
    monkeypatch.setattr(
        hook,
        "application_context_service",
        type("Context", (), {"profile_id_from_env": staticmethod(lambda: "vagas_bot_01")}),
    )
    monkeypatch.setattr(
        sys,
        "stdin",
        io.StringIO(json.dumps({
            "session_id": "session-1",
            "extra": {"user_message": "analise a vaga", "turn_id": "turn-1"},
        })),
    )

    assert hook.main() == 0
    output = json.loads(capsys.readouterr().out)
    assert output["action"] == "block"
    assert output["decision"] == "block"
    assert "awaiting_agent" in output["context"]
    assert captured["payload"]["runtime_context"]["application_id"] is None
    assert captured["payload"]["session_id"] == "session-1"


def test_context_hook_forwards_conversation_history_to_worker(monkeypatch, capsys, tmp_path):
    captured = {}

    def fake_dispatch(payload):
        captured["payload"] = payload
        return {
            "status": "awaiting_agent",
            "message_id": payload["message_id"],
            "request_id": payload["message_id"],
            "worker_started": True,
        }

    monkeypatch.setattr(hook, "ROOT", tmp_path)
    monkeypatch.setattr(hook, "dispatch_harness_job", fake_dispatch, raising=False)
    monkeypatch.setattr(
        hook,
        "application_context_service",
        type("Context", (), {"profile_id_from_env": staticmethod(lambda: "vagas_bot_01")}),
    )
    history = [
        {"role": "user", "content": "analise a vaga 625"},
        {"role": "assistant", "content": "A análise foi concluída."},
    ]
    monkeypatch.setattr(
        sys,
        "stdin",
        io.StringIO(json.dumps({
            "session_id": "session-1",
            "extra": {
                "user_message": "pode gerar o CV",
                "turn_id": "turn-2",
                "conversation_history": history,
            },
        })),
    )

    assert hook.main() == 0
    capsys.readouterr()
    assert captured["payload"]["conversation_history"] == history


def test_context_hook_failure_still_emits_complete_block_envelope(monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(hook, "ROOT", tmp_path)
    monkeypatch.setattr(hook, "should_intercept", lambda _message: True)
    monkeypatch.setattr(
        hook,
        "dispatch_harness_job",
        lambda _payload: (_ for _ in ()).throw(RuntimeError("dispatch down")),
    )
    monkeypatch.setattr(
        hook,
        "application_context_service",
        type("Context", (), {"profile_id_from_env": staticmethod(lambda: "vagas_bot_01")}),
    )
    monkeypatch.setattr(
        sys,
        "stdin",
        io.StringIO(json.dumps({
            "session_id": "session-1",
            "extra": {"user_message": "analise a vaga", "turn_id": "turn-1"},
        })),
    )

    assert hook.main() == 0
    output = json.loads(capsys.readouterr().out)
    assert output["action"] == "block"
    assert output["harness_result"]["scope"]["session_id"] == "session-1"
    assert output["harness_result"]["next_state"] == "blocked"


def test_context_hook_malformed_input_fails_closed(monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(hook, "ROOT", tmp_path)
    monkeypatch.setattr(sys, "stdin", io.StringIO("not-json"))

    assert hook.main() == 0
    output = json.loads(capsys.readouterr().out)
    assert output["action"] == "block"
    assert output["harness_result"]["next_state"] == "blocked"


def test_dispatch_rejects_future_lease_without_pid(tmp_path, monkeypatch):
    def fail_popen(*_args, **_kwargs):
        raise AssertionError("invalid lease must not start another worker")

    monkeypatch.setattr(adapter.subprocess, "Popen", fail_popen)
    dispatch_dir = adapter._dispatch_dir(tmp_path, "m1")
    dispatch_dir.mkdir(parents=True)
    write_json(dispatch_dir / "request.json", _payload())
    write_json(dispatch_dir / "status.json", {"status": "awaiting_agent", "request_id": "m1"})
    write_json(
        dispatch_dir / "lease.json",
        {"owner": "invalid", "pid": 0, "expires_at": "2099-01-01T00:00:00+00:00"},
    )

    result = adapter.dispatch_harness_job(_payload(), root=tmp_path)

    assert result["status"] == "blocked"
    assert result["blocker_reason"] == "dispatch_lease_expired"


def test_dispatch_directory_hashes_unsafe_ids_without_collision(tmp_path):
    assert adapter._dispatch_dir(tmp_path, "a/b") != adapter._dispatch_dir(tmp_path, "ab")
    long_a = "a" * 81
    long_b = "b" * 81
    assert adapter._dispatch_dir(tmp_path, long_a) != adapter._dispatch_dir(tmp_path, long_b)


def test_dispatch_rejects_invalid_worker_pid(tmp_path, monkeypatch):
    class InvalidProcess:
        pid = 0

    monkeypatch.setattr(adapter.subprocess, "Popen", lambda *_a, **_k: InvalidProcess())

    result = adapter.dispatch_harness_job(_payload(), root=tmp_path)

    assert result["status"] == "blocked"
    assert result["blocker_reason"] == "dispatch_worker_invalid_pid"


def test_worker_converts_awaiting_agent_result_to_blocked(tmp_path, monkeypatch):
    dispatch_dir = tmp_path / "dispatch"
    dispatch_dir.mkdir()
    write_json(dispatch_dir / "request.json", _payload())
    write_json(dispatch_dir / "status.json", {"status": "awaiting_agent", "request_id": "m1"})
    write_json(
        dispatch_dir / "lease.json",
        {"owner": "worker", "pid": os.getpid(), "expires_at": "2099-01-01T00:00:00+00:00"},
    )
    monkeypatch.setattr(
        worker,
        "process_message",
        lambda *_args, **_kwargs: {"status": "awaiting_agent"},
    )

    result = worker.run_worker(dispatch_dir)

    assert result["status"] == "blocked"
    assert result["blocker_reason"] == "dispatch_worker_invalid_status"
    assert result["request_id"] == "m1"


def test_worker_converts_missing_status_result_to_blocked(tmp_path, monkeypatch):
    dispatch_dir = tmp_path / "dispatch"
    dispatch_dir.mkdir()
    write_json(dispatch_dir / "request.json", _payload())
    write_json(dispatch_dir / "status.json", {"status": "awaiting_agent", "request_id": "m1"})
    write_json(
        dispatch_dir / "lease.json",
        {"owner": "worker", "pid": os.getpid(), "expires_at": "2099-01-01T00:00:00+00:00"},
    )
    monkeypatch.setattr(worker, "process_message", lambda *_args, **_kwargs: {})

    result = worker.run_worker(dispatch_dir)

    assert result["status"] == "blocked"
    assert result["blocker_reason"] == "dispatch_worker_invalid_status"
    assert result["observed_status"] is None


def test_worker_persists_awaiting_input_and_delivers_reply(tmp_path, monkeypatch):
    dispatch_dir = tmp_path / "dispatch"
    dispatch_dir.mkdir()
    write_json(dispatch_dir / "request.json", _payload())
    write_json(dispatch_dir / "status.json", {"status": "awaiting_agent", "request_id": "m1"})
    write_json(
        dispatch_dir / "lease.json",
        {"owner": "worker", "pid": os.getpid(), "expires_at": "2099-01-01T00:00:00+00:00"},
    )
    monkeypatch.setattr(
        worker,
        "process_message",
        lambda *_args, **_kwargs: {
            "message_id": "m1",
            "reply_text": "Escolha uma opção.",
            "result": {"status": "awaiting_input", "display_text": "Escolha uma opção."},
        },
    )
    delivered = []
    monkeypatch.setattr(
        worker,
        "_deliver_reply",
        lambda reply_text: delivered.append(reply_text) or {"status": "sent"},
        raising=False,
    )

    result = worker.run_worker(dispatch_dir)

    assert result["status"] == "awaiting_input"
    assert result["next_state"] == "awaiting_input"
    assert delivered == ["Escolha uma opção."]
    assert not (dispatch_dir / "lease.json").exists()
    persisted = json.loads((dispatch_dir / "result.json").read_text(encoding="utf-8"))
    assert persisted["status"] == "awaiting_input"


def test_dispatch_reuses_awaiting_input_result_without_new_worker(tmp_path, monkeypatch):
    dispatch_dir = adapter._dispatch_dir(tmp_path, "m1")
    dispatch_dir.mkdir(parents=True)
    write_json(dispatch_dir / "request.json", _payload())
    write_json(
        dispatch_dir / "status.json",
        {"status": "awaiting_input", "request_id": "m1", "message_id": "m1"},
    )
    write_json(
        dispatch_dir / "result.json",
        {
            "status": "awaiting_input",
            "request_id": "m1",
            "message_id": "m1",
            "reply_text": "Escolha uma opção.",
            "next_state": "awaiting_input",
        },
    )
    monkeypatch.setattr(
        adapter.subprocess,
        "Popen",
        lambda *_args, **_kwargs: pytest.fail("terminal result must not start a worker"),
    )

    result = adapter.dispatch_harness_job(_payload(), root=tmp_path)

    assert result["status"] == "awaiting_input"
    assert result["reply_text"] == "Escolha uma opção."
    assert result["deduplicated"] is True


def test_deliver_reply_uses_current_hermes_profile(tmp_path, monkeypatch):
    calls = []

    class _Completed:
        returncode = 0
        stdout = ""
        stderr = ""

    def fake_run(command, **kwargs):
        calls.append((command, kwargs))
        return _Completed()

    monkeypatch.setattr(worker.subprocess, "run", fake_run)
    monkeypatch.setenv("HERMES_HOME", str(tmp_path / "hermes"))
    monkeypatch.setenv("CAREER_HERMES_PROFILE_NAME", "vagas_bot_02")

    result = worker._deliver_reply("Resposta pronta.")

    assert result == {"status": "sent"}
    command, kwargs = calls[0]
    assert command[-5:] == ["--to", "telegram", "--file", "-", "--quiet"]
    assert kwargs["input"] == "Resposta pronta."
    assert kwargs["env"]["HERMES_HOME"] == str(tmp_path / "hermes" / "profiles" / "vagas_bot_02")


def test_worker_persists_system_exit_as_terminal_blocked_result(tmp_path, monkeypatch):
    dispatch_dir = tmp_path / "dispatch"
    dispatch_dir.mkdir()
    write_json(dispatch_dir / "request.json", _payload())
    write_json(dispatch_dir / "status.json", {"status": "awaiting_agent", "request_id": "m1"})
    write_json(
        dispatch_dir / "lease.json",
        {"owner": "worker", "pid": os.getpid(), "expires_at": "2099-01-01T00:00:00+00:00"},
    )
    monkeypatch.setattr(
        worker,
        "process_message",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(SystemExit("missing token")),
    )
    delivered = []
    monkeypatch.setattr(
        worker,
        "_deliver_reply",
        lambda reply_text: delivered.append(reply_text) or {"status": "sent"},
    )

    result = worker.run_worker(dispatch_dir)

    assert result["status"] == "blocked"
    assert result["blocker_reason"] == "dispatch_worker_failed"
    assert result["error_type"] == "SystemExit"
    assert "missing token" in result["error"]
    assert delivered and "missing token" in delivered[0]
    assert not (dispatch_dir / "lease.json").exists()


def test_worker_heartbeat_publishes_progress_and_renews_command_claim(tmp_path):
    dispatch_dir = tmp_path / ".career-state" / "harness" / "dispatches" / "job"
    dispatch_dir.mkdir(parents=True)
    write_json(
        dispatch_dir / "status.json",
        {"status": "running", "message_id": "m1", "heartbeat_count": 0},
    )
    write_json(
        dispatch_dir / "lease.json",
        {"pid": os.getpid(), "expires_at": "2099-01-01T00:00:00+00:00"},
    )

    class _CommandStore:
        def __init__(self):
            self.calls = []

        def renew(self, command_id, *, worker_id):
            self.calls.append((command_id, worker_id))
            return {"status": "running"}

    store = _CommandStore()
    result = worker._heartbeat_once(
        dispatch_dir, command_id="cmd-1", worker_id="worker-1", command_store=store
    )

    assert result is True
    status = read_json(dispatch_dir / "status.json")
    assert status["heartbeat_count"] == 1
    assert status["last_progress_at"]
    assert store.calls == [("cmd-1", "worker-1")]


def test_hook_describes_async_dispatch_as_processing_not_blocked():
    message = hook.build_block_message({"status": "awaiting_agent", "request_id": "m1"})

    assert "em processamento" in message
    assert "bloqueou" not in message


def test_process_message_exposes_nested_block_as_deterministic_reply(tmp_path):
    class _BlockedSupervisor:
        def handle_message(self, *_args, **_kwargs):
            return {
                "status": "blocked",
                "result": {
                    "status": "blocked",
                    "blocker_reason": "explicit_application_scope_required",
                },
            }

    result = adapter.process_message(
        "continue o cv",
        message_id="blocked-reply",
        supervisor=_BlockedSupervisor(),
        root=tmp_path,
    )

    assert "não consegui continuar" in result["reply_text"].lower()
    assert "candidatura" in result["reply_text"].lower()


def test_process_message_passes_conversation_history_to_supervisor(tmp_path):
    observed = {}

    class _Supervisor:
        def handle_message(self, *_args, **kwargs):
            observed["history"] = kwargs.get("conversation_history")
            return {
                "status": "completed",
                "result": {"status": "completed", "display_text": "Contexto recebido."},
            }

    history = [{"role": "user", "content": "analise a vaga 625"}]
    result = adapter.process_message(
        "continue",
        message_id="history-reply",
        conversation_history=history,
        supervisor=_Supervisor(),
        root=tmp_path,
    )

    assert observed["history"] == history
    assert result["reply_text"] == "Contexto recebido."


def test_worker_loads_project_dotenv_before_supervisor(tmp_path, monkeypatch):
    dispatch_dir = tmp_path / ".career-state" / "harness" / "dispatches" / "job"
    dispatch_dir.mkdir(parents=True)
    (tmp_path / ".env").write_text(
        "NOTION_TOKEN=project-token\nNOTION_APPLICATIONS_DATABASE_ID=database-id\n",
        encoding="utf-8",
    )
    write_json(dispatch_dir / "request.json", _payload())
    write_json(dispatch_dir / "status.json", {"status": "awaiting_agent", "request_id": "m1"})
    write_json(
        dispatch_dir / "lease.json",
        {"owner": "worker", "pid": os.getpid(), "expires_at": "2099-01-01T00:00:00+00:00"},
    )
    monkeypatch.delenv("NOTION_TOKEN", raising=False)
    monkeypatch.delenv("NOTION_APPLICATIONS_DATABASE_ID", raising=False)
    observed = {}

    def fake_process(*_args, **_kwargs):
        observed["token"] = os.environ.get("NOTION_TOKEN")
        observed["database_id"] = os.environ.get("NOTION_APPLICATIONS_DATABASE_ID")
        return {"result": {"status": "blocked"}}

    monkeypatch.setattr(worker, "process_message", fake_process)

    result = worker.run_worker(dispatch_dir)

    assert result["status"] == "blocked"
    assert observed == {"token": "project-token", "database_id": "database-id"}


def test_subagent_hook_is_silent_and_does_not_block_agent(monkeypatch, capsys):
    monkeypatch.setenv("CAREER_HARNESS_SUBAGENT", "1")

    assert hook.main() == 0
    assert capsys.readouterr().out == ""
