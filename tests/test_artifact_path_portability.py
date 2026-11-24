from __future__ import annotations

import hashlib
import tempfile
import unittest
from pathlib import Path

from career.services.persistence.path_portability import (
    canonical_artifact_path,
    resolve_artifact_path,
)


class ArtifactPathPortabilityTests(unittest.TestCase):
    def test_canonicalizes_a_profile_mounted_global_path(self) -> None:
        with tempfile.TemporaryDirectory() as tempdir:
            root = Path(tempdir)
            artifact = root / "workspaces" / "vagas_bot_02" / "outputs" / "cv.docx"
            artifact.parent.mkdir(parents=True)
            artifact.write_bytes(b"portable-artifact")
            digest = hashlib.sha256(artifact.read_bytes()).hexdigest()

            canonical = canonical_artifact_path(
                Path("/workspace/candidaturas/outputs/cv.docx"),
                root=root,
                profile_name="vagas_bot_02",
                expected_hash=digest,
            )

            self.assertEqual(canonical, "workspaces/vagas_bot_02/outputs/cv.docx")

    def test_resolves_a_relative_profile_path_from_the_current_workspace(self) -> None:
        with tempfile.TemporaryDirectory() as tempdir:
            root = Path(tempdir)
            artifact = root / "workspaces" / "vagas_bot_01" / "outputs" / "cv.docx"
            artifact.parent.mkdir(parents=True)
            artifact.write_bytes(b"portable-artifact")
            digest = hashlib.sha256(artifact.read_bytes()).hexdigest()

            resolved = resolve_artifact_path(
                "workspaces/vagas_bot_01/outputs/cv.docx",
                root=root,
                expected_hash=digest,
            )

            self.assertEqual(resolved, artifact.resolve())

    def test_recovers_an_immutable_copy_when_the_published_basename_was_reused(self) -> None:
        with tempfile.TemporaryDirectory() as tempdir:
            root = Path(tempdir)
            artifact = root / "workspaces" / "vagas_bot_02" / "state" / "run" / "cv_v2.docx"
            artifact.parent.mkdir(parents=True)
            artifact.write_bytes(b"immutable-copy")
            digest = hashlib.sha256(artifact.read_bytes()).hexdigest()

            resolved = resolve_artifact_path(
                "workspaces/vagas_bot_02/outputs/cv.docx",
                root=root,
                expected_hash=digest,
            )

            self.assertEqual(resolved, artifact.resolve())
