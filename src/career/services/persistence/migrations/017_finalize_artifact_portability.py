from __future__ import annotations

from pathlib import Path

from career.paths import ROOT
from career.services.persistence.path_portability import canonical_artifact_path


def apply(conn) -> None:
    if not _table_exists(conn, "artifact_versions"):
        return
    for row in conn.execute(
        """
        SELECT version_id, path, content_hash, review_report_path, review_report_hash
          FROM artifact_versions
         WHERE path IS NOT NULL OR review_report_path IS NOT NULL
        """
    ).fetchall():
        path = _canonical(row["path"], row["content_hash"])
        report_path = _canonical(row["review_report_path"], row["review_report_hash"])
        if path == row["path"] and report_path == row["review_report_path"]:
            continue
        conn.execute(
            "UPDATE artifact_versions SET path = ?, review_report_path = ? WHERE version_id = ?",
            (path, report_path, str(row["version_id"])),
        )


def _canonical(value, expected_hash):
    if not value:
        return None
    return canonical_artifact_path(
        Path(str(value)),
        root=ROOT,
        expected_hash=str(expected_hash) if expected_hash else None,
    )


def _table_exists(conn, table_name: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
        (table_name,),
    ).fetchone()
    return row is not None

