#!/usr/bin/env python3
"""Read-only probe: list files entries of a Notion 'files' property."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
import notion_sync as N  # noqa: E402

page_uuid = sys.argv[1]
prop_names = sys.argv[2:] or ["cv especifico", "vaga documento"]

token, database_id = N.notion_config()
page = N.retrieve_page(token, page_uuid)
props = page.get("properties", {})
for name in prop_names:
    payload = props.get(name)
    if not payload:
        print(f"{name}: MISSING")
        continue
    files = payload.get("files") or []
    print(f"{name}: {len(files)} entradas")
    for entry in files:
        kind = entry.get("type")
        inner = entry.get(kind) or {}
        print(f"  - type={kind} name={entry.get('name')!r} url={str(inner.get('url') or inner.get('id'))[:90]}")
