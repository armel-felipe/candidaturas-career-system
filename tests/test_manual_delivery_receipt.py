from __future__ import annotations

import json
from pathlib import Path

import pytest

from career.services.applications_v2 import ApplicationStage, build_sqlite_application_projection
from career.services.database import Database
from career.services.delivery import register_unapproved_delivery, register_verified_delivery
from career.services.persistence.analysis_repository import AnalysisRepository
from career.services.persistence.application_repository import (
    ApplicationIdentity,
    ApplicationRepository,
)
from career.services.persistence.artifact_repository import ArtifactRepository
from career.services.persistence.gate_repository import GateReceipt, GateRepository
from career.utils import sha256_file, sha256_text


def _prepare_approved_cv(root: Path, db: Database):
    applications = ApplicationRepository(db)
    analysis = AnalysisRepository(db)
    gates = GateRepository(db)
    # Keep the repository's production path semantics: an artifact outside
    # the project root is stored as an absolute path and remains portable in
    # the projection test.
    artifacts = ArtifactRepository(db)
    application = applications.create_application(
        ApplicationIdentity(
            application_id="notion-628",
            company="Soon",
            role="Gerente de operações sênior",
            fingerprint="f" * 64,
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
    revision_id = analysis.create_revision(
        application.application_id,
        {"fingerprint": application.fingerprint, "keywords": [], "stories": []},
        sha256_text("fit-map"),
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
    artifact_path = root / "cv.docx"
    artifact_path.write_bytes(b"approved-docx")
    artifact = artifacts.register(
        application.application_id,
        "cv",
        artifact_path,
        None,
        revision_id,
        "run-cv",
    )
    review_path = root / "cv-review.json"
    review_path.write_text(
        json.dumps(
            {
                "kind": "cv",
                "artifact": str(artifact_path),
                "company": application.company,
                "role": application.role,
                "artifact_sha256": sha256_file(artifact_path),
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
            input_hash=sha256_file(artifact_path),
            output_hash=sha256_file(review_path),
            revision_id=revision_id,
        )
    )
    approved = artifacts.mark_review_passed(
        artifact.artifact_id,
        receipt_id=review_receipt,
        report_path=review_path,
    )
    return application, approved, artifact_path


def test_manual_delivery_records_receipt_for_canonical_projection(tmp_path: Path) -> None:
    db = Database(db_path=tmp_path / "runtime.db")
    try:
        application, artifact, artifact_path = _prepare_approved_cv(tmp_path, db)
        external_report = tmp_path / "delivery-report.json"
        external_report.write_text(
            json.dumps(
                {
                    "status": "delivered",
                    "destination": "onedrive:01_armel/Curriculos/personalizados/cv.docx",
                }
            ),
            encoding="utf-8",
        )
        receipt_path = tmp_path / "delivery-receipt.json"

        result = register_verified_delivery(
            database=db,
            application_id=application.application_id,
            artifact_path=artifact_path,
            delivery_report_path=external_report,
            receipt_path=receipt_path,
            workspace_root=tmp_path,
        )
        repeated = register_verified_delivery(
            database=db,
            application_id=application.application_id,
            artifact_path=artifact_path,
            delivery_report_path=external_report,
            receipt_path=receipt_path,
            workspace_root=tmp_path,
        )

        assert result["status"] == "delivered"
        assert repeated["delivery_id"] == result["delivery_id"]
        assert receipt_path.is_file()
        projection = build_sqlite_application_projection(application.application_id, db)
        assert projection.stage is ApplicationStage.NOTION_PENDING
        assert projection.next_required_step == "sync_notion"
        assert db.fetch_one(
            "SELECT COUNT(*) AS count FROM deliveries WHERE application_id = ?",
            (application.application_id,),
        )["count"] == 1
    finally:
        db.close()


def test_unapproved_manual_delivery_is_visible_but_does_not_satisfy_delivery_gate(tmp_path: Path) -> None:
    db = Database(db_path=tmp_path / "runtime.db")
    try:
        application, _artifact, artifact_path = _prepare_approved_cv(tmp_path, db)
        external_report = tmp_path / "unapproved-delivery-report.json"
        external_report.write_text(
            json.dumps(
                {
                    "status": "delivered",
                    "destination": "onedrive:01_armel/Curriculos/personalizados/cv.docx",
                }
            ),
            encoding="utf-8",
        )
        receipt_path = tmp_path / "unapproved-delivery-receipt.json"

        result = register_unapproved_delivery(
            database=db,
            application_id=application.application_id,
            artifact_path=artifact_path,
            delivery_report_path=external_report,
            receipt_path=receipt_path,
            blocker_reason="delivery_not_approved_by_cv_gate",
            workspace_root=tmp_path,
        )

        assert result["status"] == "delivered_unapproved"
        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        assert receipt["artifact_hash"] == sha256_file(artifact_path)
        assert receipt["destination"].endswith("cv.docx")
        assert receipt["delivery_report_path"] == str(external_report.resolve())
        assert receipt["delivery_report_hash"] == sha256_file(external_report)
        assert receipt["blocker_reason"] == "delivery_not_approved_by_cv_gate"
        row = db.fetch_one(
            "SELECT artifact_version_id, status, payload_json FROM deliveries WHERE application_id = ?",
            (application.application_id,),
        )
        assert row["artifact_version_id"] is None
        assert row["status"] == "delivered_unapproved"
        projection = build_sqlite_application_projection(application.application_id, db)
        assert projection.stage is ApplicationStage.ONEDRIVE_PENDING
        assert projection.next_required_step == "reconcile_unapproved_delivery"
        assert projection.compatibility_payload["delivery_status"] == "delivered_unapproved"
        assert db.fetch_one(
            "SELECT status FROM artifact_versions WHERE application_id = ? AND kind = 'cv'",
            (application.application_id,),
        )["status"] == "review_passed"
        assert db.fetch_one(
            "SELECT COUNT(*) AS count FROM artifact_versions WHERE application_id = ? AND kind = 'cv'",
            (application.application_id,),
        )["count"] == 1
    finally:
        db.close()


def test_verified_delivery_still_requires_a_reviewed_current_artifact(tmp_path: Path) -> None:
    db = Database(db_path=tmp_path / "runtime.db")
    try:
        application, _artifact, artifact_path = _prepare_approved_cv(tmp_path, db)
        external_report = tmp_path / "delivery-report.json"
        external_report.write_text(
            json.dumps(
                {
                    "status": "delivered",
                    "destination": "onedrive:01_armel/Curriculos/personalizados/cv.docx",
                }
            ),
            encoding="utf-8",
        )
        receipt_path = tmp_path / "delivery-receipt.json"

        result = register_verified_delivery(
            database=db,
            application_id=application.application_id,
            artifact_path=artifact_path,
            delivery_report_path=external_report,
            receipt_path=receipt_path,
            workspace_root=tmp_path,
        )

        assert result["status"] == "delivered"
        projection = build_sqlite_application_projection(application.application_id, db)
        assert projection.compatibility_payload["delivery_status"] == "delivered"
        assert projection.next_required_step == "sync_notion"
    finally:
        db.close()


def test_verified_delivery_rejects_an_artifact_without_registered_validation(tmp_path: Path) -> None:
    db = Database(db_path=tmp_path / "runtime.db")
    try:
        application = ApplicationRepository(db).create_application(
            ApplicationIdentity(
                application_id="app-without-artifact",
                company="Example",
                role="Operations Lead",
                fingerprint="a" * 64,
            )
        )
        artifact_path = tmp_path / "unreviewed.docx"
        artifact_path.write_bytes(b"unreviewed file")
        external_report = tmp_path / "delivery-report.json"
        external_report.write_text(
            json.dumps(
                {
                    "status": "delivered",
                    "destination": "onedrive:01_armel/Curriculos/personalizados/unreviewed.docx",
                }
            ),
            encoding="utf-8",
        )

        with pytest.raises(ValueError, match="not bound to exactly one current CV artifact"):
            register_verified_delivery(
                database=db,
                application_id=application.application_id,
                artifact_path=artifact_path,
                delivery_report_path=external_report,
                receipt_path=tmp_path / "receipt.json",
                workspace_root=tmp_path,
            )
    finally:
        db.close()


def test_unapproved_delivery_projects_when_application_has_no_artifact_version(tmp_path: Path) -> None:
    db = Database(db_path=tmp_path / "runtime.db")
    try:
        application = ApplicationRepository(db).create_application(
            ApplicationIdentity(
                application_id="app-no-artifact-version",
                company="Example",
                role="Operations Lead",
                fingerprint="b" * 64,
            )
        )
        artifact_path = tmp_path / "delivered-without-registration.docx"
        artifact_path.write_bytes(b"delivered but not registered")
        external_report = tmp_path / "delivery-report.json"
        external_report.write_text(
            json.dumps(
                {
                    "status": "delivered",
                    "destination": "onedrive:01_armel/Curriculos/personalizados/cv.docx",
                }
            ),
            encoding="utf-8",
        )
        register_unapproved_delivery(
            database=db,
            application_id=application.application_id,
            artifact_path=artifact_path,
            delivery_report_path=external_report,
            receipt_path=tmp_path / "unapproved-receipt.json",
            blocker_reason="artifact_version_missing",
            workspace_root=tmp_path,
        )

        projection = build_sqlite_application_projection(application.application_id, db)

        assert projection.cv_artifact_id is None
        assert projection.compatibility_payload["delivery_status"] == "delivered_unapproved"
        assert projection.compatibility_payload["delivery_blocker_reason"] == "artifact_version_missing"
        assert db.fetch_one(
            "SELECT COUNT(*) AS count FROM artifact_versions WHERE application_id = ?",
            (application.application_id,),
        )["count"] == 0
    finally:
        db.close()
