---
name: career-notion-scoped
description: >
  Use when creating or updating a candidatura in Notion with an
  app-scoped FIT_MAP, especially when recording complementary memory,
  interview questions and answers, attaching files, resolving duplicate
  records, or recovering from an incomplete or unsafe Notion write.
---

# Career Notion scoped

Use this skill together with `notion-transactions` for Notion operations tied to
one candidatura. The application directory is the authority; global FIT_MAP
files are only compatibility mirrors and must never select the record.

## Source of truth and identity

For application `<id>`, use only:

```text
.career-state/applications_v2/<id>/fit_map.json
.career-state/applications_v2/<id>/job_description.md
```

Every real write must include `--application-id <id>`. Before writing, resolve
the tracker ID and verify title, source URL and funnel stage:

```bash
npm run notion:link-record -- <tracker-id>
```

Only `Aplicação andamento`, `Fila Agente` and `Aplicação em Análise` permit an
automatic write. If the stage is different, stop and report a partial,
blocked execution. Do not use `--allow-mismatch`, `--allow-duplicate-create`
or a terminal-status override to bypass a guard.

## Canonical commands

Use explicit scoped inputs for dry-run and real writes:

```bash
./scripts/python.sh scripts/notion_sync.py update-from-fit-map-record <record-id> \
  --application-id "<id>" \
  --fit-map ".career-state/applications_v2/<id>/fit_map.json" \
  --job-description ".career-state/applications_v2/<id>/job_description.md" \
  --dry-run
```

For a new record, use `create-from-fit-map` with the same explicit paths. If a
real create reports a duplicate, resolve and update the existing record; never
force a second page.

## Complementary memory and file attachments

- Interview questions and answers, notes, hypotheses and alternative skills
  belong in the page body through `--extra-artifact` and `--extra-note`.
- A file property attachment is a different operation and uses
  `attach-file --file <path> --property <files-property>`.
- The local artifact remains the authoritative source; the Notion body is a
  readable copy.

Before a real write with an extra artifact:

1. Read the exact artifact that will be sent.
2. Count expected items and assert that every item is represented in the
   generated block payload.
3. Save the dry-run and the real response under `outputs/_tmp/`.
4. After the write, retrieve the page and verify the expected phrases/items;
   a successful HTTP call or receipt is not evidence of content completeness.

The serializer now preserves all generated blocks by default. If a caller
passes `max_blocks`, exceeding that value raises an error instead of dropping
content. The Notion API accepts at most 100 first-level children per append;
payloads above that limit fail closed. Split a large artifact into deliberate,
ordered writes only after validating each chunk.

## Append response and ownership safety

`append_blocks()` returns the raw response from
`PATCH /v1/blocks/<page_id>/children`. Its `results` are the newly created
first-level child objects for that request. They are not a safe ownership ledger
for deletion, and they must never be treated as a page-wide inventory.

When ownership must be known, retrieve the page before and after the append and
diff block IDs:

```python
before = {block["id"] for block in retrieve_blocks(token, page_id)}
append_blocks(token, page_id, children, after_block_id=anchor_id)
after = retrieve_blocks(token, page_id)
created = [block for block in after if block["id"] not in before]
```

Never delete blocks as part of an ordinary memory update. If recovery genuinely
requires deletion, preserve a complete snapshot first, use only an explicitly
validated ownership diff, and require human confirmation whenever any target
could predate the current operation. Prefer appending a corrected section over
destructive rewriting.

## Recovery rules

If a write is incomplete, report the exact missing items and keep the local
artifact. Do not claim the page is restored based on a receipt or block count.
For accidental deletion, reconstruct content from a pre-write snapshot or
local log while preserving block type, rich text, annotations, links and color.
Treat restoration of nested children as a separate verification task:

- a deleted `child_database` may require manual restoration in the Notion UI;
- a recreated toggle does not prove that its previous children were restored;
- nested content must be checked explicitly before declaring recovery complete.

The detailed recovery checklist is in
`references/notion-block-recovery.md`.

## Runtime loading

This file is the canonical project skill. A Hermes runtime copy, if required by
the deployment, must be generated or synchronized from this directory. Do not
edit only `hermes/vagas_bot_01/skills/...` and call that a canonical fix.
