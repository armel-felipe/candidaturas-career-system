# Plano de execução — backlog P2 remanescente (2026-11-24)

## 1. Objetivo

Fechar os **quatro itens `P2` em `BACKLOG`** de `docs/roadmap.md` — `NOTION-008`,
`GUPY-002`, `FITMAP-005` e `NOTION-013` — com correção canônica, teste de
regressão RED/GREEN e evidência verificável na própria linha do roadmap.

Nenhum item `P0`/`P1` está aberto. Este ciclo também corrige a linha stale do
`Registro de planos` descoberta na revisão do roadmap (`ROADMAP-002`).

## 2. Escopo do roadmap

Levantamento feito em 2026-11-24 sobre `docs/roadmap.md` (linhas 47-240).

| ID | P | Defeito em uma frase | Caminho canônico da correção | Allowlist de manutenção |
|---|---|---|---|---|
| `NOTION-008` | P2 | `notion:attach-file` escreve o receipt **depois** do `update_page`; se o receipt não é gravável o comando falha com o anexo já aplicado, e a retentativa duplica o arquivo | `scripts/notion_sync.py` (`attach_file_upload`, `_attachment_receipt_path`) | ✅ arquivo exato |
| `GUPY-002` | P2 | `ITEM_RE` absorve todo o texto após o item 10 (rodapé da skill) na história, e a contagem compara `declared` com texto colapsado | `src/career/services/habilidades_chave.py` + `.agents/skills/habilidades-chave/SKILL.md` | ✅ `src/`, `.agents/skills/` |
| `FITMAP-005` | P2 | O template de draft grava `"[preencher cargo da vaga]"`, induzindo title-case e o warning `role_not_literal_in_job_description` | `src/career/services/fit_map.py`, `src/career/services/applications_v2.py` (+ texto da skill) | ✅ `src/` |
| `NOTION-013` | P2 | `include_company_role=True` grava `title = role` (flag invertida), divergindo de `create-from-fit-map`/`update` | `scripts/notion_sync.py` (`build_description_properties`) | ✅ arquivo exato |
| `ROADMAP-002` | P2 | Linha do plano `2026-08-28-safe-session-and-canonical-maintenance` ainda diz “aguarda smoke de `HARNESS-015`”, mas `HARNESS-015` está `DONE` desde 2026-09-05 | `docs/roadmap.md` | fluxo normal de repo (doc) |

**Observa em paralelo, sem alterar:** `RUNTIME-030/036/037` e `CV-043`
(`SUPERSEDED`), todo o bloco `DONE` recente (`EMAIL-001`, `CV-056`, `CV-057`,
`IN-003`, `NOTION-014`, `NOTION-015`) e o runtime dos dois bots.

## 3. Decisão registrada — `NOTION-013`

Decisão do usuário em 2026-11-24: **captura precoce passa a compor
`Empresa - Cargo`**, alinhando `create-description-record` ao padrão dominante
do tracker (334 de 617 registros) e ao comportamento já corrigido em
`update_from_fit_map` (`tests/test_notion_update_title_keeps_company.py`).

Consequências aceitas:

- registros criados por captura precoce depois do patch nascem com
  `Empresa - Cargo`; registros antigos **não** são migrados por este plano;
- `company` vazio em captura precoce passa a ser erro explícito, nunca título
  reduzido ao cargo;
- a flag mantém o nome `include_company_role` e passa a significar o que diz.

## 4. Estado de partida comprovado

Fatos lidos no código atual, para o patch não brigar com a arquitetura:

1. **`NOTION-008`** — `attach_file_upload()` (`scripts/notion_sync.py:829`)
   executa `create_file_upload` → `send_file_upload` → `update_page` (linha 917)
   → `write_json` do receipt (linha 931). A idempotência existente depende
   exclusivamente do receipt (`receipt_key = page::property::sha256`, linhas
   857-871): sem receipt gravado, a retentativa reenvia. `_attachment_receipt_path`
   (linha 705) só valida que o caminho está dentro do workspace — não valida
   permissão de escrita. O subcomando `attach-file` não expõe
   `--application-id` (linha 3765).
2. **`GUPY-002`** — `ITEM_RE` (linha 103) termina com
   `(?=^\s*\d+\.\s+Habilidade:|\Z)`, então rodapé após o item 10 entra na
   história; `_extract_items` (linha 143) colapsa whitespace e grava
   `actual_count = len(historia)`; o validador (linhas 184-189) exige igualdade
   exata com `declared_count` e faixa 500-700.
