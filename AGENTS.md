# Career Job Application System — Felipe Armel

Sistema local de candidatura executiva. Toda tarefa relacionada a vaga, CV, pitch, carta, Gupy ou networking é executada pelas skills deste projeto.

## Modo operacional ativo: dois gateways em paralelo

O estado canônico é a **coexistência** de dois bots, cada um com seu runtime:

- `vagas_bot_01` → Hermes (`candidaturas-hermes-bot.service`, container
  `hermes-vagas-bot-01`), em `/workspace/candidaturas`.
- `vagas_bot_02` → OpenCode v2 (`candidaturas-opencode-telegram.service`),
  usando o serviço compartilhado em `127.0.0.1:49374` e o projeto canônico
  `/opt/agent-projects/candidaturas`.

Os dois gateways usam tokens de Telegram diferentes e não se bloqueiam. O modo
`both` é o padrão: `python3 scripts/agent_runtime_select.py status` deve
retornar `bot_01_hermes=active`, `bot_02_opencode=active`,
`opencode_bot_health=healthy` e `coexistence=ok`. O serviço
`candidaturas-runtime` restaura `both` no boot.

`select hermes` e `select opencode` continuam existindo apenas como rollback
deliberado e são destrutivos (param o outro gateway). Nunca iniciar dois
processos para o **mesmo** bot; o token de `vagas_bot_02` pertence a um único
gateway.

No bot_02, a sessão do Telegram é a mesma sessão do OpenCode: use
`opencode attach http://127.0.0.1:49374 --dir /opt/agent-projects/candidaturas
--session <SESSION_ID>` para continuar a conversa no terminal. Não iniciar um
worker OpenCode independente para o mesmo projeto.

Os dois agentes compartilham o mesmo workspace, `control-plane/career.db`,
`.career-state/` e `outputs/`. Evite executar tarefas longas e concorrentes nos
dois bots ao mesmo tempo; runs celulares já são serializadas pelo lease do
workspace.

O agente continua seguindo `AGENTS.md`, `opencode.json` e as skills canônicas
do projeto. Esta decisão troca a interface/runtime ativo; não relaxa gates de
qualidade nem autoriza criar skills fora de `.agents/skills/`.

## Governança das skills

Fonte canônica de manutenção: `.agents/skills/{skill}/SKILL.md`.

Regra operacional:
- Para criar, corrigir, refatorar ou revisar uma skill, editar sempre `.agents/skills/{skill}/SKILL.md`
- Nunca criar uma pasta paralela de skills fora de `.agents/skills/`
- Ao citar uma skill em respostas, revisões ou instruções de manutenção, preferir sempre o caminho canônico em `.agents/skills/`

## Regra de execução obrigatória

Antes de executar qualquer skill, ler o arquivo `SKILL.md` correspondente em `.agents/skills/{skill}/SKILL.md`. Nunca executar de memória — os arquivos são atualizados com frequência.

Executar uma skill significa cumprir o workflow operacional descrito no arquivo, incluindo:
- leitura dos arquivos de referência exigidos
- geração dos artefatos intermediários obrigatórios
- execução dos scripts mandatórios
- persistência dos resultados nos caminhos definidos pela skill
- validação final do estado produzido

Se algum passo não puder ser executado:
- declarar explicitamente que a execução foi parcial ou bloqueada
- informar exatamente qual passo não foi executado
- nunca apresentar a skill como concluída

Comportamentos proibidos:
- tratar leitura de `SKILL.md` como execução
- substituir scripts obrigatórios por raciocínio textual
- afirmar conclusão sem persistir os artefatos exigidos pela skill
- encerrar com próximos passos opcionais quando o estado obrigatório da skill ainda não tiver sido produzido e validado
- preencher checklist ou bloco de validação operacional sem evidência real dos comandos executados
- presumir arquivos intermediários brutos por convenção de nome sem que tenham sido criados no runtime
- reutilizar estado ativo como se fosse análise nova quando o usuário colou uma nova vaga e a persistência inicial ainda não aconteceu
- aprovar CV em DOCX sem executar `python3 scripts/review_output.py --kind cv --artifact outputs/<cv>.docx --fit-map .career-state/applications_v2/<id>/fit_map.json --registry .career-state/applications_v2/<id>/derived/keyword_ats_registry.json --report outputs/_tmp/output_review_report.json`
- tratar inspeção do script gerador como substituto da revisão do artefato final em `outputs/`
- limpar `outputs/_tmp/` antes de o gate objetivo de revisão do CV ter aprovado o artefato final

## Ponto de entrada único

Para OpenCode e agentes locais, o ponto de entrada canônico deste projeto é `AGENTS.md`.

Ordem canônica de execução:
1. Carregar `AGENTS.md` via `opencode.json`
2. Ler `.agents/skills/career-system/SKILL.md`
3. Ler `.agents/skills/{skill}/SKILL.md` antes de executar a skill pedida

Arquivos `LOCAL_LLM_*` podem existir como documentação auxiliar para outros runtimes, mas não fazem parte do fluxo canônico do projeto e não substituem `AGENTS.md` nem nenhum `SKILL.md`.

## Roadmap vivo e planos paralelos

O backlog consolidado do projeto está em `docs/roadmap.md`. Todo plano de
implementação, correção ou migração deve ler esse arquivo antes de começar e
revisá-lo antes de encerrar. Cada tarefa deve apontar para um ID do roadmap;
itens resolvidos precisam sair de `BACKLOG` com evidência de teste/comando, e
itens que perderem sentido precisam ser marcados como `SUPERSEDED` com a
decisão que substituiu a abordagem. Nenhum plano paralelo pode deixar uma
pendência tratada apenas no texto do plano sem sincronizá-la no roadmap.

Regras de progressao para agentes locais:
- depois de ler a skill pedida, executar a proxima acao concreta antes de explicar o workflow novamente
- em respostas como `continue`, retomar do ultimo passo nao executado; nao recomeçar do passo 1 sem motivo real

## Skills disponíveis e gatilhos

| O usuário pede | Skill a executar |
|---|---|
| Analisar vaga / "como me encaixo" / colar anúncio | `intake-orchestrator` → `career-fit-analysis` |
| "Avalie a vaga em <URL>" / "analise a vaga em <URL>" quando a URL for `linkedin.com/jobs/view/...`, `linkedin.com/jobs/...` ou `linkedin.com/job/...` | `intake-orchestrator` → `career-fit-analysis` |
| "Avalie a vaga em <URL>" / "analise a postagem" / extrair vaga de post quando a URL for `linkedin.com/feed/update/...`, `linkedin.com/posts/...` ou `linkedin.com/pulse/...` | `intake-orchestrator` → `career-fit-analysis` |
| Gerar CV / currículo / adaptar CV | `intake-orchestrator` se a vaga ainda não estiver ativa → `career-fit-analysis` → `cv-generator` |
| CV geral / currículo geral / CV para sites de emprego / LinkedIn para busca ativa / competências gerais | `general-cv-optimizer` |
| Área / Especialização / Nível Hierárquico em formulário de candidatura (Pandapé, Gupy, portal equivalente) / "qual área usar nessa experiência" | `especializacao-area-cadastro` (somente depois do CV criado) |
| Pitch / FERAS / "me fale sobre você" / "Sobre" do LinkedIn | `career-fit-analysis` → `feras-pitch` |
| Apresentação Gupy / resumo Gupy / "Sobre você" no portal / pergunta comportamental do Gupy | `career-fit-analysis` → `apresentacao-gupy` |
| Carta de apresentação / cover letter | `career-fit-analysis` → `cover-letter` |
| Habilidades Mercado Livre / habilidades Gupy / resumo ATS / aplicar pelo sistema | `career-fit-analysis` → `habilidades-chave` |
| Mensagem LinkedIn / networking / contato recrutador | `networking-message` |
| Link de vaga do LinkedIn / extrair descrição completa do LinkedIn / URL contendo `linkedin.com/jobs/view/` como `https://www.linkedin.com/jobs/view/4405127989/` | `linkedin-job-extractor` |
| Link de postagem do LinkedIn divulgando vaga / extrair descrição de post / URL contendo `linkedin.com/feed/update/`, `linkedin.com/posts/` ou `linkedin.com/pulse/` | `linkedin-job-extractor` |
| Pesquisar/listar/ler vaga no Notion / consultar `Notion <número>` | `notion-transactions`; para avaliar/analisar usar `intake-orchestrator` |
| Gerar planilha `.xlsx` do Notion / exportar vagas filtradas do Notion / replicar extração de planilha com outros filtros | `notion-xlsx-export` |
| Listar vagas salvas do LinkedIn / Rastreador de vagas / minhas vagas / saved jobs / escolher URL salva para análise | `linkedin-saved-jobs` |
| Atualize a vaga ID/Notion `<número>` com a descrição extraída / preencher `Descrição da Vaga` a partir da vaga extraída | `linkedin-job-extractor` se houver URL LinkedIn pendente → `notion-transactions` |
| Crie/faça/registre a vaga no Notion a partir da descrição extraída, antes de análise/FIT_MAP | `linkedin-job-extractor` se houver URL LinkedIn pendente → `notion-transactions` |
| Mandar algo para o próprio email / deixar em draft / enviar arquivo para o email informado / email de candidatura por Gmail | `self-email-draft` |
| Vaga já identificada + "processe a vaga" / "faz tudo" / pedido end-to-end | `processe-a-vaga` |
| Colar vaga + ID Notion + URL / "analisa e registra no Notion" / "analisa e salva" como análise de entrada | `unified-job-analysis` |
| Revisar documento / "está bom?" / conferir | `output-reviewer` |
| Quais cargos combinam comigo | `career-fit-analysis` (Modo 2) |
| Posicionamento para cargo novo | `career-fit-analysis` (Modo 3) |
| Resetar estado / limpar base / reinicie / reiniciar / recomeçar do zero / estado contaminado / "quebrou o projeto" | Reset operacional: `npm run workflow:reset -- --dry-run` → `npm run workflow:reset` se confirmado |

