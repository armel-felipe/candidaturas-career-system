# CV-028 Canonical CV Alias Materialization Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Prevent `cv:approve` from receiving inconsistent `experiences[]` and `experiencias[]` bullet representations after ATS adjustments.

**Architecture:** Keep one internal list of plain bullet texts while building the CV. Materialize both output aliases from that list in one function: English `experiences[].bullets` uses audited objects and Portuguese `experiencias[].bullets` uses strings. Add a scoped contract validator that fails with an explicit schema/parity error before downstream concise-mode checks.

**Tech Stack:** Python, pytest, application-scoped CV services, JSON/DOCX gates, Docker runtime `hermes-vagas-bot-01`.

**Spec:** `docs/roadmap.md` proposed item `CV-028`, based on the WTW execution diagnosis recorded in the current session.

## Global Constraints

- The active runtime is direct `vagas_bot_01`; do not start or use `vagas_bot_02`.
- Every CV operation remains scoped by `application_id`; no global CV state may select execution.
- Preserve the existing provenance, language, ATS, DOCX, approval, and delivery gates.
- Do not edit existing user changes unrelated to CV alias materialization.
- Do not create manual injection shims or bypass `cv:approve`/`cv:deliver`.

---

### Task 1: Capture the source-format regression

**Files:**
- Create: `tests/test_cv028.py`
- Reference: `src/career/services/cv_content.py`

**Interfaces:**
- Consumes: the current CV alias contract and the generated bullet shape.
- Produces: failing tests for generated alias parity and explicit rejection of string bullets in `experiences[]`.

- [x] **Step 1: Write the failing tests**

  Add tests that assert a canonical payload has object bullets in `experiences[]`, string bullets in `experiencias[]`, equal bullet text in both aliases, and that a string bullet in `experiences[]` is rejected with an explicit `cv_experience_alias` error.

- [x] **Step 2: Run the focused tests to verify RED**

  Run:

  ```bash
  pytest -q tests/test_cv028.py
  ```

  Expected: failure because the validator/helper does not yet exist.

### Task 2: Centralize alias materialization and validation

**Files:**
- Modify: `src/career/services/cv_content.py`
- Modify: `src/career/services/applications_v2.py`
- Test: `tests/test_cv028.py`

**Interfaces:**
- Produces `materialize_experience_aliases(materialized: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]`.
- Produces `validate_experience_alias_contract(payload: dict[str, Any]) -> None`.

- [x] **Step 1: Implement the minimum materialization helper**

  Move the duplicated construction of `experiences` and `experiencias` into the helper, preserving evidence IDs on the object alias and plain text on the Portuguese alias.

- [x] **Step 2: Call the helper from `_build_cv_payload`**

  Build both aliases from the same `selected_with_bullets` result and remove the duplicated inline comprehensions.

- [x] **Step 3: Add explicit alias validation to the scoped CV contract**

  Require both arrays, object bullets with non-empty `text` in `experiences[]`, string bullets in `experiencias[]`, equal experience IDs, equal bullet counts, and equal normalized bullet text. Raise `ValidationFailure` with the alias index and field.

- [x] **Step 4: Run the focused tests to verify GREEN**

  Run:

  ```bash
  pytest -q tests/test_cv028.py
  ```

  Expected: all CV-028 tests pass.

### Task 3: Regression and runtime QA

**Files:**
- Modify: `docs/roadmap.md`
- Create: `.superpowers/loop-gauntlet/cv-028-report.md`

**Interfaces:**
- Consumes: the corrected scoped CV contract and existing CV pipeline gates.
- Produces: test evidence, bot01 smoke evidence, and a roadmap item with final status.

- [x] **Step 1: Run the relevant CV regression suite**

  Run the CV content, selection, language/repair, custom rendering, delivery-scope, and cellular CV repair tests; investigate and correct any regression before continuing.

- [x] **Step 2: Run project validation**

  Run `npm run validate:structure`, `npm run runtime:verify -- --strict`, `python3 -m compileall` on changed Python files, and `git diff --check`.

- [x] **Step 3: Run bot01 smoke and the original WTW-shaped contract case**

  Import/compile the changed service inside `hermes-vagas-bot-01` as UID 10000, execute the scoped CV validation/materialization probe without invoking cellular commands, and confirm the final WTW artifact remains approved/delivered in the canonical SQLite projection.

- [x] **Step 4: Run the loop gauntlet**

  Repeat the focused regression and scoped validation at least five times, checking that the result remains idempotent, that no aliases drift, and that no new cellular run is created.

- [x] **Step 5: Update the roadmap and report**

  Add `CV-028` as `DONE` only if all gates pass; otherwise record the precise blocker and leave it `IN_PROGRESS` or `BLOCKED`. Persist the command evidence in the loop-gauntlet report.
