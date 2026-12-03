from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import notion_sync
from career.services import notion as notion_service


def test_notion_projection_keeps_existing_governance_fields_and_adds_compact_positioning_snapshot() -> None:
    fit_map = {
        "keywords_para_ats": ["S&OP", "capacity planning"],
        "gaps_sem_cobertura": ["Sem experiência literal no setor"],
        "historias_selecionadas": {
            "principal": {"empresa": "iFood", "angulo": "escala operacional"}
        },
        "positioning_pack": {
            "application_id": "app-conexa",
            "fit_map_revision_id": "fit-v2",
            "positioning_revision_id": "positioning-v2",
            "candidate_evidence_revision_id": "evidence-v2",
            "thesis": "Escalar operações com governança.",
            "persona": "Executivo de operações",
            "stories": [
                {
                    "story_id": "story_a",
                    "title": "Escala",
                    "narrative": "Narrativa longa não deve ser enviada ao Notion.",
                }
            ],
            "claims": ["Claim defensável A"],
        },
    }

    values = notion_sync.governance_field_values(fit_map)
    blocks = notion_sync.notion_analysis_blocks(fit_map)
    serialized_blocks = json.dumps(blocks, ensure_ascii=False)

    assert values["keywords"] == "S&OP; capacity planning"
    assert values["gaps"] == "Sem experiência literal no setor"
    assert "Memória complementar" in serialized_blocks
    assert "positioning-v2" in serialized_blocks
    assert "evidence-v2" in serialized_blocks
    assert "story_a" in serialized_blocks
    assert "Narrativa longa não deve ser enviada" not in serialized_blocks


def test_notion_analysis_block_sequence_is_detected_as_already_present() -> None:
    fit_map = {
        "cargo": "Head de Operações",
        "empresa": "Dreamers.gr",
        "nota_aderencia": {"final": 4.75, "dimensoes": {}},
        "dor_central": "Conectar estratégia e execução.",
        "gaps_sem_cobertura": ["Sem experiência em agência"],
        "keywords_habilidade_ats": [],
    }
    blocks = notion_sync.notion_analysis_blocks(fit_map)

    assert notion_sync.analysis_blocks_already_present(blocks, blocks) is True
    assert notion_sync.analysis_blocks_already_present(blocks[:-1], blocks) is False


def test_notion_analysis_revision_is_detected_by_existing_section_marker() -> None:
    previous_fit_map = {
        "cargo": "Head de Operações",
        "empresa": "Dreamers.gr",
        "nota_aderencia": {"final": 4.75, "dimensoes": {}},
        "dor_central": "Conectar estratégia e execução.",
        "gaps_sem_cobertura": ["Sem experiência em agência"],
        "keywords_habilidade_ats": [],
    }
    revised_fit_map = {
        **previous_fit_map,
        "nota_aderencia": {"final": 7.25, "dimensoes": {}},
        "dor_central": "Escalar execução com governança.",
    }

    previous_blocks = notion_sync.notion_analysis_blocks(previous_fit_map)
    revised_blocks = notion_sync.notion_analysis_blocks(revised_fit_map)

    assert notion_sync.analysis_blocks_already_present(previous_blocks, revised_blocks) is True


def test_job_description_heading_reads_role_when_company_line_has_glued_rating() -> None:
    description = (
        "Beecenter Soluções em call Center3,9\n"
        "Gerente de Desenvolvimento de Negócios LogísticosSão Paulo, São Paulo"
        "Candidatura rápidaCandidatura rápida\n"
        "Suas qualificações para esta vagaEditar\n"
        "• Gestão\n"
    )

    heading = notion_sync.job_description_heading(description)

    assert "Gerente de Desenvolvimento de Negócios Logísticos" in heading
    assert notion_sync.is_company_rating_line("Beecenter Soluções em call Center3,9") is True


