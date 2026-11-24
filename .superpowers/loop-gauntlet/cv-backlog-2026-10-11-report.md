# CV backlog — loop gauntlet and QA

Date: 2026-10-11
Roadmap: `docs/roadmap.md`, items `CV-038`, `CV-039`, `CV-041`, `CV-042`,
`CV-043`, `CV-045`.

## State review

- `CV-041` already has a `DONE` record as well as a duplicate stale
  `IN_PROGRESS` record. Existing evidence says delivery receipt selection was
  fixed and tested; this execution did not independently replay the Arco live
  delivery.
- `CV-043` points to `career-cv-pipeline/scripts/check_docx_accents.py`. The
  checker exists only in the Hermes runtime's non-canonical skill cache; no
  equivalent exists in the canonical `.agents/skills/` workflow or project
  source. The project CV pipeline uses `validate:docx` and `review_output.py`,
  so this checker-specific item is superseded for this workspace.
- `CV-039` remains open: `scripts/review_output.py` still checks only the
  em-dash literal. The canonical maintenance allowlist does not include this
  path, so no direct edit was made.
- Current working tree is already on `main` at `0d6c28c4` / `origin/main` and
  contains thousands of modified/untracked files, including a binary and
  unrelated Hermes changes. No merge or push is safe from this state.

## Implementation and tests

- Maintenance request `maintenance_0c421016f40d` added evidence-scoped English
  clauses/scopes for the missing CV-042 terms and PT-BR clauses/scopes for
  CV-038. Request `maintenance_322815091ac7` normalized PT-BR dictionary keys;
  request `maintenance_016b5ccd3fbd` aligned the Scenario Analysis clause with
  the registry's literal preferred variant `análise de cenários`.
- Added regressions for CV-038 resolver coverage, CV-042 English clause/scope
  coverage, and CV-045 registry-equivalent recognition/idempotence. New
  `tests/test_cv038_reviewer_gate.py` generates a temporary DOCX with the
  canonical renderer and runs the real `review_output.build_cv_review` against
  an isolated FIT_MAP/registry fixture.
- Focused: `./scripts/python.sh -m pytest -q tests/test_cv_ats_clauses.py tests/test_cv_delivery_scope.py` — **14 passed**.
- Five-round gauntlet of that same focused suite — **5/5 rounds passed**,
  14 tests each; scoped SHA-256 remained
  `0fa807b481ef6b8df76a73881e8201f500f90dbdf43b7037937fb16e14e5bc9f`.
- `python3 -m py_compile src/career/services/cv_content.py scripts/review_output.py` — passed.
- Selector regression fix: explicit FIT_MAP company+role stories now resolve to
  the corresponding role, rather than every career phase at that employer.
  Required chronology bridging remains active. `tests/test_cv_experience_selection.py`
  — **36 passed**.
- CV-038 real reviewer fixture: `approved_for_delivery=true`, ATS top8
  `7.2/8`, four `covered_similar`, zero `missing_unexplained`; DOCX and fixture
  remain under `tmp_path` and do not touch real application state or outputs.

## QA blockers / failures

- `./scripts/python.sh -m pytest -q tests/test_cv*.py tests/test_review_language.py`
  — **95 passed, 1 warning** after tightening company+role selection and
  retaining only the required chronological bridge.
- Five-round gauntlet of ATS, delivery, and experience-selection tests:
  **5/5 rounds, 51 passed each**, stable scoped SHA-256
  `c7ae2fdd8227537d2909285ac601681a2bb40c573693b850e462a3c2e67fbed0`.
- `npm run validate:structure` — failed on forbidden `.opencode/skills` text in
  `.agents/skills/locall-llm-installer/README.md` and `SKILL.md`. Maintenance
  apply rejected the patch because that skill is an untracked new skill
  (`new_skill_forbidden`); no bypass was used.
- Full project `npm test` — **1,020 passed, 6 failed, 2 warnings**. Failures are
  legacy runtime assertions for `max_turns:150`, old Docker mount/dependency
  expectations, and structure validation (2 tests); current runtime config and
  Dockerfile differ from those snapshots.
- Hermes Python suite via canonical `scripts/run_tests.sh` with the locked
  development extras installed in a temporary environment — **38,098 passed,
  26 failed, 381 skipped**, 3 flaky files, 3,264 files, 100% completed. Failed
  files: `hermes_cli/test_approvals_suggest.py`, `test_gateway_service.py`,
  `test_cmd_update.py`, `test_linux_desktop_entry.py`, `test_migrate_xai.py`,
  `test_doctor.py`, `test_update_autostash.py`,
  `test_update_head_moved_gate.py`, `test_update_yes_flag.py`,
  `state/test_fts_runtime_rebuild.py`, `test_mcp_serve.py`,
  `test_state_db_malformed_repair.py`, `tools/test_approval.py`,
  `test_lazy_deps_durable_target.py`, and
  `test_termux_api_detection.py`.
- Hermes JS tests: `tests-js` **24 passed**; TUI `npm run check` passed build,
  typecheck, **1,713 tests**, and lint with 2 warnings; web `npm run check`
  passed typecheck, **278 tests**, and lint with warnings. Website `build:fast`
  succeeded with broken links to `/docs/llms.txt` and `/docs/llms-full.txt`.
- Hermes non-root focused suite — **439 passed, 10 failed, 1 skipped**; remaining
  failures include an active gateway holding `state.db`/WAL, MCP event delivery,
  and a SQLite diagnostic string expectation. The run also could not write its
  duration/cache files to the read-only workspace.
- `git diff --check` — failed on widespread existing Hermes whitespace / extra
  blank-line changes, outside the CV patch; the narrowed command also reports
  a pre-existing trailing space on the unrelated `NOTION-012` row in the
  already-modified roadmap.
- The changed/reviewed source already contains unrelated uncommitted changes;
  no attempt was made to clean, reset, or rewrite them.

## Disposition

`CV-038` is DONE with a real generated DOCX/reviewer fixture; `CV-042` and
`CV-045` remain in progress pending final-artifact reviewer evidence. `CV-039`
remains blocked because the reviewer/renderer files
are outside the maintenance allowlist. `CV-043` is superseded as a
non-canonical checker. `CV-041` duplicate roadmap entry was removed; prior DONE
evidence is retained. No merge, commit, or GitHub synchronization was performed:
the worktree has 6,960 changed entries, project/Hermes suites have failures,
`validate:structure`/`git diff --check` fail, and two requested CV fixes are
blocked by the unchanged maintenance allowlist.
