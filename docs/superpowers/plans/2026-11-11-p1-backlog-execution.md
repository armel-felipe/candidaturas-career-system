# Plano de execução — todo o backlog P1 (2026-11-11)

## 1. Objetivo

Fechar os **sete itens `P1` em `BACKLOG`** de `docs/roadmap.md`, cada um com
correção canônica, teste de regressão RED/GREEN e evidência verificável no
próprio roadmap. Itens `P2`, itens `DONE` e qualquer trabalho de runtime ficam
fora do escopo.

## 2. Escopo do roadmap

Levantamento feito em 2026-11-11 sobre `docs/roadmap.md` (linhas 47-232).

| ID | P | Defeito em uma frase | Caminho canônico da correção | Allowlist de manutenção |
|---|---|---|---|---|
| `IN-002` | P1 | Selo `(Vaga verificada)` duplica o título e o guard do Notion recusa o registro | `src/career/services/intake.py` | ✅ `src/` |
| `INTAKE-002` | P1 | `intake:url` persiste HTML bruto e o fingerprint nasce sobre markup | `src/career/services/intake.py` (+ helper novo em `src/`) | ✅ `src/` |
| `CV-053` | P1 | Seletor de experiências casa história por **empresa** e alvo por termo genérico | `src/career/services/cv_content.py` | ✅ `src/` |
| `CV-042` | P1 | Falta cobertura ATS inglês para keywords canônicas usadas em FIT_MAP real | `src/career/services/cv_content.py` | ✅ `src/` |
| `CV-045` → `CV-054` | P1 | Keyword `REPOSICIONAMENTO` não é materializada em CV PT-BR | `src/career/services/cv_content.py`, `.agents/skills/career-system/references/keyword_translation_registry.json` | ✅ `src/`, `.agents/skills/` |
| `FITMAP-004` | P1 | `cargo` não precisa ser o título literal, gerando warning + bloqueio no Notion | `.agents/skills/career-fit-analysis/SKILL.md` | ✅ `.agents/skills/` |
| `NOTION-007` | P1 | Campos de governança ficam vazios no fluxo direto | `src/career/services/notion.py` + `scripts/notion_sync.py` | ⚠️ parte fora da allowlist — ver §4 |

**Observa em paralelo, sem alterar:** `RUNTIME-039`, `MCP-001`, `HARNESS-03x`
e todo o bloco `DONE` recente. **Não afetado:** `CV-039`, `NOTION-008`,
`GUPY-002` (P2).

**Fora do escopo por decisão:** o template `[preencher cargo da vaga]` vive em
`scripts/build_fit_map.py:605`, fora da allowlist. `FITMAP-004` fecha pela
documentação da skill, que é o critério registrado no roadmap; mudar o
placeholder exige decisão de allowlist e vira item separado (§9).

## 3. Estado de partida comprovado

Baselines medidos agora, para não atribuir regressão ambiental ao patch:

```text
pytest tests/test_cv_experience_selection.py .......... 36 passed
pytest tests/test_cv_ats_clauses.py tests/test_linkedin_intake_metadata.py \
       tests/test_linkedin_extract_job.py tests/test_notion_sync.py \
       tests/test_intake_persistence.py ................. 44 passed, 1 warning
git status --porcelain ................................. 7.054 arquivos modificados
```

O working tree já está sujo (referências de skill, `AGENTS.md`, Hermes,
worktrees). Regra: mudanças **incrementais e escopadas**; nunca `git add -A`;
nunca atribuir falha preexistente ao patch; `git diff --check` só sobre os
arquivos tocados.

Descobertas da preparação que mudam o tamanho do trabalho:

1. **`CV-042` está quase resolvida, com um resíduo real.** As oito keywords do
   item já existem em `_ENGLISH_ATS_CLAUSES` (118 chaves) e
   `_ENGLISH_ATS_EXPERIENCE_SCOPE` (69 chaves). Porém a cláusula de
   `financial planning & analysis (fp&a)` diz "financial planning **and**
   analysis" e o registry (164 entradas) não tem entrada para o termo:
   `find_line_with_keyword()` faz substring `casefold` literal, então
   `Financial Planning & Analysis (FP&A)` continuaria `missing_unexplained`.
   Além disso `kpi definition and tracking` e `root cause analysis` têm cláusula
   sem escopo (caem no fallback por alvo).
