from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from review_output import application_key, build_cv_review  # noqa: E402


def _review_with_languages(tmp_path, languages: list[str]) -> dict:
    output_dir = tmp_path / "outputs"
    output_dir.mkdir()
    artifact_name = "felipe_armel_cv_cv039_fixture.docx"
    payload = {
        "metadata": {"language": "pt-BR"},
        "output_name": artifact_name,
        "candidate": {
            "name": "Felipe Armel Dias da Silva",
            "location": "Guarulhos, SP",
            "linkedin": "linkedin.com/in/felipearmel",
            "phone": "(11) 98674-8218",
            "email": "armelfelipe@gmail.com",
        },
        "resumo": "Líder de operações com experiência em planejamento e atendimento.",
        "experiencias": [
            {
                "id": "wehandle_head_operacoes",
                "cargo": "Head de Operações",
                "empresa": "wehandle",
                "periodo": "maio/2024 a fev/2026",
                "bullets": [
                    "Liderei atendimento, experiência do cliente e back office.",
                    "Estruturei rotinas operacionais e indicadores.",
                    "Aumentei a margem bruta para 15%.",
                ],
            }
        ],
        "formacao": ["MBA Corporate Strategy: BSP Business School São Paulo"],
        "stack": "Excel/VBA · SQL · Python",
        "idiomas": languages,
    }
    content_path = tmp_path / "cv_content.json"
    content_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    env = {**os.environ, "CAREER_CV_CONTENT": str(content_path), "CAREER_OUTPUTS": str(output_dir)}
    subprocess.run(
        ["node", "scripts/docx/generate_custom_cv.js"],
        cwd=ROOT,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )

    company = "CV039 Fixture Co"
    role = "Gerente de Operações"
    fit_map = {
        "empresa": company,
        "cargo": role,
        "idioma": "pt-BR",
        "gaps_sem_cobertura": [],
        "keywords_habilidade_ats": [],
    }
    registry = {
        "applications": [
            {
                "application_key": "__".join(application_key(company, role)),
                "cv_path": str((output_dir / artifact_name).resolve()),
                "keyword_records": [],
            }
        ]
    }
    return build_cv_review(
        output_dir / artifact_name,
        fit_map,
        registry,
        ROOT / ".agents/skills/career-system/references/keyword_translation_registry.json",
        language="pt-BR",
    )


def _english_check(report: dict) -> dict:
    for item in report["minor_checks"]:
        if item["id"] == "english_advanced_not_fluent":
            return item
    raise AssertionError("english_advanced_not_fluent missing from minor_checks")


def test_colon_separator_passes_the_minor_check(tmp_path) -> None:
    report = _review_with_languages(tmp_path, ["Português — Nativo", "Inglês: Avançado"])

    check = _english_check(report)
    assert check["passed"] is True, check


@pytest.mark.parametrize("language_line", ["Inglês — Avançado", "Inglês: Avançado"])
def test_dash_and_colon_separators_both_pass(tmp_path, language_line) -> None:
    report = _review_with_languages(tmp_path, ["Português — Nativo", language_line])

    assert _english_check(report)["passed"] is True


@pytest.mark.parametrize("language_line", ["Inglês: Fluente", "Inglês — Fluente"])
def test_fluent_still_fails_the_minor_check(tmp_path, language_line) -> None:
    report = _review_with_languages(tmp_path, ["Português — Nativo", language_line])

    assert _english_check(report)["passed"] is False
