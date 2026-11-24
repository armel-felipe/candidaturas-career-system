from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from career.services.cv_content import (
    _ENGLISH_ATS_CLAUSES,
    _ENGLISH_ATS_EXPERIENCE_SCOPE,
    _apply_defensible_english_ats_keywords,
    _english_ats_key,
)


ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from review_output import application_key, build_cv_review  # noqa: E402


CV042_KEYWORDS = [
    ("Strategic Planning", "vivareal_planejamento_operacoes", "VivaReal - Commercial Planning and Operations Manager"),
    ("Process Governance", "ifood_diretor_operacoes", "iFood - Director of Operations"),
    ("Executive Reporting", "ifood_diretor_operacoes", "iFood - Director of Operations"),
    ("Scenario Analysis", "ifood_head_operacoes", "iFood - Head of Operations"),
    ("Business Planning", "vivareal_planejamento_operacoes", "VivaReal - Commercial Planning and Operations Manager"),
    ("Financial Planning & Analysis (FP&A)", "ifood_diretor_operacoes", "iFood - Director of Operations"),
    ("Budget Management", "ifood_diretor_operacoes", "iFood - Director of Operations"),
    ("Market Intelligence", "trifil_inteligencia_comercial", "Scalina (Trifil) - Commercial Intelligence Coordinator"),
]

RAW_EXPERIENCES = [
    {
        "id": "wehandle_head_operacoes",
        "role": "Head of Operations",
        "company": "wehandle",
        "period": "May 2024 to Feb 2026",
        "bullets": [
            "Led support, CX, and back office for a 30-person team.",
            "Structured operating routines and service indicators.",
            "Raised gross margin to 15%.",
        ],
    },
    {
        "id": "ifood_diretor_operacoes",
        "role": "Director of Operations",
        "company": "iFood",
        "period": "Apr 2022 to Mar 2024",
        "bullets": [
            "Led FieldOps, Payments, and New Business.",
            "Ran the monthly executive S&OP cadence.",
            "Expanded coverage from 400 to 800 cities.",
        ],
    },
    {
        "id": "ifood_head_operacoes",
        "role": "Head of Operations",
        "company": "iFood",
        "period": "Nov 2018 to Mar 2022",
        "bullets": [
            "Owned liveOps, pricing, and growth decisions.",
            "Planned fleet capacity with SQL and Databricks.",
            "Generated R$70MM/year in savings with a service-level simulator.",
        ],
    },
    {
        "id": "vivareal_planejamento_operacoes",
        "role": "Commercial Planning and Operations Manager",
        "company": "VivaReal",
        "period": "May 2015 to Dec 2017",
        "bullets": [
            "Led commercial planning and SDR operations.",
            "Built daily conversion dashboards to manage the pipeline.",
            "Increased inbound conversion from 18% to 50%.",
        ],
    },
    {
        "id": "trifil_sop",
        "role": "S&OP and Production Planning Coordinator",
        "company": "Scalina (Trifil)",
        "period": "Jan 2010 to Sep 2014",
        "bullets": [
            "Coordinated integrated demand, capacity, and inventory planning.",
            "Structured the monthly S&OP cycle with manufacturing and commercial teams.",
            "Reduced out-of-stock and improved service level across the network.",
        ],
    },
    {
        "id": "trifil_inteligencia_comercial",
        "role": "Commercial Intelligence Coordinator",
        "company": "Scalina (Trifil)",
        "period": "Jan 2009 to Dec 2009",
        "bullets": [
            "Built commercial intelligence from channel and demand data.",
            "Consolidated pricing and market performance indicators.",
            "Supported the commercial plan with margin and volume analysis.",
        ],
    },
]


def test_cv042_all_eight_canonical_keywords_have_literal_english_clauses() -> None:
    for keyword, experience_id, _target in CV042_KEYWORDS:
        key = _english_ats_key(keyword)
        clause = _ENGLISH_ATS_CLAUSES.get(key)
        assert clause, f"missing English clause for {keyword}"
        assert keyword.casefold() in clause.casefold(), keyword
        assert experience_id in _ENGLISH_ATS_EXPERIENCE_SCOPE.get(key, set()), keyword


def test_cv042_materializes_eight_keywords_and_passes_real_docx_reviewer(tmp_path) -> None:
    keywords = [
        {
            "keyword": keyword,
            "prioridade": index,
            "experiencia_alvo": target,
            "bullet_sugerido": "utilizando",
            "origem": "DIRETO",
        }
        for index, (keyword, _experience_id, target) in enumerate(CV042_KEYWORDS, start=1)
    ]
    keywords.extend(
        {
            "keyword": keyword,
            "prioridade": index,
            "experiencia_alvo": "Professional experience",
            "bullet_sugerido": "utilizando",
            "origem": "DIRETO",
        }
        for index, keyword in enumerate(("Stakeholder Management", "Pricing", "Growth", "SQL"), start=9)
    )

    experiences = [dict(item) for item in RAW_EXPERIENCES]
    experience_by_id = {item["id"]: item for item in experiences}
    for keyword, experience_id, _target in CV042_KEYWORDS:
        source = experience_by_id[experience_id]
        materialized = _apply_defensible_english_ats_keywords(
            source,
            [item for item in keywords if item["keyword"] == keyword],
        )
        source["bullets"] = materialized["bullets"]

    output_dir = tmp_path / "outputs"
    output_dir.mkdir()
    artifact_name = "felipe_armel_cv_operations_cv042_fixture_en.docx"
    artifact = output_dir / artifact_name
    payload = {
        "metadata": {"language": "en"},
        "output_name": artifact_name,
        "candidate": {
            "name": "Felipe Armel Dias da Silva",
            "location": "Guarulhos, SP",
            "linkedin": "linkedin.com/in/felipearmel",
            "phone": "(11) 98674-8218",
            "email": "armelfelipe@gmail.com",
        },
        "summary": "Operations leader with experience in planning, customer operations, and continuous improvement.",
        "experiences": experiences,
        "education": ["MBA Corporate Strategy: BSP Business School São Paulo"],
        "stack": "Excel/VBA · SQL · Python · Databricks",
        "languages": ["Portuguese — Native", "English — Advanced"],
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

    company = "CV042 Fixture Co"
    role = "Operations Director"
    fit_map = {
        "empresa": company,
        "cargo": role,
        "idioma": "en",
        "gaps_sem_cobertura": [],
        "keywords_habilidade_ats": keywords,
    }
    registry = {
        "applications": [
            {
                "application_key": "__".join(application_key(company, role)),
                "cv_path": str(artifact.resolve()),
                "keyword_records": [],
            }
        ]
    }

    report = build_cv_review(
        artifact,
        fit_map,
        registry,
        ROOT / ".agents/skills/career-system/references/keyword_translation_registry.json",
        language="en",
    )

    ats = report["ats_policy"]["top8"]
    assert report["approved_for_delivery"] is True, report["blockers"]
    assert ats["score"] >= 6.2, ats
    assert ats["missing_unexplained"] == 0, ats
    assert ats["missing_unexplained_keywords"] == [], ats
