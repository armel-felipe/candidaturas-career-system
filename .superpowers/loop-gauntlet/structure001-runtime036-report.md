# Loop gauntlet — STRUCTURE-001 / RUNTIME-036

## Triage inicial de RUNTIME-036

Data: 2026-09-23  
Runtime alvo: `vagas_bot_01` em modo direto, workspace canônico `/opt/agent-projects/candidaturas`.

### Comandos executados

- `npm run runtime:diagnose -- --output outputs/_tmp/runtime_diagnosis_p2.json` — sucesso; diagnóstico persistido.
- `npm run local:strict:doctor` — `status=ok`; nenhum script obrigatório ausente.
- `npm run runtime:verify -- --strict` — `status=passed`; `blockers=[]`.

### Evidências relevantes

- `RUNTIME_SOURCE`: aprovado; dois compose inspecionados e nenhum desvio.
- `PROCESS_SCOPE`: aprovado; somente o perfil operacional `vagas_bot_01` usa o workspace canônico.
- `DB_SCHEMA`, `GATE_PROVENANCE`, `ARTIFACT_PROVENANCE`, `CROSS_BOT`, `JSON_CANONICAL_WRITE` e `ROLLBACK`: aprovados.
- `scripts/python.sh` resolve para `.venv/bin/python`, Python 3.12.3.
- `workflow_state.json` é explicitamente não autoritativo; o ponteiro `sqlite_only_restart` não seleciona execução.
- O diagnóstico do host não encontrou o binário `hermes` no `PATH`, mas isso não é um blocker do runtime direto: os compose declaram `CAREER_RUNTIME_MODE: direct`, o workspace canônico e o perfil `vagas_bot_01`, e o verificador estrito não reportou falha de resolução/escopo.

### Decisão

Não há defeito novo reproduzível no runtime direto do bot01. Os contratos de estabilidade e rota direta já cobrem o espaço do placeholder (`RUNTIME-033` e `RUNTIME-035`). Portanto, `RUNTIME-036` será marcado `SUPERSEDED` após o loop gauntlet e o QA final, sem alteração especulativa no código de runtime.

O fechamento permanece condicionado às rodadas repetidas e à sincronização final do roadmap.

## Implementação e loop gauntlet

### STRUCTURE-001

- Alteração: `IGNORED_PARTS` passou a conter somente os nomes explícitos `hermes-src-0.18.2` e `hermes-src.backup-2026-09-10`.
- Regressão focada: `tests/test_project_structure.py` — `3 passed`.
- Boundary check: `scripts/install.ps1` continua fora da lista de exclusão; os dois caminhos `.ps1` sob os snapshots são excluídos somente pelos nomes-raiz explícitos.
- Gauntlet de estrutura: `5/5` rodadas aprovadas, todas com saída estável `sha256=b9b5d2cb5159`.
- Nenhum snapshot foi removido, movido ou alterado.

### RUNTIME-036

- Gauntlet estrito: `5/5` rodadas aprovadas, todas com `status=passed`, `blockers=[]` e saída normalizada estável `sha256=a3524209cd42`.
- Os checks `RUNTIME_SOURCE`, `DB_SCHEMA`, `GATE_PROVENANCE`, `ARTIFACT_PROVENANCE`, `CROSS_BOT`, `PROCESS_SCOPE`, `JSON_CANONICAL_WRITE` e `ROLLBACK` permaneceram aprovados em todas as rodadas.
- Não foi criado código novo de runtime: não houve defeito direto reproduzível a corrigir.

## QA final

- `./.venv/bin/pytest -q tests/test_project_structure.py` — `3 passed`.
- `./.venv/bin/python -m py_compile scripts/validate_project_structure.py tests/test_project_structure.py` — passou.
- `npm run validate:structure` — passou.
- `npm run runtime:verify -- --strict` — passou, `blockers=[]`.
- `npm run local:strict:doctor` — `status=ok`, `missing_scripts=[]`.
- `git diff --check` scoped — passou.
- `npm test` — `1000 passed, 6 failed, 1 warning`. As seis falhas são fora deste escopo: expectativas históricas de paridade/max_turns do bot02, duas expectativas antigas de seleção de experiências Trifil e duas expectativas de dependências/mountpoints da imagem Hermes. Nenhuma é falha do scanner corrigido ou do runtime direto validado neste plano.

## Self-review

Revisão final dos arquivos alterados confirmou: a mudança de produção é limitada aos dois nomes de snapshot; o teste novo cobre os nomes exatos; o limite para rejeitar `.ps1` em fonte canônica foi preservado; `RUNTIME-036` não recebeu implementação especulativa; e o relatório registra comandos, resultados e falhas externas ao escopo. Nenhum blocker crítico ou importante permanece para os dois P2.

## Fechamento

Com o gauntlet e o QA concluídos, `STRUCTURE-001` deve ser marcado `DONE`. `RUNTIME-036` deve ser marcado `SUPERSEDED`, pois a triagem confirmou que o placeholder não representa um defeito reproduzível no modo direto vigente e já está coberto pelos contratos `RUNTIME-033` e `RUNTIME-035`.
