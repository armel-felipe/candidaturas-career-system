from __future__ import annotations

import json
from pathlib import Path

import pytest

from career.services.applications_v2 import ApplicationStage, build_sqlite_application_projection
from career.services.database import Database
from career.services.notion_persistence import register_direct_notion_sync
from career.services.persistence.analysis_repository import AnalysisRepository
from career.services.persistence.application_repository import ApplicationIdentity, ApplicationRepository
from career.services.persistence.artifact_repository import ArtifactRepository
from career.services.persistence.gate_repository import GateReceipt, GateRepository
from career.utils import sha256_file, sha256_text, utc_now_iso


def _ready_application(tmp_path: Path):
    db = Database(tmp_path / "control-plane" / "career.db")
    db.migrate()
    applications = ApplicationRepository(db)
    gates = GateRepository(db)
    analysis = AnalysisRepository(db)
    artifacts = ArtifactRepository(db, workspace_root=tmp_path)
    application = applications.create_application(
        ApplicationIdentity(
            application_id="app-direct-notion",
            company="Acme",
            role="Director",
            fingerprint="f" * 64,
            source_type="linkedin_job",
            source_url="https://example.test/job/1",
            funil_stage="Fila Agente",
        )
    )
    gates.record(
        GateReceipt(
            application_id=application.application_id,
            application_fingerprint=application.fingerprint or "",
            run_id="run-description",
            gate="job_description_saved",
            validator="project.save_job_description",
            input_hash=sha256_text("description-input"),
            output_hash=sha256_text("description-output"),
        )
    )
    revision_id = analysis.create_revision(
        application.application_id,
        {"fingerprint": application.fingerprint, "keywords": [], "stories": []},
        sha256_text("fit-map"),
    )
    gates.record(
        GateReceipt(
            application_id=application.application_id,
            application_fingerprint=application.fingerprint or "",
            run_id="run-fit-map",
            gate="fit_map_draft_valid",
            validator="fit_map.validate_draft",
            input_hash=sha256_text("draft-input"),
            output_hash=sha256_text("draft-output"),
        )
    )
    for gate, validator in (
        ("fit_map_built", "fit_map.build"),
        ("fit_map_scored", "fit_map.score"),
        ("fit_map_validated", "fit_map.validate"),
    ):
        gates.record(
            GateReceipt(
                application_id=application.application_id,
                application_fingerprint=application.fingerprint or "",
                run_id="run-fit-map",
                gate=gate,
                validator=validator,
                input_hash=sha256_text(f"{gate}-input"),
                output_hash=sha256_text(f"{gate}-output"),
                revision_id=revision_id,
            )
        )
    cv_path = tmp_path / "outputs" / "cv.docx"
    cv_path.parent.mkdir(parents=True)
    cv_path.write_bytes(b"approved cv")
    cv = artifacts.register(
        application.application_id,
        "cv",
        cv_path,
        None,
        revision_id,
        "run-cv",
    )
    report_path = tmp_path / "cv-review.json"
    report_path.write_text(
        json.dumps(
            {
                "kind": "cv",
                "artifact": str(cv_path),
                "artifact_sha256": sha256_file(cv_path),
                "company": application.company,
                "role": application.role,
                "approved": True,
                "approved_for_delivery": True,
                "ats_policy": {},
                "blockers": [],
                "warnings": [],
                "totals": {},
                "weight_total_checks": [],
                "minor_checks": [],
            }
        ),
        encoding="utf-8",
    )
    review_receipt = gates.record(
        GateReceipt(
            application_id=application.application_id,
            application_fingerprint=application.fingerprint or "",
            run_id="run-cv",
            gate="cv_review_passed",
            validator="cv.review",
            input_hash=sha256_file(cv_path),
            output_hash=sha256_file(report_path),
            revision_id=revision_id,
        )
    )
    approved = artifacts.mark_review_passed(
        cv.artifact_id,
        receipt_id=review_receipt,
        report_path=report_path,
    )
    delivery_path = tmp_path / "delivery.json"
    delivery_payload = {
        "status": "delivered",
        "application_id": application.application_id,
        "artifact_version_id": approved.artifact_id,
        "artifact_hash": approved.content_hash,
        "source_revision_id": approved.source_revision_id,
        "positioning_revision_id": approved.positioning_revision_id,
        "run_id": approved.run_id,
    }
    delivery_path.write_text(json.dumps(delivery_payload), encoding="utf-8")
    db.get_connection().execute(
        """INSERT INTO deliveries
           (delivery_id, application_id, artifact_version_id, channel, target,
            status, report_path, report_hash, payload_json, delivered_at)
           VALUES (?, ?, ?, 'onedrive', ?, 'delivered', ?, ?, ?, ?)""",
        (
            "delivery-1",
            application.application_id,
            approved.artifact_id,
            "01_armel/Curriculos/personalizados",
            str(delivery_path),
            sha256_file(delivery_path),
            json.dumps(delivery_payload),
            utc_now_iso(),
        ),
    )
    db.get_connection().commit()
    return db, application, revision_id, approved