Instrução completa de cada skill: `.agents/skills/{skill}/SKILL.md`.
Orquestração e regras globais: `.agents/skills/career-system/SKILL.md`.

## Reset operacional seguro

Use quando houver suspeita de estado contaminado, vaga ativa errada, `active_intake` apontando para arquivo inexistente,
FIT_MAP/draft de outra vaga, derivados compactos inconsistentes, ou quando o usuário pedir explicitamente para limpar a
base e recomeçar. Frases como "reinicie", "reiniciar", "limpa tudo", "resetar estado" ou "começar de uma base limpa"
acionam este fluxo.

Comandos oficiais:

```bash
npm run workflow:reset -- --dry-run
npm run workflow:reset
```

Regra operacional:
- executar primeiro `npm run workflow:reset -- --dry-run` e mostrar ao usuário o resumo do que será limpo/preservado
- executar `npm run workflow:reset` somente após pedido ou confirmação explícita do usuário
- o reset cria backup em `.career-state/reset_backups/`
- o reset limpa estado ativo, FIT_MAP/draft atuais, requests compactos, derivados e relatórios temporários em `outputs/_tmp/`
- o reset preserva histórico: `inbox/job_descriptions/`, artefatos finais em `outputs/`, registry ATS, memória v2, cache Notion, runs de agentes e mensagens Telegram
- depois do reset, a próxima ação obrigatória é iniciar novo intake canônico: `intake:linkedin-job`, `intake:notion-record`, `intake:paste`, `intake:url` ou equivalente
- nunca usar reset para corrigir um campo pequeno de draft/FIT_MAP; para correção pontual, editar o artefato e rerodar os gates correspondentes
- nunca executar reset real como fallback silencioso durante análise/CV; o reset muda o estado operacional e exige decisão explícita

## Orquestrador de intake de vagas

### Firewall de identidade (obrigatório)

Toda ação operacional por vaga exige `--application-id`. O banco canônico é
`control-plane/career.db`; `workflow_state.json`, `.career-state/fit_map*.json`
e `.career-state/derived/` são espelhos de compatibilidade e nunca podem
selecionar a vaga de execução. Para uma candidatura `<id>`, os únicos paths de
execução são `.career-state/applications_v2/<id>/...`; comandos FIT_MAP,
derived e multiagente devem receber `--application-id "<id>"`.

Toda análise de vaga começa por um comando `intake:*`, que transforma diferentes origens em um estado comum:
descrição e `active_intake` persistidos no SQLite e espelhados em
`.career-state/applications_v2/<id>/`, template local recriado, guard executado e
`next_required_step` explícito. O `workflow_state.json` raiz é somente espelho de descoberta.

Comandos oficiais:

```bash
npm run agent:evaluate-notion -- <id_unico>
npm run agent:guard -- --application-id "<id_unico>" --fingerprint "<sha256-da-descricao>"
npm run intake:notion-record -- <id_unico>
npm run intake:paste -- --company "<empresa>" --role "<cargo>" --text-file <arquivo>
cat <arquivo> | npm run intake:paste -- --company "<empresa>" --role "<cargo>" --stdin
npm run intake:linkedin-job -- --url "<url-da-vaga>"
npm run intake:linkedin-post -- --url "<url-da-postagem>" --company "<empresa>" --role "<cargo>"
npm run intake:url -- --url "<url>" --company "<empresa>" --role "<cargo>"
npm run intake:resume -- --application-id "<id_unico>"
npm run agent:evaluate-notion-local -- <id_unico>          # alias explícito do modo local/menor
```

Regra operacional:
- `intake:*` são comandos npm, não nomes de skill; a skill correspondente é `.agents/skills/intake-orchestrator/SKILL.md`
- para `Avalie vaga Notion <número>`, executar preferencialmente `npm run agent:evaluate-notion -- <número>`; este comando é compatível com modelos locais/menores e também gera o mapa local e o request compacto antes de devolver a próxima ação
- `npm run agent:evaluate-notion-local -- <número>` existe como alias explícito do mesmo modo operacional; fallback permitido: `npm run intake:notion-record -- <número>`
- após qualquer intake, executar `npm run agent:guard -- --application-id "<id_unico>" --fingerprint "<sha256-da-descricao>"` se houver dúvida, interrupção, output truncado ou tentação de fallback
- nunca executar `notion:list`, `grep`, query inventada, `.env`, `curl`, navegador ou script temporário para substituir `agent:evaluate-notion`/`intake:notion-record`
- para URL LinkedIn de vaga, executar `npm run intake:linkedin-job -- --url "<url>"`
- para URL LinkedIn de postagem, executar `npm run intake:linkedin-post -- --url "<url>" --company "<empresa>" --role "<cargo>"`
- para URL externa não-LinkedIn, executar `npm run intake:url -- --url "<url>"`; `--company` e `--role` funcionam como fallback/hint quando a página não trouxer metadados confiáveis
- para texto colado, salvar em arquivo real ou usar stdin com `intake:paste`
- depois do intake, se `next_required_step = fill_fit_map_draft`, a próxima ação é preencher `.career-state/applications_v2/<id>/fit_map.draft.json`; não entregar análise textual nem usar FIT_MAP antigo
- preencher o draft local é responsabilidade do agente: ler a skill/referências necessárias e editar o arquivo. Nunca pedir para o usuário preencher o template, abrir editor, substituir marcadores ou tratar o JSON bruto como entrega.
- em modo multiagente/local pequeno, gerar/ler o request compacto com `npm run multiagent:request -- fit-map --application-id "<id>"`; o agente deve seguir `Operational Rules` antes de editar o draft
- após qualquer edição do draft local, executar `npm run validate:fit-map:draft -- --application-id "<id>"`; se falhar, corrigir e reexecutar antes de responder ao usuário
- se o draft local ficar com JSON inválido, executar `npm run fit-map:template -- --application-id "<id>"` para resetar o template da mesma candidatura antes de continuar
- `intake:resume -- --application-id "<id_unico>"` é o comando padrão para retomar trabalho interrompido e descobrir o próximo passo; ponteiro global é apenas metadado de descoberta e nunca seleciona execução
- o JSON de saída do intake inclui `delivery_plan` para CV, FERAS, carta, habilidades e atualização no Notion
- se qualquer comando `intake:*` falhar, é proibido abrir `.env`, copiar token, montar `curl`, criar script temporário ou abrir Notion no navegador; executar `npm run intake:resume -- --application-id "<id_unico>"` e relatar o bloqueio objetivo
- se `agent:guard` retornar `allowed_next_action = fill_fit_map_draft`, a única próxima ação autorizada é preencher `.career-state/applications_v2/<id>/fit_map.draft.json`

Regra para URL externa não-LinkedIn:
- qualquer pedido de avaliação/análise/CV/fit que contenha URL fora do LinkedIn deve passar por `npm run intake:url -- --url "<url>"` antes de qualquer análise
- `intake:url` é o caminho canônico para Gupy, InHire, Ashby, Greenhouse, Lever, Workday e páginas nativas de carreira
- quando a página trouxer cargo/empresa de forma confiável, o intake pode inferir esses campos; `--company` e `--role` viram fallback, não exigência dura
- se a extração externa falhar por descrição curta, metadado fraco ou página não carregável, declarar bloqueio objetivo e pedir texto bruto da vaga
- nunca tentar analisar URL externa diretamente sem antes persistir a descrição extraída

Regra para URL de vaga LinkedIn:
- qualquer pedido de avaliação/análise/CV/fit que contenha URL `linkedin.com/jobs/view/`, `linkedin.com/jobs/` ou `linkedin.com/job/` deve executar primeiro `linkedin-job-extractor`
- qualquer pedido de avaliação/análise/CV/fit que contenha URL de postagem `linkedin.com/feed/update/`, `linkedin.com/posts/` ou `linkedin.com/pulse/` deve executar primeiro `linkedin-job-extractor`
- nunca usar ferramenta de navegador genérica, `browser_navigate`, `web_search` ou busca web para abrir/analisar vaga LinkedIn; o LinkedIn exige sessão local persistida e o caminho único é o script do projeto
- em execução automatizada, o comando padrão é `npm run linkedin:extract:authenticated -- --url "<url-da-vaga>"`; se falhar por sessão expirada, bloquear e pedir/rodar `npm run linkedin:auth` conforme `LINKEDIN_AUTH_RUNBOOK.md`
- para postagem, o comando padrão é `npm run linkedin:post:extract:authenticated -- --url "<url-da-postagem>" --company "<empresa>" --role "<cargo>"`; se a postagem trouxer link de vaga, o script delega para o extrator de vaga
- em pedidos de análise/CV/fit, preferir os wrappers de intake (`intake:linkedin-job` ou `intake:linkedin-post`), pois eles extraem, salvam, registram `active_intake`, geram o template e devolvem o próximo passo
- depois de a descrição ser extraída e salva, executar a skill solicitada sobre a vaga salva; para "avaliar/analisar vaga", executar `career-fit-analysis`
- nunca tentar analisar a URL diretamente sem antes persistir a descrição extraída

