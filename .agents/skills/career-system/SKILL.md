---
name: career-system
description: >
  Orquestra o sistema local de carreira executiva de Felipe Armel no OpenCode/VS Code. Use sempre que o usuário pedir
  análise de vaga, CV, currículo, FERAS, pitch, carta de apresentação, Gupy, habilidades, resumo ATS, mensagem de
  networking, extração de vaga do LinkedIn, revisão de documentos, comparação de competências, pesquisa de cargos
  aderentes ou migração/manutenção deste projeto de carreira. Esta skill define a memória, os gatilhos, o FIT_MAP local,
  as regras globais, validações obrigatórias e a equivalência local das skills operacionais do projeto.
---

# Career System

## Override operacional atual: `vagas_bot_01` direto

No deployment ativo desta máquina, somente o `vagas_bot_01` está conectado ao
workspace e ele opera diretamente na raiz `/workspace/candidaturas` com
permissão de escrita. Para esse bot, não acionar `HarnessSupervisor`, hooks ou
plugins de Harness, runners celulares, `applications:run --run-agent`,
`cell_requests`, manifests/allowlists celulares, heartbeat celular ou
roteamento por `application_id`. Executar a rotina solicitada diretamente com
as skills e scripts locais e usar os diretórios normais do projeto. O perfil
`vagas_bot_02` está desconectado e não é um alvo operacional. As regras abaixo
sobre celular permanecem apenas como referência histórica/compatibilidade e
não substituem este override enquanto o deployment direto estiver ativo.

## Governança da Skill

Manutenção canônica desta skill: `.agents/skills/career-system/SKILL.md`.

Qualquer ajuste nesta skill deve ser feito no caminho canônico em `.agents/skills/career-system/SKILL.md`.

Guia de manutenção da biblioteca de skills: `references/skill-library-maintenance.md`. Consulte este guia ao receber pedidos de revisão/atualização da skill library — ele define o checklist de auditoria, a ordem de preferência e os pitfalls a evitar.

Skill Hermes correspondente: `skill-library-maintenance` (categoria `software-development`). Carregue esta skill com `skill_view(name='skill-library-maintenance')` quando o usuário pedir revisão da biblioteca de skills — ela contém o workflow completo de auditoria, os sinais que exigem ação e os anti-patterns já rejeitados pelo usuário.

Use esta skill como camada orquestradora antes de qualquer rotina de candidatura. Ela define o fluxo operacional local do projeto no OpenCode.

## Runtime Local

- Workspace raiz: resolver pelo diretório atual do projeto.
- Memória compartilhada: `.agents/skills/career-system/references/`.
- Estado operacional: candidatura explícita em `control-plane/career.db`; `.career-state/fit_map.json` é somente espelho de compatibilidade e nunca seleciona uma execução.
- Saídas finais: `outputs/`.
- Scripts locais: `scripts/`.
- Registro técnico local de keywords ATS: `.career-state/derived/keyword_ats_registry.json`.
- Dicionário canônico de equivalentes PT-BR para keywords ATS: `.agents/skills/career-system/references/keyword_translation_registry.json`.
- Memória derivada a partir do histórico de candidaturas para priorizar traduções PT-BR: `.career-state/derived/keyword_translation_candidates.json`.
- Integração Notion: `scripts/notion_sync.py`.
- Caminhos do runtime devem ser resolvidos a partir da raiz local do workspace.

## Skills Disponíveis

## Contrato de pacote-base e pós-processamento

O pipeline `processe-a-vaga` fecha somente o pacote-base conforme o
`delivery_profile` da candidatura no SQLite. `standard_cv` exige intake, FIT_MAP,
CV aprovado, OneDrive e Notion. `gupy_registration` exige intake, FIT_MAP e
registro/inscrição Gupy comprovada no Notion; não exige CV nem OneDrive quando
eles não foram pedidos. O estágio `core_package_sealed` é derivado dos receipts
SQLite do contrato aplicável.

FERAS, carta e habilidades Gupy são saídas pós-processamento. Elas podem ser
criadas ou revisadas depois por `application_id`, sem novo intake e sem limpar
gates anteriores, usando:

```text
create_post_artifact(application_id, kind)
list_post_artifacts(application_id, kind=None)
read_post_artifact(application_id, artifact_id)
revise_positioning(application_id, changes)
```

Esses serviços leem somente revisões SQLite da candidatura resolvida. Arquivos
JSON globais e ponteiros `active_job`/`active_intake` são observação ou
compatibilidade, nunca autoridade para pós-processamento.

Antes de executar uma tarefa que aciona uma skill, leia o `SKILL.md` correspondente na pasta `.agents/skills/`.

A tabela completa de gatilho → skill do projeto está em `references/routing-table.md`. Consulte-a quando o usuário pedir uma tarefa de candidatura e você precisar determinar qual skill do projeto carregar.

Ler a skill é pré-requisito, não conclusão. A execução só conta como concluída quando o workflow operacional definido pela skill tiver sido realmente cumprido, com artefatos persistidos e validações executadas.

**Nota de manutenção:** a tabela de roteamento vive exclusivamente em `references/routing-table.md`. Não duplicar o conteúdo inline aqui — toda adição de skill deve ir apenas na referência.

### Fluxo padrão

1. `career-fit-analysis` gera e canoniza o draft dentro de `.career-state/applications_v2/<application_id>/`, com `--application-id "<application_id>"` em cada comando; qualquer FIT_MAP global é somente espelho posterior.
2. `cv-generator`, `feras-pitch`, `apresentacao-gupy`, `cover-letter` e `habilidades-chave` consomem o FIT_MAP da candidatura identificada por `application_id`.
3. `output-reviewer` roda obrigatoriamente após toda skill de produção antes de entregar.
4. `networking-message` sempre pergunta o perfil do destinatário antes de gerar mensagem.
5. `linkedin-job-extractor` salva a descrição completa de vagas ou postagens de vaga do LinkedIn antes de acionar análise, CV ou Notion.

Regra de roteamento para URLs do LinkedIn:

- pedidos como `avalie a vaga em <URL>`, `analise a vaga em <URL>`, `gera CV para <URL>` ou equivalentes devem detectar URLs `linkedin.com/jobs/view/`, `linkedin.com/jobs/`, `linkedin.com/job/`, `linkedin.com/feed/update/`, `linkedin.com/posts/` e `linkedin.com/pulse/`
- se a URL for de vaga ou postagem de vaga do LinkedIn, executar `linkedin-job-extractor` antes de qualquer análise, FIT_MAP, CV, carta, FERAS, habilidades ou Notion
- nunca usar `browser_navigate`, navegador genérico do agente, `web_search` ou busca web para abrir/analisar LinkedIn; usar apenas `npm run linkedin:extract:authenticated -- --url "<url>"` para vagas ou `npm run linkedin:post:extract:authenticated -- --url "<url>" --company "<empresa>" --role "<cargo>"` para postagens
- se o comando autenticado falhar por sessão expirada, bloquear e autenticar com `npm run linkedin:auth` conforme `LINKEDIN_AUTH_RUNBOOK.md`; não cair para navegador/web search
- após extração e persistência da descrição, continuar com a skill final pedida; para avaliação/análise de vaga, continuar com `career-fit-analysis`
- não analisar a URL do LinkedIn diretamente e não reutilizar FIT_MAP antigo para a nova URL

Regra de roteamento para vagas salvas do LinkedIn/Rastreador de vagas:

- pedidos para listar vagas salvas, consultar "minhas vagas", abrir saved jobs, usar o Rastreador de vagas ou escolher uma vaga salva para análise devem acionar `linkedin-saved-jobs`
- `linkedin-saved-jobs` é apenas um seletor de URL: lista título, empresa, localização e URL canônica da vaga salva
- para listar, executar `npm run linkedin:saved-jobs:extract`, que abre `https://www.linkedin.com/jobs-tracker/`, usa a sessão Playwright persistida, lê a aba `Salvas` e grava `inbox/linkedin_saved_jobs.json`
- não ler `inbox/linkedin_saved_jobs.json` antigo como substituto da extração, salvo pedido explícito para consultar a última extração salva
- depois que o usuário escolher uma vaga da lista, usar `npm run intake:linkedin-job -- --url "<url-da-vaga-escolhida>"` e seguir `next_required_step`
- não usar `npm run linkedin:extract:authenticated` como caminho final quando o objetivo for análise/FIT_MAP de vaga escolhida no Rastreador de vagas; usar o wrapper de intake

Preferências operacionais para reduzir custo de execução sem relaxar os gates:

