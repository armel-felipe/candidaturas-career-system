# RECON-002 Canonical Projection Synchronization Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Manter `applications.stage`, score e paths de compatibilidade sincronizados com a projeção SQLite canônica após cada marco direto e reparar idempotentemente o drift histórico do `vagas_bot_01`.

**Architecture:** A sincronização será centralizada em `applications_v2.synchronize_application_projection()`, que sempre deriva o estado de receipts, revisions e artefatos e só depois atualiza a linha de compatibilidade. Os pontos de persistência direta chamarão essa função após suas transações; o reconciliador ganhará um modo bulk scoped para reparar candidaturas existentes sem consultar JSON global como autoridade.

**Tech Stack:** Python 3, SQLite, repositórios de persistência existentes, CLI argparse, pytest, Docker/Hermes `vagas_bot_01`.

**Spec:** `RECON-002` em `docs/roadmap.md`, `AGENTS.md` e o diagnóstico do drift `applications.stage` versus `build_sqlite_application_projection()` no banco canônico.

## Global Constraints

- O SQLite canônico é a autoridade; `state.json`, `workflow_state.json` e ponteiros globais só podem ser observados como compatibilidade.
- Toda operação permanece scoped por `application_id`; o bulk enumera IDs do SQLite e não escolhe vaga por arquivo global, Notion cache ou mensagem.
- A sincronização não fabrica gate, receipt, artefato, delivery ou Notion; somente projeta evidência já existente.
- O runtime ativo é `vagas_bot_01` direto; `vagas_bot_02`, Harness e rota celular não serão iniciados.
- A correção deve ser idempotente: segunda execução não pode gerar alteração nem evento duplicado.
- Encerrar somente após RED/GREEN, reconciliação bulk no bot01, cinco rodadas de loop gauntlet e QA final.

---

### Task 1: Add the canonical projection synchronizer

**Files:**
- Modify: `src/career/services/applications_v2.py`
- Test: `tests/test_recon002_projection_sync.py`

**Interfaces:**
- Consumes: `build_sqlite_application_projection(application_id, db, workspace_root=...)`, current analysis revision, approved CV artifact and `ApplicationRepository`.
- Produces: `synchronize_application_projection(application_id, db, workspace_root=None, event_name=...) -> dict` with `changed`, `stage`, `next_required_step`, `score`, `fit_map_path` and `cv_path`.

- [x] **Step 1: Write the failing test**

  Criar candidatura canônica com FIT_MAP validado, deixar `applications.stage` artificialmente em `analyze_pending`, chamar `synchronize_application_projection()` e exigir `fit_map_validated`/`build_cv`; chamar novamente e exigir `changed=False`.

- [x] **Step 2: Run test to verify it fails**

  Run: `scripts/python.sh -m pytest -q tests/test_recon002_projection_sync.py`

  Expected: FAIL porque a função ainda não existe.

- [x] **Step 3: Write minimal implementation**

  Derivar a projeção, resolver o score da revisão atual, localizar apenas o `fit_map.json` scoped e o CV aprovado da revisão corrente, atualizar a linha `applications` em uma transação e registrar um evento somente quando algum campo mudar.

- [x] **Step 4: Run test to verify it passes**

  Run: `scripts/python.sh -m pytest -q tests/test_recon002_projection_sync.py`

  Expected: PASS.

### Task 2: Wire direct persistence and bulk reconciliation

**Files:**
- Modify: `src/career/services/application_context.py`
- Modify: `src/career/tasks/registry.py`
- Modify: `src/career/services/persistence/artifact_repository.py`
- Modify: `src/career/services/delivery.py`
- Modify: `src/career/services/notion_persistence.py`
- Modify: `src/career/services/reconciliation.py`
- Modify: `src/career/cli.py`
- Test: `tests/test_reconciliation.py`

**Interfaces:**
- Consumes: sincronizador da Task 1.
- Produces: intake, FIT_MAP final, CV aprovado, delivery e Notion mantêm a projeção atual; `applications:reconcile --all --apply` repara todos os IDs canônicos de forma idempotente.

- [x] **Step 1: Write the failing integration tests**

  Cobrir que um marco direto atualiza a linha `applications`, que o reconciliador usa o sincronizador sem alterar receipts e que o modo bulk retorna contagem de alterados/inalterados.

- [x] **Step 2: Run test to verify it fails**

  Run: `scripts/python.sh -m pytest -q tests/test_recon002_projection_sync.py tests/test_reconciliation.py`

  Expected: FAIL porque os pontos de persistência não sincronizam e o CLI não aceita `--all`.

- [x] **Step 3: Write minimal implementation**

  Chamar a função somente depois das transações de persistência; adicionar `Reconciler.reconcile_projection()`/`reconcile_all()` para o modo canônico bulk; tornar `--application-id` e `--all` seletores mutuamente exclusivos e manter o fluxo individual existente.

- [x] **Step 4: Run test to verify it passes**

  Run: `scripts/python.sh -m pytest -q tests/test_recon002_projection_sync.py tests/test_reconciliation.py`

  Expected: PASS.

### Task 3: Repair bot01 state and run the gauntlet

**Files:**
- Modify: `docs/roadmap.md`
- Create: `.superpowers/loop-gauntlet/recon-002-report.md`

**Interfaces:**
- Consumes: comando bulk canônico e sincronização automática das Tasks 1–2.
- Produces: tabela `applications` do SQLite alinhada à projeção para todas as candidaturas reparáveis, sem mudança de receipts/artefatos; evidência de cinco reexecuções idempotentes.

- [x] **Step 1: Run focused/project QA**

  Executar testes focados, `npm run validate:structure`, `npm run runtime:verify -- --strict`, compilação dos arquivos alterados e `git diff --check`.

- [x] **Step 2: Apply the canonical repair in bot01**

  Executar `npm run applications:reconcile -- --all --apply` dentro de `hermes-vagas-bot-01` como UID 10000, registrar counts before/after e confirmar que nenhum receipt ou artefato foi criado pela sincronização.

- [x] **Step 3: Run five idempotent rounds**

  Reexecutar o mesmo comando quatro vezes e exigir `applied_changes=0` nas rodadas seguintes, sem mudança de status canônico, sem duplicação de `workflow_events` e sem novas linhas de receipts.

- [x] **Step 4: Perform final QA and close the roadmap item**

  Confirmar `vagas_bot_01` ativo, `vagas_bot_02` ausente/parado, rodar QA dentro e fora do container, registrar limitações de suíte global se houver e marcar `RECON-002` como `DONE` somente com o relatório anexado.