Regra para vagas salvas do LinkedIn/Rastreador de vagas:
- pedidos para listar vagas salvas, ver "minhas vagas", consultar saved jobs ou escolher uma vaga salva para análise devem executar `.agents/skills/linkedin-saved-jobs/SKILL.md`
- a skill `linkedin-saved-jobs` só identifica vagas e URLs salvas; ela não analisa aderência, não gera FIT_MAP e não substitui intake
- o comando obrigatório para listar é `npm run linkedin:saved-jobs:extract`, que abre `https://www.linkedin.com/jobs-tracker/`, usa a sessão Playwright persistida, lê a aba `Salvas` e grava `inbox/linkedin_saved_jobs.json`
- não ler `inbox/linkedin_saved_jobs.json` antigo como substituto da extração, salvo pedido explícito para consultar a última extração salva
- depois que o usuário escolher uma vaga da lista, executar `npm run intake:linkedin-job -- --url "<url-da-vaga-escolhida>"` e seguir `next_required_step`
- nunca usar `npm run linkedin:extract:authenticated` como caminho final quando o objetivo for análise/FIT_MAP de uma vaga escolhida no Rastreador de vagas; usar o wrapper de intake

## Pipeline FIT_MAP — comandos exatos

```bash
# 1. Salvar descrição da vaga colada antes do FIT_MAP
python3 scripts/save_job_description.py --company "<empresa>" --role "<cargo>" --text-file <arquivo>

# Quando o texto vier diretamente do chat/pipe
cat <<'EOF' | python3 scripts/save_job_description.py --company "<empresa>" --role "<cargo>" --stdin
<texto bruto da vaga>
EOF

# 2. Gerar draft (o agente preenche o arquivo após análise; não delegar ao usuário)
npm run fit-map:template -- --application-id "<id>"
npm run fit-map:guard -- --application-id "<id>"
npm run fit-map:status -- --application-id "<id>"
npm run fit-map:draft-summary -- --application-id "<id>"
npm run fit-map:check:extract -- --application-id "<id>"
npm run fit-map:check:map-evidence -- --application-id "<id>"
npm run fit-map:check:score-draft -- --application-id "<id>"
npm run fit-map:check:complete-draft -- --application-id "<id>"
npm run validate:fit-map:draft -- --application-id "<id>"

# 3. Canonizar, pontuar e validar
npm run fit-map:build -- --application-id "<id>"
npm run fit-map:score -- --application-id "<id>"
npm run validate:fit-map -- --application-id "<id>"
npm run fit-map:summary -- --application-id "<id>"
npm run validate:fit-map:quality -- --application-id "<id>"

# Alternativa composta preferencial quando o draft já está pronto
npm run fit-map:finalize -- --application-id "<id>"

# Diagnosticar retomada/travamento entre template, draft e FIT_MAP
npm run fit-map:status -- --application-id "<id>"
npm run fit-map:guard -- --application-id "<id>"

# 4. Registrar keywords ATS
python3 scripts/register_keywords.py --fit-map .career-state/applications_v2/<id>/fit_map.json --translation-registry .agents/skills/career-system/references/keyword_translation_registry.json
python3 scripts/register_keywords.py --fit-map .career-state/applications_v2/<id>/fit_map.json --cv outputs/<cv>.docx --translation-registry .agents/skills/career-system/references/keyword_translation_registry.json
npm run registry:summary

# 5. Opcional: reassociar a descrição da vaga usando o FIT_MAP final
python3 scripts/save_job_description.py --fit-map .career-state/applications_v2/<id>/fit_map.json --text-file <arquivo>

Observação:
- `--text-file` exige um caminho real de arquivo
- `--text-file -` não usa stdin neste projeto
- para texto pipado/colado na execução, usar `--stdin`
```

## CV em DOCX — comandos exatos

Convenção obrigatória de pontuação do CV:
- experiência: em português, período no formato `mês/ano a mês/ano` ou `mês/ano a Atual`; em inglês, use `Month YYYY to Month YYYY` ou `Month YYYY to Present`;
- cargo/empresa: `Cargo | Empresa`;
- educação/formação: `Curso: Instituição`;
- demais travessões devem ser substituídos pela pontuação sintaticamente correta
  em português do Brasil; em inglês, usar a pontuação idiomática equivalente;
- o DOCX final não pode manter travessões residuais.

```bash
npm run context:assert-active -- --application-id "<id>"      # bloqueia reuse de FIT_MAP/cv_content stale
npm run cv:build-content -- --application-id "<id>"          # gera o conteúdo scoped da candidatura
npm run cv:validate-content -- --application-id "<id>"       # valida contrato e fingerprint do cv_content
npm run cv:docx -- --application-id "<id>"                   # gera via Node.js (generate_custom_cv.js)
npm run validate:docx                                        # valida o DOCX gerado
python3 scripts/review_output.py --kind cv --artifact outputs/<cv>.docx --fit-map .career-state/applications_v2/<id>/fit_map.json --registry .career-state/applications_v2/<id>/derived/keyword_ats_registry.json --report outputs/_tmp/output_review_report.json
npm run docx:tmp:clean                                       # limpa resíduos em outputs/_tmp/

# Gate local para registrar keywords + revisar o DOCX final
npm run cv:approve -- --application-id "<id>" --artifact outputs/<cv>.docx

# Comando final obrigatório quando o CV aprovado deve ir para OneDrive/rclone
npm run cv:deliver -- --application-id "<id>" --artifact outputs/<cv>.docx # aprova e entrega via rclone somente se aprovado
```

## Artefatos compactos derivados — comandos exatos

```bash
npm run derive:cv-input-pack -- --application-id "<id>"
npm run derive:cv-content-seed -- --application-id "<id>"
npm run derive:feras-input-pack -- --application-id "<id>"
npm run derive:cover-letter-input-pack -- --application-id "<id>"
npm run derive:all-for-fit-map -- --application-id "<id>"
npm run context:validate -- --application-id "<id>"
npm run context:doctor -- --application-id "<id>"
npm run context:invalidate-stale -- --application-id "<id>"
```

Regra global para artefatos compactos:
- os arquivos derivados em `.career-state/derived/` são a primeira camada de contexto para modelos locais
- `job_description`, FIT_MAP completo e referências longas viram fallback; não leitura inicial obrigatória
- `context:assert-active` e `context:invalidate-stale` existem para impedir reaproveitamento silencioso de artefatos de outra vaga
- quando `context:doctor` marcar `oversized_outputs`, a manutenção correta é reduzir payload e não empurrar mais contexto para o agente

Regra global para CV em DOCX:
- o idioma do CV segue o idioma da descrição da vaga: descrição em inglês gera CV em inglês; descrição em português gera CV em português
- CV de vaga em inglês usa sufixo obrigatório `_en` antes da extensão e texto visível em inglês
- CV em inglês passa primeiro pelo editorial pass de inglês executivo natural definido em `.agents/skills/cv-generator/SKILL.md`; naturalidade e preservação factual vêm antes de ATS
- o `english_editorial_guard` bloqueia traduções literais e narrativa autobiográfica recorrente antes do DOCX; corrigir a fonte canônica e regenerar, sem editar o DOCX manualmente para contornar o gate
- CV de vaga em português não usa sufixo `_en` e texto visível em português
- em nenhum CV é permitido juntar experiências, cargos, promoções, fases ou escopos em uma única entrada; se houver limite de espaço, selecionar experiências separadas por aderência, nunca consolidar
- o bloco fundamental do CV é a experiência mais recente, WeHandle, iFood Diretor, iFood Head e VivaReal, com deduplicação; uma experiência futura mais recente entra sem remover WeHandle
- experiências fora do bloco fundamental, como Renault, só entram quando diretamente sustentadas pelo FIT_MAP; depois disso, preencher cronologicamente gaps superiores a 24 meses até a âncora relevante mais antiga
- na compressão para oito, preservar o bloco fundamental, remover primeiro pontes opcionais e experiências menos relevantes e aceitar gap residual de até 24 meses; ganho claro de narrativa/progressão pode superar aderência ligeiramente maior sem autorizar experiência antiga sem relação defensável
- `register_keywords.py --cv` deve rodar sobre o artefato final em `outputs/` antes do `review_output.py`
- se `review_output.py` falhar, não for executado, ou retornar `approved_for_delivery=false`, a entrega do CV conta como incompleta
- o gate do CV usa blockers e warnings: blockers impedem entrega; warnings não impedem entrega sozinhos
- política ATS top 8: `covered_exact=1,0`, `covered_similar=0,8`, `declared_gap=0`, `missing_unexplained=0`; aprovação mínima exige score >= 5,2/8 e zero `missing_unexplained`; ótimo exige >= 6,2/8
- `pt_cv_keyword_shotgun_control` é blocker em CV PT-BR quando o gate detectar cluster artificial de keywords em inglês; naturalidade humana prevalece sobre matching literal
- todo CV PT-BR passa por polimento textual obrigatório no `output-reviewer`, mesmo quando o gate objetivo aprovar de primeira; se o polimento alterar texto, regenerar DOCX, rerodar `register_keywords.py --cv` e rerodar `review_output.py`
- em modo conciso, cada experiência usa bullet 2 para posicionamento/mecanismo/caso coerente com suas keywords e bullet 3 para o resultado quantitativo; métricas repetidas, percentuais, valores financeiros e faixas `de X para Y`/`from X to Y` não podem permanecer no bullet 2
- qualquer bloco "Revisão concluída" sem `cv:approve` ou `cv:deliver` executado sobre o artefato final é inválido
- quando o agente gerar um CV final e a entrega OneDrive/rclone estiver configurada, o encerramento correto é `npm run cv:deliver -- --application-id "<id>" --artifact outputs/<cv>.docx`; `cv:approve` isolado vale apenas como gate local/diagnóstico
- `cv:deliver` deve bloquear se `cv:approve` falhar, se `approved_for_delivery=false`, se houver blocker de polimento ou se `deliver:artifact` não retornar `status=delivered`