3. **`FITMAP-005`** — o placeholder vive em `scripts/build_fit_map.py:605`,
   **fora da allowlist**. Os dois pontos de criação de draft estão em `src/`:
   `fit_map.py:43` (`write_template`) e `applications_v2.py:1086`/`1483`
   (`draft_template()`). O warning é gerado em `src/career/services/fit_map.py:309`
   por contenção `casefold` do `cargo` no texto da vaga. Logo o fix cabe em
   `src/` sem tocar `scripts/`.
4. **`NOTION-013`** — `build_description_properties()` (linha 3241) resolve
   `title = role if include_company_role else f"{company} - {role}"` (linha
   3259). `create_description_record()` chama com `include_company_role=True`
   (linha 3384) e `update_description_record()` com `False` (linha 3306). Ou
   seja, hoje a flag inverte exatamente o caminho de captura precoce.
5. **Cobertura de teste existente:** não há teste algum referenciando
   `ITEM_RE`/`_extract_items`; `tests/test_notion_sync.py` e
   `tests/test_notion_update_title_keeps_company.py` cobrem update/create por
   FIT_MAP, não a captura precoce; `tests/test_maintenance_allowlist.py` fixa
   `CANONICAL_FILES` em dois arquivos exatos (`notion_sync.py`,
   `review_output.py`).

Baselines a medir na abertura da execução (Wave 0):

```text
python3 -m pytest tests/test_notion_sync.py tests/test_notion_update_title_keeps_company.py \
                  tests/test_maintenance_allowlist.py -q
python3 -m pytest tests/test_identity_firewall_request_and_habilidades.py -q
git status --porcelain | wc -l
```

O working tree já está sujo (`docs/roadmap.md` modificado). Regra: mudanças
incrementais e escopadas; nunca `git add -A`; `git diff --check` só nos arquivos
tocados; falha preexistente não é atribuída ao patch.

## 5. Modo de execução e fronteira de allowlist

- `scripts/notion_sync.py` entra por `npm run maintenance:request` +
  `npm run maintenance:apply` (dry-run sempre primeiro), porque é allowlisted
  por arquivo exato desde `MAINT-003`.
- `src/**` e `.agents/skills/**` entram pelo mesmo fluxo allowlisted.
- `tests/**` e `docs/**` **não** são allowlisted (`_normalise_relative_path`
  rejeita). Testes de regressão e sincronização do roadmap seguem o fluxo normal
  de repositório (branch + commit), com os gates do §7.
- Não criar `tests/` nem doc via patch de manutenção; não editar
  `tests/test_maintenance_allowlist.py` para “abrir” a allowlist neste ciclo.

## 6. Ondas

### Wave 0 — preparação (sem código)

1. Branch `fix/p2-backlog-2026-11-24`.
2. Medir baselines do §4 e registrar no commit de abertura.
3. Confirmar reprodução mínima de `GUPY-002` e de `NOTION-008` em teste que
   falha antes do patch (RED real, não hipotético).

**Saída:** branch criada, baselines registrados, nenhum arquivo canônico tocado.

### Wave 1 — `GUPY-002` (validador Gupy)

Arquivos: `src/career/services/habilidades_chave.py`,
`.agents/skills/habilidades-chave/SKILL.md`,
`tests/test_gupy_validation_blocks.py` (novo).

1. `ITEM_RE`: história passa a terminar no primeiro bloco que **não** pertence
   ao item — próxima linha `N. Habilidade:` **ou** linha em branco seguida de
   texto que não seja continuação do item (cobre o rodapé
   `Habilidades não selecionadas por falta de evidência distinta: ...`).
2. Contagem: manter `actual_count` normalizado e expor `raw_count`; o validador
   aceita `declared_count` igual ao normalizado **ou** ao cru e só falha quando
   difere dos dois por mais de 2 caracteres, com mensagem que informe as três
   medidas.
3. Skill: declarar que a contagem publicada é a normalizada (whitespace
   colapsado) e que o rodapé é obrigatório quando não há gaps.
4. RED/GREEN: arquivo com rodapé `Nenhuma.` → `items: 10, status: ok`; história
   com quebra de linha interna → sem mismatch; rodapé **não** entra em
   `actual_count`.

**Saída:** `tests/test_gupy_validation_blocks.py` verde, validador aceitando os
dois formatos de contagem.

### Wave 2 — `NOTION-013` (título da captura precoce)

Arquivos: `scripts/notion_sync.py`, `tests/test_notion_description_title.py`
(novo), `.agents/skills/notion-transactions/SKILL.md` (se houver exemplo de
título).

1. `build_description_properties`: `include_company_role=True` compõe
   `f"{company} - {role}"`; sem `company` → `SystemExit` explícito; sem
   `role` → `SystemExit`.
