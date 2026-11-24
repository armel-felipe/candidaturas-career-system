from __future__ import annotations

import os
from hashlib import sha256
from pathlib import Path

from career.paths import ROOT


KNOWN_PROJECT_ROOTS = (
    Path("/opt/agent-projects/candidaturas"),
    Path("/workspace/candidaturas"),
)
PROFILE_NAMES = ("vagas_bot_01", "vagas_bot_02")
PROFILE_MOUNT_DIRS = frozenset({"outputs", "inbox", ".career-state"})


def current_profile_name() -> str | None:
    profile = str(os.environ.get("CAREER_HERMES_PROFILE_NAME") or "").strip()
    return profile if profile in PROFILE_NAMES else None


def canonical_artifact_path(
    path: Path,
    *,
    root: Path | None = None,
    profile_name: str | None = None,
    expected_hash: str | None = None,
) -> str:
    """Return a workspace-portable path for an artifact or review report."""

    workspace_root = (root or ROOT).expanduser().resolve()
    raw = Path(path).expanduser()
    relative = _relative_to_known_root(raw, workspace_root)
    if relative is None:
        return str(raw.resolve(strict=False))

    if profile_name in PROFILE_NAMES and _is_profile_mount(relative):
        candidate = _profile_relative_path(relative, profile_name)
        if expected_hash is None or _path_matches(workspace_root / candidate, expected_hash):
            return candidate.as_posix()

    if expected_hash is not None and not _path_matches(workspace_root / relative, expected_hash):
        archived = _find_archived_match(relative, root=workspace_root, expected_hash=expected_hash)
        if archived is not None:
            return archived.relative_to(workspace_root).as_posix()

    if _is_profile_mount(relative):
        selected = _select_profile_relative_path(
            relative,
            root=workspace_root,
            expected_hash=expected_hash,
        )
        if selected is not None:
            return selected
    return relative.as_posix()


def resolve_artifact_path(
    stored_path: str | Path,
    *,
    root: Path | None = None,
    expected_hash: str | None = None,
) -> Path:
    """Resolve a stored relative or foreign absolute path in this workspace."""

    workspace_root = (root or ROOT).expanduser().resolve()
    raw = Path(stored_path).expanduser()
    relative = _relative_to_known_root(raw, workspace_root)
    if relative is None:
        candidate = raw.resolve(strict=False)
        return _prefer_matching((candidate,), expected_hash) or candidate

    candidates: list[Path] = [workspace_root / relative]
    if _is_profile_mount(relative):
        candidates.extend(
            workspace_root / _profile_relative_path(relative, profile)
            for profile in PROFILE_NAMES
        )
    selected = _prefer_matching(candidates, expected_hash)
    if selected is not None:
        return selected
    archived = _find_archived_match(
        relative,
        root=workspace_root,
        expected_hash=expected_hash,
    )
    if archived is not None:
        return archived
    existing = [candidate.resolve() for candidate in candidates if candidate.is_file()]
    if existing:
        return existing[0]
    return (workspace_root / relative).resolve(strict=False)


def _relative_to_known_root(path: Path, workspace_root: Path) -> Path | None:
    if not path.is_absolute():
        return _safe_relative(path)
    absolute = path.resolve(strict=False)
    for candidate_root in _unique_paths([workspace_root, *KNOWN_PROJECT_ROOTS]):
        try:
            return _safe_relative(absolute.relative_to(candidate_root.resolve()))
        except ValueError:
            continue
    return None


def _safe_relative(path: Path) -> Path | None:
    if path.is_absolute() or ".." in path.parts:
        return None
    return path


def _is_profile_mount(relative: Path) -> bool:
    return bool(relative.parts) and relative.parts[0] in PROFILE_MOUNT_DIRS


def _profile_relative_path(relative: Path, profile_name: str) -> Path:
    if relative.parts[0] == ".career-state":
        return Path("workspaces") / profile_name / "state" / Path(*relative.parts[1:])
    return Path("workspaces") / profile_name / relative


def _select_profile_relative_path(
    relative: Path,
    *,
    root: Path,
    expected_hash: str | None,
) -> str | None:
    candidates: list[tuple[str, Path]] = [(relative.as_posix(), root / relative)]
    for profile in PROFILE_NAMES:
        candidate = _profile_relative_path(relative, profile)
        candidates.append((candidate.as_posix(), root / candidate))

    if expected_hash is not None:
        matching = [
            (name, path)
            for name, path in candidates
            if _path_matches(path, expected_hash)
        ]
        if matching:
            qualified = [item for item in matching if item[0].startswith("workspaces/")]
            return (qualified or matching)[0][0]
        archived = _find_archived_match(relative, root=root, expected_hash=expected_hash)
        if archived is not None:
            return archived.relative_to(root).as_posix()
    for name, path in candidates:
        if path.is_file():
            return name
    return None


def _prefer_matching(
    paths: tuple[Path, ...] | list[Path], expected_hash: str | None
) -> Path | None:
    existing = [path.resolve() for path in paths if path.is_file()]
    if expected_hash is not None:
        matching = [path for path in existing if _path_matches(path, expected_hash)]
        if matching:
            return matching[0]
        return None
    return existing[0] if existing else None


def _find_archived_match(
    relative: Path,
    *,
    root: Path,
    expected_hash: str | None,
) -> Path | None:
    if not expected_hash or not relative.name:
        return None
    search_roots = [
        root / "workspaces" / profile / "state"
        for profile in PROFILE_NAMES
    ]
    search_roots.extend(root / "workspaces" / profile / "outputs" for profile in PROFILE_NAMES)
    search_roots.append(root / "outputs")
    matches: list[Path] = []
    for search_root in search_roots:
        if not search_root.is_dir():
            continue
        matches.extend(
            path
            for path in search_root.rglob(relative.name)
            if path.is_file() and _path_matches(path, expected_hash)
        )
    if not matches:
        # A regenerated CV may have received a ``_v2``/``_v3`` filename while
        # the immutable artifact row still points at the original basename.
        # Search only generated document/report extensions, never the whole
        # workspace payload, and keep the hash as the identity check.
        extensions = {relative.suffix} if relative.suffix else {".docx", ".json"}
        for search_root in search_roots:
            if not search_root.is_dir():
                continue
            matches.extend(
                path
                for extension in extensions
                for path in search_root.rglob(f"*{extension}")
                if path.is_file() and _path_matches(path, expected_hash)
            )
    return sorted(matches, key=lambda path: str(path))[0].resolve() if matches else None


def _path_matches(path: Path, expected_hash: str) -> bool:
    if not path.is_file():
        return False
    digest = sha256()
    try:
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
    except OSError:
        return False
    return digest.hexdigest() == expected_hash


def _unique_paths(paths: list[Path]) -> list[Path]:
    result: list[Path] = []
    seen: set[str] = set()
    for path in paths:
        key = str(path.resolve(strict=False))
        if key not in seen:
            seen.add(key)
            result.append(path)
    return result
