from __future__ import annotations

import json
import hashlib
import importlib.util
import os
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from career.services.database import Database
from career.services.persistence.analysis_repository import AnalysisRepository
from career.services.persistence.application_repository import (
    ApplicationIdentity,
    ApplicationRepository,
)
from career.services.persistence.artifact_repository import ArtifactRepository
from career.services.persistence.gate_repository import GateReceipt, GateRepository
from career.services.reconciliation import MigrationImporter, Reconciler
from career.services.applications_v2 import synchronize_application_projection
from career.utils import sha256_file, sha256_text


CELLULAR_RECONCILE_SCRIPT = ROOT / "scripts" / "reconcile_cellular_run.py"


def _load_cellular_reconcile_module():
    spec = importlib.util.spec_from_file_location(
        "reconcile_cellular_run_for_test", CELLULAR_RECONCILE_SCRIPT
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ReconciliationTests(unittest.TestCase):
    def _seed_canonical_application(self, root: Path, db: Database):
        application_id = "notion_639"
        fingerprint = sha256_text("canonical job description")
        applications = ApplicationRepository(db)
        application = applications.create_application(
            ApplicationIdentity(
                application_id=application_id,
                company="Shopee",
                role="Gerente de Custo Logístico",
                notion_id="639",
                fingerprint=None,
                source_type="notion_record",
            )
        )
        app_dir = root / ".career-state" / "applications_v2" / application_id
        app_dir.mkdir(parents=True)
        job_path = app_dir / "job_description.md"
        job_path.write_text("canonical job description", encoding="utf-8")
        fit_map_path = app_dir / "fit_map.json"
        fit_map_path.write_text(
            json.dumps(
                {
                    "metadata": {"job_fingerprint": fingerprint},
                    "nota_aderencia": {"final": 7.0},
                }
            ),
            encoding="utf-8",
        )
        now = "2026-09-09T00:00:00+00:00"
        description_id = "job_canonical_639"
        application_revision_id = "rev_canonical_639"
        with db.transaction(immediate=True) as conn:
            conn.execute(
                """
                INSERT INTO job_descriptions
                    (description_id, application_id, source_id, language, content,
                     content_hash, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    description_id,
                    application_id,
                    None,
                    "pt-BR",
                    "canonical job description",
                    fingerprint,
                    now,
                ),
            )
            conn.execute(
                """
                INSERT INTO application_revisions
                    (revision_id, application_id, revision_kind, fingerprint,
                     source_hash, payload_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    application_revision_id,
                    application_id,
                    "job_description",
                    fingerprint,
                    fingerprint,
                    json.dumps({"job_description_id": description_id}),
                    now,
                ),
            )
            conn.execute(
                "UPDATE applications SET job_description_path = ? WHERE id = ?",
                (".career-state/applications_v2/notion_639/job_description.md", application_id),
            )
        gates = GateRepository(db)
        gates.record(
            GateReceipt(
                application_id=application_id,
                application_fingerprint=fingerprint,
                run_id="run-canonical-639",
                gate="job_description_saved",
                validator="project.save_job_description",
                input_hash=sha256_text("input"),
                output_hash=sha256_text("output"),
            )
        )
        analysis = AnalysisRepository(db)
        revision_id = analysis.create_revision(
            application_id,
            {
                "metadata": {"job_fingerprint": fingerprint},
                "nota_aderencia": {"final": 7.0},
            },
            sha256_text("canonical fit map"),
            application_revision_id=application_revision_id,
        )
        gates.record(
            GateReceipt(
                application_id=application_id,
                application_fingerprint=fingerprint,
                run_id="run-canonical-639",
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
                    application_id=application_id,
                    application_fingerprint=fingerprint,
                    run_id="run-canonical-639",
                    gate=gate,
                    validator=validator,
                    input_hash=sha256_text(gate + "-input"),
                    output_hash=sha256_text(gate + "-output"),
                    revision_id=revision_id,
                )
            )
        return application, fingerprint, fit_map_path

    def test_canonical_application_without_legacy_records_is_not_blocked(self) -> None:
        with tempfile.TemporaryDirectory() as tempdir:
            root = Path(tempdir)
            db = Database(db_path=root / "control-plane" / "career.db")
            self.addCleanup(db.close)
            self._seed_canonical_application(root, db)

            report = Reconciler(db, root).reconcile("notion_639", "dry-run")

            self.assertEqual(report.status, "ready")
            self.assertEqual(report.blockers, ())
            self.assertEqual(report.warnings, ())

    def test_projection_sync_repairs_stale_application_row_idempotently(self) -> None:
        with tempfile.TemporaryDirectory() as tempdir:
            root = Path(tempdir)
            db = Database(db_path=root / "control-plane" / "career.db")
            self.addCleanup(db.close)
            self._seed_canonical_application(root, db)

            before = db.fetch_one(
                "SELECT stage, score, fit_map_path, cv_path FROM applications WHERE id = ?",
                ("notion_639",),
            )
            first = synchronize_application_projection(
                "notion_639", db, workspace_root=root
            )
            second = synchronize_application_projection(
                "notion_639", db, workspace_root=root
            )
            after = db.fetch_one(
                "SELECT stage, score, fit_map_path, cv_path FROM applications WHERE id = ?",
                ("notion_639",),
            )
            events = db.fetch_all(
                """SELECT id FROM workflow_events
                   WHERE application_id = ? AND event = 'canonical_projection_synced'""",
                ("notion_639",),
            )

            self.assertEqual(dict(before), {
                "stage": "analyze_pending",
                "score": None,
                "fit_map_path": None,
                "cv_path": None,
            })
            self.assertTrue(first["changed"])
            self.assertFalse(second["changed"])
            self.assertEqual(first["stage"], "fit_map_validated")
            self.assertEqual(first["next_required_step"], "build_cv")
            self.assertEqual(dict(after), {
                "stage": "fit_map_validated",
                "score": 7.0,
                "fit_map_path": ".career-state/applications_v2/notion_639/fit_map.json",
                "cv_path": None,
            })
            self.assertEqual(len(events), 1)

    def test_projection_reconciler_repairs_without_legacy_records(self) -> None:
        with tempfile.TemporaryDirectory() as tempdir:
            root = Path(tempdir)
            db = Database(db_path=root / "control-plane" / "career.db")
            self.addCleanup(db.close)
            self._seed_canonical_application(root, db)

            first = Reconciler(db, root).reconcile_projection("notion_639", "apply")
            second = Reconciler(db, root).reconcile_projection("notion_639", "apply")
            summary = Reconciler(db, root).reconcile_all("apply")

            self.assertEqual(first.status, "reconciled")
            self.assertEqual(first.applied_changes, 1)
            self.assertEqual(second.status, "reconciled")
            self.assertEqual(second.applied_changes, 0)
            self.assertEqual(summary["application_count"], 1)
            self.assertEqual(summary["reconciled_count"], 0)
            self.assertEqual(summary["blocked_count"], 0)

    def test_projection_reconciler_bulk_records_permission_blockers(self) -> None:
        with tempfile.TemporaryDirectory() as tempdir:
            root = Path(tempdir)
            db = Database(db_path=root / "control-plane" / "career.db")
            self.addCleanup(db.close)
            self._seed_canonical_application(root, db)

            with patch.object(
                Reconciler,
                "reconcile_projection",
                side_effect=PermissionError("review report is unreadable"),
            ):
                summary = Reconciler(db, root).reconcile_all("apply")

            self.assertEqual(summary["status"], "blocked")
            self.assertEqual(summary["blocked_count"], 1)
            self.assertIn("PermissionError", summary["blockers"][0]["reason"])

    def test_apply_projects_canonical_state_idempotently_without_legacy_records(self) -> None:
        with tempfile.TemporaryDirectory() as tempdir:
            root = Path(tempdir)
            db = Database(db_path=root / "control-plane" / "career.db")
            self.addCleanup(db.close)
            _application, fingerprint, fit_map_path = self._seed_canonical_application(root, db)
            cv_path = root / "outputs" / "cv.docx"
            cv_path.parent.mkdir(parents=True)
            cv_path.write_bytes(b"approved canonical cv")
            artifacts = ArtifactRepository(db, workspace_root=root)
            revision_id = AnalysisRepository(db).get_current("notion_639").revision_id
            artifact = artifacts.register(
                "notion_639",
                "cv",
                cv_path,
                None,
                revision_id,
                "run-canonical-cv",
            )
            review_path = root / "outputs" / "cv-review.json"
            review_path.write_text(
                json.dumps(
                    {
                        "kind": "cv",
                        "artifact": str(cv_path),
                        "company": "Shopee",
                        "role": "Gerente de Custo Logístico",
                        "artifact_sha256": sha256_file(cv_path),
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
            review_receipt = GateRepository(db).record(
                GateReceipt(
                    application_id="notion_639",
                    application_fingerprint=fingerprint,
                    run_id="run-canonical-cv",
                    gate="cv_review_passed",
                    validator="cv.review",
                    input_hash=sha256_file(cv_path),
                    output_hash=sha256_file(review_path),
                    revision_id=revision_id,
                )
            )
            artifacts.mark_review_passed(
                artifact.artifact_id,
                receipt_id=review_receipt,
                report_path=review_path,
            )

            applied = Reconciler(db, root).reconcile("notion_639", "apply")
            repeated = Reconciler(db, root).reconcile("notion_639", "apply")
            row = db.fetch_one(
                """
                SELECT stage, score, fit_map_path, cv_path, delivery_profile
                  FROM applications
                 WHERE id = ?
                """,
                ("notion_639",),
            )

            self.assertEqual(applied.status, "reconciled")
            self.assertEqual(applied.applied_changes, 0)
            self.assertEqual(repeated.status, "reconciled")
            self.assertEqual(repeated.applied_changes, 0)
            self.assertEqual(dict(row), {
                "stage": "onedrive_pending",
                "score": 7.0,
                "fit_map_path": str(fit_map_path.relative_to(root)),
                "cv_path": "outputs/cv.docx",
                "delivery_profile": "standard_cv",
            })
    def test_cellular_reconcile_uses_runtime_database_when_db_is_omitted(self) -> None:
        module = _load_cellular_reconcile_module()
        with tempfile.TemporaryDirectory() as tempdir:
            expected = Path(tempdir) / "career.db"
            previous = os.environ.get("CAREER_CONTROL_DB_PATH")
            os.environ["CAREER_CONTROL_DB_PATH"] = str(expected)
            try:
                database = module.open_database(None)
                self.addCleanup(database.close)
                self.assertEqual(database.db_path, expected)
            finally:
                if previous is None:
                    os.environ.pop("CAREER_CONTROL_DB_PATH", None)
                else:
                    os.environ["CAREER_CONTROL_DB_PATH"] = previous

    def test_missing_receipts_preserve_historical_recovery_without_validating_gates(self) -> None:
        with tempfile.TemporaryDirectory() as tempdir:
            root = Path(tempdir)
            app_dir = root / "workspaces" / "vagas_bot_01" / "state" / "applications_v2" / "notion_578"
            (app_dir / "derived").mkdir(parents=True)
            description = "# Diretor de Growth — Conexa\n\nDescrição sanitizada.\n"
            fingerprint = hashlib.sha256(description.encode("utf-8")).hexdigest()
            (app_dir / "identity.json").write_text(
                json.dumps(
                    {
                        "application_id": "notion_578",
                        "notion_id": "578",
                        "company": "Conexa",
                        "role": "Diretor de Growth",
                        "fingerprint": fingerprint,
                    }
                ),
                encoding="utf-8",
            )
            (app_dir / "job_description.md").write_text(description, encoding="utf-8")
            (app_dir / "fit_map.json").write_text(
                json.dumps(
                    {
                        "cargo": "Diretor de Growth",
                        "empresa": "Conexa",
                        "metadata": {"job_fingerprint": fingerprint},
                        "scores": {"final": 8.0},
                        "stories": [],
                    }
                ),
                encoding="utf-8",
            )
            db = Database(db_path=root / "control-plane" / "career.db")
            self.addCleanup(db.close)
            report = MigrationImporter(db, root).dry_run()
            MigrationImporter(db, root).apply(report.report_id)

            reconciliation = Reconciler(db, root).reconcile("notion_578", "dry-run")

            self.assertEqual(reconciliation.status, "historical_unverified")
            self.assertIn("missing_verified_receipts", reconciliation.warnings)
            self.assertEqual(reconciliation.applied_changes, 0)

            applied = Reconciler(db, root).reconcile("notion_578", "apply")
            self.assertEqual(applied.status, "historical_unverified")
            self.assertEqual(applied.applied_changes, 1)
            event = db.fetch_one(
                "SELECT metadata FROM workflow_events WHERE application_id = ? AND event = ?",
                ("notion_578", "legacy_reconciled"),
            )
            self.assertIn("historical_unverified", str(event["metadata"]))


if __name__ == "__main__":
    unittest.main()