2. Conferir que `create_description_record` (linha 3376) continua passando a
   flag e que `update_description_record` (linha 3306) não muda de comportamento.
3. RED/GREEN: `build_description_properties(..., include_company_role=True)`
   com `company="Impulso"`, `role="Head de Operações"` → `"Impulso - Head de
   Operações"`; `include_company_role=False` + empresa/cargo → mesmo formato,
   sem regressão no update; empresa ausente + flag `True` → erro.
4. `create-description-record --dry-run` sobre descrição fixture mostrando
   `title = Empresa - Cargo` no payload.

**Saída:** teste novo verde, dry-run com `Empresa - Cargo`, nenhum título
histórico alterado.

### Wave 3 — `NOTION-008` (receipt e idempotência do anexo)

Arquivos: `scripts/notion_sync.py`, `tests/test_notion_attach_file_idempotency.py`
(novo).

1. **Idempotência antes do upload:** se a propriedade `files` já contém entrada
   com mesmo `name` e mesmo tamanho do arquivo local, retornar
   `status="already_attached"`, `would_attach=false`, sem criar segunda entrada;
   quando existir receipt com `sha256` do arquivo, esse é o critério primário.
   Limitação declarada: a API não devolve `sha256` do arquivo remoto, então
   `name`+tamanho é heurística documentada no retorno
   (`identity_source: "receipt_sha256" | "name_and_length"`).
2. **Receipt não pode invalidar escrita concluída:** gravar receipt em estado
   `pending` com `file_upload_id` antes de `update_page`; após `update_page`,
   promover para `attached`. Falha de escrita em qualquer etapa não aborta o
   comando depois da mutação — o retorno passa a incluir
   `receipt_status: "ok" | "unavailable"` e a execução termina com sucesso,
   informando o caminho tentado.
3. **Receipt gravável:** se o caminho pedido não for gravável (preflight
   `os.access` no diretório), usar
   `.career-state/notion_receipts/<nome-do-arquivo>.json` dentro do workspace e
   reportar `receipt_path_used`; nunca sair do workspace
   (`_attachment_receipt_path` continua bloqueando escape).
4. RED/GREEN: diretório de receipt somente leitura → anexo aplicado, comando
   sem exceção, `receipt_status="unavailable"` e retorno com `sha256`;
   reexecução no mesmo estado → `already_attached`, zero novo `update_page`;
   reexecução com receipt íntegro → `already_attached` pelo `sha256`.

**Saída:** teste novo verde cobrindo os três cenários; nenhum `SystemExit`
depois de mutação remota.

### Wave 4 — `FITMAP-005` (cargo literal no template)

Arquivos: `src/career/services/fit_map.py`,
`src/career/services/applications_v2.py`,
`.agents/skills/career-fit-analysis/SKILL.md`,
`tests/test_fit_map_template_prefill.py` (novo).

1. Criar `template_for_application(application_id)` (ou equivalente) que parte
   de `draft_template()` e sobrescreve `cargo`/`empresa` com os valores
   canônicos do intake (`applications.role`/`company`) — sem inventar dado e sem
   depender de `scripts/build_fit_map.py`.
2. `write_template` e os dois pontos de `applications_v2` passam a usar o
   template preenchido; quando não houver metadado, o placeholder vira
   instrução explícita de cópia literal do título
   (`[copiar o título exato do anúncio]`), nunca um texto que convide a
   title-case.
3. Skill `career-fit-analysis`: Passo 8/8.1 reforça que `cargo` é cópia literal
   do anúncio (complementa `FITMAP-004`, que já exige o literal).
4. RED/GREEN: aplicação fixture com `role="Head of Operations, LATAM"` →
   draft recém-gerado traz o literal exato e
   `fit-map:check:map-evidence`/`fit-map:score` não emitem
   `role_not_literal_in_job_description`; caminho legado
   `scripts/build_fit_map.py` segue intocado (registrado como limitação).

**Saída:** teste novo verde; `npm run fit-map:template -- --application-id
<fixture>` sem warning de cargo.

### Wave 5 — `ROADMAP-002`, fechamento e QA

1. Corrigir a linha stale `2026-08-28-safe-session-and-canonical-maintenance`
   (§ registro de planos) citando `HARNESS-015` `DONE`.
2. Mover os quatro itens para `DONE` com evidência (teste, comando, data) e
   atualizar a linha do plano para “Concluído”.
3. Registrar o resultado de `NOTION-013` como decisão de produto datada no
   `Histórico de decisões`.
