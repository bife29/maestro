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
| 3 | Servidor MCP: `mcp serve` com 6 tools em allow-list, read-only, auditadas | ⏳ próxima |
| 4 | Agente de code review governado: state machine, gate de porte, schema, dry-run, aviso de IA, suíte de prompt-injection | ⏳ |
| 5 | Wiki completa (arquitetura C4, ADRs, MCP), README final, release `v0.1.0` | ⏳ |
| 6 | Integrações reais opcionais: GitHub (PRs), LLM OpenAI-compatível / Bedrock, demo real | ⏳ |

## Por que o 5b entrou antes da 2

Um repositório com commits não é um projeto vivo. O observatório faz o Maestro **medir repositórios reais em
público, toda semana, sem custo** — e dá à documentação um conteúdo que muda sozinho. A fase 2 veio em seguida e
também ganhou presença na página: a mesma base que a CLI consulta é pesquisável no navegador. O MCP (fase 3) é a
próxima prioridade funcional — `kb_search` e `kb_status` já têm backend.

## Especificações

- [SPEC-001 — Maestro toolkit](https://github.com/bife29/maestro/blob/main/specs/SPEC-001-maestro-toolkit.md)
- [SPEC-002 — Observatório público](https://github.com/bife29/maestro/blob/main/specs/SPEC-002-observatorio-publico.md)
- [Constitution](https://github.com/bife29/maestro/blob/main/specs/constitution.md) · [PLAN](https://github.com/bife29/maestro/blob/main/specs/PLAN.md)