- toda vaga específica deve entrar por `intake:*` antes da análise: `intake:notion-record`, `intake:paste`, `intake:linkedin-job`, `intake:linkedin-post` ou `intake:url`
- para `Avalie vaga Notion <número>`, prefira `npm run agent:evaluate-notion -- <número>`, que roda intake, guard de conduta, mapa local e request compacto `fit-map`
- `npm run agent:evaluate-notion-local -- <número>` existe como alias explícito do modo local/menor, mas o comando padrão já é local-safe
- use `npm run agent:guard -- --application-id "<id>" --fingerprint "<sha256>"` após interrupção, output truncado ou dúvida sobre a próxima ação autorizada; o guard bloqueia sem ambos
- use `npm run intake:resume -- --application-id "<id>"` para retomar e seguir `next_required_step`; ponteiros globais servem apenas para descoberta e nunca selecionam a vaga de execução
- quando o intake retornar `next_required_step = fill_fit_map_draft`, a próxima ação é preencher `.career-state/applications_v2/<application_id>/fit_map.draft.json`; não entregar análise textual nem reaproveitar FIT_MAP antigo
- preencher `.career-state/applications_v2/<application_id>/fit_map.draft.json` significa o agente editar o arquivo persistido; é proibido responder com instruções para o usuário preencher o template, imprimir o JSON bruto do template ou tratar placeholders como entrega
- em modo multiagente/local pequeno, depois do intake gerar/ler o request compacto com `npm run multiagent:request -- fit-map --application-id "<application_id>"` e seguir as `Operational Rules`
- em sessão direta Hermes/OpenCode/Codex fora do `HarnessSupervisor`, não parar após intake, extração, template, guard, leitura de request ou `validate:fit-map:draft`; continuar até `.career-state/applications_v2/<application_id>/fit_map.json` validado, `fit-map:summary -- --application-id "<application_id>"`, `validate:fit-map:quality -- --application-id "<application_id>"` e menu de próximos passos
- quando o usuário escolher uma vaga por número depois de listar vagas salvas do LinkedIn, resolver a URL em `inbox/linkedin_saved_jobs.json`, executar `npm run intake:linkedin-job -- --url "<url>"` e seguir até o FIT_MAP final sem pedir nova confirmação para prosseguir
- após qualquer edição de `.career-state/applications_v2/<application_id>/fit_map.draft.json`, executar `npm run validate:fit-map:draft -- --application-id "<application_id>"`; se falhar, corrigir e reexecutar antes de responder ao usuário
- se o draft local ficar com JSON inválido, executar `npm run fit-map:template -- --application-id "<application_id>"` para resetar o template da mesma candidatura antes de continuar
- quando o draft analítico já estiver preenchido, prefira `npm run fit-map:finalize`
- use `npm run fit-map:summary`, `npm run fit-map:draft-summary`, `npm run workflow:summary` e `npm run registry:summary` para inspeções compactas antes de abrir qualquer JSON grande
- se houver suspeita de estado contaminado, active_intake quebrado, FIT_MAP/draft de outra vaga ou pedido explícito de recomeçar limpo, incluindo gatilhos como "reinicie", "reiniciar", "limpa tudo" ou "resetar estado", usar `npm run workflow:reset -- --dry-run` primeiro; executar `npm run workflow:reset` somente com confirmação explícita do usuário
- use `npm run validate:fit-map:quality` depois de `fit-map:finalize` em execuções com modelo local para detectar degradação textual/semântica
- para diagnosticar travamento ou estado misto entre vaga, draft e FIT_MAP, rode `npm run fit-map:status`
- se `fit-map:status` apontar template com placeholders ou FIT_MAP antigo, rode `npm run fit-map:resume` e execute a ação indicada sem reexplicar o workflow
- depois de `npm run fit-map:template` e em qualquer retomada, rode `npm run fit-map:guard`; se retornar `guard=blocked`, a próxima ação deve ser exatamente `required_next_command`, sem análise textual intermediária
- para forcar persistencia incremental em modelos instaveis, use `npm run fit-map:check:extract`, `npm run fit-map:check:map-evidence`, `npm run fit-map:check:score-draft` e `npm run fit-map:check:complete-draft`
- para gate local/diagnóstico do CV, use `npm run cv:approve -- --application-id "<application_id>" --artifact outputs/<cv>.docx`
- quando o agente gerar um CV final e a entrega OneDrive/rclone estiver configurada, o encerramento correto é `npm run cv:deliver -- --application-id "<application_id>" --artifact outputs/<cv>.docx`
- use `npm run memory:build` para regenerar a memória compacta do runtime antes de trabalhos de manutenção ou quando referências canônicas forem atualizadas
- para manutencao historica do espelho Notion e dos derivados locais, prefira `npm run notion:memory:sync -- --refresh missing`; use `--refresh full` em auditorias completas ou suspeita de drift
- `notion:memory:sync` tambem deve executar o backfill automatico dos campos de governanca do Notion; esse maintenance path e permitido por padrao e nao depende de pedido manual por vaga
- use `npm run runtime:diagnose` para investigar estado inchado, caches e sinais de custo operacional
- quando a vaga ainda não existir no Notion, o fluxo padrão é `análise -> FIT_MAP final -> decisão de prosseguir -> notion:create-current`; `create-description-record` fica restrito a captura precoce deliberada antes do FIT_MAP

Reset operacional seguro:

```bash
npm run workflow:reset -- --dry-run
npm run workflow:reset
```

Regras:
- `workflow:reset -- --dry-run` lista exatamente o que será removido e o que será preservado
- `workflow:reset` limpa estado ativo, FIT_MAP/draft atuais, requests compactos, derivados e relatórios temporários, criando backup em `.career-state/reset_backups/`
- preserva histórico: `inbox/job_descriptions/`, artefatos finais em `outputs/`, registry ATS, memória v2, cache Notion, runs de agentes e mensagens Telegram
- após reset real, a próxima ação obrigatória é iniciar novo intake canônico
- reset real exige pedido/confirmacao explícita do usuário; não usar como fallback silencioso
- não usar reset para correção pontual de um campo quando bastar editar o artefato e rerodar o gate

Política de contexto compacto:

- trabalhar por ponteiros: artefatos grandes ficam em arquivos; a conversa recebe apenas resumo curto, paths, contagens e status
- nunca imprimir FIT_MAP, draft, registry ATS, cache Notion, descrição longa, payload de validação completo ou diff gigante
- para JSON, usar projeções pequenas (`jq`/campos específicos) ou comandos compactos do projeto; não usar `cat` em `.career-state/fit_map*.json`, `applications_cache.json`, registries ou referências longas
- validações devem retornar apenas `passed/failed`, contagens, score/path e erros objetivos; payload completo só com flag explícita de manutenção
- `scripts/generated/` existe como legado; novos scripts intermediários por vaga não devem mais nascer ali
- quando um runtime ainda precisar materializar JS intermediário para DOCX, usar `outputs/_tmp/generated_scripts/`
- para link ou página Notion por ID único, usar `npm run notion:link-record -- <id_unico>` ou comandos canônicos por ID; não varrer cache/sweep com `grep -r`
- para diagnóstico de prontidão local strict, usar `npm run local:strict:doctor`
- para dry-run de atualização Notion por modelo local, preferir `npm run notion:update-record-current:compact -- <id_unico> --dry-run`
- antes de qualquer atualização Notion ou criação de artefato de pós-processamento, validar o `Etapa Funil` atual; só são permitidos `Aplicação andamento`/`Aplicação Andamento`, `Fila Agente` e `Aplicação em Análise`
- se o `Etapa Funil` estiver ausente, fora da allowlist ou o ID remoto não puder ser confirmado, bloquear sem efeito e pedir explicitamente alteração no Notion ou confirmação do ID correto; nenhum override automático pode atravessar essa barreira
- para benchmark rápido do estado local strict, usar `npm run benchmark:local-agent`
- se um comando gerar output grande ou truncado, descartar como evidência conversacional e repetir com projeção compacta

Gate global para CV em DOCX:

```bash
python3 scripts/register_keywords.py --fit-map .career-state/applications_v2/<application_id>/fit_map.json --cv outputs/<cv>.docx --translation-registry .agents/skills/career-system/references/keyword_translation_registry.json
python3 scripts/review_output.py --kind cv --artifact outputs/<cv>.docx --fit-map .career-state/applications_v2/<application_id>/fit_map.json --registry .career-state/applications_v2/<application_id>/derived/keyword_ats_registry.json --report outputs/_tmp/output_review_report.json
```

