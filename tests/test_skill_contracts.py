from __future__ import annotations

import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent


class ProcesseAVagaContractTests(unittest.TestCase):
    def test_main_skill_closes_only_the_base_package(self) -> None:
        text = (ROOT / ".agents/skills/processe-a-vaga/SKILL.md").read_text(
            encoding="utf-8"
        )

        self.assertIn("## Pacote-base", text)
        self.assertIn("## Pós-processamento", text)
        self.assertIn("core_package_sealed", text)
        self.assertIn("applications:resolve", text)
        self.assertIn("applications:reconcile", text)
        self.assertIn("application_id", text)
        self.assertNotIn("workflow_state.json` será escrito", text)
        self.assertNotIn("gerar FERAS automaticamente", text)
        self.assertNotIn("gerar carta automaticamente", text)
        self.assertNotIn("gerar habilidades Gupy automaticamente", text)

    def test_end_to_end_package_uses_direct_runtime_route(self) -> None:
        text = (ROOT / ".agents/skills/processe-a-vaga/SKILL.md").read_text(
            encoding="utf-8"
        )

        self.assertIn("Rota direta do pacote-base", text)
        self.assertIn("CAREER_RUNTIME_MODE=cellular", text)
        self.assertNotIn("applications:run --run-agent", text)
        self.assertNotIn("injetar provenance", text.casefold())

    def test_package_base_uses_scoped_direct_continuation(self) -> None:
        text = (ROOT / ".agents/skills/processe-a-vaga/SKILL.md").read_text(
            encoding="utf-8"
        )

        self.assertIn("intake:resume", text)
        self.assertIn("fit-map:finalize", text)
        self.assertIn("cv:deliver", text)
        self.assertIn("receipt direto", text)
        self.assertIn("sempre com o mesmo `application_id`", text)
        self.assertNotIn("plano serial", text.casefold())

    def test_governance_docs_agree_on_post_processing_boundary(self) -> None:
        agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
        career_system = (
            ROOT / ".agents/skills/career-system/SKILL.md"
        ).read_text(encoding="utf-8")

        for text in (agents, career_system):
            self.assertIn("core_package_sealed", text)
            self.assertIn("pós-processamento", text.casefold())
            self.assertIn("application_id", text)

    def test_post_processing_skills_use_explicit_application_scope(self) -> None:
        for relative_path in (
            ".agents/skills/feras-pitch/SKILL.md",
            ".agents/skills/habilidades-chave/SKILL.md",
            ".agents/skills/cover-letter/SKILL.md",
        ):
            text = (ROOT / relative_path).read_text(encoding="utf-8")
            self.assertIn("application_id", text)
            self.assertIn("create_post_artifact", text)
            self.assertNotIn("Use `.career-state/fit_map.json` como FIT_MAP ativo", text)


class EscritaHumanaContractTests(unittest.TestCase):
    """Protege a calibração local que impede corte de voz em texto de candidatura."""

    def setUp(self) -> None:
        self.text = (ROOT / ".agents/skills/escrita-humana/SKILL.md").read_text(
            encoding="utf-8"
        )

    def test_local_adaptation_is_declared(self) -> None:
        self.assertIn("## Adaptação local deste projeto", self.text)
        self.assertIn("Sincronização futura precisa preservar", self.text)

    def test_first_person_framing_rule_survives(self) -> None:
        self.assertIn("## Moldura em primeira pessoa", self.text)
        self.assertIn("teste do dono", self.text)
        self.assertIn(
            "Meu jeito de trabalhar começa pela decisão, não pela ferramenta",
            self.text,
        )

    def test_principles_do_not_reward_blind_shortening(self) -> None:
        self.assertIn("Menor edição que preserva a voz", self.text)
        self.assertIn("Empobrecer, não editar".casefold(), self.text.casefold())
        self.assertIn(
            "Imite o critério, não o tamanho do",
            self.text,
        )

    def test_checklist_has_framing_items(self) -> None:
        self.assertIn("**Moldura e proporção do corte**", self.text)
        self.assertIn("37.", self.text)
        self.assertIn("39.", self.text)


if __name__ == "__main__":
    unittest.main()
