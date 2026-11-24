# CV-027 — loop gauntlet

Data: 2026-09-09  
Runtime alvo: `vagas_bot_01`, modo direto não-celular  
Candidatura: `local_20260909T212224_991888_tcc_global_aca3cec9`

## Diagnóstico

O problema era real e afetava a continuidade, não apenas a aparência do
artefato. O DOCX histórico da TCC Global estava aprovado e entregue, mas a
fonte scoped `cv_content.json` não passava o contrato `concise`: a terceira
experiência tinha bullet 2 vazio e havia mistura de strings/dicionários no
formato dos bullets. Em uma regeneração ou retomada, o pipeline poderia falhar
ou produzir um CV diferente do artefato aprovado.

Também havia deriva de idioma: o SQLite registrava `applications.cv_language=pt`,
enquanto o FIT_MAP/job description, o conteúdo e o nome do DOCX indicavam
inglês (`..._en.docx`). O sistema ainda não impedia aprovação de um DOCX
quando a fonte scoped estava inválida.

## Correção

- `application_context.persist_intake` passa a persistir o idioma detectado no
  intake, em vez de fixar `pt`.
- `ApplicationRepository.set_cv_language` normaliza e atualiza a decisão de
  idioma da candidatura.
- `cv_content.build_current_cv_content` sincroniza o idioma da aplicação com o
  conteúdo materializado.
- `validate_application_language_contract` valida alinhamento entre aplicação,
  conteúdo e sufixo do artefato (`en`/`_en.docx` ou PT-BR sem `_en`).
- `cv:approve` valida o `cv_content.json` scoped antes de executar reviewer,
  impedindo aprovação de fonte inválida.
- A materialização inglesa ganhou cláusulas ATS controladas para Key Account
  Management, Campaign Management, Client Relationship Management,
  Cross-functional Collaboration e ROI Analysis, respeitando a experiência
  sustentada pelo FIT_MAP e a separação entre bullets 2 e 3.

## Rodadas

1. **RED:** `cv:validate-content` reproduziu o bullet 2 vazio; os testes
   iniciais também falharam pela ausência de sincronização de idioma e pela
   ausência da validação de contrato.
2. **GREEN estrutural:** a fonte scoped foi regenerada e passou
   `cv:validate-content`; SQLite/content/output ficaram alinhados em `en`.
3. **RED ATS:** a primeira regeneração do DOCX caiu para ATS top8 `3,6/8`,
   com quatro keywords top8 `missing_unexplained`, revelando que a correção
   estrutural havia perdido frases defensáveis do CV histórico.
4. **GREEN ATS:** teste RED/GREEN para as cinco frases; novo `cv_content` e
   DOCX materializaram a cobertura sem inserir métricas no bullet 2.
5. **Gates de artefato:** `validate:docx` passou; registro de keywords e
   `review_output.py` passaram com ATS top8 `7,8/8`, `covered_exact=7`,
   `covered_similar=1`, zero blockers, zero warnings e zero
   `missing_unexplained`.
6. **Aprovação e entrega:** `cv:approve` passou pelo novo gate de fonte;
   `cv:deliver` confirmou OneDrive com `status=delivered` em
   `onedrive:01_armel/Curriculos/personalizados/felipe_armel_cv_client_director_brazil_tcc_global_en.docx`.
7. **Smoke de continuidade no bot01:** `context:assert-active`,
   `cv:validate-content` e `intake:resume` passaram; `intake:resume` retornou
   `canonical_ready=true`, `next_required_step=complete` e registry sem
   keywords ausentes.
8. **Regressão focada:** `70 passed, 1 warning` em CV, idioma, persistência,
   intake, escopo SQLite e identity firewall. `validate:structure`,
   `runtime:verify -- --strict` (`blockers: []`) e `git diff --check` passaram.

## Estado final observado

- `applications.cv_language`: `en`
- `cv_content.metadata.language`: `en`
- `cv_content.output_name`: `felipe_armel_cv_client_director_brazil_tcc_global_en.docx`
- experiências: `4`; cada uma com três bullets contratuais
- estágio canônico: `notion_pending`, com a próxima ação limitada à
  sincronização Notion; isso não bloqueia o CV corrigido nem a retomada de
  produção dos demais artefatos
- receipt de entrega: `delivered`, artefato `artv_57ba41447b5a4d8f95e6d21e9a8e5c80`

## Limite honesto

A vaga continua `notion_pending` porque a sincronização da página Notion é
uma etapa independente. O CV-027 trata a fonte, idioma, aprovação, entrega e
continuidade do CV; não fabrica receipt Notion nem altera essa etapa externa.
