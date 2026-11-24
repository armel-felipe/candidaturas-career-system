"""Runtime-mode gates shared by the direct bot and cellular CLI paths.

The project currently runs one Hermes profile directly.  The cellular
executor remains in the codebase for historical runs and an explicit future
reactivation, but it must never be selected implicitly by that profile.
"""

from __future__ import annotations

import os
from collections.abc import Mapping


DIRECT_PROFILE_NAME = "vagas_bot_01"
DIRECT_PROFILE_ID = "16f204534852"
CELLULAR_MODE = "cellular"
DIRECT_MODE = "direct"


def _env_value(env: Mapping[str, str] | None, key: str) -> str:
    source = env if env is not None else os.environ
    return str(source.get(key) or "").strip().casefold()


def is_direct_runtime(env: Mapping[str, str] | None = None) -> bool:
    """Return whether the current process must use the direct route.

    ``CAREER_RUNTIME_MODE=cellular`` is the only opt-in to the cellular
    executor.  The active bot profile is direct by default so an omitted mode
    cannot accidentally revive the historical cellular path.
    """

    mode = _env_value(env, "CAREER_RUNTIME_MODE")
    if mode == CELLULAR_MODE:
        return False
    if mode == DIRECT_MODE:
        return True
    if mode:
        raise ValueError(
            "unsupported CAREER_RUNTIME_MODE; use 'direct' or 'cellular'"
        )
    return _env_value(env, "CAREER_HERMES_PROFILE_NAME") == DIRECT_PROFILE_NAME or (
        _env_value(env, "CAREER_HERMES_PROFILE_ID") == DIRECT_PROFILE_ID
    )


def ensure_cellular_route_allowed(
    action: str, env: Mapping[str, str] | None = None
) -> None:
    """Fail closed before a cellular mutation in the direct runtime."""

    if not is_direct_runtime(env):
        return None
    operation = str(action or "mutation").strip() or "mutation"
    raise RuntimeError(
        "direct_runtime_cellular_route_disabled: "
        f"applications:{operation} is disabled in the bot01 direct runtime; "
        "use the scoped direct pipeline commands, or explicitly set "
        "CAREER_RUNTIME_MODE=cellular in a separately authorized deployment"
    )

