from __future__ import annotations

import pytest

from career.services import cv_content
from career.utils import ValidationFailure


def _materialized_experiences() -> list[dict[str, object]]:
    return [
        {
            "id": "experience-one",
            "role": "Operations Director",
            "company": "Acme",
            "period": "Jan 2020 to Present",
            "bullets": [
                "Led operations for a 20-person team.",
                "Built operating dashboards using SQL to guide decisions.",
                "Reduced cycle time by 30%.",
            ],
        }
    ]


def test_materialize_experience_aliases_uses_one_bullet_source() -> None:
    experiences, experiencias = cv_content.materialize_experience_aliases(
        _materialized_experiences()
    )

    assert all(isinstance(bullet, dict) for bullet in experiences[0]["bullets"])
    assert all(isinstance(bullet, str) for bullet in experiencias[0]["bullets"])
    assert [bullet["text"] for bullet in experiences[0]["bullets"]] == experiencias[0]["bullets"]
    assert experiences[0]["experience_id"] == experiencias[0]["experience_id"]


def test_validate_experience_alias_contract_rejects_string_bullets_in_experiences() -> None:
    payload = {
        "experiences": [
            {
                "experience_id": "experience-one",
                "role": "Operations Director",
                "company": "Acme",
                "period": "Jan 2020 to Present",
                "bullets": [
                    "Led operations for a 20-person team.",
                    "Built operating dashboards using SQL to guide decisions.",
                    "Reduced cycle time by 30%.",
                ],
            }
        ],
        "experiencias": [
            {
                "experience_id": "experience-one",
                "cargo": "Operations Director",
                "empresa": "Acme",
                "periodo": "Jan 2020 to Present",
                "bullets": [
                    "Led operations for a 20-person team.",
                    "Built operating dashboards using SQL to guide decisions.",
                    "Reduced cycle time by 30%.",
                ],
            }
        ],
    }

    with pytest.raises(ValidationFailure, match="cv_experience_alias"):
        cv_content.validate_experience_alias_contract(payload)


def test_validate_experience_alias_contract_rejects_drift_between_aliases() -> None:
    experiences, experiencias = cv_content.materialize_experience_aliases(
        _materialized_experiences()
    )
    experiencias[0]["bullets"][1] = "Different unsupported bullet."
    payload = {"experiences": experiences, "experiencias": experiencias}

    with pytest.raises(ValidationFailure, match="cv_experience_alias"):
        cv_content.validate_experience_alias_contract(payload)


def test_validate_experience_alias_contract_accepts_generated_shape() -> None:
    experiences, experiencias = cv_content.materialize_experience_aliases(
        _materialized_experiences()
    )

    cv_content.validate_experience_alias_contract(
        {"experiences": experiences, "experiencias": experiencias}
    )