2. **`CV-053` tem duas causas independentes**, ambas confirmadas no código:
   `_experience_matches_company_reference()` (linha 675) compara só empresa, e
   `_select_experiences()` (866-870) entrega a string `empresa` inteira da
   história; no outro lado, `_experience_matches_target_exact()` (657-672) casa
   irmãos por termo genérico porque `_ROLE_TERM_ALIASES` mapeia
   `planejamento/planning` e `operações/operations` para o mesmo token.
3. **`IN-002` e `INTAKE-002` têm um único ponto de estrangulamento** em
   `src/career/services/intake.py`: `from_linkedin_job()` (769-782, via
   `result["role"]` e `_saved_job_metadata_hints_for_url()`) e `from_url()`
   (906-919, via `source_text`). Corrigir ali cobre `applications.role`,
   `identity.json`, heading do `job_description.md` e nome do DOCX sem tocar os
   extratores JS.
4. **`NOTION-007` não pode ser resolvida só em `src/`**: `notion:create-current`
   e `notion:update-record-current` chamam `scripts/notion_sync.py` direto, e
   `governance_field_values()` (1820) depende de chaves `service_*` que só o
   harness enriquece; `_local_governance_values()` (1983) resolve por
   `record_id`. Ambos os arquivos são `scripts/`.
5. **`FITMAP-004` fecha só com documentação.** O warning
   `role_not_literal_in_job_description` está em `src/career/services/fit_map.py:309`
   e compara `casefold` por contenção; a skill não exige o título literal.
6. **`CV-054` também é menor do que o registrado.** `_PORTUGUESE_ATS_CLAUSES`
   tem 75 chaves e o registry 164 entradas: das cinco keywords do caso Spark,
   três já materializam (`apresentacoes executivas`, `desenvolvimento de
   liderancas`, `governanca operacional`) e só `Data-Driven Strategy` e
   `Storytelling` estão sem cláusula/escopo.

## 4. Decisão aprovada para a Onda 5: opção B

Decidido em 2026-11-11 pelo usuário (registrado em `docs/roadmap.md`,
`## Histórico de decisões`):

**B — resolver a governança em `src/career/services/notion.py` e aplicar patch
mínimo declarado em `scripts/notion_sync.py`.**

Opções descartadas: **A** (ampliar `CANONICAL_PREFIXES` para todo `scripts/`,
abre escrita canônica em 200+ scripts) e **C** (só patch de host, repete a
dívida do `NOTION-009`). A dívida residual fica em `MAINT-003`.

## 5. Ondas de execução

Cada onda é independente e termina com gates próprios. Nenhuma onda toca
`.career-state/`, `outputs/`, DOCX entregue, FIT_MAP histórico ou registry
existente por edição manual.

### Onda 0 — higiene do roadmap e destravamento de decisão

**Estado: concluída em 2026-11-11.** Sem código.

1. Renumerar o `CV-045` de `BACKLOG` (linha 230, `REPOSICIONAMENTO`) para
   **`CV-054`**; o `CV-045` `DONE` (linha 209, `E-commerce / Marketplace` PT-BR)
   permanece. Registrar "renumerado de `CV-045` por duplicidade em 2026-11-11".
2. Renumerar a segunda ocorrência dos IDs duplicados `CV-033` e `HARNESS-018`
   para o próximo ID livre (`CV-055`, `HARNESS-037`), com nota de duplicidade.
3. Corrigir a linha vazia em 170 que quebra a renderização da tabela.
4. Promover `NOTION-011` para `DONE` somente se a evidência já descrita na
   própria linha (RED/GREEN + caso Concentrix restaurado) for reconferida; caso
   contrário, manter `BACKLOG` e registrar o que falta.
5. Registrar `MAINT-003` (§7) e as pendências novas de §9.

**Gate:** `git diff --check docs/roadmap.md`; nenhuma linha de item `DONE`
alterada além da renumeração.

### Onda 1 — intake: `IN-002` + `INTAKE-002`

**Estado: concluída em 2026-11-11.**

