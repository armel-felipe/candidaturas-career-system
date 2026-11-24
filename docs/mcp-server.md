# Servidor MCP do projeto (career-mcp)

Fachada MCP sobre o `HarnessSupervisor`. Permite operar o sistema de
candidaturas a partir de qualquer cliente MCP — WebUI do `llama-server`,
LM Studio, Claude Desktop, OpenCode — sem dar shell livre à máquina.

O servidor **não** reimplementa regra de negócio: cada tool executa o CLI
canônico (`scripts/career_cli.py`) em subprocesso, sem shell. Gates,
aprovações, autoridade SQLite e isolamento celular continuam valendo.

## Subir o servidor

```bash
./scripts/python.sh scripts/career_cli.py mcp serve --port 8765
# expor na tailnet (WebUI aberta em outra máquina):
./scripts/python.sh scripts/career_cli.py mcp serve --host 100.108.180.103 --port 8765
```

Endpoints:

| Rota | Uso |
|---|---|
| `POST /mcp` | JSON-RPC 2.0 (streamable HTTP) do cliente MCP |
| `GET /health` | diagnóstico rápido (`{"status":"ok"}`) |

Variáveis de ambiente (todas opcionais):

| Variável | Padrão | Efeito |
|---|---|---|
| `CAREER_MCP_HOST` | `127.0.0.1` | interface de bind |
| `CAREER_MCP_PORT` | `8765` | porta |
| `CAREER_MCP_TOKEN` | vazio | exige `Authorization: Bearer <token>` |
| `CAREER_MCP_MAX_PARALLEL` | `1` | jobs simultâneos |
| `CAREER_MCP_ALLOWED_ORIGINS` | vazio | origens extras liberadas no CORS |

O CORS aceita loopback, faixas privadas (RFC1918), CGNAT `100.64.0.0/10`
(Tailscale) e sufixos `.local`/`.ts.net`. Origens públicas são recusadas com
`403`.

## Acesso remoto (WebUI em outra máquina)

`127.0.0.1` no cliente MCP significa **a máquina do navegador**, não o
servidor. Se a WebUI do `llama-server` roda em outra máquina:

1. Suba o `career-mcp` no host que tem o workspace, escutando na tailnet
   (`--host 100.108.180.103`).
2. No cliente MCP, use `http://100.108.180.103:8765/mcp`.
3. Com `--webui-mcp-proxy` ligado, quem faz a chamada é o próprio
   `llama-server`; o host dele precisa alcançar `100.108.180.103:8765`.
   Sem proxy, quem faz a chamada é o navegador, então a máquina do navegador
   precisa estar na mesma rede/tailnet e o CORS acima cobre a origem.

## Tools

| Tool | Executa | Observação |
|---|---|---|
| `career_request` | `harness handle --channel mcp` | job assíncrono; devolve `job_id` se passar de `wait_seconds` |
| `career_route` | `harness route` | só classifica, sem executar |
| `career_job_status` | leitura do job | estado, resultado compacto e tail do log |
| `career_saved_jobs` | `harness handle` com a mensagem canônica | vagas salvas do LinkedIn (Jobs Tracker); não é o tracker interno |
| `career_status` | `applications list-active` ou `state.json` | tracker interno de candidaturas (com filtro) ou detalhe de uma candidatura |
| `career_read_artifact` | leitura local | lista/ler `fit_map.json`, `job_description.md`, `derived/*.json`, `outputs/*` |

Exemplo de chamada:

```bash
curl -s -X POST http://127.0.0.1:8765/mcp \
  -H 'Content-Type: application/json' \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/call",
       "params":{"name":"career_route","arguments":{"message":"analisa essa vaga"}}}'
```

Jobs ficam auditados em `.career-state/mcp/jobs/<job_id>/job.json`. Um job que
falha preserva o motivo em `error`; o worker nunca morre por exceção de tool.

## WebUI do llama.cpp

1. Suba o `llama-server` com proxy MCP e template de tools:

   ```bash
   llama-server -m <modelo.gguf> --jinja --webui-mcp-proxy
   ```

2. Abra a WebUI → ⚙ (Settings) → **MCP** → **Add New Server**.
3. Nome: `Candidaturas`. URL: `http://<host-do-workspace>:8765/mcp`
   (na tailnet, `http://100.108.180.103:8765/mcp`; `127.0.0.1` só vale se o
   navegador estiver na mesma máquina do servidor).
4. Na edição do servidor, ligue **llama-server proxy** (CORS) e salve.
5. Peça algo como “analisa essa vaga” ou “status das vagas para a toiah”.

Notas de campo (meados de 2026): algumas builds não repassam o header
`mcp-session-id` pelo proxy e, quando o `llama-server` roda com API key, a UI
pode não anexar a credencial às chamadas proxiadas (401). Nesses casos,
atualize o build antes de suspeitar da configuração.

## Outros clientes

Claude Desktop (`claude_desktop_config.json`) e clientes equivalentes:

```json
{
  "mcpServers": {
    "candidaturas": {
      "url": "http://127.0.0.1:8765/mcp",
      "headers": { "Authorization": "Bearer SEU_TOKEN" }
    }
  }
}
```

## Limitações conhecidas

- O canal MCP usa a sessão transitória `unscoped` do harness: a conversa é
  contínua entre chamadas, mas é única para o canal. Não há multiplexação por
  chat do cliente.
- `max_parallel=1` por padrão: jobs são serializados para não disputar o
  lease/workspace com o heartbeat.
- Aprovações humanas (Gmail, escrita no Notion) continuam obrigatórias; o
  servidor não expõe tool de aprovação automática.
- Não existe tool de shell, execução arbitrária ou leitura fora de
  `.career-state/applications_v2/<id>/` e `outputs/`.

## Diagnóstico

```bash
curl -s http://127.0.0.1:8765/health
ls .career-state/mcp/jobs/
./scripts/python.sh -m pytest tests/test_mcp_server.py -q
```
