# STRUCTURE-001/RUNTIME-036 Workspace Hygiene and Runtime Triage Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the project structure gate ignore isolated Hermes snapshots and close the undefined runtime placeholder only after deterministic direct-bot01 triage proves there is no reproducible runtime defect.

**Architecture:** Keep the canonical source scan strict for project files while adding only the two known Hermes snapshot directory names to the existing ignored-parts boundary. For `RUNTIME-036`, use the existing diagnostic/strict gates and the direct-mode contract as the evidence surface; if all pass and no runtime symptom is reproducible, mark the placeholder `SUPERSEDED` with the triage decision rather than adding speculative runtime code.

**Tech Stack:** Python, pytest, existing project structure validator, runtime diagnosis/verification commands, roadmap and loop-gauntlet report.

**Spec:** `docs/roadmap.md` items `STRUCTURE-001` and `RUNTIME-036`.

## Global Constraints

- Preserve all unrelated dirty-worktree changes, especially Hermes source and backup trees.
- Do not delete, move, reset, clean, or overwrite the Hermes snapshots.
- The active operational runtime is only direct `vagas_bot_01`; do not start, select, or validate `vagas_bot_02` as an execution target.
- The structure validator must continue rejecting Windows scripts in canonical project source while ignoring only the named Hermes snapshots.
- `RUNTIME-036` may be marked `SUPERSEDED` only with fresh diagnosis, strict runtime verification, direct-mode evidence, and a recorded decision.
- Update the roadmap only after loop-gauntlet and QA evidence are persisted.

## Review Focus

- A `.ps1` in canonical `scripts/` must remain rejected after adding snapshot exclusions.
- `.ps1` files nested under both Hermes snapshot roots must no longer fail the structure gate.
- The two snapshot names must cover nested backup copies without broadening the ignore rule to arbitrary directories.
- Runtime triage must distinguish the non-authoritative compatibility pointer from the SQLite/direct runtime authority.
- A passing strict runtime gate must not be converted into a speculative code change merely to close the placeholder.

### Task 1: Isolate the Hermes snapshots from structure scanning

**Files:**
- Modify: `scripts/validate_project_structure.py` in `IGNORED_PARTS`.
- Test: `tests/test_project_structure.py` existing validator tests plus a focused regression if needed.

**Interfaces:**
- Consumes: the existing `iter_files()` and `.ps1` scan behavior.
- Produces: `validate_project_structure.main() == 0` in the current workspace while preserving canonical-source checks.

- [x] Run the existing structure tests and `npm run validate:structure` to capture the RED failure.
- [x] Add a focused assertion that the exact Hermes snapshot directory names are ignored.
- [x] Implement the minimal two-name ignore-list change; do not ignore generic `hermes*` patterns.
- [x] Run structure tests and verify the canonical-source negative test still fails when a forbidden script is present in a non-ignored root.

### Task 2: Triage and close the undefined direct-runtime placeholder

**Files:**
- Create: `.superpowers/loop-gauntlet/structure001-runtime036-report.md`.
- Inspect: `runtime:diagnose`, `local:strict:doctor`, `runtime:verify -- --strict`, direct-mode declarations, and existing `RUNTIME-033`/`RUNTIME-035` entries.
- Modify: `docs/roadmap.md` only after evidence, changing `RUNTIME-036` to `SUPERSEDED` if the no-defect decision is confirmed.

**Interfaces:**
- Consumes: the existing runtime diagnostic and strict verification commands.
- Produces: a persisted triage report stating the tested flow, runtime, result, and decision; no production runtime code unless a real blocker appears.

- [x] Run diagnosis and strict gates, recording compact status/authority evidence.
- [x] Re-run the direct-mode route guard/verification relevant to the active bot and confirm no new runtime blocker.
- [x] If all gates pass, record `RUNTIME-036` as `SUPERSEDED` by the already-covered direct runtime contracts; if any gate fails, stop the closure and create a focused failing test for the real defect.

### Task 3: Loop gauntlet, QA, and roadmap closure

**Files:**
- Modify: `.superpowers/sdd/2026-09-23-structure001-runtime036-loop-gauntlet/progress.md`.
- Modify: `docs/roadmap.md` items `STRUCTURE-001` and `RUNTIME-036`.
- Create: `.superpowers/loop-gauntlet/structure001-runtime036-report.md`.

**Interfaces:**
- Consumes: the green structure validator and the runtime triage decision.
- Produces: repeatable 5-round gauntlet, focused QA results, final self-review, and synchronized roadmap states.

- [x] Run five structure-validation rounds and prove stable zero blockers.
- [x] Run five runtime triage rounds and prove stable strict/direct results.
- [x] Run focused tests, `py_compile`, `npm run validate:structure`, `npm run runtime:verify -- --strict`, `npm run local:strict:doctor`, and scoped `git diff --check`.
- [x] Run the repository test command, record unrelated baseline failures separately, and do not claim a fully green repository if it remains red.
- [x] Perform a separate self-review and update the roadmap with exact evidence and report path.