Mesmo arquivo, mesma família, um único commit lógico.

**`IN-002` — título duplicado pelo selo de verificação**

- Defeito: `result["role"]` e o `title` de `inbox/linkedin_saved_jobs.json`
  entram crus em `start_intake`; o heading nasce
  `Banco de Talentos (Vaga verificada)... Banco de Talentos` e o guard
  `ensure_fit_map_matches_job_description()` recusa o registro.
- Correção em `src/career/services/intake.py`:
  - helper `normalize_job_title(value)`: remove badges conhecidos
    (`(Vaga verificada)`, `(Verified job)`, `(Promovida)`, `(Repostada)`),
    colapsa o título repetido após separadores (`...`, ` - `, ` | `), normaliza
    espaços e separadores finais; **idempotente** e **sem** remover parênteses
    legítimos (`Gerente (Backoffice)`).
  - aplicar em `_saved_job_metadata_hints_for_url()` e no `role` de
    `from_linkedin_job()` / `from_linkedin_post()` antes de `start_intake`.
- Teste: `tests/test_linkedin_intake_metadata.py` +
  `tests/test_intake_role_normalization.py` com o card da Abbott
  (`4484750822`). Asserções: `role` limpo, hint limpo, heading
  `Cargo: <título>`, nome do DOCX sem repetição, `notion:create-current
  --dry-run` sem mismatch (mock).
- Não fazer: editar `scripts/linkedin_extract_job.js`.

**`INTAKE-002` — HTML bruto em `job_description.md`**

- Defeito: `from_url()` grava a string HTML; fingerprint nasce sobre markup e
  qualquer limpeza posterior quebra a cadeia (`cv_content_stale_for_active_job`).
- Correção: helper `html_to_job_text()` (novo módulo em `src/career/services/`,
  só stdlib `html.parser`) aplicado ao `source_text` **antes** de `start_intake`:
  `h1..h6` → `##`, `li` → `- `, `p`/`br`/`div` → quebra de linha, remoção de
  `script`/`style`, unescape de entidades, colapso de linhas vazias; texto sem
  tags passa inalterado (idempotente).
- Preservar como seção markdown: `Descrição da vaga`,
  `Responsabilidades e atribuições`, `Requisitos e qualificações`,
  `Informações adicionais`.
- Teste: `tests/test_intake_url_html_cleanup.py` com fixture Gupy (baseada em
  `.career-state/applications_v2/local_20261019T162449_770983_intralog_2dbeaa80/job_description.md`,
  fixture embutida, sem ler `.career-state` no teste). Asserções: zero tags,
  headings preservados, `job_description_heading()` resolve para `Cargo: ...`,
  fingerprint calculado sobre texto limpo, `FIT_MAP` continua
  `matches_active_job=true` sem edição manual.
- Não fazer: re-sanitizar descrições já persistidas (invalida fingerprints
  históricos).

**Gate da onda:** os 7 arquivos de teste da família intake + `py_compile`;
`npm run validate:structure`.

### Onda 2 — `CV-053`: seleção de experiências por cargo

**Estado: concluída em 2026-11-11.**

- Defeito comprovado: referência `Scalina (Trifil) — Coordenador de S&OP e
  Planejamento de Produção` marca as quatro experiências da Trifil; alvo
  `Coordenador de S&OP` casa também `trifil_materiais` por `planning`.
- Correção em `src/career/services/cv_content.py`:
  1. `_split_story_reference(reference)` → `(empresa, cargo|None)`, com split
     apenas quando o lado direito parece cargo; `projeto entrega certa`
     permanece intacto.
  2. Em `_select_experiences()`, quando a história declara cargo, exigir
     empresa **e** compatibilidade de cargo.
  3. Em `_experience_matches_target_exact()`, quando o alvo declara cargo,
     exigir grupo de título compatível **e** ao menos um termo decisivo em
     comum; `planning`, `operations` e `commercial` passam a ser genéricos
     (`_ROLE_GENERIC_TERMS`) e **não** bastam sozinhos.
  4. Referência explicitamente corporativa (`Scalina (Trifil)`) continua
     casando todos os cargos da empresa.
