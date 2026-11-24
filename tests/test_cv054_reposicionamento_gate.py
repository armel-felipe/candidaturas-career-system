from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from career.services.cv_content import _apply_defensible_portuguese_ats_keywords


ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from review_output import application_key, build_cv_review  # noqa: E402


CV054_KEYWORDS = [
    ("Data-Driven Strategy", "ifood_diretor_operacoes", "iFood — Diretor de Operações"),
    ("Executive Presentations", "vivareal_planejamento_operacoes", "VivaReal — Gerente de Planejamento Comercial e Operações"),
    ("Storytelling", "ifood_diretor_operacoes", "iFood — Diretor de Operações"),
    ("Team Development", "vivareal_planejamento_operacoes", "VivaReal — Gerente de Planejamento Comercial e Operações"),
    ("Operational Governance", "ifood_diretor_operacoes", "iFood — Diretor de Operações"),
]

RAW_EXPERIENCES = [
    {
        "id": "ifood_diretor_operacoes",
        "cargo": "Diretor de Operações",
        "empresa": "iFood",
        "periodo": "abr/2022 a mar/2024",
        "bullets": [
            "Liderei FieldOps, Meios de Pagamento, pricing e Novos Negócios.",
            "Conduzi o rito executivo mensal de S&OP com foco em growth.",
            "Ampliei a cobertura de 400 para 800 cidades.",
        ],
    },
    {
        "id": "vivareal_planejamento_operacoes",
        "cargo": "Gerente de Planejamento Comercial e Operações",
        "empresa": "VivaReal",
        "periodo": "mai/2015 a dez/2017",
        "bullets": [
            "Estruturei processos e ritos de desenvolvimento de lideranças.",
            "Conectei planejamento comercial e operação.",
            "Elevei a conversão inbound de 18% para 50%.",
        ],
    },
]


def test_cv054_reposicionamento_keywords_materialize_and_pass_real_docx_reviewer(tmp_path) -> None:
    keywords = [
        {
            "keyword": keyword,
            "prioridade": index,
            "experiencia_alvo": target,
            "bullet_sugerido": "utilizando",
            "origem": "REPOSICIONAMENTO",
        }
        for index, (keyword, _experience_id, target) in enumerate(CV054_KEYWORDS, start=1)
    ]
    keywords.extend(
        {
            "keyword": keyword,
            "prioridade": index,
            "experiencia_alvo": "Experiência profissional",
            "bullet_sugerido": "utilizando",
            "origem": "DIRETO",
        }
        for index, keyword in enumerate(("Pricing", "Growth", "SQL", "S&OP"), start=6)
    )

    experiences = [dict(item) for item in RAW_EXPERIENCES]
    experience_by_id = {item["id"]: item for item in experiences}
    for keyword, experience_id, _target in CV054_KEYWORDS:
        source = experience_by_id[experience_id]
        materialized = _apply_defensible_portuguese_ats_keywords(
            source,
            [item for item in keywords if item["keyword"] == keyword],
        )
        source["bullets"] = materialized["bullets"]

    output_dir = tmp_path / "outputs"
    output_dir.mkdir()
    artifact_name = "felipe_armel_cv_operacoes_cv054_fixture.docx"
    artifact = output_dir / artifact_name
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
        "resumo": "Líder de operações com experiência em planejamento, atendimento e melhoria contínua.",
        "experiencias": experiences,
        "formacao": ["MBA Corporate Strategy: BSP Business School São Paulo"],
        "stack": "Excel/VBA · SQL · Python · Databricks",
        "idiomas": ["Português — Nativo", "Inglês — Avançado"],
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

    company = "CV054 Fixture Co"
    role = "Gerente de Operações"
    fit_map = {
        "empresa": company,
        "cargo": role,
        "idioma": "pt-BR",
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
        language="pt-BR",
    )

    ats = report["ats_policy"]["top8"]
    assert report["approved_for_delivery"] is True, report["blockers"]
    assert ats["score"] >= 6.2, ats
    assert ats["missing_unexplained"] == 0, ats
    assert ats["missing_unexplained_keywords"] == [], ats
