# Changelog

Formato: [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/) · versionamento [SemVer](https://semver.org/lang/pt-BR/).

## [Unreleased]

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

## [0.1.0] — 2026-11-25

### Adicionado — Fases 0 e 1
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