- Teste em `tests/test_cv_experience_selection.py`:
  - `test_story_with_company_and_role_does_not_select_sibling_role` →
    `_select_experiences()` inclui `trifil_sop`, exclui `trifil_materiais`
    (caso Lefosse);
  - alvo composto `Coordenador de S&OP` isola `trifil_sop`;
  - referência corporativa mantém o comportamento antigo;
  - bloco fundamental (WeHandle, iFood Diretor, iFood Head, VivaReal) e regras
    de `CV-029` (ponte cronológica, gap de 24 meses, limite de 8) preservados.
- **Não** replicar o contorno da candidatura Lefosse (trocar história para
  VivaReal): o teste deve provar o código, não o workaround.
- Gate: `tests/test_cv_experience_selection.py` (baseline 36) + suíte CV focada.

### Onda 3 — ATS: `CV-042` + `CV-054`

**Estado: concluída em 2026-11-11.**

**`CV-042` — cobertura ATS inglês**

- Trabalho real = resíduo, não as oito cláusulas (já existem):
  1. Reescrever a cláusula de `financial planning & analysis (fp&a)` para
     conter o termo literal `FP&A` (o matcher do reviewer é substring literal),
     sem dígito e mantendo evidência factual.
  2. Auditar por teste, com DOCX real, se `kpi definition and tracking` e
     `root cause analysis` (cláusula sem escopo) caem na experiência correta;
     só adicionar escopo se o teste mostrar desvio.
  3. Se ainda faltar cobertura, adicionar entrada no
     `keyword_translation_registry.json` com `en_cv_preferred` literal
     (defesa em profundidade), nunca por cima do texto do CV.
- Teste: `tests/test_cv042_reviewer_gate.py`, modelado em
  `tests/test_cv038_reviewer_gate.py` (gera DOCX real + `build_cv_review`):
  `approved_for_delivery=True`, ATS top8 ≥ 6,2/8, zero
  `missing_unexplained`, `LOST: []` entre escopo e cláusulas, e asserção de que
  **cada** uma das 8 cláusulas contém o termo literal.
- Cobrir também as listas da AstraZeneca e da Deel (superconjuntos do item).

**`CV-054` (ex-`CV-045`) — `REPOSICIONAMENTO` em CV PT-BR**

- Defeito: `_apply_defensible_portuguese_ats_keywords()` só materializa chaves
  existentes em `_PORTUGUESE_ATS_CLAUSES`; keyword `REPOSICIONAMENTO` sem
  cláusula depende de edição manual do `cv_content.json` (caso Spark).
- Auditoria feita na preparação (`_PORTUGUESE_ATS_CLAUSES` 75 chaves,
  `_PORTUGUESE_ATS_EXPERIENCE_SCOPE` 43, registry 164 entradas): das cinco
  keywords do caso Spark, **três já resolvem** por chave PT-BR
  (`Executive Presentations`→`apresentacoes executivas`,
  `Team Development`→`desenvolvimento de liderancas`,
  `Operational Governance`→`governanca operacional`) e o registry **já tem**
  entrada para as cinco. O resíduo real é `Data-Driven Strategy`
  (`data-driven strategy`) e `Storytelling` (`storytelling`), sem cláusula e
  sem escopo.
- Correção:
  1. Cláusulas PT-BR curadas apenas para as duas lacunas reais
     (`Data-Driven Strategy`, `Storytelling`), sem dígito, com o termo literal
     e escopo na experiência que sustenta a evidência.
  2. Conferir que as entradas existentes no registry têm
     `pt_br_preferred`/`pt_br_alternatives` que o bullet materializa; corrigir
     só o que estiver divergente.
  3. Regra explícita em `.agents/skills/career-fit-analysis/SKILL.md` §7.5:
     keyword `REPOSICIONAMENTO` precisa de cláusula curada ou vira `GAP`; nunca
     "resolver" com termo solto no bullet.
- **Descartado por decisão:** injeção genérica de variante do registry em
  bullet (ruído editorial e perda de defensabilidade).
- Teste: `tests/test_cv054_reposicionamento_gate.py` (fixture Spark, DOCX real
  + reviewer real): top8 ≥ 6,2/8, zero `missing_unexplained`, e
  `register_keywords.py --cv` resolvendo as keywords **sem** edição manual do
  `cv_content.json`.