Regras:
- os dois comandos acima devem rodar sobre o artefato final em `outputs/`
- o idioma do CV segue o idioma da descrição da vaga: descrição em inglês gera CV em inglês; descrição em português gera CV em português
- CV de vaga em inglês usa sufixo obrigatório `_en` antes da extensão e texto visível em inglês
- CV de vaga em português não usa sufixo `_en` e texto visível em português
- **Gate objetivo de idioma do CV (obrigatório antes do `cv:docx`)**: rodar `jq '.metadata.language // "missing"' .career-state/cv_content.json` — se a descrição da vaga está em EN e o campo retornar `missing` ou `pt-BR`, BLOQUEAR e ajustar `fit_map.json["idioma"] = "en"` antes de prosseguir
- **Validação cruzada idioma EN/PT**: quando a vaga é EN, abrir o DOCX final com `unzip -p outputs/<cv>.docx word/document.xml | grep -ic "fui responsável\|gerenciei\|liderei\|conduzi\|conectei"`. Se contagem > 0, BLOQUEAR entrega e regenerar com `fit_map.json["idioma"] = "en"` + `cv:build-content` (ou ajuste direto dos campos `experiences[].bullets[].text`)
- **Sufixo `_en` no `output_name`**: `output_name` em `cv_content.json` deve terminar com `_en.docx` quando a vaga for EN. Validar com `echo $CV | grep -q "_en\.docx$"` antes de `cv:deliver`
- **Bug conhecido documentado**: o `cv:build-content` separa os campos em `experiencias` (PT) e `experiences` (EN). Afinações manuais de bullets DEVEM ser aplicadas em AMBOS os arrays (especialmente em `experiences[].bullets[].text` que é o que o `node generate_custom_cv.js` lê quando `metadata.language = "en"`). Aplicar em `experiencias` e não propagar para `experiences` resulta em DOCX sem as keywords afinaadas
- `review_output.py` só pode rodar depois de `register_keywords.py --cv`
- se `review_output.py` não rodar, falhar, ou retornar `approved_for_delivery=false`, o CV não pode ser considerado aprovado nem entregue
- o gate do CV decide por blockers e warnings: blockers impedem entrega; warnings não impedem entrega sozinhos
- política ATS top 8: `covered_exact=1,0`, `covered_similar=0,8`, `declared_gap=0`, `missing_unexplained=0`; aprovação mínima exige score >= 5,2/8 e zero `missing_unexplained`; ótimo exige >= 6,2/8
- `pt_cv_keyword_shotgun_control` é blocker em CV PT-BR quando o gate detectar cluster artificial de keywords em inglês; naturalidade humana prevalece sobre matching literal
- todo CV PT-BR passa por polimento textual obrigatório no `output-reviewer`, mesmo quando o gate objetivo aprovar de primeira; se o polimento alterar texto, regenerar DOCX, rerodar `register_keywords.py --cv` e rerodar `review_output.py`
- o modo padrão de CV é conciso: exatamente 3 bullets por experiência; modo expandido/bullet points só com pedido explícito do usuário
- em modo conciso, bullet 2 é posicionamento, mecanismo ou caso derivado da evidência canônica e das keywords coerentes da experiência, sem métrica de resultado; bullet 3 concentra o resultado quantitativo no formato ação → resultado → de → para quando houver faixa comparativa; medidas de escopo/responsabilidade podem ficar no bullet 1, mas uma mesma métrica não pode ser repetida entre bullets 1 e 3, e a validação bloqueia inversão ou duplicação
- se o agente inferir que modo expandido pode ser mais inteligente por vaga multiarea, formulário, indicação, reposicionamento, CV mestre ou maximização ATS, deve validar com o usuário antes de gerar; sem confirmação explícita, manter conciso
- todo CV orientado por vaga deve trazer entre 4 e 8 experiências por padrão; o bloco fundamental é a experiência mais recente, WeHandle, iFood Diretor, iFood Head e VivaReal, com deduplicação; uma experiência futura mais recente entra sem remover WeHandle
- experiências fora do bloco fundamental, como Renault, só entram quando forem diretamente sustentadas pelo FIT_MAP por experiência-alvo, história, posicionamento ou keyword associada
- após o bloco fundamental, preencher cronologicamente os gaps entre ele e a âncora relevante mais antiga; gaps superiores a 24 meses têm prioridade e, na compressão para oito, gap residual de até 24 meses é aceitável
- em caso de excesso, preservar o bloco fundamental, remover primeiro experiências antigas sem aderência, pontes opcionais e redundâncias; ganho claro de narrativa/progressão pode superar aderência ligeiramente maior sem autorizar experiência antiga sem relação defensável
- nunca juntar experiências, cargos, promoções, fases ou escopos em uma única entrada de CV; se houver limite de espaço, selecionar experiências separadas por aderência
- as 8 keywords-habilidade ATS prioritárias devem ser distribuídas em experiências defensáveis do CV; ausência sem explicação vira blocker e deve gerar pedido de reparo objetivo

## Contrato de Execução

Quando uma skill for acionada, o agente deve seguir o fluxo completo descrito nela. Resposta textual sem execução operacional não conta como uso correto da skill.

Critério geral de conclusão:

- referências obrigatórias lidas na ordem definida
- scripts mandatórios executados quando previstos
- arquivos de estado e artefatos persistidos nos caminhos corretos
- validações finais executadas com sucesso
- resposta final consistente com o estado salvo
- bloco visível de validação operacional preenchido com status real de execução quando a skill exigir esse output

Se qualquer passo obrigatório falhar ou não puder ser executado, o agente deve:

- interromper a narrativa de conclusão
- relatar o bloqueio de forma objetiva
- identificar o artefato ou script faltante
- evitar dizer que a skill foi concluída

Comportamentos proibidos:

- usar a skill apenas como guia conceitual sem executar seus passos operacionais
- declarar que construiu FIT_MAP sem atualizar `.career-state/applications_v2/<application_id>/fit_map.json`
- declarar que calculou nota final quando o cálculo exigido pela skill não foi produzido
- prosseguir para skills dependentes usando estado antigo, incompleto ou não validado
- marcar script, validação ou arquivo como concluído sem evidência real de execução
- aprovar CV em DOCX sem executar o gate objetivo `scripts/review_output.py` sobre o artefato final em `outputs/`
- tratar inspeção do script gerador como substituto da revisão do DOCX final
- limpar `outputs/_tmp/` antes de `register_keywords.py --cv` e `review_output.py` terem concluído com sucesso no arquivo final

## Politica Global Anti-Stall

- depois de ler `AGENTS.md`, `career-system` e a skill-alvo, a proxima resposta deve conter ou um comando executado ou uma pergunta bloqueadora objetiva
- duas respostas consecutivas sem mudar o estado do trabalho contam como risco de loop; o agente deve parar de expandir raciocinio e executar o proximo passo concreto
- analise longa so e aceitavel quando ela produzir imediatamente um artefato persistido no passo seguinte
- se o agente estiver recalculando nota, reexplicando workflow ou reenumerando passos ja completos, ele deve encerrar esse bloco e voltar ao pipeline operacional
- mensagens como `continue`, `ta rodando?`, `travou?` e equivalentes exigem resposta curta com `ultimo passo concluido`, `passo atual` e `proximo comando`
- para CV, se o formato de saída já estiver explícito no pedido, não perguntar de novo: executar o pipeline correspondente no mesmo turno
- antes de `.career-state/applications_v2/<application_id>/fit_map.draft.json` estar preenchido, nao escrever subtotais nem nota final na conversa; classificar os itens diretamente no draft
- se houver duvida sobre o estado atual, executar `npm run fit-map:status` e seguir `next_required_step`
- se `next_required_step` for preencher o draft local, executar `npm run fit-map:resume -- --application-id "<application_id>"`; a resposta seguinte deve editar o draft ou declarar bloqueio real, nunca recalcular nota em texto livre
- se o agente acabou de ler o draft local e ele ainda contém placeholders, a leitura não conta como progresso; deve editar o arquivo imediatamente
- se `npm run fit-map:guard` retornar `blocked=true`, qualquer resposta subsequente sem edição do draft conta como execução parcial/stall
- ao avaliar logs de benchmarking ou travamento, executar `python3 scripts/diagnose_session_stall.py <session.md>` e tratar `stalled=true` como execucao parcial

## Execucao Multiagente Local

Para reduzir contexto em modelos locais, o projeto possui um maestro deterministico e agentes especialistas. O maestro
nao substitui os gates; ele gera requests compactos e bloqueia improvisos.

Toda integracao conversacional nova entra pelo supervisor:

```bash
npm run harness -- --message "<mensagem>" --channel <cli|telegram|codex|opencode>
npm run harness:route -- --message "<mensagem>" --channel <canal>
```

Contrato de interface conversacional:

- o input do usuario e sempre uma mensagem, inclusive em Codex, OpenCode, Hermes e Telegram
- comandos de terminal sao implementacao interna e nunca sao pre-requisito de uso
- uma intencao completa deve ser executada; nao devolver apenas o comando que faria a execucao
- quando faltar ID, URL, empresa, cargo ou texto da vaga, pedir somente esse dado e persistir a continuacao
- numeros do menu resolvem intencoes, mas nunca podem substituir parametros por exemplos ficticios
- o resultado conversacional deve distinguir `awaiting_input`, `completed` e `blocked` com base no estado real

Regras do harness:
- `HarnessSupervisor` classifica e despacha a etapa; o harness de conversa nao executa trabalho criativo diretamente
- cada especialista roda em processo novo com request compacto e imutavel por `request_id`
- runs automaticos ficam em `.career-state/applications_v2/<ID>/requests/<run_id>/`
- requests manuais ficam em `.career-state/agent_requests/runs/<request_id>/`
- runners suportados: `hermes`, `opencode` e `codex`
- Codex roda com `codex exec --ephemeral`; Hermes usa oneshot; nenhuma etapa retoma sessao anterior
- o heartbeat usa lock exclusivo e bloqueia concorrencia entre Telegram, terminal e launchd
- escrita fora dos outputs permitidos bloqueia a run
- Notion e Gmail produzem pending action, exigem aprovacao persistida e so executam via whitelist
- Gmail pode criar draft, mas nunca enviar email
- Telegram entra por `scripts/telegram_harness_adapter.py`; configuracao do gateway esta em `TELEGRAM_HARNESS_RUNBOOK.md`

