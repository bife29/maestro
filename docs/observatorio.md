---
title: Observatório
hide:
  - navigation
  - toc
---

<div class="mx-hero" markdown>
<div class="mx-eyebrow"><span>SPEC-002</span> · <span>cron semanal</span> · <span>custo zero</span></div>

# O projeto que mede engenharia se mede em público

<p class="mx-lead">Métricas <strong>DORA</strong> e de <strong>fluxo de PR</strong> calculadas pelo Maestro sobre repositórios open-source reais — o próprio <code>bife29/maestro</code> e um conjunto curado de projetos Python. Toda segunda-feira um GitHub Action recalcula, anexa a rodada ao histórico e republica esta página. Sem servidor, sem banco, sem credencial.</p>

<div class="mx-actions">
<span class="mx-live" id="obs-live"><span class="mx-dot" aria-hidden="true"></span><span>carregando…</span></span>
<a class="mx-btn" href="../data/observatory.json">JSON bruto</a>
<a class="mx-btn" href="https://github.com/bife29/maestro/actions/workflows/observe.yml">Ver o cron</a>
</div>
</div>

<div class="mx-status mx-skeleton" id="obs-status" aria-live="polite"></div>

<div class="mx-grid mx-grid--kpi" id="obs-kpis"><div class="mx-skeleton"></div><div class="mx-skeleton"></div><div class="mx-skeleton"></div><div class="mx-skeleton"></div></div>

<div class="mx-toolbar">
<div><label for="obs-run">Rodada</label><select id="obs-run" class="mx-select"></select></div>
<span class="mx-panel-sub">Toque em um repositório para abrir a tendência mensal.</span>
</div>

## Repositórios

<div class="mx-grid mx-grid--repos" id="obs-repos"><div class="mx-skeleton"></div><div class="mx-skeleton"></div><div class="mx-skeleton"></div></div>

<div class="mx-panel">
<div class="mx-panel-title"><h2>Mapa de níveis</h2><span class="mx-panel-sub">Overall = pior das quatro métricas</span></div>
<div class="mx-chart mx-chart--scroll mx-skeleton" id="obs-levels"></div>
</div>

<div class="mx-panel" id="obs-trend-panel">
<div class="mx-panel-title"><h2>Tendência mensal</h2><span class="mx-panel-sub" id="obs-trend-sub"></span></div>
<div class="mx-chart mx-skeleton" id="obs-trend"></div>
</div>

<div class="mx-panel">
<div class="mx-panel-title"><h2>Fluxo de pull requests</h2><span class="mx-panel-sub">amostra das PRs mais recentes de cada repositório</span></div>
<div class="mx-chart mx-chart--scroll mx-skeleton" id="obs-prflow"></div>
</div>

<div class="mx-panel">
<div class="mx-panel-title"><h2>Histórico das rodadas</h2><span class="mx-panel-sub">clique na legenda para destacar um repositório</span></div>
<div class="mx-chart mx-skeleton" id="obs-history"></div>
</div>

## Como lemos DORA em open-source

Projetos open-source não têm "deploy em produção" nem "incidente" formais. O provider `github_public`
aplica **proxies explícitos** — e os publica no próprio JSON (`proxies`) para que ninguém leia os números sem
o contexto:

<div class="mx-table-wrap" markdown>

| Métrica | Proxy | Limite |
|---|---|---|
| Deployment | Release publicada (não-draft) | 300 releases mais recentes |
| Lead time | Para cada release, o commit de **idade mediana** entre a release anterior e esta; `published_at − authored_at`. Mediana entre releases | 1.000 commits mais recentes |
| Incidente | Issue com label `bug` criada no período; `started_at = created_at`, `resolved_at = closed_at` | 300 issues; PRs excluídas |
| Change failure | Issue de bug aberta até **7 dias** após uma release é atribuída a ela | janela configurável |
| PR flow | Amostra das **40 PRs mais recentes** do período, com detalhe e reviews; `review_rounds` = `CHANGES_REQUESTED` + 1; `ai_reviewed` = review por conta *Bot* | amostra configurável |

</div>

!!! warning "Métrica é de time, nunca de pessoa"
    O provider descarta logins: todo `author_id` é `"anon"`. Nenhum nome, login, e-mail ou avatar entra no
    JSON publicado. DORA mede **capacidade do sistema de entrega**, não produtividade individual — usar estes
    números para ranquear pessoas é uso indevido.

!!! tip "Reproduzir localmente"
    ```bash
    export GITHUB_TOKEN=...            # opcional; sem token a API pública dá 60 req/h
    MAESTRO_DEVOPS__PROVIDER=github_public maestro observe --months 12
    ```
    Os repositórios observados estão em `maestro.toml` → `[observatory].repos`.
