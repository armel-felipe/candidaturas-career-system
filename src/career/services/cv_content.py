from __future__ import annotations

import hashlib
import json
import re
import subprocess
import unicodedata
import warnings
from collections.abc import Iterable
from pathlib import Path
from typing import Any, Mapping

from career.paths import CAREER_STATE, ROOT
from career.services import applications_v2 as applications_v2_service
from career.services import cv_positioning
from career.services import derived_context as derived_context_service
from career.cells.capabilities import (
    canonical_node_executable,
    canonical_subprocess_environment,
)
from career.services import fit_map as fit_map_service
from career.services import provenance as provenance_service
from career.services.positioning_pack import artifact_claim_text, artifact_provenance, validate_positioning_pack
from career.services.application_context import ApplicationPaths, canonical_database
from career.services.persistence.application_repository import (
    ApplicationNotFoundError,
    ApplicationRepository,
)
from career.utils import (
    ValidationFailure,
    ensure,
    read_json,
    sha256_file,
    utc_now_iso,
    write_json,
)


PROFILE_FACTS_PATH = (
    ROOT / ".agents/skills/career-system/references/perfil_restricoes.md"
)
SELF_KNOWLEDGE_PATH = (
    ROOT / ".agents/skills/career-system/references/autoconhecimento.md"
)
CV_FACTS_PATH = (
    ROOT / ".agents/skills/career-system/references/candidate_cv_facts.json"
)


def load_canonical_cv_facts() -> dict[str, Any]:
    """Load the revisioned structured source for every renderer-facing fact."""
    payload = read_json(CV_FACTS_PATH)
    required = {"schema_version", "candidate", "experiences", "education", "languages", "stack", "localized_render_values"}
    if not isinstance(payload, dict) or required - set(payload):
        raise ValidationFailure("canonical CV facts schema is incomplete")
    return payload


def _facts_experiences() -> list[dict[str, Any]]:
    return list(load_canonical_cv_facts()["experiences"])


def _facts_education(language: str) -> list[str]:
    return list(load_canonical_cv_facts()["education"][language])


def _facts_languages(language: str) -> list[str]:
    return list(load_canonical_cv_facts()["languages"][language])


def _facts_stack() -> str:
    return str(load_canonical_cv_facts()["stack"])


CV_CONTENT_PATH = CAREER_STATE / "cv_content.json"
FIT_MAP_PATH = CAREER_STATE / "fit_map.json"


def configure_paths(*, cv_content_path: Path | None = None, fit_map_path: Path | None = None) -> None:
    warnings.warn(
        "configure_paths is a deprecated legacy adapter; pass ApplicationPaths instead",
        DeprecationWarning,
        stacklevel=2,
    )
    global CV_CONTENT_PATH
    global FIT_MAP_PATH
    if cv_content_path is not None:
        CV_CONTENT_PATH = cv_content_path
    if fit_map_path is not None:
        FIT_MAP_PATH = fit_map_path


BULLET2_POLICY_BY_FAMILY: dict[str, dict[str, Any]] = {
    "project_management": {
        "signals": {
            "projeto",
            "projetos",
            "programa",
            "implantacao",
            "implantação",
            "pm",
            "pmo",
            "rollout",
        },
        "focus": "coordenação, governança e execução transversal",
    },
    "operations": {
        "signals": {
            "operacoes",
            "operações",
            "logistica",
            "logística",
            "supply",
            "last mile",
            "fulfillment",
        },
        "focus": "ritmo operacional, indicadores e eficiência",
    },
    "planning_sop_capacity": {
        "signals": {
            "planejamento",
            "s&op",
            "capacity",
            "forecast",
            "demanda",
            "supply planning",
        },
        "focus": "cenários, capacidade e governança de planejamento",
    },
    "cx_saas_operations": {
        "signals": {
            "cx",
            "customer success",
            "customer service",
            "suporte",
            "atendimento",
            "saas",
        },
        "focus": "jornada, automação e integração de atendimento",
    },
    "product_revenue_business_ops": {
        "signals": {
            "product",
            "produto",
            "revenue",
            "growth",
            "pricing",
            "business ops",
        },
        "focus": "dados, priorização e performance de negócio",
    },
}


def build_current_cv_content(
    path: Path | None = None,
    *,
    application_paths: ApplicationPaths | None = None,
) -> dict[str, Any]:
    if application_paths is None:
        raise ValidationFailure("explicit_application_scope_required")
    path = Path(path or application_paths.cv_content)
    payload = build_cv_content(
        application_paths,
        application_paths.fit_map,
        provenance_service.candidate_facts_revision(),
    )
    synchronize_application_cv_language(
        application_paths.application_id,
        str(payload.get("metadata", {}).get("language") or ""),
    )
    write_json(path, payload)
    validate_cv_content(path, application_paths=application_paths)
    return payload


def synchronize_application_cv_language(
    application_id: str,
    content_language: str,
    *,
    database=None,
) -> dict[str, str]:
    """Align the SQLite application language with generated CV content."""
    normalized = _normalize_content_language(content_language)
    owned_database = database is None
    db = database or canonical_database()
    try:
        record = ApplicationRepository(db).set_cv_language(application_id, normalized)
        return {
            "application_id": record.application_id,
            "application_language": _normalize_application_language(record.cv_language),
            "content_language": normalized,
        }
    finally:
        if owned_database:
            db.close()


def validate_application_language_contract(
    *,
    application_id: str,
    content_language: str,
    output_name: str,
    database=None,
) -> dict[str, str]:
    """Fail closed when SQLite, content metadata and filename disagree."""
    normalized_content = _normalize_content_language(content_language)
    name = str(output_name or "").strip().casefold()
    has_english_suffix = name.endswith("_en.docx")
    if has_english_suffix != (normalized_content == "en"):
        raise ValidationFailure("cv_output_language_suffix_mismatch")
    owned_database = database is None
    db = database or canonical_database()
    try:
        try:
            record = ApplicationRepository(db).resolve(application_id=application_id)
        except ApplicationNotFoundError as exc:
            raise ValidationFailure("cv_application_missing_from_control_plane") from exc
        application_language = _normalize_application_language(record.cv_language)
        if application_language != normalized_content:
            raise ValidationFailure(
                "cv_language_mismatch: "
                f"application={application_language}, content={normalized_content}"
            )
        return {
            "application_language": application_language,
            "content_language": normalized_content,
        }
    finally:
        if owned_database:
            db.close()


def _normalize_content_language(language: str) -> str:
    normalized = str(language or "").strip()
    if normalized == "en":
        return normalized
    if normalized == "pt-BR":
        return normalized
    raise ValidationFailure("cv_content_language_invalid")


def _normalize_application_language(language: str) -> str:
    normalized = str(language or "").strip().casefold()
    if normalized in {"en", "english"}:
        return "en"
    if normalized in {"pt", "pt-br", "portuguese", "portugues"}:
        return "pt-BR"
    raise ValidationFailure("cv_application_language_invalid")


