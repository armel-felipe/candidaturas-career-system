# Fluxo direto: governança do Notion, anexo do CV e receipt (`NOTION-007`/`NOTION-008`)

Runbook derivado da execução end-to-end da **Riachuelo** (2026-09-24, PT-BR,
`standard_cv`, `local_20260924T192614_290971_riachuelo_639dd091`, Notion `ID 689`,
`3e50003f-9481-8114-96da-f5be107f047c`).

A cadeia `intake → draft → validate:fit-map:draft → fit-map:finalize → summary →
validate:fit-map:quality → register_keywords → context:assert-active → cv:build-content →
cv:validate-content → cv:docx → validate:docx → register_keywords --cv → review_output →
cv:deliver → notion:create-current` fechou `core_package_sealed` normalmente. As duas
lacunas abaixo são exclusivas do **modo bot único direto** (sem Harness/célula) e ficam
como `NOTION-007` e `NOTION-008` no `docs/roadmap.md`.

## 1. Anexar o CV final: propriedade `cv especifico`

O campo `files` que recebe o DOCX aprovado é **`cv especifico`** (`Arquivo final aprovado`
é `rich_text` e o create/update não o preenche).

```bash
npm run notion:attach-file -- <record_id> \
  --file outputs/<cv>.docx --property "cv especifico" --dry-run
npm run notion:attach-file -- <record_id> \
  --file outputs/<cv>.docx --property "cv especifico" --receipt outputs/_tmp/notion_attach_receipt_<record_id>.json
```

Regras aprendidas:

- **Sempre passar `--receipt` para `outputs/_tmp/`.** O default
  `.career-state/notion_file_upload_receipts.json` é root-owned neste runtime; a gravação
  do receipt falha com `PermissionError` **depois** de `update_page` já ter aplicado o
  anexo. O comando sai com traceback, o operador reexecuta e o arquivo entra **duas vezes**.
- Se duplicar, o conserto é reescrever a propriedade mantendo a primeira entrada por nome
  (o update substitui a lista inteira, não faz append):

```python
# outputs/_tmp/generated_scripts/fix_notion_files_duplicate.py
files = (page["properties"][prop_name]).get("files") or []
seen, kept = set(), []
for entry in files:
    if entry.get("name") in seen: continue
    seen.add(entry["name"]); kept.append(entry)
N.update_page(token, page_uuid, {"properties": {prop_name: {"files": kept}}})
```

- Leitura read-only de uma propriedade `files` (o `read-page` do CLI devolve `text` vazio
  para `files`, então não serve para auditar o anexo): usar
  `outputs/_tmp/generated_scripts/probe_notion_files.py <page_uuid> "<propriedade>"`, que
  chama `retrieve_page` direto e imprime `type`/`name`/`url` de cada entrada.

## 2. Campos de governança ficam vazios no fluxo direto

Depois de `notion:create-current` (`direct_receipt.stage=core_package_sealed`) e de
`notion:update-record-current -- <id> --application-id <app>`, os campos abaixo continuam
vazios: `Status revisão CV`, `Keywords cobertas no CV`, `Keywords em gap declarado`,
`Arquivo final aprovado`, `Idioma CV requerido`, `Idioma final do CV`, `Estado final`.

Motivo (verificado no código):

- `governance_field_values()` em `scripts/notion_sync.py` monta esses campos a partir dos
  `service_*` do FIT_MAP, e só o caminho `_fit_map_for_notion()`
  (`src/career/services/applications_v2.py`, usado pelo heartbeat/harness) enriquece o
  FIT_MAP com eles. O `notion:update-record-current` lê
  `.career-state/applications_v2/<application_id>/fit_map.json` **cru**, sem os `service_*`.
- O maintenance path `backfill-governance-fields` resolve os valores por
  `_local_governance_values(record_id, app_v2_dir)`, que lê
  `.career-state/applications_v2/<record_id>/fit_map.json` — diretório nomeado pelo ID
  numérico do Notion, que o fluxo direto **não cria**.

### Contorno verificado (enquanto `NOTION-007` não é corrigido)

1. Gerar o payload de serviço na candidatura canônica:

```python
from career.services import applications_v2 as A   # sys.path: src/
paths = {
  "fit_map": app_dir/"fit_map.json",
  "manifest": app_dir/"derived"/"manifest.json",
  "cv_review_report": app_dir/"cv_review_report.json",
  "polish_review": app_dir/"polish_review.json",
  "fit_map_notion_payload": app_dir/"fit_map_notion_payload.json",
}
A._fit_map_for_notion(paths, state, review_report=None, polish_report=None)
```

   Script pronto: `outputs/_tmp/generated_scripts/seed_notion_governance_mirror.py <application_id> <record_id>`.

2. Ajustar o payload (o `state.json` do fluxo direto fica em `stage=created`, então
   `service_final_artifact` e `service_required_cv_language` saem nulos e o backfill os
   ignora por `_has_value`) e copiar para o espelho `<record_id>/`:

```python
payload["service_final_artifact"] = "outputs/<cv>.docx"
payload["service_required_cv_language"] = "pt-BR"
payload["service_final_cv_language"] = "pt-BR"
payload["service_status"] = payload["service_stage"] = "core_package_sealed"
payload["service_summary"] = "status_servico=core_package_sealed | score=<nota> | blockers=none | missing_top8=none"
# copiar para .career-state/applications_v2/<record_id>/{fit_map.json,manifest.json,
#   cv_review_report.json,polish_review.json}; manifest.json precisa de
#   required_cv_language=<pt|en>
```

3. Rodar o maintenance path:

```bash
./scripts/python.sh scripts/notion_sync.py refresh-applications-cache   # ~20 min, 616 páginas
./scripts/python.sh scripts/notion_sync.py backfill-governance-fields \
  --report outputs/_tmp/governance_backfill_<empresa>.json
```

Notas duras:

- `npm run notion:memory:sync -- --refresh missing` **falha** neste runtime com
  `ValueError: run_task requires an application-scoped WorkflowStateStore`
  (`src/career/tasks/registry.py`). Usar os dois comandos acima diretamente.
- O backfill **nunca** toca página com `Etapa Funil` fora da allowlist; `Aplicação
  andamento` e `Fila Agente` são elegíveis (`ensure_page_status_allows_update`).
- Nunca criar `.career-state/applications_v2/<record_id>/` com um FIT_MAP que não seja da
  mesma vaga: o espelho é lido por `_local_governance_values` quando o `record_id` bate.

## 3. Ordem que evita retrabalho

1. `notion:create-current -- --application-id <app> --fit-map <app>/fit_map.json --job-description <app>/job_description.md`
   (mesma chamada cria a página e sela em SQLite; `--dry-run` antes do primeiro uso).
2. `notion:attach-file` com `--receipt` em `outputs/_tmp/`.
3. Espelho de governança + `refresh-applications-cache` + `backfill-governance-fields`.
4. `notion:update-record-current -- <record_id> --application-id <app> --fit-map <app>/fit_map.json
   --job-description <app>/job_description.md` só se algum campo precisar voltar ao payload.
5. `applications:resolve -- --application-id <app>` → conferir `stage=core_package_sealed`,
   `notion_id` e `cv_path`.
6. `npm run docx:tmp:clean` **depois** de todos os gates (ele apaga
   `outputs/_tmp/output_review_report.json`).

`--extra-artifact` aceita somente `.md`/`.txt`/`.json`; usar para memória complementar, não
para o DOCX.