Comandos:

```bash
npm run agent:maestro
npm run agent:maestro -- fit-map
npm run agent:maestro -- cv
npm run agent:maestro -- cover-letter
npm run agent:maestro -- feras
npm run agent:maestro -- notion-update
npm run agent:maestro -- email-draft
npm run agent:maestro -- linkedin
npm run agent:evaluate-notion-local -- <id_unico>
npm run harness:telegram -- --message "<mensagem>" --message-id "<id>"
npm run harness:approve -- <approval_id>
npm run harness:execute-approval -- <approval_id>
npm run multiagent:runbook
npm run multiagent:local-model-map
npm run multiagent:request -- fit-map --application-id "<application_id>"
npm run multiagent:request -- cv --application-id "<application_id>"
npm run multiagent:request -- cover-letter --application-id "<application_id>"
npm run multiagent:request -- feras --application-id "<application_id>"
npm run context:assert-active -- --application-id "<application_id>"
npm run cv:build-content -- --application-id "<application_id>"
npm run cv:validate-content -- --application-id "<application_id>"
npm run validate:workspace-clean
```

Artefatos:
- runbook: `.career-state/agent_requests/multiagent_runbook.json`
- mapa para modelo local: `.career-state/agent_requests/local_model_map.json/md`
- requests compactos: `.career-state/agent_requests/{fit-map,cv,notion-update,email-draft,linkedin}_request.json`
- espelho legivel: `.career-state/agent_requests/*_request.md`

Regras:
- para modelos locais/menores, gerar e ler primeiro `.career-state/agent_requests/local_model_map.md` com `npm run multiagent:local-model-map`; esse mapa define gatilho, comando canonico, request seguinte e proibicoes
- o maestro e o unico ponto que decide a sequencia de etapas
- cada agente especialista deve ler primeiro seu request e operar somente nos arquivos e comandos permitidos
- se a validacao falhar, o agente nao improvisa scripts; devolve `blocked` ou recebe um repair request especifico
- cada request deve conter `Operational Rules` especificas da etapa; ignorar essas regras conta como execucao parcial/stall
- `fit-map-agent`: edita `.career-state/applications_v2/<application_id>/fit_map.draft.json` quando houver placeholders; nao delega o preenchimento ao usuario e nao imprime o template bruto como resposta
- `fit-map-agent`: se o request indicar `Current FIT_MAP.matches_active_job = false`, tratar o FIT_MAP da própria candidatura como inválido e não reutilizá-lo
- `fit-map-agent`: depois de editar, deve rodar `npm run validate:fit-map:draft -- --application-id "<application_id>"`; se o JSON quebrar ou a validação falhar, deve corrigir antes de responder
- `cv-agent`: roda `context:assert-active`, `cv:build-content`, `cv:validate-content`, produz DOCX em `outputs/`, roda `validate:docx` e encerra com `cv:deliver` quando OneDrive/rclone estiver configurado; `cv:approve` isolado é gate local/diagnóstico
- `cv-agent`: usa `.career-state/applications_v2/<application_id>/derived/cv_input_pack.json` e `cv_content_seed.json` como contexto primário; referências longas ficam em fallback
- `cover-letter-agent`: usa `.career-state/applications_v2/<application_id>/derived/cover_letter_input_pack.json` como contexto primário e persiste primeiro `.md`; PDF/entrega só quando a etapa pedir
- `feras-agent`: usa `.career-state/applications_v2/<application_id>/derived/feras_input_pack.json` como contexto primário e persiste primeiro o artefato local em `outputs/`
- `notion-agent`: prepara somente dry-run ate aprovacao explicita; usa scripts locais, bloqueia mismatch/mojibake e nunca le `.env` ou usa MCP/curl
- `email-agent`: revisa texto antes de abrir o rascunho, valida anexos, cria o rascunho por padrão na sessão direta e pede apenas a decisão de envio; no modo Harness/celular mantém a aprovação persistida; nunca envia email
- `linkedin-agent`: usa apenas scripts autenticados, persiste a descricao e confirma `active_intake`; se sessao expirar, usa `linkedin:auth`
- arquivos temporarios na raiz como `gen_*.py`, `generate_*fitmap*.py`, `create_draft.py`, `create_drafi.py` e `tmp_*.py` sao proibidos
- `validate:workspace-clean` deve passar antes de considerar uma execucao multiagente saudavel

No `applications_v2`:
- o agente de `generate` deve ler primeiro `generation_request.json/md`
- `compact_inputs.primary_files` define os packs pequenos da candidatura e é a leitura inicial obrigatória
- `fit_map.json` e `job_description.md` da candidatura viram fallback para lacunas objetivas; não leitura inicial obrigatória
- os packs compactos por candidatura ficam em `.career-state/applications_v2/<ID>/{cv_input_pack.json,cv_content_seed.json,feras_input_pack.json,habilidades_input_pack.json}`

## Memória Obrigatória

Antes de abrir referências longas, o runtime pode consultar a memória compacta em `.career-state/memory/` quando ela existir:

- `profile_facts.json`
- `application_rules.json`
- `ats_keyword_summary.json`
- `evidence_index.json`

Esses arquivos são derivados e não substituem as fontes canônicas. Quando houver decisão factual, dúvida, divergência ou necessidade de defesa detalhada, prevalece a leitura das referências originais abaixo.

### Continuidade e manutenção do runtime

O vínculo entre sessão, candidatura e intenção de pipeline é persistido
primeiro no SQLite canônico (`session_memory`); JSON é apenas espelho de
compatibilidade. Portanto, nunca pedir ao usuário o `application_id` interno
quando a sessão ainda estiver vinculada. O agente pode limpar essa memória
por sessão quando houver estado contaminado e deve então registrar o bloqueio,
sem reutilizar outra candidatura.

Quando a causa estiver no código canônico, a correção é permitida por um
pedido de manutenção revisável. Use `npm run maintenance:request` com
`--spec` contendo uma lista não vazia de `requirements`, `--evidence` como
objeto JSON, `--requester-profile` e `--roadmap-id` explícitos, além de
allowlistar somente os arquivos afetados. Valide o request sem edição manual
e use `npm run maintenance:apply` em dry-run antes de `--apply`. O mecanismo
rejeita paths de estado, outputs, SQLite e artefatos. Após uma correção, rerode
os testes e gates da etapa; não altere DOCX, FIT_MAP, registry ou banco para
contornar uma reprovação.

Use as referências nesta ordem:

1. `dicionario_palavras_chave_mercado.md` para permitir, bloquear ou traduzir termos da vaga.
2. `palavras_chave_carreira.md` para localizar evidência e resultados por keyword.
3. `autoconhecimento.md` para validar datas, contexto, escopo, ferramentas e defensabilidade.
4. `perfil_restricoes.md` para validar números críticos, narrativas protegidas e restrições.
5. `.agents/skills/habilidades-chave/references/habilidades_mercado_livre.json` para listas derivadas de catálogos externos. `habilidades_gupy.json` somente para Gupy — lista oficial de 30 habilidades selecionáveis. Nunca usar habilidade fora da fonte ativa do modo selecionado e nunca normalizar o texto de um catálogo para parecer o do outro.
6. `competencias_matrix.json` e `competencias_por_experiencia.json` para comparativos de competências e análises de fit por cargo quando solicitado. `competencias_linkedin.json` para gestão das habilidades do perfil LinkedIn.
7. `keyword_ats_registry.json` como artefato técnico local para gate, reviewer e estatística operacional da vaga.
8. `catalogo_resultados_chave.json` para selecionar o caso de posicionamento de CV personalizado a partir do FIT_MAP e da descrição da vaga. `resultado_chave` não é fonte de alegação do candidato: é somente sinal de ranking e não pode ser emitido como resultado, bullet ou evidência.

Nenhum número, ferramenta, experiência, idioma, certificação ou escopo pode ser inventado.

## Regras Globais

- Nunca afirmar responsabilidade total por P&L; usar alavanca operacional real: OPEX, custo logístico, margem, eficiência ou receita incremental.
- Em toda análise de vaga, identificar 3 a 5 objeções do recrutador e mitigar com evidência real.
- Nunca usar espanhol como competência.
- Inglês sempre `avançado`, nunca `fluente`.
- VivaReal CS: sempre `arquiteto da área`, nunca `gestor de CS`.
- Fill rate pertence à Trifil, nunca à VivaReal.
- BSP em português: `MBA Corporate Strategy: BSP Business School São Paulo`.
- BSP em inglês: `Specialization Certificate in Corporate Strategies: BSP Business School São Paulo`.
- `wehandle` deve aparecer em minúsculas em documentos finais.
- Movimento iFood -> wehandle deve ser tratado com fatos, escopo e resultados; não com justificativa motivacional.
- Tom de documentos: factual, direto, primeira pessoa real; sem linguagem de coach, frases de efeito ou formulário de RH.

## FIT_MAP Local

