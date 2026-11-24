# RECON-001 — Loop Gauntlet

Data: 2026-09-09  
Runtime: `hermes-vagas-bot-01` / `vagas_bot_01`  
Aplicação: `notion_639`

## Diagnóstico

Antes da correção, o comando canônico de reconciliação no bot retornava
`blocked_reconciliation` com `missing_identity`, `missing_job_description` e
`missing_fit_map`. A causa era o reconciliador usar `legacy_records` como prova
obrigatória, ignorando a linhagem canônica no `control-plane/career.db`.

O SQLite canônico continha identidade, descrição, FIT_MAP final, receipts,
artefato de CV aprovado e delivery. A única pendência real era a sincronização
Notion; portanto, o estágio correto era `notion_pending` com
`next_required_step=sync_notion`.

## RED/GREEN

- RED: regressões novas reproduziram o falso bloqueio sem `legacy_records` e a
  projeção não idempotente/stale.
- GREEN: o reconciliador passou a consultar a linhagem canônica, atualizar a
  projeção scoped e registrar evento somente quando há mudança; o cálculo de
  estágio recebe a raiz do workspace do runtime para validar artefatos
  portáveis dentro do container.

## Evidência de execução

Suíte focada:

```text
PYTHONPATH=src .venv/bin/pytest -q tests/test_reconciliation.py tests/test_application_projection.py tests/test_manual_delivery_receipt.py
18 passed in 4.77s
```

Gates:

- `npm run validate:structure` — passed
- `npm run runtime:verify -- --strict` — `blockers=[]`, passed
- `git diff --check` — passed

A suíte ampla (`npm test`) terminou com `947 passed, 1 warning, 2 failures`.
Os dois failures são asserções preexistentes de paridade entre os dois perfis
Hermes (`tests/test_bot02_profile_context.py` e
`tests/test_runtime_skill_precedence.py`) que ainda esperam `vagas_bot_02`
conectado e `max_turns=150`. Elas contradizem o modo operacional vigente de
bot único direto (`vagas_bot_01`, `max_turns=32`), não exercitam RECON-001 e
nenhum desses testes foi alterado nesta correção.

No `vagas_bot_01`, o apply inicial corrigiu a projeção com `applied_changes=1`.
O loop seguinte repetiu dry-run + apply + resolve cinco vezes, com todas as
rodadas aprovadas:

```text
round 1: dry=ready; apply_changes=0; stage=notion_pending
round 2: dry=ready; apply_changes=0; stage=notion_pending
round 3: dry=ready; apply_changes=0; stage=notion_pending
round 4: dry=ready; apply_changes=0; stage=notion_pending
round 5: dry=ready; apply_changes=0; stage=notion_pending
```

Em todas as rodadas:

- `blockers=[]`;
- `score=7.0`;
- `fit_map_path=.career-state/applications_v2/notion_639/fit_map.json`;
- `cv_path=outputs/felipe_armel_cv_gerente_de_custo_logistico_shopee_v2.docx`;
- próxima etapa real: `sync_notion`.

Não foi executada sincronização Notion, pois ela é uma etapa externa distinta e
continua corretamente pendente.
