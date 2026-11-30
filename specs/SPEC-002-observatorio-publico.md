# SPEC-002 — Observatório público (slice 5b)

**Base:** constitution v1.0 · SPEC-001 v1.0 · **Status:** aprovado pelo dono em 30/11/2026 · **Custo de infra:** zero

## 0. Contexto

O Maestro já calcula DORA e fluxo de PR sobre dados sintéticos (F-02/F-03). Para o projeto ser um
**organismo vivo** — algo que muda em público toda semana, e não um repositório com commits — ele passa a
medir **repositórios públicos reais** do GitHub, sem servidor, sem banco e sem credencial além do
`GITHUB_TOKEN` que o próprio GitHub Actions fornece. O resultado é um JSON versionado no repositório e uma
página com gráficos interativos no GitHub Pages.

Público-alvo: o mesmo da SPEC-001 (recrutadores → tech leads). Narrativa: *"o projeto que mede engenharia se
mede em público"*.

## 1. Jornada

1. Toda segunda-feira 06:00 UTC (ou manualmente) o workflow `observe.yml` executa `maestro observe`.
2. O provider `github_public` lê, via REST pública, os repositórios listados em `[observatory].repos`
   (o próprio `bife29/maestro` + um conjunto curado de projetos open-source).
3. `WriteObservatory` calcula DORA + PR-flow por repositório, valida contra schema (pydantic) e
   **anexa** uma rodada a `docs/data/observatory.json` (histórico append-only, limitado a 104 rodadas).
4. O workflow grava o JSON na branch `observatory`, constrói o MkDocs e publica no Pages.
5. A página `/observatorio/` lê o JSON no navegador e renderiza gráficos Vega-Lite (filtros por repositório,
   tendência mensal, níveis, tamanho de PR, histórico das rodadas).

## 2. Funcionalidades

| ID | Funcionalidade | Detalhe |
|---|---|---|
| F-13 | Provider `github_public` | Implementa `DevOpsProvider` sobre a API REST pública do GitHub. Somente leitura. Token opcional (`GITHUB_TOKEN`), nunca obrigatório. Timeout, retry com backoff, cache em disco com TTL. |
| F-14 | `maestro observe` | Calcula DORA/PR-flow para os repositórios configurados, valida e anexa rodada ao JSON. `--end` fixa a data (determinismo em teste). Funciona com qualquer provider (inclusive `local`). |
| F-15 | Página `/observatorio/` | MkDocs Material + Vega-Lite via CDN. Lê `data/observatory.json`. Sem backend. |
| F-16 | Workflows `observe.yml` e `docs.yml` | Cron semanal + dispatch; commit do JSON; build e deploy do Pages. `docs.yml` publica em push de `docs/**`/`mkdocs.yml`. |

## 3. Proxies DORA para open-source (documentados na página)

Open-source não tem "deploy em produção" nem "incidente" formais. O provider usa proxies explícitos:

| Métrica | Proxy | Limite |
|---|---|---|
| Deployment | **Release publicada** (não-draft) | até 300 releases mais recentes |
| Lead time | Para cada release, o commit de **idade mediana** entre a release anterior e esta vira o `commit_sha` do deploy; o domínio calcula `published_at − authored_at`. Resultado: lead time p50 do lote de cada release, mediana entre releases | até 1.000 commits mais recentes |
| Incidente | **Issue com label de bug** (`bug` por padrão; configurável) criada no período; `started_at = created_at`, `resolved_at = closed_at`, severidade `sev2` | até 300 issues; PRs excluídas |
| Change failure | Issue de bug aberta até **7 dias** após uma release é atribuída a ela (`caused_by_deployment_id`) | janela configurável |
| PR flow | PRs criadas no período, **amostra das N mais recentes** (`max_prs`, padrão 40) com detalhe e reviews; `first_review_at` = primeiro review; `review_rounds` = `CHANGES_REQUESTED` + 1; `ai_reviewed` = review de conta `Bot` | N configurável |

## 4. Regras

| ID | Regra |
|---|---|
| RN-09 | **Métrica é de time, nunca de pessoa.** O provider descarta logins: `author_id` é sempre `"anon"`. Nenhum nome, login, e-mail ou avatar entra no JSON publicado. |
| RN-10 | **Append-only do histórico.** `observatory.json` só ganha rodadas; uma rodada com a mesma data substitui a si mesma (idempotência do cron re-executado); nunca se apaga rodada anterior, salvo pelo teto de 104. |
| RN-11 | **Custo zero.** Só GitHub Actions (minutos ilimitados em repositório público), GitHub Pages e CDN pública para Vega. Nenhum serviço pago, nenhuma chave além do `GITHUB_TOKEN` do runner. |
| RN-12 | **Resiliência.** Timeout explícito (20 s), 2 retries com backoff em 5xx/rede, erro claro em rate-limit (`X-RateLimit-Remaining: 0`) com horário de reset. Cache em `data/local/cache/github/` com TTL (6 h) para reexecução local. |
| RN-13 | **Schema antes de publicar.** O JSON é construído por modelos pydantic; versão `schema_version` explícita; falha de validação aborta sem escrever. |

## 5. Critérios de aceite

| ID | Critério |
|---|---|
| CA-08 | `maestro observe --config <local> --end 2026-12-01` sobre o seed escreve `observatory.json` válido; rodar de novo com a mesma data mantém **1** rodada; com outra data, **2**. |
| CA-09 | Provider `github_public` testado com respostas gravadas (fake fetch): mapeia repositório, commits, releases→deployments (sha mediano), issues→incidentes (com atribuição a release), PRs (amostra, reviews, bot); nenhum login aparece nas entidades. |
| CA-10 | `observe.yml` roda no cron e no dispatch, persiste o JSON na branch `observatory` só se mudou, publica o Pages; `/observatorio/` renderiza com o histórico. |
| CA-11 | Cobertura total ≥ 85 % mantida; ruff, mypy, import-linter verdes. |

## 6. Decisões

| ID | Decisão | Alternativa descartada |
|---|---|---|
| D-06 | Gráficos **Vega-Lite** via CDN (spec JSON declarativo, coerente com "saída validada por schema") | Plotly.js (maior, imperativo) · Chart.js (menos expressivo para filtros) |
| D-07 | HTTP com **`urllib` da biblioteca padrão** — zero dependência nova | `requests`/`httpx` (dependência só para um adaptador) |
| D-08 | Histórico no **próprio repositório**, na branch `observatory` (o runner não consegue dar push na `main` protegida); `main` guarda só a rodada inicial em `docs/data/observatory.json`. `observe.yml` e `docs.yml` restauram o histórico dessa branch antes do build | Push direto na `main` (bloqueado pela branch protection) · S3/KV (custo) · só no artefato do Pages (sem rastreabilidade) |
| D-09 | Repositórios observados: `bife29/maestro` + 5 projetos Python open-source com releases frequentes e label `bug` (FastAPI, Pydantic, Ruff, mkdocs-material, httpx) | Qualquer repo digitado pelo visitante (API anônima: 60 req/h — inviável) |

## 7. Fora deste slice

Calcular métricas sob demanda no navegador; repositórios privados; Azure DevOps; alertas; comparação entre rodadas
com testes estatísticos. Entram, se fizerem sentido, na Fase 6.
