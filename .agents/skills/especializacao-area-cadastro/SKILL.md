---
name: especializacao-area-cadastro
description: >
  Catálogo estável de Área, Especialização e Nível Hierárquico por experiência de
  CV para preenchimento de formulários de candidatura (Pandapé/InfoJobs, Gupy,
  portais equivalentes). Use sempre que o usuário pedir para preencher ou conferir
  esses campos, perguntar "qual área/especialização usar nessa experiência",
  reclamar que o formulário pede área e especialização, ou quando um CV novo trouxer
  experiência que ainda não está no catálogo. Só pode rodar depois que o CV da
  candidatura existe; nunca antes do FIT_MAP/CV.
---

# Especialização / Área — Catálogo de Cadastro

## Governança

Manutenção canônica: `.agents/skills/especializacao-area-cadastro/SKILL.md`.
Script operacional: `scripts/area_especializacao_catalog.py`.
Dados versionados:
- `references/taxonomia_pandape.json` (+ `.md`) — opções do formulário, extraídas do portal.
- `references/experiencias_area_especializacao.json` (+ `.md`) — catálogo por experiência.

Nunca criar pasta paralela de skill fora de `.agents/skills/`.

## Escopo

Esta skill mantém **um catálogo durável** que responde, para cada experiência que
já apareceu em um CV, qual `Área`, qual `Especialização` e qual `Nível Hierárquico`
devem ser usados em formulários de candidatura.

Ela faz:
- resolve os campos para as experiências do `cv_content.json` de uma candidatura;
- adiciona experiências novas ao catálogo, sempre depois que elas entram em um CV;
- valida que área/especialização/nível existem na taxonomia e que a especialização
  pertence à área escolhida;
- devolve a tabela pronta para preencher o formulário, na ordem do CV.

Ela não faz:
- não gera CV, FIT_MAP, carta ou FERAS;
- não preenche nem envia formulário externo automaticamente;
- não escolhe experiência para o CV (isso é `cv-generator`);
- não altera valores já catalogados para "combinar melhor" com uma vaga.

## Pré-requisito duro: CV já criado

Esta skill **só roda depois do CV existir**. O gate é verificado pelo script:

1. `.career-state/applications_v2/<application_id>/cv_content.json` existe;
2. o `job_fingerprint` do `cv_content` corresponde à descrição ativa da candidatura;
3. o DOCX informado em `output_name` existe em `outputs/`.

Se qualquer item falhar, o comando retorna erro objetivo (`cv_content_missing`,
`cv_content_stale_for_active_job`, `cv_docx_missing`) e a skill **não deve** ser
apresentada como executada. A ação correta é concluir o CV com `cv-generator`
(`cv:build-content` → `cv:docx`) e voltar.

`--allow-missing-docx` existe apenas para diagnóstico; não usar como caminho normal.

## Comandos

```bash
# Resolver os campos para as experiências do CV da candidatura
npm run areaesp:resolve -- --application-id "<id>"
npm run areaesp:resolve -- --application-id "<id>" --format json
npm run areaesp:resolve -- --application-id "<id>" --fail-on-missing

# Adicionar experiência nova (precisa existir no CV da candidatura)
npm run areaesp:add -- --application-id "<id>" --experience-id "<experience_id>" \
  --area "<Área>" --especializacao "<Especialização>" --nivel "<Nível>" \
  --notes "<motivo/observação>"

# Manutenção
npm run areaesp:list
npm run areaesp:validate
npm run areaesp:render
```

Equivalente direto: `python3 scripts/area_especializacao_catalog.py <comando>`.

## Workflow operacional

1. Confirmar o `application_id` da candidatura (nunca usar ponteiro global).
2. Executar `npm run areaesp:resolve -- --application-id "<id>"`.
   - Se retornar erro de pré-requisito, bloquear e indicar que o CV precisa existir.
3. Ler a tabela na ordem do CV. Linhas `catalogada` estão prontas para uso.
4. Para cada linha `FALTA`:
   - escolher `Área` e `Especialização` com a tabela de decisão abaixo;
   - escolher `Nível` pela regra de senioridade;
   - registrar com `npm run areaesp:add -- ...`;
   - reexecutar `resolve` e confirmar `status=complete`.
5. Executar `npm run areaesp:validate` ao final de qualquer inclusão.
6. Entregar ao usuário a tabela final com `#`, cargo, empresa, período, área,
   especialização e nível, explicando as decisões ambíguas.

Nunca inventar valor fora da taxonomia: o script rejeita com
`area_not_in_taxonomy`, `especializacao_not_in_area` ou `nivel_not_in_taxonomy`.

## Estabilidade do catálogo

Regra central: **a mesma experiência sempre recebe os mesmos valores**.

- A chave é o `experience_id` canônico do `cv_content` (ex.: `trifil_sop`).
- Se o `experience_id` não existir, o script tenta alias por `company + role`.
- Entrada existente não é alterada por causa da vaga do dia.
- `--update` só é permitido para corrigir **erro comprovado** (valor inválido,
  especialização de outra área, nível errado). O motivo vai em `--notes` e o
  histórico de decisão fica no markdown gerado.
- Nunca renumerar, reordenar ou apagar entradas para "limpar" o catálogo.
- Alternativas contextuais ficam em `alternatives` na entrada, com o campo `when`.
  Elas documentam a nuance, mas **não** substituem o valor canônico.

