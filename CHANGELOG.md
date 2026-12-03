# Changelog

Formato: [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/) · versionamento [SemVer](https://semver.org/lang/pt-BR/).

## [Unreleased]

### Adicionado — Fase 3, servidor MCP e auditoria
- `domain/audit.py`: `AuditEvent` (identificadores, hashes e números — nunca payload, RN-06), `new_correlation_id`,
  `input_hash`; porta `AuditSink`.
- `infrastructure/audit/jsonl_append_only.py`: trilha em `audit/AAAA-MM.jsonl`, só modo append; teste inspeciona o
  fonte do módulo e falha se surgir qualquer caminho de reescrita/remoção (P7).
- `application/audit.py`: `Audited.run` (uma linha por chamada, sucesso ou erro, com duração) e `AuditTail`.
- `presentation/mcp/server.py` + `tools.yaml`: servidor MCP stdio (`mcp` 2.x, `MCPServer`) que registra **apenas**
  as tools do manifesto (P5): `list_repositories`, `get_pull_request`, `dora_metrics`, `kb_search`, `kb_status`,
  `audit_tail`; todas `read_only` com `ToolAnnotations`; manifesto não-read-only ou tool sem implementação derruba
  a inicialização; cada chamada auditada com ator `mcp`.
- CLI: `maestro mcp serve`, `maestro audit tail [-n] [--json]`; `infrastructure/factories.py` compartilha a
  construção de provider/KB/audit entre CLI e MCP.
- Wiki: página **Servidor MCP** com **playground** — as seis tools executadas no navegador sobre `observatory.json` e
  `kb.json`, fluxo animado cliente → MCPServer → allow-list → Audited → caso de uso (tool fora da lista para no
  gate), trilha de auditoria da sessão com `input_hash` SHA-256 idêntico ao do Python (mesma serialização
  canônica), gráfico de chamadas por tool/status, cards do manifesto; configuração VS Code/Claude em abas;
  `docs/data/tools.json` exportado do `tools.yaml` a cada deploy.
- Testes: `tests/unit/test_audit.py`, `tests/e2e/test_mcp_server.py` (cliente MCP em processo: lista exata, tool
  fora da lista recusada, uma linha de audit por chamada, query ausente da trilha).

### Alterado
- `SqliteFts5Store` abre a conexão com `check_same_thread=False` (tools MCP rodam em worker threads).

### Adicionado — Fase 2, base de conhecimento (RAG)
- `domain/knowledge.py`: `Document`, `Chunk`, `SearchHit` e `chunk_document` (por heading, trilha `H1 > H2`, teto por parágrafo).
- `infrastructure/kb/sqlite_fts5.py`: `KnowledgeStore` em SQLite FTS5 (BM25, sem embeddings), indexação idempotente por hash, melhor trecho por documento, filtros por projeto/tema.
- `infrastructure/kb/markdown_source.py`: carga de Markdown com front-matter (`project`, `topic`, `updated`, `tags`) sem dependência de YAML.
- `application/seed_docs.py`: 40 documentos sintéticos determinísticos (ADRs, runbooks, post-mortems, padrão Python, baseline de segurança, glossário); `maestro seed` passa a escrevê-los.
- CLI `maestro kb index | ask | status | note | export`; `demo` encadeia a KB; `doctor` mostra a KB.
- Wiki: página **Base de conhecimento** com busca BM25 no navegador (MiniSearch) sobre `docs/data/kb.json`,
  exportado pela CLI e regenerado a cada deploy; filtros por projeto/tema, citação de fonte, equivalente na CLI.
- Wiki (KB interativa): grafo de conhecimento (documentos ligados por similaridade de vocabulário; clique busca),
  mapa do corpus projeto × tema (clique filtra), linha do tempo por tema e gráfico que explica o ranking BM25
  de cada resposta com os termos reconhecidos; tudo responsivo e re-renderizado em troca de tema.

### Alterado — slice 5c, redesign da wiki
- Design system dark-first (`docs/stylesheets/extra.css`): hero com gradient mesh animado, glass cards, KPIs,
  badges de nível, skeleton/reveal, respeito a `prefers-reduced-motion`; fontes Inter / JetBrains Mono.
- Home reposicionada para três públicos (liderança/produto, engenharia/segurança, recrutadores) com tabela de
  competências demonstradas.
- Observatório: KPIs com contadores animados, cards por repositório com sparkline e leitura narrativa, mapa de
  níveis, tendência mensal, PR flow (facet por linha no mobile), histórico com seleção na legenda; indicador
  "ao vivo" (última/próxima rodada), auto-refresh do JSON a cada 10 min, re-render em troca de tema e resize.
- Layout 100 % responsivo (validado em 1280 px e 390 px).

## [0.1.0] — 2026-11-30

### Adicionado — slice 5b, Observatório público (SPEC-002)
- Provider `github_public`: `DevOpsProvider` sobre a API REST pública do GitHub, somente leitura, token opcional,
  timeout/retry/backoff, cache em disco com TTL. Proxies DORA para open-source declarados (release → deploy com
  commit de idade mediana; issue `bug` → incidente com atribuição a release; amostra de PRs com reviews).
  Nenhum login é retido (`author_id = "anon"`).
- `maestro observe [--months] [--end] [--out]`: calcula DORA + PR-flow dos repositórios de `[observatory]` e
  anexa uma rodada (schema pydantic, idempotente por data, teto de 104) a `docs/data/observatory.json`.
- Wiki MkDocs Material: `index`, `observatorio` (gráficos Vega-Lite interativos lendo o JSON), `governanca`,
  `roadmap`.
- Workflows `observe.yml` (cron semanal + dispatch; histórico persistido na branch `observatory`; deploy do
  Pages) e `docs.yml` (publica em push de `docs/**`).
- Seção `[observatory]` em `maestro.toml`; fábrica de provider na CLI por `devops.provider`.

### Adicionado — Fases 0 e 1 (24–25/11/2026)
- Esqueleto Clean Architecture (`domain` · `application` · `infrastructure` · `presentation`) verificado por
  import-linter; CI com ruff, mypy (strict no domínio), pytest + cobertura ≥ 85 %, gitleaks e pip-audit.
- `maestro seed`: dataset sintético determinístico (6 repositórios `atlas-*`, 12 meses).
- `maestro metrics dora | pr-flow`: DORA (frequência, lead time, CFR, MTTR; *overall* = pior nível) e fluxo de PR,
  em tabela Rich ou `--json`.
- `maestro charts`: tendência DORA, distribuição de tamanho de PR, heatmap de deploys, funil de revisão (PNG).
- `maestro demo`, `maestro doctor`, `maestro version`.
- Specs: `constitution.md`, `SPEC-001`, `PLAN.md`, `TASKS.md`; `AGENTS.md`.

[Unreleased]: https://github.com/bife29/maestro/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/bife29/maestro/releases/tag/v0.1.0