## Entrega de artefatos via OneDrive/rclone

```bash
npm run deliver:artifact -- --file outputs/<arquivo>.docx --report outputs/_tmp/delivery_report.json --dry-run
npm run deliver:artifact -- --file outputs/<arquivo>.docx --report outputs/_tmp/delivery_report.json
```

Regra global de entrega:
- a fonte oficial continua sendo o arquivo local em `outputs/`
- a entrega para nuvem usa `rclone` com `RCLONE_ONEDRIVE_REMOTE` e `RCLONE_ONEDRIVE_DELIVERY_DIR` definidos no `.env` local de cada máquina
- o destino canonico e obrigatorio para documentos gerados e `01_armel/Curriculos/personalizados`; subpastas internas sao permitidas, mas qualquer pasta fora dessa arvore deve ser bloqueada
- MacBook e servidor Ubuntu/RPi5 usam o mesmo comando, desde que o `rclone config` tenha sido feito naquela máquina
- nunca subir configuração real do rclone, tokens ou `.env` para GitHub
- para CV, usar `cv:deliver` como caminho normal de entrega; ele reexecuta `cv:approve` e só chama rclone se o artefato final estiver aprovado
- cada entrega grava relatório em `outputs/_tmp/delivery_report.json`; sem `status=delivered` ou `dry_run_ok`, não afirmar que o upload funcionou
- células sempre passam `--report` apontando para o staging da tentativa; o relatório global acima existe apenas no fluxo não celular explícito
- `scripts/generated/` é camada legada explícita; não criar novos `.js` intermediários ali
- novos scripts temporários de geração DOCX devem ficar em `outputs/_tmp/generated_scripts/` ou em memória operacional de candidatura quando houver necessidade real de persistência técnica

## CV geral — comandos exatos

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

## Área / Especialização / Nível por experiência — catálogo de cadastro

Skill: `.agents/skills/especializacao-area-cadastro/SKILL.md`.
Script: `scripts/area_especializacao_catalog.py`.
Dados: `references/taxonomia_pandape.json` (opções do portal) e
`references/experiencias_area_especializacao.json` (catálogo por `experience_id`).

```bash
npm run areaesp:resolve -- --application-id "<id>"
npm run areaesp:add -- --application-id "<id>" --experience-id "<experience_id>" --area "<Área>" --especializacao "<Especialização>" --nivel "<Nível>" --notes "<motivo>"
npm run areaesp:validate
npm run areaesp:render
```

Regra operacional:
- a skill só roda depois que o CV da candidatura existe (`cv_content.json` + DOCX em `outputs/`); sem isso, bloquear e voltar ao `cv-generator`
- o catálogo é estável por `experience_id`: experiência já catalogada mantém sempre os mesmos valores
- `--update` só é aceito para corrigir erro comprovado, com motivo em `--notes`
- experiência nova só entra se existir no `cv_content` da candidatura informada
- preencher formulário externo e enviar candidatura continuam ações manuais; a skill devolve os valores prontos

## Gmail draft — comandos exatos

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

## Notion — comandos exatos

```bash
npm run intake:notion-record -- <id_unico>                  # entrada padrão para avaliar/analisar vaga por ID do Notion
npm run notion:list                                          # lista candidaturas
npm run notion:list-filtered -- --filter "Etapa Funil Fila Agente" # lista ao vivo com filtro nativo
npm run notion:link-record -- <id_unico>                    # resolve link por ID sem varrer cache
npm run notion:record-summary -- <id_unico>                 # alias compacto do link por ID
npm run notion:templates                                     # lista templates disponíveis
npm run notion:sweep:refresh                                 # sincroniza o snapshot local a partir do Notion e reescreve o cache consolidado
npm run notion:sweep:build-cache                             # apenas reconstrói o cache local a partir do sweep já salvo
npm run notion:memory:sync -- --refresh missing              # refresh incremental + rebuild do registry tecnico local + rebuild da memoria compacta + backfill automatico de governanca no Notion
npm run notion:memory:sync -- --refresh full                 # full sync remoto + rebuild do registry tecnico local + rebuild da memoria compacta + backfill automatico de governanca no Notion
npm run notion:create-current                                # cria página a partir do FIT_MAP ativo
python3 scripts/notion_sync.py create-description-record --job-description <arquivo.md> --company "<empresa>" --role "<cargo>" --source-url "<url>" --dry-run
python3 scripts/notion_sync.py update-description-record <id_unico> --job-description <arquivo.md> --source-url "<url>" --dry-run
python3 scripts/notion_sync.py attach-file <id_unico> --file <arquivo> --property "<campo files>" --dry-run
python3 scripts/notion_sync.py attach-file <id_unico> --file <arquivo> --property "<campo files>"
python3 scripts/notion_sync.py read-page <page_id> --save     # ler página específica
npm run notion:prepare-page -- <page_id>                     # transformar uma página existente em entrada formal para análise
npm run notion:update-page-current -- <page_id> --dry-run    # prévia da atualização da mesma página com o FIT_MAP ativo
npm run notion:update-page-current:compact -- <page_id> --dry-run # prévia compacta sem payload grande
npm run notion:prepare-record -- <id_unico>                  # resolver pelo campo ID da tabela e preparar a análise
npm run notion:update-record-current -- <id_unico> --dry-run # prévia da devolução da análise pelo ID único
npm run notion:update-record-current:compact -- <id_unico> --dry-run # prévia compacta sem blocos/payloads
npm run notion:create-current -- --dry-run --extra-artifact outputs/<arquivo>.md --extra-note "<observacao>"
npm run notion:update-record-current -- <id_unico> --dry-run --extra-artifact outputs/<arquivo>.md --extra-note "<observacao>"
```

Regra operacional padrão para vaga nova:
- `análise -> fit_map final -> decisão de prosseguir -> Notion`
- quando a vaga ainda não existir no Notion, preferir `npm run notion:create-current` depois do `FIT_MAP` final
- `create-description-record` fica restrito a captura precoce deliberada antes do `FIT_MAP`
- quando o usuário pedir para registrar outputs fora do pacote padrão, anexar `--extra-artifact <arquivo>` e/ou `--extra-note "<texto>"` na criação/atualização do Notion
- esses extras devem entrar no corpo da página como memória complementar da vaga, úteis para registrar hipóteses, listas alternativas de habilidades, outputs de outro runtime ou observações curadas

Regra para consulta conversacional de candidaturas:
- pedidos como `traga vagas com Etapa Funil Fila Agente` consultam o Notion ao vivo, sem usar cache local
- a consulta exige pelo menos um filtro e combina filtros por `E`; os campos e valores são validados contra o schema atual do Notion
- a lista retorna `ID`, cargo, empresa, `Etapa Funil`, aderência e link; responder com uma ID retornada inicia o pipeline canônico de análise dessa vaga

## Contrato da Fase 4: pacote-base e pós-processamento

`processe-a-vaga` fecha apenas o pacote-base conforme o `delivery_profile`
persistido no SQLite. Para `standard_cv`, isso significa intake, FIT_MAP
validado, CV aprovado, entrega OneDrive e Notion. Para `gupy_registration`,
significa intake, FIT_MAP validado e registro/inscrição Gupy comprovada no
Notion; CV e OneDrive não são obrigatórios, salvo pedido explícito. O estágio
`core_package_sealed` significa que o contrato do perfil foi comprovado; ele
não exige FERAS, carta ou habilidades Gupy.

Esses artefatos são pós-processamento reentrante e devem usar os serviços
SQLite-scoped com `application_id` explícito:

```text
create_post_artifact(application_id, "feras")
create_post_artifact(application_id, "gupy_skills")
create_post_artifact(application_id, "cover_letter")
list_post_artifacts(application_id)
read_post_artifact(application_id, artifact_id)
revise_positioning(application_id, changes)
```

Pós-processamento deve preservar revisões e receipts do pacote-base. Não pode
selecionar candidatura por `active_job`, `active_intake`, FIT_MAP global ou
`workflow_state.json`, nem apagar ou reabrir `core_package_sealed`.

No modo SQLite-only, uma candidatura ausente no banco deve bloquear com
`application_not_in_sqlite`; a recuperação autorizada é explícita:
`npm run applications:reconcile -- --application-id <id> --dry-run` e depois
`--apply` quando o relatório for revisado. Nunca fazer fallback silencioso para
JSON legado.

## Orquestrador automático de candidaturas

```bash
npm run applications:config
npm run applications:heartbeat -- --dry-run --max-per-run 1
npm run applications:heartbeat -- --max-per-run 3
npm run applications:agent-heartbeat -- --max-per-run 3
npm run applications:agent-heartbeat -- --max-per-run 3 --model openai/gpt-5.4 --variant medium  # override explícito opcional
npm run applications:migrate-cellular -- --application-id <ID> --dry-run
npm run applications:provision-authority-ledger -- --control-db-id <CONTROL_DB_ID> --owner <OWNER_ORIGEM>
npm run applications:authorize-handoff -- --control-db-id <CONTROL_DB_ID> --owner <OWNER_DESTINO>
npm run applications:verify-parallel -- --fixture-dir <diretorio-temporario>
npm run applications:heartbeat:install-task -- --interval-minutes 60 --max-per-run 3 --run-agent
./scripts/python.sh scripts/career_cli.py applications status --format human
./scripts/python.sh scripts/career_cli.py applications heartbeat --dry-run --max-per-run 1 --format json
./scripts/python.sh scripts/career_cli.py applications heartbeat --max-per-run 3 --format both
```

