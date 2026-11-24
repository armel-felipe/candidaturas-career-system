# CV-028 — loop gauntlet

Data: 2026-09-10  
Runtime alvo: `hermes-vagas-bot-01` / `vagas_bot_01`, modo direto não-celular  
Candidatura de reprodução: `local_20260910T102154_815699_wtw_c0156913` (WTW)

## Diagnóstico

O problema era real e estava no contrato de fonte do CV, não na permissão da
rota celular. O gerador mantinha duas projeções de experiências: o renderer
usava `experiences[].bullets` como objetos `{"text": ...}`, enquanto o alias
`experiencias[].bullets` usava strings. A construção das duas listas ficava
duplicada dentro de `_build_cv_payload`. Uma correção ATS manual podia alterar
somente uma projeção e deixar o DOCX revisado, mas fazer `cv:approve` falhar no
gate da fonte canônica.

O erro aparecia como bullet vazio porque o validador de concise-mode tratava
uma string como se não houvesse o campo `text`. Isso ocultava a causa real do
drift de schema.

## Correção

- `materialize_experience_aliases()` passou a materializar os dois aliases a
  partir da mesma lista de textos, preservando a forma auditada dos objetos em
  `experiences[]` e strings em `experiencias[]`.
- `validate_experience_alias_contract()` passou a exigir, antes do restante do
  contrato, arrays presentes, IDs alinhados, contagem igual, objetos com
  `text` não vazio em `experiences[]`, strings não vazias em `experiencias[]` e
  texto idêntico entre os aliases.
- `_validate_cv_content_contract()` chama esse gate antes da validação de
  bullet 2, produzindo erro acionável `cv_experience_alias[...]`.
- Nenhum bypass de reviewer, provenance, `cv:approve` ou `cv:deliver` foi usado.

## RED/GREEN

1. **RED:** os quatro testes novos falharam por ausência de
   `materialize_experience_aliases()` e `validate_experience_alias_contract()`.
2. **GREEN:** os quatro testes passaram após a implementação.
3. **Regressão CV:** a suíte focada de CV, seleção, idioma/reparo, renderer,
   pipeline celular, posicionamento, delivery e contrato passou com `95 passed`.
4. **Suíte oficial:** `970 passed, 2 failed, 1 warning`. As duas falhas são
   expectativas antigas de paridade do `vagas_bot_02` (`max_turns=150`),
   incompatíveis com a decisão vigente de bot único direto e com
   `RUNTIME-030`/`RUNTIME-031`; não exercitam o código do CV-028. Não alterei
   esses testes nem reativei o bot02 para mascarar o resultado.

## QA do artefato e do bot01

- `npm run validate:structure` — passou.
- `npm run runtime:verify -- --strict` — passou com `blockers=[]`.
- `compileall` dos arquivos alterados — passou.
- `git diff --check` — passou.
- Dentro do `hermes-vagas-bot-01` como UID 10000, os dois símbolos novos foram
  importados pelo launcher canônico.
- `cv:validate-content -- --application-id
  local_20260910T102154_815699_wtw_c0156913` — passou em cinco rodadas.
- `cv:approve` da WTW — `approved_for_delivery=true`, ATS `6,8/8`, zero
  blockers e zero `missing_unexplained`.
- `validate:docx` — passou.
- `register_keywords.py --cv` — registry scoped atualizado.
- `review_output.py` — aprovado, 12/12 blockers, ATS `6,8/8`, zero blockers.

## Loop gauntlet

Cinco rodadas consecutivas combinaram o teste focado e a validação scoped da
WTW:

```text
round 1: 4 passed; cv validate status=ok
round 2: 4 passed; cv validate status=ok
round 3: 4 passed; cv validate status=ok
round 4: 4 passed; cv validate status=ok
round 5: 4 passed; cv validate status=ok
```

Antes e depois do loop havia exatamente uma `application_run` celular para a
WTW (`run_ea90652f...`); nenhuma nova run celular foi criada. O bot01 continuou
no caminho direto.

## Estado final

`CV-028` está aprovado para `DONE`: a fonte scoped agora é materializada de
forma centralizada, drift de alias falha cedo e o caso real da WTW passa todos
os gates de CV. A falha residual da suíte global pertence à paridade histórica
do bot02 e permanece fora deste item.
