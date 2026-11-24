import importlib.util
from pathlib import Path

import pytest


SCRIPT_PATH = Path(__file__).parents[1] / "scripts" / "notion_sync.py"
SPEC = importlib.util.spec_from_file_location("notion_sync_under_test", SCRIPT_PATH)
assert SPEC and SPEC.loader
notion_sync = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(notion_sync)


def test_text_to_blocks_preserves_all_paragraphs_by_default() -> None:
    text = "\n\n".join(f"Resposta {index}" for index in range(15))

    blocks = notion_sync._text_to_blocks(text)

    assert len(blocks) == 15
    assert "Resposta 14" in notion_sync.block_text(blocks[-1])


def test_extra_memory_blocks_preserves_all_items(tmp_path: Path) -> None:
    artifact = tmp_path / "qa.md"
    artifact.write_text(
        "\n\n".join(f"Pergunta {index}: resposta {index}" for index in range(11)),
        encoding="utf-8",
    )

    blocks = notion_sync.extra_memory_blocks(extra_artifacts=[artifact])
    rendered = "\n".join(notion_sync.block_text(block) for block in blocks)

    for index in range(11):
        assert f"Pergunta {index}: resposta {index}" in rendered


def test_text_to_blocks_reports_explicit_limit_instead_of_dropping_content() -> None:
    text = "\n\n".join(f"Item {index}" for index in range(3))

    with pytest.raises(ValueError, match="exceeds max_blocks=2"):
        notion_sync._text_to_blocks(text, max_blocks=2)


def test_append_blocks_rejects_more_than_notion_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    captured = {}

    def fake_request(method, url, token, payload, **kwargs):
        captured.update({"method": method, "url": url, "payload": payload})
        return {"results": []}

    monkeypatch.setattr(notion_sync, "request", fake_request)

    with pytest.raises(ValueError, match="maximum of 100 children"):
        notion_sync.append_blocks("token", "page", [{}] * 101)

    assert captured == {}
