# Notion block recovery checklist

Use this runbook after an incomplete write or suspected destructive recovery.

## Before writing

1. Resolve the exact `application_id`, record ID and page ID.
2. Retrieve and save the complete page-child snapshot, including raw block
   objects, before any append or delete.
3. Save the exact local artifact and dry-run payload.
4. Build an expected-item list for questions, answers or other memory entries.

## After appending

1. Treat the append response as the API response for that request only. Do not
   use it as a page-wide inventory or as permission to delete.
2. Retrieve the page again and calculate `after_ids - before_ids` if ownership
   is needed.
3. Verify every expected item by content, not merely by block count.
4. Record the result as incomplete if any expected item is absent.

## Recovery

Restore from the saved raw snapshot or local artifact. Preserve block type,
`rich_text`, links, annotations and color. Recreate nested content separately
and verify it after restoration. Never report full recovery while a toggle's
children or a child database remains unverified.

## Hard safety rules

- Never delete IDs obtained from a page-wide retrieval as if they were newly
  created IDs.
- Never delete during a routine memory append.
- Any deletion requires a pre-delete snapshot, an ownership diff and explicit
  human confirmation when the target set is not unambiguously operation-owned.
- If content exceeds a serializer or API limit, fail closed and split the
  operation deliberately; never silently truncate.