O FIT_MAP da candidatura deve ser JSON válido em `.career-state/applications_v2/<application_id>/fit_map.json` com os campos mínimos:

```json
{
  "cargo": "",
  "empresa": "",
  "modo": "",
  "dor_central": "",
  "keywords_vaga": [],
  "competencias_vaga": [],
  "keywords_para_ats": [],
  "mapa_ajuste": [],
  "objecoes": [],
  "nota_aderencia": null,
  "gaps_sem_cobertura": [],
  "historias_selecionadas": {
    "principal": null,
    "secundaria": null,
    "terceira": null
  },
  "keywords_habilidade_ats": []
}
```

Use `scripts/build_fit_map.py` para canonizar drafts intermediários, `scripts/score_fit_map.py` para calcular a nota estruturada e `scripts/validate_fit_map.py` para validar o arquivo final quando houver dúvida.
O workflow estruturado registra a vaga ativa por fingerprint da descrição salva; pré-requisitos de FIT_MAP devem pertencer à mesma vaga ativa, não a uma análise anterior.

Regras duras de aderência:
- `fit_map.json` deve privilegiar defensabilidade em entrevista, não similaridade semântica
- `scripts/build_fit_map.py` e `scripts/validate_fit_map.py` devem falhar em drafts/FIT_MAPs com conteúdo-placeholder, shape parcial ou perda silenciosa de informação; falso positivo estrutural não é estado válido
- nota `1,0` em itens de aderência exige `tipo = DIRETO` e `prova_literal = true`
- cobertura por analogia, contexto semelhante ou reposicionamento recebe no máximo `0,5`
- itens sensíveis sem prova literal, especialmente `motoristas/ajudantes`, `combustível/pedágio/horas extras` e `distribuição de alimentos/perecíveis`, devem gerar gap explícito

### Regras de Pontuação do FIT_MAP

O sistema de pontuação usa pesos fixos por dimensão, totalizando 10,0:

| Dimensão | Peso | Descrição |
|---|---|---|
| req_obrig | 4,0 | Requisitos obrigatórios da vaga |
| resp_princ | 3,0 | Responsabilidades principais |
| gaps | 2,0 | Gaps e lacunas (invertido: menos gap = mais nota) |
| diffs | 1,0 | Diferenciais |

Apresentar sempre como `X/weight` (ex: `3,2/4,0`), nunca como percentual.

Regras de nota por item:
- nota máxima por item é `0,5` a menos que o item seja `DIRETO` E `prova_literal = true`
- `DIRETO` + `prova_literal = true` permite nota até `1,0`
- itens com `tipo = REPOSICIONAMENTO` ou `ANALOGIA` recebem no máximo `0,5` mesmo com prova

Regras de GAP no draft:
- rejeitar `-`, `N/A` ou `null` como valor de GAP — usar `Sem experiência em [tema]`
- todo GAP deve ter `angulo_sugerido` preenchido (como mitigar ou reposicionar)
- gaps sem `angulo_sugerido` são considerados incompletos e bloqueiam validação

Regras de `objecoes`:
- cada objeção deve ter `classificacao`: `forte`, `fraca`, `media` ou `média`
- objeções fortes exigem mitigação com evidência real; fracas podem ser anotadas sem defesa

Regras de `keywords_habilidade_ats`:
- `prioridade` deve ser inteiros sequenciais únicos (1, 2, 3...), sem repetição ou salto
- cada keyword deve ter `experiencia_alvo`, `bullet_sugerido` e `origem` preenchidos

Nunca resetar o template inteiro para corrigir um campo — usar patches direcionados no JSON.

## Validação da Estrutura Oficial

Antes e depois de qualquer manutenção estrutural, mudança em skills ou saneamento do projeto, executar:

```bash
npm run validate:structure
```

Essa validação deve falhar se houver caminhos legados, pastas paralelas de skill, estado local paralelo ou instaladores antigos de skills fora de `.agents/skills/`.

## Contexto e Estado — Prevenção de Stale Reuse

Comandos para gerenciar o contexto ativo e evitar reaproveitamento silencioso de artefatos de outra vaga:

```bash
npm run context:assert-active -- --application-id "<application_id>"        # bloqueia reuse de FIT_MAP/cv_content stale
npm run context:validate -- --application-id "<application_id>"             # valida contexto da candidatura
npm run context:doctor -- --application-id "<application_id>"               # diagnostica oversized outputs e estado inchado
npm run context:invalidate-stale -- --application-id "<application_id>"     # invalida contexto se fingerprint não bater
```

## Artefatos Compactos Derivados

Os arquivos derivados em `.career-state/applications_v2/<application_id>/derived/` são a primeira camada de contexto para modelos locais; `.career-state/derived/` é somente espelho de compatibilidade. Comandos:

```bash
npm run derive:cv-input-pack -- --application-id "<application_id>"
npm run derive:cv-content-seed -- --application-id "<application_id>"
npm run derive:feras-input-pack -- --application-id "<application_id>"
npm run derive:cover-letter-input-pack -- --application-id "<application_id>"
npm run derive:all-for-fit-map -- --application-id "<application_id>"
```

## CV em DOCX — Comandos de Geração

```bash
npm run cv:docx              # gera via Node.js (generate_custom_cv.js)
npm run validate:docx        # valida o DOCX gerado
npm run docx:tmp:clean       # limpa resíduos em outputs/_tmp/
```

## Entrega de Artefatos via OneDrive/rclone

```bash
npm run deliver:artifact -- --file outputs/<arquivo>.docx --report outputs/_tmp/delivery_report.json --dry-run
npm run deliver:artifact -- --file outputs/<arquivo>.docx --report outputs/_tmp/delivery_report.json
```

Regra global de entrega:
- a fonte oficial continua sendo o arquivo local em `outputs/`
- a entrega para nuvem usa `rclone` com `RCLONE_ONEDRIVE_REMOTE` e `RCLONE_ONEDRIVE_DELIVERY_DIR` definidos no `.env` local de cada máquina
- o destino canônico e obrigatório para documentos gerados é `01_armel/Curriculos/personalizados`; subpastas internas são permitidas, mas qualquer pasta fora dessa árvore deve ser bloqueada
- MacBook e servidor Ubuntu/RPi5 usam o mesmo comando, desde que o `rclone config` tenha sido feito naquela máquina
- nunca subir configuração real do rclone, tokens ou `.env` para GitHub
- para CV, usar `cv:deliver` como caminho normal de entrega; ele reexecuta `cv:approve` e só chama rclone se o artefato final estiver aprovado
- cada entrega grava relatório em `outputs/_tmp/delivery_report.json`; sem `status=delivered` ou `dry_run_ok`, não afirmar que o upload funcionou
- células sempre passam `--report` apontando para o staging da tentativa; o relatório global acima existe apenas no fluxo não celular explícito

## CV Geral — Comandos

```bash
npm run general-cv:strategy
npm run general-cv:strategy -- --mode expanded --bullet-count 5
npm run general-cv:strategy -- --mode concise --dominant-cluster operacoes_supply_logistica
npm run general-cv:validate-content -- --path .career-state/general_cv_content.json
npm run general-cv:docx
npm run general-cv:approve -- --artifact outputs/felipe_armel_cv_geral_operacoes_supply_chain.docx
npm run general-cv:deliver -- --artifact outputs/felipe_armel_cv_geral_operacoes_supply_chain.docx
```

Regra global para CV geral:
- modo padrão é `concise` com `bullet_count=3`
- modo expandido/bullet points só deve ser usado quando o usuário pedir explicitamente
- se o agente inferir que expandido pode ser melhor, validar com o usuário antes; sem confirmação explícita, manter conciso
- modo expandido aceita somente 4 a 8 bullets por experiência
- cada bullet narrativo expandido deve ter 270 a 330 caracteres e evidência defensável
- modo `concise` usa `dominant_cluster=operacoes_supply_logistica` quando o usuário não informar outro foco
- modo conciso usa 3 bullets por experiência e não tenta cobrir todos os clusters
- clusters aceitos: `operacoes_supply_logistica`, `planejamento_sop_capacity`, `transformacao_eficiencia`, `cx_saas_operations`, `product_revenue_business_ops`
- DOCX geral final continua sujeito ao gate objetivo de aprovação antes da entrega

## Gmail Draft — Comandos

```bash
npm run gmail:auth
python3 scripts/create_gmail_draft.py --to "<email>" --subject "<assunto>" --body "<corpo>" --dry-run
python3 scripts/review_email_text.py --subject "<assunto>" --body "<corpo>"
python3 scripts/create_gmail_draft.py --to "<email>" --subject "<assunto>" --body "<corpo>" --attach "<arquivo>"
```

