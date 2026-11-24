from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from career.paths import ROOT
from career.services import applications_v2
from career.services.database import Database
from career.services.persistence.analysis_repository import AnalysisRepository, StaleAnalysisError
from career.services.persistence.application_repository import ApplicationRepository
from career.services.persistence.artifact_repository import ArtifactRepository
from career.utils import sha256_file, utc_now_iso, write_json


def _current_approved_cv(database: Database, application_id: str, workspace_root: Path):
    try:
        revision = AnalysisRepository(database).get_current(application_id)
    except (StaleAnalysisError, ValueError):
        return None
    artifacts = ArtifactRepository(database, workspace_root=workspace_root)
    for artifact in artifacts.list_for_application(application_id, kinds={"cv"}):
        if artifact.source_revision_id != revision.revision_id:
            continue
        if artifact.status != "review_passed":
            continue
        if artifacts.validate_path(artifact.artifact_id).valid:
            return artifact
    return None


def _safe_receipt_path(
    application_id: str,
    action: str,
    page_id: str,
    receipt_path: Path | None,
    workspace_root: Path,
) -> Path:
    if receipt_path is None:
        suffix = hashlib.sha256(f"{action}:{page_id}".encode("utf-8")).hexdigest()[:16]
        receipt_path = (
            workspace_root
            / ".career-state"
            / "applications_v2"
            / application_id
            / "notion_receipts"
            / f"{action}-{suffix}.json"
        )
    path = Path(receipt_path).expanduser()
    if not path.is_absolute():
        path = workspace_root / path
    path = path.resolve()
    try:
        path.relative_to(workspace_root)
    except ValueError as exc:
        raise ValueError("Notion receipt must remain inside the workspace") from exc
    return path


def register_direct_notion_sync(
    *,
    database: Database,
    application_id: str,
    page_id: str,
    url: str,
    action: str,
    receipt_path: Path | None = None,
    workspace_root: Path | None = None,
) -> dict[str, Any]:
    normalized_application_id = str(application_id or "").strip()
    normalized_page_id = str(page_id or "").strip()
    normalized_url = str(url or "").strip()
    normalized_action = str(action or "").strip()
    if not normalized_application_id:
        raise ValueError("application_id is required")
    if not normalized_page_id or not normalized_url:
        raise ValueError("Notion receipt requires page_id and url")
    if not normalized_action or any(char not in "abcdefghijklmnopqrstuvwxyz0123456789_-" for char in normalized_action):
        raise ValueError("Notion receipt action must be a safe identifier")

    root = (workspace_root or ROOT).expanduser().resolve()
    database.migrate()
    application = ApplicationRepository(database).resolve(application_id=normalized_application_id)
    try:
        analysis_revision = AnalysisRepository(database).get_current(normalized_application_id)
    except (StaleAnalysisError, ValueError) as exc:
        raise ValueError(
            "direct Notion receipt requires the current FIT_MAP revision"
        ) from exc
    if not analysis_revision.fingerprint:
        raise ValueError("direct Notion receipt requires a FIT_MAP fingerprint")
    artifact = _current_approved_cv(database, normalized_application_id, root)
    record_id = f"notion:{normalized_page_id}"
    receipt = {
        "status": "succeeded",
        "source": "direct_notion_sync",
        "action": normalized_action,
        "application_id": normalized_application_id,
        "record_id": record_id,
        "page_id": normalized_page_id,
        "url": normalized_url,
        "fit_map_revision_id": analysis_revision.revision_id,
        "fit_map_fingerprint": analysis_revision.fingerprint,
        "fit_map_source_hash": analysis_revision.source_hash,
    }
    if artifact is not None:
        receipt.update(
            {
                "artifact_version_id": artifact.artifact_id,
                "artifact_hash": artifact.content_hash,
                "source_revision_id": artifact.source_revision_id,
                "positioning_revision_id": artifact.positioning_revision_id,
                "run_id": artifact.run_id,
            }
        )
    resolved_receipt_path = _safe_receipt_path(
        normalized_application_id,
        normalized_action,
        normalized_page_id,
        receipt_path,
        root,
    )
    write_json(resolved_receipt_path, receipt)
    receipt_hash = sha256_file(resolved_receipt_path)
    sync_payload = {
        **receipt,
        "receipt_path": str(resolved_receipt_path),
        "receipt_hash": receipt_hash,
    }
    sync_id = "direct-notion-" + hashlib.sha256(
        f"{normalized_application_id}:{normalized_action}:{normalized_page_id}:"
        f"{analysis_revision.revision_id}:{analysis_revision.fingerprint}:"
        f"{artifact.artifact_id if artifact else 'initial'}".encode(
            "utf-8"
        )
    ).hexdigest()[:32]
    existing = database.fetch_one(
        "SELECT payload_json, status FROM notion_syncs WHERE sync_id = ?",
        (sync_id,),
    )
    already_persisted = False
    if existing is not None:
        try:
            already_persisted = (
                str(existing["status"]) == "succeeded"
                and json.loads(str(existing["payload_json"] or "{}")) == sync_payload
            )
        except json.JSONDecodeError:
            already_persisted = False

    now = utc_now_iso()
    with database.transaction(immediate=True) as conn:
        conn.execute(
            """INSERT INTO notion_records
               (record_id, application_id, notion_page_id, notion_database_id,
                notion_unique_id, notion_url, created_at, updated_at)
               VALUES (?, ?, ?, NULL, NULL, ?, ?, ?)
               ON CONFLICT(record_id) DO UPDATE SET
                 application_id = excluded.application_id,
                 notion_page_id = excluded.notion_page_id,
                 notion_url = excluded.notion_url,
                 updated_at = excluded.updated_at""",
            (record_id, normalized_application_id, normalized_page_id, normalized_url, now, now),
        )
        conn.execute(
            """INSERT INTO notion_syncs
               (sync_id, application_id, record_id, action, status, payload_json, synced_at)
               VALUES (?, ?, ?, ?, 'succeeded', ?, ?)
               ON CONFLICT(sync_id) DO UPDATE SET
                 record_id = excluded.record_id,
                 action = excluded.action,
                 status = excluded.status,
                 payload_json = excluded.payload_json,
                 synced_at = excluded.synced_at""",
            (
                sync_id,
                normalized_application_id,
                record_id,
                normalized_action,
                json.dumps(sync_payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")),
                now,
            ),
        )
        projection = applications_v2.build_sqlite_application_projection(
            normalized_application_id,
            database,
            workspace_root=root,
        )
        conn.execute(
            """UPDATE applications
                  SET notion_id = ?, stage = ?, updated_at = ?
                WHERE id = ?""",
            (normalized_page_id, projection.stage.value, now, normalized_application_id),
        )

    synchronized = applications_v2.synchronize_application_projection(
        normalized_application_id,
        database,
        workspace_root=root,
    )

    return {
        "status": "already_persisted" if already_persisted else "persisted",
        "application_id": normalized_application_id,
        "record_id": record_id,
        "page_id": normalized_page_id,
        "url": normalized_url,
        "sync_id": sync_id,
        "artifact_version_id": artifact.artifact_id if artifact is not None else None,
        "receipt_path": str(resolved_receipt_path),
        "receipt_hash": receipt_hash,
        "stage": synchronized["stage"],
    }
