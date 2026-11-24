# CV backlog implementation and loop-gauntlet plan

## Roadmap scope

Review active CV items `CV-038`, `CV-039`, `CV-041`, `CV-042`, `CV-043`, and
`CV-045` in `docs/roadmap.md`. `CV-041` has duplicate `IN_PROGRESS`/`DONE`
records and requires reconciliation. `CV-043` references a checker absent in
this checkout. The CV service, its tests, roadmap, and extensive unrelated
Hermes files already have uncommitted changes; preserve them and add incremental
changes only.

## Execution order

1. Reconcile current source and registry behavior; retain evidence-based
   language-specific clause resolvers.
2. Close PT-BR clause coverage (`CV-038`) and registry-equivalent coverage /
   idempotence (`CV-045`) with focused regressions.
3. Close English clause and experience-scope coverage (`CV-042`) using only
   defensible experience mappings.
4. Reconcile delivery receipt status (`CV-041`) from tests and existing roadmap
   evidence.
5. Evaluate `CV-039` and `CV-043` against the actual checked-out paths and
   maintenance allowlist; do not bypass project maintenance gates.
6. Run five focused gauntlet rounds, the full CV/review test subset,
   `py_compile`, `validate:structure`, and `git diff --check`. Record failures
   without attributing unrelated working-tree regressions to this patch.
7. Update roadmap and report only to the level supported by evidence. Do not
   merge/push unless the complete change set is scoped, reviewed, and passes
   required gates.

## Current execution status

- Scoped CV-038/CV-042 clauses and scope keys were added through the official
  maintenance request/apply flow; targeted regression tests were added.
- Story selection now honors an explicit company+role label and does not
  include other phases at that employer solely by company-name match. A
  chronology bridge is still added when required by the gap threshold.
- Five gauntlet rounds pass with a stable hash for the scoped implementation and
  tests.
- The full CV/review suite is green. Structural validation and full-tree diff
  check remain blocked by pre-existing/untracked working-tree issues. See
  `.superpowers/loop-gauntlet/cv-backlog-2026-10-11-report.md`.
- `CV-039` remains blocked by the maintenance path restriction; `CV-043` is
  superseded because its checker exists only in a non-canonical runtime copy.
  Real-artifact reviewer criteria remain open for CV-038/CV-042/CV-045.
