---
title: Servidor MCP
---

# Servidor MCP

O Maestro expõe a esteira para qualquer cliente **Model Context Protocol** — VS Code, Claude Desktop, Cursor —
por um servidor `stdio` com **seis tools somente-leitura**. Duas regras da
[constitution](https://github.com/bife29/maestro/blob/main/specs/constitution.md) definem o desenho:

- **P5 — allow-list, não deny-list.** O servidor só registra as tools declaradas em
  [`tools.yaml`](https://github.com/bife29/maestro/blob/main/src/maestro/presentation/mcp/tools.yaml).
  O código é o catálogo do que *poderia* ser exposto; o manifesto decide o que *é*. Uma tool fora da lista
  recebe `Unknown tool`, mesmo que exista implementação. Um manifesto que declare `read_only: false` é recusado
  na inicialização.
- **P7 — auditoria append-only.** Cada chamada gera **uma linha** em `audit/AAAA-MM.jsonl`, sucesso ou erro,
  com `correlation_id`, ator (`mcp`), tool, status, duração e o **hash SHA-256 do input** — nunca o input.
  O módulo que grava só conhece o modo `append`; um teste inspeciona o fonte e falha se aparecer qualquer
  caminho de reescrita ou remoção.

## Tools

| Tool | Devolve | Backend |
|---|---|---|
| `list_repositories` | id, nome, linguagem, time | `DevOpsProvider.list_repositories` |
| `get_pull_request(pull_request_id)` | metadados da PR (estado, autor por id, rounds, tamanhos) — **sem diff** | `DevOpsProvider.get_pull_request` |
| `dora_metrics(months=12, repository=None)` | deploys/semana, lead time p50, CFR, MTTR + níveis | `ComputeDora` |
| `kb_search(query, k=5, project=None, topic=None)` | melhor trecho por documento, com fonte | `AskKnowledgeBase` (BM25) |
| `kb_status()` | documentos e trechos por projeto/tema | `KnowledgeBaseStatus` |
| `audit_tail(n=20)` | últimas linhas da trilha | `AuditTail` |

Todas carregam `ToolAnnotations(readOnlyHint=true, destructiveHint=false, openWorldHint=false)`, então o cliente
sabe que pode chamá-las sem confirmação.

## Subir

```bash
pip install -e .
maestro seed && maestro kb index     # dados sintéticos — o servidor não precisa de nenhuma credencial
maestro mcp serve                     # stdio; fica aguardando o cliente
```

### VS Code (`.vscode/mcp.json`)

```json
{
  "servers": {
    "maestro": {
      "type": "stdio",
      "command": "${workspaceFolder}/.venv/Scripts/maestro",
      "args": ["mcp", "serve", "--config", "${workspaceFolder}/maestro.toml"]
    }
  }
}
```

Em Linux/macOS troque `Scripts` por `bin`. No Copilot Chat (modo Agent) as tools aparecem como
`#maestro/kb_search` etc.

### Claude Desktop (`claude_desktop_config.json`)

```json
{
  "mcpServers": {
    "maestro": {
      "command": "C:/caminho/para/maestro/.venv/Scripts/maestro.exe",
      "args": ["mcp", "serve", "--config", "C:/caminho/para/maestro/maestro.toml"]
    }
  }
}
```

## Ver a auditoria

```bash
maestro audit tail -n 20          # tabela: timestamp · ator · ação · status · ms · correlation_id · input_hash
maestro audit tail --json
```

```json
{"correlation_id":"20688cfe…","timestamp":"2026-12-02T19:20:04.497+00:00","actor":"mcp","action":"kb_search",
 "input_hash":"44136fa3…","status":"ok","duration_ms":4,"model":null,"tokens_in":0,"tokens_out":0,
 "cost_usd":0.0,"verdict":null,"error":null}
```

Os campos `model`, `tokens_*`, `cost_usd` e `verdict` ficam vazios para tools de leitura; os agentes da fase 4
os preenchem.

## O que o teste prova (CA-03)

[`tests/e2e/test_mcp_server.py`](https://github.com/bife29/maestro/blob/main/tests/e2e/test_mcp_server.py) sobe
o servidor **em processo** com um cliente MCP real e verifica que: a lista de tools é exatamente a do YAML;
`drop_database` é recusada; cada chamada deixa uma linha de audit com ator `mcp`; a query de busca não aparece
em nenhuma linha (só o hash); um manifesto com tool sem implementação ou não-read-only derruba a inicialização.
