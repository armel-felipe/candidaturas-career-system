from __future__ import annotations

import os
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".agents" / "skills" / "processe-a-vaga" / "SKILL.md"


def test_processe_a_vaga_declares_direct_mode_precedence_and_route():
    text = SKILL.read_text(encoding="utf-8")

    assert "modo operacional ativo:" in text.casefold()
    assert "bot único direto" in text.casefold()
    assert "CAREER_RUNTIME_MODE=cellular" in text
    assert "Rota direta do pacote-base" in text
    assert "applications:run --run-agent" not in text


def test_bot01_profile_is_direct_by_default(monkeypatch: pytest.MonkeyPatch):
    from career.services.runtime_mode import is_direct_runtime

    monkeypatch.setenv("CAREER_HERMES_PROFILE_NAME", "vagas_bot_01")
    monkeypatch.delenv("CAREER_RUNTIME_MODE", raising=False)

    assert is_direct_runtime()


def test_explicit_direct_mode_is_direct_for_any_profile(monkeypatch: pytest.MonkeyPatch):
    from career.services.runtime_mode import is_direct_runtime

    monkeypatch.setenv("CAREER_HERMES_PROFILE_NAME", "other-profile")
    monkeypatch.setenv("CAREER_RUNTIME_MODE", "direct")

    assert is_direct_runtime()


def test_explicit_cellular_mode_is_not_direct(monkeypatch: pytest.MonkeyPatch):
    from career.services.runtime_mode import is_direct_runtime

    monkeypatch.setenv("CAREER_HERMES_PROFILE_NAME", "vagas_bot_01")
    monkeypatch.setenv("CAREER_RUNTIME_MODE", "cellular")

    assert not is_direct_runtime()


def test_cellular_mutation_is_blocked_before_executor_in_direct_mode(monkeypatch: pytest.MonkeyPatch):
    from career.services.runtime_mode import ensure_cellular_route_allowed

    monkeypatch.setenv("CAREER_HERMES_PROFILE_NAME", "vagas_bot_01")
    monkeypatch.delenv("CAREER_RUNTIME_MODE", raising=False)

    with pytest.raises(RuntimeError, match="direct_runtime_cellular_route_disabled"):
        ensure_cellular_route_allowed("plan")


def test_explicit_cellular_mode_allows_cellular_mutation(monkeypatch: pytest.MonkeyPatch):
    from career.services.runtime_mode import ensure_cellular_route_allowed

    monkeypatch.setenv("CAREER_HERMES_PROFILE_NAME", "vagas_bot_01")
    monkeypatch.setenv("CAREER_RUNTIME_MODE", "cellular")

    assert ensure_cellular_route_allowed("run") is None


def test_cli_blocks_plan_before_constructing_cellular_executor(monkeypatch: pytest.MonkeyPatch):
    from career import cli

    errors: list[str] = []
    monkeypatch.setenv("CAREER_HERMES_PROFILE_NAME", "vagas_bot_01")
    monkeypatch.delenv("CAREER_RUNTIME_MODE", raising=False)
    monkeypatch.setattr(cli, "_dump_error", lambda exc: errors.append(str(exc)))
    monkeypatch.setattr(
        cli,
        "CellExecutor",
        lambda *args, **kwargs: pytest.fail("cellular executor must not be constructed"),
    )

    code = cli.main(
        [
            "applications",
            "plan",
            "--application-id",
            "app-runtime-035",
            "--deliverable",
            "cv",
        ]
    )

    assert code == 1
    assert errors and "direct_runtime_cellular_route_disabled" in errors[0]


def test_runtime_mode_does_not_leak_environment_changes(monkeypatch: pytest.MonkeyPatch):
    from career.services.runtime_mode import is_direct_runtime

    monkeypatch.delenv("CAREER_RUNTIME_MODE", raising=False)
    monkeypatch.delenv("CAREER_HERMES_PROFILE_NAME", raising=False)
    before = dict(os.environ)

    is_direct_runtime()

    assert dict(os.environ) == before


def test_direct_deployment_profiles_declare_runtime_mode():
    compose_paths = [
        ROOT / "compose.yaml",
        ROOT / "deploy" / "hermes" / "compose.yaml",
    ]
    existing = [path for path in compose_paths if path.is_file()]
    assert existing, "at least one canonical compose file must exist"
    for path in existing:
        assert "CAREER_RUNTIME_MODE: direct" in path.read_text(encoding="utf-8"), path
