# RUNTIME-035 Direct Route Guard Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Impedir que o `vagas_bot_01` selecione ou retome a rota celular quando o workspace está em modo bot único direto, mantendo a rota celular disponível somente quando explicitamente habilitada.

**Architecture:** A decisão de modo será centralizada em um pequeno serviço de runtime, usado pelo CLI antes de criar, executar ou reparar uma run celular. A skill canônica `processe-a-vaga` será alinhada ao modo direto vigente, deixando a rota celular apenas como histórico/reativação explícita. O bloqueio será fail-closed, anterior a qualquer mutação no SQLite.

**Tech Stack:** Python 3, argparse/CLI existente, pytest, Markdown de skills, SQLite canônico, Docker/Hermes `vagas_bot_01`.

**Spec:** `AGENTS.md`, `.agents/skills/career-system/SKILL.md` e o diagnóstico do fluxo WTW que originou o `RUNTIME-035`.

## Global Constraints

- O único runtime operacional ativo é `vagas_bot_01`, em modo direto; `vagas_bot_02` não pode ser iniciado nem selecionado.
- Não usar HarnessSupervisor, `applications:run --run-agent`, cell requests, manifests, allowlists celulares ou heartbeat celular para executar a correção.
- Toda execução continua scoped por `application_id` e deve preservar as runs celulares históricas sem retomá-las.
- O bloqueio direto deve ocorrer antes de criar lease, run ou escrita no SQLite.
- A exceção celular exige `CAREER_RUNTIME_MODE=cellular`; ausência de modo explícito não autoriza a rota celular.
- A conclusão exige testes RED/GREEN, loop gauntlet, QA e atualização de `docs/roadmap.md` com evidência verificável.

---

### Task 1: Fix the canonical end-to-end route instructions

**Files:**
- Modify: `.agents/skills/processe-a-vaga/SKILL.md`
- Test: `tests/test_runtime035.py`

**Interfaces:**
- Consumes: governança direta de `AGENTS.md` e `career-system`.
- Produces: instruções que fazem `processe-a-vaga` usar intake, FIT_MAP, CV, entrega e Notion diretamente no bot01; a rota celular fica explicitamente condicionada ao modo celular reativado.

- [ ] **Step 1: Write the failing test**

  Criar asserções que leiam a skill canônica e exijam o aviso de precedência do modo direto, a sequência direta de comandos e a ausência de prescrição incondicional de `applications:run --run-agent`.

- [ ] **Step 2: Run test to verify it fails**

  Run: `scripts/python.sh -m pytest -q tests/test_runtime035.py`

  Expected: FAIL porque a seção atual ainda chama a rota de produção celular como caminho obrigatório.

- [ ] **Step 3: Write minimal documentation implementation**

  Inserir a precedência do modo direto no início da skill e substituir a seção de produção celular por um fluxo direto scoped. Manter uma seção histórica separada, condicionada a `CAREER_RUNTIME_MODE=cellular`, sem sugeri-la ao bot01 ativo.

- [ ] **Step 4: Run test to verify it passes**

  Run: `scripts/python.sh -m pytest -q tests/test_runtime035.py -k skill`

  Expected: PASS.

### Task 2: Add the fail-closed runtime mode guard

**Files:**
- Create: `src/career/services/runtime_mode.py`
- Modify: `src/career/cli.py`
- Test: `tests/test_runtime035.py`

**Interfaces:**
- Consumes: `CAREER_RUNTIME_MODE` e `CAREER_HERMES_PROFILE_NAME`/`CAREER_HERMES_PROFILE_ID`.
- Produces: `is_direct_runtime()` e `cellular_route_block_reason()`; `applications plan`, `run` e `repair` recusam mutação celular no modo direto antes de abrir/criar a run.

- [ ] **Step 1: Write the failing tests**

  Cobrir: perfil `vagas_bot_01` sem override bloqueia; `CAREER_RUNTIME_MODE=direct` bloqueia independentemente do perfil; `CAREER_RUNTIME_MODE=cellular` permite; um perfil sem modo explícito não é bloqueado pelo guard; chamadas bloqueadas não executam o executor.

- [ ] **Step 2: Run test to verify it fails**

  Run: `scripts/python.sh -m pytest -q tests/test_runtime035.py -k guard`

  Expected: FAIL porque o módulo e o gate do CLI ainda não existem.

- [ ] **Step 3: Write minimal implementation**

  Implementar o resolver sem dependência de banco. No ramo `applications` do CLI, antes de `run_explicit_cellular`, `Database()` ou `CellExecutor`, lançar `ValueError` com código textual estável `direct_runtime_cellular_route_disabled` e a orientação de usar os comandos diretos scoped.

- [ ] **Step 4: Run test to verify it passes**

  Run: `scripts/python.sh -m pytest -q tests/test_runtime035.py -k guard`

  Expected: PASS.

### Task 3: Align and verify bot01 behavior

**Files:**
- Modify: `docs/roadmap.md`
- Create: `.superpowers/loop-gauntlet/runtime-035-report.md`

**Interfaces:**
- Consumes: guard do CLI, skill corrigida e estado SQLite existente.
- Produces: evidência de que o bot01 não cria novas runs celulares ao processar uma candidatura; runs históricas permanecem intactas e o modo celular explícito continua testável em isolamento.

- [ ] **Step 1: Run focused regression and project gates**

  Executar `tests/test_runtime035.py`, testes de CLI/runtime relacionados, `npm run validate:structure`, `npm run runtime:verify -- --strict`, compilação dos arquivos alterados e `git diff --check`.

- [ ] **Step 2: Run the five-round loop gauntlet**

  Repetir cinco vezes a tentativa controlada de rota celular sob o perfil do bot01 e confirmar: bloqueio determinístico, zero nova linha em `application_runs`, zero lease criado e nenhum arquivo de candidatura alterado. Em seguida executar um smoke direto read-only dentro de `hermes-vagas-bot-01` e confirmar que `hermes-vagas-bot-02` permanece ausente/parado.

- [ ] **Step 3: Perform QA and document evidence**

  Registrar comandos, resultados, contagens antes/depois e limitações (se a suíte global mantiver falhas históricas do bot02). Atualizar `RUNTIME-035` para `DONE` somente com a evidência do guard, do loop gauntlet e do QA.

- [ ] **Step 4: Re-run final verification after documentation changes**

  Reexecutar `runtime:verify -- --strict`, o teste focado e `git diff --check`; confirmar que o relatório e o roadmap não introduziram estado operacional.