def test_fit_map_guard_accepts_role_line_when_next_line_is_company() -> None:
    description = (
        "Diretor De E-Commerce\n"
        "Empresa confidencial\n"
        "Todo Brasil\n"
        "Salário a combinar\n"
        "Presencial\n"
        "Hoje\n"
        "VAGAEMPRESACOMPARATIVO\n"
        "Veja se esta vaga combina com você\n"
        "Saiba quantos já se inscreveram\n"
        "Descrição longa da vaga com responsabilidades e requisitos. " * 4
    )
    fit_map = {"cargo": "Diretor De E-Commerce", "empresa": "Empresa confidencial"}

    assert notion_sync.job_description_heading(description) == "Empresa confidencial"
    assert "Diretor De E-Commerce" in notion_sync.job_description_heading_candidates(description)

    # A three-word role followed by a two-word company line must not be
    # discarded by the heading heuristics.
    notion_sync.ensure_fit_map_matches_job_description(fit_map, description, None, False)

    wrong_role = {**fit_map, "cargo": "Diretor de Marketing Digital"}
    try:
        notion_sync.ensure_fit_map_matches_job_description(wrong_role, description, None, False)
    except SystemExit as exc:
        assert "does not match FIT_MAP cargo" in str(exc)
    else:  # pragma: no cover - the guard must keep blocking real mismatches
        raise AssertionError("guard accepted a cargo that is not in the description")


def test_notion_update_twice_skips_analysis_append_after_revision(tmp_path, monkeypatch) -> None:
    job_description = tmp_path / "job.md"
    job_description.write_text(
        "# Head de Operações\n\n" + ("Descrição substantiva da vaga com planejamento e liderança. " * 8),
        encoding="utf-8",
    )
    fit_map = {
        "cargo": "Head de Operações",
        "empresa": "Dreamers.gr",
        "nota_aderencia": {"final": 5.0, "dimensoes": {}},
        "dor_central": "Conectar estratégia e execução.",
        "gaps_sem_cobertura": ["Sem experiência em agência"],
        "keywords_habilidade_ats": [],
    }
    fit_map_path = tmp_path / "fit_map.json"
    fit_map_path.write_text(json.dumps(fit_map), encoding="utf-8")
    remote_blocks = [notion_sync.heading_block("Pesquisa Inicial")]
    update_calls = []
    append_calls = []

    monkeypatch.setattr(
        notion_sync,
        "extract_page_payload",
        lambda *_args: {
            "description": job_description.read_text(encoding="utf-8"),
            "source_url": "",
            "properties": {"Etapa Funil": {"type": "status", "text": "Fila Agente"}},
        },
    )
    monkeypatch.setattr(notion_sync, "retrieve_blocks", lambda *_args: list(remote_blocks))
    monkeypatch.setattr(notion_sync, "discover_data_source_id", lambda *_args: "data-source")
    monkeypatch.setattr(
        notion_sync,
        "retrieve_data_source",
        lambda *_args: {"properties": {"Name": {"type": "title"}}},
    )
    monkeypatch.setattr(
        notion_sync,
        "update_page",
        lambda _token, page_id, payload: update_calls.append((page_id, payload)) or {"id": page_id},
    )

    def fake_append(_token, _page_id, children, *, after_block_id=None):
        append_calls.append({"children": children, "after_block_id": after_block_id})
        remote_blocks.extend(children)
        return {"results": children}

    monkeypatch.setattr(notion_sync, "append_blocks", fake_append)
    monkeypatch.setattr(notion_sync, "ensure_fit_map_matches_job_description", lambda *args: None)

    first = notion_sync.update_from_fit_map(
        "token",
        "database",
        "page-1",
        fit_map_path,
        job_description_path=job_description,
    )
    revised = {**fit_map, "nota_aderencia": {"final": 7.0, "dimensoes": {}}}
    fit_map_path.write_text(json.dumps(revised), encoding="utf-8")
    second = notion_sync.update_from_fit_map(
        "token",
        "database",
        "page-1",
        fit_map_path,
        job_description_path=job_description,
    )

    assert first["append_action"] == "appended"
    assert second["append_action"] == "skipped"
    assert len(update_calls) == 2
    assert len(append_calls) == 1


