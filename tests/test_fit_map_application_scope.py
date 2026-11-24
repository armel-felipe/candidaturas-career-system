from __future__ import annotations

import hashlib

from career.services import fit_map
from career.services.database import Database
from career.services.persistence.application_repository import (
    ApplicationIdentity,
    ApplicationRepository,
)
from career.utils import write_json


def test_status_uses_registry_next_to_application_fit_map(monkeypatch, tmp_path):
    app_dir = tmp_path / ".career-state" / "applications_v2" / "app-scope"
    draft_path = app_dir / "fit_map.draft.json"
    fit_map_path = app_dir / "fit_map.json"
    job_path = app_dir / "job_description.md"
    registry_path = app_dir / "derived" / "keyword_ats_registry.json"
    write_json(draft_path, {})
    write_json(
        fit_map_path,
        {
            "cargo": "Head de Operações",
            "empresa": "Acme",
            "keywords_habilidade_ats": [{"keyword": "Governança Operacional"}],
        },
    )
    job_path.parent.mkdir(parents=True, exist_ok=True)
    job_path.write_text("Acme Head de Operações", encoding="utf-8")
    write_json(
        registry_path,
        {
            "applications": [
                {
                    "application_key": "acme__head_de_opera_es",
                    "keyword_records": [{"canonical": "Governança Operacional"}],
                }
            ]
        },
    )
    monkeypatch.setattr(fit_map, "KEYWORD_REGISTRY", tmp_path / "global-missing.json")
    monkeypatch.setattr(fit_map, "CAREER_STATE", tmp_path / ".career-state")
    monkeypatch.setattr(fit_map, "_fit_map_state_fingerprint_match", lambda *_args: True)

    result = fit_map.status(
        draft_path=draft_path,
        fit_map_path=fit_map_path,
        job_description_path=job_path,
    )
    guidance = fit_map.resume_guidance(
        draft_path=draft_path,
        fit_map_path=fit_map_path,
        job_description_path=job_path,
    )
    guard = fit_map.progress_guard(
        draft_path=draft_path,
        fit_map_path=fit_map_path,
        job_description_path=job_path,
    )

    assert result["keyword_registration"]["registered"] is True
    assert result["keyword_registration"]["path"] == str(registry_path)
    assert guidance["status"]["keyword_registration"]["path"] == str(registry_path)
    assert guidance["status"]["keyword_registration"]["registered"] is True
    assert guard["status"]["keyword_registration"]["path"] == str(registry_path)
    assert guard["status"]["keyword_registration"]["registered"] is True


def test_status_accepts_scoped_final_fit_map_provenance_without_legacy_state(
    monkeypatch, tmp_path
):
    """A canonical final FIT_MAP must not depend on a legacy state receipt."""
    app_dir = tmp_path / ".career-state" / "applications_v2" / "notion_626"
    draft_path = app_dir / "fit_map.draft.json"
    fit_map_path = app_dir / "fit_map.json"
    job_path = app_dir / "job_description.md"
    registry_path = app_dir / "derived" / "keyword_ats_registry.json"
    job_path.parent.mkdir(parents=True, exist_ok=True)
    job_path.write_text("# Sales Operations Sr. Manager\n\nEmpresa: 99\n", encoding="utf-8")
    job_fingerprint = hashlib.sha256(job_path.read_bytes()).hexdigest()
    write_json(draft_path, {})
    write_json(
        fit_map_path,
        {
            "cargo": "Sales Operations Sr. Manager",
            "empresa": "99 (DiDi)",
            "keywords_habilidade_ats": [{"keyword": "Sales Operations"}],
            "provenance": {
                "job_fingerprint": job_fingerprint,
                "candidate_facts_revision": "a" * 64,
                "draft_sha256": "b" * 64,
                "contract_version": "1",
                "produced_by_attempt": 1,
            },
        },
    )
    write_json(
        registry_path,
        {
            "applications": [
                {
                    "application_key": "99_didi__sales_operations_sr_manager",
                    "keyword_records": [{"canonical": "Sales Operations"}],
                }
            ]
        },
    )
    monkeypatch.setattr(fit_map, "KEYWORD_REGISTRY", tmp_path / "global-missing.json")
    monkeypatch.setattr(fit_map, "CAREER_STATE", tmp_path / ".career-state")

    result = fit_map.status(
        draft_path=draft_path,
        fit_map_path=fit_map_path,
        job_description_path=job_path,
    )

    assert result["fit_map"]["matches_active_job"] is True
    assert result["keyword_registration"]["registered"] is True
    assert result["next_required_step"] == "análise concluída"