Regra operacional do heartbeat:
- `applications:agent-heartbeat` agenda células isoladas por candidatura; o modo legado não celular só pode ser acionado explicitamente com `--legacy-non-cellular`
- `max_per_run` define quantas vagas entram no lote; candidaturas diferentes podem avançar em paralelo no mesmo workspace, enquanto recursos externos declarados continuam serializados por lock SQLite
- antes de montar a fila, o heartbeat executa a manutenção local equivalente a `npm run notion:memory:sync -- --refresh missing`, salvo override explícito de manutenção
- cadência padrão de manutenção: `missing` em toda execução; `full` automático quando completar 24 execuções sem full ou 24 horas desde o último full; `--maintenance-refresh full` continua disponível como override explícito
- a manutenção padrão do heartbeat também executa backfill automático dos campos de governança do Notion; esse maintenance path é autorizado para manter o tracker como memória operacional e não depende de pedido manual por candidatura
- status de tratamento automático deve ser `Fila Agente`
- status `Reprocessar` força limpeza completa do pacote local da candidatura antes do próximo ciclo
- status final configurado para vagas processadas é `Aplicação andamento`
- automações, agentes e atualizações no Notion após análise/CV nunca podem promover `Etapa Funil` para `Aplicação Feita`; o teto automático é `Aplicação andamento`, pois a candidatura real depende da revisão e envio manual do Felipe
- antes de atualizar qualquer registro no Notion ou criar FERAS, carta ou habilidades adicionais, o agente deve conferir o `Etapa Funil` atual do registro remoto; só pode prosseguir em `Aplicação andamento`/`Aplicação Andamento`, `Fila Agente` ou `Aplicação em Análise`
- se a etapa estiver ausente ou diferente da allowlist, ou se houver dúvida sobre a persistência/ID, bloquear sem escrever/criar artefato e pedir explicitamente alteração do valor no Notion ou confirmação do ID correto
- vaga em fila sem campo `Descrição da Vaga` preenchido deve ser ignorada pelo agente e movida para `Sem descrição de vaga`
- o orquestrador detecta o idioma da descrição e grava `required_cv_language` no manifest da candidatura
- a configuração local fica em `.career-state/applications_v2/config.json`
- cada candidatura tem memória própria em `.career-state/applications_v2/<ID>/`
- o estado canônico por vaga fica em `.career-state/applications_v2/<ID>/state.json`
- o índice leve para conversa futura fica em `.career-state/applications_v2/index.json`
- o launchd apenas dispara o comando; o orquestrador local decide fila, lock, status, memória e gates
- `applications:agent-heartbeat` executa `analyze` e `generate`; render, review, polish e finalize são locais
- por padrão, o heartbeat mantém alinhados `inbox/notion/applications_sweep/`, `inbox/notion/applications_cache.json`, `.career-state/derived/keyword_ats_registry.json` e `.career-state/memory/` antes da leitura da fila
- o heartbeat aceita `--format human|json|both`; usar `both` para terminal humano e `json` para integrações/bot
- para consumo automatizado do JSON por bot/Telegram, preferir `./scripts/python.sh scripts/career_cli.py applications heartbeat ... --format json`; evitar `npm run ...` porque o próprio npm injeta banner no `stdout`
- para observabilidade diária, usar `./scripts/python.sh scripts/career_cli.py applications status --format human`
- por padrão, `active_model` e `active_variant` ficam vazios em `.career-state/applications_v2/config.json`, para que o runner use o modelo padrão configurado no agente/runtime
- `--model provider/model --variant medium` é override explícito por execução; não definir modelo fixo no projeto sem decisão deliberada
- o heartbeat não marca uma candidatura como pronta se faltar FIT_MAP, DOCX final em `outputs/`, reviewer objetivo aprovado ou `polish_review.json`
- CV PT-BR só pode ser aprovado com `outputs/_tmp/output_review_report.json` e `outputs/_tmp/polish_review.json` compatíveis
- o estágio `generate` deve ler primeiro `generation_request.json/md` e usar os packs compactos persistidos na própria candidatura como contexto primário
- no `v2`, FIT_MAP completo e `job_description.md` são fallback; não leitura inicial obrigatória do agente de geração

## Segurança e operação da orquestração celular

Regra de autoridade: deve existir **uma única cópia autoritativa do workspace** executando células. O lease SQLite diferencia o dono do workspace, não a candidatura: um mesmo dono pode processar várias candidaturas em paralelo por um **pool limitado**, mas uma segunda cópia no MacBook ou no RPi5 fica bloqueada até um handoff autorizado. A `.career-state/career.db` controla apenas a cópia local: **bancos SQLite fisicamente separados não se coordenam** e nunca devem ser apresentados como proteção cross-machine. O handoff cross-machine exige ainda `CAREER_AUTHORITY_LEDGER_PATH` apontando, nas duas máquinas, para o mesmo ledger durável em armazenamento compartilhado/sincronizado que preserve lock atômico; sem esse ledger único o comando de handoff falha fechado. O ledger é provisionado explicitamente uma única vez na origem autoritativa, antes da primeira cópia; `init_schema` não fabrica ledger ausente, e uma SQLite já vinculada por `ledger_id` não pode criar um ledger independente.

Todo entrypoint celular de produção exige `CAREER_CONTROL_DB_ID` igual à identidade persistida na `career.db` autoritativa, inclusive `applications:plan/run/repair`, heartbeat, harness e migração real. A identidade também fica vinculada ao armazenamento físico atual; uma cópia byte a byte do banco falha antes de maintenance, leitura da fila, planejamento, reserva ou execução. Cada aquisição recebe `lease_epoch` monotônico, e o commit terminal compara owner + epoch na mesma transação; uma tentativa que perdeu o fence não publica nem grava estado terminal. Cada invocação de produção recebe owner distinto, compartilhado apenas com os workers do próprio pool. Leases do workspace, do nó e dos recursos permanecem renovados durante handler, validação, publicação e commit terminal.

Handoff MacBook ↔ RPi5:
- na implantação inicial, configurar `CAREER_AUTHORITY_LEDGER_PATH` para um caminho compartilhado ainda inexistente e executar uma única vez na origem `npm run applications:provision-authority-ledger -- --control-db-id <control_db_id> --owner <owner_origem>`; um ledger preexistente só é aceito para recuperar crash entre a criação do ledger e o vínculo SQLite quando `control_db_id`, owner, storage identity e epoch coincidirem exatamente com a autoridade local ainda não vinculada; ledger externo ou divergente e banco já vinculado falham fechado
- interromper heartbeat, workers e launchd na máquina atual antes de iniciar a outra
- preferir release pelo `WorkspaceLease.release(owner)` no desligamento controlado; se o processo morreu, aguardar a expiração do lease
- executar `npm run applications:doctor-concurrency` na origem, transportar/sincronizar a mesma `career.db` com os manifests e configurar `CAREER_CONTROL_DB_ID=<control_db_id>` na máquina de destino
- configurar `CAREER_AUTHORITY_LEDGER_PATH=<caminho_compartilhado>` com o mesmo arquivo/lock nas duas máquinas; copiar apenas a SQLite ou manter dois ledgers locais não revoga a origem
- depois de confirmar que o lease da origem foi liberado ou expirou, executar no destino `npm run applications:authorize-handoff -- --control-db-id <control_db_id> --owner <owner_destino>`; sob lock do ledger, o comando incrementa o epoch de autoridade, reata a identidade à nova cópia física e grava o handoff no SQLite
- uma origem reiniciada relê o ledger compartilhado e rejeita acquire/heartbeat porque seu epoch e storage identity ficaram revogados; a troca só é segura quando esse ledger/lock realmente é comum aos dois hosts
- takeover cross-owner após expiração falha fechado sem `CAREER_CONTROL_DB_ID` compatível; com a autoridade correta, registra `prior_owner`, `prior_expires_at`, `new_owner` e horário no SQLite antes de a nova máquina trabalhar
- nunca apagar `career.db`, lock ou manifesto para forçar a troca de dono

Comandos celulares canônicos:

```bash
npm run applications:plan -- --application-id <ID> --deliverable cv
npm run applications:run -- --application-id <ID> --run-id <RUN_ID> --run-agent
npm run applications:repair -- --application-id <ID> --run-id <RUN_ID> --node <NODE_ID> --reason "<motivo>"
npm run applications:inspect-run -- --application-id <ID> --run-id <RUN_ID>
npm run applications:migrate-cellular -- --application-id <ID> --dry-run
npm run applications:provision-authority-ledger -- --control-db-id <CONTROL_DB_ID> --owner <OWNER_ORIGEM>
npm run applications:authorize-handoff -- --control-db-id <CONTROL_DB_ID> --owner <OWNER_DESTINO>
npm run applications:verify-parallel -- --fixture-dir <diretorio-temporario>
```