Regra global para drafts de email:
- toda tarefa de email por Gmail usa `self-email-draft`
- o remetente é sempre a conta Gmail autenticada pelo OAuth local; nunca perguntar email de envio/remetente
- para email de candidatura, usar os templates Multinacional ou Startup definidos em `.agents/skills/self-email-draft/SKILL.md`
- revisar ortografia/fluidez, remover termos internos ou canônicos, e validar destino, assunto, corpo e anexos antes de abrir o rascunho
- `scripts/review_email_text.py` deve passar antes de criar o rascunho e antes de qualquer envio
- criar o rascunho real no Gmail por padrão, sem pedir aprovação prévia no chat: o rascunho é a superfície de revisão do usuário
- depois de criar o rascunho, informar ID/link, destino, assunto e anexos, e pedir apenas a decisão de envio
- aprovação explícita do usuário é exigida exclusivamente para **enviar**; o rascunho não é efeito externo irreversível
- nunca enviar email automaticamente
- no modo Harness/celular com aprovação persistida, a política de aprovação do supervisor continua valendo para a criação do rascunho

## Registro de Keywords ATS

Depois de toda análise de vaga, registrar as keywords extraídas:

```bash
python3 scripts/register_keywords.py --fit-map .career-state/applications_v2/<application_id>/fit_map.json --translation-registry .agents/skills/career-system/references/keyword_translation_registry.json
```

Depois de todo CV gerado, atualizar o mesmo registro com o DOCX final para marcar cobertura real por string exata:

```bash
python3 scripts/register_keywords.py --fit-map .career-state/applications_v2/<application_id>/fit_map.json --cv outputs/<cv_gerado>.docx --translation-registry .agents/skills/career-system/references/keyword_translation_registry.json
```

Use esse histórico para:
- priorizar nomenclaturas canônicas mais defensáveis;
- gerar CVs futuros já com os termos de mercado corretos;
- sinalizar keywords faltantes sem forçar experiência;
- montar o LinkedIn com 4 a 8 bullets semelhantes ao modelo de CV, usando apenas keywords cobertas e fatos validados.

## Integração Notion

**Canal único:** toda interação com o Notion neste projeto usa exclusivamente os scripts locais `scripts/notion_sync.py` e `scripts/notion_query.py`. Ferramentas MCP de Notion — como `notion-fetch`, `notion-search`, `notion-update-page`, `notion-create-pages`, `notion-create-comment`, `notion-move-pages` e similares — são **proibidas**, mesmo quando disponíveis no runtime em uso. Esta restrição existe para garantir paridade de comportamento e rastreabilidade operacional.

Notion tem skill operacional própria em `.agents/skills/notion-transactions/SKILL.md`. Essa skill organiza o workflow; a implementação continua nos scripts locais. Não procurar skills `notion-query`, `notion-cli-fallback`, `notion-create-description`, `notion-update-record` ou nomes semelhantes. Para `Notion <número>`, executar `npm run notion:prepare-record -- <número>` ou `python3 scripts/notion_sync.py prepare-analysis-from-record <número>`.

Para avaliar/analisar vaga por `Notion <número>`, o comando preferencial é `npm run intake:notion-record -- <número>`.

Não ler `.env`, não extrair `NOTION_TOKEN`, não montar `curl` manual e não chamar endpoints do Notion diretamente. Os scripts locais resolvem token, database/data source, propriedades, paginação, templates e validação de payload.

Comandos mínimos:

```bash
npm run notion:list                                          # lista candidaturas
npm run notion:link-record -- <id_unico>                    # resolve link por ID sem varrer cache
npm run notion:record-summary -- <id_unico>                 # alias compacto do link por ID
npm run notion:templates                                     # lista templates disponíveis
npm run notion:sweep:refresh                                 # sincroniza o snapshot local a partir do Notion e reescreve o cache consolidado
npm run notion:sweep:build-cache                             # apenas reconstrói o cache local a partir do sweep já salvo
npm run notion:memory:sync -- --refresh missing              # refresh incremental + rebuild do registry tecnico local + rebuild da memoria compacta + backfill automatico de governanca no Notion
npm run notion:memory:sync -- --refresh full                 # full sync remoto + rebuild do registry tecnico local + rebuild da memoria compacta + backfill automatico de governanca no Notion
npm run notion:create-current                                # cria página a partir do FIT_MAP ativo
npm run notion:prepare-page -- <page_id>                     # transformar uma página existente em entrada formal para análise
npm run notion:update-page-current -- <page_id> --dry-run     # prévia da atualização da mesma página com o FIT_MAP ativo
npm run notion:update-page-current:compact -- <page_id> --dry-run # prévia compacta sem payload grande
npm run notion:prepare-record -- <id_unico>                  # resolver pelo campo ID da tabela e preparar a análise
npm run notion:update-record-current -- <id_unico> --dry-run # prévia da devolução da análise pelo ID único
npm run notion:update-record-current:compact -- <id_unico> --dry-run # prévia compacta sem blocos/payloads
python3 scripts/notion_sync.py create-description-record --job-description <arquivo.md> --company "<empresa>" --role "<cargo>" --source-url "<url>" --dry-run
python3 scripts/notion_sync.py update-description-record <id_unico> --job-description <arquivo.md> --source-url "<url>" --dry-run
python3 scripts/notion_sync.py read-page <page_id> --save     # ler página específica
```

## Orquestrador Automático de Candidaturas

Comandos oficiais:

```bash
npm run applications:config
npm run applications:heartbeat -- --dry-run --max-per-run 1
npm run applications:heartbeat -- --max-per-run 3
npm run applications:agent-heartbeat -- --max-per-run 3
npm run applications:agent-heartbeat -- --max-per-run 3 --model openai/gpt-5.4 --variant medium
npm run applications:migrate-cellular -- --application-id <ID> --dry-run
npm run applications:provision-authority-ledger -- --control-db-id <CONTROL_DB_ID> --owner <OWNER_ORIGEM>
npm run applications:authorize-handoff -- --control-db-id <CONTROL_DB_ID> --owner <OWNER_DESTINO>
npm run applications:verify-parallel -- --fixture-dir <diretorio-temporario>
npm run applications:heartbeat:install-task -- --interval-minutes 60 --max-per-run 3 --run-agent
./scripts/python.sh scripts/career_cli.py applications status --format human
./scripts/python.sh scripts/career_cli.py applications heartbeat --dry-run --max-per-run 1 --format json
./scripts/python.sh scripts/career_cli.py applications heartbeat --max-per-run 3 --format both
```

Regras:
- o heartbeat lê a fila a partir do cache/sweep do Notion; `applications:agent-heartbeat` agenda células por candidatura e o modo legado não celular exige `--legacy-non-cellular` explícito;
- antes de ler a fila, o heartbeat roda a manutenção local equivalente a `notion:memory:sync -- --refresh missing`, salvo override explícito;
- cadência padrão de manutenção: `missing` em toda execução; `full` automático quando completar 24 execuções sem full ou 24 horas desde o último full; `--maintenance-refresh full` continua disponível como override explícito;
- a manutenção padrão do heartbeat também executa o backfill automático dos campos de governança do Notion para manter o tracker como memória operacional do projeto;
- candidaturas diferentes podem avançar em paralelo no mesmo workspace; uma mesma candidatura continua isolada em `.career-state/applications_v2/<ID>/` e recursos externos declarados são serializados por lock SQLite;
- `max_per_run` padrão é 3, configurado em `.career-state/applications_v2/config.json`;
- o heartbeat aceita `--format human|json|both`; usar `both` para terminal humano e `json` para integrações/bot;
- para consumo automatizado do JSON por bot/Telegram, preferir a CLI direta `./scripts/python.sh scripts/career_cli.py applications heartbeat ... --format json`; não usar `npm run` como canal de parsing porque o banner do npm entra no `stdout`;
- para observabilidade diária, usar `./scripts/python.sh scripts/career_cli.py applications status --format human`;
- o status de tratamento automático é `Fila Agente`;
- o status final configurado é `Aplicação andamento`;
- automações, heartbeat, agentes e updates pós-CV nunca devem gravar `Aplicação Feita`; o teto operacional no Notion é `Aplicação andamento`, porque a candidatura real continua sob revisão e envio manual do Felipe;
- vaga em fila sem campo `Descrição da Vaga` preenchido deve ser ignorada pelo agente e movida para `Sem descrição de vaga`;
- o orquestrador detecta o idioma da descrição e grava `required_cv_language` no manifest da candidatura;
- cada candidatura deve ter pasta própria em `.career-state/applications_v2/<ID>/` com `manifest.json`, `state.json`, `job_description.md`, requests por etapa, `conversation_context.md` e relatórios;
- o estado canônico da candidatura fica em `.career-state/applications_v2/<ID>/state.json`; `.career-state/fit_map.json` é apenas espelho de compatibilidade;
- `applications:agent-heartbeat` e os comandos manuais usam o mesmo pipeline por etapa: `prepare -> analyze -> generate -> repair -> finalize`;
- o modelo e variant ficam em `.career-state/applications_v2/config.json` e podem ser sobrescritos com `--model provider/model --variant medium`, mantendo o agente `build`;
- se faltar FIT_MAP ou artefato gerado por modelo e `--run-agent` não estiver ativo, gravar `pending_model_tasks.md` e não promover status para aplicação em andamento;
- baixa aderência (`nota < 6.0`) atualiza análise e memória, mas não gera CV;
- alta aderência (`nota >= 6.0`) só pode ser promovida após CV aprovado pelo reviewer objetivo e pelo polish gate;
- CV PT-BR precisa de `outputs/_tmp/output_review_report.json` e `outputs/_tmp/polish_review.json`;
- se `polish_review.json` tiver `approval_blockers`, o CV está bloqueado mesmo que o reviewer objetivo aprove.

