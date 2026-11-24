#!/usr/bin/env python3
"""Catálogo de Área/Especialização/Nível por experiência de CV.

A skill `especializacao-area-cadastro` só pode rodar depois que o CV da
candidatura existe. Este script resolve os campos a partir do cv_content da
candidatura e mantém um catálogo estável por `experience_id`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SKILL_REFERENCES = ROOT / ".agents/skills/especializacao-area-cadastro/references"
TAXONOMY_PATH = SKILL_REFERENCES / "taxonomia_pandape.json"
CATALOG_PATH = SKILL_REFERENCES / "experiencias_area_especializacao.json"
TAXONOMY_DOC_PATH = SKILL_REFERENCES / "taxonomia_pandape.md"
CATALOG_DOC_PATH = SKILL_REFERENCES / "experiencias_area_especializacao.md"
APPLICATIONS_DIR = ROOT / ".career-state/applications_v2"
OUTPUTS_DIR = ROOT / "outputs"


class CatalogError(RuntimeError):
    pass


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def read_json(path: Path) -> Any:
    if not path.is_file():
        raise CatalogError(f"missing_file: {path}")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise CatalogError(f"invalid_json: {path}: {exc}") from exc


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def normalize(value: Any) -> str:
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = text.casefold()
    for token in ("-", "_", "/", ",", "(", ")", ".", ":", ";"):
        text = text.replace(token, " ")
    return " ".join(text.split())


def load_taxonomy() -> dict[str, Any]:
    taxonomy = read_json(TAXONOMY_PATH)
    areas = taxonomy.get("areas")
    if not isinstance(areas, list) or not areas:
        raise CatalogError("taxonomy_invalid: areas ausente")
    return taxonomy


def canonical_area(taxonomy: dict[str, Any], value: str) -> str:
    wanted = normalize(value)
    for area in taxonomy["areas"]:
        if normalize(area) == wanted:
            return area
    raise CatalogError(f"area_not_in_taxonomy: {value!r}")


def canonical_especializacao(taxonomy: dict[str, Any], area: str, value: str) -> str:
    wanted = normalize(value)
    for item in taxonomy["especializacoes_por_area"].get(area, []):
        if normalize(item) == wanted:
            return item
    raise CatalogError(f"especializacao_not_in_area: {value!r} nao pertence a {area!r}")


def canonical_nivel(taxonomy: dict[str, Any], value: str) -> str:
    wanted = normalize(value)
    for item in taxonomy["niveis"]:
        if normalize(item) == wanted:
            return item
    raise CatalogError(f"nivel_not_in_taxonomy: {value!r}")


def load_catalog() -> dict[str, Any]:
    if not CATALOG_PATH.is_file():
        return {"kind": "experiencias_area_especializacao", "updated_at": utc_now(), "entries": []}
    catalog = read_json(CATALOG_PATH)
    if not isinstance(catalog.get("entries"), list):
        raise CatalogError("catalog_invalid: entries ausente")
    return catalog


def save_catalog(catalog: dict[str, Any]) -> None:
    catalog["updated_at"] = utc_now()
    write_json(CATALOG_PATH, catalog)
    render_catalog_doc(catalog)


def application_paths(application_id: str) -> tuple[Path, Path]:
    app_dir = APPLICATIONS_DIR / application_id
    cv_path = app_dir / "cv_content.json"
    job_path = app_dir / "job_description.md"
    if not cv_path.is_file():
        raise CatalogError(
            f"cv_content_missing: {cv_path}. A skill so roda depois do CV criado; "
            "execute cv:build-content/cv:docx antes."
        )
    return cv_path, job_path


def load_cv_experiences(application_id: str, *, allow_missing_docx: bool) -> list[dict[str, Any]]:
    cv_path, job_path = application_paths(application_id)
    payload = read_json(cv_path)
    metadata = payload.get("metadata") if isinstance(payload.get("metadata"), dict) else {}
    if metadata.get("application_id") not in (None, application_id):
        raise CatalogError("cv_content_application_id_mismatch")
    if job_path.is_file():
        fingerprint = hashlib.sha256(job_path.read_bytes()).hexdigest()
        if metadata.get("job_fingerprint") not in (None, fingerprint):
            raise CatalogError("cv_content_stale_for_active_job")
    output_name = str(payload.get("output_name") or "").strip()
    if output_name:
        artifact = OUTPUTS_DIR / Path(output_name).name
        if not artifact.is_file() and not allow_missing_docx:
            raise CatalogError(
                f"cv_docx_missing: {artifact}. Gere o DOCX (npm run cv:docx) antes de catalogar; "
                "use --allow-missing-docx apenas para diagnostico."
            )
    experiences = payload.get("experiences")
    if not isinstance(experiences, list) or not experiences:
        raise CatalogError("cv_content_without_experiences")
    return experiences


def find_entry(catalog: dict[str, Any], experience: dict[str, Any]) -> dict[str, Any] | None:
    exp_id = str(experience.get("experience_id") or "").strip()
    for entry in catalog["entries"]:
        if exp_id and entry.get("experience_id") == exp_id:
            return entry
    company = normalize(experience.get("company"))
    role = normalize(experience.get("role") or experience.get("cargo"))
    for entry in catalog["entries"]:
        if normalize(entry.get("company")) == company and normalize(entry.get("role")) == role:
            return entry
    return None


def resolve(application_id: str, *, allow_missing_docx: bool) -> dict[str, Any]:
    experiences = load_cv_experiences(application_id, allow_missing_docx=allow_missing_docx)
    catalog = load_catalog()
    rows: list[dict[str, Any]] = []
    missing: list[dict[str, Any]] = []
    for index, experience in enumerate(experiences, start=1):
        entry = find_entry(catalog, experience)
        row = {
            "index": index,
            "experience_id": experience.get("experience_id"),
            "role": experience.get("role") or experience.get("cargo"),
            "company": experience.get("company"),
            "period": experience.get("period"),
            "area": entry.get("area") if entry else None,
            "especializacao": entry.get("especializacao") if entry else None,
            "nivel": entry.get("nivel") if entry else None,
            "catalogued": entry is not None,
        }
        rows.append(row)
        if entry is None:
            missing.append(row)
    return {
        "status": "complete" if not missing else "missing_entries",
        "application_id": application_id,
        "experiences_count": len(rows),
        "catalogued_count": len(rows) - len(missing),
        "missing_count": len(missing),
        "rows": rows,
        "missing": missing,
    }


def add_entry(args: argparse.Namespace) -> dict[str, Any]:
    taxonomy = load_taxonomy()
    experiences = load_cv_experiences(args.application_id, allow_missing_docx=args.allow_missing_docx)
    target = next(
        (item for item in experiences if str(item.get("experience_id")) == args.experience_id),
        None,
    )
    if target is None:
        raise CatalogError(
            f"experience_not_in_cv: {args.experience_id!r} nao pertence ao CV de {args.application_id}"
        )

    area = canonical_area(taxonomy, args.area)
    especializacao = canonical_especializacao(taxonomy, area, args.especializacao)
    nivel = canonical_nivel(taxonomy, args.nivel)

    catalog = load_catalog()
    existing = next(
        (entry for entry in catalog["entries"] if entry.get("experience_id") == args.experience_id),
        None,
    )
    if existing and not args.update:
        raise CatalogError(
            "entry_exists: use --update apenas para corrigir erro comprovado "
            f"({existing.get('area')} / {existing.get('especializacao')} / {existing.get('nivel')})"
        )

    now = utc_now()
    entry = {
        "experience_id": args.experience_id,
        "company": target.get("company"),
        "role": target.get("role") or target.get("cargo"),
        "period": target.get("period"),
        "area": area,
        "especializacao": especializacao,
        "nivel": nivel,
        "notes": args.notes or "",
        "source": f"application:{args.application_id}",
        "updated_at": now,
    }
    if existing:
        entry = {**existing, **entry, "created_at": existing.get("created_at", now)}
        catalog["entries"] = [
            entry if item.get("experience_id") == args.experience_id else item
            for item in catalog["entries"]
        ]
        action = "updated"
    else:
        entry["created_at"] = now
        entry["alternatives"] = []
        catalog["entries"].append(entry)
        action = "added"

    save_catalog(catalog)
    return {"status": action, "entry": entry, "catalog_path": str(CATALOG_PATH.relative_to(ROOT))}


def validate() -> dict[str, Any]:
    taxonomy = load_taxonomy()
    catalog = load_catalog()
    problems: list[str] = []
    seen: set[str] = set()
    for index, entry in enumerate(catalog["entries"], start=1):
        exp_id = str(entry.get("experience_id") or "").strip()
        if not exp_id:
            problems.append(f"entries[{index}] sem experience_id")
            continue
        if exp_id in seen:
            problems.append(f"experience_id duplicado: {exp_id}")
        seen.add(exp_id)
        for field in ("company", "role", "area", "especializacao", "nivel"):
            if not str(entry.get(field) or "").strip():
                problems.append(f"{exp_id}: campo vazio {field}")
        try:
            area = canonical_area(taxonomy, entry.get("area"))
            canonical_especializacao(taxonomy, area, entry.get("especializacao"))
            canonical_nivel(taxonomy, entry.get("nivel"))
        except CatalogError as exc:
            problems.append(f"{exp_id}: {exc}")
    return {
        "status": "ok" if not problems else "failed",
        "entries": len(catalog["entries"]),
        "problems": problems,
    }


def render_catalog_doc(catalog: dict[str, Any]) -> None:
    lines = [
        "# Área / Especialização / Nível por experiência",
        "",
        "Catálogo estável usado pela skill `especializacao-area-cadastro`.",
        "Fonte de verdade para preenchimento de formulários (Pandapé/InfoJobs e equivalentes).",
        "Nunca altere uma entrada existente sem `--update` e motivo registrado em `notes`.",
        "",
        f"Atualizado em: {catalog.get('updated_at', '')}",
        "",
        "| # | Experiência | Empresa | Período | Área | Especialização | Nível |",
        "|---|---|---|---|---|---|---|",
    ]
    for index, entry in enumerate(catalog["entries"], start=1):
        lines.append(
            "| {index} | {role} | {company} | {period} | {area} | {especializacao} | {nivel} |".format(
                index=index,
                role=entry.get("role", ""),
                company=entry.get("company", ""),
                period=entry.get("period", ""),
                area=entry.get("area", ""),
                especializacao=entry.get("especializacao", ""),
                nivel=entry.get("nivel", ""),
            )
        )
    notes = [entry for entry in catalog["entries"] if entry.get("notes") or entry.get("alternatives")]
    if notes:
        lines += ["", "## Notas e alternativas", ""]
        for entry in notes:
            lines.append(f"### {entry.get('role')} | {entry.get('company')}")
            if entry.get("notes"):
                lines.append(f"- {entry['notes']}")
            for alt in entry.get("alternatives") or []:
                lines.append(
                    f"- Alternativa ({alt.get('when', 'contexto')}): "
                    f"{alt.get('area')} > {alt.get('especializacao')} (nível {alt.get('nivel')})"
                )
            lines.append("")
    CATALOG_DOC_PATH.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")


def render_taxonomy_doc() -> None:
    taxonomy = load_taxonomy()
    lines = [
        "# Taxonomia Pandapé / InfoJobs — Área, Especialização e Nível",
        "",
        f"Fonte: {taxonomy.get('source', 'formulário Pandapé')}",
        f"Extraído em: {taxonomy.get('extracted_at', '')}",
        "",
        "A Especialização depende da Área escolhida. Use os valores exatos abaixo.",
        "",
        f"## Área ({len(taxonomy['areas'])} opções)",
        "",
    ]
    lines += [f"- {area}" for area in taxonomy["areas"]]
    lines += ["", f"## Nível Hierárquico ({len(taxonomy['niveis'])} opções)", ""]
    lines += [f"- {nivel}" for nivel in taxonomy["niveis"]]
    lines += ["", "## Especialização por Área", ""]
    for area in taxonomy["areas"]:
        items = taxonomy["especializacoes_por_area"].get(area, [])
        lines += [f"### {area} ({len(items)})", ""]
        lines += [f"- {item}" for item in items]
        lines.append("")
    TAXONOMY_DOC_PATH.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")


def render_all() -> dict[str, Any]:
    render_taxonomy_doc()
    render_catalog_doc(load_catalog())
    return {
        "status": "ok",
        "taxonomy_doc": str(TAXONOMY_DOC_PATH.relative_to(ROOT)),
        "catalog_doc": str(CATALOG_DOC_PATH.relative_to(ROOT)),
    }


def format_table(payload: dict[str, Any]) -> str:
    header = "| # | Cargo | Empresa | Período | Área | Especialização | Nível | Status |"
    separator = "|---|---|---|---|---|---|---|---|"
    lines = [header, separator]
    for row in payload["rows"]:
        status = "catalogada" if row["catalogued"] else "FALTA"
        lines.append(
            "| {index} | {role} | {company} | {period} | {area} | {especializacao} | {nivel} | {status} |".format(
                index=row["index"],
                role=row["role"] or "",
                company=row["company"] or "",
                period=row["period"] or "",
                area=row["area"] or "—",
                especializacao=row["especializacao"] or "—",
                nivel=row["nivel"] or "—",
                status=status,
            )
        )
    lines.append("")
    lines.append(f"status={payload['status']} catalogadas={payload['catalogued_count']}/{payload['experiences_count']}")
    if payload["missing"]:
        lines.append("faltando: " + ", ".join(str(item["experience_id"]) for item in payload["missing"]))
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    resolve_parser = sub.add_parser("resolve", help="resolve Área/Especialização/Nível das experiências do CV")
    resolve_parser.add_argument("--application-id", required=True)
    resolve_parser.add_argument("--format", choices=("table", "json", "markdown"), default="table")
    resolve_parser.add_argument("--allow-missing-docx", action="store_true")
    resolve_parser.add_argument("--fail-on-missing", action="store_true")

    add_parser = sub.add_parser("add", help="adiciona uma experiência nova ao catálogo")
    add_parser.add_argument("--application-id", required=True)
    add_parser.add_argument("--experience-id", required=True)
    add_parser.add_argument("--area", required=True)
    add_parser.add_argument("--especializacao", required=True)
    add_parser.add_argument("--nivel", required=True)
    add_parser.add_argument("--notes", default="")
    add_parser.add_argument("--update", action="store_true")
    add_parser.add_argument("--allow-missing-docx", action="store_true")

    sub.add_parser("list", help="lista o catálogo")
    sub.add_parser("validate", help="valida catálogo contra a taxonomia")
    sub.add_parser("render", help="regenera os markdowns do catálogo e da taxonomia")

    args = parser.parse_args(argv)

    try:
        if args.command == "resolve":
            payload = resolve(args.application_id, allow_missing_docx=args.allow_missing_docx)
            if args.format == "json":
                print(json.dumps(payload, ensure_ascii=False, indent=2))
            else:
                print(format_table(payload))
            if args.fail_on_missing and payload["missing"]:
                return 1
            return 0

        if args.command == "add":
            print(json.dumps(add_entry(args), ensure_ascii=False, indent=2))
            return 0

        if args.command == "list":
            catalog = load_catalog()
            print(json.dumps(catalog, ensure_ascii=False, indent=2))
            return 0

        if args.command == "validate":
            result = validate()
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0 if result["status"] == "ok" else 1

        if args.command == "render":
            print(json.dumps(render_all(), ensure_ascii=False, indent=2))
            return 0
    except CatalogError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