Regras duras:
- toda célula carrega `application_id`, `run_id`, `node_id`, `manifest_path`, `read_allowlist` e `write_allowlist`; se qualquer campo estiver ausente ou divergente, bloquear
- `read_allowlist` e `write_allowlist` só podem ser subconjuntos exatos das capabilities do manifesto imutável; o harness celular ignora outputs legados/globais
- handlers são callables Python sob auditoria obrigatória propagada às threads filhas: leitura de outra candidatura e escrita fora da `write_allowlist` são recusadas e registradas; subprocesso arbitrário/shell é fail-closed antes do spawn, e somente os scripts canônicos explicitamente revisados podem executar com paths conferidos contra as capabilities. Extensão nativa arbitrária/`ctypes` não é uma capacidade suportada para handlers celulares
- em execução marcada como celular, é **proibido cair para estado global** (`.career-state/fit_map.json`, `.career-state/cv_content.json`, workflow/derived globais) ou chamar adapters `configure_*`; não há downgrade silencioso
- compatibilidade global continua permitida somente em comandos explicitamente não celulares/legados
- o contexto entre células passa por manifesto imutável, artefatos versionados e `handover_summary.json`; conversa, sessão anterior e path global não são fonte de verdade
- reparo é local ao nó com `applications:repair`; preserve manifests/artefatos anteriores, invalide apenas descendentes declarados e retome pelo `run_id`
- o heartbeat celular agenda candidaturas distintas no pool limitado; ao chegar em `analyze_fit`, reserva a tentativa, chama o harness app-scoped respeitando `--model/--variant` e, se o agente estiver indisponível, devolve `awaiting_agent` sem bloquear por draft ausente
- todo draft sem vínculo com `application_id`, `run_id`, `node_id`, tentativa, fingerprint da vaga e hash do próprio draft é colocado em quarentena; ausência do binding também bloqueia o executor antes do handler. Mudança de descrição, `Reprocessar` e falha parcial do agente também invalidam/quarentenam o draft antes de nova tentativa. A solicitação `Reprocessar` é consumida uma única vez por `requests/cellular_reprocess_request.json`; heartbeats seguintes retomam o mesmo `run_id` até o status externo mudar, sem criar runs infinitos
- o harness compara o workspace protegido antes/depois e bloqueia escrita não autorizada no estado global, `outputs/`, outras candidaturas e requests de controle. Na `career.db`, compara o schema e todas as tabelas de usuário, normalizando apenas campos voláteis declarados de renovação de lease; mudança em `notion_cache`, tabela nova ou corrupção também bloqueia
- migração apenas inventaria e hasheia fontes legadas; só valida CV quando DOCX, reviewer real (`artifact` e `_approval_meta`), polish executado sem blockers e registry formam a cadeia real de hashes. Um approval manifest legado adicional é aceito quando existir, mas não é inventado nem obrigatório. Receipts/manifests são publicados por temp+fsync+replace e reconciliam idempotentemente o SQLite após crash ou arquivo truncado; estado desconhecido entra como `blocked`, nunca como validado
- projeções canônicas de source/derived usam journal antes da persistência e só recebem estado `validated` no SQLite depois da projeção; falha restaura o snapshot e remove publicações, e restart reconcilia journal pendente antes de retomar a tentativa
- `applications:verify-parallel` deve usar dois subprocessos reais, um SQLite compartilhado e duas candidaturas distintas, comprovando fingerprints/manifests/artefatos separados, zero escrita inesperada e exclusão do nó real `sync_notion_initial` pelo recurso `notion-write` declarado em `CellContract.resources`

Entrega e persistência por candidatura:
- a memória permanente da candidatura fica em `.career-state/applications_v2/<ID>/` até remoção manual ou rotina explícita de limpeza
- FIT_MAP canônico da candidatura: `.career-state/applications_v2/<ID>/fit_map.json`
- descrição da vaga: `.career-state/applications_v2/<ID>/job_description.md`
- packs compactos de geração: `.career-state/applications_v2/<ID>/{cv_input_pack.json,cv_content_seed.json,feras_input_pack.json,habilidades_input_pack.json}`
- FERAS: `.career-state/applications_v2/<ID>/feras_formal.md`
- habilidades Gupy: `.career-state/applications_v2/<ID>/habilidades_gupy.md`
- habilidades Mercado Livre: `.career-state/applications_v2/<ID>/habilidades_mercado_livre.md`
- conteúdo estruturado do CV: `.career-state/applications_v2/<ID>/cv_content.json`
- DOCX final aprovado: `outputs/<cv>.docx`
- logs do heartbeat: `.career-state/applications_v2/_logs/`
- `.career-state/fit_map.json` continua existindo para skills gerais, mas não é a fonte primária do heartbeat

Fluxo manual canônico de candidatura:
- o comando canônico exposto neste momento é o heartbeat
- comandos manuais por etapa e por `record_id` não fazem mais parte da superfície operacional do projeto
- quando precisarmos reabrir operação manual, ela deve nascer já no `v2`, não ser reintroduzida do sistema antigo

Regra de payload compacto para agentes:
- o agente deve ler primeiro `analysis_request.json/md`, `generation_request.json/md` ou `repair_request.json/md`
- o request define os únicos arquivos permitidos na etapa
- o request nunca pode mandar o agente “executar o pipeline completo”
- referências longas são fallback, não leitura inicial obrigatória

Condições suportadas para atualização no Notion:
- vaga colada no chat, análise concluída e decisão de seguir: usar `npm run notion:create-current`/`create-from-fit-map` com a descrição salva em `inbox/job_descriptions/`
- vaga colada no chat e template aberto manualmente no Notion: usar `npm run notion:update-record-current -- <id_unico> --dry-run`; quando a página ainda tiver texto de template, o script deve usar automaticamente a descrição salva que combina com o FIT_MAP ativo
- parte da vaga já registrada no Notion e depois análise local: usar `npm run notion:prepare-record -- <id_unico>`, executar `career-fit-analysis`, e devolver com `npm run notion:update-record-current -- <id_unico> --dry-run`

Regra para template manual:
- nunca usar `--allow-mismatch` para contornar descrição errada
- para "atualize a vaga ID/Notion <número> com a descrição extraída", usar `update-description-record <id_unico> --job-description <arquivo.md> --source-url "<url>" --dry-run` antes da escrita real
- para "crie/faça/registre a vaga no Notion" depois da análise da vaga e com `FIT_MAP` final, usar `npm run notion:create-current`/`create-from-fit-map`
- para "crie/faça/registre a vaga no Notion" a partir de uma descrição extraída e ainda sem FIT_MAP, usar `create-description-record --job-description <arquivo.md> --company "<empresa>" --role "<cargo>" --source-url "<url>" --dry-run` apenas quando o objetivo for captura precoce deliberada
- se o dry-run mostrar `job_description_source = saved_job_description`, a atualização está usando a vaga salva localmente
- se mostrar `job_description_source = notion_page.description`, a atualização está usando o texto que já está no Notion
- se a propriedade `Descrição da Vaga` ainda for apenas template e não houver descrição local compatível, bloquear e pedir/salvar a vaga antes de atualizar

Regra operacional para histórico do Notion:
- se a tarefa depender de consultar candidaturas anteriores salvas no Notion, atualizar sempre com `npm run notion:sweep:refresh` antes de usar `inbox/notion/applications_cache.json`
- motivo: pode haver edições feitas diretamente no Notion fora deste projeto
- `npm run notion:sweep:build-cache` fica restrito a reindexação local deliberada ou manutenção técnica do cache, não como passo padrão de leitura
- quando a manutencao envolver memoria historica local, usar preferencialmente `npm run notion:memory:sync -- --refresh missing`
- usar `npm run notion:memory:sync -- --refresh full` quando houver suspeita de drift maior, páginas novas não refletidas no sweep local ou necessidade de auditoria completa do espelho Notion -> cache -> derivados
- o ciclo `notion:memory:sync` deve deixar alinhados: `inbox/notion/applications_sweep/`, `inbox/notion/applications_cache.json`, `.career-state/derived/keyword_ats_registry.json` e `.career-state/memory/`
- o ciclo `notion:memory:sync` também deve gravar automaticamente os campos de governança do Notion derivados de cache, sweep e memória local; essa exceção de escrita automática vale apenas para governança e não substitui aprovação explícita para criação de página, update manual de descrição ou update de FIT_MAP solicitado ad hoc

## OpenCode local

Este repositório deve ser executado priorizando o OpenCode no diretório raiz do projeto.

Configuração local do runtime:
- `opencode.json`
- `.agents/skills/`

Regras operacionais:
- o agente padrão deve ser `build`
- instruções carregadas via `opencode.json` devem incluir `AGENTS.md`
- skills devem ser descobertas em `.agents/skills/` e lidas a partir do `SKILL.md` correspondente antes da execução
- permissões devem favorecer execução local do projeto sem depender de `settings.json` do Claude

## Camada operacional estruturada

Além dos scripts legados em `scripts/`, o projeto agora possui uma camada estruturada em:
- `src/career/schemas/` para contratos de dados
- `src/career/services/` para operações reutilizáveis
- `src/career/tasks/` para tarefas com dependências explícitas
- `src/career/workflow/` para controle de estado e bloqueio de transições inválidas
- `scripts/career_cli.py` como CLI estruturada oficial

