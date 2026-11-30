/* Observatório público — renderiza docs/data/observatory.json (SPEC-002 F-15, D-06).
   Sem backend: JSON escrito por `maestro observe` no GitHub Actions, servido pelo GitHub Pages.
   "Vivo": relógio da última/próxima rodada, auto-refresh do JSON, gráficos reativos a tema e largura. */
(function () {
  "use strict";

  const LEVELS = ["low", "medium", "high", "elite"];
  const COLORS = { low: "#ef4444", medium: "#f59e0b", high: "#84cc16", elite: "#22c55e" };
  const METRICS = [
    { key: "deployment_frequency_per_week", level: "frequency_level", label: "Deploys/sem", long: "Frequência de deploy (por semana)", fmt: "num2" },
    { key: "lead_time_hours_p50", level: "lead_time_level", label: "Lead time", long: "Lead time p50", fmt: "hours" },
    { key: "change_failure_rate", level: "cfr_level", label: "CFR", long: "Change failure rate", fmt: "pct" },
    { key: "mttr_hours_p50", level: "mttr_level", label: "MTTR", long: "MTTR p50", fmt: "hours" },
  ];
  const REFRESH_MS = 10 * 60 * 1000;
  const REDUCED = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

  // ── formatação ────────────────────────────────────────────────────────────
  function fmt(value, kind) {
    if (value === null || value === undefined || Number.isNaN(value)) return "—";
    if (kind === "pct") return Math.round(value * 100) + "%";
    if (kind === "hours") {
      if (value < 1) return Math.round(value * 60) + " min";
      if (value < 48) return value.toFixed(1).replace(".", ",") + " h";
      if (value < 24 * 60) return (value / 24).toFixed(1).replace(".", ",") + " d";
      return Math.round(value / 24) + " d";
    }
    if (kind === "int") return String(Math.round(value));
    return Number(value).toFixed(2).replace(".", ",");
  }
  function relTime(date) {
    const diff = Date.now() - date.getTime();
    const h = Math.floor(diff / 36e5);
    if (h < 1) return "há minutos";
    if (h < 24) return `há ${h} h`;
    const d = Math.floor(h / 24);
    return d === 1 ? "ontem" : `há ${d} dias`;
  }
  function nextMonday06() {
    const now = new Date();
    const next = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate(), 6, 0, 0));
    const day = next.getUTCDay();
    let add = (8 - day) % 7;
    if (add === 0 && next <= now) add = 7;
    next.setUTCDate(next.getUTCDate() + add);
    return next;
  }
  function countdown(to) {
    const ms = to - Date.now();
    if (ms <= 0) return "rodando agora";
    const d = Math.floor(ms / 864e5), h = Math.floor((ms % 864e5) / 36e5), m = Math.floor((ms % 36e5) / 6e4);
    return d > 0 ? `em ${d} d ${h} h` : `em ${h} h ${m} min`;
  }
  function animateNumber(el, to, kind) {
    if (REDUCED || to === null || to === undefined || typeof to !== "number") { el.textContent = fmt(to, kind); return; }
    const start = performance.now(), dur = 900;
    const step = (t) => {
      const p = Math.min(1, (t - start) / dur), e = 1 - Math.pow(1 - p, 3);
      el.textContent = fmt(to * e, kind);
      if (p < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  }
  const badge = (lvl) => `<span class="mx-badge mx-badge--${lvl}">${lvl}</span>`;
  const dot = (lvl) => `<i class="mx-dotlevel mx-dotlevel--${lvl}"></i>`;

  // ── tema para Vega ────────────────────────────────────────────────────────
  function isDark() { return document.body.getAttribute("data-md-color-scheme") === "slate"; }
  function vegaConfig() {
    const dark = isDark();
    const text = dark ? "#e5e7eb" : "#0f172a", muted = dark ? "#94a3b8" : "#64748b", grid = dark ? "rgba(148,163,184,.14)" : "rgba(15,23,42,.08)";
    return {
      background: "transparent",
      font: "Inter, system-ui, sans-serif",
      axis: { labelColor: muted, titleColor: muted, gridColor: grid, domainColor: grid, tickColor: grid, labelFontSize: 11, titleFontSize: 11 },
      legend: { labelColor: text, titleColor: muted, labelFontSize: 11, titleFontSize: 11 },
      header: { labelColor: text, titleColor: text, labelFontSize: 12 },
      view: { stroke: null },
      title: { color: text },
    };
  }
  const EMBED = () => ({ actions: false, renderer: "svg", config: vegaConfig() });
  const levelScale = { domain: LEVELS, range: LEVELS.map((l) => COLORS[l]) };

  // ── specs ─────────────────────────────────────────────────────────────────
  function sparkSpec(snapshot) {
    const rows = snapshot.monthly.map((p) => ({ m: p.period_end, v: p.deployments, lvl: p.overall_level }));
    return {
      $schema: "https://vega.github.io/schema/vega-lite/v5.json", width: "container", height: 44, padding: 0,
      data: { values: rows },
      layer: [
        { mark: { type: "area", interpolate: "monotone", opacity: 0.18, color: "#6366f1" }, encoding: { x: { field: "m", type: "temporal", axis: null }, y: { field: "v", type: "quantitative", axis: null, scale: { zero: true } } } },
        { mark: { type: "line", interpolate: "monotone", strokeWidth: 2, color: "#6366f1" }, encoding: { x: { field: "m", type: "temporal" }, y: { field: "v", type: "quantitative" } } },
        { mark: { type: "point", filled: true, size: 28 }, encoding: { x: { field: "m", type: "temporal" }, y: { field: "v", type: "quantitative" }, color: { field: "lvl", type: "ordinal", scale: levelScale, legend: null }, tooltip: [{ field: "m", type: "temporal", format: "%b/%y", title: "janela" }, { field: "v", title: "releases" }, { field: "lvl", title: "overall" }] } },
      ],
    };
  }

  function heatSpec(run) {
    const rows = [];
    run.repositories.forEach((r) => {
      METRICS.forEach((m) => rows.push({ repo: r.repository, metric: m.label, level: r.dora[m.level], text: fmt(r.dora[m.key], m.fmt) }));
      rows.push({ repo: r.repository, metric: "Overall", level: r.dora.overall_level, text: r.dora.overall_level });
    });
    return {
      $schema: "https://vega.github.io/schema/vega-lite/v5.json", width: "container", height: { step: 36 },
      data: { values: rows },
      encoding: {
        y: { field: "repo", type: "nominal", title: null, sort: null, axis: { labelLimit: 180 } },
        x: { field: "metric", type: "nominal", title: null, sort: METRICS.map((m) => m.label).concat(["Overall"]), axis: { orient: "top", labelAngle: 0 } },
      },
      layer: [
        { mark: { type: "rect", cornerRadius: 8, stroke: "transparent", strokeWidth: 3 }, encoding: { color: { field: "level", type: "ordinal", scale: levelScale, legend: null }, opacity: { condition: { param: "hov", value: 1 }, value: 0.78 } }, params: [{ name: "hov", select: { type: "point", on: "pointerover", clear: "pointerout" } }] },
        { mark: { type: "text", fontWeight: 700, fontSize: 12, color: "#fff" }, encoding: { text: { field: "text" }, tooltip: [{ field: "repo" }, { field: "metric" }, { field: "text", title: "valor" }, { field: "level", title: "nível" }] } },
      ],
    };
  }

  function trendSpec(snapshot) {
    const rows = [];
    snapshot.monthly.forEach((p) => METRICS.forEach((m) => rows.push({ month: p.period_end, metric: m.long, value: p[m.key], level: p[m.level] })));
    return {
      $schema: "https://vega.github.io/schema/vega-lite/v5.json",
      data: { values: rows },
      facet: { row: { field: "metric", type: "nominal", title: null, sort: METRICS.map((m) => m.long), header: { labelAngle: 0, labelAlign: "left", labelOrient: "top", labelAnchor: "start", labelFontWeight: 600 } } },
      resolve: { scale: { y: "independent" } },
      spec: {
        width: "container", height: 96,
        encoding: { x: { field: "month", type: "temporal", title: null, axis: { format: "%b/%y", labelAngle: 0 } }, y: { field: "value", type: "quantitative", title: null, scale: { zero: true } } },
        layer: [
          { mark: { type: "area", interpolate: "monotone", opacity: 0.12, color: "#6366f1" } },
          { mark: { type: "line", interpolate: "monotone", strokeWidth: 2, color: "#6366f1" } },
          { mark: { type: "point", filled: true, size: 70 }, encoding: { color: { field: "level", type: "ordinal", scale: levelScale, legend: null }, tooltip: [{ field: "month", type: "temporal", format: "%d/%m/%Y", title: "janela até" }, { field: "metric" }, { field: "value", title: "valor", format: ".2f" }, { field: "level", title: "nível" }] } },
        ],
      },
    };
  }

  function prFlowSpec(run) {
    const rows = [];
    run.repositories.forEach((r) => {
      const f = r.pr_flow; if (!f) return;
      rows.push({ repo: r.repository, metric: "1º review p50 (h)", value: f.time_to_first_review_hours_p50 });
      rows.push({ repo: r.repository, metric: "Ciclo p50 (h)", value: f.cycle_time_hours_p50 });
      rows.push({ repo: r.repository, metric: "Tamanho médio (linhas)", value: f.size_lines_mean });
      rows.push({ repo: r.repository, metric: "Retrabalho (%)", value: f.rework_rate * 100 });
      rows.push({ repo: r.repository, metric: "Review por bot/IA (%)", value: f.ai_reviewed_rate * 100 });
    });
    const narrow = window.innerWidth < 720;
    return {
      $schema: "https://vega.github.io/schema/vega-lite/v5.json",
      data: { values: rows },
      facet: narrow
        ? { row: { field: "metric", type: "nominal", title: null, sort: null, header: { labelAngle: 0, labelAlign: "left", labelOrient: "top", labelAnchor: "start", labelFontWeight: 600 } } }
        : { column: { field: "metric", type: "nominal", title: null, sort: null, header: { labelFontWeight: 600 } } },
      resolve: { scale: { x: "independent" } },
      spec: {
        width: narrow ? "container" : 150, height: { step: 24 },
        mark: { type: "bar", cornerRadiusEnd: 6, color: "#6366f1" },
        encoding: {
          y: { field: "repo", type: "nominal", title: null, sort: null, axis: narrow ? { labelLimit: 140 } : undefined },
          x: { field: "value", type: "quantitative", title: null, scale: { zero: true } },
          opacity: { condition: { param: "h2", value: 1 }, value: 0.75 },
          tooltip: [{ field: "repo" }, { field: "metric" }, { field: "value", format: ".1f" }],
        },
        params: [{ name: "h2", select: { type: "point", on: "pointerover", clear: "pointerout" } }],
      },
    };
  }

  function historySpec(file) {
    const rows = [];
    file.runs.forEach((run) => run.repositories.forEach((r) => rows.push({ run: run.run_date, repo: r.repository, level: r.dora.overall_level, rank: LEVELS.indexOf(r.dora.overall_level) })));
    return {
      $schema: "https://vega.github.io/schema/vega-lite/v5.json", width: "container", height: 220,
      data: { values: rows },
      encoding: {
        x: { field: "run", type: "ordinal", title: "rodada semanal", axis: { labelAngle: -35 } },
        y: { field: "rank", type: "quantitative", title: "overall", scale: { domain: [0, 3] }, axis: { values: [0, 1, 2, 3], labelExpr: "['low','medium','high','elite'][datum.value]" } },
        color: { field: "repo", type: "nominal", legend: { orient: "bottom", columns: window.innerWidth < 720 ? 2 : 3, title: null } },
        opacity: { condition: { param: "sel", value: 1 }, value: 0.2 },
        tooltip: [{ field: "run", title: "rodada" }, { field: "repo" }, { field: "level", title: "overall" }],
      },
      layer: [
        { params: [{ name: "sel", select: { type: "point", fields: ["repo"] }, bind: "legend" }], mark: { type: "line", interpolate: "step-after", strokeWidth: 2.5 } },
        { mark: { type: "point", filled: true, size: 70 } },
      ],
    };
  }

  // ── render ────────────────────────────────────────────────────────────────
  const state = { file: null, runDate: null, repo: null, views: [] };

  function embed(target, spec) {
    const el = typeof target === "string" ? $(target) : target;
    if (!el) return;
    el.classList.remove("mx-skeleton");
    return vegaEmbed(el, spec, EMBED()).then((r) => state.views.push(r.view)).catch((e) => console.warn("vega", e));
  }

  function currentRun() { return state.file.runs.find((r) => r.run_date === state.runDate) || state.file.runs[state.file.runs.length - 1]; }

  function renderKpis(run) {
    const repos = run.repositories, n = repos.length;
    const count = (lvl) => repos.filter((r) => r.dora.overall_level === lvl).length;
    const totalDeploys = repos.reduce((a, r) => a + r.dora.deployments, 0);
    const leads = repos.map((r) => r.dora.lead_time_hours_p50).filter((v) => v !== null).sort((a, b) => a - b);
    const leadMed = leads.length ? leads[Math.floor(leads.length / 2)] : null;
    const best = repos.slice().sort((a, b) => LEVELS.indexOf(b.dora.overall_level) - LEVELS.indexOf(a.dora.overall_level) || b.dora.deployments - a.dora.deployments)[0];
    const prs = repos.reduce((a, r) => a + (r.pr_flow ? r.pr_flow.opened : 0), 0);
    const ai = repos.filter((r) => r.pr_flow && r.pr_flow.opened).map((r) => r.pr_flow.ai_reviewed_rate);
    const aiAvg = ai.length ? ai.reduce((a, b) => a + b, 0) / ai.length : null;
    const cards = [
      { label: "Repositórios", value: n, kind: "int", hint: `${count("elite") + count("high")} high/elite · ${count("medium")} medium · ${count("low")} low` },
      { label: "Releases / 12 m", value: totalDeploys, kind: "int", hint: "soma dos repositórios observados" },
      { label: "Lead time mediano", value: leadMed, kind: "hours", hint: "commit → release, p50 entre repos" },
      { label: "PRs amostradas", value: prs, kind: "int", hint: aiAvg === null ? "—" : `${Math.round(aiAvg * 100)}% com review de bot/IA` },
      { label: "Destaque", value: null, kind: null, hint: best ? `${best.repository} · ${best.dora.deployments} releases` : "—", badge: best ? best.dora.overall_level : null },
    ];
    const grid = $("obs-kpis");
    grid.innerHTML = cards.map((c, i) => `
      <div class="mx-card mx-kpi mx-reveal" style="transition-delay:${i * 60}ms">
        <div class="mx-kpi-label">${esc(c.label)}</div>
        <div class="mx-kpi-value" data-i="${i}">${c.badge ? badge(c.badge) : "—"}</div>
        <div class="mx-kpi-hint">${esc(c.hint)}</div>
      </div>`).join("");
    cards.forEach((c, i) => { if (c.kind) animateNumber(grid.querySelector(`[data-i="${i}"]`), c.value, c.kind); });
    reveal(grid);
  }

  function storyFor(r) {
    const d = r.dora;
    if (d.deployments === 0) return "Sem release publicada na janela — DORA não se aplica ainda. É o caso do próprio Maestro antes da v0.1.0.";
    if (d.deployments <= 2) return "Poucas releases na janela: lead time vira o intervalo entre versões, não o tempo de entrega. Limite conhecido do proxy.";
    const weak = METRICS.filter((m) => d[m.level] === "low").map((m) => m.label);
    if (weak.length) return `Overall puxado para baixo por ${weak.join(" e ")} — a regra é deliberada: um time é tão rápido quanto sua capacidade mais lenta.`;
    return "Quatro capacidades equilibradas — o perfil que a literatura DORA associa a times de alta performance.";
  }

  function renderRepos(run) {
    const grid = $("obs-repos");
    grid.innerHTML = run.repositories.map((r, i) => `
      <article class="mx-card mx-card--clickable mx-reveal ${r.repository === state.repo ? "mx-card--selected" : ""}" data-repo="${esc(r.repository)}" style="transition-delay:${i * 50}ms" tabindex="0" role="button" aria-pressed="${r.repository === state.repo}">
        <div class="mx-repo-head">
          <div style="min-width:0">
            <div class="mx-repo-name" title="${esc(r.repository)}">${esc(r.repository)}</div>
            <div class="mx-repo-sub">${esc(r.language)} · ${r.dora.deployments} releases · ${r.pr_flow ? r.pr_flow.opened : 0} PRs</div>
          </div>
          ${badge(r.dora.overall_level)}
        </div>
        <div class="mx-metrics">
          ${METRICS.map((m) => `<div class="mx-metric"><span>${esc(m.label)}</span><b>${dot(r.dora[m.level])}${esc(fmt(r.dora[m.key], m.fmt))}</b></div>`).join("")}
        </div>
        <div class="mx-spark" id="spark-${i}"></div>
        <p class="mx-story">${esc(storyFor(r))}</p>
      </article>`).join("");
    run.repositories.forEach((r, i) => embed(`spark-${i}`, sparkSpec(r)));
    grid.querySelectorAll("[data-repo]").forEach((el) => {
      const pick = () => { state.repo = el.getAttribute("data-repo"); renderTrend(run); grid.querySelectorAll("[data-repo]").forEach((x) => { const on = x === el; x.classList.toggle("mx-card--selected", on); x.setAttribute("aria-pressed", on); }); $("obs-trend-panel").scrollIntoView({ behavior: REDUCED ? "auto" : "smooth", block: "start" }); };
      el.addEventListener("click", pick);
      el.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); pick(); } });
    });
    reveal(grid);
  }

  function renderTrend(run) {
    const snap = run.repositories.find((r) => r.repository === state.repo) || run.repositories[0];
    if (!snap) return;
    state.repo = snap.repository;
    $("obs-trend-sub").textContent = `${snap.repository} · ${run.months} janelas de 30 dias · ponto colorido = nível do mês`;
    embed("obs-trend", trendSpec(snap));
  }

  function renderAll() {
    const run = currentRun();
    state.views.forEach((v) => { try { v.finalize(); } catch (_) { /* noop */ } });
    state.views = [];
    renderKpis(run);
    renderRepos(run);
    embed("obs-levels", heatSpec(run));
    renderTrend(run);
    embed("obs-prflow", prFlowSpec(run));
    embed("obs-history", historySpec(state.file));
    renderStatus(run);
  }

  function renderStatus(run) {
    const last = state.file.runs[state.file.runs.length - 1];
    const runAt = new Date(last.run_at);
    $("obs-live").innerHTML = `<span class="mx-dot" aria-hidden="true"></span><span>última rodada <b>${esc(relTime(runAt))}</b> · próxima <b data-countdown>${esc(countdown(nextMonday06()))}</b></span>`;
    $("obs-status").className = "mx-status";
    $("obs-status").innerHTML = `
      <span>rodada <b>${esc(run.run_date)}</b> de ${state.file.runs.length} no histórico</span>
      <span>janela: ${run.months} meses até ${new Date(run.end).toLocaleDateString("pt-BR")}</span>
      <span>fonte <code>${esc(run.source)}</code> · schema v${state.file.schema_version}</span>
      <span>atualizado ${runAt.toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" })}</span>`;
    const sel = $("obs-run");
    const runs = state.file.runs.slice().reverse();
    sel.innerHTML = runs.map((r) => `<option value="${esc(r.run_date)}" ${r.run_date === run.run_date ? "selected" : ""}>${esc(r.run_date)} · ${r.repositories.length} repos</option>`).join("");
    sel.onchange = () => { state.runDate = sel.value; renderAll(); };
  }

  function reveal(root) {
    const els = root.querySelectorAll(".mx-reveal");
    if (!("IntersectionObserver" in window) || REDUCED) { els.forEach((e) => e.classList.add("is-in")); return; }
    const io = new IntersectionObserver((entries) => entries.forEach((en) => { if (en.isIntersecting) { en.target.classList.add("is-in"); io.unobserve(en.target); } }), { threshold: 0.12 });
    els.forEach((e) => io.observe(e));
  }

  // ── bootstrap ─────────────────────────────────────────────────────────────
  let timers = [];
  function clearTimers() { timers.forEach(clearInterval); timers = []; }

  function load(initial) {
    return fetch("../data/observatory.json", { cache: "no-cache" })
      .then((r) => { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); })
      .then((file) => {
        if (!file.runs || !file.runs.length) { $("obs-status").innerHTML = "Sem rodadas ainda — dispare o workflow <code>observe</code>."; return; }
        const changed = !state.file || JSON.stringify(state.file.runs.map((r) => r.run_date)) !== JSON.stringify(file.runs.map((r) => r.run_date));
        state.file = file;
        if (initial || changed) { state.runDate = file.runs[file.runs.length - 1].run_date; renderAll(); }
      })
      .catch((err) => { $("obs-status").className = "mx-status mx-status--error"; $("obs-status").textContent = "Não foi possível carregar o observatório: " + err; });
  }

  function init() {
    if (!$("obs-kpis") || typeof vegaEmbed === "undefined") return;
    clearTimers();
    state.file = null; state.repo = null;
    load(true);
    timers.push(setInterval(() => { const c = document.querySelector("[data-countdown]"); if (c) c.textContent = countdown(nextMonday06()); }, 30000));
    timers.push(setInterval(() => load(false), REFRESH_MS));
    // re-render em troca de tema (Material alterna data-md-color-scheme) e em resize relevante
    const mo = new MutationObserver(() => { if (state.file) renderAll(); });
    mo.observe(document.body, { attributes: true, attributeFilter: ["data-md-color-scheme"] });
    let w = window.innerWidth, t;
    window.addEventListener("resize", () => { clearTimeout(t); t = setTimeout(() => { if (Math.abs(window.innerWidth - w) > 80 && state.file) { w = window.innerWidth; renderAll(); } }, 250); });
  }

  if (typeof document$ !== "undefined") document$.subscribe(init); else document.addEventListener("DOMContentLoaded", init);
})();