def test_automation_update_requires_an_allowed_funnel_stage() -> None:
    allowed = ("Aplicação Andamento", "Aplicação andamento", "Fila Agente", "Aplicação em Análise")
    for stage in allowed:
        notion_sync.ensure_page_status_allows_update(
            {"properties": {"Etapa Funil": {"type": "status", "status": {"name": stage}}}}
        )

    for stage in ("Aplicação Feita", "Desisti da vaga", "Entrevista", ""):
        try:
            notion_sync.ensure_page_status_allows_update(
                {"properties": {"Etapa Funil": {"type": "status", "status": {"name": stage}}}}
            )
        except SystemExit as exc:
            message = str(exc)
            assert "Etapa Funil" in message
            assert "alter" in message.casefold()
            assert "confirm" in message.casefold()
        else:
            raise AssertionError(f"stage must be blocked: {stage!r}")


def test_terminal_update_override_cannot_bypass_funnel_stage_guard() -> None:
    page = {"properties": {"Etapa Funil": {"type": "status", "status": {"name": "Aplicação Feita"}}}}

    try:
        notion_sync.ensure_page_status_allows_update(page, allow_terminal_status_update=True)
    except SystemExit:
        pass
    else:
        raise AssertionError("terminal stage must remain blocked even with the legacy override")


def test_description_update_checks_funnel_stage_before_loading_schema(tmp_path, monkeypatch) -> None:
    description = tmp_path / "job.md"
    description.write_text("# Operations Lead\n\n" + ("Lead operations and planning. " * 12), encoding="utf-8")
    page = {
        "id": "page-1",
        "properties": {"Etapa Funil": {"type": "status", "status": {"name": "Aplicação Feita"}}},
    }
    monkeypatch.setattr(notion_sync, "resolve_page_by_record_id", lambda *args: page)
    monkeypatch.setattr(
        notion_sync,
        "retrieve_data_source",
        lambda *args: (_ for _ in ()).throw(AssertionError("schema must not be loaded after a blocked stage")),
    )

    try:
        notion_sync.update_description_record("token", "database", 123, description)
    except SystemExit as exc:
        assert "Etapa Funil" in str(exc)
    else:
        raise AssertionError("description update must be blocked")


def test_status_update_checks_funnel_stage_before_writing(monkeypatch) -> None:
    monkeypatch.setattr(
        notion_sync,
        "extract_page_payload",
        lambda *args: {
            "properties": {
                "Etapa Funil": {
                    "type": "status",
                    "text": "Entrevista",
                }
            }
        },
    )
    monkeypatch.setattr(
        notion_sync,
        "discover_data_source_id",
        lambda *args: (_ for _ in ()).throw(AssertionError("schema must not be loaded after a blocked stage")),
    )

    try:
        notion_service.update_status("token", "database", "page-1", "Aplicação andamento")
    except SystemExit as exc:
        assert "Etapa Funil" in str(exc)
    else:
        raise AssertionError("status update must be blocked")


def test_attach_file_dry_run_resolves_files_property_and_reports_hash(tmp_path, monkeypatch) -> None:
    attachment = tmp_path / "vaga.pdf"
    attachment.write_bytes(b"job description pdf")
    page = {
        "id": "page-638",
        "properties": {
            "Etapa Funil": {"type": "status", "status": {"name": "Fila Agente"}},
            "vaga documento": {"id": "files-prop", "type": "files", "files": []},
        },
    }
    monkeypatch.setattr(notion_sync, "resolve_page_by_record_id", lambda *args: page)
    monkeypatch.setattr(notion_sync, "discover_data_source_id", lambda *args: "data-source")
    monkeypatch.setattr(
        notion_sync,
        "retrieve_data_source",
        lambda *args: {"properties": {"vaga documento": {"id": "files-prop", "type": "files", "files": {}}}},
    )

    result = notion_sync.attach_file_to_record(
        "token",
        "database",
        638,
        attachment,
        property_name="vaga documento",
        dry_run=True,
        workspace_root=tmp_path,
        receipt_path=tmp_path / "receipts.json",
    )

    assert result["resolved_page_id"] == "page-638"
    assert result["property_name"] == "vaga documento"
    assert result["content_length"] == len(b"job description pdf")
    assert result["content_type"] == "application/pdf"
    assert result["existing_files_count"] == 0
    assert result["would_attach"] is True
    assert result["receipt_path"].endswith("receipts.json")


