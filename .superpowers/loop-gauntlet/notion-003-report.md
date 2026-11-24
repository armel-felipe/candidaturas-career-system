# NOTION-003 — loop gauntlet

Data: 2026-09-09  
Runtime alvo: `vagas_bot_01`, modo direto não-celular

## Diagnóstico

O estágio canônico dependia de um registro válido em `notion_records` +
`notion_syncs`. O bridge celular era o único caminho que gravava essas linhas,
mas o workspace ativo proíbe o bridge e opera diretamente. O script direto
fazia o POST/PATCH no Notion e retornava, sem publicar evidência local. Assim,
uma página real podia continuar em `notion_pending`.

## Correção

- `src/career/services/notion_persistence.py` grava receipt JSON dentro da
  candidatura e faz upsert transacional em `notion_records`/`notion_syncs`.
- O receipt exige `application_id`, página, URL, revisão/fingerprint/hash do
  FIT_MAP e, quando aplicável, CV aprovado com hash, revisão e run.
- O ID do sync é determinístico por candidatura, ação, página, revisão e
  artefato; repetição retorna `already_persisted` sem duplicar linhas.
- `create-from-fit-map`, `update-from-fit-map` e
  `update-from-fit-map-record` exigem `--application-id` em escrita real e
  persistem somente depois da resposta remota confirmada.
- Updates preservam a URL obtida na leitura anterior quando o PATCH não a
  devolve.
- O plano de retomada e as regras do agente passaram a emitir paths scoped.

## Rodadas

1. **RED:** os três testes de receipt falharam pela ausência do módulo/serviço.
2. **GREEN:** persistência de create, repetição idempotente e rejeição de
   identidade incompleta passaram.
3. **Integração:** guard de escopo, extração de ID/URL e CLI passaram.
4. **Revisão independente do diff:** identificadas e corrigidas duas bordas:
   fingerprint não explícito no receipt e URL ausente no retorno de PATCH.
5. **Regressão focada:** `34 passed` em Notion, receipt, projeção e
   reconciliação; compilação Python e `git diff --check` passaram.
6. **Smoke do bot01:** no container `hermes-vagas-bot-01`, imports e
   compilação passaram. O dry-run de create encontrou a duplicata existente;
   o dry-run de update encontrou `Etapa Funil=Aplicação Feita`. Ambos foram
   bloqueios esperados do guard, sem chamada de escrita.
7. **Gates do projeto:** `npm run validate:structure` e
   `npm run runtime:verify -- --strict` passaram com `blockers: []`.

## Limites honestos

Não foi feita uma escrita remota de canário nesta rodada: o registro usado para
diagnóstico está em etapa terminal (`Aplicação Feita`) e a duplicata não pode
ser alterada sem decisão explícita. Não foi inserida linha manual no SQLite e
nenhum receipt foi fabricado. A prova de escrita foi feita em banco temporário
com projeção até `core_package_sealed`; a prova no bot01 cobriu carregamento,
escopo e bloqueios de governança.

A execução literal de `pytest -q` na raiz foi descartada como evidência porque
coleta cópias históricas, testes do Hermes e temporários. A suíte oficial
`tests/` possui uma falha preexistente de paridade do `vagas_bot_02`, já
`SUPERSEDED` pela decisão de bot único; ela não envolve NOTION-003.
