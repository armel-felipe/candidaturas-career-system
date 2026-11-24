from __future__ import annotations

import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "linkedin_extract_job.js"


def _description_looks_like_login_wall(description: str) -> bool:
    result = subprocess.run(
        [
            "node",
            "-e",
            (
                "const { descriptionLooksLikeLoginWall } = require(process.argv[1]); "
                "process.stdout.write(String(descriptionLooksLikeLoginWall(process.argv[2])));"
            ),
            str(SCRIPT),
            description,
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    return result.stdout == "true"


def test_legitimate_portuguese_job_description_with_entrar_passes() -> None:
    description = (
        "Sobre a vaga\n\n"
        + (
            "Buscamos uma liderança para estruturar a gestão e, principalmente, "
            "entrar na operação com o time, acompanhar indicadores e melhorar processos. "
        )
        * 8
    )

    assert len(description) >= 300
    assert _description_looks_like_login_wall(description) is False


def test_login_security_description_without_vacancy_marker_is_rejected() -> None:
    description = (
        "Entrar no LinkedIn\nCadastre-se ou faça login para continuar. "
        "Security verification is required before viewing this page. "
        + ("Faça login para acessar o conteúdo protegido. " * 8)
    )

    assert len(description) >= 300
    assert _description_looks_like_login_wall(description) is True
