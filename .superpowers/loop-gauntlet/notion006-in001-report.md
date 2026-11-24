# Loop gauntlet — NOTION-006 / IN-001

Date: 2026-09-23  
Workspace: direct `vagas_bot_01` workspace  
Plan: `docs/superpowers/plans/2026-09-23-notion006-in001-loop-gauntlet.md`

## Implemented

- `NOTION-006`: `analysis_blocks_already_present()` now treats the stable
  `Análise de aderência` heading as the idempotency marker, so a changed FIT_MAP
  revision updates page properties without appending a second analysis section.
- `IN-001`: LinkedIn login detection now uses a shared pure predicate with the
  vacancy markers. The word `Entrar` in legitimate vacancy prose no longer
  rejects the extracted description, while markerless login/security text still
  fails. The CLI entry point is guarded so the predicate can be tested without
  launching Playwright.

## TDD evidence

- NOTION-006 RED: 2 focused regressions failed because revised analysis content
  was not recognized and the second update returned `append_action=appended`.
- NOTION-006 GREEN: same regressions passed; simulated two-update flow made 2
  property updates and exactly 1 analysis append.
- IN-001 RED: 2 helper tests failed because the helper was not exported.
- IN-001 GREEN: legitimate `Sobre a vaga ... entrar na operação` returned
  `false`; markerless `Entrar`/security text returned `true`.

## Loop gauntlet

### Notion — 5 rounds

- Each round simulated initial materialization, a revised FIT_MAP, and a repeat
  revision.
- Analysis append count: `1` initial append per round.
- Final `Análise de aderência` heading count: `1` per round.
- Final state SHA-256: `f8c0fa8d1a44a011d7063e8567d4aae88dde885a3820c0d2c2043ccc72ffefca`
  in all five rounds.
- Result: stable hash, one section, no duplicate append after revision.

### LinkedIn — 5 rounds

- Legitimate PT-BR vacancy containing `Entrar` and `Sobre a vaga`: `false` in
  all five rounds.
- Markerless login/security page: `true` in all five rounds.
- Result: stable predicate behavior.

## QA

Passed:

- Focused pytest suite: `55 passed, 1 warning`.
- `python -m py_compile scripts/notion_sync.py tests/test_notion_sync.py tests/test_linkedin_extract_job.py`.
- `node --check scripts/linkedin_extract_job.js`.
- `npm run runtime:verify -- --strict`: `blockers=[]`.
- Scoped `git diff --check` for changed implementation/tests/roadmap/plan/report.

Known baseline failures, not introduced by these changes:

- `npm run validate:structure`: six inherited Hermes `.ps1` files; tracked by
  `STRUCTURE-001`.
- `npm test`: `997 passed, 8 failed, 1 warning`. The failures are the two known
  CV experience-selection expectations and six pre-existing bot02/profile,
  Dockerfile, mount, and structure expectations in the dirty Hermes workspace.
  No failure is in the focused NOTION-006/IN-001 suite.

## Final review

Self-review performed because no subagent reviewer is available. The changed
interfaces are narrow, the tests exercise both positive and negative behavior,
and the full-scope failures are explicitly separated from the two P1 fixes.
No Critical or Important findings were found. No deferred minor findings.
