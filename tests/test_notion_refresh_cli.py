from __future__ import annotations

from career import cli
from career.services import notion as notion_service


def test_notion_refresh_cli_runs_without_application_scope(monkeypatch) -> None:
    calls: dict[str, object] = {}

    def fake_refresh(token, database_id, *, refresh="missing"):
        calls.update({"token": token, "database_id": database_id, "refresh": refresh})
        return {"sync": {"is_complete": True}, "outputs": {}}

    def fail_run_task(*args, **kwargs):  # pragma: no cover - must never run
        raise AssertionError("project-level Notion refresh must not use run_task")

    monkeypatch.setattr(notion_service, "notion_config", lambda: ("token", "database"))
    monkeypatch.setattr(notion_service, "refresh_cache", fake_refresh)
    monkeypatch.setattr(cli, "run_task", fail_run_task)

    exit_code = cli.main(["notion", "refresh", "--refresh", "full"])

    assert exit_code == 0
    assert calls == {"token": "token", "database_id": "database", "refresh": "full"}


def test_notion_build_cache_cli_runs_without_application_scope(monkeypatch) -> None:
    calls: dict[str, object] = {}

    def fake_build(database_id=None):
        calls["database_id"] = database_id
        return {"cache": "rebuilt"}

    def fail_run_task(*args, **kwargs):  # pragma: no cover - must never run
        raise AssertionError("project-level Notion cache build must not use run_task")

    monkeypatch.setattr(notion_service, "notion_config", lambda: ("token", "database"))
    monkeypatch.setattr(notion_service, "build_cache", fake_build)
    monkeypatch.setattr(cli, "run_task", fail_run_task)

    exit_code = cli.main(["notion", "build-cache"])

    assert exit_code == 0
    assert calls == {"database_id": "database"}


def test_notion_sync_memory_cli_runs_without_application_scope(monkeypatch) -> None:
    calls: dict[str, object] = {}

    def fake_refresh(token, database_id, *, refresh="missing"):
        calls["refresh"] = refresh
        return {"sync": {"is_complete": True}, "outputs": {}}

    def fake_registry(*, cache_path, output_path):
        calls["registry_output"] = str(output_path)
        return {"keywords": 1}

    def fake_memory(output_dir):
        calls["memory_output"] = str(output_dir)
        return {"bundle": "path"}

    def fake_governance(token, database_id, *, dry_run):
        calls["governance_dry_run"] = dry_run
        return {"generated_at": "now", "dry_run": dry_run, "totals": {}}

    def fail_run_task(*args, **kwargs):  # pragma: no cover - must never run
        raise AssertionError("project-level memory sync must not use run_task")

    monkeypatch.setattr(notion_service, "notion_config", lambda: ("token", "database"))
    monkeypatch.setattr(notion_service, "refresh_cache", fake_refresh)
    monkeypatch.setattr(notion_service, "backfill_governance", fake_governance)
    monkeypatch.setattr(cli.memory_service, "rebuild_keyword_registry_from_cache", fake_registry)
    monkeypatch.setattr(cli.memory_service, "build_memory_bundle", fake_memory)
    monkeypatch.setattr(cli, "run_task", fail_run_task)

    exit_code = cli.main(["notion", "sync-memory", "--refresh", "missing"])

    assert exit_code == 0
    assert calls["refresh"] == "missing"
    assert calls["governance_dry_run"] is False
    assert calls["registry_output"].endswith("keyword_ats_registry.json")
    assert calls["memory_output"].endswith("memory")
