from __future__ import annotations

import json
import sys
from pathlib import Path

from career.services import notion as notion_service


ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import notion_sync  # noqa: E402


APPLICATION_ID = "local_20261111T120000_000000_direct_flow_fixture"


def _application_base(base: Path) -> Path:
    return base / "applications_v2"


def _build_application_dir(base: Path) -> Path:
    app_dir = _application_base(base) / APPLICATION_ID
    app_dir.mkdir(parents=True)
    (app_dir / "fit_map.json").write_text(
        json.dumps(
            {
                "empresa": "Fixture Co",
                "cargo": "Operations Director",
                "idioma": "en",
                "keywords_para_ats": ["Operations", "S&OP"],
                "gaps_sem_cobertura": ["FP&A certification"],
                "keywords_habilidade_ats": [
                    {"keyword": "Operations", "prioridade": 1},
                    {"keyword": "S&OP", "prioridade": 2},
                ],
            }
        ),
        encoding="utf-8",
    )
    (app_dir / "cv_content.json").write_text(
        json.dumps(
            {
                "metadata": {"language": "en"},
                "output_name": "felipe_armel_cv_operations_direct_flow_en.docx",
            }
        ),
        encoding="utf-8",
    )
    (app_dir / "cv_review_report.json").write_text(
        json.dumps(
            {
                "kind": "cv_review",
                "artifact": "outputs/felipe_armel_cv_operations_direct_flow_en.docx",
                "approved_for_delivery": True,
                "blockers": [],
                "top8_keywords": [
                    {"keyword": "Operations", "covered": True, "coverage_class": "covered_exact"},
                    {"keyword": "S&OP", "covered": True, "coverage_class": "covered_similar"},
                    {"keyword": "FP&A", "covered": False, "coverage_class": "declared_gap"},
                ],
            }
        ),
        encoding="utf-8",
    )
    (app_dir / "polish_review.json").write_text(
        json.dumps({"approval_blockers": []}), encoding="utf-8"
    )
    (app_dir / "delivery_receipt.json").write_text(
        json.dumps({"status": "delivered", "channel": "onedrive"}), encoding="utf-8"
    )
    (app_dir / "state.json").write_text(
        json.dumps({"stage": "cv_delivered", "required_cv_language": "en"}),
        encoding="utf-8",
    )
    return app_dir


def test_derive_governance_fields_from_canonical_artifacts(tmp_path) -> None:
    app_dir = _build_application_dir(tmp_path)
    values = notion_service.derive_governance_service_fields(app_dir)

    assert values["service_final_cv_language"] == "en"
    assert values["service_required_cv_language"] == "en"
    assert values["service_review_status"] == "approved"
    assert values["service_covered_top8_keywords"] == ["Operations", "S&OP"]
    assert values["service_declared_gap_keywords"] == ["FP&A"]
    assert values["service_final_artifact"] == "felipe_armel_cv_operations_direct_flow_en.docx"
    assert values["service_stage"] == "cv_delivered"
    assert "service_review_blockers" not in values


def test_enrich_fit_map_fills_missing_service_keys_only(tmp_path) -> None:
    app_dir = _build_application_dir(tmp_path)
    fit_map_path = app_dir / "fit_map.json"
    fit_map = json.loads(fit_map_path.read_text(encoding="utf-8"))
    fit_map["service_review_status"] = "blocked"  # harness value must win

    enriched = notion_service.enrich_fit_map_governance(
        fit_map, fit_map_path=fit_map_path, app_v2_dir=_application_base(tmp_path)
    )

    assert enriched["service_review_status"] == "blocked"
    assert enriched["service_final_cv_language"] == "en"
    assert enriched["service_final_artifact"].endswith("_en.docx")
    assert fit_map.get("service_final_cv_language") is None


def test_governance_field_values_populate_the_notion_properties(tmp_path) -> None:
    app_dir = _build_application_dir(tmp_path)
    fit_map_path = app_dir / "fit_map.json"
    fit_map = notion_service.enrich_fit_map_governance(
        json.loads(fit_map_path.read_text(encoding="utf-8")),
        fit_map_path=fit_map_path,
        app_v2_dir=_application_base(tmp_path),
    )

    values = notion_sync.governance_field_values(fit_map)

    for logical_name in (
        "required_cv_language",
        "final_cv_language",
        "review_status",
        "covered_keywords",
        "declared_gap_keywords",
        "final_artifact",
        "final_state",
        "keywords",
        "gaps",
    ):
        assert str(values.get(logical_name) or "").strip(), logical_name
    assert values["review_status"] == "approved"
    assert values["final_state"] == "cv_delivered"


def test_local_governance_values_resolve_by_application_id(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    app_dir = _build_application_dir(tmp_path / ".career-state")

    class StubNotionService:
        enrich_fit_map_governance = staticmethod(notion_service.enrich_fit_map_governance)

        @staticmethod
        def resolve_application_id_for_page(page_id, record_id=None):
            return APPLICATION_ID

    monkeypatch.setattr(notion_sync, "_career_notion_service", lambda: StubNotionService)

    values = notion_sync._local_governance_values(
        99999, Path(".career-state") / "applications_v2", "page-uuid-fixture"
    )

    assert values["final_artifact"].endswith("_en.docx")
    assert values["final_state"] == "cv_delivered"
    assert (app_dir / "fit_map.json").is_file()