def test_direct_notion_sync_persists_verified_receipt_and_seals_package(tmp_path: Path) -> None:
    db, application, _revision_id, artifact = _ready_application(tmp_path)

    result = register_direct_notion_sync(
        database=db,
        application_id=application.application_id,
        page_id="page-direct-1",
        url="https://notion.test/page-direct-1",
        action="direct_update",
        receipt_path=tmp_path / "receipts" / "notion.json",
        workspace_root=tmp_path,
    )

    assert result["status"] == "persisted"
    assert result["artifact_version_id"] == artifact.artifact_id
    record = db.fetch_one("SELECT * FROM notion_records WHERE application_id = ?", (application.application_id,))
    sync = db.fetch_one("SELECT * FROM notion_syncs WHERE application_id = ?", (application.application_id,))
    assert record["notion_page_id"] == "page-direct-1"
    assert sync["status"] == "succeeded"
    payload = json.loads(sync["payload_json"])
    assert payload["application_id"] == application.application_id
    assert payload["artifact_version_id"] == artifact.artifact_id
    assert payload["fit_map_revision_id"] == _revision_id
    assert payload["fit_map_fingerprint"] == "f" * 64
    assert Path(payload["receipt_path"]).is_file()
    assert build_sqlite_application_projection(
        application.application_id,
        db,
        workspace_root=tmp_path,
    ).stage is ApplicationStage.CORE_PACKAGE_SEALED


def test_direct_notion_sync_is_idempotent_for_same_remote_write(tmp_path: Path) -> None:
    db, application, _revision_id, artifact = _ready_application(tmp_path)
    receipt_path = tmp_path / "receipts" / "notion.json"

    first = register_direct_notion_sync(
        database=db,
        application_id=application.application_id,
        page_id="page-direct-1",
        url="https://notion.test/page-direct-1",
        action="direct_update",
        receipt_path=receipt_path,
        workspace_root=tmp_path,
    )
    second = register_direct_notion_sync(
        database=db,
        application_id=application.application_id,
        page_id="page-direct-1",
        url="https://notion.test/page-direct-1",
        action="direct_update",
        receipt_path=receipt_path,
        workspace_root=tmp_path,
    )

    assert first["sync_id"] == second["sync_id"]
    assert second["status"] == "already_persisted"
    assert db.fetch_one(
        "SELECT COUNT(*) AS count FROM notion_syncs WHERE application_id = ?",
        (application.application_id,),
    )["count"] == 1
    assert second["artifact_version_id"] == artifact.artifact_id


def test_direct_notion_sync_rejects_missing_remote_identity(tmp_path: Path) -> None:
    db, application, _revision_id, _artifact = _ready_application(tmp_path)

    with pytest.raises(ValueError, match="page_id and url"):
        register_direct_notion_sync(
            database=db,
            application_id=application.application_id,
            page_id="",
            url="",
            action="direct_update",
            workspace_root=tmp_path,
        )
