---
title: Início
hide:
  - navigation
  - toc
---

<div class="mx-hero" markdown>
<div class="mx-eyebrow"><span>open source · MIT</span> · <span>Python 3.12+</span> · <span>Clean Architecture</span></div>

# Engenharia de software com agentes de IA — governada, medida e auditável

<p class="mx-lead">O <strong>Maestro</strong> é um toolkit de gestão de engenharia <em>AI-native</em>: servidores <strong>MCP</strong> que deixam a esteira consultável em linguagem natural, uma base de conhecimento <strong>RAG</strong>, <strong>agentes que revisam PRs</strong> com schema, auditoria e humano no circuito, <strong>métricas DORA</strong> e um fluxo <strong>SDD</strong> que disciplina pessoas e agentes. Tudo roda offline, sem credencial — e o observatório mede repositórios reais em público, toda semana.</p>

<div class="mx-actions">
<a class="mx-btn mx-btn--primary" href="observatorio/">Ver o observatório ao vivo</a>
<a class="mx-btn" href="conhecimento/">Perguntar à base de conhecimento</a>
<a class="mx-btn" href="mcp/">Chamar as tools MCP</a>
<a class="mx-btn" href="revisao/">Ver o agente de revisão</a>
<a class="mx-btn" href="https://github.com/bife29/maestro">Código no GitHub</a>
<a class="mx-btn" href="https://github.com/bife29/maestro/releases/latest">Release v0.1.0</a>
</div>
</div>

## Para quem é

<div class="mx-grid" markdown>

<div class="mx-card" markdown>
<span class="mx-icon">🧭</span>
### Liderança técnica e produto
DORA e fluxo de PR como **capacidade do sistema**, não ranking de pessoas. Proxies declarados, histórico semanal e leitura honesta do que o número significa.
</div>

<div class="mx-card" markdown>
<span class="mx-icon">🛡️</span>
### Engenharia e segurança
Agentes com allow-list de tools, saída validada por schema, dry-run por padrão, auditoria append-only, suíte de prompt-injection e segredos fora do código — baseline NFR aplicado desde o primeiro commit.
</div>

<div class="mx-card" markdown>
<span class="mx-icon">🎯</span>
### Recrutadores e hiring managers
Portfólio verificável: specs → plano → tasks com evidência, CI verde em todo push, cobertura ≥ 85 %, arquitetura verificada por teste e um produto público que muda sozinho toda semana.
</div>

</div>

## O que já está no ar

<div class="mx-grid" markdown>

<div class="mx-card" markdown>
### 📡 Observatório público
DORA de FastAPI, Pydantic, Ruff, mkdocs-material, httpx e do próprio Maestro — recalculado por cron, publicado em JSON versionado e renderizado em gráficos interativos. Custo de infra **zero**.
[Abrir →](observatorio/)
</div>

<div class="mx-card" markdown>
### 📊 Motor de métricas
`maestro metrics dora | pr-flow` sobre qualquer `DevOpsProvider`. *Overall* = pior das quatro métricas — regra deliberada e testada com property-based testing.
[Roadmap →](roadmap/)
</div>

<div class="mx-card" markdown>
### 📚 Base de conhecimento (RAG)
40 documentos sintéticos — ADRs, runbooks, post-mortems, padrão e baseline — indexados por seção em SQLite FTS5 e pesquisáveis **aqui no navegador**, com citação de fonte. Sem LLM: recuperação auditável primeiro.
[Perguntar →](conhecimento/)
</div>

<div class="mx-card" markdown>
### 🔌 Servidor MCP auditado
Seis tools somente-leitura expostas a VS Code e Claude por **allow-list** (`tools.yaml`); cada chamada deixa uma linha **append-only** com hash do input. Chame as tools no navegador e veja a trilha nascer.
[Experimentar →](mcp/)
</div>

<div class="mx-card" markdown>
### 🔍 Agente de revisão governado
`maestro review PR-07`: gate de porte antes do modelo, trechos da KB como fundamento, saída validada por schema, parecer com aviso de IA e **dry-run por padrão**. Publicar exige `--confirm`; 32 ataques de prompt-injection rodam em CI.
[Como funciona →](revisao/)
</div>

<div class="mx-card" markdown>
### 📜 Governança como código
Constitution com 12 princípios, baseline de requisitos não-funcionais para plataformas com IA e trilha de decisões (SPEC/PLAN/TASKS) pública.
[Governança →](governanca/)
</div>

</div>

## Em 60 segundos

```bash
git clone https://github.com/bife29/maestro && cd maestro
python -m venv .venv && . .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
maestro demo        # seed → métricas DORA → fluxo de PR → 4 gráficos → kb index → kb ask → review PR-07
```

Dados sintéticos (`atlas-*`), determinísticos, sem credencial. Para medir repositórios públicos reais:
`MAESTRO_DEVOPS__PROVIDER=github_public maestro observe`. Para perguntar à base: `maestro kb ask "rotação de chave derrubou o login"`.
Para ver o agente recusar uma PR grande sem chamar modelo: `maestro review PR-13`.

## Competências demonstradas

| Competência | Onde ver | Estado |
|---|---|---|
| Métricas DORA & fluxo de PR | `domain/metrics.py` · [observatório](observatorio/) | ✅ |
| Integração com GitHub (REST, resiliência, cache, anonimização) | `infrastructure/devops/github_public.py` | ✅ |
| Dados e visualização (Vega-Lite, responsivo, tema) | `docs/javascripts/observatory.js` | ✅ |
| Clean Architecture verificada por teste | `import-linter` · mypy strict no domínio | ✅ |
| DevSecOps (gitleaks, pip-audit, cobertura, branch protection) | `.github/workflows/ci.yml` | ✅ |
| Spec-Driven Development para agentes | `specs/` · `AGENTS.md` | ✅ |
| RAG / base de conhecimento (SQLite FTS5, chunking por heading, citações) | `domain/knowledge.py` · `infrastructure/kb/` · [busca ao vivo](conhecimento/) | ✅ |
| MCP server com allow-list e auditoria append-only | `presentation/mcp/` · `infrastructure/audit/` · [playground](mcp/) | ✅ |
| Agente de code review governado (gate, schema, política, dry-run, publicação idempotente) | `domain/review.py` · `application/review.py` · [como funciona](revisao/) | ✅ |
| Segurança de agentes (prompt-injection suite, redação de eco do prompt, identidade própria para publicar) | `tests/security/test_prompt_injection.py` · `prompts/` | ✅ |

!!! note "Nenhum dado real de qualquer organização"
    Repositórios, pessoas, incidentes e documentos do demo são sintéticos. O observatório usa apenas
    repositórios **públicos** e nunca identifica pessoas.

<p class="mx-panel-sub">Feito por <a href="https://www.linkedin.com/in/michel-bueno-9309b712b">Michel Bueno</a> · MIT</p>
