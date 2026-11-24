from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from career.services import cv_content
from career import cli
from career.services.database import Database
from career.services.persistence.application_repository import (
    ApplicationIdentity,
    ApplicationRepository,
)
from career.utils import ValidationFailure


def test_application_cv_language_can_be_synchronized_to_normalized_job_language(tmp_path):
    database = Database(tmp_path / "career.db")
    database.migrate()
    try:
        repository = ApplicationRepository(database)
        repository.create_application(
            ApplicationIdentity(
                application_id="app-cv027",
                company="Acme",
                role="Client Director",
                cv_language="pt",
            )
        )

        updated = repository.set_cv_language("app-cv027", "en")

        assert updated.cv_language == "en"
        assert repository.resolve(application_id="app-cv027").cv_language == "en"
    finally:
        database.close()


def test_cv_content_language_contract_rejects_application_language_drift(tmp_path, monkeypatch):
    database = Database(tmp_path / "career.db")
    database.migrate()
    try:
        repository = ApplicationRepository(database)
        repository.create_application(
            ApplicationIdentity(
                application_id="app-cv027",
                company="Acme",
                role="Client Director",
                cv_language="pt",
            )
        )
        monkeypatch.setattr(cv_content, "canonical_database", lambda: database)

        with pytest.raises(ValidationFailure, match="cv_language_mismatch"):
            cv_content.validate_application_language_contract(
                application_id="app-cv027",
                content_language="en",
                output_name="felipe_armel_cv_client_director_acme_en.docx",
            )
    finally:
        database.close()


def test_cv_content_language_contract_accepts_aligned_english_artifact(tmp_path, monkeypatch):
    database = Database(tmp_path / "career.db")
    database.migrate()
    try:
        ApplicationRepository(database).create_application(
            ApplicationIdentity(
                application_id="app-cv027",
                company="Acme",
                role="Client Director",
                cv_language="en",
            )
        )
        monkeypatch.setattr(cv_content, "canonical_database", lambda: database)

        result = cv_content.validate_application_language_contract(
            application_id="app-cv027",
            content_language="en",
            output_name="felipe_armel_cv_client_director_acme_en.docx",
        )

        assert result == {"application_language": "en", "content_language": "en"}
    finally:
        database.close()


def test_english_cv027_preserves_defensible_tcc_ats_phrases():
    experiences = [
        {
            "id": "wehandle_head_operacoes",
            "company": "WeHandle",
            "role": "Head of Operations",
            "bullets": [
                "Led Support, CX, and Back Office for a 30-person team.",
                "Connected service, product, and data to accelerate digital transformation.",
                "Reduced cost per contact by 13%.",
            ],
        },
        {
            "id": "ifood_diretor_operacoes",
            "company": "iFood",
            "role": "Operations Director",
            "bullets": [
                "Led FieldOps, Payments, and New Business for a 240-person organization.",
                "Ran a monthly executive S&OP cadence with marketing, product, supply, and operations.",
                "Expanded logistics coverage from 400 to 800 cities.",
            ],
        },
        {
            "id": "vivareal_planejamento_operacoes",
            "company": "VivaReal",
            "role": "Commercial Planning and Operations Manager",
            "bullets": [
                "Led commercial planning, business development, sales channels, and pricing policy.",
                "Organized the SDR pipeline and set commercial team goals using daily conversion dashboards.",
                "Increased inbound SDR conversion from 18% to 50%.",
            ],
        },
    ]
    keywords = [
        {
            "keyword": "Key Account Management",
            "prioridade": 2,
            "experiencia_alvo": "VivaReal Gerente de Planejamento Comercial",
        },
        {
            "keyword": "Campaign Management",
            "prioridade": 4,
            "experiencia_alvo": "VivaReal Gerente de Planejamento Comercial",
        },
        {
            "keyword": "Client Relationship Management",
            "prioridade": 5,
            "experiencia_alvo": "WeHandle Head de Operacoes",
        },
        {
            "keyword": "Cross-functional Collaboration",
            "prioridade": 6,
            "experiencia_alvo": "iFood Diretor de Operacoes",
        },
        {
            "keyword": "ROI Analysis",
            "prioridade": 7,
            "experiencia_alvo": "Renault Gerente de CS",
        },
    ]

    rendered = [
        cv_content._apply_defensible_english_ats_keywords(experience, keywords)
        for experience in experiences
    ]
    text = " ".join(" ".join(item["bullets"]) for item in rendered)

    for phrase in (
        "key account management",
        "campaign management",
        "client relationship management",
        "cross-functional collaboration",
        "roi analysis",
    ):
        assert phrase in text.casefold()


def test_cv_approve_validates_scoped_source_before_review(tmp_path, monkeypatch):
    app_paths = SimpleNamespace(
        cv_content=tmp_path / "cv_content.json",
        fit_map=tmp_path / "fit_map.json",
        cv_review_report=tmp_path / "review.json",
        polish_review=tmp_path / "polish.json",
    )
    monkeypatch.setattr(cli, "_require_application_paths", lambda _application_id: app_paths)

    def fail_validation(*_args, **_kwargs):
        raise ValidationFailure("scoped cv_content invalid")

    monkeypatch.setattr(cli.cv_content_service, "validate_cv_content", fail_validation)
    monkeypatch.setattr(cli, "run_task", lambda *_args, **_kwargs: pytest.fail("review must not run"))

    with pytest.raises(ValidationFailure, match="scoped cv_content invalid"):
        cli.main(
            [
                "cv",
                "approve",
                "--application-id",
                "app-cv027",
                "--artifact",
                str(tmp_path / "cv.docx"),
                "--registry",
                str(tmp_path / "registry.json"),
            ]
        )
