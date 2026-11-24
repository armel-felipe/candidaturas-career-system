"""Regressão: existe apenas um runtime canônico.

O espelho `app/` foi removido do repositório em 2026-11-24 (saneamento): ele era
uma cópia defasada do projeto e podia ser confundida com um segundo runtime.
Este teste impede que a duplicata volte como fonte de deploy.
"""
from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMPOSE_FILES = (ROOT / "compose.yaml", ROOT / "deploy" / "hermes" / "compose.yaml")


class DuplicateRuntimeTests(unittest.TestCase):
    def test_app_runtime_is_not_tracked_and_is_ignored(self) -> None:
        ignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
        self.assertIn("\n/app/\n", f"\n{ignore}\n")
        self.assertFalse((ROOT / "app" / "README.md").exists())
        self.assertFalse((ROOT / "app" / "AGENTS.md").exists())

    def test_production_compose_has_no_app_runtime_mount(self) -> None:
        for path in COMPOSE_FILES:
            if not path.is_file():
                continue
            content = path.read_text(encoding="utf-8")
            for forbidden in (
                "/opt/agent-projects/candidaturas/app:/workspace/candidaturas",
                "/opt/agent-projects/candidaturas/app/src:",
                "/opt/agent-projects/candidaturas/app/scripts:",
            ):
                self.assertNotIn(forbidden, content, path)

    def test_canonical_skills_are_the_only_skill_source(self) -> None:
        for relative in ("career-system/SKILL.md", "processe-a-vaga/SKILL.md"):
            self.assertTrue((ROOT / ".agents" / "skills" / relative).is_file(), relative)
        mirrored = (
            list((ROOT / "app" / ".agents" / "skills").rglob("SKILL.md"))
            if (ROOT / "app" / ".agents").is_dir()
            else []
        )
        self.assertEqual(mirrored, [], "app/ must not mirror canonical skills")

    def test_reference_compose_declares_only_the_direct_bot(self) -> None:
        existing = [path for path in COMPOSE_FILES if path.is_file()]
        self.assertTrue(existing, "at least one canonical compose file must exist")
        for path in existing:
            content = path.read_text(encoding="utf-8")
            self.assertIn("CAREER_RUNTIME_MODE: direct", content, path)
            self.assertIn("vagas_bot_01", content, path)
            self.assertNotIn("vagas_bot_02", content, path)


if __name__ == "__main__":
    unittest.main()