## Tabela de decisão — Área / Especialização

| Tipo de operação da experiência | Área | Especialização |
|---|---|---|
| Planejamento e controle da produção, MRP, capacidade, custo industrial | Industrial, Produção, Fábrica | PCP |
| Chão de fábrica, supervisão de produção, manufatura | Industrial, Produção, Fábrica | Produção |
| Malha logística, frota, nível de serviço, operação de entrega | Logística | Logística |
| Expedição, recebimento, picking, packing, armazém | Logística | Distribuição, Recebimento e Expedição |
| Estoque, inventário, acurácia, armazenagem | Logística | Estoque, Armazenagem, Depósito |
| Compras, fornecedores, negociação, sourcing | Compras | Compras |
| Planejamento de materiais, giro, política de estoque | Compras | Materiais |
| Suprimentos, cadeia de abastecimento | Compras | Suprimentos |
| Qualidade, ISO 9001, não conformidade, inspeção | Qualidade | Qualidade |
| Suporte ao cliente, SAC, contact center, CX operacional | Telemarketing | SAC |
| Retaguarda operacional, processos internos de atendimento | Telemarketing | Backoffice |
| Planejamento comercial, SDR, vendas inbound | Comercial, Vendas | Venda Interna |
| Inteligência comercial, pesquisa e análise de mercado | Marketing | Inteligência de Mercado / Estratégia |
| Engenharia de processo, industrialização, projetos de engenharia | Engenharia | Engenharia Industrial, Produção |
| Administração geral sem função dominante clara | Administração | Administração Geral |

Regras de desempate:
- a área deve descrever a **operação real da experiência**, não o cargo-alvo do CV;
- quando a experiência cobre duas frentes, escolher a que sustenta a narrativa do CV
  e registrar a outra em `alternatives`;
- não usar área de um setor que a experiência não teve (ex.: Saúde para operação
  farmacêutica de produção, se o escopo era industrial e não clínico).

## Regra de Nível Hierárquico

| Cargo na experiência | Nível |
|---|---|
| Diretor, Head, VP, C-level | Diretor |
| Gerente, Gerente Sênior | Gerente |
| Coordenador, Coordenador Sênior | Coordenador |
| Supervisor | Supervisor |
| Especialista | Especialista |
| Analista | Analista |
| Operador, Auxiliar, Assistente | Operacional ou Auxiliar, conforme o cargo |

`Head` é nível de direção quando há reporte a C-level e gestão de gerentes. Se a
narrativa do CV precisar mostrar progressão para Diretor, registrar a alternativa
`Gerente` em `alternatives` em vez de mudar o valor canônico.

## Como adicionar experiência nova

1. A experiência precisa existir no `cv_content` da candidatura informada.
2. Executar `add` com o `experience_id` exato do `cv_content`.
3. O script preenche empresa, cargo e período a partir do CV; não digitar à mão.
4. Se o script retornar `experience_not_in_cv`, a experiência não pertence àquele CV:
   corrigir o CV ou o `experience_id`, nunca forçar a entrada.
5. Se retornar `entry_exists`, a experiência já está catalogada: reutilizar o valor.
6. Após incluir, rodar `validate` e `render`.

## Atualização da taxonomia

A taxonomia foi extraída do formulário Pandapé/InfoJobs (Reset Oficial). Se o portal
mudar as listas:

1. abrir a página de candidatura tokenizada com Playwright headless;
2. ler os `<select>` de `IdCategory1` (Área), `IdCategory2` (Especialização) e
   `IdManagerialLevel` (Nível);
3. para cada Área, disparar `change` e aguardar o recarregamento do `IdCategory2`;
4. deduplicar e regravar `references/taxonomia_pandape.json`;
5. executar `npm run areaesp:render` e `npm run areaesp:validate`.

Regras de segurança desse procedimento:
- nunca submeter o formulário nem clicar em enviar;
- nunca preencher dados pessoais do candidato;
- não confundir a sessão do usuário com a sessão de extração;
- a extração é read-only sobre a taxonomia.

## Output esperado

Tabela na ordem do CV, com status por linha:

```text
| # | Cargo | Empresa | Período | Área | Especialização | Nível | Status |
```

Ao final: `status=complete catalogadas=N/N` ou a lista de `experience_id` faltantes.
Se houve inclusão, informar explicitamente quais experiências foram adicionadas e
por quê. Se houve bloqueio, informar o erro objetivo retornado pelo script.

## Bloqueios conhecidos

- `cv_content_missing` / `cv_docx_missing`: CV ainda não criado; voltar ao `cv-generator`.
- `cv_content_stale_for_active_job`: o CV é de outra revisão da vaga; regenerar.
- `area_not_in_taxonomy` / `especializacao_not_in_area` / `nivel_not_in_taxonomy`:
  valor não existe no formulário; escolher um valor da taxonomia.
- Especialização vazia no formulário até escolher a Área: é comportamento esperado
  do portal, não erro da skill.

## Validação operacional da execução

| Etapa | Evidência |
|---|---|
| Pré-requisito de CV verificado | `resolve` sem erro de `cv_content_missing`/`cv_docx_missing` |
| Catálogo resolvido | tabela com `catalogadas=N/N` |
| Experiências novas registradas | comandos `areaesp:add` executados |
| Catálogo validado | `npm run areaesp:validate` com `status=ok` e zero `problems` |
| Markdown regenerado | `npm run areaesp:render` executado |
