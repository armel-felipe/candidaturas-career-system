from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from career import cli
from career.services.maintenance import validate_maintenance_request


def test_cli_creates_a_request_that_validates_without_manual_edits(tmp_path: Path, monkeypatch, capsys) -> None:
    (tmp_path / "src" / "career").mkdir(parents=True)
    (tmp_path / "src" / "career" / "example.py").write_text("VALUE = 1\n", encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "config", "user.email", "tests@example.com"], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "config", "user.name", "Tests"], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "add", "."], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "commit", "-qm", "base"], check=True)
    monkeypatch.chdir(tmp_path)

    exit_code = cli.main(
        [
            "maintenance",
            "request",
            "--objective",
            "Corrigir o fluxo de entrega não aprovada",
            "--allow-path",
            "src/career/example.py",
            "--spec",
            json.dumps({"requirements": [{"id": "REQ-1", "text": "Registrar estado sem aprovar"}]}),
            "--evidence",
            json.dumps({"source": "regressão reproduzida"}),
            "--requester-profile",
            "codex",
            "--roadmap-id",
            "MAINT-005",
        ]
    )

    assert exit_code == 0
    request = json.loads(capsys.readouterr().out)
    assert request["roadmap_id"] == "MAINT-005"
    assert request["spec"]["requirements"][0]["id"] == "REQ-1"
    assert request["evidence"]["source"] == "regressão reproduzida"
    assert validate_maintenance_request(tmp_path, Path(request["request_path"]))["status"] == "ok"


def test_cli_rejects_a_spec_without_requirements_before_persisting_request(
    tmp_path: Path,
    monkeypatch,
    capsys,
) -> None:
    (tmp_path / "src" / "career").mkdir(parents=True)
    (tmp_path / "src" / "career" / "example.py").write_text("VALUE = 1\n", encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "config", "user.email", "tests@example.com"], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "config", "user.name", "Tests"], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "add", "."], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "commit", "-qm", "base"], check=True)
    monkeypatch.chdir(tmp_path)

    exit_code = cli.main(
        [
            "maintenance",
            "request",
            "--objective",
            "Pedido inválido",
            "--allow-path",
            "src/career/example.py",
            "--spec",
            json.dumps({"requirements": []}),
            "--evidence",
            json.dumps({"source": "regressão reproduzida"}),
            "--requester-profile",
            "codex",
            "--roadmap-id",
            "MAINT-005",
        ]
    )

    assert exit_code == 1
    assert "requirements" in capsys.readouterr().out
    assert not (tmp_path / ".career-state" / "maintenance" / "requests").exists()
