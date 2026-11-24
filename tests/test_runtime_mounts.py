from __future__ import annotations

import unittest
import os
import tempfile
import sys
from pathlib import Path
from unittest import mock

import yaml
from career.services import agent_runner
from career.services.agent_runner import AgentRunRequest, SubprocessAgentRunner


ROOT = Path(__file__).resolve().parents[1]
COMPOSE_FILES = (ROOT / "compose.yaml", ROOT / "app" / "deploy" / "hermes" / "compose.yaml")


class RuntimeMountTests(unittest.TestCase):
    def test_runtime_root_is_traversable_and_context_hook_is_executable(self) -> None:
        # Hermes drops to UID 10000 before invoking tools.  The bind-mounted
        # source tree must therefore be traversable by non-root processes.
        self.assertEqual(ROOT.stat().st_mode & 0o555, 0o555)
        hook = ROOT / "scripts" / "hermes_harness_context_hook.py"
        self.assertEqual(hook.stat().st_mode & 0o111, 0o111)

    def test_canonical_database_honors_runtime_control_db_path(self) -> None:
        from career.services import application_context

        with mock.patch.dict(
            os.environ,
            {"CAREER_CONTROL_DB_PATH": "/workspace/candidaturas/.career-control/career.db"},
            clear=False,
        ):
            database = application_context.canonical_database()
        try:
            self.assertEqual(
                database.db_path,
                Path("/workspace/candidaturas/.career-control/career.db"),
            )
        finally:
            database.close()

    def test_hermes_runner_resolves_absolute_container_binary(self) -> None:
        request = AgentRunRequest(
            stage="fit-map",
            record_key="test-run",
            request_path=ROOT / "README.md",
            instruction="test",
            runner_config={"kind": "hermes", "command": "hermes"},
        )
        with mock.patch.object(agent_runner.shutil, "which", return_value=None), mock.patch.object(
            agent_runner.Path, "is_file", return_value=True
        ):
            command = SubprocessAgentRunner(ROOT).build_command(request)
        self.assertEqual(command[0], "/opt/hermes/bin/hermes")

    def test_hermes_runner_resolves_local_workspace_binary(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            local_binary = root / "hermes-src" / "hermes"
            local_binary.parent.mkdir(parents=True)
            local_binary.write_text("#!/usr/bin/env python3\n", encoding="utf-8")
            local_binary.chmod(0o755)
            local_python = root / "hermes-src" / "venv" / "bin" / "python"
            local_python.parent.mkdir(parents=True)
            local_python.write_text("#!/usr/bin/env python3\n", encoding="utf-8")
            local_python.chmod(0o755)
            request = AgentRunRequest(
                stage="fit-map",
                record_key="test-run",
                request_path=root / "README.md",
                instruction="test",
                runner_config={"kind": "hermes", "command": "hermes"},
            )
            with mock.patch.object(agent_runner.shutil, "which", return_value=None), mock.patch.object(
                agent_runner,
                "CONTAINER_HERMES_BINARY",
                root / "missing-hermes",
                create=True,
            ):
                command = SubprocessAgentRunner(root).build_command(request)
            self.assertEqual(command[:2], [str(local_python), str(local_binary)])

    def test_hermes_cellular_runner_selects_the_active_profile(self) -> None:
        request = AgentRunRequest(
            stage="analyze",
            record_key="test-run",
            request_path=ROOT / "README.md",
            instruction="test",
            runner_config={"kind": "hermes", "command": "hermes"},
        )
        with mock.patch.dict(
            os.environ, {"CAREER_HERMES_PROFILE_NAME": "vagas_bot_01"}, clear=False
        ), mock.patch.object(agent_runner.shutil, "which", return_value=None), mock.patch.object(
            agent_runner.Path, "is_file", return_value=True
        ):
            command = SubprocessAgentRunner(ROOT).build_command(request)
        self.assertEqual(command[0], "/opt/hermes/bin/hermes")
        self.assertEqual(command[1:3], ["--profile", "vagas_bot_01"])
        self.assertIn("-z", command)

    def test_hermes_cellular_runner_honors_request_profile_over_environment(self) -> None:
        request = AgentRunRequest(
            stage="analyze",
            record_key="test-run",
            request_path=ROOT / "README.md",
            instruction="test",
            runner_config={"kind": "hermes", "command": "hermes"},
            profile_name="vagas_bot_02",
        )
        with mock.patch.dict(
            os.environ, {"CAREER_HERMES_PROFILE_NAME": "vagas_bot_01"}, clear=False
        ), mock.patch.object(agent_runner.shutil, "which", return_value=None), mock.patch.object(
            agent_runner.Path, "is_file", return_value=True
        ):
            command = SubprocessAgentRunner(ROOT).build_command(request)
        self.assertEqual(command[1:3], ["--profile", "vagas_bot_02"])

    def test_image_does_not_bake_career_mountpoints(self) -> None:
        """Mountpoints come from compose in direct mode, never from the image.

        The single direct profile mounts the canonical workspace read-write via
        compose; `runtime_verifier._check_runtime_source` explicitly rejects the
        old `.career-control`/`.career-state` overlays.
        """
        dockerfile = (ROOT / "hermes-src" / "Dockerfile").read_text(encoding="utf-8")
        for mountpoint in (
            "/workspace/candidaturas/.career-control",
            "/workspace/candidaturas/.career-state",
            "/workspace/candidaturas/inbox",
            "/workspace/candidaturas/outputs",
        ):
            self.assertNotIn(mountpoint, dockerfile)

    def test_container_image_preinstalls_project_test_dependencies(self) -> None:
        dockerfile = (ROOT / "hermes-src" / "Dockerfile").read_text(encoding="utf-8")
        self.assertIn(
            "--extra dev",
            dockerfile,
            "the bot image must include the locked pytest dependency so the "
            "mounted project test suite can run inside both containers",
        )

    def test_container_python_launcher_prefers_hermes_virtualenv(self) -> None:
        launcher = (ROOT / "scripts" / "python.sh").read_text(encoding="utf-8")
        self.assertIn('/opt/hermes/.venv/bin/python', launcher)

    def test_container_test_runner_isolates_production_environment(self) -> None:
        runner = (ROOT / "scripts" / "test.sh").read_text(encoding="utf-8")
        for variable in (
            "CAREER_CONTROL_DB_PATH",
            "CAREER_AUTHORITY_LEDGER_PATH",
            "CAREER_CONTROL_DB_ID",
            "CAREER_RUNTIME_PERSISTENCE_MODE",
            "CAREER_HERMES_PROFILE_NAME",
        ):
            self.assertIn(
                variable,
                runner,
                f"container test runner must isolate {variable} from production",
            )
        for marker in ("test -w", "mktemp", "tar", "test_root"):
            self.assertIn(
                marker,
                runner,
                "container test runner must execute from writable isolated state",
            )

    def test_container_python_launcher_checks_hermes_before_host_venv(self) -> None:
        launcher = (ROOT / "scripts" / "python.sh").read_text(encoding="utf-8")
        hermes_branch = launcher.index('if [ -f "/opt/hermes/.install_method" ]')
        host_branch = launcher.index('if [ -x "$project_root/.venv/bin/python" ]')
        self.assertLess(
            hermes_branch,
            host_branch,
            "a mounted host .venv must not shadow the container dependency environment",
        )

    def test_only_bot01_mounts_canonical_root_directly_as_writable(self) -> None:
        for compose_path in COMPOSE_FILES:
            payload = yaml.safe_load(compose_path.read_text(encoding="utf-8"))
            self.assertEqual(set(payload["services"]), {"vagas_bot_01"}, compose_path)
            service = payload["services"]["vagas_bot_01"]
            volumes = [str(item) for item in service.get("volumes", [])]
            self.assertIn(
                "/opt/agent-projects/candidaturas:/workspace/candidaturas:rw",
                volumes,
                compose_path,
            )
            self.assertNotIn(
                "/opt/agent-projects/candidaturas:/workspace/candidaturas:ro",
                volumes,
            )
            self.assertFalse(any("/workspaces/vagas_bot_" in item for item in volumes))
            self.assertFalse(any(".career-control:" in item for item in volumes))
            self.assertFalse(any(".career-state:" in item for item in volumes))
            self.assertEqual(service["working_dir"], "/workspace/candidaturas")
            environment = service["environment"]
            for key in (
                "CAREER_CONTROL_DB_PATH",
                "CAREER_AUTHORITY_LEDGER_PATH",
                "CAREER_CONTROL_DB_ID",
                "CAREER_RUNTIME_PERSISTENCE_MODE",
                "HERMES_ACCEPT_HOOKS",
            ):
                self.assertNotIn(key, environment)

    def test_bot01_profile_has_no_harness_interception(self) -> None:
        config = yaml.safe_load(
            (ROOT / "hermes" / "vagas_bot_01" / "config.yaml").read_text(encoding="utf-8")
        )
        self.assertNotIn("hooks", config)
        self.assertNotIn("plugins", config)
        profile_text = (ROOT / "hermes" / "vagas_bot_01" / "config.yaml").read_text(encoding="utf-8")
        self.assertNotIn("hermes_harness_context_hook", profile_text)
        self.assertNotIn("career-harness-output", profile_text)


if __name__ == "__main__":
    unittest.main()