Contrato de orquestração pesada e agente leve:
- `prepare` resolve fila, descrição, idioma, memória compacta, estado e request da etapa seguinte;
- `analyze` gera apenas `fit_map.draft.json`; a finalização do FIT_MAP é local;
- `generate` gera apenas `cv_content.json`, `feras_formal.md` e habilidades; DOCX, ATS e reviewers são locais;
- `repair` corrige apenas artefatos textuais bloqueados pelos gates locais, com foco primário em cobrir keywords top 8 ausentes em experiências defensáveis e preservar a faixa de 4 a 8 experiências;
- o agente não decide status do Notion, não renderiza DOCX e não promove a candidatura.

Contrato de leitura para agentes:
- ler primeiro `analysis_request.json/md`, `generation_request.json/md` ou `repair_request.json/md`;
- atualizar apenas os arquivos permitidos nessa etapa;
- não abrir referências longas por padrão; usar somente quando o request apontar conflito factual, lacuna de evidência ou dúvida de defensabilidade;
- qualquer request que mande "executar o pipeline completo" é inválido.

### Segurança do workspace e handover celular

Deve haver **uma única cópia autoritativa do workspace** em execução. O `WorkspaceLease` SQLite pertence ao dono da cópia, não a uma vaga: o mesmo dono executa candidaturas distintas por um **pool limitado**, enquanto uma segunda cópia no MacBook ou RPi5 permanece bloqueada até handoff autorizado. A `.career-state/career.db` controla somente sua cópia local; **bancos SQLite fisicamente separados não se coordenam** e não oferecem fence cross-machine. Um handoff entre hosts exige `CAREER_AUTHORITY_LEDGER_PATH` apontando nas duas máquinas para o mesmo ledger durável compartilhado/sincronizado com lock atômico; sem esse ledger único, o handoff falha fechado. O ledger é provisionado explicitamente uma única vez na origem antes da primeira cópia; `init_schema` falha se o caminho configurado estiver ausente, e uma SQLite já vinculada por `ledger_id` não pode criar outra autoridade independente.

Todo entrypoint celular de produção exige `CAREER_CONTROL_DB_ID` igual à identidade persistida na `career.db` autoritativa, inclusive `applications:plan/run/repair`, heartbeat, harness e migração real. A identidade também fica vinculada ao armazenamento físico atual; uma cópia byte a byte falha antes de maintenance, leitura da fila, planejamento, reserva ou execução. Cada aquisição recebe `lease_epoch` monotônico; o commit terminal compara owner + epoch transacionalmente e uma tentativa que perdeu o fence não publica nem grava estado terminal. Cada invocação de produção recebe owner distinto, compartilhado apenas com os workers do próprio pool. Leases do workspace, nó e recursos seguem renovados durante handler, validação, publicação e commit terminal.

Na implantação inicial, configurar `CAREER_AUTHORITY_LEDGER_PATH=<caminho_compartilhado>` na origem e executar uma única vez `npm run applications:provision-authority-ledger -- --control-db-id <control_db_id> --owner <owner_origem>` antes de copiar o workspace. Um ledger já existente só pode ser reutilizado como recuperação de crash entre sua criação e o vínculo SQLite: `control_db_id`, owner, storage identity e epoch devem coincidir exatamente com a autoridade local ainda não vinculada; ledger externo/divergente ou SQLite já vinculada falham fechado. Para handoff MacBook ↔ RPi5, parar heartbeat/workers na origem e liberar o lease com `WorkspaceLease.release(owner)`. Rodar `npm run applications:doctor-concurrency`, sincronizar a mesma `career.db` e manifests, configurar `CAREER_CONTROL_DB_ID=<control_db_id>` e o mesmo `CAREER_AUTHORITY_LEDGER_PATH`. Após confirmar release/expiração, executar no destino `npm run applications:authorize-handoff -- --control-db-id <control_db_id> --owner <owner_destino>`. Sob lock do ledger, o comando incrementa o epoch de autoridade, reata a nova cópia física e audita o handoff; uma origem reiniciada relê o ledger e rejeita acquire/heartbeat por epoch/storage revogados. Copiar só a SQLite ou manter ledgers locais separados não coordena os hosts. Se a origem caiu, aguardar a expiração. Nunca apagar `career.db`, ledger, lock ou manifesto para contornar o fence.

Operação e recuperação:

```bash
npm run applications:plan -- --application-id <ID> --deliverable cv
npm run applications:run -- --application-id <ID> --run-id <RUN_ID>
npm run applications:repair -- --application-id <ID> --run-id <RUN_ID> --node <NODE_ID> --reason "<motivo>"
npm run applications:inspect-run -- --application-id <ID> --run-id <RUN_ID>
npm run applications:migrate-cellular -- --application-id <ID> --dry-run
npm run applications:provision-authority-ledger -- --control-db-id <CONTROL_DB_ID> --owner <OWNER_ORIGEM>
npm run applications:authorize-handoff -- --control-db-id <CONTROL_DB_ID> --owner <OWNER_DESTINO>
npm run applications:verify-parallel -- --fixture-dir <diretorio-temporario>
```

Para o pacote-base acionado por `processe-a-vaga`, planejar `cv` e `notion` na
mesma run com `--execution-mode serial`; cada continuação usa o mesmo
`application_id` e `run_id`, chama `applications:run --run-agent` uma vez e
para em `ready`, `running`, `awaiting_agent`, `awaiting_approval` ou `blocked`.
Somente `core_package_sealed` pode retornar `completed`; a numeração do pedido
não substitui a ordem canônica persistida.

Contrato obrigatório:
- request celular contém `application_id`, `run_id`, `node_id`, `manifest_path`, `read_allowlist` e `write_allowlist`; ausência, path cruzado ou identidade divergente bloqueia a execução
- allowlists do request são subconjuntos exatos das capabilities do manifesto; em modo celular o harness aceita somente `write_allowlist` e não une outputs legados
- handlers são callables Python sob auditoria obrigatória herdada por threads filhas: leitura de outra candidatura e escrita fora da allowlist são bloqueadas/registradas; subprocesso arbitrário ou shell falha antes do spawn, e somente scripts canônicos revisados executam após conferência dos paths. Código nativo arbitrário/`ctypes` não integra o contrato de handler celular
- em qualquer caminho celular é **proibido cair para estado global** ou chamar adapters mutáveis `configure_*`; comandos legados mantêm compatibilidade somente quando explicitamente não celulares
- contexto e retomada usam manifesto imutável, artefatos versionados e `handover_summary.json`, nunca memória de conversa ou sessão anterior
- correção usa `applications:repair` no nó bloqueado, preserva tentativas antigas e invalida apenas descendentes declarados
- o heartbeat usa pool limitado por candidatura; `analyze_fit` chama o harness app-scoped com modelo/variant selecionados e retorna `awaiting_agent`, sem bloquear por draft ausente, quando o runner estiver temporariamente indisponível
- todo draft sem vínculo com `application_id`, `run_id`, `node_id`, tentativa, fingerprint da vaga e hash do draft vai para quarentena; ausência do binding também bloqueia antes do handler. Descrição alterada, `Reprocessar` ou agente que falhou depois de escrever parcialmente também invalidam o draft antes da retomada. `Reprocessar` é consumido uma única vez em `requests/cellular_reprocess_request.json`, e os heartbeats seguintes retomam o mesmo `run_id` até o status externo mudar
- o harness bloqueia escrita não autorizada no estado global, `outputs/`, outras candidaturas e requests de controle. Para a `career.db`, compara o schema e todas as tabelas de usuário, normalizando apenas campos voláteis declarados de renovação de lease; alterações em `notion_cache`, tabela nova ou corrupção também bloqueiam
- migração não reescreve fontes nem fabrica validação; exige DOCX válido e a cadeia real do reviewer (`artifact` e `_approval_meta`), polish executado sem blockers e registry. Approval manifest adicional é aceito quando existir, mas não é inventado nem obrigatório. Receipts/manifests usam temp+fsync+replace e reconciliam o SQLite idempotentemente após crash ou arquivo truncado; evidência incompleta fica `blocked`
- projeções canônicas de source/derived são journaled antes da persistência e o SQLite só fica `validated` depois da projeção; falha restaura snapshot/publicações e restart reconcilia journal pendente antes da retomada
- a aceitação paralela exige dois subprocessos reais, fingerprints/manifests/artefatos distintos, nenhuma escrita inesperada e exclusão do nó real `sync_notion_initial` pelo `notion-write` declarado em `CellContract.resources`

Há dois tipos de interação com o Notion:

1. **Leitura como insumo de análise** — permitido quando o usuário pedir para analisar vaga(s) já cadastrada(s), calcular aderência, coletar keywords, identificar cobertura e gaps. Usar:

