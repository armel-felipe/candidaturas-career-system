---
name: apresentacao-gupy
description: >
  Gera a apresentação/resumo pessoal de Felipe Armel para o campo livre de
  portais Gupy (e similares, como Indeed e LinkedIn Easy Apply) e respostas
  para perguntas comportamentais do processo. Texto em primeira pessoa, bloco
  único fluido, inspirado no FERAS mas sem rótulos F/E/R/A/S, com cobertura das
  keywords-habilidade do FIT_MAP. Use quando o usuário pedir "apresentação
  Gupy", "resumo Gupy", "texto para o Gupy", "Sobre você", "faz a apresentação
  entre X e Y caracteres", "resposta para pergunta do Gupy" ou equivalente.
  Requer FIT_MAP ativo; sem FIT_MAP, executar career-fit-analysis antes.
---

# Apresentação Gupy

## Governança

Manutenção canônica: `.agents/skills/apresentacao-gupy/SKILL.md`.

Leia também `../career-system/SKILL.md`. Esta skill é separada de `feras-pitch`:
o FERAS cobre pitch oral e seção "Sobre" do LinkedIn; esta skill cobre o campo
livre do Gupy e as perguntas comportamentais do processo seletivo.

Pré-requisito: candidatura resolvida por `application_id` e FIT_MAP validado no
SQLite scoped (`.career-state/applications_v2/<id>/fit_map.json`). Nunca usar
`active_job`/`active_intake`/`.career-state/fit_map.json` para escolher a vaga.
Ao final, acionar `output-reviewer` antes de exibir ao usuário.

## Formatos

1. Apresentação geral (850 a 1.200 caracteres): campo livre "Apresentação" ou "Sobre você". Parágrafo único fluido.
2. "Descreva suas experiências" (800 a 950 caracteres): responde direto à pergunta sobre experiências alinhadas aos requisitos.
3. Perguntas comportamentais (500 a 800 caracteres): "conte uma situação em que...". Resposta fluida, sem rótulos STAR explícitos.

O range declarado pelo usuário vence o padrão da skill.

## Estrutura do texto

- Primeira pessoa desde a primeira palavra. Abrir com "Sou" ou "Tenho", nunca com "Formação em" ou "Profissional com".
- Parágrafo único: sem rótulos F/E/R/A/S, sem barras, sem separadores visíveis, sem títulos.
- Abertura: formação + tese central (1 frase).
- Meio: experiências mais aderentes à dor central do FIT_MAP, cada uma carregando keyword + número defensável, na empresa dona da evidência (`experiencia_alvo`).
- Fechamento: nomear a empresa-alvo e o cargo, dizendo o que busca agregar.
- Iterar até cair exatamente no range; não pedir feedback sobre versão preliminar.

## Cobertura de keywords

- Cobrir as `keywords_habilidade_ats` do FIT_MAP, priorizando as top 8.
- Em PT-BR, cobertura é por equivalente canônico do
  `.agents/skills/career-system/references/keyword_translation_registry.json`
  (`pt_br_preferred` → `pt_br_alternatives` → `accepted_variants`), não por
  cravar o termo em inglês na prosa.
- Manter em inglês apenas o que é natural no mercado brasileiro: `S&OP`,
  `forecast`, `roadmap`, `SQL`, `Power BI`, `Business Intelligence`.
- Keyword com `origem = gap sem cobertura` não é forçada; sai do texto e entra
  no bloco de auditoria com a justificativa. Cobertura parcial auditada vale mais
  que 15/15 inventado.
- Resolver os equivalentes das keywords antes de escrever a prosa, não depois.

## Tratamento de gap e transição

- Gap setorial não se nega nem se nomeia como fragilidade. O que a base não tem
  fica fora do texto, sem "não tenho experiência em X" e sem "equivalente a X".
- Posicionar pelo que se entrega com evidência: mecanismo real + empresa + número.
- Quando o usuário pedir explicitamente para sinalizar intenção de transição,
  declarar a transição como decisão deliberada na abertura e construir um
  parágrafo-ponte com mecanismo real e número, nunca com analogia vaga.
- Proibido rótulo de adaptabilidade: "aprendo rápido", "setor-agnóstico",
  "minha abordagem se aplica a qualquer setor", "isso conta como".

## Tom

- Primeira pessoa factual. Um executivo sênior conta o que fez com precisão e confiança.
- Proibido: frases de efeito, autoproclamação, linguagem de coach, justificativa de gap.
- Sem travessão (em dash ou en dash). Usar vírgula, dois-pontos, ponto e vírgula ou ponto.
- Sem emoji.

## Números e narrativas protegidas

Validar todo número contra `perfil_restricoes.md`:
- wehandle: margem bruta 15%; custo por atendimento R$4,14 para R$3,61.
- iFood: saving R$70 milhões/ano; budget R$300 milhões/ano; 400 para 800 cidades.
- Trifil: fill rate e OTIF pertencem à Trifil; GGF -R$8 milhões.
- VivaReal: arquiteto da área de CS, nunca gestor de CS.
- Nunca afirmar P&L total; usar alavanca operacional real.
- Inglês sempre "avançado", nunca "fluente". Nunca incluir espanhol.
- BSP em PT: "MBA Corporate Strategy pela BSP Business School São Paulo".
- wehandle sempre em minúsculas.

## Perguntas comportamentais

- Fluida, sem rótulos. Contexto (1 frase), ação estruturada (2-3 frases), resultado numérico (1-2 frases).
- Sempre nomear a empresa onde a situação ocorreu. Nunca usar placeholder de valor.
- Tom de diretor: "Estruturei", "Criei", "Liderei", não "aprendi" ou "participei".
- Fechar com pelo menos um número defensável.

## Persistência e entrega

- Persistir a apresentação em `.career-state/applications_v2/<id>/gupy_apresentacao.md` (texto puro).
- Quando o pós-processamento estiver disponível, registrar via
  `create_post_artifact(application_id, "gupy_skills")`.
- Entregar: (1) o texto pronto para colar, apenas o texto; (2) tabela de
  auditoria das keywords com coberto/não coberto, em mensagem separada;
  (3) bloco "Keywords relevantes não usadas" com justificativa; (4) contagem de
  caracteres confirmando o range.

## Auditoria antes de entregar

- [ ] Texto no range solicitado (padrão 850 a 1.200)
- [ ] Primeira pessoa desde a abertura
- [ ] Cobertura das top 8 keywords, com as demais quando couberem sem forçar
- [ ] Números validados contra `perfil_restricoes.md`
- [ ] Narrativas protegidas respeitadas
- [ ] Sem coach, sem justificativa de gap, sem travessão, sem emoji
- [ ] Fechamento nomeia empresa e cargo
- [ ] Arquivo persistido em `.career-state/applications_v2/<id>/gupy_apresentacao.md`
- [ ] `output-reviewer` executado antes de exibir

## Regras críticas

- Nunca abrir em terceira pessoa.
- Nunca transformar a apresentação em lista de keywords em inglês.
- Nunca cortar número nem keyword para caber no range; cortar adjetivo e contexto redundante.
- Nunca usar texto de uma vaga em outra candidatura.
- Nunca declarar entrega sem persistir o artefato e executar o `output-reviewer`.