- Gate: `tests/test_cv_ats_clauses.py` (baseline 12 no arquivo) +
  `tests/test_review_language.py` + os dois testes novos.

### Onda 4 — `FITMAP-004`: título literal do anúncio

**Estado: concluída em 2026-11-11.**

- Correção em `.agents/skills/career-fit-analysis/SKILL.md` (Passo 8 / 8.1):
  - `cargo` deve reproduzir o título **literal** do anúncio, mesma caixa e
    pontuação da linha de heading do `job_description.md`
    (ex.: `GERENTE PLANEJAMENTO`, não `Gerente de Planejamento`);
  - `role_not_literal_in_job_description` é sinal de correção **obrigatória**
    antes de canonizar, não warning tolerável;
  - citar o guard `ensure_fit_map_matches_job_description()` como razão.
- Teste: validação mecânica do texto da skill (asserção de que a exigência
  aparece no Passo 8/8.1) + `npm run validate:fit-map:quality` sobre uma
  fixture com heading all-caps retornando `warnings=[]` sem `fit-map:finalize`
  extra.
- Gate: `npm run validate:structure` (a skill é `REQUIRED_SKILLS`).

### Onda 5 — `NOTION-007`: governança no fluxo direto (após decisão §4)

**Estado: concluída em 2026-11-11.**

- Correção:
  1. `src/career/services/notion.py`: função canônica
     `resolve_governance_values(application_id)` que monta os `service_*` a
     partir das fontes já existentes (`cv_content.json` → idioma final,
     `cv_review_report.json` → status/blockers/covered/declared gaps,
     receipt de entrega → arquivo final, `applications.stage` → estado final).
  2. Patch mínimo declarado em `scripts/notion_sync.py`:
     - `_local_governance_values()` resolve o diretório por `application_id`
       (SQLite/proveniência) e só cai para `record_id` como legado;
     - `backfill-governance-fields` aceita `Aplicação andamento` no fluxo
       direto (hoje retorna `skipped_status`).
  3. Nada de espelho manual em `.career-state/applications_v2/<record_id>/`.
- Teste: `tests/test_notion_governance_direct_flow.py` — fixture de candidatura
  direta (FIT_MAP sem `service_*`) + linha no SQLite: `--dry-run` de
  `notion:update-record-current` e de `backfill-governance-fields` retornam os
  campos de governança preenchidos (`Status revisão CV`,
  `Keywords cobertas no CV`, `Keywords em gap declarado`,
  `Arquivo final aprovado`, `Idioma CV requerido`, `Idioma final do CV`,
  `Estado final`, `review_blockers`) e `would_update` em vez de
  `skipped_status`.
- Gate: `tests/test_notion_sync.py` + `tests/test_direct_notion_receipt.py` +
  teste novo; `py_compile` dos dois arquivos tocados.

## 6. Sequência, paralelismo e gates

```text
Onda 0 (doc) ── Onda 1 (intake) ── Onda 2 (CV-053) ── Onda 3 (ATS) ── Onda 4 (skill)
                                                  └── Onda 5 (Notion, após §4)
```

- Ondas 1-4 são independentes entre si e podem rodar em paralelo; 0 vem antes
  (evita ambiguidade de ID) e 5 depois da decisão.
- **Proibido** durante a execução: `npm run workflow:reset`, edição de DOCX,
  edição manual de FIT_MAP/registry de candidatura, `git add -A`,
  commit de arquivos fora dos paths do item.
- Toda alteração em `src/` ou `.agents/skills/` passa por
  `npm run maintenance:request` + `maintenance:apply` (dry-run primeiro,
  `--apply` só com paths allowlisted e `git apply --check` limpo).

Gates finais obrigatórios:

```bash
./scripts/python.sh -m pytest tests/test_cv_experience_selection.py \
  tests/test_cv_ats_clauses.py tests/test_cv038_reviewer_gate.py \
  tests/test_cv042_reviewer_gate.py tests/test_cv054_reposicionamento_gate.py \
  tests/test_linkedin_intake_metadata.py tests/test_intake_role_normalization.py \
  tests/test_intake_url_html_cleanup.py tests/test_notion_sync.py \
  tests/test_notion_governance_direct_flow.py -q
./scripts/python.sh -m py_compile src/career/services/intake.py \
  src/career/services/cv_content.py src/career/services/notion.py \
  scripts/notion_sync.py
npm run validate:structure
npm run runtime:verify -- --strict
git diff --check -- <arquivos tocados>
```

