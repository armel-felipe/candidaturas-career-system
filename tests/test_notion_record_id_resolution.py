from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import notion_sync
from career.services import notion as notion_service


def _write_cache(tmp_path: Path, entries: list[dict]) -> Path:
    cache_path = tmp_path / "applications_cache.json"
    applications = []
    for entry in entries:
        applications.append(
            {
                "page_id": entry["page_id"],
                "title": "Teste - Grupo",
                "role": entry.get("role", "Gerente"),
                "source_file": "entry.json",
                "search_text": entry["page_id"],
                "keywords": [],
                "gaps": [],
                "record_id": entry.get("record_id"),
            }
        )
    cache = {
        "version": 1,
        "generated_at": "2026-10-04T00:00:00Z",
        "source": {"sweep_dir": "inbox/notion/applications_sweep"},
        "coverage": {"applications": len(applications)},
        "applications": applications,
    }
    cache_path.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    return cache_path


def test_numeric_record_id_is_passthrough() -> None:
    assert notion_service._resolve_numeric_record_id("736") == 736
    assert notion_service._resolve_numeric_record_id(" 736 ") == 736


def test_uuid_record_id_resolves_from_sweep_cache(tmp_path, monkeypatch) -> None:
    cache_path = _write_cache(
        tmp_path,
        [
            {"page_id": "other-page", "record_id": 500},
            {"page_id": "page-uuid-a", "record_id": 736},
        ],
    )
    monkeypatch.setattr(notion_sync, "DEFAULT_SWEEP_CACHE", cache_path)
    assert notion_service._resolve_numeric_record_id("page-uuid-a") == 736


def test_uuid_record_id_accepts_string_record_id_in_cache(tmp_path, monkeypatch) -> None:
    cache_path = _write_cache(
        tmp_path,
        [{"page_id": "page-uuid-a", "record_id": "736"}],
    )
    monkeypatch.setattr(notion_sync, "DEFAULT_SWEEP_CACHE", cache_path)
    assert notion_service._resolve_numeric_record_id("page-uuid-a") == 736


def test_unknown_uuid_record_id_fails_closed(tmp_path, monkeypatch) -> None:
    cache_path = _write_cache(tmp_path, [{"page_id": "other-page", "record_id": 500}])
    monkeypatch.setattr(notion_sync, "DEFAULT_SWEEP_CACHE", cache_path)
    assert notion_service._resolve_numeric_record_id("page-uuid-unknown") is None


def test_missing_cache_fails_closed(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(notion_sync, "DEFAULT_SWEEP_CACHE", tmp_path / "absente.json")
    assert notion_service._resolve_numeric_record_id("page-uuid-a") is None


def test_corrupt_cache_fails_closed(tmp_path, monkeypatch) -> None:
    cache_path = tmp_path / "applications_cache.json"
    cache_path.write_text("{invalid json", encoding="utf-8")
    monkeypatch.setattr(notion_sync, "DEFAULT_SWEEP_CACHE", cache_path)
    assert notion_service._resolve_numeric_record_id("page-uuid-a") is None


def test_ambiguous_cache_entries_fail_closed(tmp_path, monkeypatch) -> None:
    cache_path = _write_cache(
        tmp_path,
        [
            {"page_id": "page-uuid-a", "record_id": 736},
            {"page_id": "page-uuid-a", "record_id": 737},
        ],
    )
    monkeypatch.setattr(notion_sync, "DEFAULT_SWEEP_CACHE", cache_path)
    assert notion_service._resolve_numeric_record_id("page-uuid-a") is None


def test_ensure_notion_record_stage_accepts_page_uuid(tmp_path, monkeypatch) -> None:
    cache_path = _write_cache(tmp_path, [{"page_id": "page-uuid-a", "record_id": 736}])
    monkeypatch.setattr(notion_sync, "DEFAULT_SWEEP_CACHE", cache_path)

    with (
        patch("career.services.notion.notion_config", return_value=("token", "database")),
        patch(
            "notion_sync.resolve_page_by_record_id",
            return_value={"properties": {}},
        ) as resolve_page,
        patch(
            "notion_sync.extract_saved_property",
            return_value="Aplicação andamento",
        ),
    ):
        stage = notion_service.ensure_notion_record_stage_allows_automation("page-uuid-a")

    assert stage == "Aplicação andamento"
    resolve_page.assert_called_once_with("token", "database", 736)


def test_ensure_notion_record_stage_rejects_unresolvable_uuid(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(notion_sync, "DEFAULT_SWEEP_CACHE", tmp_path / "absente.json")
    with patch("career.services.notion.notion_config", side_effect=AssertionError("não deve acessar o Notion")):
        try:
            notion_service.ensure_notion_record_stage_allows_automation("page-uuid-unknown")
        except ValueError as exc:
            assert "Não foi possível confirmar o ID do registro Notion" in str(exc)
        else:
            raise AssertionError("expected ValueError for unresolvable record id")