4. Gates do §7 e commit por item (mensagem referenciando o ID).

## 7. Gates obrigatórios

```bash
python3 -m pytest tests/test_gupy_validation_blocks.py -q
python3 -m pytest tests/test_notion_description_title.py tests/test_notion_sync.py -q
python3 -m pytest tests/test_notion_attach_file_idempotency.py -q
python3 -m pytest tests/test_fit_map_template_prefill.py tests/test_fit_map_application_scope.py -q
python3 -m pytest tests/test_maintenance_allowlist.py tests/test_canonical_maintenance.py -q
npm run validate:structure
npm run runtime:verify -- --strict
git diff --check   # somente arquivos tocados
npm test           # suíte canônica completa antes de fechar o ciclo
```

Critério de bloqueio: qualquer gate vermelho impede marcar item como `DONE`; se
a falha for preexistente, registrar a baseline e o commit exato em que ela já
existia, sem “consertar de passagem”.

## 8. Fora de escopo

- Migrar títulos de registros antigos criados com `Cargo` puro (`NOTION-013`):
  decisão de produto já tomada, migração é item futuro se o usuário pedir.
- Alterar `scripts/build_fit_map.py` ou `tests/test_maintenance_allowlist.py`:
  o primeiro continua fora da allowlist e o fix canônico vive em `src/`; o
  segundo fixa a allowlist e não deve ser reescrito para abrir caminho.
- Reexecutar candidaturas, regenerar CVs, tocar Notion ao vivo ou reiniciar
  containers. Nenhum item deste ciclo exige escrita remota real.
- `RUNTIME-*`, `HARNESS-*`, `CELLULAR-*` e qualquer trabalho de runtime.

## 9. Riscos e mitigação

| Risco | Mitigação |
|---|---|
| `ITEM_RE` mais estrito quebrar arquivos legítimos com história em múltiplos parágrafos | Teste com fixture do formato canônico de 10 itens + rodapé; aceitar parágrafo interno desde que não seja rodapé nem próximo item |
| Heurística `name`+tamanho marcar como anexado um DOCX diferente de mesmo nome/tamanho | Preferir `sha256` do receipt; expor `identity_source` no retorno e nos logs |
| `include_company_role` mudar títulos em automação existente | Mudança só no caminho de captura precoce; `update` intocado; dry-run obrigatório antes de qualquer uso real |
| Prefill de `cargo` mascarar erro de intake | Prefill usa apenas o metadado canônico já persistido; se o intake estiver errado, o warning de cargo continua detectando |
| Suíte ampla com falhas preexistentes (histórico: `IntakePersistenceTests`) | Wave 0 registra baseline; gate compara contra ela, não contra zero absoluto |

## 10. Sincronização do roadmap

Antes de iniciar: plano registrado em `## Registro de planos`, IDs
`NOTION-008`, `GUPY-002`, `FITMAP-005`, `NOTION-013` apontando para este plano,
`ROADMAP-002` aberto.

Antes de encerrar:

- [ ] Cada ID tratado atualizado para `DONE` com teste/comando e data.
- [ ] `ROADMAP-002` fechado com a correção do registro de planos.
- [ ] Nenhuma pendência nova descoberta fica só no texto do plano.
- [ ] Linha do plano marcada como “Concluído em <data>; <evidência>”.

## 11. Estado da execução — 2026-11-24

| ID | Estado | Evidência |
|---|---|---|
| `GUPY-002` | `DONE` | `tests/test_gupy_validation_blocks.py` `6 passed`; commit `b1e64654` |
| `NOTION-013` | `DONE` | `tests/test_notion_description_title.py` `5 passed`; commit `4a6672da` |
| `FITMAP-005` | `DONE` | `tests/test_fit_map_template_prefill.py` `5 passed`; commit `09c9d628` |
| `ROADMAP-002` | `DONE` | linha do plano `2026-08-28-...` corrigida |
| `NOTION-008` | `DONE` | `tests/test_notion_attach_file_idempotency.py` `6 passed`; base de anexos/archive commitada junto do fix em `7fc20581` |

Gates executados: `48 passed` na bateria alvo, `45 passed` na bateria Notion,
`npm run validate:structure` aprovado, `npm run runtime:verify -- --strict` com
`blockers=[]` e `git diff --check` limpo nos arquivos tocados.

Decisão de 2026-11-24: a base de anexos/archive de `scripts/notion_sync.py`
(`attach_file_to_record`, `find_named_prop`, `_attachment_metadata`,
`_page_property_value`) foi commitada junto do fix, porque não existia no
`HEAD` e o `NOTION-008` não podia entrar isolado.
