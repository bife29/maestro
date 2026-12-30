# Roadmap

Fases independentes, cada uma com critério de "pronto" próprio (P11). A fonte de verdade do progresso é
[`specs/TASKS.md`](https://github.com/bife29/maestro/blob/main/specs/TASKS.md).

| Fase | Entrega | Estado |
|---|---|---|
| 0 | Fundação: esqueleto Clean Architecture, CI (ruff · mypy · import-linter · pytest · gitleaks · pip-audit), specs | ✅ 24/11/2026 |
| 1 | `seed` · `metrics dora` · `metrics pr-flow` · `charts` · `demo` — cobertura 95 % | ✅ 25/11/2026 |
| **5b** | **Observatório público**: provider `github_public`, `maestro observe`, histórico append-only, página Vega-Lite, cron semanal — custo zero | ✅ 30/11/2026 |
| **5c** | Redesign da wiki para três públicos, responsivo, "ao vivo" | ✅ 30/11/2026 |
| 2 | Base de conhecimento (RAG): `kb index/ask/status/note/export` sobre SQLite FTS5, 40 docs sintéticos, [busca no navegador](conhecimento.md) | ✅ 01/12/2026 |
| 3 | Servidor MCP: [`mcp serve`](mcp.md) com 6 tools em allow-list (`tools.yaml`), read-only, uma linha de audit por chamada; `audit tail` | ✅ 02/12/2026 |
| 4 | [Agente de code review governado](revisao.md): state machine, gate de porte, schema, política de aprovação, dry-run, aviso de IA, publicação idempotente com `--confirm`, suíte de prompt-injection (32 casos), artefatos do squad em `.github/` | ✅ 29/12/2026 |
| 5 | Wiki completa (arquitetura C4, ADRs, fluxo de revisão), README final com GIF, revisão P1, release `v0.2.0` | ⏳ próxima |
| 6 | Integrações reais opcionais: GitHub (PRs), LLM OpenAI-compatível / Bedrock, demo real | ⏳ |

## Por que o 5b entrou antes da 2

Um repositório com commits não é um projeto vivo. O observatório faz o Maestro **medir repositórios reais em
público, toda semana, sem custo** — e dá à documentação um conteúdo que muda sozinho. A fase 2 veio em seguida e
também ganhou presença na página: a mesma base que a CLI consulta é pesquisável no navegador. A fase 3 expôs tudo
isso por [MCP](mcp.md) — o que a CLI responde, um agente agora pergunta, com auditoria. A fase 4 fechou o ciclo:
o [agente de revisão](revisao.md) consome exatamente essas tools e devolve um parecer validado, auditado e
publicado só com confirmação humana. O que falta é vitrine (fase 5) e integrações reais opcionais (fase 6).

## Especificações

- [SPEC-001 — Maestro toolkit](https://github.com/bife29/maestro/blob/main/specs/SPEC-001-maestro-toolkit.md)
- [SPEC-002 — Observatório público](https://github.com/bife29/maestro/blob/main/specs/SPEC-002-observatorio-publico.md)
- [Constitution](https://github.com/bife29/maestro/blob/main/specs/constitution.md) · [PLAN](https://github.com/bife29/maestro/blob/main/specs/PLAN.md)
