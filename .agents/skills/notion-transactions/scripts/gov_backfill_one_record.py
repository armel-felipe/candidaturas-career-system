#!/usr/bin/env python3
"""Scoped run of the authorized governance backfill for ONE Notion record.

`backfill-governance-fields` excludes `Aplicação andamento` from its default status
filter, so the page created by the direct flow is skipped. This script applies the
exact same governance-only path (same allowlist check, same field builders, same
payload validation) restricted to a single record, without touching other pages.

Usage: gov_backfill_one_record.py <record_id> <report_path>
"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT))
import notion_sync as N  # noqa: E402

record_id = int(sys.argv[1])
report_path = Path(sys.argv[2])

token, database_id = N.notion_config()
data_source_id = N.discover_data_source_id(token, database_id)
schema = N.retrieve_data_source(token, data_source_id)

cache = N.read_json(N.DEFAULT_SWEEP_CACHE)
application = next(
    (app for app in cache.get("applications", []) if app.get("record_id") == record_id),
    None,
)
if application is None:
    raise SystemExit(f"record {record_id} not present in {N.DEFAULT_SWEEP_CACHE}")

page_id = str(application.get("page_id") or "").strip()
current_page = N.retrieve_page(token, page_id)
N.ensure_page_status_allows_update(current_page)

sweep_payload = None
sweep_file = Path(N.DEFAULT_SWEEP_DIR) / f"{page_id}.json"
if sweep_file.exists():
    sweep_payload = (N.read_json(sweep_file) or {}).get("payload")

field_values = {}
field_values = N._prefer_value(
    field_values, N._local_governance_values(record_id, Path(".career-state/applications_v2"))
)
field_values = N._prefer_value(field_values, N._cache_governance_values(application))
if isinstance(sweep_payload, dict):
    field_values = N._prefer_value(field_values, N._payload_governance_values(sweep_payload))
field_values, mojibake = N._filter_mojibake_governance_values(field_values)

properties, populated = N._governance_property_payload(schema, field_values)
payload = {"properties": properties}
N.validate_notion_payload_text(payload)
N.update_page(token, page_id, payload)

report = {
    "generated_at": datetime.now(timezone.utc).isoformat(),
    "record_id": record_id,
    "page_id": page_id,
    "populated_fields": populated,
    "mojibake_skipped_fields": mojibake,
    "source_local": bool(N._local_governance_values(record_id, Path(".career-state/applications_v2"))),
    "source_sweep": bool(sweep_payload),
    "result": "updated",
}
report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps(report, ensure_ascii=False, indent=2))