def test_attach_file_preserves_existing_files_and_is_idempotent(tmp_path, monkeypatch) -> None:
    attachment = tmp_path / "vaga.pdf"
    attachment.write_bytes(b"job description pdf")
    page = {
        "id": "page-638",
        "properties": {
            "Etapa Funil": {"type": "status", "status": {"name": "Fila Agente"}},
            "vaga documento": {
                "id": "files-prop",
                "type": "files",
                "files": [{"name": "existing.pdf", "external": {"url": "https://example.test/existing.pdf"}}],
            },
        },
    }
    monkeypatch.setattr(notion_sync, "resolve_page_by_record_id", lambda *args: page)
    monkeypatch.setattr(notion_sync, "discover_data_source_id", lambda *args: "data-source")
    monkeypatch.setattr(
        notion_sync,
        "retrieve_data_source",
        lambda *args: {"properties": {"vaga documento": {"id": "files-prop", "type": "files", "files": {}}}},
    )
    monkeypatch.setattr(
        notion_sync,
        "create_file_upload",
        lambda *args: {"id": "upload-1", "status": "pending"},
    )
    monkeypatch.setattr(
        notion_sync,
        "send_file_upload",
        lambda *args: {"id": "upload-1", "status": "uploaded"},
    )
    updated_payloads = []
    monkeypatch.setattr(
        notion_sync,
        "update_page",
        lambda _token, _page_id, payload: updated_payloads.append(payload) or {"id": "page-638"},
    )
    receipt_path = tmp_path / "receipts.json"

    result = notion_sync.attach_file_to_record(
        "token",
        "database",
        638,
        attachment,
        property_name="vaga documento",
        workspace_root=tmp_path,
        receipt_path=receipt_path,
    )

    assert result["status"] == "attached"
    files = updated_payloads[0]["properties"]["vaga documento"]["files"]
    assert files[0]["name"] == "existing.pdf"
    assert files[1] == {
        "type": "file_upload",
        "file_upload": {"id": "upload-1"},
        "name": "vaga.pdf",
    }

    monkeypatch.setattr(
        notion_sync,
        "create_file_upload",
        lambda *args: (_ for _ in ()).throw(AssertionError("idempotent attach must not upload again")),
    )
    second = notion_sync.attach_file_to_record(
        "token",
        "database",
        638,
        attachment,
        property_name="vaga documento",
        workspace_root=tmp_path,
        receipt_path=receipt_path,
    )
    assert second["status"] == "already_attached"


def test_send_file_upload_uses_notion_multipart_contract(tmp_path, monkeypatch) -> None:
    attachment = tmp_path / "vaga.pdf"
    attachment.write_bytes(b"pdf bytes")
    captured = {}

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self):
            return b'{"status":"uploaded"}'

    def fake_urlopen(request, timeout):
        captured["request"] = request
        captured["timeout"] = timeout
        return Response()

    monkeypatch.setattr(notion_sync.urllib.request, "urlopen", fake_urlopen)
    result = notion_sync.send_file_upload("token", "upload-1", attachment, "application/pdf")

    request = captured["request"]
    body = request.data
    assert result["status"] == "uploaded"
    assert request.full_url.endswith("/file_uploads/upload-1/send")
    assert request.get_header("Notion-version") == notion_sync.NOTION_TEMPLATE_VERSION
    assert request.get_header("Content-type").startswith("multipart/form-data; boundary=")
    assert b'filename="vaga.pdf"' in body
    assert b"pdf bytes" in body


def test_direct_write_result_requires_application_scope() -> None:
    try:
        notion_sync.persist_direct_notion_result(
            {"page": {"id": "page-1", "url": "https://notion.test/page-1"}},
            application_id="",
            action="direct_create",
        )
    except ValueError as exc:
        assert "application_id" in str(exc)
    else:
        raise AssertionError("direct Notion persistence must require application scope")


def test_direct_real_write_requires_application_scope_before_remote_call() -> None:
    try:
        notion_sync.require_direct_notion_scope("", dry_run=False)
    except SystemExit as exc:
        assert "application-id" in str(exc)
    else:
        raise AssertionError("real direct writes must require application scope")


