from __future__ import annotations

from pathlib import Path

from career.paths import ROOT
from career.services.persistence.path_portability import canonical_artifact_path


def apply(conn) -> None:
    if not _table_exists(conn, "artifact_versions"):
        return
    rows = conn.execute(
        """
        SELECT version_id, path, content_hash, review_report_path, review_report_hash
          FROM artifact_versions
         WHERE path IS NOT NULL OR review_report_path IS NOT NULL
        """
    ).fetchall()
    for row in rows:
        artifact_path = (
            canonical_artifact_path(
                Path(str(row["path"])),
                root=ROOT,
                expected_hash=str(row["content_hash"]),
            )
            if row["path"]
            else None
        )
        review_path = (
            canonical_artifact_path(
                Path(str(row["review_report_path"])),
                root=ROOT,
                expected_hash=str(row["review_report_hash"]),
            )
            if row["review_report_path"]
            else None
        )
        if artifact_path == row["path"] and review_path == row["review_report_path"]:
            continue
        conn.execute(
            """
            UPDATE artifact_versions
               SET path = ?, review_report_path = ?
             WHERE version_id = ?
            """,
            (artifact_path, review_path, str(row["version_id"])),
        )


def _table_exists(conn, table_name: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
        (table_name,),
    ).fetchone()
    return row is not None
