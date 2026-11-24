# Runtime Telegram: Hermes (bot_01) e OpenCode v2 (bot_02)

## Estado atual

Os dois gateways rodam em paralelo, cada um com seu bot do Telegram:

| Bot | Runtime | Serviço |
|---|---|---|
| `vagas_bot_01_armel_bot` | Hermes | `candidaturas-hermes-bot.service` (container `hermes-vagas-bot-01`) |
| `vagas_bot_02_armel_bot` | OpenCode v2 | `candidaturas-opencode-telegram.service` |

O conector antigo (`opencode-telegram-connector.service`, projeto
`Tah10n/opencode-telegram-connector`) falava a API v1 do OpenCode e foi
substituído por `@grinev/opencode-telegram-bot`, que suporta o servidor v2
nativamente. A unit antiga continua instalada, desabilitada, apenas como
rollback histórico.

## Verificar

```bash
candidaturas-runtime status
systemctl status candidaturas-hermes-bot candidaturas-opencode-telegram
curl -s http://127.0.0.1:3100/health
```

Resultado esperado:

```text
bot_01_hermes=active
bot_02_opencode=active
opencode_bot_health=healthy
coexistence=ok
```

O serviço `candidaturas-runtime` restaura o modo `both` no boot. Não há mais
exclusão mútua entre Hermes e OpenCode: os tokens de Telegram são diferentes e
a unit do Hermes não declara `Conflicts=` contra a unit do bot_02.

## Como o bot_02 se conecta ao OpenCode

- Serviço compartilhado do OpenCode v2 em `http://127.0.0.1:49374`.
- Autenticação HTTP Basic: usuário `opencode`, senha obtida com
  `opencode service get password` (ou `~/.config/opencode/service.json`).
- Configuração do bot em `/etc/candidaturas-opencode-telegram.env` (modo
  `0600`), carregada pela unit como `EnvironmentFile`.
- Código instalado em `/opt/agent-services/node-v24.19.0` (npm global com
  prefixo), executado por `opencode-telegram start` sob Node 24.

A sessão criada ou selecionada no Telegram é a mesma sessão do OpenCode. Para
continuar no terminal:

```bash
opencode attach http://127.0.0.1:49374 --dir /opt/agent-projects/candidaturas --session <SESSION_ID>
```

O bot lista sessões, modelos, comandos e skills do próprio servidor; não existe
mais o conceito de "alias de projeto" do conector antigo.

## Logs

```bash
journalctl -u candidaturas-opencode-telegram -f
tail -f /root/.config/opencode-telegram-bot/logs/bot-$(date +%F).log
```

O bot também expõe `GET /health`, `/health/live` e `/health/ready` em
`127.0.0.1:3100`.

## Rollback para Hermes puro

Somente quando for intencional parar o bot_02:

```bash
candidaturas-runtime select hermes
```

Isso para `candidaturas-opencode-telegram.service` e mantém apenas o Hermes. O
retorno ao padrão é `candidaturas-runtime select both`.

## Recuperação

- `coexistence=degraded`: verifique `systemctl status` das duas units e
  `curl -s http://127.0.0.1:3100/health`.
- `opencode_bot_health=unhealthy`: confira `opencode service status` e
  `journalctl -u candidaturas-opencode-telegram`. Se o serviço do OpenCode
  estiver parado, o bot tenta reiniciá-lo (auto-restart habilitado, intervalo
  de 300s).
- `active_cell_runs` ou `active_opencode_sessions`: aguarde a execução terminar
  antes de qualquer `select` que altere o modo.
- Senha do servidor trocada: atualize `OPENCODE_SERVER_PASSWORD` em
  `/etc/candidaturas-opencode-telegram.env` e reinicie a unit.
- Nunca rode dois processos para o mesmo bot. Se o conector antigo for iniciado
  por engano, a unit dele é barrada por `assert-opencode-start` enquanto o bot
  novo estiver ativo.

## Histórico

O conector v1 foi implantado em 2026-09-29/30 (`RUNTIME-037`) e ficou sem
manutenção do upstream. Com `RUNTIME-039` ele foi substituído após a migração
para o OpenCode v2, cuja API de servidor é incompatível com todos os endpoints
usados pelo conector antigo (`/global/health`, `/session`, `prompt_async`,
`/tui/*`).
