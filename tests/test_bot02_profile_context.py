from pathlib import Path
import re


ROOT = Path(__file__).parents[1]


def _profile_value(config: str, pattern: str) -> str:
    match = re.search(pattern, config, re.MULTILINE)
    assert match is not None
    return match.group(1)


def _existing_profiles() -> list[tuple[str, str]]:
    profiles: list[tuple[str, str]] = []
    for base in ("hermes", "hermes/runtime"):
        for profile in ("vagas_bot_01", "vagas_bot_02"):
            path = ROOT / base / profile / "config.yaml"
            if path.is_file():
                profiles.append((f"{base}/{profile}", path.read_text(encoding="utf-8")))
    return profiles


def test_active_profiles_share_canonical_skill_context_and_runtime_invariants() -> None:
    """Profiles may tune `max_turns`, but the shared contract must hold.

    `hermes/vagas_bot_01` (profile) and `hermes/runtime/vagas_bot_01` (runtime
    root) carry different turn budgets by design after the direct-mode
    migration, so the test asserts the floor and the shared invariants instead
    of pinning a single number to every file.
    """
    profiles = _existing_profiles()
    assert profiles, "at least one Hermes profile config must exist"

    for name, config in profiles:
        assert int(_profile_value(config, r"^  max_turns:\s*(\d+)\s*$")) >= 32, name
        cap = int(_profile_value(config, r"^context_file_max_chars:\s*(\d+)\s*$"))
        assert cap >= (ROOT / "AGENTS.md").stat().st_size, name
        assert "/workspace/candidaturas/.agents/skills" in config, name
        assert _profile_value(config, r"^\s+tirith_enabled:\s*(\w+)\s*$") == "false", name

    canonical_skill = ROOT / ".agents/skills/processe-a-vaga/SKILL.md"
    assert canonical_skill.stat().st_size < 100_000
    assert not (
        ROOT
        / "hermes/vagas_bot_02/skills/software-development/processe-a-vaga"
    ).exists()
