/* Observatório público — renders docs/data/observatory.json with Vega-Lite (SPEC-002 F-15, D-06).
   No backend: the JSON is written by `maestro observe` in GitHub Actions and served by GitHub Pages. */
(function () {
  "use strict";

  const LEVELS = ["low", "medium", "high", "elite"];
  const LEVEL_COLORS = ["#dc2626", "#f59e0b", "#16a34a", "#15803d"];
  const METRICS = [
    { key: "deployment_frequency_per_week", level: "frequency_level", label: "Deploys / semana", fmt: ".2f" },
    { key: "lead_time_hours_p50", level: "lead_time_level", label: "Lead time p50 (h)", fmt: ".0f" },
    { key: "change_failure_rate", level: "cfr_level", label: "Change failure rate", fmt: ".0%" },
    { key: "mttr_hours_p50", level: "mttr_level", label: "MTTR p50 (h)", fmt: ".0f" },
  ];
  const EMBED = { actions: false, renderer: "svg" };

  function byId(id) {
    return document.getElementById(id);
  }

  function setStatus(kind, title, body) {
    const el = byId("obs-status");
    if (!el) return;
    el.className = "admonition " + kind;
    el.innerHTML = '<p class="admonition-title">' + title + "</p><p>" + body + "</p>";
  }

  function levelScale() {
    return { domain: LEVELS, range: LEVEL_COLORS };
  }

  function levelsSpec(run) {
    const rows = [];
    run.repositories.forEach((r) => {
      METRICS.forEach((m) => {
        const v = r.dora[m.key];
        rows.push({
          repository: r.repository,
          metric: m.label,
          level: r.dora[m.level],
          text: v === null || v === undefined ? "—" : formatNumber(v, m.fmt),
        });
      });
      rows.push({ repository: r.repository, metric: "Overall", level: r.dora.overall_level, text: r.dora.overall_level });
    });
    return {
      $schema: "https://vega.github.io/schema/vega-lite/v5.json",
      width: "container",
      height: { step: 34 },
      data: { values: rows },
      encoding: {
        y: { field: "repository", type: "nominal", title: null, sort: null },
        x: { field: "metric", type: "nominal", title: null, sort: METRICS.map((m) => m.label).concat(["Overall"]), axis: { orient: "top", labelAngle: 0 } },
      },
      layer: [
        { mark: { type: "rect", cornerRadius: 4 }, encoding: { color: { field: "level", type: "ordinal", scale: levelScale(), legend: { title: "Nível", orient: "bottom" } } } },
        { mark: { type: "text", fontWeight: "bold", color: "white" }, encoding: { text: { field: "text" }, tooltip: [{ field: "repository" }, { field: "metric" }, { field: "text", title: "valor" }, { field: "level", title: "nível" }] } },
      ],
    };
  }

  function trendSpec(snapshot) {
    const rows = [];
    snapshot.monthly.forEach((p) => {
      METRICS.forEach((m) => {
        rows.push({ month: p.period_end, metric: m.label, value: p[m.key], level: p[m.level] });
      });
    });
    return {
      $schema: "https://vega.github.io/schema/vega-lite/v5.json",
      data: { values: rows },
      facet: { row: { field: "metric", type: "nominal", title: null, sort: METRICS.map((m) => m.label), header: { labelAngle: 0, labelAlign: "left" } } },
      resolve: { scale: { y: "independent" } },
      spec: {
        width: "container",
        height: 110,
        layer: [
          { mark: { type: "line", interpolate: "monotone", color: "#64748b" }, encoding: { x: { field: "month", type: "temporal", title: null }, y: { field: "value", type: "quantitative", title: null, scale: { zero: true } } } },
          { mark: { type: "point", filled: true, size: 70 }, encoding: { x: { field: "month", type: "temporal" }, y: { field: "value", type: "quantitative" }, color: { field: "level", type: "ordinal", scale: levelScale(), legend: null }, tooltip: [{ field: "month", type: "temporal", format: "%d/%m/%Y", title: "janela até" }, { field: "metric" }, { field: "value", title: "valor", format: ".2f" }, { field: "level", title: "nível" }] } },
        ],
      },
    };
  }

  function prFlowSpec(run) {
    const rows = [];
    run.repositories.forEach((r) => {
      const f = r.pr_flow;
      if (!f) return;
      rows.push({ repository: r.repository, metric: "1º review p50 (h)", value: f.time_to_first_review_hours_p50 });
      rows.push({ repository: r.repository, metric: "Ciclo p50 (h)", value: f.cycle_time_hours_p50 });
      rows.push({ repository: r.repository, metric: "Tamanho médio (linhas)", value: f.size_lines_mean });
      rows.push({ repository: r.repository, metric: "Retrabalho (%)", value: f.rework_rate * 100 });
      rows.push({ repository: r.repository, metric: "Revisadas por bot/IA (%)", value: f.ai_reviewed_rate * 100 });
    });
    return {
      $schema: "https://vega.github.io/schema/vega-lite/v5.json",
      data: { values: rows },
      facet: { column: { field: "metric", type: "nominal", title: null, sort: null } },
      resolve: { scale: { x: "independent" } },
      spec: {
        width: 150,
        height: { step: 26 },
        mark: { type: "bar", cornerRadiusEnd: 3, color: "#2563eb" },
        encoding: {
          y: { field: "repository", type: "nominal", title: null, sort: null },
          x: { field: "value", type: "quantitative", title: null, scale: { zero: true } },
          tooltip: [{ field: "repository" }, { field: "metric" }, { field: "value", format: ".1f" }],
        },
      },
    };
  }

  function historySpec(file) {
    const rows = [];
    file.runs.forEach((run) => {
      run.repositories.forEach((r) => {
        rows.push({ run: run.run_date, repository: r.repository, level: r.dora.overall_level, rank: LEVELS.indexOf(r.dora.overall_level) });
      });
    });
    return {
      $schema: "https://vega.github.io/schema/vega-lite/v5.json",
      width: "container",
      height: 220,
      data: { values: rows },
      encoding: {
        x: { field: "run", type: "ordinal", title: "rodada", axis: { labelAngle: -40 } },
        y: { field: "rank", type: "quantitative", title: "overall", scale: { domain: [0, 3] }, axis: { values: [0, 1, 2, 3], labelExpr: "['low','medium','high','elite'][datum.value]" } },
        color: { field: "repository", type: "nominal", legend: { orient: "bottom", columns: 3 } },
        tooltip: [{ field: "run", title: "rodada" }, { field: "repository" }, { field: "level", title: "overall" }],
      },
      layer: [{ mark: { type: "line", interpolate: "step-after", strokeWidth: 2 } }, { mark: { type: "point", filled: true, size: 60 } }],
    };
  }

  function formatNumber(value, fmt) {
    if (fmt === ".0%") return Math.round(value * 100) + "%";
    if (fmt === ".0f") return Math.round(value).toString();
    return Number(value).toFixed(2);
  }

  function fillSelect(select, values, labels) {
    select.innerHTML = "";
    values.forEach((v, i) => {
      const opt = document.createElement("option");
      opt.value = v;
      opt.textContent = labels ? labels[i] : v;
      select.appendChild(opt);
    });
  }

  function render(file) {
    const runSelect = byId("obs-run");
    const repoSelect = byId("obs-repo");
    const runs = file.runs.slice().reverse();
    fillSelect(runSelect, runs.map((r) => r.run_date), runs.map((r) => r.run_date + " · " + r.repositories.length + " repos · " + r.source));

    function drawRun() {
      const run = runs.find((r) => r.run_date === runSelect.value) || runs[0];
      vegaEmbed("#obs-levels", levelsSpec(run), EMBED);
      vegaEmbed("#obs-prflow", prFlowSpec(run), EMBED);
      const names = run.repositories.map((r) => r.repository);
      const keep = names.includes(repoSelect.value) ? repoSelect.value : names[0];
      fillSelect(repoSelect, names);
      repoSelect.value = keep;
      drawTrend(run);
    }
    function drawTrend(run) {
      const snap = run.repositories.find((r) => r.repository === repoSelect.value) || run.repositories[0];
      if (snap) vegaEmbed("#obs-trend", trendSpec(snap), EMBED);
    }

    runSelect.onchange = drawRun;
    repoSelect.onchange = () => drawTrend(runs.find((r) => r.run_date === runSelect.value) || runs[0]);
    drawRun();
    vegaEmbed("#obs-history", historySpec(file), EMBED);

    const last = runs[0];
    setStatus(
      "success",
      "Última rodada: " + last.run_date,
      runs.length + " rodada(s) no histórico · janela de " + last.months + " meses até " + new Date(last.end).toLocaleDateString("pt-BR") + " · fonte <code>" + last.source + "</code> · schema v" + file.schema_version
    );
  }

  function init() {
    if (!byId("obs-levels") || typeof vegaEmbed === "undefined") return;
    fetch("../data/observatory.json", { cache: "no-cache" })
      .then((r) => {
        if (!r.ok) throw new Error("HTTP " + r.status);
        return r.json();
      })
      .then((file) => {
        if (!file.runs || !file.runs.length) {
          setStatus("warning", "Sem rodadas ainda", "O primeiro cron ainda não rodou. Execute <code>maestro observe</code> ou dispare o workflow <code>observe</code>.");
          return;
        }
        render(file);
      })
      .catch((err) => setStatus("failure", "Não foi possível carregar o observatório", String(err)));
  }

  if (typeof document$ !== "undefined") {
    document$.subscribe(init); // mkdocs-material instant navigation
  } else {
    document.addEventListener("DOMContentLoaded", init);
  }
})();
