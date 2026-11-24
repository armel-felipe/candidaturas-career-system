---
name: processe-a-vaga
description: >
  Use when the user asks to process a job end to end, such as "processe a vaga",
  "faz tudo" or "analisa e registra", after the job has an identified source.
---

# Processe a Vaga — Pacote-base

## Pacote-base

Esta skill fecha somente o pacote-base da candidatura. O resultado esperado é:

1. intake persistido no SQLite;
2. FIT_MAP final, pontuado e validado;
3. para `standard_cv`: CV DOCX gerado/aprovado e entregue no OneDrive;
4. para `gupy_registration`: inscrição/registro Gupy comprovado no Notion;
5. registro do Notion criado ou atualizado.

O fechamento do pacote-base é representado pelo estágio `core_package_sealed`.
O `delivery_profile` é persistido na candidatura; nunca inferir CV obrigatório
somente porque o arquivo não existe. FERAS, carta de apresentação e habilidades
Gupy são pós-processamento e ficam fora do fechamento desta skill.

## Identidade e autoridade

- Resolver a candidatura por `application_id` usando `applications:resolve` e
  `applications:reconcile`/os repositórios SQLite-scoped equivalentes. O
  resolvedor exige um seletor explícito (`--application-id`, `--notion-id`,
  fingerprint ou identidade composta) e nunca consulta o ponteiro global.
- Passar `--application-id` em todas as etapas depois do intake.
- Usar somente `.career-state/applications_v2/<application_id>/` para arquivos de
  compatibilidade da execução.
- Nunca usar `active_job`, `active_intake`, `.career-state/fit_map.json` ou
  `.career-state/workflow_state.json` para escolher a vaga.
- Nunca escrever, limpar ou sincronizar destrutivamente `workflow_state.json`.

## Precedência operacional do runtime

Modo operacional ativo: **bot único direto**. Neste workspace, a decisão vigente
em `AGENTS.md` é:
`vagas_bot_01` executa diretamente na raiz canônica `/workspace/candidaturas`.
Essa decisão prevalece sobre qualquer seção histórica desta skill que descreva
Harness, células ou execução celular. Não iniciar `vagas_bot_02`, não usar
`applications:plan`, `applications:run`, `cell_requests`, manifests ou
heartbeat celular para atender um pedido end-to-end.

Uma rota celular só pode ser considerada em uma implantação separada que tenha
optado explicitamente por `CAREER_RUNTIME_MODE=cellular`. A ausência dessa
variável não é autorização: o CLI bloqueia mutações celulares no perfil direto
antes de criar uma run ou lease.

## Fluxo do pacote-base

### 1. Intake

Usar o comando canônico conforme a origem:

```bash
npm run intake:linkedin-job -- --url "<url>"
npm run intake:paste -- --company "<empresa>" --role "<cargo>" --text-file <arquivo>
npm run agent:evaluate-notion -- <id_unico>
```

Guardar o `application_id` e o fingerprint retornados. Se houver interrupção,
retomar com `npm run intake:resume -- --application-id "<id>"`.

### Rota direta do pacote-base

O pedido end-to-end (`processe a vaga`, `faz tudo`, `analisa e registra`) segue
uma sequência direta, sempre com o mesmo `application_id` e somente com os
arquivos scoped da candidatura:

1. concluir ou retomar o intake com `intake:resume`;
2. finalizar e validar o FIT_MAP com `fit-map:finalize` e
   `validate:fit-map:quality`;
3. executar `context:assert-active`, derivados e a cadeia canônica do CV;
4. aprovar e entregar o DOCX com `cv:deliver`, confirmando o relatório de
   entrega;
5. criar ou atualizar o Notion com o comando scoped correspondente, usando o
   FIT_MAP e a descrição da candidatura, e confirmar o receipt direto;
6. verificar a projeção SQLite e só declarar `core_package_sealed` quando os
   gates de CV, entrega e Notion estiverem presentes.

Não tratar uma run celular histórica como pendência operacional do pacote
direto. Ela pode ser inspecionada para diagnóstico, mas não deve ser retomada,
reparada ou usada para decidir a candidatura ativa. Bloqueios de permissão de
arquivos celulares não são motivo para bloquear a geração direta de CV ou o
registro direto do Notion.

### 2. FIT_MAP

As instruções abaixo valem para uma análise FIT_MAP isolada. Em um pedido
end-to-end, a análise pertence à célula `analyze_fit` da rota de produção
celular acima; não cair para `fit-map:finalize` legado.

Ler as referências obrigatórias, preencher o draft no diretório da candidatura
e executar os gates na ordem:

```bash
npm run validate:fit-map:draft -- --application-id "<id>"
npm run fit-map:finalize -- --application-id "<id>"
npm run validate:fit-map:quality -- --application-id "<id>"
npm run fit-map:summary -- --application-id "<id>"
```

O FIT_MAP final deve estar vinculado ao fingerprint e à revisão atual da
descrição. Não reaproveitar análise histórica sem vínculo explícito.

### 3. CV, revisão e entrega (`standard_cv`)

Executar o pipeline CV com o mesmo `application_id`, registrar keywords sobre o
DOCX final e rodar o reviewer objetivo antes de aprovar:

```bash
npm run cv:build-content -- --application-id "<id>"
npm run cv:validate-content -- --application-id "<id>"
npm run cv:docx
npm run validate:docx
python3 scripts/register_keywords.py --fit-map .career-state/applications_v2/<id>/fit_map.json --cv outputs/<cv>.docx --translation-registry .agents/skills/career-system/references/keyword_translation_registry.json
python3 scripts/review_output.py --kind cv --artifact outputs/<cv>.docx --fit-map .career-state/applications_v2/<id>/fit_map.json --registry .career-state/applications_v2/<id>/derived/keyword_ats_registry.json --report outputs/_tmp/output_review_report.json
npm run cv:deliver -- --application-id "<application_id>" --artifact outputs/<cv>.docx
```

Não considerar o pacote fechado sem `approved_for_delivery=true` e entrega
confirmada pelo relatório do OneDrive.

Para `gupy_registration`, não executar esta etapa por padrão. O registro da
inscrição no Notion é a evidência de entrega; somente gerar CV/OneDrive se o
pedido do usuário criar essa necessidade.

### 4. Notion

Depois dos gates do CV e da entrega, criar ou atualizar o registro pelo
`application_id`, usando o job description persistido e sem selecionar outra
candidatura por ponteiro global.

## Pós-processamento

Depois de `core_package_sealed`, usar o serviço SQLite-scoped de pós-processamento:

- `create_post_artifact(application_id, "feras")`;
- `create_post_artifact(application_id, "gupy_skills")`;
- `create_post_artifact(application_id, "cover_letter")`;
- `list_post_artifacts(application_id)`;
- `read_post_artifact(application_id, artifact_id)`;
- `revise_positioning(application_id, changes)`.

Cada saída fica ligada à revisão do FIT_MAP e, quando aplicável, à revisão de
posicionamento. Uma revisão nova preserva os artefatos antigos e não reabre nem
limpa os gates do pacote-base.

## Critério de conclusão

Só declarar a skill concluída quando houver evidência do contrato correspondente
ao `delivery_profile`, atualização Notion e estágio `core_package_sealed`.
Saídas de pós-processamento são tarefas reentrantes e devem ser revisadas por
`output-reviewer` antes de serem entregues.
