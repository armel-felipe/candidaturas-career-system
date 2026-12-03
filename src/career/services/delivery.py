from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any, Mapping

from career.paths import ROOT
from career.cells.capabilities import (
    canonical_python_executable,
    canonical_subprocess_environment,
)
from career.services.database import Database
from career.services.persistence.analysis_repository import AnalysisRepository
from career.services.persistence.artifact_repository import ArtifactRepository
from career.services.persistence.path_portability import resolve_artifact_path
from career.utils import sha256_file, utc_now_iso, write_json


DELIVERY_TARGET = "01_armel/Curriculos/personalizados"


def register_verified_delivery(
    *,
    database: Database,
    application_id: str,
    artifact_path: Path,
    delivery_report_path: Path,
    receipt_path: Path,
    workspace_root: Path | None = None,
) -> dict[str, str]:
    """Publish a successful direct delivery as an idempotent SQLite receipt.

    The external report proves that rclone returned ``delivered``.  This
    function binds that result to the current approved artifact before writing
    the scoped receipt consumed by the canonical application projection.
    """

    root = (workspace_root or ROOT).resolve()
    artifact_path = artifact_path.resolve()
    delivery_report_path = delivery_report_path.resolve()
    receipt_path = receipt_path.resolve()
    if not artifact_path.is_file():
        raise ValueError("delivered artifact does not exist")
    if not delivery_report_path.is_file():
        raise ValueError("delivery report does not exist")

    try:
        delivery_report = json.loads(delivery_report_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError("delivery report is not valid JSON") from exc
    if not isinstance(delivery_report, dict) or delivery_report.get("status") != "delivered":
        raise ValueError("delivery report is not a confirmed delivery")

    database.migrate()
    artifacts = ArtifactRepository(database, workspace_root=root)
    # A candidate can legitimately hold more than one ``cv`` artifact version
    # sharing the same path and bytes, differing only by ``source_revision_id``
    # (for example after re-finalizing the FIT_MAP while the DOCX stayed
    # byte-identical). Delivery must bind to the artifact of the current
    # FIT_MAP revision, so resolve that revision first and require a single
    # match inside it instead of a single match across all history.
    def _current_fit_map_revision_id() -> str | None:
        try:
            return AnalysisRepository(database).get_current(application_id).revision_id
        except Exception:
            return None

    current_revision_id = _current_fit_map_revision_id()
    matched = []
    for artifact in artifacts.list_for_application(application_id, kinds={"cv"}):
        if not artifact.path:
            continue
        resolved = resolve_artifact_path(
            Path(artifact.path),
            root=root,
            expected_hash=artifact.content_hash,
        )
        if resolved.resolve() == artifact_path and artifact.content_hash == sha256_file(artifact_path):
            matched.append(artifact)

    candidates = [
        artifact
        for artifact in matched
        if current_revision_id and artifact.source_revision_id == current_revision_id
    ]
    if not candidates and len(matched) == 1:
        candidates = matched
    if len(candidates) != 1:
        raise ValueError(
            "confirmed delivery is not bound to exactly one current CV artifact"
            f" (revision={current_revision_id}, matches={len(candidates)}, total={len(matched)})"
        )

    artifact = candidates[0]
    validation = artifacts.validate_path(artifact.artifact_id)
    if not validation.valid:
        raise ValueError(f"delivered CV artifact is not approved: {validation.reason}")

    receipt_payload: dict[str, Any] = {
        "status": "delivered",
        "channel": "onedrive",
        "application_id": application_id,
        "artifact_version_id": artifact.artifact_id,
        "artifact_hash": artifact.content_hash,
        "source_revision_id": artifact.source_revision_id,
        "positioning_revision_id": artifact.positioning_revision_id,
        "run_id": artifact.run_id,
        "destination": str(delivery_report.get("destination") or ""),
        "delivery_report_path": str(delivery_report_path),
        "delivery_report_hash": sha256_file(delivery_report_path),
    }
    write_json(receipt_path, receipt_payload)
    receipt_hash = sha256_file(receipt_path)
    delivery_id = f"delivery-{application_id}-{artifact.artifact_id}"
    now = utc_now_iso()
    with database.transaction(immediate=True) as conn:
        conn.execute(
            """
            INSERT INTO deliveries
                (delivery_id, application_id, artifact_version_id, channel, target,
                 status, report_path, report_hash, payload_json, delivered_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(delivery_id) DO UPDATE SET
                status = excluded.status,
                target = excluded.target,
                report_path = excluded.report_path,
                report_hash = excluded.report_hash,
                payload_json = excluded.payload_json,
                delivered_at = excluded.delivered_at
            """,
            (
                delivery_id,
                application_id,
                artifact.artifact_id,
                "onedrive",
                DELIVERY_TARGET,
                "delivered",
                str(receipt_path),
                receipt_hash,
                json.dumps(receipt_payload, ensure_ascii=False, sort_keys=True),
                now,
            ),
        )
    from career.services.applications_v2 import synchronize_application_projection

    synchronize_application_projection(
        application_id,
        database,
        workspace_root=root,
    )
    return {
        "status": "delivered",
        "delivery_id": delivery_id,
        "artifact_version_id": artifact.artifact_id,
        "receipt_path": str(receipt_path),
        "destination": str(delivery_report.get("destination") or ""),
    }


def register_unapproved_delivery(
    *,
    database: Database,
    application_id: str,
    artifact_path: Path,
    delivery_report_path: Path,
    receipt_path: Path,
    blocker_reason: str,
    workspace_root: Path | None = None,
) -> dict[str, str]:
    """Record a confirmed external delivery without treating it as approved.

    This receipt is deliberately not bound to an ``artifact_version``. It
    preserves evidence that the file reached its destination while keeping
    approval and delivery gates unsatisfied.
    """

    root = (workspace_root or ROOT).resolve()
    artifact_path = artifact_path.resolve()
    delivery_report_path = delivery_report_path.resolve()
    receipt_path = receipt_path.resolve()
    blocker_reason = str(blocker_reason or "").strip()
    if not artifact_path.is_file():
        raise ValueError("delivered artifact does not exist")
    if not delivery_report_path.is_file():
        raise ValueError("delivery report does not exist")
    if not blocker_reason:
        raise ValueError("blocker_reason is required for an unapproved delivery")

    try:
        delivery_report = json.loads(delivery_report_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError("delivery report is not valid JSON") from exc
    if not isinstance(delivery_report, dict) or delivery_report.get("status") != "delivered":
        raise ValueError("delivery report is not a confirmed delivery")

    database.migrate()
    from career.services.persistence.application_repository import ApplicationRepository

    ApplicationRepository(database).resolve(application_id=application_id)
    artifact_hash = sha256_file(artifact_path)
    delivery_report_hash = sha256_file(delivery_report_path)
    now = utc_now_iso()
    delivery_id = f"delivery-unapproved-{application_id}-{artifact_hash}"
    receipt_payload: dict[str, Any] = {
        "status": "delivered_unapproved",
        "channel": "onedrive",
        "application_id": application_id,
        "artifact_hash": artifact_hash,
        "destination": str(delivery_report.get("destination") or ""),
        "delivery_report_path": str(delivery_report_path),
        "delivery_report_hash": delivery_report_hash,
        "blocker_reason": blocker_reason,
    }
    write_json(receipt_path, receipt_payload)
    receipt_hash = sha256_file(receipt_path)
    with database.transaction(immediate=True) as conn:
        conn.execute(
            """
            INSERT INTO deliveries
                (delivery_id, application_id, artifact_version_id, channel, target,
                 status, report_path, report_hash, payload_json, delivered_at)
            VALUES (?, ?, NULL, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(delivery_id) DO UPDATE SET
                target = excluded.target,
                status = excluded.status,
                report_path = excluded.report_path,
                report_hash = excluded.report_hash,
                payload_json = excluded.payload_json,
                delivered_at = excluded.delivered_at
            """,
            (
                delivery_id,
                application_id,
                "onedrive",
                str(delivery_report.get("destination") or ""),
                "delivered_unapproved",
                str(receipt_path),
                receipt_hash,
                json.dumps(receipt_payload, ensure_ascii=False, sort_keys=True),
                now,
            ),
        )
    from career.services.applications_v2 import synchronize_application_projection

    synchronize_application_projection(application_id, database, workspace_root=root)
    return {
        "status": "delivered_unapproved",
        "delivery_id": delivery_id,
        "receipt_path": str(receipt_path),
        "artifact_hash": artifact_hash,
        "destination": str(delivery_report.get("destination") or ""),
        "blocker_reason": blocker_reason,
    }


class CanonicalDeliveryCellAdapter:
    """Lazy adapter for the canonical rclone delivery command.

    Construction never reads configuration or invokes rclone.  The external
    process is reached only from ``deliver_cell`` after the cell lock and
    receipt preflight have succeeded.
    """

    def __init__(self, *, env: Mapping[str, str] | None = None) -> None:
        self._env = env

    def preflight(self) -> tuple[str, str]:
        env = self._env if self._env is not None else os.environ
        remote = str(env.get("RCLONE_ONEDRIVE_REMOTE") or "").strip()
        folder = str(env.get("RCLONE_ONEDRIVE_DELIVERY_DIR") or "").strip()
        if not remote or not folder:
            raise RuntimeError("delivery preflight requires RCLONE_ONEDRIVE_REMOTE and RCLONE_ONEDRIVE_DELIVERY_DIR")
        if folder != "01_armel/Curriculos/personalizados" and not folder.startswith("01_armel/Curriculos/personalizados/"):
            raise RuntimeError("delivery preflight rejected a destination outside the canonical folder")
        if shutil.which("rclone") is None:
            raise RuntimeError("delivery preflight requires configured rclone")
        return remote, folder

    def deliver_cell(self, request: Mapping[str, Any], artifact: bytes) -> dict[str, str]:
        remote, folder = self.preflight()
        artifact_path = Path(str(request.get("artifact_path") or ""))
        report_path = Path(str(request.get("delivery_report_path") or ""))
        if not artifact_path.is_file() or artifact_path.read_bytes() != artifact:
            raise RuntimeError("delivery preflight could not verify the exact cellular DOCX")
        if not report_path.is_absolute():
            raise RuntimeError("cellular delivery requires an absolute scoped report path")
        command = [
            str(canonical_python_executable()),
            str((ROOT / "scripts" / "deliver_artifact.py").resolve()),
            "--file", str(artifact_path), "--remote", remote, "--folder", folder,
            "--report", str(report_path),
        ]
        delivery_filename = str(request.get("delivery_filename") or "").strip()
        if delivery_filename:
            if Path(delivery_filename).name != delivery_filename:
                raise RuntimeError("cellular delivery filename must be a basename")
            command.extend(["--filename", delivery_filename])
        result = subprocess.run(
            command,
            cwd=ROOT,
            env=canonical_subprocess_environment(),
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            raise RuntimeError(f"canonical delivery failed: {result.stderr[-500:] or result.stdout[-500:]}")
        try:
            payload = json.loads(report_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise RuntimeError("canonical delivery returned an invalid scoped report") from exc
        if payload.get("status") != "delivered":
            raise RuntimeError(f"canonical delivery did not deliver: {payload.get('status')}")
        return {
            "delivery_id": str(payload.get("destination") or ""),
            "url": str(payload.get("destination") or ""),
        }
