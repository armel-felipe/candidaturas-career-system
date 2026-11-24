# Telegram Cache Reviewer Round 2 Report

Date: 2026-09-01
Reviewer role: independent reviewer, round 2

## Decision

Status: APPROVED
Score: 100/100
Blockers: 0
Major issues: 0
Minor issues: 0

Reviewed commits:

- Base: `ff6dd19c7f97467fa27fb3f000825c5ce6ef0703`
- Initial fix: `8948126183b8cdd0077b41878907dfb83c0b0ced`
- Round 1 fix: `69ef4d39beb7685c59e7f8b6e7a683ff995cf65a`

Integration check: `69ef4d39beb7685c59e7f8b6e7a683ff995cf65a` includes `8948126183b8cdd0077b41878907dfb83c0b0ced` and descends from `ff6dd19c7f97467fa27fb3f000825c5ce6ef0703`. `git rev-list --ancestry-path --oneline ff6dd19c7f97467fa27fb3f000825c5ce6ef0703..69ef4d39beb7685c59e7f8b6e7a683ff995cf65a` returned:

```text
69ef4d3 fix: preserva protecao de symlink fora do cache telegram
8948126 fix: ignore telegram message cache in harness snapshot
```

## Evidence Reviewed

- `AGENTS.md`
- `docs/superpowers/specs/2026-09-01-autonomous-canonical-maintenance-design.md`
- `src/career/services/harness_runs.py`
- `scripts/telegram_harness_adapter.py`
- `tests/test_cell_workspace_safety.py`
- `.superpowers/loop-gauntlet/telegram-cache-executor-report.md`
- `git diff ff6dd19c7f97467fa27fb3f000825c5ce6ef0703..69ef4d39beb7685c59e7f8b6e7a683ff995cf65a`
- Focused RED reproduction against temporary archive of `8948126183b8cdd0077b41878907dfb83c0b0ced`
- GREEN test execution on current reviewed tree

## Requirement Review

1. Met. Ignore only lexical `.career-state/telegram/messages/` in protected snapshot.
   Evidence: `_protected_workspace_snapshot()` defines `ignored_roots` as `root / ".career-state" / "telegram" / "messages"` and checks `path.is_relative_to(ignored_root)`, not `resolved.is_relative_to(...)`, in `src/career/services/harness_runs.py:181-198`. The snapshot key is also lexical via `path.relative_to(root)`.

2. Met. Create, modify and remove files in that folder do not produce `unauthorized_workspace_changes`.
   Evidence: `test_cellular_harness_ignores_telegram_message_cache_mutations_and_hashing` creates, modifies and removes files under `.career-state/telegram/messages/` and asserts `status == "ok"` and no unauthorized workspace changes in `tests/test_cell_workspace_safety.py:2204-2250`.

3. Met. Existing unreadable files in that folder do not break `begin()` or `inspect()`.
   Evidence: `test_cellular_harness_tolerates_unreadable_existing_telegram_message_cache` monkeypatches `Path.read_bytes` to raise `PermissionError` for an existing cache message and asserts successful `begin()` plus `inspect()` with `status == "ok"` in `tests/test_cell_workspace_safety.py:2253-2288`. The broader cache mutation test also asserts no attempted reads under the ignored folder.

4. Met. Lexical paths outside `messages`, including symlinks outside `messages` pointing into cache, remain protected and block.
   Evidence: `test_cellular_harness_still_blocks_telegram_state_outside_message_cache` covers a normal protected sibling at `.career-state/telegram/delivery-state.json` in `tests/test_cell_workspace_safety.py:2342-2371`. `test_cellular_harness_blocks_symlink_outside_message_cache_even_when_target_is_inside` covers the symlink bypass in `tests/test_cell_workspace_safety.py:2374-2409`. Code evidence: the ignore check uses lexical `path.is_relative_to(...)`; therefore `.career-state/telegram/delivery-state.json` is not excluded even when `path.resolve()` points inside `messages/`.

5. Met. Other `.career-state`, `outputs` and database protections remain active.
   Evidence: production code still scans `(".career-state", "outputs")` and then adds `_protected_database_snapshot(root)` in `src/career/services/harness_runs.py:185-199`. Existing tests still cover global state, other applications, outputs, request controls, database writes, database corruption, Notion cache and schema changes in `tests/test_cell_workspace_safety.py:2028-2201` and `2291-2339`.

6. Met. No candidatura, FIT_MAP, provenance, SQLite, outputs or configs were altered by the reviewed diff.
   Evidence: `git diff --name-status ff6dd19c7f97467fa27fb3f000825c5ce6ef0703..69ef4d39beb7685c59e7f8b6e7a683ff995cf65a` shows only:

```text
A	.superpowers/loop-gauntlet/telegram-cache-executor-report.md
M	src/career/services/harness_runs.py
M	tests/test_cell_workspace_safety.py
```

7. Met. RED/GREEN demonstrates behavior and workspace suite did not regress.
   Evidence: I reproduced the RED behavior in a temporary archive of `8948126183b8cdd0077b41878907dfb83c0b0ced`: a symlink at `.career-state/telegram/delivery-state.json` pointing to `.career-state/telegram/messages/cached.json` returned `status == "ok"` and `unauthorized_workspace_changes == []`. On the reviewed tree, `PYTHONPATH=src .venv/bin/pytest -q tests/test_cell_workspace_safety.py -k 'telegram_message_cache or symlink_outside_message_cache or still_blocks_telegram_state'` returned `4 passed, 55 deselected`, and `PYTHONPATH=src .venv/bin/pytest -q tests/test_cell_workspace_safety.py` returned `59 passed in 8.87s`.

8. Met. API is preserved and compatible with project Python runtimes.
   Evidence: no public function/class signature changed in `src/career/services/harness_runs.py`; the change is internal to `_protected_workspace_snapshot()`. It continues using `pathlib.Path.is_relative_to`, already used in the pre-existing implementation and tests, so the runtime compatibility level is unchanged.

9. Met. Diff is minimal and does not create a symlink-following bypass.
   Evidence: round 2 changes from `8948126` to `69ef4d3` are limited to replacing resolved-path ignore logic with lexical path ignore logic and adding one regression test. The code still hashes protected symlink files through `_file_hash(path)`, but it no longer decides cache exemption from `path.resolve()`. The focused RED reproduction showed the old bypass; the new test blocks it.

10. Met. Executor report was not used as sufficient evidence.
    Evidence: I inspected the code and tests directly, ran the workspace suite, ran focused GREEN tests, checked commit ancestry, checked `git diff --check`, and reproduced the original symlink bypass in a temporary directory from `8948126`.

## Test Commands

```bash
PYTHONPATH=src .venv/bin/pytest -q tests/test_cell_workspace_safety.py
```

Result:

```text
59 passed in 8.87s
```

```bash
PYTHONPATH=src .venv/bin/pytest -q tests/test_cell_workspace_safety.py -k 'telegram_message_cache or symlink_outside_message_cache or still_blocks_telegram_state'
```

Result:

```text
4 passed, 55 deselected in 0.28s
```

```bash
git diff --check ff6dd19c7f97467fa27fb3f000825c5ce6ef0703..69ef4d39beb7685c59e7f8b6e7a683ff995cf65a
```

Result: clean.

## Findings

None.

## Notes

Current working tree had unrelated untracked paths before this report was written: `.superpowers/loop-gauntlet/telegram-cache-reviewer-report.md`, `app/core`, and `control-plane/authority.json.lock`. They are not part of the reviewed commit range and were not used as approval evidence.
