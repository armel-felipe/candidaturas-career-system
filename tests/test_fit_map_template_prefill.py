"""Regressão FITMAP-005: template de draft nasce com o cargo literal do anúncio.

Defeito: `scripts/build_fit_map.py` grava `"[preencher cargo da vaga]"` no
template. O agente copia o título em title-case, o cargo deixa de ser literal e
`quality_report()` emite `role_not_literal_in_job_description`, bloqueando a
rota Notion. O caminho canônico (`intake` -> `fit_map.template`) já conhece o
título publicado, então o template passa a ser semeado com a identidade real.
"""
from __future__ import annotations

from pathlib import Path

from career.paths import ROOT
from career.services import applications_v2, fit_map
from career.utils import write_json

ROLE = "Head of Operations, LATAM"


def test_scoped_template_uses_literal_role_and_company():
    template = fit_map.scoped_draft_template(company="Impulso Soluções", role=ROLE)

    assert template["cargo"] == ROLE
    assert template["empresa"] == "Impulso Soluções"


def test_missing_identity_points_to_literal_copy():
    template = fit_map.scoped_draft_template()

    assert "preencher cargo da vaga" not in template["cargo"]
    assert "título exato" in template["cargo"]
    assert "preencher empresa da vaga" not in template["empresa"]


def test_template_cargo_does_not_trigger_role_warning(tmp_path: Path):
    job_description = tmp_path / "job.md"
    job_description.write_text(
        f"# {ROLE}\n\n" + ("Descrição substantiva da vaga com escopo e liderança. " * 10),
        encoding="utf-8",
    )
    draft_path = tmp_path / "fit_map.draft.json"
    write_json(draft_path, fit_map.scoped_draft_template(company="Impulso", role=ROLE))

    report = fit_map.quality_report(draft_path, job_description)
    codes = [warning.get("code") for warning in report["warnings"] if isinstance(warning, dict)]

    assert "role_not_literal_in_job_description" not in codes


def test_template_identity_from_payload_reads_active_job():
    company, role = fit_map.template_identity_from_payload(
        {"active_job": {"company": "Impulso", "role": ROLE}}
    )

    assert (company, role) == ("Impulso", ROLE)
    assert fit_map.template_identity_from_payload({}) == ("", "")


def test_analysis_request_seeds_scoped_template():
    job_path = ROOT / "inbox" / "job_descriptions" / "fixture.md"
    draft_path = ROOT / ".career-state" / "applications_v2" / "fixture" / "fit_map.draft.json"
    request = applications_v2._analysis_request(
        {"company": "Impulso", "role": ROLE, "title": ROLE},
        {"job_description": job_path, "fit_map_draft": draft_path},
    )

    assert request["draft_template"]["cargo"] == ROLE
    assert request["draft_template"]["empresa"] == "Impulso"
