# Observatório público

Métricas **DORA** e de **fluxo de PR** calculadas pelo Maestro sobre repositórios open-source reais — o
próprio `bife29/maestro` e um conjunto curado de projetos Python. Um GitHub Action roda `maestro observe`
toda segunda-feira, anexa a rodada a [`docs/data/observatory.json`](data/observatory.json) e publica esta
página. Sem servidor, sem banco, sem credencial além do token do próprio runner.

<div id="obs-status" class="admonition info"><p class="admonition-title">Carregando…</p><p>Lendo <code>data/observatory.json</code>.</p></div>

<div class="obs-toolbar" markdown>
<label for="obs-run">Rodada</label> <select id="obs-run"></select>
</div>

## Níveis por repositório

<div id="obs-levels"></div>

## Tendência mensal

<label for="obs-repo">Repositório</label> <select id="obs-repo"></select>

<div id="obs-trend"></div>

## Fluxo de pull requests

<div id="obs-prflow"></div>

## Histórico das rodadas

Como o nível *overall* de cada repositório evoluiu entre as rodadas do cron — é isto que torna a página viva.

<div id="obs-history"></div>

## Como lemos DORA em open-source

Projetos open-source não têm "deploy em produção" nem "incidente" formais. O provider `github_public`
aplica **proxies explícitos** — e os publica no próprio JSON (`proxies`) para que ninguém leia os números sem
o contexto:

| Métrica | Proxy | Limite |
|---|---|---|
| Deployment | Release publicada (não-draft) | 300 releases mais recentes |
| Lead time | Para cada release, o commit de **idade mediana** entre a release anterior e esta; `published_at − authored_at`. Mediana entre releases | 1.000 commits mais recentes |
| Incidente | Issue com label `bug` criada no período; `started_at = created_at`, `resolved_at = closed_at` | 300 issues; PRs excluídas |
| Change failure | Issue de bug aberta até **7 dias** após uma release é atribuída a ela | janela configurável |
| PR flow | Amostra das **40 PRs mais recentes** do período, com detalhe e reviews; `review_rounds` = `CHANGES_REQUESTED` + 1; `ai_reviewed` = review por conta *Bot* | amostra configurável |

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
