from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from career.services import intake
from career.services.job_text import html_to_job_text


ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from notion_sync import job_description_heading  # noqa: E402


GUPY_HTML = """
<div class="job-description">
  <h2>Descrição da vaga</h2>
  <p>Buscamos <strong>Gerente de Logística</strong> para a operação.</p>
  <h2>Responsabilidades e atribuições</h2>
  <ul>
    <li>Liderar o time de <em>transportes</em>.</li>
    <li>Reduzir custo por entrega.</li>
  </ul>
  <h2>Requisitos e qualificações</h2>
  <p>Experiência em <span style="font-weight:700">supply chain</span>.</p>
  <script>window.tracking = {"x": 1};</script>
  <style>.foo { color: red; }</style>
  <h2>Informações adicionais</h2>
  <p>Benefícios &amp; plano de carreira.</p>
</div>
"""


class HtmlToJobTextTests(unittest.TestCase):
    def test_strips_markup_and_preserves_sections(self) -> None:
        text = html_to_job_text(GUPY_HTML)
        self.assertNotIn("<", text)
        self.assertNotIn("tracking", text)
        self.assertNotIn("color: red", text)
        for heading in (
            "## Descrição da vaga",
            "## Responsabilidades e atribuições",
            "## Requisitos e qualificações",
            "## Informações adicionais",
        ):
            self.assertIn(heading, text)
        self.assertIn("- Liderar o time de transportes.", text)
        self.assertIn("Gerente de Logística", text)
        self.assertIn("Benefícios & plano de carreira.", text)

    def test_is_idempotent(self) -> None:
        once = html_to_job_text(GUPY_HTML)
        self.assertEqual(html_to_job_text(once), once)

    def test_plain_text_is_unchanged(self) -> None:
        plain = "Portal: gupy.io\nCargo: Gerente de Logística\n\nDescrição livre."
        self.assertEqual(html_to_job_text(plain), plain)


class UrlIntakeCleanupTests(unittest.TestCase):
    def test_from_url_persists_clean_description(self) -> None:
        tempdir = tempfile.TemporaryDirectory()
        self.addCleanup(tempdir.cleanup)
        extracted = Path(tempdir.name) / "gupy_job.md"
        extracted.write_text(
            "Portal: gupy.io\nEmpresa: Vero\nCargo: Gerente de Logística\n\n" + GUPY_HTML,
            encoding="utf-8",
        )
        captured: dict[str, object] = {}

        def fake_start_intake(source, **_kwargs):
            captured["text"] = source.text
            captured["role"] = source.role
            return SimpleNamespace(application_id="local_test", fingerprint="fp")

        def fake_run_ready_pipeline(_state_store, **kwargs):
            captured["pipeline_role"] = kwargs.get("role")
            return {"status": "ok"}

        with mock.patch.object(
            intake,
            "_run_command",
            return_value=(
                "",
                {
                    "company": "Vero",
                    "role": "Gerente de Logística",
                    "output_path": str(extracted),
                },
            ),
        ), mock.patch.object(
            intake, "start_intake", side_effect=fake_start_intake
        ), mock.patch.object(
            intake.application_context_service,
            "paths_for",
            return_value=SimpleNamespace(job_description=extracted),
        ), mock.patch.object(
            intake, "_ensure_scoped_state_store", return_value=None
        ), mock.patch.object(
            intake, "_run_ready_pipeline", side_effect=fake_run_ready_pipeline
        ):
            intake.from_url(
                url="https://vero.gupy.io/jobs/123",
                company="Vero",
                role="Gerente de Logística",
            )

        persisted = str(captured["text"])
        self.assertNotIn("<h2>", persisted)
        self.assertNotIn("<p>", persisted)
        self.assertIn("## Descrição da vaga", persisted)
        self.assertEqual(captured["role"], "Gerente de Logística")
        self.assertEqual(captured["pipeline_role"], "Gerente de Logística")

        description_path = Path(tempdir.name) / "job_description.md"
        description_path.write_text(persisted, encoding="utf-8")
        self.assertEqual(
            job_description_heading(description_path.read_text(encoding="utf-8")),
            "Cargo: Gerente de Logística",
        )


if __name__ == "__main__":
    unittest.main()