Regra operacional:
- preferir os comandos do `package.json` ou `python3 scripts/career_cli.py ...` como entrypoint oficial
- scripts legados continuam existindo como compatibilidade técnica e suporte às services
- quando um comando oficial gravar estado de workflow, não burlar a sequência rodando manualmente uma etapa posterior sem satisfazer as pré-condições
- o workflow estruturado registra a vaga ativa por fingerprint da descrição salva; pré-requisitos de FIT_MAP devem pertencer à mesma vaga ativa, não a uma análise anterior
- preferir `npm run fit-map:finalize` quando o draft já estiver preenchido; para CV final com entrega configurada, usar `npm run cv:deliver -- --application-id "<id>" --artifact outputs/<cv>.docx`
- usar `npm run fit-map:status` quando houver dúvida sobre retomada, template com placeholders ou FIT_MAP possivelmente antigo
- usar `npm run fit-map:resume` quando `fit-map:status` indicar template com placeholders, FIT_MAP antigo ou retomada travada; executar a ação indicada sem reexplicar o workflow
- usar `npm run fit-map:guard` imediatamente após `fit-map:template` e em qualquer retomada; se retornar `guard=blocked`, a próxima ação deve ser o `required_next_command`, sem análise textual intermediária
- usar `npm run runtime:diagnose` para investigar custo operacional e `npm run memory:build` para regenerar a memória compacta local
- usar `npm run workflow:summary`, `npm run fit-map:summary`, `npm run fit-map:draft-summary`, `npm run registry:summary` e `npm run local:strict:doctor` antes de qualquer inspeção manual ampla
- usar `npm run validate:fit-map:quality` após `fit-map:finalize` quando o modelo local tiver reescrito o draft, para capturar degradação textual/semântica que schema não detecta
- usar `npm run benchmark:local-agent` para checar rapidamente se o estado ativo está saudável para modelos locais antes de continuar geração/atualização

## Política de contexto compacto

Regra global:
- artefatos intermediários grandes devem ficar em arquivos; a conversa deve conter apenas ponteiros, resumos curtos, contagens, paths e erros objetivos

Comportamentos obrigatórios:
- ler arquivos localmente e responder só com síntese curta
- nunca imprimir FIT_MAP, draft, registry ATS, cache Notion, descrição longa ou payload de validação completo
- evitar diff gigante do draft local; ao editar arquivo grande, relatar apenas que o arquivo foi persistido e validado
- para JSON, usar projeções pequenas (`jq`/campos específicos) ou comandos compactos do projeto; não usar `cat` em artefatos grandes
- quando validar, retornar apenas `passed/failed`, contagens, score/path e erros objetivos
- para Notion por ID, usar `npm run notion:link-record -- <id_unico>` ou scripts canônicos por ID; não varrer `applications_cache.json`/`applications_sweep` com `grep -r`
- para dry-run de atualização Notion em modelos locais, preferir `npm run notion:update-record-current:compact -- <id_unico> --dry-run`
- limitar saída de comandos; se um comando gerar output grande, rerodar com modo compacto ou projeção seletiva

Comportamentos proibidos:
- colar JSON completo do FIT_MAP ou do draft na conversa
- colar diff completo de reescrita de FIT_MAP/draft
- usar `grep -r`/`rg` amplo em `inbox/notion`, `.career-state`, `outputs` ou `.agents` sem filtro e limite estrito
- usar leitura de cache local como substituto para comando canônico de Notion por ID
- tratar output truncado como evidência completa

## Camada multiagente local

### Porta de entrada harness

Contrato de interface:
- o usuario interage sempre por mensagem em linguagem natural; nunca precisa conhecer ou digitar comandos de terminal
- comandos `npm`, Python e scripts sao detalhes internos executados pelo agente ou pelo supervisor
- menus apenas sugerem intencoes conversacionais; selecionar uma opcao deve executar a acao ou pedir somente o dado faltante
- respostas como ID, URL, numero de opcao ou texto de vaga devem retomar o contexto conversacional pendente
- nunca responder ao usuario com "execute este comando" quando a interface puder executar o passo internamente
- uma resposta de menu, ajuda ou resumo nao conta como execucao de workflow

Toda integracao conversacional nova deve usar:

```bash
npm run harness -- --message "<mensagem>" --channel <cli|telegram|codex|opencode>
npm run harness:route -- --message "<mensagem>" --channel <canal>
```

Regras:
- `HarnessSupervisor` e a porta de entrada unica para classificar e despachar trabalho criativo
- cada especialista roda em processo novo e recebe primeiro um request compacto versionado
- `applications:agent-heartbeat`, `agent:evaluate-notion` e `agent:maestro` permanecem como aliases compativeis, mas delegam ao supervisor
- runs automaticos ficam em `.career-state/applications_v2/<ID>/requests/<run_id>/`
- requests manuais ficam em `.career-state/agent_requests/runs/<request_id>/`
- Gmail exige aprovacao persistida em `.career-state/approvals/`
- Notion continua usando pending action e trilha de aprovacao persistida, mas a escrita real pode autoexecutar quando a policy local permitir e o pedido do usuario ja for explicitamente criar/atualizar/salvar no Notion
- Telegram usa `scripts/telegram_harness_adapter.py`; configuracao Hermes esta em `TELEGRAM_HARNESS_RUNBOOK.md`
- runners suportados: `hermes`, `opencode` e `codex`; Codex deve usar sessao `--ephemeral`
- o heartbeat possui lock exclusivo e deve bloquear execucoes concorrentes
- escrita fora dos outputs permitidos bloqueia a run

### Manutenção canônica controlada

O agente pode propor correções reais no código canônico quando uma falha de
manutenção estiver comprovada, inclusive em `src/`, `.agents/skills/` ou
`hermes-src/`. A restrição de mount somente leitura dos containers não é uma
proibição de correção: o agente deve criar um patch revisável no host, dentro
do pedido de manutenção, e nunca editar o DOCX, FIT_MAP, registry ou SQLite
para mascarar um gate.

Fluxo obrigatório:

```bash
npm run maintenance:request -- --objective "<causa e correção>" --allow-path src/<arquivo> --spec '{"requirements":[{"id":"REQ-1","text":"<critério verificável>"}]}' --evidence '{"observed":"<falha reproduzida>"}' --requester-profile codex --roadmap-id MAINT-XXX
npm run maintenance:apply -- --patch <patch.diff> --request <request.json>
npm run maintenance:apply -- --patch <patch.diff> --request <request.json> --apply
```

O primeiro `maintenance:apply` é sempre dry-run. O `--apply` só pode ser
usado para paths canônicos previamente allowlisted; paths de `outputs/`,
`.career-state/`, `control-plane/` e artefatos de candidatura são rejeitados.
Depois da aplicação, executar os testes e os gates da área afetada antes de
reiniciar o bot. A sessão continua resolvendo `application_id` pelo SQLite;
o ID interno não deve ser solicitado ao usuário quando houver vínculo de
sessão válido.

O fluxo manual também pode operar por maestro determinístico e agentes especialistas de escopo curto.

Comandos oficiais:

```bash
npm run agent:maestro
npm run agent:maestro -- fit-map
npm run agent:maestro -- cv
npm run agent:maestro -- cover-letter
npm run agent:maestro -- feras
npm run agent:maestro -- notion-update
npm run agent:maestro -- email-draft
npm run agent:maestro -- linkedin
npm run agent:evaluate-notion -- <id_unico>
npm run agent:evaluate-notion-local -- <id_unico>          # alias explícito
npm run multiagent:runbook
npm run multiagent:local-model-map
npm run multiagent:request -- fit-map --application-id "<id_unico>"
npm run multiagent:request -- cv --application-id "<id_unico>"
npm run multiagent:request -- cover-letter --application-id "<id_unico>"
npm run multiagent:request -- feras --application-id "<id_unico>"
npm run validate:workspace-clean
```

Regras operacionais:
- para modelos locais/menores, `npm run agent:evaluate-notion -- <id_unico>` já gera `.career-state/agent_requests/local_model_map.md` e o request compacto `fit-map`; o agente deve ler esses arquivos antes de editar o draft
- o maestro decide o próximo passo, grava requests compactos em `.career-state/agent_requests/` e bloqueia improvisos
- agentes especialistas devem ler primeiro o request correspondente e só operar nos arquivos/comandos permitidos
- `fit-map-agent` continua focado em preencher `.career-state/applications_v2/<id>/fit_map.draft.json`; a finalização canônica (`validate_draft -> build -> score -> validate -> register_keywords`) é executada pelo harness quando `harness.fit_map.auto_finalize=true`
- `cv-agent` gera conteúdo/DOCX e deve rodar `context:assert-active`, `cv:build-content`, `cv:validate-content` e então encerrar com `npm run cv:deliver -- --application-id "<id>" --artifact outputs/<cv>.docx` quando a entrega OneDrive/rclone estiver configurada; `cv:approve` isolado é apenas gate local/diagnóstico
- `cv-agent` usa `.career-state/applications_v2/<id>/derived/cv_input_pack.json` e `cv_content_seed.json` como contexto primário; referências longas só entram como fallback
- `cover-letter-agent` usa `.career-state/applications_v2/<id>/derived/cover_letter_input_pack.json` como contexto primário e persiste primeiro `.md`; PDF/entrega vêm depois, se pedidos
- `feras-agent` usa `.career-state/applications_v2/<id>/derived/feras_input_pack.json` como contexto primário e persiste primeiro o artefato local em `outputs/`
- `notion-agent` sempre prepara dry-run primeiro e grava a pending action; a escrita real pode ser executada automaticamente pelo harness quando a policy `harness.approvals.notion_write=explicit_request` estiver ativa e o pedido do usuário já autorizar a escrita
- `email-agent` no modo Harness/celular só cria draft real após aprovação persistida do supervisor; na sessão direta, cria o rascunho por padrão após a revisão textual e pede apenas a decisão de envio; nunca envia email
- `linkedin-agent` usa apenas scripts locais autenticados; nunca browser/web_search genérico
- todo request especialista deve trazer `Operational Rules`; se o agente ler o request e ignorar essas regras, tratar como execução parcial/stall
- `fit-map-agent`: se o draft tiver placeholders, deve editar o arquivo; não pode imprimir template bruto nem pedir ao usuário para preencher
- `fit-map-agent`: se o request indicar `Current FIT_MAP.matches_active_job = false`, o FIT_MAP ativo é antigo e não pode ser reutilizado
- `fit-map-agent`: depois de editar, deve rodar `npm run validate:fit-map:draft`; se o JSON quebrar ou a validação falhar, deve corrigir antes de responder
- `fit-map-agent` em sessão direta Hermes/OpenCode/Codex fora do `HarnessSupervisor`: análise de vaga não termina no intake nem na validação do draft; depois de `validate:fit-map:draft` passar, executar `npm run fit-map:finalize`, `npm run fit-map:summary` e `npm run validate:fit-map:quality`, então apresentar nota oficial e menu de próximos passos
- quando o usuário pedir `avalie/análise a vaga <número>` após listar vagas salvas do LinkedIn, resolver a URL em `inbox/linkedin_saved_jobs.json`, executar `npm run intake:linkedin-job -- --url "<url>"` e continuar imediatamente até o FIT_MAP final; não pedir nova confirmação para "prosseguir"
- `cv-agent`: não pode entregar apenas texto; deve produzir DOCX em `outputs/`, validar DOCX e rodar `cv:deliver` no artefato final quando a entrega OneDrive/rclone estiver configurada
- `notion-agent`: deve bloquear mismatch, template vazio sem descrição local ou mojibake; se a policy local não autorizar autoexecução, a escrita real continua proibida sem aprovação explícita depois do dry-run
- `email-agent`: deve rodar revisão textual antes de abrir o rascunho, validar destino, assunto, corpo e anexos, criar o rascunho por padrão na sessão direta e pedir apenas a decisão de envio; nunca pergunta remetente e nunca envia automaticamente
- `linkedin-agent`: deve persistir a descrição e confirmar `active_intake`; se a sessão expirar, usa `linkedin:auth`, não navegador/busca genérica
- criação de arquivos temporários na raiz como `gen_*.py`, `generate_*fitmap*.py`, `create_draft.py`, `create_drafi.py` ou `tmp_*.py` é bloqueio operacional

