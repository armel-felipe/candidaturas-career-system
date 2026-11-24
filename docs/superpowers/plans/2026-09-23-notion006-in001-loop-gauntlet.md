# NOTION-006/IN-001 Idempotent Analysis and LinkedIn Login Guard Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Close the two remaining P1 defects by making Notion analysis updates idempotent across FIT_MAP revisions and by accepting legitimate LinkedIn job descriptions that contain “Entrar” while still rejecting login pages.

**Architecture:** Keep the existing direct bot01 workflow and local scripts. Extend the Notion duplicate detector with a structural analysis-section marker so revisions do not append a second analysis block. Extract the LinkedIn description login-wall predicate into a small pure helper that shares the same vacancy markers as `hasLoginWall`, then exercise both positive and negative cases without browser/network access.

**Tech Stack:** Python, pytest, Node.js, existing `scripts/notion_sync.py`, existing `scripts/linkedin_extract_job.js`, roadmap and loop-gauntlet reports.

**Spec:** `docs/roadmap.md` items `NOTION-006` and `IN-001`.

## Global Constraints

- Preserve unrelated dirty-worktree changes; do not reset, clean, rebase, or overwrite them.
- Operate directly in the current bot01 workspace as required by `AGENTS.md`.
- A Notion update may append the analysis section at most once per page; a FIT_MAP revision updates properties but does not duplicate the section.
- A legitimate vacancy description containing the word “Entrar” must pass when vacancy markers are present.
- A login/security page without vacancy markers must remain blocked.
- No live Notion write or LinkedIn browser extraction is required for the regression proof; tests must use deterministic fixtures and mocks.
- Update the roadmap only after fresh loop-gauntlet and QA evidence are recorded.

## Review Focus

- An existing Notion analysis with changed score/content must be treated as present, not appended again.
- The second Notion update must skip `append_blocks` while still calling the property update path.
- “Entrar” in ordinary Portuguese job prose must not be treated as authentication text.
- A login page containing “Entrar” and no vacancy heading must still be rejected.
- The pure LinkedIn predicate must be testable without launching Playwright or mutating extraction artifacts.

### Task 1: Make Notion analysis updates idempotent across revisions

**Files:**
- Modify: `scripts/notion_sync.py` around `analysis_blocks_already_present()` and `update_from_fit_map()`.
- Test: `tests/test_notion_sync.py`.

**Interfaces:**
- Consumes: existing Notion block payloads and `notion_analysis_blocks()` output.
- Produces: `analysis_blocks_already_present(current_blocks, analysis_blocks) -> bool` that recognizes both an exact existing sequence and an existing `Análise de aderência` section marker; `update_from_fit_map()` continues to return `append_action="skipped"` and never calls `append_blocks` when that marker exists.

- [ ] Add a failing regression for an old analysis block sequence followed by a new revision, asserting the detector returns `True`.
- [ ] Add a failing integration-style regression for `update_from_fit_map()` with a revised existing page, asserting one property update and zero analysis appends.
- [ ] Run only those tests and confirm they fail for the missing structural detection.
- [ ] Implement the smallest structural-marker extension without changing Notion payload generation or terminal-stage guards.
- [ ] Run the Notion regression file and the relevant direct Notion receipt tests.

### Task 2: Harden the LinkedIn description login-wall post-check

**Files:**
- Modify: `scripts/linkedin_extract_job.js` around `hasLoginWall()` and the description validation in `main()`.
- Test: Create `tests/test_linkedin_extract_job.py` with subprocess-based Node helper checks.

**Interfaces:**
- Consumes: cleaned description text and the existing vacancy markers (`About the job`, `Sobre a vaga`, `Descrição da vaga`, `Responsabilidades`, `Requirements`, `Requisitos`).
- Produces: a pure `descriptionLooksLikeLoginWall(description) -> boolean` helper used by the post-check and exported only for deterministic tests; legitimate vacancy prose passes, markerless login/security text fails.

- [ ] Add a failing test for a 300+ character PT-BR vacancy description containing “entrar na operação” and `Sobre a vaga`, asserting `False`.
- [ ] Add a failing test for a 300+ character login/security description containing `Entrar` but no vacancy marker, asserting `True`.
- [ ] Run the focused Node-helper tests and confirm the helper is unavailable or the behavior is wrong.
- [ ] Implement the shared vacancy-marker guard and use it in the post-check; preserve the existing browser/session behavior.
- [ ] Run the focused LinkedIn tests and the intake metadata/regression tests.

### Task 3: Loop gauntlet, QA, roadmap closure

**Files:**
- Create: `.superpowers/loop-gauntlet/notion006-in001-report.md`.
- Modify: `docs/roadmap.md` items `NOTION-006` and `IN-001` only after evidence is complete.
- Inspect: `scripts/notion_sync.py`, `scripts/linkedin_extract_job.js`, focused tests, and project validation commands.

**Interfaces:**
- Consumes: green regressions from Tasks 1–2.
- Produces: repeatable idempotency/login-wall gauntlet output, QA evidence, and synchronized roadmap state.

- [ ] Run a deterministic multi-round Notion gauntlet proving one analysis section and zero appends after revisions.
- [ ] Run a deterministic multi-round LinkedIn gauntlet proving legitimate prose passes and markerless login text fails.
- [ ] Run focused pytest suites, `py_compile`, `validate:structure`, `runtime:verify -- --strict`, and scoped `git diff --check`.
- [ ] Perform a separate final self-review because no subagent reviewer is available; record any deferred minor findings.
- [ ] Mark `NOTION-006` and `IN-001` `DONE` with commands, counts, date, and report path, or retain the exact blocker if a gate fails.
