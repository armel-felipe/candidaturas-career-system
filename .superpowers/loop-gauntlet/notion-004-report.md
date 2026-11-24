# NOTION-004 — loop gauntlet

Data: 2026-09-10  
Runtime alvo: `vagas_bot_01`, modo direto não-celular  
Candidatura de reprodução: `notion_641` / registro Notion `641`

## Diagnóstico

O bloqueio era real. O comando usado pelo fluxo era equivalente a:

```text
npm run notion:update-record-current:compact -- 641 --application-id notion_641 --dry-run
```

Antes da correção, o parser aceitava `--application-id` somente para exigir
escopo de receipt em escrita real. Os argumentos `--fit-map` e
`--job-description` continuavam com os defaults globais; por isso o script
carregava `.career-state/fit_map.json`, que apontava para a vaga 578, enquanto a
fonte de `notion_641` era Shopee. O mismatch foi reproduzido no container do
bot01 e o bloqueio sem `--allow-mismatch` foi confirmado como correto.

O `intake:resume` já emitia um comando com paths scoped, mas isso não protegia
rotas diretas, comandos antigos ou ações montadas sem esses argumentos. A
correção precisava estar no boundary do `notion_sync.py`, e não depender de
cada chamador lembrar de repetir os paths.

## Correção

Foi adicionada `resolve_scoped_notion_inputs()` em
`scripts/notion_sync.py`. Quando há `--application-id`, ela:

- substitui o default global pelo FIT_MAP e job description da pasta da
  candidatura;
- aceita paths explícitos somente quando pertencem exatamente à mesma pasta
  scoped;
- rejeita FIT_MAP ou descrição de outra candidatura antes de carregar a
  configuração do Notion;
- exige que os dois artefatos scoped existam;
- é aplicada aos comandos `create-from-fit-map`, `update-from-fit-map` e
  `update-from-fit-map-record`.

Nenhum `--allow-mismatch` foi usado.

## Rodadas

1. **Reprodução:** o comando do bot01 falhou com mismatch entre o FIT_MAP
   global da vaga 578 e a descrição scoped da Shopee 641.
2. **RED:** foram adicionados testes para resolver defaults pelo
   `application_id` e rejeitar FIT_MAP absoluto de outra scope; ambos falharam
   por ausência do resolver.
3. **GREEN:** o resolver foi implementado; os dois testes passaram (`2 passed`).
4. **Smoke de integração:** o mesmo comando no `hermes-vagas-bot-01` passou em
   dry-run, resolveu o registro `641`, página
   `3d60003f-9481-805f-86f1-c1c52f4f9d37`, descrição
   `/workspace/candidaturas/.career-state/applications_v2/notion_641/job_description.md`,
   e preparou 35 blocos para atualização.
5. **Segundo bloqueio encontrado na escrita real:** a API do Notion respondeu,
   mas a persistência do receipt falhou porque o wrapper `scripts/python.sh`
   não expunha `src/` no `PYTHONPATH`; o lazy import de `career.paths` só era
   alcançado depois da escrita remota. Foi adicionado fallback para o `src/`
   local, com teste RED/GREEN.
6. **Escrita real idempotente:** a repetição autorizada atualizou o registro,
   detectou os blocos já presentes (`analysis_already_present=true`), não os
   duplicou e persistiu o receipt
   `direct_update_record-11d69e058767ce94.json`. A candidatura `notion_641`
   passou a `core_package_sealed` no SQLite.
7. **Regressão focada:** `53 passed, 1 warning` em Notion, receipts diretos,
   ações aprovadas, delivery, reconciliação e intake scoped.
8. **Gates:** `py_compile scripts/notion_sync.py`,
   `npm run validate:structure`, `npm run runtime:verify -- --strict` com
   `blockers=[]` e `git diff --check` passaram.

## QA e resultado da escrita

O dry-run confirmou a fonte scoped correta antes da escrita. A escrita real foi
autorizada pelo usuário, concluída no registro 641 e recebeu URL remota e
receipt local verificável. A segunda execução foi idempotente: preservou os
blocos existentes e não criou duplicação. Não foi usado `--allow-mismatch` nem
foi fabricada evidência.
