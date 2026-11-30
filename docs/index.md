# 🎼 Maestro

**AI-native engineering management toolkit — MCP · RAG · agents · DORA**

Coordenar times de engenharia hoje é coordenar **pessoas e agentes**. O Maestro reúne, em um toolkit
genérico, reproduzível e auditável, as práticas para isso: servidores **MCP** que deixam a esteira
consultável em linguagem natural, uma base de conhecimento **RAG**, **agentes que revisam PRs** com schema,
auditoria e humano no circuito, **métricas DORA** geradas automaticamente e um fluxo **SDD**
(constitution → SPEC → PLAN → TASKS).

<div class="grid cards" markdown>

-   :material-chart-timeline-variant:{ .lg .middle } **Observatório público**

    ---

    DORA e fluxo de PR de repositórios open-source reais — incluindo o próprio Maestro — recalculados toda
    semana por um GitHub Action e renderizados aqui, sem servidor.

    [:octicons-arrow-right-24: Ver o observatório](observatorio.md)

-   :material-shield-check:{ .lg .middle } **Governança**

    ---

    Baseline de requisitos não-funcionais para plataformas com agentes de IA: allow-list, schema na saída,
    human-in-the-loop, auditoria append-only, sem PII.

    [:octicons-arrow-right-24: Como aplicamos](governanca.md)

-   :material-map-marker-path:{ .lg .middle } **Roadmap**

    ---

    Seis fases com critério de "pronto" próprio. Fases 0 e 1 concluídas; slice 5b (observatório) em
    andamento.

    [:octicons-arrow-right-24: Fases](roadmap.md)

-   :material-github:{ .lg .middle } **Código**

    ---

    Python 3.12+, Clean Architecture verificada por import-linter, cobertura ≥ 85 %, gitleaks e pip-audit em CI.

    [:octicons-arrow-right-24: github.com/bife29/maestro](https://github.com/bife29/maestro)

</div>

## Quick start

```bash
git clone https://github.com/bife29/maestro && cd maestro
python -m venv .venv && . .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
maestro demo        # seed → métricas DORA → fluxo de PR → 4 gráficos
```

Tudo roda **offline, sem credencial**, sobre um dataset sintético gerado pelo próprio projeto.

![DORA — tendência mensal (dataset sintético)](assets/charts/dora_trend.png)

> O "Overall" é o **pior** dos quatro níveis — um time é tão rápido quanto sua capacidade mais lenta.
> A regra é deliberada e vive em `domain/metrics.py`.

!!! note "Nenhum dado real de qualquer organização"
    Repositórios, pessoas, incidentes e documentos do demo são sintéticos (`atlas-*`). O observatório usa
    apenas repositórios **públicos** e nunca identifica pessoas.
