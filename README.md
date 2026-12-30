<div align="center">

# 🎼 Maestro

**AI-native engineering management toolkit — MCP · RAG · agents · DORA**

[![CI](https://github.com/bife29/maestro/actions/workflows/ci.yml/badge.svg)](https://github.com/bife29/maestro/actions/workflows/ci.yml)
[![Docs](https://github.com/bife29/maestro/actions/workflows/docs.yml/badge.svg)](https://bife29.github.io/maestro/)
[![Python](https://img.shields.io/badge/python-3.12%20%7C%203.13%20%7C%203.14-blue?logo=python&logoColor=white)](pyproject.toml)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![Clean Architecture](https://img.shields.io/badge/architecture-clean%20%7C%20import--linter-6f42c1)](specs/PLAN.md)

> 🚧 **Em construção — Fases 0, 1, 2, 3, 4 e o observatório (5b/5c) concluídos; próxima: wiki final e release (fase 5).** Acompanhe o progresso em [`specs/TASKS.md`](specs/TASKS.md).

**🧪 [Teste o agente de code review no navegador →](https://bife29.github.io/maestro/revisao/#simulador)**
cole código · tente prompt injection · adultere a resposta do modelo · publique duas vezes — sem instalar nada

</div>

---

## Experimente sem instalar nada

A wiki não é só documentação: as capacidades do Maestro rodam **no navegador**, sobre os mesmos prompts, a
mesma base de conhecimento e o mesmo manifesto de tools exportados do pacote a cada deploy. Zero backend, zero
credencial, zero custo.

| Demo ao vivo | O que você pode fazer | Link |
|---|---|---|
| **Agente de code review** | Colar um trecho de código e ver o pipeline inteiro acender (gate → KB → prompt blindado → schema → política → parecer com aviso de IA → auditoria). Tentar enganá-lo com prompt injection — os delimitadores injetados aparecem **neutralizados**. Forçar um `APROVADO` adulterado — o schema recusa e cai em `REVISAO_MANUAL`, sem voto. Publicar duas vezes e ver a idempotência pelo hash. | [Simulador →](https://bife29.github.io/maestro/revisao/#simulador) |
| **Observatório DORA** | Métricas de FastAPI, Pydantic, Ruff, mkdocs-material, httpx e do próprio Maestro, recalculadas toda semana por cron, com proxies declarados. | [Observatório →](https://bife29.github.io/maestro/observatorio/) |
| **Base de conhecimento (RAG)** | Perguntar em linguagem natural aos 40 documentos sintéticos e ver o ranking BM25 explicado, com citação de fonte. | [Perguntar →](https://bife29.github.io/maestro/conhecimento/) |
| **Servidor MCP** | Chamar as 6 tools com a assinatura real, ver uma tool fora da allow-list parar no gate e a trilha de auditoria nascer com o mesmo `input_hash` SHA-256 do Python. | [Playground →](https://bife29.github.io/maestro/mcp/) |

> Para avaliadores técnicos: o simulador do agente é um **port fiel** de [`application/review.py`](src/maestro/application/review.py)
> e [`infrastructure/llm/dry.py`](src/maestro/infrastructure/llm/dry.py) — mesmas regras (RN-01…RN-06), mesmas heurísticas,
> mesma função de citação. O código está em [`docs/javascripts/revisao.js`](docs/javascripts/revisao.js).

## Por que isto existe

Coordenar times de engenharia hoje é coordenar **pessoas e agentes**. Nos últimos anos construí, no dia a dia,
um conjunto de práticas para isso: servidores **MCP** que deixam a esteira consultável em linguagem natural,
uma base de conhecimento **RAG** que preserva decisões e incidentes, **agentes que revisam PRs** contra um padrão
arquitetural e um baseline de segurança — com schema, auditoria e humano no circuito —, **métricas DORA** geradas
automaticamente e um fluxo **SDD** (constitution → SPEC → PLAN → TASKS) que disciplina o trabalho dos agentes.

O Maestro reúne essas práticas em um toolkit **genérico, reproduzível e auditável**. Tudo roda **offline, sem
credencial**, sobre um dataset sintético gerado pelo próprio projeto. Integrações reais (GitHub, Azure DevOps,
LLMs) são opcionais.

## Quick start

```bash
git clone https://github.com/bife29/maestro && cd maestro
python -m venv .venv && . .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
maestro demo        # seed → métricas DORA → fluxo de PR → 4 gráficos → kb index/ask → review PR-07 (dry-run)
```

```text
maestro seed                      # 6 repositórios sintéticos, 12 meses, determinístico (--seed 42)
maestro metrics dora [--json]     # deploys/semana · lead time p50 · CFR · MTTR + nível Elite/High/Medium/Low
maestro metrics pr-flow           # 1ª revisão p50 · ciclo · tamanho · retrabalho · % revisadas por IA
maestro charts                    # PNGs: tendência DORA, distribuição de PR, heatmap de deploys, funil
maestro kb index                  # indexa os 40 docs sintéticos (ADRs, runbooks, post-mortems, padrão, baseline)
maestro kb ask "rotação de chave derrubou o login" -k 3   # BM25 + citações, sem LLM
maestro kb note "texto" --title T -p projeto -t tema         # grava nota com front-matter e reindexa
maestro review PR-07 [--show]     # agente governado: gate de porte → KB → LLM (dry) → schema → parecer em out/
maestro review PR-13              # 80 arquivos → REVISAO_MANUAL sem chamar o modelo (gate de porte)
maestro review PR-07 --confirm    # publica (local: out/published/, idempotente); --publish-to github exige MAESTRO_BOT_TOKEN
maestro observe [--end ISO]       # mede os repos de [observatory] e anexa a rodada a docs/data/observatory.json
maestro mcp serve                 # servidor MCP (stdio): 6 tools read-only em allow-list, cada chamada auditada
maestro audit tail -n 20          # trilha append-only (audit/AAAA-MM.jsonl): ator, ação, status, hash do input
maestro doctor                    # checa Python, config e providers
```

![DORA metrics — monthly trend](docs/assets/charts/dora_trend.png)

> O "Overall" é o **pior** dos quatro níveis — um time é tão rápido quanto sua capacidade mais lenta. A regra é
> deliberada e documentada em [`domain/metrics.py`](src/maestro/domain/metrics.py).

## Mapa de competências → módulos

| Competência | Onde está | Fase |
|---|---|---|
| **Métricas DORA & fluxo de PR** | `application/dora.py`, `application/pr_flow.py`, gráficos em `docs/assets/charts/` | 1 |
| **RAG / base de conhecimento** | `domain/knowledge.py` (chunking por heading) · `infrastructure/kb/sqlite_fts5.py` (BM25, melhor trecho por documento, filtros) · `kb index/ask/status/note` | 2 |
| **MCP (Model Context Protocol)** | `presentation/mcp/server.py` + `tools.yaml` (allow-list, read-only, audit) | 3 |
| **Orquestração de agentes com governança** | `domain/review.py` (schema do verdicto, RN-01/02/03, state machine) · `application/review.py` (gate de porte, KB, LLM, render, publicação idempotente, dry-run, aviso de IA) · `maestro review` · [simulador no navegador](https://bife29.github.io/maestro/revisao/#simulador) | 4 |
| **Segurança de agentes** | `tests/security/test_prompt_injection.py` (32 casos), prompt de sistema estático + blocos `<<<DATA:…>>>`, redação de eco do prompt, auditoria append-only, teto de custo, `MAESTRO_BOT_TOKEN` · [tente enganar o agente](https://bife29.github.io/maestro/revisao/#simulador) | 4 |
| **Clean Architecture & qualidade** | `import-linter`, mypy strict no domínio, hypothesis, ruff, gitleaks, pip-audit | 0 |
| **SDD — Spec-Driven Development** | [`specs/`](specs/) · [`AGENTS.md`](AGENTS.md) · `.github/agents` · `.github/instructions` | 0, 4 |
| **Integrações plugáveis** | providers `local` · `github_public` · `github` · `azure_devops` · LLM `dry` · `openai_compatible` · `bedrock` | 5b, 6 |
| **Observatório público (dados reais)** | `infrastructure/devops/github_public.py` · `application/observatory.py` · `maestro observe` · [página Vega-Lite](https://bife29.github.io/maestro/observatorio/) · cron `observe.yml` | 5b |

## Observatório público — o projeto que mede engenharia se mede em público

Toda segunda-feira um GitHub Action roda `maestro observe` contra repositórios **open-source reais** (o próprio
`bife29/maestro` e um conjunto curado: FastAPI, Pydantic, Ruff, mkdocs-material, httpx), anexa a rodada a um
histórico append-only e publica **[gráficos interativos](https://bife29.github.io/maestro/observatorio/)** no
GitHub Pages. Sem servidor, sem banco, sem credencial além do token efêmero do runner — **custo zero**.

- Os proxies DORA para open-source (release = deploy, issue `bug` = incidente…) estão **declarados no JSON**
  e explicados na página. Número sem contexto não é métrica.
- **Métrica é de time, nunca de pessoa**: o provider descarta logins (`author_id = "anon"`); nenhum nome entra
  no dado publicado.
- Reproduza localmente: `MAESTRO_DEVOPS__PROVIDER=github_public maestro observe` (opcional `GITHUB_TOKEN`).

Especificação: [`specs/SPEC-002-observatorio-publico.md`](specs/SPEC-002-observatorio-publico.md).

## Roadmap

| Fase | Entrega | Status |
|---|---|---|
| 0 | Fundação: esqueleto Clean Arch, CI, qualidade, specs | ✅ 24/11 |
| 1 | `seed` · `metrics dora` · `metrics pr-flow` · `charts` · `demo` — cobertura 95% | ✅ 25/11 |
| 5b | **Observatório público**: provider `github_public` · `observe` · página Vega-Lite · cron semanal (custo zero) | ✅ 30/11 |
| 2 | `kb index/ask/status/note` — SQLite FTS5, 40 docs sintéticos, citações, sem LLM | ✅ 01/12 |
| 3 | `mcp serve` (6 tools read-only em `tools.yaml`) · `audit tail` (JSONL append-only) — [docs](https://bife29.github.io/maestro/mcp/) | ✅ 02/12 |
| 4 | `review` — agente de code review governado: gate → KB → LLM (`dry`) → schema → parecer; `--confirm` idempotente; suíte de prompt-injection; `.github/agents` + `instructions` — [simulador no navegador](https://bife29.github.io/maestro/revisao/#simulador) | ✅ 29/12 |
| 5 | Wiki (MkDocs Material + Pages), README final | ⏳ |
| 6 | Integrações reais opcionais (GitHub, LLMs) | ⏳ |

## Governança

Este projeto aplica um baseline de requisitos não-funcionais para plataformas com agentes de IA — allow-list de
tools, saída validada por schema, human-in-the-loop, auditoria append-only, log sem PII, timeout/retry em toda
integração, scanner de segredos em CI. A tabela completa está em
[`specs/constitution.md §4`](specs/constitution.md).

**Nenhum dado real** de qualquer organização está neste repositório: repositórios, pessoas, incidentes e documentos
são sintéticos (`atlas-*`), gerados de forma determinística por `maestro seed`.

---

<details>
<summary><b>English summary</b></summary>

**Maestro** is an AI-native engineering management toolkit: an MCP server exposing engineering data to LLM
clients, a lightweight RAG knowledge base (SQLite FTS5), a governed code-review agent pipeline (size gate, schema
validation, dry-run by default, append-only audit, prompt-injection tests), DORA metrics with charts, and a
Spec-Driven Development workflow for agents. Everything runs offline on synthetic data; real integrations
(GitHub, Azure DevOps, OpenAI-compatible, Bedrock) are optional. Built with Clean Architecture enforced by
`import-linter`, typed with mypy, tested with pytest + hypothesis.

</details>

<sub>Feito por <a href="https://www.linkedin.com/in/michel-bueno-9309b712b">Michel Bueno</a> · MIT</sub>
