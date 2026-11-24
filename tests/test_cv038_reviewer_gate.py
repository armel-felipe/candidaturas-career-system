from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
import sys

from career.services.cv_content import _apply_defensible_portuguese_ats_keywords


ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from review_output import application_key, build_cv_review  # noqa: E402


def test_cv038_materializes_four_pt_variants_and_passes_real_docx_reviewer(tmp_path):
    cv038_keywords = [
        ("Scenario Analysis", "ifood_head_operacoes", "iFood — Head de Operações"),
        ("Operational Planning", "ifood_diretor_operacoes", "iFood — Diretor de Operações"),
        ("Process Improvement", "wehandle_head_operacoes", "wehandle — Head de Operações"),
        (
            "Team Leadership",
            "vivareal_planejamento_operacoes",
            "VivaReal — Gerente de Planejamento Comercial e Operações",
        ),
    ]
    keywords = [
        {
            "keyword": keyword,
            "prioridade": index,
            "experiencia_alvo": target,
            "bullet_sugerido": "utilizando",
            "origem": "DIRETO",
        }
        for index, (keyword, _experience_id, target) in enumerate(cv038_keywords, start=1)
    ]
    keywords.extend(
        {
            "keyword": keyword,
            "prioridade": index,
            "experiencia_alvo": "Experiência profissional",
            "bullet_sugerido": "utilizando",
            "origem": "DIRETO",
        }
        for index, keyword in enumerate(("Pricing", "Growth", "SQL", "S&OP"), start=5)
    )

    raw_experiences = [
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
        },
        {
            "id": "ifood_diretor_operacoes",
            "cargo": "Diretor de Operações",
            "empresa": "iFood",
            "periodo": "abr/2022 a mar/2024",
            "bullets": [
                "Liderei FieldOps, Meios de Pagamento e Novos Negócios.",
                "Conduzi o rito executivo mensal de S&OP.",
                "Ampliei a cobertura de 400 para 800 cidades.",
            ],
        },
        {
            "id": "ifood_head_operacoes",
            "cargo": "Head de Operações",
            "empresa": "iFood",
            "periodo": "nov/2018 a mar/2022",
            "bullets": [
                "Fui responsável por liveOps, pricing e decisões orientadas por growth.",
                "Planejei capacidade da frota com SQL.",
                "Gerei saving de R$70MM/ano com um simulador de nível de serviço.",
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
    experience_by_id = {item["id"]: item for item in raw_experiences}
    for keyword, experience_id, _target in cv038_keywords:
        source = experience_by_id[experience_id]
        materialized = _apply_defensible_portuguese_ats_keywords(
            source,
            [item for item in keywords if item["keyword"] == keyword],
        )
        source["bullets"] = materialized["bullets"]

    output_dir = tmp_path / "outputs"
    output_dir.mkdir()
    artifact_name = "felipe_armel_cv_operacoes_cv038_fixture.docx"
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
        "experiencias": raw_experiences,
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

    company = "CV038 Fixture Co"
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
    assert ats["score"] == 7.2, ats
    assert ats["level"] == "optimal", ats
    assert ats["missing_unexplained"] == 0, ats
    assert ats["covered_similar"] == 4, ats
    assert [item["coverage_class"] for item in report["top8_keywords"][:4]] == [
        "covered_similar",
        "covered_similar",
        "covered_similar",
        "covered_similar",
    ]