def build_cv_content(
    application_paths: ApplicationPaths,
    fit_map_path: Path,
    candidate_facts_revision: str,
    *,
    language: str | None = None,
    positioning_pack: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build CV content from explicit application paths without global adapters."""
    resolved_fit_map = Path(fit_map_path).resolve()
    for label, path in (
        ("job description", application_paths.job_description.resolve()),
        ("FIT_MAP", resolved_fit_map),
        ("CV content", application_paths.cv_content.resolve()),
    ):
        try:
            path.relative_to(application_paths.app_dir.resolve())
        except ValueError as exc:
            raise ValueError(f"{label} must stay within its application directory") from exc
    ensure(application_paths.job_description.is_file(), "application_job_description_missing")
    ensure(resolved_fit_map.is_file(), "application_fit_map_missing")
    identity = read_json(application_paths.identity) if application_paths.identity.is_file() else {}
    active = derived_context_service.ActiveJobContext(
        job_description_path=application_paths.job_description.resolve(),
        fingerprint=sha256_file(application_paths.job_description),
        company=str(identity.get("company") or ""),
        role=str(identity.get("role") or ""),
        source_type=str(identity.get("source_type") or "application_source"),
        source_id=str(identity.get("source_id") or "") or None,
    )
    fit_map = read_json(resolved_fit_map)
    fit_map_service.validate_application_fit_map(
        fit_map,
        application_paths=application_paths,
        expected_candidate_facts_revision=candidate_facts_revision,
    )
    payload = _build_cv_payload(
        active,
        fit_map,
        source_fit_map=str(resolved_fit_map),
        candidate_facts_revision=candidate_facts_revision,
        application_id=application_paths.application_id,
        language=language or _application_cv_language(application_paths, fit_map),
        positioning_pack=positioning_pack,
    )
    return payload


def build_from_positioning_pack(pack: Mapping[str, Any]) -> dict[str, Any]:
    validated = validate_positioning_pack(pack)
    story_text = " ".join(
        str(item).strip()
        for story in validated["stories"]
        for item in (story.get("context"), *(story.get("actions") or []), *(story.get("results") or []))
        if str(item).strip()
    )
    content = f"{validated['thesis']} {story_text} {artifact_claim_text(validated)}".strip()
    return {"content": content, "provenance": artifact_provenance(validated)}


def output_name_for_application(
    application_paths: ApplicationPaths, fit_map: dict[str, Any]
) -> str:
    """Return the validated remote basename for an application CV."""
    identity = read_json(application_paths.identity) if application_paths.identity.is_file() else {}
    active = derived_context_service.ActiveJobContext(
        job_description_path=application_paths.job_description.resolve(),
        fingerprint=sha256_file(application_paths.job_description),
        company=str(identity.get("company") or ""),
        role=str(identity.get("role") or ""),
        source_type=str(identity.get("source_type") or "application_source"),
        source_id=str(identity.get("source_id") or "") or None,
    )
    return _output_name(
        fit_map,
        active=active,
        language=_application_cv_language(application_paths, fit_map),
    )


def render_cv(content_path: Path, output_dir: Path, application_id: str) -> Path:
    """Render one immutable application CV without consulting global state."""
    content_path = Path(content_path).resolve()
    output_dir = Path(output_dir).resolve()
    if not content_path.is_file():
        raise ValueError("cv_content_missing")
    payload = read_json(content_path)
    metadata = payload.get("metadata") if isinstance(payload.get("metadata"), dict) else {}
    if metadata.get("application_id") != application_id:
        raise ValueError("cv_content_application_id_mismatch")
    output_name = str(payload.get("output_name") or "").strip()
    if not output_name or Path(output_name).name != output_name:
        raise ValueError("cv_content_output_name_invalid")
    output_dir.mkdir(parents=True, exist_ok=True)
    command = [
        str(canonical_node_executable()),
        str((ROOT / "scripts/docx/generate_custom_cv.js").resolve()),
        "--content",
        str(content_path),
        "--output-dir",
        str(output_dir),
        "--application-id",
        application_id,
    ]
    result = subprocess.run(
        command,
        cwd=ROOT,
        env=canonical_subprocess_environment(),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if result.returncode != 0:
        raise RuntimeError(
            "cv_renderer_failed:\n"
            f"stdout={result.stdout}\n"
            f"stderr={result.stderr}"
        )
    artifact = output_dir / output_name
    if not artifact.is_file():
        raise RuntimeError("cv_renderer_did_not_create_artifact")
    return artifact


def _build_cv_payload(
    active: derived_context_service.ActiveJobContext,
    fit_map: dict[str, Any],
    *,
    source_fit_map: str,
    candidate_facts_revision: str | None = None,
    application_id: str | None = None,
    language: str | None = None,
    positioning_pack: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    job_family = _infer_job_family(fit_map)
    selected = _select_experiences(fit_map)
    ensure(4 <= len(selected) <= 8, "cv_content_requires_between_4_and_8_experiences")
    is_en = (language or _cv_language(fit_map)) == "en"
    top8 = _top8_keywords(fit_map)
    keyword_owners = _english_ats_keyword_owners(selected, top8)
    selected_with_bullets = [
        _materialize_experience(
            entry,
            job_family,
            language="en" if is_en else "pt-BR",
            ats_keywords=top8,
            keyword_owners=keyword_owners,
        )
        for entry in selected
    ]
    coverage = _build_ats_coverage(
        selected_with_bullets,
        top8,
        declared_gap_keywords=fit_map.get("gaps_sem_cobertura") or (),
    )
    summary_inputs = bounded_summary_inputs(fit_map)
    positioning = cv_positioning.select_positioning(
        fit_map, active.job_description_path.read_text(encoding="utf-8")
    )
    summary_text, summary_support = _build_summary(
        selected_with_bullets,
        summary_inputs,
        positioning=positioning,
        language="en" if is_en else "pt-BR",
    )
    education_list = _facts_education("en" if is_en else "pt-BR")
    candidate = _candidate_contact_facts()
    experiences, experiencias = materialize_experience_aliases(selected_with_bullets)
    payload = {
        "metadata": {
            "kind": "cv_content",
            "created_at": utc_now_iso(),
            "job_fingerprint": active.fingerprint,
            "job_description_path": derived_context_service._relative(active.job_description_path),
            "candidate_facts_revision": candidate_facts_revision,
            "application_id": application_id,
            "cargo": fit_map.get("cargo"),
            "empresa": fit_map.get("empresa"),
            "source_fit_map": source_fit_map,
            "job_family": job_family,
            "language": "en" if is_en else "pt-BR",
            "summary_inputs": summary_inputs,
            "summary_inputs_sha256": hashlib.sha256(
                json.dumps(summary_inputs, ensure_ascii=False, sort_keys=True).encode("utf-8")
            ).hexdigest(),
            "source_fit_map_sha256": sha256_file(Path(source_fit_map)) if Path(source_fit_map).is_file() else "",
        },
        "output_name": _output_name(fit_map, active=active, language="en" if is_en else "pt-BR"),
        "candidate": candidate,
        "mode": "concise",
        "persona": _persona_name(fit_map),
        "summary": summary_text,
        "resumo": summary_text,
        "experiences": experiences,
        "experiencias": experiencias,
        "education": list(education_list),
        "formacao": _facts_education("pt-BR"),
        "languages": _facts_languages("en" if is_en else "pt-BR"),
        "idiomas": _facts_languages("pt-BR"),
        "stack": _facts_stack(),
        "ats_keyword_coverage": coverage,
        "summary_support": summary_support,
        "positioning": positioning,
    }
    if positioning_pack is not None:
        validated_pack = validate_positioning_pack(positioning_pack)
        payload["positioning_strategy"] = {
            "thesis": validated_pack["thesis"],
            "persona": validated_pack["persona"],
            "story_ids": [story["story_id"] for story in validated_pack["stories"]],
            "claim_ids": list(validated_pack["claims"]),
        }
        payload["metadata"]["positioning_revision_id"] = validated_pack["positioning_revision_id"]
        payload["metadata"]["candidate_evidence_revision_id"] = validated_pack["candidate_evidence_revision_id"]
    if positioning is not None:
        payload["positioning_support"] = {
            "catalog_entry_id": positioning["catalog_entry_id"],
            "caso": positioning["caso"],
            "evidence_id": "",
        }
    _attach_canonical_provenance(payload)
    return payload


def validate_cv_content(
    path: Path | None = None,
    *,
    application_paths: ApplicationPaths | None = None,
) -> dict[str, Any]:
    if application_paths is None:
        raise ValidationFailure("explicit_application_scope_required")
    path = Path(path or application_paths.cv_content)
    ensure(path.exists(), f"cv_content_missing: {path}")
    active = derived_context_service.resolve_active_job_context(application_paths)
    payload = read_json(path)
    metadata = payload.get("metadata") if isinstance(payload.get("metadata"), dict) else {}
    ensure(metadata.get("job_fingerprint") == active.fingerprint, "cv_content_stale_for_active_job")
    ensure(str(metadata.get("cargo") or "").strip(), "cv_content_missing_cargo_metadata")
    ensure(str(metadata.get("empresa") or "").strip(), "cv_content_missing_empresa_metadata")
    validate_application_language_contract(
        application_id=application_paths.application_id,
        content_language=str(metadata.get("language") or ""),
        output_name=str(payload.get("output_name") or ""),
    )
    mock_paths = {
        "cv_content": path,
        "fit_map": application_paths.fit_map,
    }
    applications_v2_service._validate_cv_content_contract(mock_paths)
    return {
        "status": "ok",
        "path": str(path),
        "job_fingerprint": metadata.get("job_fingerprint"),
        "output_name": payload.get("output_name"),
        "experiences_count": len(payload.get("experiences", []) or []),
    }


def active_artifact_status(
    *, application_paths: ApplicationPaths | None = None,
) -> dict[str, Any]:
    if application_paths is None:
        raise ValidationFailure("explicit_application_scope_required")
    active = derived_context_service.resolve_active_job_context(application_paths)
    fit_map_status = fit_map_service.status(
        draft_path=application_paths.fit_map_draft,
        fit_map_path=application_paths.fit_map,
        job_description_path=application_paths.job_description,
        registry_path=application_paths.derived_dir / "keyword_ats_registry.json",
    )
    cv_status = {
        "exists": application_paths.cv_content.exists(),
        "path": str(application_paths.cv_content),
        "matches_active_job": False,
    }
    if application_paths.cv_content.exists():
        payload = read_json(application_paths.cv_content)
        metadata = payload.get("metadata") if isinstance(payload.get("metadata"), dict) else {}
        cv_status["matches_active_job"] = metadata.get("job_fingerprint") == active.fingerprint
        cv_status["output_name"] = payload.get("output_name")
    return {
        # This gate runs *before* cv_content exists.  Requiring the future
        # artifact here made every fresh CV impossible to start.
        "status": "ok" if fit_map_status.get("fit_map", {}).get("matches_active_job") else "blocked",
        "active_job": {
            "path": derived_context_service._relative(active.job_description_path),
            "fingerprint": active.fingerprint,
        },
        "fit_map": fit_map_status.get("fit_map", {}),
        "cv_content": cv_status,
    }


def invalidate_stale_artifacts(
    *, application_paths: ApplicationPaths | None = None,
) -> dict[str, Any]:
    if application_paths is None:
        raise ValidationFailure("explicit_application_scope_required")
    active = derived_context_service.resolve_active_job_context(application_paths)
    invalidated: list[str] = []
    for path in (application_paths.cv_content,):
        if not path.exists():
            continue
        payload = read_json(path)
        metadata = payload.get("metadata") if isinstance(payload.get("metadata"), dict) else {}
        if metadata.get("job_fingerprint") != active.fingerprint:
            stale_path = path.with_suffix(path.suffix + ".stale")
            path.rename(stale_path)
            invalidated.append(str(stale_path))
    return {
        "status": "ok",
        "active_fingerprint": active.fingerprint,
        "invalidated": invalidated,
    }


def _ensure_fit_map_matches_active(
    active: Any, *, application_paths: ApplicationPaths | None = None
) -> None:
    if application_paths is None:
        raise ValidationFailure("explicit_application_scope_required")
    status = fit_map_service.status(
        fit_map_path=application_paths.fit_map,
        job_description_path=active.job_description_path,
        registry_path=application_paths.derived_dir / "keyword_ats_registry.json",
    )
    ensure(status.get("fit_map", {}).get("matches_active_job"), "fit_map_stale_for_active_job")


def _top8_keywords(fit_map: dict[str, Any]) -> list[dict[str, Any]]:
    entries = [item for item in fit_map.get("keywords_habilidade_ats", []) if isinstance(item, dict)]
    entries.sort(key=lambda item: int(item.get("prioridade") or 999))
    return entries[:8]


_MAX_CV_EXPERIENCES = 8
_TEMPORAL_GAP_TOLERANCE_MONTHS = 24


def _experience_relevance_score(
    entry: dict[str, Any], keywords: list[dict[str, Any]]
) -> int:
    """Score an unselected experience against the vacancy's ATS keywords."""
    focus_terms = {
        _normalize(str(term))
        for term in entry.get("focus_terms", [])
        if str(term).strip()
    }
    keyword_terms = {
        _normalize(str(item.get("keyword") or ""))
        for item in keywords
        if str(item.get("keyword") or "").strip()
    }
    return sum(
        1
        for focus_term in focus_terms
        if any(
            focus_term == keyword_term
            or focus_term in keyword_term
            or keyword_term in focus_term
            for keyword_term in keyword_terms
        )
    )


def _experience_matches_target(experience: dict[str, Any], target: str) -> bool:
    """Match company and role aliases used in FIT_MAP experience targets."""
    # FIT_MAP targets use "/" either as an alternative separator ("A / B") or as a
    # single company/title pair ("Scalina (Trifil) / Coordenador de Expedição").
    # Try the full target first, then fall back to per-part alternatives.
    if _experience_matches_target_exact(experience, target):
        return True
    alternatives = [part.strip() for part in re.split(r"\s*/\s*", target) if part.strip()]
    if len(alternatives) > 1:
        # "/" is a company/title pair when the whole target matches that way
        # (e.g. "Scalina (Trifil) / Coordenador de Expedição"); otherwise the
        # parts are independent alternative stories ("iFood — Head / iFood — Diretor").
        collapsed = re.sub(r"\s*/\s*", " — ", target)
        if _experience_matches_target_exact(experience, collapsed):
            return True
        return any(_experience_matches_target_exact(experience, part) for part in alternatives)
    return False


def _experience_matches_target_exact(experience: dict[str, Any], target: str) -> bool:
    target_norm = _normalize(target)
    project_scope = {
        "projeto entrega certa": {"trifil_sop"},
    }
    for project_name, allowed_ids in project_scope.items():
        if project_name in target_norm:
            return str(experience.get("id") or "") in allowed_ids
    role = _normalize(str(experience.get("role") or ""))
    company_match = _experience_matches_company_reference(experience, target)
    role_separator = re.search(r"\s[—–|-]\s|\||/", target)
    if role and role in target_norm:
        return bool(company_match or not role_separator)
    if not company_match:
        return False

    # A company-only target intentionally matches every role in that company.
    # When a role is present, however, matching the company alone can map a
    # keyword for Trifil Intelligence to Trifil S&OP or Expedição.
    if not role_separator:
        return True

    target_role = re.split(r"\s*[—–|-]\s*|\||/", target_norm, maxsplit=1)[-1]
    target_titles = _role_title_groups(target_role)
    experience_titles = _role_title_groups(role)
    target_specific = _role_specific_terms(target_role)
    if not target_titles and "projeto" in target_specific:
        # Project names in the FIT_MAP identify the story, not a job title.
        return True
    if target_titles and experience_titles and not target_titles.intersection(experience_titles):
        return False
    if len(target_titles) > 1 and target_titles.intersection(experience_titles):
        return True

    experience_specific = _role_specific_terms(role)
    if target_titles.intersection(experience_titles) and not target_specific:
        return True
    shared = target_specific.intersection(experience_specific)
    if shared - _ROLE_GENERIC_TERMS:
        return True
    # Two roles that only share a generic domain word ("planning", "operations",
    # "commercial") are the same role only when neither side adds a decisive
    # term.  "Coordenador de Planejamento de Materiais" and "Coordenador de S&OP
    # e Planejamento de Produção" share "planning" but each keeps its own term,
    # so they are siblings, not the same story.  PT targets matched against EN
    # roles ("Head de Operações" vs "Head of Operations") keep working because
    # nothing decisive is left on either side.
    target_residual = target_specific - _ROLE_GENERIC_TERMS
    experience_residual = experience_specific - _ROLE_GENERIC_TERMS
    return bool(shared) and not target_residual and not experience_residual


def _experience_matches_company_reference(
    experience: dict[str, Any], reference: str
) -> bool:
    """Match a FIT_MAP story reference against company aliases."""
    reference_norm = _normalize(reference)
    company = str(experience.get("company") or "")
    aliases = [_normalize(company)]
    aliases.extend(
        _normalize(match) for match in re.findall(r"\(([^)]+)\)", company)
    )
    return any(alias and alias in reference_norm for alias in aliases)


_ROLE_TITLE_GROUPS = {
    "head": {"head", "lider", "lideranca"},
    "director": {"director", "diretor", "diretora"},
    "manager": {"manager", "gerente", "gerencia"},
    "coordinator": {"coordinator", "coordenador", "coordenadora"},
}
_ROLE_TERM_ALIASES = {
    "commercial": "commercial",
    "comercial": "commercial",
    "dispatch": "dispatch",
    "expedicao": "dispatch",
    "intelligence": "intelligence",
    "inteligencia": "intelligence",
    "operations": "operations",
    "operation": "operations",
    "operacoes": "operations",
    "operacao": "operations",
    "planning": "planning",
    "planejamento": "planning",
    "s&op": "s&op",
    "sop": "s&op",
}
_ROLE_STOPWORDS = {
    "a", "as", "and", "da", "das", "de", "do", "dos", "of", "o", "the",
    # Portuguese function words: they carry no role meaning and would otherwise
    # look like a decisive residual term ("e" in "S&OP e Planejamento").
    "e", "em", "na", "nas", "no", "nos", "ou", "para", "por", "com",
}
# Domain terms that are too broad to identify a specific role inside the same
# employer.  "Coordenação de Planejamento de Materiais" and "Coordenação de S&OP
# e Planejamento de Produção" share only "planning", which must not be enough to
# treat two sibling experiences as the same story.
_ROLE_GENERIC_TERMS = {"planning", "operations", "commercial"}


def _role_title_groups(role: str) -> set[str]:
    terms = set(re.findall(r"[a-z0-9&]+", _normalize(role)))
    return {
        group
        for group, aliases in _ROLE_TITLE_GROUPS.items()
        if terms.intersection(aliases)
    }


def _role_specific_terms(role: str) -> set[str]:
    terms = set(re.findall(r"[a-z0-9&]+", _normalize(role)))
    title_terms = set().union(*_ROLE_TITLE_GROUPS.values())
    return {
        _ROLE_TERM_ALIASES.get(term, term)
        for term in terms - title_terms - _ROLE_STOPWORDS
    }


def _period_bounds(period: str) -> tuple[int, int]:
    """Return comparable start/end month keys for Portuguese or English periods."""
    months = {
        "jan": 1, "janeiro": 1, "january": 1,
        "fev": 2, "feb": 2, "fevereiro": 2, "february": 2,
        "mar": 3, "marco": 3, "março": 3, "march": 3,
        "abr": 4, "apr": 4, "abril": 4, "april": 4,
        "mai": 5, "may": 5, "maio": 5,
        "jun": 6, "june": 6, "junho": 6,
        "jul": 7, "july": 7, "julho": 7,
        "ago": 8, "aug": 8, "agosto": 8, "august": 8,
        "set": 9, "sep": 9, "setembro": 9, "september": 9,
        "out": 10, "oct": 10, "outubro": 10, "october": 10,
        "nov": 11, "novembro": 11, "november": 11,
        "dez": 12, "dec": 12, "dezembro": 12, "december": 12,
    }
    normalized = _normalize(period)
    if re.search(r"\b(?:present|current|atual)\b", normalized):
        end_override = 10**9
    else:
        end_override = None
    matches = re.findall(r"([a-z]+)\s*/?\s*(\d{4})", normalized)
    if not matches:
        return 0, 0
    keys = [int(year) * 12 + months.get(month, 0) for month, year in matches]
    return keys[0], end_override if end_override is not None else keys[-1]


def _period_end_key(period: str) -> int:
    """Return a comparable month key for Portuguese or English periods."""
    return _period_bounds(period)[1]


def _period_start_key(period: str) -> int:
    """Return the first comparable month key in a career period."""
    return _period_bounds(period)[0]


def _chronological_gaps(
    experiences: list[dict[str, Any]], *, threshold_months: int = _TEMPORAL_GAP_TOLERANCE_MONTHS
) -> list[tuple[int, int, int]]:
    ordered = sorted(
        experiences,
        key=lambda item: _period_start_key(str(item.get("period") or "")),
    )
    gaps: list[tuple[int, int, int]] = []
    for previous, following in zip(ordered, ordered[1:]):
        previous_end = _period_end_key(str(previous.get("period") or ""))
        following_start = _period_start_key(str(following.get("period") or ""))
        gap_months = following_start - previous_end - 1
        if gap_months > threshold_months:
            gaps.append((gap_months, previous_end, following_start))
    return sorted(gaps, reverse=True)


def _experience_covers_gap(
    experience: dict[str, Any], previous_end: int, following_start: int
) -> bool:
    start = _period_start_key(str(experience.get("period") or ""))
    end = _period_end_key(str(experience.get("period") or ""))
    return start <= following_start and end >= previous_end


def _foundational_experience_ids(facts: list[dict[str, Any]]) -> list[str]:
    """Return the protected CV foundation: latest role plus canonical anchors."""
    selectors = load_canonical_cv_facts().get("selectors", {})
    configured = selectors.get("foundational_experience_ids", [])
    configured_ids = [str(item) for item in configured if str(item).strip()]
    latest = max(
        facts,
        key=lambda item: (
            _period_end_key(str(item.get("period") or "")),
            _period_start_key(str(item.get("period") or "")),
            -int(item.get("order") or 999),
        ),
        default=None,
    )
    ordered_ids = ([str(latest["id"])] if latest else []) + configured_ids
    available = {str(item.get("id") or "") for item in facts}
    return list(dict.fromkeys(item_id for item_id in ordered_ids if item_id in available))


def _experience_story_priority(
    experience: dict[str, Any], story_companies: list[str]
) -> int:
    """Treat explicit FIT_MAP stories as narrative anchors during compression."""
    if not story_companies:
        return 0
    for index, company in enumerate(story_companies):
        if company and _experience_matches_company_reference(experience, company):
            return len(story_companies) - index
    return 0


def _experience_selection_rank(
    experience: dict[str, Any],
    *,
    keywords: list[dict[str, Any]],
    story_companies: list[str],
    bridge_ids: set[str],
) -> tuple[int, int, int, int, int, int]:
    """Rank optional entries while keeping narrative and temporal anchors stable."""
    experience_id = str(experience.get("id") or "")
    target_match = int(
        any(
            _experience_matches_target(experience, str(item.get("experiencia_alvo") or ""))
            for item in keywords
        )
    )
    return (
        int(experience_id in bridge_ids),
        _experience_story_priority(experience, story_companies),
        target_match,
        _experience_relevance_score(experience, keywords),
        _period_end_key(str(experience.get("period") or "")),
        -int(experience.get("order") or 999),
    )


def _select_experiences(fit_map: dict[str, Any]) -> list[dict[str, Any]]:
    facts = _facts_experiences()
    story_companies = []
    stories = fit_map.get("historias_selecionadas", {}) if isinstance(fit_map.get("historias_selecionadas"), dict) else {}
    for key in ("principal", "secundaria", "terceira"):
        story = stories.get(key)
        if isinstance(story, dict):
            story_companies.append(str(story.get("empresa") or ""))
    keywords = _top8_keywords(fit_map)
    targets = [str(item.get("experiencia_alvo") or "") for item in keywords]
    foundational_ids = _foundational_experience_ids(facts)
    selected_ids = list(foundational_ids)
    relevant_ids: list[str] = []
    for entry in facts:
        if entry["id"] in selected_ids:
            continue
        is_story = any(
            _experience_matches_target(entry, company)
            for company in story_companies
            if company
        )
        is_target = any(_experience_matches_target(entry, target) for target in targets)
        if is_story or is_target:
            relevant_ids.append(entry["id"])

    relevant_ids.sort(
        key=lambda item_id: _experience_selection_rank(
            next(item for item in facts if item["id"] == item_id),
            keywords=keywords,
            story_companies=story_companies,
            bridge_ids=set(),
        ),
        reverse=True,
    )
    selected_ids.extend(relevant_ids)
    bridge_ids: set[str] = set()

    # Add chronological bridges between the protected/current block and the
    # oldest relevant anchor. Gaps up to 24 months may remain after compression.
    while True:
        selected = [item for item in facts if item["id"] in selected_ids]
        gaps = _chronological_gaps(selected)
        if not gaps:
            break
        _gap_months, previous_end, following_start = gaps[0]
        gap_candidates = [
            item
            for item in facts
            if item["id"] not in selected_ids
            and _experience_covers_gap(item, previous_end, following_start)
        ]
        if not gap_candidates:
            break
        gap_candidates.sort(
            key=lambda item: (
                _period_end_key(str(item.get("period") or ""))
                - _period_start_key(str(item.get("period") or "")),
                _experience_relevance_score(item, keywords),
                -_period_start_key(str(item.get("period") or "")),
            ),
            reverse=True,
        )
        selected_ids.append(gap_candidates[0]["id"])
        bridge_ids.add(gap_candidates[0]["id"])

    optional_ids = [item_id for item_id in dict.fromkeys(selected_ids) if item_id not in foundational_ids]
    optional = [item for item in facts if item["id"] in optional_ids]
    available_slots = max(0, _MAX_CV_EXPERIENCES - len(foundational_ids))
    optional.sort(
        key=lambda item: _experience_selection_rank(
            item,
            keywords=keywords,
            story_companies=story_companies,
            bridge_ids=bridge_ids,
        ),
        reverse=True,
    )
    selected_ids = foundational_ids + [item["id"] for item in optional[:available_slots]]
    deduped = [item for item in facts if item["id"] in selected_ids]
    deduped.sort(key=lambda item: (-_period_end_key(str(item.get("period") or "")), item["order"]))
    return deduped[:_MAX_CV_EXPERIENCES]


def _build_ats_coverage(
    selected: list[dict[str, Any]],
    top8: list[dict[str, Any]],
    *,
    declared_gap_keywords: Iterable[str] = (),
) -> list[dict[str, Any]]:
    declared_gaps = {_normalize(str(keyword)) for keyword in declared_gap_keywords}
    coverage: list[dict[str, Any]] = []
    for keyword_entry in top8:
        keyword = str(keyword_entry.get("keyword") or "").strip()
        target = _normalize(str(keyword_entry.get("experiencia_alvo") or ""))
        scoped_ids = _ats_scope_ids(keyword)
        matching_indices = [
            index
            for index, experience in enumerate(selected)
            if _experience_matches_target(experience, target)
        ]
        # A few historical FIT_MAPs used broad or stale story labels.  When a
        # keyword has a canonical evidence owner, coverage must follow that
        # owner instead of silently attaching the claim to the first selected
        # experience.
        scoped_indices = [
            index
            for index, experience in enumerate(selected)
            if str(experience.get("id") or "") in scoped_ids
        ]
        if scoped_indices and not matching_indices:
            matching_indices = scoped_indices
        if not matching_indices:
            matching_indices = [0]
        keyword_candidates = [
            _normalize(str(candidate))
            for candidate in (keyword, *_keyword_translation_variants(keyword))
            if str(candidate or "").strip()
        ]
        matching_with_keyword = [
            index
            for index in matching_indices
            if any(
                candidate in _normalize(" ".join(selected[index]["bullets"]))
                for candidate in keyword_candidates
            )
        ]
        match_index = (matching_with_keyword or matching_indices)[0]
        bullet_index = 0
        bullet_index = _best_bullet_index(selected[match_index]["bullets"], keyword)
        bullet = selected[match_index]["bullets"][bullet_index]
        if _normalize(keyword) in _normalize(bullet):
            coverage_mode = "exact"
        elif any(
            _normalize(variant) in _normalize(bullet)
            for variant in _keyword_translation_variants(keyword)
        ):
            coverage_mode = "similar"
        elif (
            _normalize(keyword) in declared_gaps
            or "gap" in str(keyword_entry.get("origem") or "").casefold()
        ):
            coverage_mode = "declared_gap"
        else:
            coverage_mode = "missing_unexplained"
        coverage.append(
            {
                "keyword": keyword,
                "experience_index": match_index,
                "experience_id": selected[match_index]["id"],
                "evidence_id": _evidence_id(
                    selected[match_index]["id"], f"bullet:{bullet_index}"
                ),
                "experience_role": selected[match_index]["role"],
                "bullet_index": bullet_index,
                "coverage_mode": coverage_mode,
                "defensible_evidence": bullet,
            }
        )
    return coverage


def _keyword_translation_variants(keyword: str) -> list[str]:
    """Return curated variants allowed to count as non-exact coverage."""
    registry_path = ROOT / ".agents/skills/career-system/references/keyword_translation_registry.json"
    try:
        registry = json.loads(registry_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    normalized_keyword = _normalize(keyword)
    for key, entry in (registry.get("entries") or {}).items():
        if not isinstance(entry, dict):
            continue
        aliases = [key, entry.get("canonical_keyword"), entry.get("en_cv_preferred")]
        if not any(_normalize(str(alias or "")) == normalized_keyword for alias in aliases):
            continue
        variants = [entry.get("pt_br_preferred"), entry.get("en_cv_preferred")]
        variants.extend(entry.get("pt_br_alternatives") or [])
        variants.extend(entry.get("accepted_variants") or [])
        return [str(variant) for variant in variants if str(variant or "").strip()]
    return []


def _portuguese_ats_key(keyword: str) -> str:
    """Return the PT-BR clause key that covers a FIT_MAP keyword.

    Drafts use the canonical English term from the keyword translation registry
    (convention CV-030), while `_PORTUGUESE_ATS_CLAUSES` is indexed by the
    normalized PT-BR wording. Resolve the canonical term first, then fall back
    to every curated PT-BR variant so a canonical keyword still materializes its
    defensible Portuguese clause instead of being reported as
    `missing_unexplained`.
    """
    normalized = _normalize(keyword)
    if normalized in _PORTUGUESE_ATS_CLAUSES:
        return normalized
    for variant in _keyword_translation_variants(keyword):
        candidate = _normalize(variant)
        if candidate in _PORTUGUESE_ATS_CLAUSES:
            return candidate
    return normalized


def _english_ats_key(keyword: str) -> str:
    """Return the English clause key for a canonical FIT_MAP keyword."""
    normalized = _normalize(keyword)
    if normalized in _ENGLISH_ATS_CLAUSES:
        return normalized
    for variant in _keyword_translation_variants(keyword):
        candidate = _normalize(variant)
        if candidate in _ENGLISH_ATS_CLAUSES:
            return candidate
    return normalized


def _ats_scope_ids(keyword: str) -> set[str]:
    """Resolve evidence ownership across the PT-BR and English clause maps."""
    keys = {_portuguese_ats_key(keyword), _english_ats_key(keyword)}
    scoped_ids: set[str] = set()
    for key in keys:
        scoped_ids.update(_PORTUGUESE_ATS_EXPERIENCE_SCOPE.get(key, set()))
        scoped_ids.update(_ENGLISH_ATS_EXPERIENCE_SCOPE.get(key, set()))
    return scoped_ids


def _infer_job_family(fit_map: dict[str, Any]) -> str:
    tokens: list[str] = []
    for field in ("cargo", "empresa", "dor_central"):
        value = fit_map.get(field)
        if isinstance(value, str):
            tokens.append(value)
    for item in fit_map.get("keywords_habilidade_ats", []):
        if not isinstance(item, dict):
            continue
        keyword = str(item.get("keyword") or "").strip()
        if keyword:
            tokens.append(keyword)
    haystack = " ".join(_normalize(token) for token in tokens)
    for family, payload in BULLET2_POLICY_BY_FAMILY.items():
        for signal in payload["signals"]:
            if _normalize(signal) in haystack:
                return family
    return "operations"


def _materialize_experience(
    entry: dict[str, Any],
    job_family: str,
    *,
    language: str = "pt-BR",
    ats_keywords: list[dict[str, Any]] | None = None,
    keyword_owners: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    if language == "en":
        role, scope, leverage, result = load_canonical_cv_facts()["localized_render_values"]["en"][entry["id"]]
        bullet2 = _positioning_bullet(leverage, result, entry["id"])
        _ensure_quantified_result(result, entry["id"])
        materialized = {
            **entry,
            "role": role,
            "period": _english_period(str(entry["period"])),
            "scope_bullet": scope,
            "result_bullet": result,
            "bullets": [scope, bullet2, result],
            "job_family": job_family,
        }
        if ats_keywords:
            return _apply_defensible_english_ats_keywords(
                materialized, ats_keywords, keyword_owners=keyword_owners
            )
        return materialized
    leverage = entry.get("leverage") if isinstance(entry.get("leverage"), dict) else {}
    result = str(entry.get("result_bullet") or "").strip()
    _ensure_quantified_result(result, str(entry.get("id") or "unknown"))
    leverage_text = _select_leverage_text(leverage, job_family)
    bullet2 = _positioning_bullet(leverage_text, result, str(entry.get("id") or "unknown"))
    bullets = [
        str(entry.get("scope_bullet") or "").strip(),
        bullet2,
        result,
    ]
    return {
        **entry,
        "bullets": bullets,
        "job_family": job_family,
    } if not ats_keywords else _apply_defensible_portuguese_ats_keywords(
        {
            **entry,
            "bullets": bullets,
            "job_family": job_family,
        },
        ats_keywords,
    )


def materialize_experience_aliases(
    materialized: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Materialize both renderer aliases from one bullet-text source."""
    experiences: list[dict[str, Any]] = []
    experiencias: list[dict[str, Any]] = []
    for exp in materialized:
        bullets = [str(bullet) for bullet in exp.get("bullets", [])]
        experience_id = str(exp["id"])
        experiences.append(
            {
                "experience_id": experience_id,
                "evidence_id": _evidence_id(experience_id, "experience"),
                "role": exp["role"],
                "company": exp["company"],
                "period": exp["period"],
                "bullets": [
                    {
                        "text": bullet,
                        "experience_id": experience_id,
                        "evidence_id": _evidence_id(experience_id, f"bullet:{index}"),
                    }
                    for index, bullet in enumerate(bullets)
                ],
            }
        )
        experiencias.append(
            {
                "experience_id": experience_id,
                "evidence_id": _evidence_id(experience_id, "experience"),
                "cargo": exp["role"],
                "empresa": exp["company"],
                "periodo": exp["period"],
                "bullets": bullets,
            }
        )
    return experiences, experiencias


def validate_experience_alias_contract(payload: dict[str, Any]) -> None:
    """Reject drift between the renderer alias and its compatibility projection."""
    experiences = payload.get("experiences")
    experiencias = payload.get("experiencias")
    if not isinstance(experiences, list) or not isinstance(experiencias, list):
        raise ValidationFailure("cv_experience_alias_missing")
    if len(experiences) != len(experiencias):
        raise ValidationFailure("cv_experience_alias_length_mismatch")
    for index, (experience, experiencia) in enumerate(
        zip(experiences, experiencias, strict=True), start=1
    ):
        if not isinstance(experience, dict) or not isinstance(experiencia, dict):
            raise ValidationFailure(f"cv_experience_alias[{index}] must be an object")
        if experience.get("experience_id") != experiencia.get("experience_id"):
            raise ValidationFailure(f"cv_experience_alias[{index}].experience_id_mismatch")
        en_bullets = experience.get("bullets")
        pt_bullets = experiencia.get("bullets")
        if not isinstance(en_bullets, list) or not isinstance(pt_bullets, list):
            raise ValidationFailure(f"cv_experience_alias[{index}].bullets must be lists")
        if len(en_bullets) != len(pt_bullets):
            raise ValidationFailure(f"cv_experience_alias[{index}].bullet_count_mismatch")
        for bullet_index, (en_bullet, pt_bullet) in enumerate(
            zip(en_bullets, pt_bullets, strict=True), start=1
        ):
            if not isinstance(en_bullet, dict) or not isinstance(en_bullet.get("text"), str):
                raise ValidationFailure(
                    f"cv_experience_alias[{index}].experiences_bullet[{bullet_index}] must be an object"
                )
            if not isinstance(pt_bullet, str):
                raise ValidationFailure(
                    f"cv_experience_alias[{index}].experiencias_bullet[{bullet_index}] must be a string"
                )
            if not en_bullet["text"].strip() or not pt_bullet.strip():
                raise ValidationFailure(
                    f"cv_experience_alias[{index}].bullet[{bullet_index}] must be non-empty"
                )
            if en_bullet["text"] != pt_bullet:
                raise ValidationFailure(
                    f"cv_experience_alias[{index}].bullet[{bullet_index}] text_mismatch"
                )


def _ensure_quantified_result(result: str, experience_id: str) -> None:
    if not _contains_quantitative_result(result):
        raise ValidationFailure(
            f"experience {experience_id} result_bullet must contain a defensible metric"
        )


def _contains_quantitative_result(text: str, *, outcome_only: bool = False) -> bool:
    """Recognize the numeric evidence required by a concise result bullet."""
    outcome_pattern = r"(?:R\$\s*\d|\b\d+(?:[.,]\d+)?\s*(?:%|por cento))"
    any_number_pattern = r"(?:R\$\s*\d|\b\d+(?:[.,]\d+)?\b)"
    pattern = outcome_pattern if outcome_only else any_number_pattern
    return bool(re.search(pattern, text or ""))


def _select_leverage_text(leverage: dict[str, Any], job_family: str) -> str:
    keys = [job_family, "default"]
    keys.extend(key for key in sorted(leverage) if key not in keys)
    for key in keys:
        value = leverage.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def _join_positioning_fragments(fragments: list[str]) -> str:
    """Join positioning fragments keeping PT-BR grammar when a clause follows a semicolon."""
    parts: list[str] = []
    for index, fragment in enumerate(fragments):
        text = fragment
        if index and len(text) > 1 and text[0].isupper() and text[1].islower():
            text = text[0].lower() + text[1:]
        parts.append(text)
    return "; ".join(parts)


def _positioning_bullet(leverage: str, result: str, experience_id: str) -> str:
    """Keep bullet 2 on mechanism/case and out of quantitative outcomes."""
    fragments = re.split(r"(?<=[.!?])\s+|\s+[—–]\s+|\s*;\s*", leverage or "")
    safe_fragments: list[str] = []
    consequence_starts = (
        "o que ",
        "gerando ",
        "resultando ",
        "which ",
        "generating ",
        "resulting ",
    )
    for fragment in fragments:
        cleaned = fragment.strip(" .;\n\t")
        if not cleaned:
            continue
        lowered = cleaned.casefold()
        if lowered.startswith(consequence_starts) or _contains_quantitative_result(cleaned, outcome_only=True):
            continue
        safe_fragments.append(cleaned)
    positioning = _join_positioning_fragments(safe_fragments).strip()
    if positioning and _normalize(positioning) != _normalize(result):
        return f"{positioning}."
    raise ValidationFailure(
        f"experience {experience_id} has no non-quantitative positioning/case for bullet 2"
    )


def _best_bullet_index(bullets: list[str], keyword: str) -> int:
    # Coverage must be read from the bullet that actually carries the keyword,
    # including its curated PT-BR equivalent; otherwise a keyword covered by a
    # translation variant is evaluated against bullet 0 and reported as
    # `missing_unexplained` even though the reviewer counted it as covered.
    candidates = [
        _normalize(str(candidate))
        for candidate in (keyword, *_keyword_translation_variants(keyword))
        if str(candidate or "").strip()
    ]
    for index, bullet in enumerate(bullets):
        normalized = _normalize(bullet)
        if any(candidate in normalized for candidate in candidates):
            return index
    return 0


_ENGLISH_ATS_CLAUSES = {
    "sales operations": "Led Sales Operations across commercial planning, SDR, sales channels, and performance management.",
    "e-commerce / marketplace": "Led E-commerce / Marketplace operations, connecting offer, demand, and customer experience at digital scale.",
    "sales forecasting": "Ran the monthly Sales Forecasting cycle to align fleet, capacity, and budget allocation with demand.",
    "sales compensation & variable pay": "Managed the Sales Compensation & Variable Pay process for the sales force, using quota attainment to calculate commissions and commercial incentives.",
    "inside sales": "Scaled Inside Sales through SDR pipeline management and daily conversion performance routines.",
    "commercial strategy": "Supported Commercial Strategy through pricing, sales-channel planning, and performance analysis.",
    "key account management": "Positioned commercial planning for Key Account Management through sales channels, pricing, and SDR operations.",
    "campaign management": "Applied Campaign Management through SDR pipeline routines, conversion dashboards, and delinquency campaigns.",
    "client relationship management": "Drove Client Relationship Management with B2B accounts by connecting service, product, and data.",
    "cross-functional collaboration": "Applied Cross-functional Collaboration across marketing, product, supply, and operations through an executive S&OP cadence.",
    "roi analysis": "Used ROI Analysis to quantify commercial initiatives through campaign performance and conversion dashboards.",
    "business analytics": "Built Business Analytics routines that translated commercial data into executive decisions.",
    "commercial funnels": "Optimized commercial funnels through lead qualification, real-time monitoring, and disciplined follow-up.",
    "lead management": "Led lead management from intake and enrichment through distribution to sales teams.",
    "lead segmentation": "Applied lead segmentation to prioritize and distribute opportunities across sales teams.",
    "lead qualification": "Applied lead qualification based on data, funnel monitoring, and performance criteria.",
    "business transformation": "The work connected operating changes to business transformation.",
    "business strategy": "Connected the annual business strategy to operating goals and performance indicators.",
    "strategic planning": "Applied strategic planning to translate business priorities into measurable commercial goals and operating routines.",
    "business review": "Chaired the monthly executive business review covering demand, supply, cost, and service.",
    "process governance": "Applied process governance through documented operating routines, ownership, and performance reviews.",
    "executive reporting": "Structured executive reporting with operating indicators, variance analysis, and decision-ready summaries.",
    "scenario analysis": "Used scenario analysis to compare capacity, cost, and service trade-offs before operating decisions.",
    "business planning": "Connected business planning with annual goals, operating capacity, and budget priorities.",
    "financial planning & analysis (fp&a)": "Owned Financial Planning & Analysis (FP&A) routines, connecting operating budgets, cost scenarios, and performance reviews.",
    "budget management": "Owned Budget Management routines with operating budget reviews, variance follow-up, and corrective actions alongside business teams.",
    "market intelligence": "Used market intelligence from channel performance, customer demand, and pricing signals to inform commercial decisions.",
    "process improvement": "Applied process improvement to redesign operating routines, remove friction, and track performance across teams.",
    "process optimization": "Applied process optimization by backing the redesign with tooling and automation so the new routine held without extra headcount.",
    "decision automation": "Applied decision automation to routine operational decisions while preserving human review for exceptions.",
    "automation with ai": "Applied AI automation to first-level customer contacts, routing complex cases to human teams.",
    "saas operations": "Led SaaS operations across customer support, product interfaces, and service workflows.",
    "operational excellence": "Applied operational excellence through operating indicators, governance routines, and structured corrective actions.",
    "operations management": "Led operations management across FieldOps, Payments, and New Business.",
    "service operations": "Led service operations across Support, CX, and Back Office.",
    "customer experience": "Led Customer Experience operations across Support, product, and data.",
    "large-scale operations": "Led large-scale operations across FieldOps, Payments, and New Business.",
    "logistics operations": "Led logistics operations across fleet planning, coverage, and service levels.",
    "warehouse operations": "Applied Warehouse Operations discipline to connect slotting logic, cycle counts, and dispatch flow, keeping inventory accuracy stable through volume swings.",
    "logistics operations management": "Led logistics operations management across capacity, coverage, and service levels.",
    "operational planning": "Applied operational planning through scenarios, capacity, and service trade-offs.",
    "operations planning": "Applied operations planning through scenarios, capacity, and service trade-offs.",
    "resource optimization": "Applied resource optimization by aligning capacity, fleet, and budget trade-offs.",
    "project management": "Applied project management to platform migrations, dependencies, governance, and operating routines.",
    "process automation": "Led process automation with human-centered AI to absorb first-level contacts and improve efficiency.",
    "team leadership": "Built team leadership through operating routines, development, and accountability across teams.",
    "cost reduction": "Drove cost reduction through budget, process, and operating trade-offs.",
    "data analytics & sql": "Used Data Analytics & SQL with Databricks and operational dashboards to support decisions.",
    "ai-driven support": "Applied AI-driven Support to absorb first-level contacts while preserving human judgment for complex cases.",
    "customer support strategy": "Defined Customer Support Strategy across service routines, product interfaces, and back-office operations.",
    "zendesk": "Implemented Zendesk as the central support platform, using workflows, macros, and escalation paths to run the operation.",
    "people leadership": "Applied People Leadership across service, CX, and back-office teams through operating routines, development, and accountability.",
    "technical escalation management": "Structured Technical Escalation Management for complex cases routed beyond first-level support.",
    "regulated industry compliance": "Supported Regulated Industry Compliance through production controls, process validation, and documentation.",
    "performance management": "Applied performance management through KPI reviews, operating indicators, and corrective actions.",
    "kpi & performance management": "Applied KPI & Performance Management through monthly performance reviews, operating indicators, and corrective actions.",
    "root cause analysis": "Applied Root Cause Analysis to recurring service signals, translating frontline issues into product and process fixes.",
    "kpi definition and tracking": "Defined and tracked operational KPIs in real time, connecting service-level, cost, and demand indicators to daily decisions.",
    "sla management": "Managed Service Level Agreements (SLAs) through service indicators, operating routines, and corrective actions.",
    "multi-location operations": "Coordinated multi-location operations through fleet planning and network expansion.",
    "digital conversion": "Drove digital conversion through an SDR pipeline and daily conversion dashboards.",
    "customer retention": "Connected service quality and customer retention to customer-operation routines.",
    "operational efficiency": "Applied operational efficiency by sustaining service levels and cost discipline while the network absorbed volume growth and route changes.",
    "contribution margin": "Connected service operations to contribution margin through cost, quality, and back-office decisions.",
    "change management": "The rollout used change management to embed the new operating model.",
    "organizational design": "The redesign clarified organizational design as the operation scaled.",
    "process redesign": "The migration relied on process redesign, not only new tooling.",
    "ai transformation": "The work advanced AI transformation in the operation.",
    "digital transformation": "The work accelerated digital transformation in the operation.",
    "cross-functional leadership": "The cadence depended on cross-functional leadership across teams.",
    "ai adoption": "The rollout accelerated AI adoption in the operation.",
    "ai use cases": "Translated customer-operation needs into practical AI use cases.",
    "ai pilots": "Implemented AI pilots in customer operations using human-centered automation.",
    "stakeholder management": "Applied stakeholder management across marketing, product, supply, and operations through an executive S&OP cadence.",
    "data-driven": "Used data-driven decision-making with SQL, Databricks, and real-time operational dashboards.",
    "operating cadence": "The monthly ritual became an operating cadence for cross-functional trade-offs.",
    "program management": "The work applied program management rigor to a multi-team rollout.",
    "senior-management credibility": "The quantified trade-offs strengthened senior-management credibility.",
    "technical literacy": "The work demonstrated technical literacy across data and operations.",
    "leading through influence": "The design required leading through influence across teams.",
    "strategy operations": "The role connected strategy operations to day-to-day execution.",
    "sales & operations planning (s&op)": "Led Sales & Operations Planning (S&OP) across demand, supply, capacity, and service trade-offs.",
    "master production scheduling": "Connected master production scheduling with MRP validation and manufacturing capacity decisions.",
    "production planning": "Ran production planning and master scheduling across the finished-goods portfolio, setting frozen-period rules that stabilized the manufacturing plan.",
    "capacity planning": "Coordinated capacity planning across demand, fleet, logistics, and service-level requirements.",
    "demand forecasting": "Used demand forecasting to align the operating plan with capacity, inventory, and service commitments.",
    "inventory management": "Led inventory management across finished goods, brands, and distribution channels.",
    "safety stock": "Managed safety stock policies to balance availability, working capital, and service levels.",
    "lead time management": "Improved lead time management through distribution process redesign.",
    "mrp": "Built an Excel/VBA simulator to validate MRP scenarios before manufacturing decisions were committed.",
    "supply chain": "Managed supply chain planning across demand, inventory, materials, and manufacturing interfaces.",
    "continuous improvement": "Applied continuous improvement to picking, warehousing, and planning processes through operating indicators.",
    "supply chain management": "Led integrated supply chain management across demand planning, materials, sourcing, and manufacturing interfaces.",
    "production scheduling": "Aligned production scheduling with demand, capacity, inventory, and service-level trade-offs.",
    "on-time delivery": "Managed on-time delivery performance through OTIF and fill-rate operating indicators.",
    "infor erp": "Served as a key user for Infor ERP in materials and warehouse operations.",
    "data analysis": "Used data analysis with SQL, Excel/VBA, and operational dashboards to support planning decisions.",
    "target setting": "Owned Target Setting by translating business priorities into measurable commercial goals broken down into owned actions with clear accountability.",
    "business analysis": "Applied business analysis to translate market, funnel, and cost data into commercial decisions.",
    "data-driven decision making": "Applied data-driven decision making to connect operating indicators with commercial and budget trade-offs.",
    "coo operations": "Owned COO operations across field operations, payments, and new business, connecting strategy to daily execution.",
    "cross-functional coordination": "Applied cross-functional coordination across marketing, product, supply, and operations to align priorities and trade-offs.",
    "strategic projects management": "Applied strategic projects management to multi-team initiatives with measurable financial impact.",
    "risk mitigation": "Applied risk mitigation through analytical deep-dives, operating scenarios, and corrective actions.",
    "financial management operations": "Owned financial management operations through budget reviews, variance analysis, and corrective actions.",
    "consensus building": "Drove consensus building across functions through transparent data, operating scenarios, and shared objectives.",
    "ai workflow optimization": "Applied AI workflow optimization to absorb first-level demand and free the team for complex cases.",
    "performance monitoring": "Built performance monitoring routines with real-time dashboards for conversion, cost, and service indicators.",
    "kpi reporting": "Structured KPI reporting from definition to executive communication, with variance reading and corrective action.",
    "sales intelligence": "Structured sales intelligence with market trends, channel performance, and pricing analysis for executive decisions.",
    "product partnership": "Built a Product Partnership with the product team to prioritize logistics roadmap items and align operating needs.",
    "roadmap prioritization": "Ran Roadmap Prioritization with Product on platform fixes and contact-rate reduction.",
    "a/b testing": "Used A/B Testing on pricing and incentives to calibrate supply and demand.",
    "experimentation": "Drove Experimentation on pricing and incentive models to right-size fleet and resources.",
    "manufacturing operations": "Led manufacturing operations planning for a two-brand, multi-channel finished-goods portfolio.",
    "lean manufacturing": "Applied lean manufacturing principles to warehousing and distribution processes to remove waste and improve flow.",
    "kpi management": "Instituted KPI management routines with real-time operating indicators for service, cost, and quality.",
    "budget control": "Owned budget control across fleet, logistics, and operating investments.",
    "cost management": "Drove cost management through budget, process, and operating trade-offs.",
}

_ENGLISH_ATS_EXPERIENCE_SCOPE = {
    # These mappings follow the FIT_MAP's selected-story evidence when the
    # keyword's shorthand target points to an unselected alternative story.
    "key account management": {"vivareal_planejamento_operacoes"},
    "campaign management": {"vivareal_planejamento_operacoes"},
    "client relationship management": {"wehandle_head_operacoes"},
    "cross-functional collaboration": {"ifood_diretor_operacoes"},
    "roi analysis": {"vivareal_planejamento_operacoes"},
    "target setting": {"vivareal_planejamento_operacoes"},
    "business analysis": {"trifil_inteligencia_comercial"},
    "business strategy": {"ifood_diretor_operacoes"},
    "strategic planning": {"vivareal_planejamento_operacoes"},
    "process governance": {"ifood_diretor_operacoes", "trifil_sop"},
    "executive reporting": {"ifood_diretor_operacoes"},
    "scenario analysis": {"ifood_head_operacoes", "ifood_diretor_operacoes"},
    "business planning": {"ifood_diretor_operacoes", "vivareal_planejamento_operacoes"},
    "financial planning & analysis (fp&a)": {"ifood_diretor_operacoes"},
    "budget management": {"ifood_diretor_operacoes"},
    "market intelligence": {"trifil_inteligencia_comercial"},
    "process improvement": {"vivareal_planejamento_operacoes", "wehandle_head_operacoes", "ifood_diretor_operacoes"},
    "process optimization": {"wehandle_head_operacoes", "ifood_diretor_operacoes"},
    "decision automation": {"wehandle_head_operacoes"},
    "automation with ai": {"wehandle_head_operacoes"},
    "saas operations": {"wehandle_head_operacoes"},
    "business review": {"ifood_diretor_operacoes"},
    "data-driven decision making": {"ifood_diretor_operacoes"},
    "performance monitoring": {"ifood_head_operacoes"},
    "kpi reporting": {"trifil_sop"},
    "customer experience": {"wehandle_head_operacoes"},
    "large-scale operations": {"ifood_diretor_operacoes"},
    "logistics operations": {"ifood_diretor_operacoes"},
    "warehouse operations": {"trifil_expedicao"},
    "logistics operations management": {"ifood_diretor_operacoes"},
    "operational planning": {"ifood_diretor_operacoes"},
    "operations planning": {"ifood_diretor_operacoes"},
    "resource optimization": {"ifood_head_operacoes"},
    "project management": {"wehandle_head_operacoes", "ifood_diretor_operacoes", "trifil_sop"},
    "process automation": {"wehandle_head_operacoes"},
    "team leadership": {"vivareal_planejamento_operacoes", "ifood_diretor_operacoes"},
    "cost reduction": {"ifood_diretor_operacoes", "vivareal_planejamento_operacoes"},
    "data analytics & sql": {"ifood_head_operacoes", "vivareal_planejamento_operacoes"},
    "ai-driven support": {"wehandle_head_operacoes"},
    "customer support strategy": {"wehandle_head_operacoes"},
    "zendesk": {"wehandle_head_operacoes"},
    "people leadership": {"wehandle_head_operacoes", "ifood_diretor_operacoes"},
    "technical escalation management": {"wehandle_head_operacoes"},
    "regulated industry compliance": {"sanofi_operador_producao"},
    "performance management": {"ifood_diretor_operacoes", "ifood_head_operacoes"},
    "production planning": {"trifil_sop"},
    "continuous improvement": {"trifil_sop"},
    "operational excellence": {"trifil_sop", "ifood_diretor_operacoes"},
    "capacity planning": {"ifood_diretor_operacoes", "trifil_sop"},
    "sla management": {"wehandle_head_operacoes", "renault_cs"},
    "sales forecasting": {"ifood_diretor_operacoes"},
    "e-commerce / marketplace": {"ifood_head_operacoes", "ifood_diretor_operacoes"},
    "sales compensation & variable pay": {"vivareal_planejamento_operacoes"},
    "product partnership": {"ifood_diretor_operacoes"},
    "roadmap prioritization": {"wehandle_head_operacoes"},
    "a/b testing": {"ifood_head_operacoes"},
    "experimentation": {"ifood_head_operacoes"},
    "manufacturing operations": {"trifil_sop"},
    "lean manufacturing": {"trifil_expedicao"},
    "kpi management": {"wehandle_head_operacoes"},
    "budget control": {"ifood_diretor_operacoes"},
    "cost management": {"ifood_diretor_operacoes"},
    "coo operations": {"ifood_diretor_operacoes"},
    "cross-functional coordination": {"ifood_head_operacoes"},
    "strategic projects management": {"ifood_head_operacoes"},
    "risk mitigation": {"ifood_head_operacoes"},
    "financial management operations": {"ifood_diretor_operacoes"},
    "consensus building": {"ifood_diretor_operacoes"},
    "ai workflow optimization": {"wehandle_head_operacoes"},
}


_PORTUGUESE_ATS_CLAUSES = {
    "logistica de ultima milha": "Liderei operações de logística de última milha (last mile), conectando cobertura geográfica, frota e nível de serviço.",
    "last mile": "Liderei operações de logística de última milha (last mile), conectando cobertura geográfica, frota e nível de serviço.",
    "large-scale operations": "Liderei operações em larga escala com rituais de governança e indicadores executivos.",
    "executive leadership": "Exerci liderança executiva no rito mensal com o C-level, traduzindo riscos em direcionais de decisão.",
    "cross-functional leadership": "Exerci liderança transversal entre marketing, produto, supply e operação, alinhando trade-offs de custo e nível de serviço.",
    "gestao de p&l": "Atuei com Gestão de P&L na linha de custo logístico, usando alavancas operacionais e budget.",
    "otif": "Estruturei indicadores de OTIF e fill rate para acompanhar nível de serviço e planejamento integrado.",
    "tms": "Usei um roteirizador logístico proprietário, funcionalmente equivalente a um TMS de mercado, para apoiar rotas e entregas.",
    "gestao de multiplas unidades": "Apliquei Gestão de múltiplas unidades, coordenando FieldOps, frota e expansão geográfica.",
    "desenvolvimento de liderancas": "Apoiei o desenvolvimento de lideranças ao estruturar processos e contratar a liderança da área de CS.",
    "excelencia operacional": "Apliquei excelência operacional ao criar a área de S&OP do zero, integrando demanda, capacidade, estoques e nível de serviço.",
    "produtividade de picking": "Estruturei a produtividade de picking com coletores RF e Wi-Fi e sistema visual de abastecimento, acompanhando os indicadores da expedição e reduzindo pedidos incompletos.",
    "customer experience": "Liderei a operação de Customer Experience (CX), suporte e backoffice, conectando atendimento, produto e dados.",
    "gestao de customer experience": "Atuei na gestão de Customer Experience (CX), conectando atendimento, produto e dados.",
    "gestao de operacoes de atendimento": "Liderei a gestão de operações de atendimento com foco em escala, qualidade e eficiência.",
    "service management": "Conduzi a gestão de serviços de atendimento com SLA, qualidade, custo e experiência do cliente como indicadores centrais.",
    "sla de atendimento": "Defini e acompanhei SLA de atendimento para orientar a operação e a experiência do cliente.",
    "csat (satisfacao do cliente)": "Acompanhei CSAT (satisfação do cliente) como indicador de qualidade da operação.",
    "autoatendimento e automacao": "Estruturei autoatendimento e automação para absorver contatos de primeiro nível.",
    "inteligencia artificial aplicada a atendimento": "Estruturei soluções de inteligência artificial aplicada a atendimento com decisão sobre onde manter o humano.",
    "monitoria de qualidade de atendimento": "Estruturei monitoria de qualidade de atendimento com indicadores e ciclos de feedback.",
    "zendesk": "Implantei o Zendesk como plataforma central e integrei três plataformas de atendimento via API.",
    "planejamento estrategico": "Conduzi ciclos de planejamento estratégico, conectando cenários operacionais, alocação de recursos e execução.",
    "governanca operacional": "Estruturei governança operacional com ritos executivos, indicadores e planos de ação para conectar decisão e execução.",
    "lideranca interfuncional": "Exerci liderança interfuncional, coordenando marketing, produto, supply e operação em decisões de crescimento.",
    "automacao de processos": "Liderei automação de processos com inteligência artificial para escalar o atendimento e liberar o time para casos complexos.",
    "escalabilidade operacional": "Conduzi iniciativas de escalabilidade operacional, conectando expansão, capacidade, indicadores e disciplina financeira.",
    "otimizacao de processos": "Apliquei otimização de processos em migrações e rotinas operacionais, conectando tecnologia, dados e eficiência.",
    "planejamento orcamentario": "Conduzi planejamento orçamentário com acompanhamento de budget e cenários de execução.",
    "forecast": "Usei forecast e cenários para alinhar demanda, capacidade e nível de serviço.",
    "analise de investimentos": "Apoiei análise de investimentos com modelagem de ROI para decisões de transformação.",
    "matematica financeira": "Apliquei conceitos de matemática financeira na análise de ROI e viabilidade econômica.",
    "indicadores de negocio": "Acompanhei indicadores de negócio e desempenho para orientar decisões operacionais e financeiras.",
    "precificacao": "Conduzi análises de precificação para calibrar oferta, demanda e alocação de recursos.",
    "margens": "Acompanhei margens e indicadores financeiros para orientar decisões de eficiência operacional.",
    "gestao de mis": "Estruturei a Gestão de MIS com rotinas de indicadores para apoiar a diretoria.",
    "mis (management information system)": "Estruturei um Management Information System (MIS) com rotinas de indicadores para apoiar a diretoria.",
    "inteligencia operacional": "Conectei planejamento de capacidade, indicadores e dashboards à Inteligência Operacional.",
    "business intelligence": "Apoiei a diretoria com Business Intelligence (BI), normalização de dados e rotinas de análise.",
    "dashboards gerenciais": "Estruturei Dashboards Gerenciais e rotinas de modelagem de dados para apoiar decisões executivas.",
    "dashboards gerenciais e executivos": "Estruturei Dashboards Gerenciais e Executivos a partir de dados operacionais para apoiar decisões da diretoria.",
    "automacao de relatorios": "Criei automação de relatórios e rotinas diárias para acelerar a análise da diretoria.",
    "automacao de relatorios e indicadores": "Criei automação de relatórios e indicadores para acelerar a análise da diretoria.",
    "gestao de indicadores": "Estruturei a Gestão de Indicadores com rotinas de acompanhamento para apoiar decisões operacionais.",
    "governanca de dados": "Conectei atendimento, produto e dados com Governança de Dados para orientar a operação.",
    "analise de performance": "Acompanhei Análise de Performance com indicadores de qualidade, tempo e custo da operação.",
    "indicadores de contact center": "Estruturei Indicadores de Contact Center para acompanhar qualidade, SLA e experiência do cliente.",
    "logistics operations": "Liderei as operações logísticas de ponta a ponta, conectando capacidade, cobertura geográfica e nível de serviço.",
    "logistics operations management": "Liderei a gestão de operações logísticas de ponta a ponta, conectando capacidade, cobertura e nível de serviço.",
    "order management": "Conduzi a gestão de pedidos do recebimento à expedição, integrando picking, packing e conferência em uma única operação.",
    "logistics sla management": "Implantei a gestão de SLAs logísticos com indicadores de saturação de frota, tempo de entrega e frequência de pedidos.",
    "gestao de cd / armazem": "Liderei a gestão de CD e armazém com endereçamento de estoque, inventário rotativo e coletores RF.",
    "vendor management": "Conduzi a gestão de fornecedores e parceiros logísticos, com negociação, contratos e repactuação por performance.",
    "supply chain management": "Atuei na gestão de supply chain integrando demanda, capacidade produtiva, estoque e outsourcing nacional e internacional.",
    "e-commerce": "Atuei em operação de e-commerce e marketplace, conectando oferta, demanda e experiência em plataforma digital de alta escala.",
    "production planning": "Coordenei o Planejamento de Produção e o plano mestre da companhia, definindo regras de alteração no período congelado do plano.",
    "warehouse operations": "Liderei as Operações de Armazém com endereçamento, inventário rotativo e sistema visual de abastecimento do picking.",
    "gestao de pessoas": "Liderei a gestão de pessoas da área, com definição de metas, avaliação de desempenho, planos de desenvolvimento e retenção de lideranças para sustentar o crescimento da operação.",
    "gestao de processos": "Atuei na gestão de processos de ponta a ponta, com padronização de rotinas, documentação, indicadores e ciclos de melhoria contínua para dar previsibilidade à execução.",
    "gestao de performance": "Estruturei a gestão de performance com metas por área, painel de indicadores e ritos de revisão de resultado para orientar as decisões operacionais.",
    "reducao de custos": "Atuei em redução de custos com revisão de orçamento, repactuação de contratos e priorização de investimentos por retorno operacional.",
    "projetos multifuncionais": "Conduzi projetos multifuncionais de ponta a ponta, com escopo, cronograma, responsáveis e captura de benefícios.",
    "reportes executivos": "Conduzi reportes executivos com consolidação de indicadores, riscos e planos de ação para a decisão da alta gestão.",
    "apresentacoes executivas": "Conduzi apresentações executivas ao board com cenários de receita e leitura de DRE.",
    "gestao orcamentaria": "Conduzi a gestão orçamentária da operação, com cenários anuais, acompanhamento de desvios e planos de correção junto às áreas.",
    "gestao da qualidade iso 9001": "Conduzi a gestão da qualidade sob ISO 9001, com controle de documentos, auditorias internas e tratamento de não conformidades para sustentar a conformidade do sistema.",
    "gestao de stakeholders": "Exerci a gestão de stakeholders entre diretoria, áreas corporativas e lideranças de campo, alinhando prioridades e compromissos de entrega.",
    "tomada de decisao orientada por dados": "Adotei tomada de decisão orientada por dados, conectando fontes operacionais, modelagem analítica e painéis de indicadores à agenda executiva.",
    "estruturacao de operacoes do zero": "Assumi a Estruturação de operações do zero ao desenhar a área, os processos e os rituais que ainda não existiam na companhia.",
    "melhoria de processos": "Apliquei melhoria de processos com redesenho de rotinas, padronização e priorização de melhorias junto às áreas parceiras.",
    "colaboracao multifuncional": "Atuei em colaboração multifuncional com marketing, produto e operação, alinhando prioridades e trade-offs de execução.",
    "analise de mercado": "Conduzi análise de mercado com leitura de tendências, concorrência e oportunidades comerciais para orientar decisões de portfólio e preço.",
    "analise de cenarios": "Usei análise de cenários para comparar capacidade, custo e nível de serviço antes de decisões operacionais.",
    "simulacao e modelagem": "Desenvolvi simulação e modelagem de cenários para dimensionar capacidade, custo e nível de serviço antes de decisões operacionais.",
    "modelagem economico-financeira": "Conduzi modelagem econômico-financeira com análise de viabilidade, payback e cenário de resultado para decisão de investimento.",
    "business case development": "Estruturei business case de investimento com cenário financeiro, payback e recomendação para aprovação da diretoria.",
    "planejamento operacional": "Estruturei o planejamento operacional conectando capacidade, demanda e nível de serviço.",
    "planos de negocio": "Estruturei business case de investimento com cenário financeiro, payback e recomendação para aprovação da diretoria.",
    "lideranca de equipes": "Desenvolvi liderança de equipes por meio de metas, ritos de gestão e desenvolvimento de lideranças.",
    "data-driven strategy": "Conduzi a estratégia comercial com abordagem data-driven, conectando indicadores de demanda, capacidade e resultado.",
    "storytelling": "Estruturei storytelling de cenários para levar decisões de capacidade e custo à diretoria, com narrativa apoiada em dados.",
}

# Some FIT_MAP targets intentionally list alternative stories.  Keep the
# clause itself human-readable while pinning claims whose evidence belongs to
# one specific experience; otherwise a broad target can copy the claim into a
# different company's role.
_PORTUGUESE_ATS_EXPERIENCE_SCOPE = {
    "governanca operacional": {"ifood_diretor_operacoes"},
    "lideranca interfuncional": {"ifood_diretor_operacoes"},
    "large-scale operations": {"ifood_diretor_operacoes"},
    "executive leadership": {"ifood_diretor_operacoes"},
    "cross-functional leadership": {"ifood_diretor_operacoes"},
    "automacao de processos": {"wehandle_head_operacoes"},
    "escalabilidade operacional": {"ifood_diretor_operacoes"},
    "otimizacao de processos": {"wehandle_head_operacoes"},
    "gestao de p&l": {"ifood_diretor_operacoes"},
    "logistics operations": {"ifood_diretor_operacoes"},
    "logistics operations management": {"ifood_diretor_operacoes"},
    "vendor management": {"ifood_head_operacoes", "ifood_diretor_operacoes"},
    "data-driven strategy": {"ifood_diretor_operacoes"},
    "storytelling": {"ifood_diretor_operacoes"},
    "otif": {"trifil_sop"},
    "simulacao e modelagem": {"ifood_head_operacoes"},
    "modelagem economico-financeira": {"trifil_materiais"},
    "service management": {"wehandle_head_operacoes"},
    "business case development": {"trifil_materiais"},
    "tms": {"ifood_diretor_operacoes"},
    "order management": {"trifil_expedicao"},
    "logistics sla management": {"ifood_head_operacoes"},
    "desenvolvimento de liderancas": {"vivareal_planejamento_operacoes"},
    "excelencia operacional": {"trifil_sop"},
    "produtividade de picking": {"trifil_expedicao"},
    "production planning": {"trifil_sop"},
    "gestao de cd / armazem": {"trifil_expedicao"},
    "supply chain management": {"trifil_sop"},
    "e-commerce": {"ifood_head_operacoes", "ifood_diretor_operacoes"},
    "warehouse operations": {"trifil_expedicao"},
    "gestao de pessoas": {"vivareal_planejamento_operacoes"},
    "gestao de performance": {"ifood_diretor_operacoes"},
    "reducao de custos": {"ifood_diretor_operacoes"},
    "gestao orcamentaria": {"ifood_diretor_operacoes"},
    "gestao da qualidade iso 9001": {"sanofi_operador_producao", "essencis_analista_negocios"},
    "gestao de stakeholders": {"vivareal_planejamento_operacoes"},
    "tomada de decisao orientada por dados": {"ifood_head_operacoes"},
    "gestao de processos": {"trifil_sop"},
    "estruturacao de operacoes do zero": {"wehandle_head_operacoes"},
    "melhoria de processos": {"wehandle_head_operacoes"},
    "colaboracao multifuncional": {"ifood_diretor_operacoes"},
    "analise de mercado": {"trifil_inteligencia_comercial"},
    "analise de cenarios": {"ifood_head_operacoes"},
    "planejamento operacional": {"ifood_head_operacoes", "ifood_diretor_operacoes"},
    "planos de negocio": {"trifil_planejamento_materiais", "trifil_sop"},
    "lideranca de equipes": {"vivareal_planejamento_operacoes", "ifood_diretor_operacoes"},
    "projetos multifuncionais": {"trifil_sop"},
    "reportes executivos": {"ifood_diretor_operacoes"},
    "apresentacoes executivas": {"vivareal_planejamento_operacoes"},
}

BULLET2_MAX_CHARS = 520


def _compact_bullet2(base: str, additions: str) -> str:
    """Keep bullet 2 readable when several ATS clauses land in the same slot."""
    combined = f"{base} {additions}".strip()
    if len(combined) <= BULLET2_MAX_CHARS:
        return combined
    sentences = [part.strip() for part in re.split(r"(?<=[.!?])\s+", base) if part.strip()]
    if len(sentences) > 1:
        combined = f"{sentences[0]} {additions}".strip()
    return combined


def _apply_defensible_portuguese_ats_keywords(
    experience: dict[str, Any], keywords: list[dict[str, Any]]
) -> dict[str, Any]:
    """Add targeted, evidence-backed ATS wording to a Portuguese CV.

    Only clauses with canonical evidence are allowed here.  The insertion is
    limited to a selected experience and to the FIT_MAP's top-eight targets;
    it is not a general keyword dump.
    """
    updated = dict(experience)
    bullets = [str(item) for item in experience.get("bullets", [])]
    applicable_bullet2: list[str] = []
    applicable_bullet3: list[str] = []
    current_text = " ".join(bullets)
    for item in sorted(keywords, key=lambda value: int(value.get("prioridade") or 999)):
        keyword = str(item.get("keyword") or "").strip()
        target = _normalize(str(item.get("experiencia_alvo") or ""))
        clause_key = _portuguese_ats_key(keyword)
        phrase = _PORTUGUESE_ATS_CLAUSES.get(clause_key)
        if not keyword or not phrase or not target:
            continue
        scoped_experiences = _PORTUGUESE_ATS_EXPERIENCE_SCOPE.get(clause_key)
        if scoped_experiences and str(experience.get("id") or "") not in scoped_experiences:
            continue
        if not scoped_experiences and not _experience_matches_target(experience, target):
            continue
        # A keyword already covered by its canonical wording or by a curated
        # PT-BR variant must not receive another clause: the reviewer counts the
        # variant as coverage, and stacking clauses turns bullet 2 into an
        # unreadable keyword dump.
        if any(
            _normalize(str(candidate)) in _normalize(current_text)
            for candidate in (keyword, *_keyword_translation_variants(keyword))
            if str(candidate or "").strip()
        ):
            continue
        expected_slot = str(item.get("bullet_sugerido") or "").strip().casefold()
        if expected_slot == "consegui" and len(bullets) > 2:
            applicable_bullet3.append(phrase)
        elif expected_slot == "utilizando":
            applicable_bullet2.append(phrase)
        elif _contains_quantitative_result(phrase):
            applicable_bullet3.append(phrase)
        else:
            applicable_bullet2.append(phrase)
        current_text = f"{current_text} {phrase}"

    if applicable_bullet2:
        slot = 1 if len(bullets) > 1 else 0
        bullets[slot] = _compact_bullet2(bullets[slot], " ".join(applicable_bullet2))
    if applicable_bullet3 and len(bullets) > 2:
        bullets[2] = f"{bullets[2].rstrip()} {' '.join(applicable_bullet3)}"
    updated["bullets"] = bullets
    return updated


def _english_ats_keyword_owners(
    selected: list[dict[str, Any]], keywords: list[dict[str, Any]]
) -> dict[str, str]:
    """Resolve a single owning experience per English ATS keyword.

    A keyword used to be applied to every scoped experience, which stacked
    near-duplicate clauses inside one bullet when the FIT_MAP pointed several
    keywords at the same story. The FIT_MAP target wins; otherwise the most
    recent scoped story in the CV owns the keyword.
    """
    owners: dict[str, str] = {}
    for item in keywords:
        keyword = str(item.get("keyword") or "").strip()
        if not keyword:
            continue
        clause_key = _english_ats_key(keyword)
        if clause_key not in _ENGLISH_ATS_CLAUSES:
            continue
        target = str(item.get("experiencia_alvo") or "").strip()
        owner = ""
        if target:
            for entry in selected:
                if _experience_matches_target(entry, target):
                    owner = str(entry.get("id") or "")
                    break
        if not owner:
            scoped = _ENGLISH_ATS_EXPERIENCE_SCOPE.get(clause_key)
            if scoped:
                for entry in selected:
                    entry_id = str(entry.get("id") or "")
                    if entry_id in scoped:
                        owner = entry_id
                        break
        if owner:
            owners[keyword] = owner
    return owners


def _apply_defensible_english_ats_keywords(
    experience: dict[str, Any],
    keywords: list[dict[str, Any]],
    *,
    keyword_owners: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Add only targeted, evidence-backed ATS wording to an English CV.

    The generator already selects the right experience for each FIT_MAP keyword,
    but previously discarded that mapping when materializing English bullets. The
    controlled clauses keep the wording factual and place no more than the
    vacancy's targeted keywords into an experience.
    """
    updated = dict(experience)
    bullets = [str(item) for item in experience.get("bullets", [])]
    applicable_bullet2: list[str] = []
    applicable_bullet3: list[str] = []
    current_text = " ".join(bullets)
    for item in sorted(keywords, key=lambda value: int(value.get("prioridade") or 999)):
        keyword = str(item.get("keyword") or "").strip()
        target = _normalize(str(item.get("experiencia_alvo") or ""))
        clause_key = _english_ats_key(keyword)
        phrase = _ENGLISH_ATS_CLAUSES.get(clause_key)
        if not keyword or not phrase or not target:
            continue
        owner = (keyword_owners or {}).get(keyword)
        if owner:
            if owner != str(experience.get("id") or ""):
                continue
        else:
            scoped_experiences = _ENGLISH_ATS_EXPERIENCE_SCOPE.get(clause_key)
            if scoped_experiences and str(experience.get("id") or "") not in scoped_experiences:
                continue
            if not scoped_experiences and not _experience_matches_target(experience, target):
                continue
        if any(
            _normalize(str(candidate)) in _normalize(current_text)
            for candidate in (keyword, *_keyword_translation_variants(keyword))
            if str(candidate or "").strip()
        ):
            continue
        if _contains_quantitative_result(phrase):
            applicable_bullet3.append(phrase)
        else:
            applicable_bullet2.append(phrase)
        current_text = f"{current_text} {phrase}"

    if applicable_bullet2:
        index = 1 if len(bullets) > 1 else 0
        bullets[index] = f"{bullets[index].rstrip()} {' '.join(applicable_bullet2)}"
    if applicable_bullet3 and len(bullets) > 2:
        bullets[2] = f"{bullets[2].rstrip()} {' '.join(applicable_bullet3)}"
    updated["bullets"] = bullets
    return updated


def _build_summary(
    selected: list[dict[str, Any]],
    fit_map: dict[str, Any],
    *,
    positioning: dict[str, Any] | None = None,
    language: str = "pt-BR",
) -> tuple[str, list[dict[str, Any]]]:
    cargo = str(fit_map.get("cargo") or "a vaga")
    support_pairs = _summary_support_pairs(
        selected,
        fit_map=fit_map,
        language=language,
    )
    supports = [
        {
            "summary_fragment": fragment,
            "experience_index": exp_index,
            "experience_id": selected[exp_index]["id"],
            "evidence_id": _evidence_id(
                selected[exp_index]["id"], f"bullet:{bullet_index}"
            ),
            "experience_role": selected[exp_index]["role"],
            "experience_company": selected[exp_index]["company"],
            "bullet_index": bullet_index,
            "defensible_evidence": selected[exp_index]["bullets"][bullet_index],
        }
        for fragment, exp_index, bullet_index in support_pairs
    ]
    if language == "pt-BR" and positioning is not None:
        profile = load_canonical_cv_facts()["summary_profiles"][language]
        opening = profile.get("opening") or _summary_opening(fit_map)
        proof = f"Na trajetória recente, liderei {supports[0]['summary_fragment']}. Também conduzi {supports[1]['summary_fragment']}."
        case = str(positioning["caso"]).strip().rstrip(".")
        used_terms = cv_positioning.normalize_tokens(f"{opening} {proof}")
        direction = ""
        if not cv_positioning.normalize_tokens(case).issubset(used_terms):
            direction = f"Busco uma posição em que eu possa {case[:1].lower()}{case[1:]}."
        summary = " ".join(part for part in (opening, proof, direction) if part)
    else:
        profile = load_canonical_cv_facts()["summary_profiles"][language]
        opening = profile.get("opening") or _summary_opening(fit_map)
        summary = str(profile["template"]).format(
            opening=opening,
            first=supports[0]["summary_fragment"],
            second=supports[1]["summary_fragment"],
            cargo=cargo,
        )
    return summary, supports


def _summary_opening(fit_map: dict[str, Any]) -> str:
    text_parts = [
        str(fit_map.get("cargo") or ""),
        str(fit_map.get("empresa") or ""),
        str(fit_map.get("dor_central") or ""),
    ]
    for field in ("keywords_vaga", "competencias_vaga"):
        values = fit_map.get(field) or []
        if isinstance(values, list):
            text_parts.extend(str(item) for item in values)
    normalized = _normalize(" ".join(part for part in text_parts if part))
    profile = load_canonical_cv_facts()["summary_profiles"]["pt-BR"]
    engineering_signals = profile["engineering_signals"]
    if any(_normalize(signal) in normalized for signal in engineering_signals):
        return str(profile["engineering_opening"])
    return str(profile["default_opening"])


def _summary_support_pairs(
    selected: list[dict[str, Any]],
    *,
    fit_map: dict[str, Any] | None = None,
    language: str = "pt-BR",
) -> list[tuple[str, int, int]]:
    desired = load_canonical_cv_facts()["selectors"]["summary_priority"]
    summary_fragments = load_canonical_cv_facts()["summary_fragments"][language]
    by_id = {entry["id"]: index for index, entry in enumerate(selected)}
    desired_rank = {experience_id: index for index, experience_id in enumerate(desired)}
    ordered_ids: list[str] = []

    if isinstance(fit_map, dict) and _top8_keywords(fit_map):
        target_stats: dict[str, tuple[int, int]] = {}
        for item in _top8_keywords(fit_map):
            target = str(item.get("experiencia_alvo") or "").strip()
            if not target:
                continue
            priority = int(item.get("prioridade") or 999)
            for experience in selected:
                if not _experience_matches_target(experience, target):
                    continue
                experience_id = str(experience["id"])
                count, first_priority = target_stats.get(experience_id, (0, 999))
                target_stats[experience_id] = (
                    count + 1,
                    min(first_priority, priority),
                )
        ordered_ids.extend(
            sorted(
                target_stats,
                key=lambda experience_id: (
                    -target_stats[experience_id][0],
                    target_stats[experience_id][1],
                    desired_rank.get(experience_id, len(desired_rank)),
                    experience_id,
                ),
            )
        )

    ordered_ids.extend(experience_id for experience_id in desired if experience_id not in ordered_ids)
    pairs: list[tuple[str, int, int]] = []
    for experience_id in ordered_ids:
        if experience_id not in by_id:
            continue
        fragment_data = summary_fragments.get(experience_id)
        if fragment_data is None:
            continue
        fragment, bullet_index = fragment_data
        pairs.append((fragment, by_id[experience_id], bullet_index))
        if len(pairs) == 2:
            break
    ensure(len(pairs) >= 2, "cv_summary_requires_two_supported_experiences")
    return pairs


def _persona_name(fit_map: dict[str, Any]) -> str:
    cargo = _normalize(str(fit_map.get("cargo") or ""))
    if "growth" in cargo or "negocio" in cargo:
        return "growth_operacional"
    return "operacoes_planejamento"


def _output_name(
    fit_map: dict[str, Any], *, active: Any | None = None, language: str | None = None
) -> str:
    # Keep the artifact name stable across reruns by preferring the original
    # intake identity instead of translated/adapted labels inside the FIT_MAP.
    cargo_source = str(getattr(active, "role", "") or fit_map.get("cargo") or "vaga")
    empresa_source = str(getattr(active, "company", "") or fit_map.get("empresa") or "empresa")
    cargo = _slug(cargo_source)
    empresa = _slug(empresa_source)
    suffix = "_en" if (language or _cv_language(fit_map)) == "en" else ""
    return f"{load_canonical_cv_facts()['filename_slug']}_{cargo}_{empresa}{suffix}.docx"


def _cv_language(fit_map: dict[str, Any]) -> str:
    return "en" if str(fit_map.get("idioma") or "").strip().casefold().startswith("en") else "pt-BR"


def _application_cv_language(application_paths: ApplicationPaths, fit_map: dict[str, Any]) -> str:
    """Read the persisted normalized language; never infer it from marker words here."""
    for key in ("required_cv_language", "idioma", "language"):
        language = str(fit_map.get(key) or "").strip()
        if language in {"pt-BR", "en"}:
            return language
    extract_path = application_paths.derived_dir / "job_extract.json"
    if extract_path.is_file():
        extract = read_json(extract_path)
        language = str((extract.get("job_identity") or {}).get("language") or "").strip()
        if language in {"pt-BR", "en"}:
            return language
    raise ValidationFailure("application CV language is missing from normalized inputs")


def _candidate_contact_facts() -> dict[str, str]:
    """Extract immutable renderer-facing identity facts from the canonical profile."""
    values = dict(load_canonical_cv_facts()["candidate"])
    if not all(values.values()):
        raise ValidationFailure("canonical candidate contact facts are incomplete")
    return values


def _normalize(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", text.casefold())
    return "".join(char for char in normalized if not unicodedata.combining(char))


def _slug(text: str) -> str:
    slug = _normalize(text)
    slug = re.sub(r"[^a-z0-9]+", "_", slug)
    return slug.strip("_") or "arquivo"


def _evidence_id(experience_id: str, claim: str) -> str:
    """Legacy placeholder replaced by canonical binding during payload assembly."""
    return f"unbound:{experience_id}:{claim}"


def _attach_canonical_provenance(payload: dict[str, Any]) -> None:
    """Bind every renderer-facing fact to immutable candidate source hashes."""
    revision = str(payload["metadata"].get("candidate_facts_revision") or "")
    sources = {
        "cv_facts": CV_FACTS_PATH,
        "profile": PROFILE_FACTS_PATH,
        "self_knowledge": SELF_KNOWLEDGE_PATH,
    }
    if payload.get("positioning") is not None:
        sources["positioning_catalog"] = cv_positioning.CATALOG_PATH
    catalog = {
        name: {"path": str(path), "sha256": sha256_file(path)}
        for name, path in sources.items()
    }
    source_bytes = {
        name: path.read_bytes()
        for name, path in sources.items()
    }
    source_text = {name: _normalize(raw.decode("utf-8")) for name, raw in source_bytes.items()}

    def value_hash(value: Any) -> str:
        return hashlib.sha256(str(value).encode("utf-8")).hexdigest()

    def evidence_id(source: str, kind: str, locator: str, value: Any) -> str:
        return hashlib.sha256(
            f"{revision}\0{source}\0{kind}\0{locator}\0{value_hash(value)}".encode("utf-8")
        ).hexdigest()

    evidence: dict[str, dict[str, str]] = {}

    def bind(source: str, kind: str, locator: str, value: Any) -> str:
        # A claim can only be published when its locator resolves in the
        # revision-pinned canonical source.  The opaque ID protects callers
        # from treating labels as proof while preserving auditability.
        if locator.startswith("catalog-entry:"):
            if source != "positioning_catalog":
                raise ValidationFailure("canonical catalog evidence source is invalid")
        elif _normalize(locator.split("::", 1)[0]) not in source_text[source]:
            raise ValidationFailure(f"canonical evidence locator is absent: {source}/{kind}")
        item_id = evidence_id(source, kind, locator, value)
        excerpt = _source_excerpt(source_bytes[source].decode("utf-8"), locator)
        evidence[item_id] = {
            "source": source,
            "kind": kind,
            "locator": locator,
            "source_excerpt": excerpt,
            "source_excerpt_sha256": hashlib.sha256(excerpt.encode("utf-8")).hexdigest(),
            "source_value": excerpt,
            "source_value_sha256": hashlib.sha256(excerpt.encode("utf-8")).hexdigest(),
            "value_sha256": value_hash(value),
        }
        return item_id

    for experience in payload["experiences"]:
        experience_id = str(experience["experience_id"])
        locator = _experience_source_locator(experience_id)
        experience["evidence_id"] = bind("cv_facts", "experience", locator, experience_id)
        experience["provenance"] = {
            "role": bind("cv_facts", "experience_role", locator, experience["role"]),
            "company": bind("cv_facts", "experience_company", locator, experience["company"]),
            "period": bind("cv_facts", "experience_period", locator, experience["period"]),
        }
        for index, bullet in enumerate(experience["bullets"]):
            bullet["evidence_id"] = bind(
                "cv_facts", "experience_bullet", f"{locator}::{index}", bullet["text"]
            )
    for experience in payload["experiencias"]:
        experience_id = str(experience["experience_id"])
        locator = _experience_source_locator(experience_id)
        experience["evidence_id"] = bind("cv_facts", "experience_pt", locator, experience_id)
        experience["provenance"] = {
            "cargo": bind("cv_facts", "experience_role_pt", locator, experience["cargo"]),
            "empresa": bind("cv_facts", "experience_company_pt", locator, experience["empresa"]),
            "periodo": bind("cv_facts", "experience_period_pt", locator, experience["periodo"]),
            "bullets": [
                bind("cv_facts", "experience_bullet_pt", f"{locator}::{index}", bullet)
                for index, bullet in enumerate(experience["bullets"])
            ],
        }
    for mapping in payload["ats_keyword_coverage"]:
        experience_id = str(mapping["experience_id"])
        mapping["evidence_id"] = bind(
            "self_knowledge",
            "ats_evidence",
            _experience_source_locator(experience_id),
            mapping["defensible_evidence"],
        )
    for support in payload["summary_support"]:
        experience_id = str(support["experience_id"])
        support["evidence_id"] = bind(
            "self_knowledge",
            "summary_evidence",
            _experience_source_locator(experience_id),
            support["defensible_evidence"],
        )
    positioning = payload.get("positioning")
    if isinstance(positioning, dict):
        support = payload.get("positioning_support")
        if not isinstance(support, dict):
            raise ValidationFailure("positioning support is missing")
        item_id = bind(
            "positioning_catalog",
            "positioning_catalog",
            f"catalog-entry:{int(positioning['catalog_entry_id'])}",
            positioning["caso"],
        )
        support["evidence_id"] = item_id
    education_evidence = []
    for index, _ in enumerate(payload["education"]):
        source, locator = _education_source_locator(index)
        education_evidence.append(bind(source, "education", locator, payload["education"][index]))
    payload["claim_provenance"] = {
        "summary": [item["evidence_id"] for item in payload["summary_support"]],
        "education": education_evidence,
        "languages": [bind("cv_facts", "language", "languages", value) for value in payload["languages"]],
        "stack": bind("cv_facts", "technical_stack", "stack", payload["stack"]),
        "candidate": {
            key: bind("cv_facts", f"candidate_{key}", value, value)
            for key, value in payload["candidate"].items()
        },
    }
    if isinstance(positioning, dict):
        payload["claim_provenance"]["positioning"] = payload["positioning_support"]["evidence_id"]
    payload["metadata"]["candidate_facts"] = {
        "revision": revision,
        "sources": catalog,
        "evidence": evidence,
    }


def bounded_summary_inputs(fit_map: dict[str, Any]) -> dict[str, Any]:
    return {
        key: fit_map.get(key)
        for key in ("cargo", "empresa", "dor_central", "keywords_vaga", "competencias_vaga", "keywords_habilidade_ats", "idioma")
    }


def validate_positioning_contract(payload: dict[str, Any]) -> None:
    positioning = payload.get("positioning")
    if positioning is None:
        return
    if not isinstance(positioning, dict):
        raise ValidationFailure("CV positioning is invalid")
    required = ("catalog_entry_id", "area", "caso", "score", "matched_signals", "catalog_sha256")
    if any(key not in positioning for key in required):
        raise ValidationFailure("CV positioning is incomplete")
    entries = cv_positioning.load_catalog()
    entry = next((item for item in entries if item["id"] == positioning["catalog_entry_id"]), None)
    if entry is None:
        raise ValidationFailure("CV positioning catalog entry is missing")
    if (
        positioning["area"] != entry["area"]
        or positioning["caso"] != entry["casos"]
        or positioning["catalog_sha256"] != sha256_file(cv_positioning.CATALOG_PATH)
    ):
        raise ValidationFailure("CV positioning catalog binding is invalid")
    support = payload.get("positioning_support")
    claims = payload.get("claim_provenance") if isinstance(payload.get("claim_provenance"), dict) else {}
    if (
        not isinstance(support, dict)
        or support.get("catalog_entry_id") != positioning["catalog_entry_id"]
        or support.get("caso") != positioning["caso"]
        or support.get("evidence_id") != claims.get("positioning")
    ):
        raise ValidationFailure("CV positioning support is invalid")
    language = (payload.get("metadata") or {}).get("language")
    summary = str(payload.get("summary") or payload.get("resumo") or "")
    if language == "pt-BR" and not cv_positioning.normalize_tokens(positioning["caso"]).issubset(
        cv_positioning.normalize_tokens(summary)
    ):
        raise ValidationFailure("CV positioning case is missing from summary")
    result_key = str(entry["resultado_chave"])
    if any(result_key in str(item.get("summary_fragment") or "") for item in payload.get("summary_support", [])):
        raise ValidationFailure("CV positioning result key cannot support summary claims")


def validate_canonical_provenance(
    payload: dict[str, Any], *, fit_map: dict[str, Any] | None = None,
    fit_map_path: Path | None = None, fit_map_sha256: str | None = None,
) -> None:
    """Resolve every submitted evidence ID against canonical source bytes."""
    metadata = payload.get("metadata") if isinstance(payload.get("metadata"), dict) else {}
    facts = metadata.get("candidate_facts") if isinstance(metadata.get("candidate_facts"), dict) else {}
    expected_revision = provenance_service.candidate_facts_revision()
    if (
        facts.get("revision") != expected_revision
        or metadata.get("candidate_facts_revision") != expected_revision
    ):
        raise ValidationFailure("CV candidate facts revision mismatch")
    sources = facts.get("sources") if isinstance(facts.get("sources"), dict) else {}
    evidence = facts.get("evidence") if isinstance(facts.get("evidence"), dict) else {}
    if not sources or not evidence:
        raise ValidationFailure("CV canonical evidence catalog is missing")
    expected_sources = {
        "cv_facts": CV_FACTS_PATH,
        "profile": PROFILE_FACTS_PATH,
        "self_knowledge": SELF_KNOWLEDGE_PATH,
    }
    if payload.get("positioning") is not None:
        expected_sources["positioning_catalog"] = cv_positioning.CATALOG_PATH
    if set(sources) != set(expected_sources):
        raise ValidationFailure("CV canonical evidence sources are invalid")
    source_bytes: dict[str, bytes] = {}
    for source_name, expected_path in expected_sources.items():
        source = sources.get(source_name)
        if not isinstance(source, dict):
            raise ValidationFailure("CV canonical evidence source is missing")
        path = Path(str(source.get("path") or ""))
        if path.resolve() != expected_path.resolve() or not path.is_file() or sha256_file(path) != source.get("sha256"):
            raise ValidationFailure("CV canonical evidence source changed")
        source_bytes[source_name] = expected_path.read_bytes()
    for item in evidence.values():
        source_name = str(item.get("source") or "")
        locator = str(item.get("locator") or "")
        path_record = sources.get(source_name) if isinstance(sources, dict) else None
        if not isinstance(path_record, dict):
            raise ValidationFailure("CV evidence references an unknown canonical source")
        source_path = Path(str(path_record.get("path") or ""))
        source_value = source_bytes[source_name].decode("utf-8")
        expected_excerpt = _source_excerpt(source_value, locator)
        if (
            not locator
            or not str(item.get("kind") or "")
            or not str(item.get("value_sha256") or "")
            or item.get("source_excerpt") != expected_excerpt
            or item.get("source_excerpt_sha256") != hashlib.sha256(expected_excerpt.encode("utf-8")).hexdigest()
            or item.get("source_value") != expected_excerpt
            or item.get("source_value_sha256") != hashlib.sha256(expected_excerpt.encode("utf-8")).hexdigest()
            or (not locator.startswith("catalog-entry:") and _normalize(locator.split("::", 1)[0]) not in _normalize(source_path.read_text(encoding="utf-8")))
        ):
            raise ValidationFailure("CV evidence locator cannot be resolved")

    _validate_trusted_renderer_values(payload, fit_map=fit_map, fit_map_path=fit_map_path, fit_map_sha256=fit_map_sha256)
    required: list[str] = []
    def require(item_id: Any, kind: str, value: Any) -> None:
        item_id = str(item_id or "")
        required.append(item_id)
        record = evidence.get(item_id)
        if not isinstance(record, dict) or record.get("kind") != kind:
            raise ValidationFailure("CV evidence kind cannot be resolved")
        if record.get("value_sha256") != hashlib.sha256(str(value).encode("utf-8")).hexdigest():
            raise ValidationFailure("CV evidence value hash mismatch")

    for experience in payload.get("experiences", []):
        require(experience.get("evidence_id"), "experience", experience.get("experience_id"))
        provenance = experience.get("provenance") if isinstance(experience.get("provenance"), dict) else {}
        for key in ("role", "company", "period"):
            require(provenance.get(key), f"experience_{key}", experience.get(key))
        for bullet in experience.get("bullets", []):
            require(bullet.get("evidence_id"), "experience_bullet", bullet.get("text"))
    for experience in payload.get("experiencias", []):
        require(experience.get("evidence_id"), "experience_pt", experience.get("experience_id"))
        provenance = experience.get("provenance") if isinstance(experience.get("provenance"), dict) else {}
        pt_kinds = {
            "cargo": "experience_role_pt",
            "empresa": "experience_company_pt",
            "periodo": "experience_period_pt",
        }
        for key, kind in pt_kinds.items():
            require(provenance.get(key), kind, experience.get(key))
        for item_id, bullet in zip(provenance.get("bullets", []), experience.get("bullets", []), strict=True):
            require(item_id, "experience_bullet_pt", bullet)
    for mapping in payload.get("ats_keyword_coverage", []):
        require(mapping.get("evidence_id"), "ats_evidence", mapping.get("defensible_evidence"))
    for item in payload.get("summary_support", []):
        require(item.get("evidence_id"), "summary_evidence", item.get("defensible_evidence"))
    if payload.get("positioning") is not None:
        require((payload.get("positioning_support") or {}).get("evidence_id"), "positioning_catalog", payload["positioning"].get("caso"))
    claims = payload.get("claim_provenance") if isinstance(payload.get("claim_provenance"), dict) else {}
    for item_id, value in zip(claims.get("education", []), payload.get("education", []), strict=True):
        require(item_id, "education", value)
    for item_id, value in zip(claims.get("languages", []), payload.get("languages", []), strict=True):
        require(item_id, "language", value)
    require(claims.get("stack"), "technical_stack", payload.get("stack"))
    for key, value in payload.get("candidate", {}).items():
        require((claims.get("candidate") or {}).get(key), f"candidate_{key}", value)
    validate_positioning_contract(payload)
    if not required or any(item not in evidence for item in required):
        raise ValidationFailure("CV evidence ID cannot be resolved against canonical facts")


def _source_excerpt(source_text: str, locator: str) -> str:
    if locator.startswith("catalog-entry:"):
        entry_id = int(locator.split(":", 1)[1])
        for entry in json.loads(source_text):
            if isinstance(entry, dict) and entry.get("id") == entry_id:
                return json.dumps({key: entry[key] for key in ("id", "area", "casos")}, ensure_ascii=False, sort_keys=True)
        raise ValidationFailure("canonical positioning catalog entry is missing")
    token = _normalize(locator.split("::", 1)[0])
    for line in source_text.splitlines():
        if token and token in _normalize(line):
            return line.strip()
    raise ValidationFailure("canonical source excerpt is missing")


def _validate_trusted_renderer_values(
    payload: dict[str, Any], *, fit_map: dict[str, Any] | None,
    fit_map_path: Path | None, fit_map_sha256: str | None,
) -> None:
    """Recompute renderer inputs from canonical sources and trusted transforms.

    The evidence catalog is intentionally ignored here: it is an audit trail,
    not an authority for the rendered text.
    """
    metadata = payload.get("metadata") if isinstance(payload.get("metadata"), dict) else {}
    language = metadata.get("language")
    if language not in {"pt-BR", "en"}:
        raise ValidationFailure("CV canonical evidence language is invalid")
    raw_experiences = payload.get("experiences") if isinstance(payload.get("experiences"), list) else []
    ids = [str(item.get("experience_id") or "") for item in raw_experiences if isinstance(item, dict)]
    catalog = {str(item["id"]): item for item in _facts_experiences()}
    if not ids or len(ids) != len(set(ids)) or any(item_id not in catalog for item_id in ids):
        raise ValidationFailure("CV canonical evidence experience selection is invalid")
    selected = [catalog[item_id] for item_id in ids]
    family = str(metadata.get("job_family") or "operations")
    keyword_owners = (
        _english_ats_keyword_owners(selected, _top8_keywords(fit_map))
        if isinstance(fit_map, dict)
        else {}
    )
    materialized = [
        _materialize_experience(
            item,
            family,
            language=language,
            ats_keywords=_top8_keywords(fit_map),
            keyword_owners=keyword_owners,
        )
        for item in selected
    ]
    expected_candidate = _candidate_contact_facts()
    if fit_map is None or fit_map_path is None or not fit_map_sha256:
        raise ValidationFailure("CV canonical evidence requires immutable FIT_MAP input")
    summary_inputs = metadata.get("summary_inputs") if isinstance(metadata.get("summary_inputs"), dict) else {}
    expected_summary_inputs = bounded_summary_inputs(fit_map)
    if (
        metadata.get("summary_inputs_sha256")
        != hashlib.sha256(json.dumps(summary_inputs, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()
        or summary_inputs != expected_summary_inputs
        or summary_inputs.get("cargo") != metadata.get("cargo")
    ):
        raise ValidationFailure("CV canonical evidence summary inputs are invalid")
    source_fit_map = Path(str(metadata.get("source_fit_map") or ""))
    if (
        source_fit_map.resolve() != fit_map_path.resolve()
        or metadata.get("source_fit_map_sha256") != fit_map_sha256
        or (source_fit_map.is_file() and sha256_file(source_fit_map) != fit_map_sha256)
    ):
        raise ValidationFailure("CV canonical evidence FIT_MAP binding changed")
    job_description_path = Path(str(metadata.get("job_description_path") or ""))
    if not job_description_path.is_file():
        raise ValidationFailure("CV canonical evidence job description is missing")
    expected_positioning = cv_positioning.select_positioning(fit_map, job_description_path.read_text(encoding="utf-8"))
    if payload.get("positioning") != expected_positioning:
        raise ValidationFailure("CV canonical evidence positioning changed")
    expected_summary, _support = _build_summary(materialized, summary_inputs, positioning=expected_positioning, language=language)
    if payload.get("candidate") != expected_candidate or payload.get("stack") != _facts_stack():
        raise ValidationFailure("CV canonical evidence does not authorize rendered contact or stack")
    if language == "en":
        expected_experiences = [
            {"experience_id": item["id"], "role": item["role"], "company": item["company"], "period": item["period"], "bullets": item["bullets"]}
            for item in materialized
        ]
        actual_experiences = [
            {
                "experience_id": item.get("experience_id"), "role": item.get("role"), "company": item.get("company"),
                "period": item.get("period"), "bullets": [bullet.get("text") for bullet in item.get("bullets", [])],
            }
            for item in raw_experiences
        ]
        if (
            actual_experiences != expected_experiences
            or payload.get("education") != _facts_education("en")
            or payload.get("languages") != _facts_languages("en")
            or payload.get("summary") != expected_summary
        ):
            raise ValidationFailure("CV canonical evidence does not authorize rendered English values")
        return
    expected_experiences = [
        {"experience_id": item["id"], "cargo": item["role"], "empresa": item["company"], "periodo": item["period"], "bullets": item["bullets"]}
        for item in materialized
    ]
    actual_pt = [
        {"experience_id": item.get("experience_id"), "cargo": item.get("cargo"), "empresa": item.get("empresa"), "periodo": item.get("periodo"), "bullets": item.get("bullets")}
        for item in payload.get("experiencias", []) if isinstance(item, dict)
    ]
    if (
        actual_pt != expected_experiences
        or payload.get("formacao") != _facts_education("pt-BR")
        or payload.get("idiomas") != _facts_languages("pt-BR")
        or payload.get("resumo") != expected_summary
    ):
        raise ValidationFailure("CV canonical evidence does not authorize rendered Portuguese values")


def _english_period(period: str) -> str:
    months = {
        "jan": "Jan", "janeiro": "Jan", "fev": "Feb", "fevereiro": "Feb",
        "mar": "Mar", "março": "Mar", "abr": "Apr", "abril": "Apr",
        "mai": "May", "maio": "May", "jun": "Jun", "junho": "Jun",
        "jul": "Jul", "julho": "Jul", "ago": "Aug", "agosto": "Aug",
        "set": "Sep", "setembro": "Sep", "out": "Oct", "outubro": "Oct",
        "nov": "Nov", "novembro": "Nov", "dez": "Dec", "dezembro": "Dec",
    }
    translated = period
    for source, target in months.items():
        translated = re.sub(rf"\b{source}(?=/|\s)", target, translated, flags=re.IGNORECASE)
    return (
        translated.replace("Atual", "Present")
        .replace("/", " ")
        .replace(" a ", " to ")
    )


def _experience_source_locator(experience_id: str) -> str:
    facts = load_canonical_cv_facts()
    locators = facts.get("experience_locators") or {}
    if experience_id in locators:
        return str(locators[experience_id])
    # Older revisions intentionally omit a locator for two historical
    # experiences.  Derive a stable locator from the same immutable record so
    # adding compatibility metadata does not invalidate every existing FIT_MAP
    # revision.  The company is present in candidate_cv_facts and is also the
    # token used by the canonical source excerpt resolver.
    for experience in facts.get("experiences", []):
        if isinstance(experience, dict) and experience.get("id") == experience_id:
            company = str(experience.get("company") or "").strip()
            if company:
                return company
            break
    raise ValidationFailure(f"canonical experience locator is missing: {experience_id}")


def _education_source_locator(index: int) -> tuple[str, str]:
    return "cv_facts", str(load_canonical_cv_facts()["selectors"]["education_source_locators"][index])