```bash
python3 scripts/notion_sync.py list
python3 scripts/notion_sync.py read-page <page_id> --save
python3 scripts/notion_sync.py prepare-analysis-from-page <page_id>
python3 scripts/notion_sync.py prepare-analysis-from-record <id_unico>
```

2. **Criação de registro no tracker Aplicações** — fluxo padrão só depois de a vaga ter análise concluída, `FIT_MAP` final válido e decisão explícita de prosseguir. Executar apenas quando o usuário pedir explicitamente para criar/salvar/registrar a candidatura no Notion. Usar sempre o template cadastrado e preencher, no mínimo: `Vaga`, `avaliação de aderencia claude` e `Descrição da Vaga`. A criação também deve anexar ao corpo da página a análise de aderência produzida a partir do FIT_MAP, salvo quando `--no-append-summary` for pedido deliberadamente.

```bash
python3 scripts/notion_sync.py create-from-fit-map --fit-map .career-state/applications_v2/<application_id>/fit_map.json --job-description .career-state/applications_v2/<application_id>/job_description.md
```

O template não é opcional. Para listar ou trocar o template:

```bash
python3 scripts/notion_sync.py templates
python3 scripts/notion_sync.py create-from-fit-map --fit-map .career-state/applications_v2/<application_id>/fit_map.json --job-description .career-state/applications_v2/<application_id>/job_description.md --template-id <template_id>
```

Quando `NOTION_APPLICATIONS_TEMPLATE_ID` estiver preenchido no `.env`, `create-from-fit-map` usa esse template automaticamente.

Na criação, o corpo da página deve receber:
- nota de aderência;
- dor central;
- resumo das dimensões da nota;
- gaps mitigados por reposicionamento com defesa;
- gaps ainda abertos;
- objeções do recrutador e mitigação.
- tabela/lista das 15 keywords-habilidade para ATS, com prioridade, experiência alvo, bullet sugerido e origem.
- sempre que existir um bloco de primeiro nível com texto `Pesquisa Inicial`, inserir a análise imediatamente abaixo dele; somente usar o fim da página como fallback quando esse bloco não existir.

3. **Atualização de página já existente no tracker Aplicações** — quando a vaga nasceu no Notion e o usuário pedir para registrar/devolver a análise, atualizar a mesma página em vez de criar duplicata:

```bash
python3 scripts/notion_sync.py update-from-fit-map <page_id> --fit-map .career-state/applications_v2/<application_id>/fit_map.json --job-description .career-state/applications_v2/<application_id>/job_description.md --dry-run
python3 scripts/notion_sync.py update-from-fit-map <page_id> --fit-map .career-state/applications_v2/<application_id>/fit_map.json --job-description .career-state/applications_v2/<application_id>/job_description.md
python3 scripts/notion_sync.py update-from-fit-map-record <id_unico> --fit-map .career-state/applications_v2/<application_id>/fit_map.json --job-description .career-state/applications_v2/<application_id>/job_description.md --dry-run
python3 scripts/notion_sync.py update-from-fit-map-record <id_unico> --fit-map .career-state/applications_v2/<application_id>/fit_map.json --job-description .career-state/applications_v2/<application_id>/job_description.md
```

4. **Registro ou atualização apenas da descrição extraída** — exceção deliberada para captura precoce, quando o usuário pedir "atualize a vaga ID/Notion `<número>` com a descrição extraída" ou "crie/faça/registre a vaga no Notion" antes de haver FIT_MAP:

```bash
python3 scripts/notion_sync.py update-description-record <id_unico> --job-description <arquivo_com_descricao_da_vaga> --source-url "<url>" --dry-run
python3 scripts/notion_sync.py update-description-record <id_unico> --job-description <arquivo_com_descricao_da_vaga> --source-url "<url>"
python3 scripts/notion_sync.py attach-file <id_unico> --file <arquivo> --property "<campo files>" --dry-run
python3 scripts/notion_sync.py attach-file <id_unico> --file <arquivo> --property "<campo files>"
python3 scripts/notion_sync.py create-description-record --job-description <arquivo_com_descricao_da_vaga> --company "<empresa>" --role "<cargo>" --source-url "<url>" --dry-run
python3 scripts/notion_sync.py create-description-record --job-description <arquivo_com_descricao_da_vaga> --company "<empresa>" --role "<cargo>" --source-url "<url>"
```

Use `update-description-record` quando o usuário mencionar `ID`, `Notion <número>` ou uma vaga já existente no tracker.
Use `create-description-record` somente quando o usuário quiser capturar cedo a vaga no Notion sem esperar o FIT_MAP.
Esses comandos só preenchem propriedades de intake como `Descrição da Vaga`, `Link`, empresa/cargo quando a base permitir; análise de aderência continua sendo produzida depois pelo FIT_MAP.

Variações operacionais suportadas:
- se a vaga foi colada no chat e depois o usuário pedir para registrar no Notion após a análise, usar a descrição salva em `inbox/job_descriptions/` no `create-from-fit-map`
- se a vaga foi colada no chat, o usuário abriu manualmente um template no Notion e depois pediu para atualizar pelo `ID`, usar `update-from-fit-map-record <id_unico>`; quando o registro ainda tiver apenas texto de template, o script deve selecionar automaticamente a descrição local que combina com o FIT_MAP ativo
- se a vaga nasceu no Notion com descrição parcial ou completa, usar `prepare-analysis-from-record <id_unico>` como entrada da análise e devolver o resultado para o mesmo registro com `update-from-fit-map-record <id_unico>`

O `dry-run` de update deve ser lido antes da escrita real:
- `job_description_source = saved_job_description` significa que a vaga veio do arquivo local salvo no pipeline de análise
- `job_description_source = notion_page.description` significa que a vaga veio da propriedade `Descrição da Vaga` do Notion
- `Descrição da Vaga` com conteúdo de template (`Pesquisa Inicial`, `Feedback em caso de Reprovação`) não é descrição válida; se não houver descrição local compatível, a atualização deve bloquear
- nunca usar `--allow-mismatch` para contornar descrição errada; se houver mismatch, corrigir a descrição salva, o FIT_MAP ativo ou a origem da página antes da escrita real

Essa atualização deve preencher o que a base permitir nas propriedades e anexar ao corpo da página:
- nota de aderência;
- dor central;
- resumo das dimensões da nota;
- gaps mitigados por reposicionamento com defesa;
- gaps ainda abertos;
- objeções do recrutador e mitigação.
- tabela/lista das 15 keywords-habilidade para ATS, com prioridade, experiência alvo, bullet sugerido e origem.
- sempre que existir um bloco de primeiro nível com texto `Pesquisa Inicial`, inserir a análise imediatamente abaixo dele; somente usar o fim da página como fallback quando esse bloco não existir.

Regra dura de encoding para Notion:
- todo texto enviado a propriedades ou blocos deve ser UTF-8 legível e preservar acentos, travessões e aspas corretamente
- o script deve bloquear escrita quando detectar mojibake (`Ã`, `Â`, `â€"`, `â€"`, `â€™`, `â€œ`, `â€`, `ï¿½`)
- nunca "normalizar" visualmente no improviso; corrigir o artefato de origem e reexecutar

Regras críticas:
- nunca criar ou atualizar registro no Notion apenas porque uma análise foi feita;
- escrita no Notion exige pedido explícito do usuário;
- criação em `Aplicações` sempre usa template;
- se a vaga veio de `page_id` do Notion, preferir `update-from-fit-map` sobre `create-from-fit-map`; a nota de aderência não muda essa escolha, mesmo quando o score for alto;
- se o usuário disser `Notion 218`, `vaga Notion 218` ou equivalente, resolver a página pelo campo único `ID = 218`, não pelo título visível da página;
- bloquear criação se faltar nome da vaga, nota de aderência ou descrição da vaga;
- bloquear criação se `FIT_MAP` ativo e `job_description` apontarem para cargos/vagas diferentes;
- tratar divergência de empresa como alerta, não como bloqueio duro;
- quando houver mismatch, iniciar fluxo de recuperação: `career-fit-analysis` -> `build_fit_map.py` -> `score_fit_map.py` -> `validate_fit_map.py` -> nova tentativa de criação;
- leitura pode ser usada como contexto quando solicitada.

## Respostas A Perguntas De Candidatura

Quando o usuário pedir uma resposta curta para formulário, entrevista ou pergunta eliminatória:

- responder a pergunta logo na primeira frase
- se houver gap real, declarar com clareza antes de mitigar
- usar no máximo 2 ou 3 evidências concretas, com resultado e contexto
- fechar conectando essas evidências à pergunta, sem prometer aprendizado futuro nem criar tese abstrata sobre adaptabilidade
- evitar fórmulas com cara de IA, como `minha abordagem é setor-agnóstica`, `eu faria o mesmo`, `aprendo rápido`, `guardo paralelos relevantes`
- preferir voz factual: `Não atuei diretamente em telecom. Minha experiência mais próxima foi...`

## Entrega Local

Depois da aprovação por `output-reviewer`, entregue textos na conversa e arquivos em `outputs/`. Para arquivos, informe o caminho local relativo e absoluto quando útil.
