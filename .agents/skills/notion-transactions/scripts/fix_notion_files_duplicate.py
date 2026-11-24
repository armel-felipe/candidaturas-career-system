#!/usr/bin/env python3
"""One-off repair: dedupe duplicate entries (same name) in a Notion 'files' property.

Cause: `notion_sync.py attach-file` performed `update_page` successfully and then
failed writing the default receipt (root-owned
`.career-state/notion_file_upload_receipts.json`), so the re-run appended the
same document a second time. This script keeps the first entry per name.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT))
import notion_sync as N  # noqa: E402

page_uuid = sys.argv[1]
prop_name = sys.argv[2]
apply = "--apply" in sys.argv

token, _database_id = N.notion_config()
page = N.retrieve_page(token, page_uuid)
files = (page.get("properties", {}).get(prop_name) or {}).get("files") or []

seen: set[str] = set()
kept = []
dropped = []
for entry in files:
    name = str(entry.get("name") or "")
    if name in seen:
        dropped.append(name)
        continue
    seen.add(name)
    kept.append(entry)

print(f"{prop_name}: {len(files)} entradas -> {len(kept)} (drop {len(dropped)})")
if dropped and apply:
    payload = {"properties": {prop_name: {"files": kept}}}
    N.validate_notion_payload_text(payload)
    N.update_page(token, page_uuid, payload)
    after = (N.retrieve_page(token, page_uuid).get("properties", {}).get(prop_name) or {}).get("files") or []
    print(f"pos-write: {len(after)} entradas")
    for entry in after:
        print("  -", entry.get("name"))
