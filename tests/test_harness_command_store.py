from career.services.database import Database
from career.services.harness_command_store import HarnessCommandStore
from datetime import UTC, datetime, timedelta


def _payload(*, profile="vagas_bot_01", session="chat-1", message_id="m-1", application_id="app-1"):
    return {
        "message_id": message_id,
        "message": "atualize o Notion e depois gere o CV",
        "session_id": session,
        "runtime_context": {
            "runtime": "hermes", "profile_id": profile, "session_id": session,
            "application_id": application_id,
        },
    }


def test_enqueue_is_idempotent_and_preserves_original_scope(tmp_path):
    store = HarnessCommandStore(Database(tmp_path / "career.db"))
    first = store.enqueue(_payload())
    duplicate = store.enqueue(_payload(application_id="wrong-app"))

    assert first["command_id"] == duplicate["command_id"]
    assert duplicate["deduplicated"] is True
    assert duplicate["application_id"] == "app-1"


def test_same_telegram_chat_isolated_by_profile(tmp_path):
    store = HarnessCommandStore(Database(tmp_path / "career.db"))
    bot_01 = store.enqueue(_payload(profile="vagas_bot_01"))
    bot_02 = store.enqueue(_payload(profile="vagas_bot_02"))

    assert bot_01["command_id"] != bot_02["command_id"]
    assert bot_01["profile_id"] == "vagas_bot_01"
    assert bot_02["profile_id"] == "vagas_bot_02"


def test_claim_is_exclusive_and_final_result_is_durable(tmp_path):
    store = HarnessCommandStore(Database(tmp_path / "career.db"))
    command = store.enqueue(_payload())

    assert store.claim(command["command_id"], worker_id="worker-a") is not None
    assert store.claim(command["command_id"], worker_id="worker-b") is None
    finished = store.finish(
        command["command_id"], status="awaiting_approval",
        result={"status": "awaiting_approval"}, reply_text="Confirme a escrita no Notion.",
    )

    assert finished["status"] == "awaiting_approval"
    assert finished["reply_text"] == "Confirme a escrita no Notion."


def test_renew_extends_only_the_current_worker_claim(tmp_path):
    store = HarnessCommandStore(Database(tmp_path / "career.db"))
    command = store.enqueue(_payload())

    assert store.claim(command["command_id"], worker_id="worker-a") is not None
    renewed = store.renew(command["command_id"], worker_id="worker-a")
    rejected = store.renew(command["command_id"], worker_id="worker-b")

    assert renewed is not None
    assert renewed["claimed_by"] == "worker-a"
    assert rejected is None


def test_enqueue_diagnoses_an_expired_worker_claim_instead_of_waiting_forever(tmp_path):
    store = HarnessCommandStore(Database(tmp_path / "career.db"))
    command = store.enqueue(_payload())
    store.claim(command["command_id"], worker_id="worker-a")
    store.db.execute(
        "UPDATE harness_commands SET claim_expires_at = ? WHERE command_id = ?",
        ("2000-01-01T00:00:00+00:00", command["command_id"]),
    )

    diagnosed = store.enqueue(_payload())

    assert diagnosed["status"] == "blocked"
    assert diagnosed["blocker_reason"] == "dispatch_worker_no_progress"


def test_watchdog_diagnoses_stale_running_commands_without_waiting_for_replay(tmp_path):
    store = HarnessCommandStore(Database(tmp_path / "career.db"))
    command = store.enqueue(_payload(message_id="stalled"))
    store.claim(command["command_id"], worker_id="worker-a", ttl_seconds=900)
    now = datetime.now(UTC)
    stale_at = (now - timedelta(seconds=301)).isoformat()
    store.db.execute(
        "UPDATE harness_commands SET updated_at = ? WHERE command_id = ?",
        (stale_at, command["command_id"]),
    )

    report = store.diagnose_stalled(stale_after_seconds=300, now=now)

    assert report["diagnosed"] == 1
    assert report["commands"][0]["command_id"] == command["command_id"]
    current = store.get(command["command_id"])
    assert current["status"] == "blocked"
    assert current["blocker_reason"] == "dispatch_worker_no_progress"


def test_watchdog_keeps_a_recent_heartbeat_running(tmp_path):
    store = HarnessCommandStore(Database(tmp_path / "career.db"))
    command = store.enqueue(_payload(message_id="alive"))
    store.claim(command["command_id"], worker_id="worker-a", ttl_seconds=900)

    report = store.diagnose_stalled(stale_after_seconds=300)

    assert report["diagnosed"] == 0
    assert store.get(command["command_id"])["status"] == "running"
