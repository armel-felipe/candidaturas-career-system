#!/usr/bin/env python3
"""Persist the app-scoped Notion governance mirror used by the maintenance path.

`notion:memory:sync` (heartbeat maintenance / backfill-governance-fields) reads
governance values from `.career-state/applications_v2/<record_id>/fit_map.json`,
i.e. from a directory named after the Notion record ID. The direct flow keeps the
canonical FIT_MAP under the `local_<ts>_<...>` application id, so the governance
fields (`Status revisão CV`, `Keywords cobertas no CV`, `Arquivo final aprovado`,
...) stayed empty after `notion:create-current`/`notion:update-record-current`.

Writes (mirror only, never the canonical artifact):
  .career-state/applications_v2/<record_id>/fit_map.json   (service_* fields merged)
  .career-state/applications_v2/<record_id>/manifest.json  (required_cv_language)
  .career-state/applications_v2/<record_id>/cv_review_report.json
  .career-state/applications_v2/<record_id>/polish_review.json
"""
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from career.services import applications_v2 as A  # noqa: E402

APP_ID = sys.argv[1]
RECORD_ID = sys.argv[2]

canonical_dir = ROOT / ".career-state" / "applications_v2" / APP_ID
mirror_dir = ROOT / ".career-state" / "applications_v2" / RECORD_ID
mirror_dir.mkdir(parents=True, exist_ok=True)

paths = {
    "fit_map": canonical_dir / "fit_map.json",
    "manifest": canonical_dir / "derived" / "manifest.json",
    "cv_review_report": canonical_dir / "cv_review_report.json",
    "polish_review": canonical_dir / "polish_review.json",
    "fit_map_notion_payload": canonical_dir / "fit_map_notion_payload.json",
}
state = json.loads((canonical_dir / "state.json").read_text(encoding="utf-8"))

# build the service-flavored payload exactly like the harness does
payload_path = A._fit_map_for_notion(
    paths,
    state,
    review_report=None,
    polish_report=None,
)
print("payload:", payload_path)

shutil.copyfile(canonical_dir / "fit_map.json", mirror_dir / "fit_map.json")
if paths["fit_map_notion_payload"].exists():
    shutil.copyfile(paths["fit_map_notion_payload"], mirror_dir / "fit_map_notion_payload.json")
for name in ("cv_review_report.json", "polish_review.json", "manifest.json"):
    src = canonical_dir / name
    if not src.exists():
        src = canonical_dir / "derived" / name
    if src.exists():
        shutil.copyfile(src, mirror_dir / name)
print("mirror:", mirror_dir)
print("mirror files:", sorted(p.name for p in mirror_dir.iterdir()))

payload = json.loads((mirror_dir / "fit_map.json").read_text(encoding="utf-8"))
for key in sorted(k for k in payload if k.startswith("service_")):
    print(f"  {key} = {str(payload[key])[:110]}")
