"""Regressão GUPY-002: rodapé canônico e contagem normalizada no validador Gupy.

Defeitos (roadmap `GUPY-002`):

1. `ITEM_RE` só encerra a história no próximo item (`N. Habilidade:`) ou no fim
   do arquivo, então o rodapé "Habilidades não selecionadas por falta de
   evidência distinta" do item 10 era absorvido pela história, inflando
   `actual_count` e reprovando com "declared N chars but actual count is M".
2. O validador comparava `declared_count` com o texto já colapsado, enquanto o
   gerador conta a string crua (com quebras de linha), produzindo divergência
   artificial de contagem.
"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from career.utils import ValidationFailure
from career.services import habilidades_chave

FOOTER = (
    "Habilidades não selecionadas por falta de evidência distinta:\n"
    "- Nenhuma."
)
SOURCE = "(Fonte: autoconhecimento.md:linhas 10-20)"


def _story(target: int = 620) -> str:
    text = (
        "Conduzi a reestruturação da operação, com redesenho de processos, "
        "repactuação de metas e implantação de rotina de acompanhamento semanal. "
    )
    while len(text) < target - len(SOURCE) - 60:
        text += "Reduzi o custo unitário e ampliei a cobertura do time. "
    text = text[: target - len(SOURCE) - 1].rstrip()
    return f"{text} {SOURCE}"


def _artifact(habits: list[str], declared: list[int], stories: list[str], footer: str = "") -> str:
    parts = ["Habilidades-chave para Diretor de Operações — Empresa X", "Modo: gupy", ""]
    for index, (habit, count, story) in enumerate(zip(habits, declared, stories), start=1):
        parts.extend(
            [
                f"{index}. Habilidade: {habit}",
                "Cargo: Diretor de Operações",
                "Empresa: Empresa X",
                f"História ({count} caracteres): {story}",
                "",
            ]
        )
    if footer:
        parts.append(footer)
    return "\n".join(parts) + "\n"


class GupyValidationBlocksTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary_dir.cleanup)
        self.root = Path(self.temporary_dir.name)

    def _validate(self, text: str) -> dict:
        habits = [f"Habilidade {index}" for index in range(1, 11)]
        artifact = self.root / "habilidades_gupy.md"
        artifact.write_text(text, encoding="utf-8")
        with mock.patch.object(habilidades_chave, "check_environment", return_value={"status": "ok"}), mock.patch.object(
            habilidades_chave, "_load_catalog", return_value=habits
        ):
            return habilidades_chave.validate_artifact(artifact, "gupy")

    def test_canonical_footer_after_item_10_does_not_inflate_story(self):
        """`Nenhuma.` no rodapé valida com 10 itens e sem mismatch de contagem."""
        habits = [f"Habilidade {index}" for index in range(1, 11)]
        stories = [_story() for _ in habits]
        text = _artifact(habits, [len(story) for story in stories], stories, footer=FOOTER)

        result = self._validate(text)

        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["items"], 10)

    def test_footer_with_gaps_is_preserved_and_not_counted(self):
        """Rodapé listando gaps também é seção, não história do item 10."""
        habits = [f"Habilidade {index}" for index in range(1, 11)]
        stories = [_story() for _ in habits]
        footer = "Habilidades não selecionadas por falta de evidência distinta:\n- Habilidade 11 — sem evidência distinta"
        text = _artifact(habits, [len(story) for story in stories], stories, footer=footer)

        result = self._validate(text)

        self.assertEqual(result["items"], 10)

    def test_internal_newline_does_not_create_count_mismatch(self):
        """Contagem crua do gerador e contagem normalizada são ambas aceitas."""
        habits = [f"Habilidade {index}" for index in range(1, 11)]
        stories = [_story() for _ in habits]
        stories[0] = stories[0].replace(" da operação,", " da \n operação,", 1)
        text = _artifact(habits, [len(story) for story in stories], stories)

        result = self._validate(text)

        self.assertEqual(result["status"], "ok")

    def test_normalized_declared_count_is_also_accepted(self):
        """Gerador que publica a contagem normalizada continua válido."""
        habits = [f"Habilidade {index}" for index in range(1, 11)]
        stories = [_story() for _ in habits]
        stories[0] = stories[0].replace(" da operação,", " da \n operação,", 1)
        normalized = [" ".join(story.split()) for story in stories]
        text = _artifact(habits, [len(story) for story in normalized], stories)

        result = self._validate(text)

        self.assertEqual(result["status"], "ok")

    def test_real_count_mismatch_still_fails_with_three_measures(self):
        """Aceitar cru e normalizado não pode afrouxar um erro real de contagem."""
        habits = [f"Habilidade {index}" for index in range(1, 11)]
        stories = [_story() for _ in habits]
        declared = [len(story) for story in stories]
        declared[3] = declared[3] - 40
        text = _artifact(habits, declared, stories)

        with self.assertRaises(ValidationFailure) as ctx:
            self._validate(text)

        message = str(ctx.exception)
        self.assertIn("item 4", message)
        self.assertIn("declared", message)
        self.assertIn("normalized", message)

    def test_story_without_footer_is_unchanged(self):
        """Caminho sem rodapé mantém o comportamento anterior."""
        habits = [f"Habilidade {index}" for index in range(1, 11)]
        stories = [_story() for _ in habits]
        text = _artifact(habits, [len(story) for story in stories], stories)

        self.assertEqual(self._validate(text)["items"], 10)


if __name__ == "__main__":
    unittest.main()
