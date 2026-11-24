# RUNTIME-035 — Loop Gauntlet e QA

Data: 2026-09-10

## Diagnóstico

O workspace estava governado por `AGENTS.md` como modo `vagas_bot_01` direto,
mas `.agents/skills/processe-a-vaga/SKILL.md` ainda descrevia a rota celular
serial como caminho obrigatório para `processe a vaga`. O CLI também não tinha
um guard de modo antes de `applications:plan`, `applications:run` e
`applications:repair`. Assim, uma execução direta podia criar ou retomar uma
run celular e expor bloqueios de permissão de `application_alias_index.json`,
`session_registry.json` ou `CAREER_CONTROL_DB_ID`, mesmo quando o pacote direto
de CV/Notion era a rota autorizada.

## Correção aplicada

- Criado `src/career/services/runtime_mode.py`.
- `CAREER_RUNTIME_MODE=direct` e o perfil `vagas_bot_01` bloqueiam mutações
  celulares com o erro estável `direct_runtime_cellular_route_disabled`.
- `CAREER_RUNTIME_MODE=cellular` é a única autorização explícita para o
  executor celular.
- O guard é executado antes de abrir o banco, criar run, adquirir lease ou
  construir `CellExecutor`.
- `processe-a-vaga` agora prescreve a rota direta scoped; a rota celular é
  descrita apenas como implantação separada e explícita.
- Os dois compose canônicos declaram `CAREER_RUNTIME_MODE: direct`.
- O `bot02` não foi iniciado nem selecionado.

## RED/GREEN

Comando RED antes da implementação:

```text
scripts/python.sh -m pytest -q tests/test_runtime035.py
7 failed
```

Falhas reproduziram a ausência do módulo de modo e a skill ainda celular.

Após a implementação:

```text
scripts/python.sh -m pytest -q tests/test_runtime035.py tests/test_skill_contracts.py
14 passed
```

## Loop gauntlet no bot01

Dentro de `hermes-vagas-bot-01`, como UID `10000`, foram executadas cinco
rodadas de cada mutação celular acidental:

| Ação | Rodadas | Resultado |
|---|---:|---|
| `applications:plan` | 5 | `5/5` bloqueadas pelo guard |
| `applications:run` | 5 | `5/5` bloqueadas pelo guard |
| `applications:repair` | 5 | `5/5` bloqueadas pelo guard |

Antes e depois do gauntlet havia `831` linhas em `application_runs`. As três
famílias de IDs de teste não criaram nenhuma linha e nenhum diretório scoped
`runtime035-*` foi criado. A run histórica
`run_ea90652f502a41988045f6073ab2eaa3` permaneceu preservada, sem retomada.

## QA

Passaram:

- `npm run validate:structure`
- `npm run runtime:verify -- --strict` no host e dentro do bot01 (`blockers=[]`)
- `scripts/python.sh -m py_compile ...`
- `git diff --check`
- smoke no container: perfil `vagas_bot_01`, modo `direct`, UID `10000`
- `docker ps`: somente `hermes-vagas-bot-01` entre os bots de vagas

A suíte completa terminou com `979 passed, 2 failed, 1 warning`. As duas falhas
são as expectativas históricas de paridade/max_turns do `bot02` em
`tests/test_bot02_profile_context.py` e `tests/test_runtime_skill_precedence.py`;
elas já existiam antes desta correção, são incompatíveis com o modo bot01
direto/RUNTIME-033 e não envolvem os arquivos alterados pelo RUNTIME-035. O
resultado focado do item está verde.
