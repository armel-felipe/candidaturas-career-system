"""Regressão NOTION-013: título da captura precoce é `Empresa - Cargo`.

Defeito: `build_description_properties()` recebe `include_company_role=True` do
caminho de captura precoce (`create_description_record`) e, ainda assim, gravava
`title = role` — a flag fazia o oposto do próprio nome e divergia do padrão
dominante do tracker (`Empresa - Cargo`) e do caminho de update por FIT_MAP.

Decisão de produto registrada em 2026-11-24: captura precoce passa a compor
`Empresa - Cargo`; empresa ausente é erro explícito, nunca título reduzido.
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import notion_sync  # noqa: E402

SCHEMA = {"properties": {"Vaga": {"type": "title"}}}


def _title(properties: dict) -> str:
    return properties["Vaga"]["title"][0]["text"]["content"]


class DescriptionTitleTests(unittest.TestCase):
    def test_include_company_role_composes_company_and_role(self):
        properties = notion_sync.build_description_properties(
            SCHEMA,
            description="Descrição da vaga.",
            company="Impulso",
            role="Head de Operações",
            include_title=True,
            include_company_role=True,
        )

        self.assertEqual(_title(properties), "Impulso - Head de Operações")

    def test_include_company_role_without_company_is_blocked(self):
        with self.assertRaises(SystemExit):
            notion_sync.build_description_properties(
                SCHEMA,
                description="Descrição da vaga.",
                company="",
                role="Head de Operações",
                include_title=True,
                include_company_role=True,
            )

    def test_include_company_role_without_role_is_blocked(self):
        with self.assertRaises(SystemExit):
            notion_sync.build_description_properties(
                SCHEMA,
                description="Descrição da vaga.",
                company="Impulso",
                role="",
                include_title=True,
                include_company_role=True,
            )

    def test_update_path_title_is_unchanged(self):
        """`include_company_role=False` mantém `Empresa - Cargo` (update por FIT_MAP)."""
        properties = notion_sync.build_description_properties(
            SCHEMA,
            description="Descrição da vaga.",
            company="Concentrix",
            role="Diretor de Operações",
            include_title=True,
            include_company_role=False,
        )

        self.assertEqual(_title(properties), "Concentrix - Diretor de Operações")

    def test_create_description_record_dry_run_uses_company_and_role(self):
        """O caminho real de captura precoce publica `Empresa - Cargo` no payload."""
        with tempfile.TemporaryDirectory() as temporary_dir:
            job_description = Path(temporary_dir) / "job.md"
            job_description.write_text(
                "# Head de Operações\n\n"
                + ("Descrição substantiva da vaga com planejamento e liderança. " * 10),
                encoding="utf-8",
            )
            with mock.patch.object(notion_sync, "ensure_no_duplicate_create", return_value=[]), mock.patch.object(
                notion_sync, "discover_data_source_id", return_value="data-source"
            ), mock.patch.object(
                notion_sync, "retrieve_data_source", return_value=SCHEMA
            ):
                result = notion_sync.create_description_record(
                    "token",
                    "database",
                    job_description,
                    company="Impulso",
                    role="Head de Operações",
                    dry_run=True,
                )

        self.assertEqual(_title(result["page_create"]["properties"]), "Impulso - Head de Operações")


if __name__ == "__main__":
    unittest.main()
