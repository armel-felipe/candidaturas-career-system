# RECON-002 — loop gauntlet

Data: 2026-09-10  
Runtime: `vagas_bot_01` direto, `hermes-vagas-bot-01`, UID 10000  
Roadmap: `RECON-002`

## Diagnóstico

`applications.stage`, `score`, `fit_map_path` e `cv_path` eram uma projeção
denormalizada e podiam ficar stale depois de marcos diretos. A projeção
canônica é derivada de revisions, gates, artifacts, deliveries e Notion no
SQLite. No diagnóstico inicial, `291/293` candidaturas divergiam da projeção;
o drift podia alimentar a fila do heartbeat com uma etapa antiga.

## Correção

- Criado `synchronize_application_projection()` em
  `src/career/services/applications_v2.py`.
- Intake, FIT_MAP final, aprovação de CV, delivery, Notion e reconciliação
  individual passam a sincronizar a linha `applications` depois da transação.
- `applications reconcile` ganhou os alvos mutuamente exclusivos
  `--application-id` e `--all`.
- `Reconciler.reconcile_all("apply")` enumera somente candidaturas ativas do
  SQLite, registra bloqueios por candidatura e não interrompe o lote por um
  arquivo ilegível.
- A sincronização não cria receipts, artifacts, deliveries ou Notion syncs;
  apenas projeta evidência já persistida.

## Reparação do bot_01

Comando aplicado como UID 10000 dentro do container:

```text
npm run applications:reconcile -- --all --apply
```

As duas primeiras tentativas encontraram três relatórios de revisão e depois
um delivery receipt com `root:root 600`, ilegíveis para o runtime. As
permissões foram ajustadas somente nesses quatro arquivos, de `600` para
`644`, sem alterar conteúdo ou evidência. As tentativas de reparação então
concluíram, cumulativamente:

```text
application_count=292
reconciled_count=43
blocked_count=0
```

## Loop gauntlet

Cinco reexecuções completas após a reparação:

| Rodada | Candidaturas | Alteradas | Inalteradas | Bloqueios | Resultado |
|---:|---:|---:|---:|---:|---|
| 1 | 292 | 0 | 292 | 0 | reconciled |
| 2 | 292 | 0 | 292 | 0 | reconciled |
| 3 | 292 | 0 | 292 | 0 | reconciled |
| 4 | 292 | 0 | 292 | 0 | reconciled |
| 5 | 292 | 0 | 292 | 0 | reconciled |

QA independente no container confirmou:

- `projection_mismatches=0` em stage, score e paths;
- `queue_eligible_count=0`;
- `validation_receipts=1180`, `artifact_versions=62`, `deliveries=30` e
  `notion_syncs=16` no estado final;
- nenhum evento adicional nas rodadas idempotentes; total de eventos
  `canonical_projection_reconciled=290`, incluindo reparos já realizados no
  lote;
- `vagas_bot_01` ativo e `vagas_bot_02` não iniciado.

## QA

- `tests/test_reconciliation.py`: `7 passed`;
- suites focadas de reconciliação, projeção, Notion, delivery e CV: `29 passed`;
- `npm run validate:structure`: passou;
- `npm run runtime:verify -- --strict` no host: passou, `blockers=[]`;
- `npm run runtime:verify -- --strict` no container: passou, `blockers=[]`;
- `py_compile` dos arquivos alterados: passou;
- `git diff --check`: passou.

Status: **DONE**.
