from __future__ import annotations

import pytest

from career.services import maintenance


@pytest.mark.parametrize(
    "path",
    [
        "src/career/services/notion.py",
        ".agents/skills/career-fit-analysis/SKILL.md",
        "hermes-src/hermes/gateway.py",
        "scripts/notion_sync.py",
        "scripts/review_output.py",
    ],
)
def test_allowlist_accepts_canonical_paths(path: str) -> None:
    assert maintenance._normalise_relative_path(path) == path


@pytest.mark.parametrize(
    "path",
    [
        "scripts/other_script.py",
        "scripts/notion_sync_extra.py",
        "scripts/review_output_backup.py",
        "app/src/career/services/notion.py",
        "tests/test_notion_sync.py",
    ],
)
def test_allowlist_rejects_paths_outside_canonical_files(path: str) -> None:
    with pytest.raises(ValueError, match="outside canonical maintenance allowlist"):
        maintenance._normalise_relative_path(path)


def test_allowlist_rejects_traversal_into_allowlisted_script() -> None:
    with pytest.raises(ValueError, match="invalid maintenance path"):
        maintenance._normalise_relative_path("scripts/notion_sync.py/../review_output.py")


def test_only_the_two_scripts_are_allowlisted_by_exact_path() -> None:
    assert maintenance.CANONICAL_FILES == (
        "scripts/notion_sync.py",
        "scripts/review_output.py",
    )
    assert not any(prefix.startswith("scripts/") for prefix in maintenance.CANONICAL_PREFIXES)
