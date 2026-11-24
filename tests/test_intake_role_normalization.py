from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from career.services import intake
from career.services.job_text import normalize_job_title


ABBOTT_TITLE = (
    "Banco de Talentos (Vaga verificada)... Banco de Talentos - "
    "Gerência de Produto Pleno EPD"
)


class NormalizeJobTitleTests(unittest.TestCase):
    def test_removes_verification_badge_and_collapses_repeated_title(self) -> None:
        self.assertEqual(
            normalize_job_title("Banco de Talentos (Vaga verificada)... Banco de Talentos"),
            "Banco de Talentos",
        )

    def test_removes_badge_without_repetition(self) -> None:
        self.assertEqual(
            normalize_job_title("Analista de Dados (Vaga verificada)"),
            "Analista de Dados",
        )
        self.assertEqual(
            normalize_job_title("Head of Ops (Verified job) ... Head of Ops"),
            "Head of Ops",
        )

    def test_removes_badge_and_collapses_repetition_with_no_separator(self) -> None:
        self.assertEqual(
            normalize_job_title("Director, MTI COE (Vaga verificada)Director, MTI COE"),
            "Director, MTI COE",
        )
        self.assertEqual(
            normalize_job_title("Director, MTI COE Director, MTI COE"),
            "Director, MTI COE",
        )

    def test_preserves_legitimate_parentheses_and_hyphens(self) -> None:
        for title in (
            "Gerente (Backoffice)",
            "Gerente de Desenvolvimento de Negócios- Growth",
        ):
            with self.subTest(title=title):
                self.assertEqual(normalize_job_title(title), title)

    def test_is_idempotent_and_noop_for_clean_titles(self) -> None:
        for title in (ABBOTT_TITLE, "Gerente de Produto Pleno EPD", "  Head  de  Ops  "):
            cleaned = normalize_job_title(title)
            self.assertEqual(normalize_job_title(cleaned), cleaned)
        self.assertEqual(normalize_job_title("  Head  de  Ops  "), "Head de Ops")


class SavedJobHintsNormalizationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tempdir.cleanup)
        self.inbox = Path(self.tempdir.name)

    def test_saved_job_hint_role_is_normalized(self) -> None:
        saved_jobs = self.inbox / "linkedin_saved_jobs.json"
        saved_jobs.write_text(
            json.dumps(
                {
                    "jobs": [
                        {
                            "jobId": "4484750822",
                            "title": "Banco de Talentos (Vaga verificada)... Banco de Talentos",
                            "company": "Abbott Laboratories",
                            "location": "Brasil",
                            "url": "https://www.linkedin.com/jobs/view/4484750822/",
                        }
                    ]
                }
            ),
            encoding="utf-8",
        )
        with mock.patch.object(intake, "INBOX", self.inbox):
            hints = intake._saved_job_metadata_hints_for_url(
                "https://www.linkedin.com/jobs/view/4484750822/?trk=public_jobs"
            )
        self.assertEqual(hints["role"], "Banco de Talentos")
        self.assertEqual(hints["company"], "Abbott Laboratories")


class LinkedinJobIntakeRoleTests(unittest.TestCase):
    def test_from_linkedin_job_persists_normalized_role(self) -> None:
        tempdir = tempfile.TemporaryDirectory()
        self.addCleanup(tempdir.cleanup)
        description_path = Path(tempdir.name) / "job.md"
        description_path.write_text(
            "Empresa: Abbott Laboratories\nCargo: Banco de Talentos\n\n## Descrição da vaga\n\nTexto.",
            encoding="utf-8",
        )
        captured: dict[str, object] = {}

        def fake_start_intake(source, **_kwargs):
            captured["role"] = source.role
            return SimpleNamespace(application_id="local_test", fingerprint="fp")

        def fake_run_ready_pipeline(_state_store, **kwargs):
            captured["pipeline_role"] = kwargs.get("role")
            captured["extra_role"] = (kwargs.get("extra") or {}).get("role")
            return {"status": "ok"}

        with mock.patch.object(
            intake,
            "_run_command",
            return_value=(
                "",
                {
                    "company": "Abbott Laboratories",
                    "role": "Banco de Talentos (Vaga verificada)... Banco de Talentos",
                    "output_path": str(description_path),
                },
            ),
        ), mock.patch.object(
            intake, "_canonical_saved_path", return_value=description_path
        ), mock.patch.object(
            intake, "start_intake", side_effect=fake_start_intake
        ), mock.patch.object(
            intake.application_context_service,
            "paths_for",
            return_value=SimpleNamespace(job_description=description_path),
        ), mock.patch.object(
            intake, "_ensure_scoped_state_store", return_value=None
        ), mock.patch.object(
            intake, "_run_ready_pipeline", side_effect=fake_run_ready_pipeline
        ):
            intake.from_linkedin_job("https://www.linkedin.com/jobs/view/4484750822/")

        self.assertEqual(captured["role"], "Banco de Talentos")
        self.assertEqual(captured["pipeline_role"], "Banco de Talentos")
        self.assertEqual(captured["extra_role"], "Banco de Talentos")


if __name__ == "__main__":
    unittest.main()
