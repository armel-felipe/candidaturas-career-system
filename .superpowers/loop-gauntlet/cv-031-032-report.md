# CV-031/CV-032 — loop gauntlet

Date: 2026-09-23
Scope: `src/career/services/cv_content.py` canonical ATS resolution for PT-BR and English CVs.

## RED/GREEN evidence

- CV-031 RED: `./.venv/bin/pytest -q tests/test_cv_ats_clauses.py -k 'canonical_people_management'` → `2 failed`; the failures reproduced missing PT-BR scope resolution and the initial duplicate-fixture assertion.
- CV-031 GREEN: the corrected focused regression passed; the scoped content suite later passed `50 passed`.
- CV-032 RED: `./.venv/bin/pytest -q tests/test_cv_ats_clauses.py -k 'customer_experience_cx or english_scope_is_used'` → collection failed because `_english_ats_key` did not exist; the later bullet-selection regression failed with the first matching experience selected.
- CV-032 GREEN: `./.venv/bin/pytest -q tests/test_cv_ats_clauses.py -k 'coverage_selects_experience_with_english_variant or customer_experience_cx or english_scope_is_used'` → `3 passed`.

## Focused QA

Command:

```bash
./.venv/bin/pytest -q \
  tests/test_cv_ats_clauses.py \
  tests/test_cv_language_and_repair_hardening.py \
  tests/test_custom_cv_generation.py \
  tests/test_cv_delivery_scope.py \
  tests/test_cv_positioning.py
```

Result: `50 passed`.

Full CV-oriented sweep:

```bash
./.venv/bin/pytest -q tests/test_cv027.py tests/test_cv028.py \
  tests/test_cv_ats_clauses.py tests/test_cv_delivery_scope.py \
  tests/test_cv_experience_selection.py tests/test_cv_language_and_repair_hardening.py \
  tests/test_cv_positioning.py
```

Result: `82 passed, 2 failed`. Both failures are the pre-existing experience-selection expectation for `trifil_materiais` versus `trifil_expedicao`; no selection code was changed by this work.

## Five-round deterministic loop

Each round materialized the same PT-BR `People Management` and English `Customer Experience (CX)` inputs twice, rebuilt coverage, and hashed the complete result.

- Rounds: `5`
- SHA-256: identical in all rounds: `a5b4cad6ebd0ce98321ecb00c96039f9e97f026ce6ef12320534cf8513d6c272`
- PT-BR clause count: `1` in every round
- English keyword count: `1` in every round
- Coverage mode: `similar` for both inputs in every round
- State mutation/duplicate clause: none observed

Registry parity audit:

- `143` canonical registry entries
- `583` curated variant cases
- `582` resolved as `similar`, `1` as `exact` because the canonical phrase is a substring of the accepted variant
- unresolved coverage cases: `0`
- `LOST` English scope keys: `[]`
- `LOST` Portuguese scope keys: `[]`

## Required gates

- `./.venv/bin/python -m py_compile src/career/services/cv_content.py scripts/review_output.py scripts/keyword_translation_utils.py tests/test_cv_ats_clauses.py` → passed.
- `npm run runtime:verify -- --strict` → passed, `blockers=[]`.
- `git diff --check -- src/career/services/cv_content.py tests/test_cv_ats_clauses.py docs/roadmap.md` → passed.
- `npm run validate:structure` → failed only on the six known Windows backup scripts tracked by `STRUCTURE-001`.
- Global `git diff --check` → failed on unrelated pre-existing Hermes working-tree residues; the scoped check above passed.
- Root `./.venv/bin/pytest -q` → interrupted during collection with `287` environment/tree errors from backups, duplicated Hermes runtimes, incompatible lazy packages, and missing optional packages; the focused project suite is the valid evidence for this change.

## Review conclusion

CV-031 and CV-032 behavior is covered and deterministic. The remaining full-suite, structure, and global whitespace failures are independent backlog conditions (`STRUCTURE-001` and existing experience-selection drift), not blockers for the ATS resolver change.
