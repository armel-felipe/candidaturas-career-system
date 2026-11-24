#!/usr/bin/env python3
"""Regressão: `update_from_fit_map` deve compor o título como `Empresa - Cargo`.

Defeito (2026-09-27, Concentrix/Notion 692): `update_from_fit_map` gravava
`title = role` e só caía para `Empresa - Cargo` quando o cargo vinha vazio,
apagando o nome da empresa do título da vaga em toda atualização. O
`create_from_fit_map` sempre compôs `Empresa - Cargo`, então create e update
divergiam e o update degradava o título de uma página já criada.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import notion_sync  # noqa: E402


def _run_update(tmp_path, monkeypatch, fit_map: dict) -> dict:
    job_description = tmp_path / "job.md"
    job_description.write_text(
        "# Head de Operações\n\n" + ("Descrição substantiva da vaga com planejamento e liderança. " * 8),
        encoding="utf-8",
    )
    fit_map_path = tmp_path / "fit_map.json"
    fit_map_path.write_text(json.dumps(fit_map), encoding="utf-8")
    update_calls = []

    monkeypatch.setattr(
        notion_sync,
        "extract_page_payload",
        lambda *_args: {
            "description": job_description.read_text(encoding="utf-8"),
            "source_url": "",
            "properties": {"Etapa Funil": {"type": "status", "text": "Fila Agente"}},
        },
    )
    monkeypatch.setattr(notion_sync, "retrieve_blocks", lambda *_args: [])
    monkeypatch.setattr(notion_sync, "discover_data_source_id", lambda *_args: "data-source")
    monkeypatch.setattr(
        notion_sync,
        "retrieve_data_source",
        lambda *_args: {"properties": {"Vaga": {"type": "title"}}},
    )
    monkeypatch.setattr(
        notion_sync,
        "update_page",
        lambda _token, page_id, payload: update_calls.append((page_id, payload)) or {"id": page_id},
    )
    monkeypatch.setattr(notion_sync, "append_blocks", lambda *_a, **_k: None)
    monkeypatch.setattr(notion_sync, "ensure_fit_map_matches_job_description", lambda *args: None)

    notion_sync.update_from_fit_map(
        "token",
        "database",
        "page-1",
        fit_map_path,
        job_description_path=job_description,
        append_summary=False,
    )
    return update_calls[0][1]


def test_update_from_fit_map_keeps_company_in_page_title(tmp_path, monkeypatch) -> None:
    payload = _run_update(
        tmp_path,
        monkeypatch,
        {
            "cargo": "Head de Operações",
            "empresa": "Dreamers.gr",
            "nota_aderencia": {"final": 5.0, "dimensoes": {}},
            "dor_central": "Conectar estratégia e execução.",
            "gaps_sem_cobertura": [],
            "keywords_habilidade_ats": [],
        },
    )

    title = payload["properties"]["Vaga"]["title"][0]["text"]["content"]
    assert title == "Dreamers.gr - Head de Operações"


def test_update_from_fit_map_falls_back_to_role_without_company(tmp_path, monkeypatch) -> None:
    payload = _run_update(
        tmp_path,
        monkeypatch,
        {
            "cargo": "Head de Operações",
            "empresa": "",
            "nota_aderencia": {"final": 5.0, "dimensoes": {}},
            "dor_central": "Conectar estratégia e execução.",
            "gaps_sem_cobertura": [],
            "keywords_habilidade_ats": [],
        },
    )

    title = payload["properties"]["Vaga"]["title"][0]["text"]["content"]
    assert title == "Head de Operações"