def test_direct_cli_scope_guard_runs_before_notion_configuration(monkeypatch) -> None:
    monkeypatch.setattr(
        notion_sync,
        "notion_config",
        lambda: (_ for _ in ()).throw(AssertionError("configuration must not be read")),
    )
    monkeypatch.setattr(
        "sys.argv",
        ["notion_sync.py", "create-from-fit-map"],
    )
    try:
        notion_sync.main()
    except SystemExit as exc:
        assert "application-id" in str(exc)
    else:
        raise AssertionError("direct CLI scope guard must run before configuration")


def test_application_id_resolves_scoped_notion_inputs_instead_of_global_defaults(tmp_path) -> None:
    app_dir = tmp_path / ".career-state" / "applications_v2" / "notion_641"
    app_dir.mkdir(parents=True)
    scoped_fit_map = app_dir / "fit_map.json"
    scoped_job = app_dir / "job_description.md"
    scoped_fit_map.write_text('{"empresa":"Shopee","cargo":"Gerente de Planejamento Comercial"}', encoding="utf-8")
    scoped_job.write_text("# Gerente de Planejamento Comercial — Shopee\n" + ("Descrição da vaga. " * 20), encoding="utf-8")

    resolved_fit_map, resolved_job = notion_sync.resolve_scoped_notion_inputs(
        "notion_641",
        Path(".career-state/fit_map.json"),
        None,
        workspace_root=tmp_path,
    )

    assert resolved_fit_map == scoped_fit_map
    assert resolved_job == scoped_job


def test_application_id_rejects_explicit_fit_map_from_another_scope(tmp_path) -> None:
    app_dir = tmp_path / ".career-state" / "applications_v2" / "notion_641"
    app_dir.mkdir(parents=True)
    scoped_fit_map = app_dir / "fit_map.json"
    scoped_fit_map.write_text('{"empresa":"Shopee","cargo":"Gerente de Planejamento Comercial"}', encoding="utf-8")
    wrong_fit_map = tmp_path / ".career-state" / "fit_map.json"
    wrong_fit_map.parent.mkdir(parents=True, exist_ok=True)
    wrong_fit_map.write_text('{"empresa":"Other","cargo":"Other Role"}', encoding="utf-8")

    try:
        notion_sync.resolve_scoped_notion_inputs(
            "notion_641",
            wrong_fit_map,
            None,
            workspace_root=tmp_path,
        )
    except SystemExit as exc:
        assert "scoped" in str(exc).casefold()
        assert "application-id" in str(exc)
    else:
        raise AssertionError("an explicit FIT_MAP from another scope must be rejected")


def test_direct_dry_run_can_preview_without_application_scope() -> None:
    notion_sync.require_direct_notion_scope("", dry_run=True)


def test_direct_write_result_persists_remote_page_identity(monkeypatch, tmp_path) -> None:
    captured = {}

    def fake_persist(**kwargs):
        captured.update(kwargs)
        return {"status": "persisted", "page_id": kwargs["page_id"]}

    monkeypatch.setattr(notion_sync, "register_direct_notion_sync", fake_persist)
    result = notion_sync.persist_direct_notion_result(
        {"page": {"id": "page-1", "url": "https://notion.test/page-1"}},
        application_id="app-1",
        action="direct_create",
        receipt_path=tmp_path / "receipt.json",
    )

    assert result["direct_receipt"]["status"] == "persisted"
    assert captured["application_id"] == "app-1"
    assert captured["page_id"] == "page-1"
    assert captured["url"] == "https://notion.test/page-1"
    assert captured["receipt_path"] == tmp_path / "receipt.json"