## 7. Critérios de saída por ID (copiados do roadmap)

| ID | Critério verificável |
|---|---|
| `IN-002` | Vaga com selo de verificação gera `role` e heading limpos; `notion:create-current --dry-run` passa sem mismatch; existe teste de regressão com o card da Abbott. |
| `INTAKE-002` | `intake:url` em vaga Gupy grava `job_description.md` sem tags HTML; `job_description_heading()` resolve `Cargo: <cargo>`; `FIT_MAP` continua `matches_active_job=true` sem edição manual. |
| `CV-053` | Teste de regressão prova que `_select_experiences()` retorna `trifil_sop` e não `trifil_materiais` para história/alvo `Coordenador de S&OP`; referência corporativa continua casando a empresa inteira. |
| `CV-042` | As oito canônicas resolvem em CV inglês real; ATS top8 ≥ 6,2/8 com zero `missing_unexplained`, sem reescrever o top 8 do draft para fugir do problema. |
| `CV-054` | Vaga nova com `REPOSICIONAMENTO` gera CV com ATS top8 ≥ 5,2/8 sem intervenção manual; `register_keywords.py --cv` resolve ≥ 50% das keywords `REPOSICIONAMENTO` via registry PT-BR; teste cobrindo o caso Spark. |
| `FITMAP-004` | Vaga com heading all-caps produz `validate:fit-map:quality` com `warnings=[]` na primeira canonização, sem `fit-map:finalize` adicional. |
| `NOTION-007` | Candidatura do fluxo direto recebe os campos de governança no `notion:create-current`/`update-record-current` e no backfill, sem semear espelho manual. |
| `MAINT-003` (novo) | Resolução de governança do fluxo direto passa a viver integralmente em `src/`, sem patch de host em `scripts/`. |

## 8. Atualização do roadmap (obrigatória ao encerrar)

- Mover cada ID para `DONE` com data, comando executado e resultado
  quantitativo (score ATS, contagem de testes, arquivo:linha).
- `CV-054` entra com a nota de renumeração e fecha no mesmo ciclo.
- Registrar em `## Registro de planos` o estado final deste plano.
- Registrar em `## Histórico de decisões` a decisão de §4 (A/B/C) e a rejeição
  da injeção genérica de variante em bullet.
- Nenhum item tratado pode sobrar aberto por dessincronização plano↔roadmap.

## 9. Pendências novas descobertas na preparação (entram no roadmap)

| ID proposto | P | Pendência |
|---|---|---|
| `MAINT-003` | P1 | Resolução de governança do fluxo direto vive em `scripts/notion_sync.py`, fora da allowlist; mover para `src/` (ou trazer `notion:create-current` para o CLI) para eliminar patch de host recorrente. |
| `ROADMAP-001` | P2 | IDs duplicados (`CV-033`, `HARNESS-018`, ex-`CV-045`) e linha vazia 170 quebrando a tabela; higiene recorrente do documento. |
| `FITMAP-005` | P2 | Placeholder `[preencher cargo da vaga]` em `scripts/build_fit_map.py:605` induz title-case; alinhar ao título literal exige decisão de allowlist. |

## 10. Riscos e mitigação

| Risco | Mitigação |
|---|---|
| `CV-053` derrubar experiência legítima | Regressão cobre corporativo, multi-cargo (`Head / Diretor`), `projeto entrega certa` e bloco fundamental; baseline 36 testes. |
| Cláusulas ATS novas virarem keyword dump | Uma cláusula por keyword, dedupe por `_keyword_translation_variants`, contrato de bullet 2 sem dígito. |
| Sanitização de HTML mudar fingerprint de vaga antiga | Aplicar só no intake novo; nunca reescrever `job_description.md` existente. |
| Patch em `scripts/` mascarar gate | Só com decisão §4 registrada, `git apply --check`, RED/GREEN e `MAINT-003` aberto. |
| Working tree sujo contaminar QA | Gate restrito aos arquivos tocados; suíte global só como observação, com baseline registrado. |
| "Fechar" item sem artefato real | Cada `DONE` exige comando + número; revisão em DOCX só conta com `review_output.py` real sobre artefato gerado. |