## Validação da estrutura oficial

Antes e depois de qualquer manutenção estrutural, mudança em skills ou saneamento do projeto, executar:

```bash
npm run validate:structure
```

Essa validação deve falhar se houver caminhos legados, pastas paralelas de skill, estado local paralelo ou instaladores antigos de skills fora de `.agents/skills/`.

Ela tambem deve falhar se a skill `career-fit-analysis` ou qualquer documentacao operacional voltar a documentar um fluxo ambiguo para salvar a vaga antes do FIT_MAP.

## Checklist anti-loop para benchmarking

Ao avaliar modelos locais neste projeto, usar este criterio minimo:
- apos carregar a skill, deve haver acao concreta em ate 1 resposta
- nao pode haver mais de 1 resposta consecutiva apenas reenumerando o workflow
- deve haver leitura de referencia ou persistencia da vaga em ate 2 respostas
- `continue` deve retomar o ultimo passo nao executado, sem resetar a analise inteira
- o agente nao pode declarar nota final antes de `npm run fit-map:score`
- antes de preencher o draft local, não escrever subtotais nem nota final na conversa; classificar os itens diretamente no draft
- depois de salvar a vaga e ler as referencias obrigatorias, deve ir direto para `npm run fit-map:template`
- se o template já existe e ainda tem placeholders, rodar `npm run fit-map:resume -- --application-id "<id>"`; a ação seguinte deve preencher o draft local ou declarar bloqueio real
- se `npm run fit-map:guard` retornar `blocked=true`, qualquer resposta subsequente sem edição do draft conta como falha de benchmark
- em sessão local direta, `stalled=true` também inclui parar após intake, extração LinkedIn, `fit-map:template`, `agent:guard`, leitura de request ou `validate:fit-map:draft` sem produzir `fit_map.json` final validado e menu de próximos passos
- logs suspeitos devem ser avaliados com `python3 scripts/diagnose_session_stall.py <session.md>`; `stalled=true` significa execução parcial

## Paths locais

| Recurso | Caminho |
|---|---|
| Referências canônicas | `.agents/skills/career-system/references/` |
| Memória canônica por candidatura | `.career-state/applications_v2/<ID>/` |
| Estado canônico por candidatura | `.career-state/applications_v2/<ID>/state.json` |
| FIT_MAP canônico por candidatura | `.career-state/applications_v2/<ID>/fit_map.json` |
| FIT_MAP legado / espelho somente leitura | `.career-state/fit_map.json` |
| Workflow legado / espelho somente descoberta | `.career-state/workflow_state.json` |
| Derivados legados / espelho somente leitura | `.career-state/derived/` |
| Vagas coladas / salvas | `inbox/job_descriptions/` |
| Outputs entregues | `outputs/` para DOCX final e logs |
| Temporários DOCX | `outputs/_tmp/` (gitignored, limpar com `npm run docx:tmp:clean`) |
| Scripts | `scripts/` |
| Pacote estruturado | `src/career/` |
| Scripts DOCX | `scripts/docx/` (`generate_custom_cv.js`, `validate_docx.py`, `convert_pdf.sh`) |

## Notion — integração exclusiva via scripts

Toda interação com o Notion é feita exclusivamente via `scripts/notion_sync.py` e `scripts/notion_query.py`. Ferramentas MCP de Notion (`notion-fetch`, `notion-search`, `notion-update-page`, `notion-create-pages` e similares) são **proibidas** neste projeto — independente do motor de IA em uso.

Notion tem skill operacional própria: `.agents/skills/notion-transactions/SKILL.md`. Essa skill é uma camada de workflow; a implementação continua exclusivamente nos scripts locais. Não procurar, carregar nem inventar skills como `notion-query`, `notion-cli-fallback`, `notion-create-description`, `notion-update-record` ou equivalentes.

Também é proibido consultar `.env`, copiar `NOTION_TOKEN`, montar `curl` manual ou chamar a API pública do Notion diretamente. Os scripts locais carregam a configuração e resolvem diferenças de API, data source, propriedades e template.

Motivo: o projeto precisa operar com o mesmo canal de acesso ao Notion, independente de modelo ou runtime, para garantir rastreabilidade e consistência.

Criação no Notion exige pedido explícito do usuário e usa sempre o template cadastrado.
Para vaga nova, o fluxo padrão é criar no Notion somente depois de análise concluída e `FIT_MAP` final válido; criação só com descrição é exceção deliberada de captura precoce.
Na criação por `create-from-fit-map`, além das propriedades, o corpo da página deve receber a análise de aderência do FIT_MAP (nota, dor central, resumo das notas, gaps, objeções e defesas, e tabela/lista das 15 keywords-habilidade para ATS), inserida abaixo de `Pesquisa Inicial` quando esse bloco existir.

Atualização de uma página já existente no Notion também exige pedido explícito do usuário, exceto no maintenance path de governança (`notion:memory:sync`, heartbeat e backfill automático), que pode escrever somente os campos de governança autorizados para manter o tracker como memória operacional. Quando a vaga nascer no Notion, preferir atualizar a mesma página via `update-from-fit-map` em vez de criar uma duplicata.
Quando o usuário referenciar `Notion <número>`, tratar esse número como o valor do campo único `ID` da tabela e resolver a página correspondente antes de ler ou atualizar.
Todo texto devolvido ao Notion deve permanecer em UTF-8 legível. Nunca enviar ou aceitar como pronto texto com sinais de mojibake como `Ã`, `Â`, `â€“`, `â€”`, `â€™`, `â€œ`, `â€` ou `ï¿½`; corrigir a origem e repetir o comando.

## Regras que nunca mudam

- Nunca inventar dados, números, experiências ou certificações
- Nunca afirmar responsabilidade total por P&L — usar alavanca operacional real
- Inglês: sempre "Avançado" — nunca "Fluente"
- Espanhol: nunca incluir como competência
- VivaReal CS: sempre "arquiteto da área" — nunca "gestor de CS"
- Fill rate: pertence à Trifil — nunca atribuir à VivaReal
- wehandle: sempre em minúsculas nos documentos finais
- Movimento iFood → wehandle: apresentar pelos fatos (escopo, time, resultado) — nunca por justificativa motivacional
- BSP em português: "MBA Corporate Strategy: BSP Business School São Paulo"
- FAAP em inglês: "Postgraduate Certificate in Applied Artificial Intelligence for Business: FAAP (expected May 2027)"
- BSP em inglês: "Postgraduate Certificate in Corporate Strategy: BSP Business School São Paulo (2017)"
- Em qualquer CV, a formação da FAAP deve aparecer antes da BSP.
- Tom: factual, direto, primeira pessoa real — sem linguagem de coach, frases de efeito ou formulário de RH
- Respostas a perguntas de candidatura devem responder de forma direta, com defesa curta e fatos verificáveis. Evitar encerramentos genéricos como “aprendo rápido”, “minha abordagem é setor-agnóstica” ou hipóteses amplas do tipo “eu faria o mesmo”.
- `output-reviewer` roda obrigatoriamente após toda skill de produção, antes de entregar qualquer documento

## Números críticos — nunca alterar

| Empresa | Métrica | Valor |
|---|---|---|
| wehandle | Margem bruta | 15% |
| wehandle | Custo por atendimento | R$4,14 → R$3,61 (−13%) |
| iFood | Saving simulador | R$70MM/ano |
| iFood | Budget OPEX logístico | R$300MM/ano |
| iFood | Cobertura geográfica | 400 → 800 cidades |
| VivaReal | Conversão SDR inbound | 18% → 50% |
| VivaReal | Área de CS | 91 pessoas |
| Trifil | Redução de GGF | R$8MM |