def test_direct_receipt_persistence_falls_back_to_local_src_when_wrapper_lacks_pythonpath(monkeypatch, tmp_path) -> None:
    import builtins

    captured = {}
    real_import = builtins.__import__
    blocked_once = {"value": False}

    def fake_import(name, *args, **kwargs):
        if name == "career.paths" and not blocked_once["value"]:
            blocked_once["value"] = True
            raise ModuleNotFoundError("simulated wrapper without PYTHONPATH=src")
        return real_import(name, *args, **kwargs)

    def fake_persist(**kwargs):
        captured.update(kwargs)
        return {"status": "persisted", "page_id": kwargs["page_id"]}

    monkeypatch.setattr(builtins, "__import__", fake_import)
    monkeypatch.setattr(notion_sync, "register_direct_notion_sync", fake_persist)

    result = notion_sync.persist_direct_notion_result(
        {"page": {"id": "page-2", "url": "https://notion.test/page-2"}},
        application_id="notion_641",
        action="direct_update_record",
        receipt_path=tmp_path / "receipt.json",
    )

    assert result["direct_receipt"]["status"] == "persisted"
    assert captured["application_id"] == "notion_641"


def test_set_governance_fields_sets_blocked_review_and_clears_artifact(
    tmp_path, monkeypatch
) -> None:
    page = {
        "id": "page-1058",
        "url": "https://notion.test/page-1058",
        "properties": {
            "Etapa Funil": {"type": "select", "text": "Aplicação andamento"},
            "Estado final": {"type": "select", "text": "done"},
            "Arquivo final aprovado": {
                "type": "rich_text",
                "text": "felipe_armel_cv.docx",
            },
        },
    }
    schema = {
        "properties": {
            "Etapa Funil": {"type": "select"},
            "Estado final": {
                "type": "select",
                "select": {"options": [{"name": "blocked_review"}, {"name": "done"}]},
            },
            "Arquivo final aprovado": {"type": "rich_text"},
        }
    }
    writes = []

    monkeypatch.setattr(
        notion_sync, "resolve_page_by_record_id", lambda *_args: page
    )
    monkeypatch.setattr(notion_sync, "discover_data_source_id", lambda *_args: "ds")
    monkeypatch.setattr(notion_sync, "retrieve_data_source", lambda *_args: schema)
    monkeypatch.setattr(
        notion_sync,
        "update_page",
        lambda _token, page_id, payload: writes.append((page_id, payload))
        or {"id": page_id, "url": "https://notion.test/page-1058"},
    )
    receipt = tmp_path / "governance.json"

    preview = notion_sync.set_governance_fields(
        "token",
        "database",
        1058,
        application_id="app-1058",
        final_state="blocked_review",
        clear_final_artifact=True,
        reason="CV reprovado pelo gate ATS",
        dry_run=True,
        receipt_path=receipt,
    )

    assert preview["status"] == "dry_run"
    assert writes == []

    result = notion_sync.set_governance_fields(
        "token",
        "database",
        1058,
        application_id="app-1058",
        final_state="blocked_review",
        clear_final_artifact=True,
        reason="CV reprovado pelo gate ATS",
        receipt_path=receipt,
    )

    assert result["status"] == "governance_fields_updated"
    assert result["funnel_stage"] == "Aplicação andamento"
    assert len(writes) == 1
    page_id, payload = writes[0]
    assert page_id == "page-1058"
    assert payload["properties"]["Estado final"] == {
        "select": {"name": "blocked_review"}
    }
    assert payload["properties"]["Arquivo final aprovado"] == {"rich_text": []}
    assert "Etapa Funil" not in payload["properties"]
    assert json.loads(receipt.read_text(encoding="utf-8"))["history"][0]["changes"]


def test_set_governance_fields_blocks_terminal_funnel_stage(monkeypatch) -> None:
    page = {
        "id": "page-2",
        "properties": {"Etapa Funil": {"type": "select", "text": "Aplicação Feita"}},
    }
    monkeypatch.setattr(
        notion_sync, "resolve_page_by_record_id", lambda *_args: page
    )

    try:
        notion_sync.set_governance_fields(
            "token",
            "database",
            2000,
            application_id="app-2000",
            final_state="blocked_review",
            reason="correção de governança",
            dry_run=True,
        )
    except SystemExit as exc:
        assert "fora das etapas permitidas" in str(exc)
    else:  # pragma: no cover - the funnel gate must fail closed
        raise AssertionError("terminal funnel stage was allowed to change")