def test_final_fit_map_without_draft_is_not_sent_back_to_template(monkeypatch, tmp_path):
    app_dir = tmp_path / ".career-state" / "applications_v2" / "app-scope"
    fit_map_path = app_dir / "fit_map.json"
    job_path = app_dir / "job_description.md"
    registry_path = app_dir / "derived" / "keyword_ats_registry.json"
    write_json(
        fit_map_path,
        {
            "cargo": "Head de Operações",
            "empresa": "Acme",
            "keywords_habilidade_ats": [{"keyword": "Governança Operacional"}],
        },
    )
    job_path.parent.mkdir(parents=True, exist_ok=True)
    job_path.write_text("Acme Head de Operações", encoding="utf-8")
    write_json(
        registry_path,
        {
            "applications": [
                {
                    "application_key": "acme__head_de_opera_es",
                    "keyword_records": [{"canonical": "Governança Operacional"}],
                }
            ]
        },
    )
    monkeypatch.setattr(fit_map, "KEYWORD_REGISTRY", tmp_path / "global-missing.json")
    monkeypatch.setattr(fit_map, "CAREER_STATE", tmp_path / ".career-state")
    monkeypatch.setattr(fit_map, "_fit_map_state_fingerprint_match", lambda *_args: True)

    result = fit_map.status(
        draft_path=app_dir / "fit_map.draft.json",
        fit_map_path=fit_map_path,
        job_description_path=job_path,
        registry_path=registry_path,
    )
    guard = fit_map.progress_guard(
        draft_path=app_dir / "fit_map.draft.json",
        fit_map_path=fit_map_path,
        job_description_path=job_path,
        registry_path=registry_path,
    )

    assert result["next_required_step"] == "análise concluída"
    assert guard["guard"] == "clear"
    assert guard["blocked"] is False


def test_status_does_not_report_filesystem_only_completion_as_canonical(tmp_path):
    database = Database(tmp_path / "control-plane" / "career.db")
    database.init_schema()
    ApplicationRepository(database).create_application(
        ApplicationIdentity(
            application_id="app-filesystem-only",
            company="Keeta",
            role="Sales Operations Manager",
            fingerprint="f" * 64,
        )
    )
    app_dir = tmp_path / ".career-state" / "applications_v2" / "app-filesystem-only"
    fit_map_path = app_dir / "fit_map.json"
    job_path = app_dir / "job_description.md"
    registry_path = app_dir / "derived" / "keyword_ats_registry.json"
    app_dir.mkdir(parents=True)
    job_path.write_text("Keeta Sales Operations Manager", encoding="utf-8")
    write_json(
        fit_map_path,
        {
            "cargo": "Sales Operations Manager",
            "empresa": "Keeta",
            "keywords_habilidade_ats": [{"keyword": "Sales Operations"}],
        },
    )
    write_json(
        registry_path,
        {
            "applications": [
                {
                    "application_key": "keeta__sales_operations_manager",
                    "keyword_records": [{"canonical": "Sales Operations"}],
                }
            ]
        },
    )

    result = fit_map.status(
        draft_path=app_dir / "fit_map.draft.json",
        fit_map_path=fit_map_path,
        job_description_path=job_path,
        registry_path=registry_path,
        application_id="app-filesystem-only",
        database=database,
    )

    assert result["fit_map"]["filesystem_ready"] is True
    assert result["canonical_projection"]["stage"] == "intake_pending"
    assert result["next_required_step"] == "save_job_description"
    assert result["canonical_ready"] is False
