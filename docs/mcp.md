---
title: Servidor MCP
hide:
  - navigation
  - toc
---

<div class="mx-hero" markdown>
<div class="mx-eyebrow"><span>Fase 3</span> · <span>Model Context Protocol</span> · <span>allow-list</span> · <span>auditoria append-only</span></div>

# Chame as tools do Maestro — e veja a auditoria nascer

<p class="mx-lead">O <code>maestro mcp serve</code> expõe <strong>seis tools somente-leitura</strong> para VS Code, Claude Desktop ou qualquer cliente MCP. Aqui você chama as mesmas tools <strong>no navegador</strong>, sobre os dados reais do observatório e da base de conhecimento, e acompanha cada chamada atravessar o servidor: <em>allow-list → auditoria → caso de uso</em>. Tente uma tool que não está no manifesto.</p>

<div class="mx-actions">
<span class="mx-live" id="mcp-live"><span class="mx-dot" aria-hidden="true"></span><span>carregando manifesto…</span></span>
<a class="mx-btn" href="https://github.com/bife29/maestro/blob/main/src/maestro/presentation/mcp/tools.yaml">tools.yaml</a>
<a class="mx-btn" href="https://github.com/bife29/maestro/blob/main/src/maestro/presentation/mcp/server.py">server.py</a>
</div>
</div>

<div class="mx-panel">
<div class="mx-panel-title"><h2>Playground</h2><span class="mx-panel-sub">o que um agente vê · mesma assinatura, mesmos dados, mesma auditoria</span></div>
<div class="mx-pills" id="mcp-tools"></div>
<div class="mx-split mx-split--even">
<div>
<form id="mcp-form" class="mx-form" autocomplete="off"></form>
<div class="mx-toolbar"><button type="button" class="mx-btn mx-btn--primary" id="mcp-call">Chamar tool</button><span class="mx-panel-sub" id="mcp-cli"></span></div>
<div class="mx-code" id="mcp-result" aria-live="polite"><pre><code>Escolha uma tool e chame.</code></pre></div>
</div>
<aside>
<div class="mx-flow" id="mcp-flow">
<div class="mx-flow-step" data-step="client"><b>Cliente MCP</b><span>VS Code · Claude · este navegador</span></div>
<div class="mx-flow-step" data-step="server"><b>MCPServer</b><span>stdio · JSON-RPC</span></div>
<div class="mx-flow-step" data-step="allow"><b>Allow-list</b><span><code>tools.yaml</code> · read_only</span></div>
<div class="mx-flow-step" data-step="audit"><b>Audited</b><span>correlation_id · hash do input</span></div>
<div class="mx-flow-step" data-step="usecase"><b>Caso de uso</b><span>application → adaptador</span></div>
</div>
</aside>
</div>
</div>

<div class="mx-grid mx-grid--kpi" id="mcp-kpis"></div>

<div class="mx-grid mx-grid--two">
<div class="mx-panel">
<div class="mx-panel-title"><h2>Trilha de auditoria desta sessão</h2><span class="mx-panel-sub">uma linha por chamada · só identificadores e hashes · sem botão de apagar</span></div>
<div class="mx-chart mx-chart--scroll" id="mcp-audit"></div>
</div>
<div class="mx-panel">
<div class="mx-panel-title"><h2>Chamadas por tool</h2><span class="mx-panel-sub">status e duração · recusadas não geram linha</span></div>
<div class="mx-chart" id="mcp-chart"></div>
</div>
</div>

<div class="mx-panel">
<div class="mx-panel-title"><h2>Manifesto</h2><span class="mx-panel-sub">o código é o catálogo do que <em>poderia</em> ser exposto; o YAML decide o que <em>é</em></span></div>
<div class="mx-grid mx-grid--repos" id="mcp-manifest"></div>
</div>

## Duas regras, um desenho

- **P5 — allow-list, não deny-list.** O servidor só registra as tools declaradas em
  [`tools.yaml`](https://github.com/bife29/maestro/blob/main/src/maestro/presentation/mcp/tools.yaml). Uma tool fora
  da lista recebe `Unknown tool`, mesmo que exista implementação. Manifesto com `read_only: false` ou tool sem
  implementação **derruba a inicialização**.
- **P7 — auditoria append-only.** Cada chamada gera **uma linha** em `audit/AAAA-MM.jsonl`, sucesso ou erro, com
  `correlation_id`, ator (`mcp`), tool, status, duração e o **SHA-256 do input** — nunca o input. O módulo que grava
  só conhece o modo `append`; um teste inspeciona o fonte e falha se aparecer qualquer caminho de reescrita ou remoção.

!!! tip "O hash que você vê aqui é o mesmo do servidor"
    A página calcula o `input_hash` com WebCrypto sobre a mesma serialização canônica do Python
    (`json.dumps(sort_keys=True)`). Para `kb_status` sem argumentos o hash é
    `44136fa355b3…` — igual ao que `maestro audit tail` mostra depois de uma chamada real.

## Subir

```bash
pip install -e .
maestro seed && maestro kb index     # dados sintéticos — nenhuma credencial necessária
maestro mcp serve                     # stdio; fica aguardando o cliente
maestro audit tail -n 20              # trilha: timestamp · ator · ação · status · ms · correlation_id · input_hash
```

=== "VS Code — `.vscode/mcp.json`"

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

    Em Linux/macOS troque `Scripts` por `bin`. No Copilot Chat (modo Agent) as tools aparecem como `#maestro/kb_search`.

=== "Claude Desktop — `claude_desktop_config.json`"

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

## O que o teste prova (CA-03)

[`tests/e2e/test_mcp_server.py`](https://github.com/bife29/maestro/blob/main/tests/e2e/test_mcp_server.py) sobe o
servidor **em processo** com um cliente MCP real e verifica: a lista de tools é exatamente a do YAML; `drop_database`
é recusada; cada chamada deixa uma linha de audit com ator `mcp`; a query de busca **não aparece** em nenhuma linha
(só o hash); um manifesto com tool sem implementação ou não-read-only derruba a inicialização.

!!! note "Diferenças entre esta página e o servidor"
    Aqui as tools rodam sobre `observatory.json` (repositórios públicos medidos pelo observatório) e `kb.json`; no
    servidor, sobre o provider configurado (`local` ou `github_public`) e o SQLite FTS5. `get_pull_request` devolve
    `null` nesta página porque o observatório não armazena PRs individuais — com `maestro seed` o provider local tem
    centenas. A trilha desta página vive só na memória da aba; a do servidor, em disco, e nem o reload apaga.
