---
title: Base de conhecimento
hide:
  - navigation
  - toc
---

<div class="mx-hero" markdown>
<div class="mx-eyebrow"><span>Fase 2</span> · <span>RAG sem LLM</span> · <span>busca no navegador</span></div>

# Pergunte à base de conhecimento

<p class="mx-lead">Os mesmos <strong>40 documentos sintéticos</strong> que o <code>maestro kb ask</code> consulta — ADRs, runbooks, post-mortems, padrão arquitetural e baseline de segurança de uma empresa fictícia — pesquisáveis aqui, no seu navegador, com <strong>citação de fonte e seção</strong>. Sem backend, sem LLM: recuperação lexical determinística. É exatamente o que o <a href="../revisao/">agente de revisão</a> cita como fundamento dos achados.</p>

<div class="mx-actions">
<span class="mx-live" id="kb-live"><span class="mx-dot" aria-hidden="true"></span><span>carregando…</span></span>
<a class="mx-btn" href="../data/kb.json">kb.json</a>
<a class="mx-btn" href="https://github.com/bife29/maestro/blob/main/src/maestro/application/seed_docs.py">Como o corpus é gerado</a>
</div>
</div>

<div class="mx-panel">
<div class="mx-search">
<input id="kb-q" class="mx-input" type="search" placeholder="ex.: rotação de chave derrubou o login · SQL por concatenação · dead-letter queue" autocomplete="off" aria-label="Pergunta">
<select id="kb-project" class="mx-select" aria-label="Projeto"><option value="">todos os projetos</option></select>
<select id="kb-topic" class="mx-select" aria-label="Tema"><option value="">todos os temas</option></select>
</div>
<div class="mx-pills" id="kb-examples"></div>
<div class="mx-split">
<div id="kb-results" class="mx-results" aria-live="polite"></div>
<aside class="mx-side">
<div class="mx-panel-title"><h3>Por que este resultado?</h3><span class="mx-panel-sub">score BM25 por documento</span></div>
<div class="mx-chart" id="kb-scores"></div>
</aside>
</div>
</div>

<div class="mx-grid mx-grid--kpi" id="kb-kpis"></div>

<div class="mx-panel">
<div class="mx-panel-title"><h2>Grafo de conhecimento</h2><span class="mx-panel-sub">nó = documento · cor = tema · aresta = vocabulário em comum · clique para pesquisar</span></div>
<div class="mx-chart" id="kb-graph"></div>
</div>

<div class="mx-grid mx-grid--two">
<div class="mx-panel">
<div class="mx-panel-title"><h2>Mapa do corpus</h2><span class="mx-panel-sub">documentos por projeto × tema · clique filtra a busca</span></div>
<div class="mx-chart" id="kb-map"></div>
</div>
<div class="mx-panel">
<div class="mx-panel-title"><h2>Linha do tempo</h2><span class="mx-panel-sub">quando cada documento foi atualizado</span></div>
<div class="mx-chart" id="kb-timeline"></div>
</div>
</div>

## Como funciona

| Etapa | Na CLI (`maestro kb`) | Nesta página |
|---|---|---|
| Corpus | `maestro seed` gera 40 documentos determinísticos com front-matter `project`/`topic`/`updated` | o mesmo corpus, exportado por `maestro kb export` para `data/kb.json` a cada deploy |
| Chunking | por heading, trilha `H1 > H2`, teto por parágrafo (`domain/knowledge.py`) | idêntico — os chunks vêm prontos no JSON |
| Ranking | SQLite FTS5, BM25 com peso no heading, melhor trecho por documento | MiniSearch (BM25) no navegador, mesmo peso no heading, melhor trecho por documento |
| Resposta | trechos + fonte (`arquivo > seção`), sem LLM | igual |

!!! note "Por que sem LLM nesta fase"
    Recuperação precisa ser **auditável e reprodutível** antes de qualquer síntese. O [agente de revisão](revisao.md) cita exatamente estes trechos como fundamento dos achados (`[n] caminho#seção` em cada linha do parecer) — se a busca não for confiável, a resposta do agente não é.
