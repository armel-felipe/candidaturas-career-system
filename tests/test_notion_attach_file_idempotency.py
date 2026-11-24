"""Regressão NOTION-008: anexo no Notion não duplica e não falha por receipt.

Defeito reproduzido na Riachuelo (2026-09-24, Notion `689`):

1. `attach_file_to_record()` chamava `update_page` e só depois gravava o
   receipt. Com o receipt root-owned no runtime do bot, a escrita falhava com
   `PermissionError`, o comando retornava erro **depois** de o anexo ter sido
   aplicado e a retentativa do operador duplicava o mesmo DOCX na propriedade
   `files` (mesmo `sha256`, duas entradas idênticas).
2. Não havia deduplicação pela propriedade remota: a idempotência dependia
   exclusivamente do receipt que não pôde ser gravado.

Comportamento esperado depois da correção:

- receipt em `pending` antes da mutação remota e `attached` depois, sem abortar
  o comando quando a gravação falha (`receipt_status="unavailable"`);
- retentativa sem receipt reconhece o arquivo já presente pelo nome e não
  reenvia (`already_attached`, `identity_source="name_only"`);
- `--force` continua permitindo subir uma nova versão de mesmo nome.
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import notion_sync  # noqa: E402

SCHEMA = {"properties": {"vaga documento": {"id": "files-prop", "type": "files"}}}


def _page(files: list[dict]) -> dict:
    return {
        "id": "page-689",
        "properties": {
            "Etapa Funil": {"type": "status", "status": {"name": "Fila Agente"}},
            "vaga documento": {"id": "files-prop", "type": "files", "files": files},
        },
    }


class AttachFileIdempotencyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary_dir.cleanup)
        self.root = Path(self.temporary_dir.name)
        self.attachment = self.root / "cv_impulso.docx"
        self.attachment.write_bytes(b"docx bytes v1")

    def _attach(
        self,
        *,
        page: dict,
        receipt_path: Path,
        dry_run: bool = False,
        force: bool = False,
        update_calls: list[dict] | None = None,
        upload_calls: list[dict] | None = None,
    ) -> dict:
        update_calls = update_calls if update_calls is not None else []
        upload_calls = upload_calls if upload_calls is not None else []

        def _create(*_args):
            upload_calls.append({"called": True})
            return {"id": "upload-1", "status": "pending"}

        with mock.patch.object(notion_sync, "resolve_page_by_record_id", return_value=page), mock.patch.object(
            notion_sync, "discover_data_source_id", return_value="data-source"
        ), mock.patch.object(
            notion_sync, "retrieve_data_source", return_value=SCHEMA
        ), mock.patch.object(
            notion_sync, "create_file_upload", side_effect=_create
        ), mock.patch.object(
            notion_sync, "send_file_upload", return_value={"id": "upload-1", "status": "uploaded"}
        ), mock.patch.object(
            notion_sync,
            "update_page",
            side_effect=lambda _token, _page_id, payload: update_calls.append(payload) or {"id": "page-689"},
        ):
            return notion_sync.attach_file_to_record(
                "token",
                "database",
                689,
                self.attachment,
                property_name="vaga documento",
                dry_run=dry_run,
                force=force,
                workspace_root=self.root,
                receipt_path=receipt_path,
            )

    def test_unwritable_receipt_does_not_fail_after_update(self):
        blocked_parent = self.root / "blocked"
        blocked_parent.write_text("not a directory", encoding="utf-8")
        (self.root / ".career-state").write_text("not a directory", encoding="utf-8")
        receipt_path = blocked_parent / "receipts.json"
        updates: list[dict] = []

        result = self._attach(page=_page([]), receipt_path=receipt_path, update_calls=updates)

        self.assertEqual(result["status"], "attached")
        self.assertEqual(result["receipt_status"], "unavailable")
        self.assertEqual(len(updates), 1)
        self.assertTrue(result["sha256"])

    def test_retry_after_unwritable_receipt_does_not_duplicate(self):
        blocked_parent = self.root / "blocked"
        blocked_parent.write_text("not a directory", encoding="utf-8")
        (self.root / ".career-state").write_text("not a directory", encoding="utf-8")
        receipt_path = blocked_parent / "receipts.json"
        updates: list[dict] = []
        uploads: list[dict] = []
        page = _page([])

        first = self._attach(
            page=page, receipt_path=receipt_path, update_calls=updates, upload_calls=uploads
        )
        self.assertEqual(first["status"], "attached")

        page = _page([{"type": "file_upload", "file_upload": {"id": "upload-1"}, "name": "cv_impulso.docx"}])
        second = self._attach(
            page=page, receipt_path=receipt_path, update_calls=updates, upload_calls=uploads
        )

        self.assertEqual(second["status"], "already_attached")
        self.assertEqual(second["identity_source"], "name_only")
        self.assertEqual(len(uploads), 1)
        self.assertEqual(len(updates), 1)

    def test_receipt_falls_back_to_scoped_directory(self):
        blocked_parent = self.root / "blocked"
        blocked_parent.write_text("not a directory", encoding="utf-8")
        receipt_path = blocked_parent / "receipts.json"

        result = self._attach(page=_page([]), receipt_path=receipt_path)

        self.assertEqual(result["receipt_status"], "ok")
        self.assertIn(".career-state/notion_receipts/receipts.json", result["receipt_path"])

    def test_same_name_requires_force_to_upload_new_version(self):
        page = _page([{"type": "file_upload", "file_upload": {"id": "upload-old"}, "name": "cv_impulso.docx"}])
        receipt_path = self.root / ".career-state" / "receipts.json"
        updates: list[dict] = []

        blocked = self._attach(page=page, receipt_path=receipt_path, update_calls=updates)
        self.assertEqual(blocked["status"], "already_attached")
        self.assertEqual(updates, [])

        forced = self._attach(page=page, receipt_path=receipt_path, force=True, update_calls=updates)
        self.assertEqual(forced["status"], "attached")
        self.assertEqual(len(updates), 1)

    def test_dry_run_reports_would_attach_false_when_name_exists(self):
        page = _page([{"type": "file_upload", "file_upload": {"id": "upload-old"}, "name": "cv_impulso.docx"}])

        result = self._attach(
            page=page, receipt_path=self.root / "receipts.json", dry_run=True
        )

        self.assertEqual(result["status"], "dry_run")
        self.assertFalse(result["would_attach"])
        self.assertEqual(result["existing_match"], "name_only")

    def test_receipt_is_pending_before_update_and_attached_after(self):
        receipt_path = self.root / ".career-state" / "receipts.json"
        observed: list[str] = []

        def _capture(_token, _page_id, payload):
            payloads = json.loads(receipt_path.read_text(encoding="utf-8"))
            observed.extend(entry["status"] for entry in payloads["attachments"].values())
            return {"id": "page-689"}

        with mock.patch.object(notion_sync, "resolve_page_by_record_id", return_value=_page([])), mock.patch.object(
            notion_sync, "discover_data_source_id", return_value="data-source"
        ), mock.patch.object(
            notion_sync, "retrieve_data_source", return_value=SCHEMA
        ), mock.patch.object(
            notion_sync, "create_file_upload", return_value={"id": "upload-1", "status": "pending"}
        ), mock.patch.object(
            notion_sync, "send_file_upload", return_value={"id": "upload-1", "status": "uploaded"}
        ), mock.patch.object(
            notion_sync, "update_page", side_effect=_capture
        ):
            result = notion_sync.attach_file_to_record(
                "token",
                "database",
                689,
                self.attachment,
                property_name="vaga documento",
                workspace_root=self.root,
                receipt_path=receipt_path,
            )

        self.assertEqual(observed, ["pending"])
        self.assertEqual(result["receipt_status"], "ok")
        stored = json.loads(receipt_path.read_text(encoding="utf-8"))["attachments"]
        self.assertEqual([entry["status"] for entry in stored.values()], ["attached"])


if __name__ == "__main__":
    unittest.main()