## 11. Registro de execução (2026-11-11)

**Resultado:** os sete itens `P1` estão `DONE` no roadmap, com RED/GREEN por item.

| Item | Evidência | Request / aplicação |
|---|---|---|
| `IN-002` | `tests/test_intake_role_normalization.py` `6 passed`; RED `Vaga verificada` → limpo | `maintenance_5a645241daeb` |
| `INTAKE-002` | `tests/test_intake_url_html_cleanup.py` `4 passed`; `contains tags True → False` | `maintenance_5a645241daeb` |
| `CV-053` | `tests/test_cv_experience_selection.py` `40 passed`; Lefosse = 5 experiências | `maintenance_fa4dd23854cf`, `maintenance_bce827171b20`, `maintenance_bfdeba2c610a` |
| `CV-042` | `tests/test_cv042_reviewer_gate.py` `2 passed`; RED `missing_unexplained=['Financial Planning & Analysis (FP&A)']` | `maintenance_056c0f6a04b3`, `maintenance_43e9a9c787e8` |
| `CV-054` | `tests/test_cv054_reposicionamento_gate.py` `1 passed`; RED `['Data-Driven Strategy', 'Storytelling']` | `maintenance_056c0f6a04b3` |
| `FITMAP-004` | Passo 8/8.1 da skill; `validate:structure` aprovado | `maintenance_90b0434ac243` |
| `NOTION-007` | `tests/test_notion_governance_direct_flow.py` `4 passed`; RED 6 campos vazios → 0 | `maintenance_6131d7c39a66` + patch decl. |

**Desvios declarados em relação ao plano original**

1. `CV-053` foi resolvida **sem** `_split_story_reference()`: a referência de história com
   empresa+cargo já passa por `_experience_matches_target()`, e a regra de termo
   decisivo isolou o cargo irmão. Criar o helper teria sido código sem uso.
2. `CV-042` era menor do que o registrado: as oito cláusulas já existiam. O trabalho
   real foi o termo literal de `FP&A` e também de `Budget Management` (este coberto
   por variante do registry, mas passou a `covered_exact`).
3. `CV-054` precisou de **duas** cláusulas, não cinco: `apresentacoes executivas`,
   `desenvolvimento de liderancas` e `governanca operacional` já materializavam.
4. `NOTION-007`: o estado `final_state` vem do `stage` do SQLite e, quando ausente,
   cai para `cv_delivered`/`cv_approved`; não se força `core_package_sealed` —
   declarar selo antes do receipt Notion seria mentira operacional.
5. O backfill ganhou `--include-in-progress` em vez de remover `Aplicação andamento`
   das exclusões padrão; assim o maintenance path não varre centenas de registros
   por acidente.

**Gates finais:** `108 passed, 1 warning` na bateria alvo; suítes Notion `44 passed`;
`py_compile`; `validate:structure`; `runtime:verify -- --strict` (`blockers=[]`);
`git diff --check` limpo nos arquivos tocados.

**Fronteira de manutenção (fechamento posterior, 2026-11-11):** aprovada
allowlist por arquivo exato para `scripts/notion_sync.py` e
`scripts/review_output.py` (`CANONICAL_FILES`), sem abrir `scripts/` por
prefixo e sem o refactor completo do `notion_sync`. Isso fechou `MAINT-003`
como `DONE`/P2 e permitiu corrigir `CV-039` pelo fluxo
(`maintenance_76af3d460c1b`). `CV-039` saiu de `BACKLOG`; `NOTION-013` ficou
desbloqueado.

**Pendências abertas após execução (todas `P2`):** `FITMAP-005` (placeholder
`[preencher cargo da vaga]` em `scripts/build_fit_map.py`, arquivo ainda fora da
allowlist), `NOTION-013` (flag `include_company_role` invertida, decisão de
produto sobre título em captura precoce), `NOTION-008` e `GUPY-002` (não
afetados).
