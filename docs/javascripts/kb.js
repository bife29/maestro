/* Base de conhecimento ao vivo — busca BM25 no navegador (MiniSearch) sobre docs/data/kb.json.
   Mesmo corpus e mesmo chunking da CLI; melhor trecho por documento; fonte citada. Sem backend, sem LLM. */
(function () {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  const EXAMPLES = [
    "rotação de chave derrubou o login",
    "SQL por concatenação",
    "dead-letter queue reprocessar",
    "idempotency key pagamento duplicado",
    "prompt de sistema conteúdo de terceiro",
    "CORS preflight WAF",
  ];
  const fold = (s) => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
  const STOP = new Set(("a o os as um uma de do da dos das em no na nos nos por para com sem sob sobre e ou que se ao aos " +
    "e é foi ser ter como mais menos muito já não sim the of and to in on for").split(" "));
  const plain = (s) => s.replace(/\*\*|__|`/g, "").replace(/^#+\s*/gm, "").replace(/\s+/g, " ").trim();

  let mini = null, data = null, timer = null;
  const TOPIC_COLORS = { arquitetura: "#6366f1", operacao: "#22d3ee", incidente: "#ef4444", padrao: "#a855f7", seguranca: "#f59e0b", processo: "#84cc16", glossario: "#64748b", equipe: "#ec4899", decisoes: "#14b8a6" };
  const colorFor = (t) => TOPIC_COLORS[t] || "#94a3b8";
  const isDark = () => document.body.getAttribute("data-md-color-scheme") === "slate";
  function vegaConfig() {
    const text = isDark() ? "#e5e7eb" : "#0f172a", muted = isDark() ? "#94a3b8" : "#64748b", grid = isDark() ? "rgba(148,163,184,.14)" : "rgba(15,23,42,.08)";
    return { background: "transparent", font: "Inter, system-ui, sans-serif",
      axis: { labelColor: muted, titleColor: muted, gridColor: grid, domainColor: grid, tickColor: grid, labelFontSize: 11 },
      legend: { labelColor: text, titleColor: muted, labelFontSize: 11 }, view: { stroke: null }, title: { color: text } };
  }
  const EMBED = () => ({ actions: false, renderer: "svg", config: vegaConfig() });
  const topicScale = (kb) => { const d = [...new Set(kb.documents.map((x) => x.topic))]; return { domain: d, range: d.map(colorFor) }; };
  let views = [];
  function embed(id, spec) {
    const el = $(id); if (!el) return Promise.resolve(null);
    return vegaEmbed(el, spec, EMBED()).then((r) => { views.push(r.view); return r.view; }).catch((e) => { console.warn("vega", id, e); return null; });
  }

  function init() {
    if (!$("kb-q") || typeof MiniSearch === "undefined") return;
    fetch("../data/kb.json", { cache: "no-cache" })
      .then((r) => { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); })
      .then((kb) => {
        data = kb;
        mini = new MiniSearch({
          fields: ["heading", "text", "title"],
          storeFields: ["id", "path", "title", "heading", "project", "topic", "text"],
          processTerm: (t) => { const f = fold(t); return f.length >= 2 && !STOP.has(f) ? f : null; },
          tokenize: (s) => s.split(/[^\p{L}\p{N}\-]+/u),
          searchOptions: { boost: { heading: 3, title: 2 }, prefix: true, fuzzy: 0.15, combineWith: "OR" },
        });
        mini.addAll(kb.chunks);
        fillFilters(kb);
        renderKpis(kb);
        renderVisuals(kb);
        const mo = new MutationObserver(() => { if (data) { renderVisuals(data); search(); } });
        mo.observe(document.body, { attributes: true, attributeFilter: ["data-md-color-scheme"] });
        let lastW = window.innerWidth, rt;
        window.addEventListener("resize", () => { clearTimeout(rt); rt = setTimeout(() => { if (data && Math.abs(window.innerWidth - lastW) > 80) { lastW = window.innerWidth; renderVisuals(data); } }, 250); });
        $("kb-live").innerHTML = `<span class="mx-dot" aria-hidden="true"></span><span><b>${kb.documents.length}</b> documentos · <b>${kb.chunks.length}</b> trechos · exportado ${new Date(kb.generated_at).toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" })}</span>`;
        $("kb-examples").innerHTML = EXAMPLES.map((e) => `<button type="button" class="mx-pill" data-q="${esc(e)}">${esc(e)}</button>`).join("");
        $("kb-examples").querySelectorAll("[data-q]").forEach((b) => b.addEventListener("click", () => { $("kb-q").value = b.getAttribute("data-q"); search(); }));
        ["kb-q", "kb-project", "kb-topic"].forEach((id) => $(id).addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(search, 120); }));
        // Material binds "s", "f", "/" to its own search; keep typing inside this box
        $("kb-q").addEventListener("keydown", (e) => e.stopPropagation());
        const fromUrl = new URLSearchParams(location.search).get("q");
        $("kb-q").value = fromUrl || EXAMPLES[0];
        search();
      })
      .catch((err) => { $("kb-results").innerHTML = `<p class="mx-status mx-status--error">Não foi possível carregar a base: ${esc(err)}</p>`; });
  }

  function fillFilters(kb) {
    const count = (key) => kb.documents.reduce((m, d) => (m[d[key]] = (m[d[key]] || 0) + 1, m), {});
    const fill = (id, m) => { const sel = $(id); Object.entries(m).sort((a, b) => b[1] - a[1]).forEach(([k, n]) => { const o = document.createElement("option"); o.value = k; o.textContent = `${k} (${n})`; sel.appendChild(o); }); };
    fill("kb-project", count("project"));
    fill("kb-topic", count("topic"));
  }

  function renderKpis(kb) {
    const topics = kb.documents.reduce((m, d) => (m[d.topic] = (m[d.topic] || 0) + 1, m), {});
    const cards = [
      ["Documentos", kb.documents.length, "ADRs, runbooks, post-mortems, padrão, baseline"],
      ["Trechos citáveis", kb.chunks.length, "um por seção (heading)"],
      ["Temas", Object.keys(topics).length, Object.entries(topics).sort((a, b) => b[1] - a[1]).slice(0, 4).map(([k, n]) => `${k} ${n}`).join(" · ")],
      ["Projetos", new Set(kb.documents.map((d) => d.project)).size, "serviços fictícios atlas-*"],
    ];
    $("kb-kpis").innerHTML = cards.map(([l, v, h]) => `<div class="mx-card mx-kpi is-in"><div class="mx-kpi-label">${esc(l)}</div><div class="mx-kpi-value">${esc(v)}</div><div class="mx-kpi-hint">${esc(h)}</div></div>`).join("");
  }

  // ── visuais ───────────────────────────────────────────────────────────────────
  function docTerms(kb) {
    const byDoc = {};
    kb.chunks.forEach((c) => { (byDoc[c.path] = byDoc[c.path] || new Set()); (c.heading + " " + c.text).split(/[^\p{L}\p{N}\-]+/u).forEach((t) => { const f = fold(t); if (f.length >= 5 && !STOP.has(f)) byDoc[c.path].add(f); }); });
    return byDoc;
  }

  function graphSpec(kb, width) {
    const terms = docTerms(kb);
    const nodes = kb.documents.map((d, i) => ({ index: i, name: d.title, path: d.path, topic: d.topic, project: d.project, size: (terms[d.path] || new Set()).size }));
    const edges = [];
    nodes.forEach((a) => {
      const sa = terms[a.path] || new Set();
      const sims = nodes.filter((b) => b.index !== a.index).map((b) => { const sb = terms[b.path] || new Set(); let inter = 0; sa.forEach((t) => { if (sb.has(t)) inter++; }); return { b, j: inter / (sa.size + sb.size - inter || 1) }; }).sort((x, y) => y.j - x.j).slice(0, 2);
      sims.forEach(({ b, j }) => { if (j > 0 && !edges.some((e) => (e.source === b.index && e.target === a.index))) edges.push({ source: a.index, target: b.index, value: j }); });
    });
    const height = Math.max(380, Math.min(560, width * 0.55));
    const narrow = width < 520;
    const charge = -Math.round(Math.max(90, Math.min(420, width * 0.42)));
    const dist = Math.round(Math.max(40, Math.min(120, width / 9)));
    return {
      $schema: "https://vega.github.io/schema/vega/v5.json", width, height, padding: 4, autosize: "none",
      signals: [
        { name: "cx", update: "width / 2" }, { name: "cy", update: "height / 2" },
        { name: "nodeCharge", value: charge }, { name: "linkDistance", value: dist },
        { name: "fix", value: false, on: [{ events: "symbol:pointerout[!event.buttons], window:pointerup", update: "false" }, { events: "symbol:pointerover", update: "fix || true" }, { events: "[symbol:pointerdown, window:pointerup] > window:pointermove!", update: "xy()", force: true }] },
        { name: "node", value: null, on: [{ events: "symbol:pointerover", update: "fix === true ? item() : node" }] },
        { name: "clicked", value: null, on: [{ events: "symbol:click", update: "datum" }] },
      ],
      data: [
        { name: "node-data", values: nodes },
        { name: "link-data", values: edges },
      ],
      scales: [{ name: "color", type: "ordinal", domain: topicScale(kb).domain, range: topicScale(kb).range }],
      legends: [{ fill: "color", orient: "bottom", direction: "horizontal", columns: 5, symbolType: "circle", title: null }],
      marks: [
        { name: "nodes", type: "symbol", zindex: 1, from: { data: "node-data" },
          on: [{ trigger: "fix", modify: "node", values: "fix === true ? {fx: node.x, fy: node.y} : {fx: fix[0], fy: fix[1]}" }, { trigger: "!fix", modify: "node", values: "{fx: null, fy: null}" }],
          encode: { enter: { fill: { scale: "color", field: "topic" }, stroke: { value: isDark() ? "#0b1020" : "#fff" }, strokeWidth: { value: 1.5 }, tooltip: { signal: "{'documento': datum.name, 'projeto': datum.project, 'tema': datum.topic}" }, cursor: { value: "pointer" } },
            update: { size: { signal: "120 + datum.size * 3" }, opacity: { value: 0.92 } }, hover: { opacity: { value: 1 }, strokeWidth: { value: 3 } } },
          transform: [{ type: "force", iterations: 300, restart: { signal: "fix !== false" }, static: false, signal: "force",
            forces: [{ force: "center", x: { signal: "cx" }, y: { signal: "cy" } }, { force: "collide", radius: narrow ? 14 : 22 }, { force: "nbody", strength: { signal: "nodeCharge" } }, { force: "link", links: "link-data", distance: { signal: "linkDistance" } }] } ] },
        { type: "path", from: { data: "link-data" }, interactive: false,
          encode: { update: { stroke: { value: isDark() ? "#94a3b8" : "#64748b" }, strokeWidth: { signal: "0.6 + datum.value * 6" }, strokeOpacity: { value: 0.35 } } },
          transform: [{ type: "linkpath", require: { signal: "force" }, shape: "line", sourceX: "datum.source.x", sourceY: "datum.source.y", targetX: "datum.target.x", targetY: "datum.target.y" }] },
        { type: "text", from: { data: "nodes" }, interactive: false,
          encode: { enter: { text: { signal: "datum.datum.name" }, fontSize: { value: 9 }, fill: { value: isDark() ? "#cbd5e1" : "#334155" }, align: { value: "center" }, baseline: { value: "top" }, dy: { value: 10 }, limit: { value: 110 } },
            update: { x: { field: "x" }, y: { field: "y" }, opacity: { signal: narrow ? "0" : "datum.datum.size > 40 ? 0.85 : 0" } } } },
      ],
    };
  }

  function mapSpec(kb) {
    const rows = {};
    kb.documents.forEach((d) => { const k = d.project + "|" + d.topic; rows[k] = rows[k] || { project: d.project, topic: d.topic, n: 0 }; rows[k].n++; });
    const narrow = window.innerWidth < 640;
    return {
      $schema: "https://vega.github.io/schema/vega-lite/v5.json", width: "container", height: { step: narrow ? 22 : 26 },
      data: { values: Object.values(rows) },
      params: [{ name: "hov", select: { type: "point", on: "pointerover", clear: "pointerout" } }],
      mark: { type: "rect", cornerRadius: 6, cursor: "pointer" },
      encoding: {
        y: { field: "project", type: "nominal", title: null, sort: "-x", axis: { labelLimit: narrow ? 92 : 180, labelFontSize: narrow ? 9 : 11 } },
        x: { field: "topic", type: "nominal", title: null, axis: { orient: "top", labelAngle: narrow ? -60 : -30, labelFontSize: narrow ? 9 : 11 } },
        color: { field: "n", type: "quantitative", scale: { range: isDark() ? ["#312e81", "#a5b4fc"] : ["#c7d2fe", "#3730a3"] }, legend: null },
        opacity: { condition: { param: "hov", value: 1 }, value: 0.85 },
        tooltip: [{ field: "project", title: "projeto" }, { field: "topic", title: "tema" }, { field: "n", title: "documentos" }],
      },
    };
  }

  function mapSpecWithText(kb) {
    const base = mapSpec(kb);
    return { ...base, mark: undefined, layer: [
      { mark: base.mark, params: base.params, encoding: base.encoding },
      { mark: { type: "text", fontSize: 11, fontWeight: 700 }, encoding: { y: base.encoding.y, x: base.encoding.x, text: { field: "n" }, color: { value: isDark() ? "#e5e7eb" : "#0f172a" } } },
    ], params: undefined, encoding: undefined };
  }

  function timelineSpec(kb) {
    return {
      $schema: "https://vega.github.io/schema/vega-lite/v5.json", width: "container", height: 180,
      data: { values: kb.documents.filter((d) => d.updated) },
      mark: { type: "bar", cornerRadiusEnd: 3 },
      encoding: {
        x: { timeUnit: "yearmonth", field: "updated", type: "temporal", title: null, axis: { format: "%b/%y", labelAngle: 0 } },
        y: { aggregate: "count", title: "documentos" },
        color: { field: "topic", type: "nominal", scale: topicScale(kb), legend: { orient: "bottom", columns: 4, title: null } },
        tooltip: [{ timeUnit: "yearmonth", field: "updated", title: "mês" }, { field: "topic", title: "tema" }, { aggregate: "count", title: "documentos" }],
      },
    };
  }

  function scoresSpec(hits) {
    return {
      $schema: "https://vega.github.io/schema/vega-lite/v5.json", width: "container", height: { step: 30 },
      data: { values: hits.map((h, i) => ({ rank: i + 1, title: h.title.length > 34 ? h.title.slice(0, 34) + "…" : h.title, score: h.score, topic: h.topic, terms: (h.terms || []).join(", ") })) },
      mark: { type: "bar", cornerRadiusEnd: 6 },
      encoding: {
        y: { field: "rank", type: "ordinal", title: null, axis: { labelExpr: "datum.value" } },
        x: { field: "score", type: "quantitative", title: null, scale: { zero: true } },
        color: { field: "topic", type: "nominal", scale: { domain: Object.keys(TOPIC_COLORS), range: Object.values(TOPIC_COLORS) }, legend: null },
        tooltip: [{ field: "title", title: "documento" }, { field: "score", format: ".2f" }, { field: "terms", title: "termos que casaram" }],
      },
    };
  }

  function renderVisuals(kb) {
    views.forEach((v) => { try { v.finalize(); } catch (_) { /* noop */ } }); views = [];
    const w = Math.max(320, ($("kb-graph")?.clientWidth || 800) - 8);
    embed("kb-graph", graphSpec(kb, w)).then((view) => {
      if (!view) return;
      view.addSignalListener("clicked", (_, d) => { if (d && d.name) { $("kb-project").value = ""; $("kb-topic").value = ""; $("kb-q").value = d.name; search(); $("kb-q").scrollIntoView({ behavior: "smooth", block: "center" }); } });
    });
    embed("kb-map", mapSpecWithText(kb)).then((view) => {
      if (!view) return;
      view.addEventListener("click", (_, item) => { const d = item && item.datum; if (!d || !d.project) return; $("kb-project").value = d.project; $("kb-topic").value = d.topic; if (!$("kb-q").value.trim()) $("kb-q").value = d.topic; search(); $("kb-q").scrollIntoView({ behavior: "smooth", block: "center" }); });
    });
    embed("kb-timeline", timelineSpec(kb));
  }

  function highlight(text, terms) {
    let out = esc(text);
    terms.filter((t) => t.length >= 3).forEach((t) => { out = out.replace(new RegExp("(" + t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + "\\p{L}*)", "giu"), "<mark>$1</mark>"); });
    return out;
  }

  function search() {
    const q = $("kb-q").value.trim(), project = $("kb-project").value, topic = $("kb-topic").value;
    const box = $("kb-results");
    if (!q) { box.innerHTML = ""; return; }
    const raw = mini.search(q, { filter: (r) => (!project || r.project === project) && (!topic || r.topic === topic) });
    const seen = new Set(), hits = [];
    for (const r of raw) { if (seen.has(r.path)) continue; seen.add(r.path); hits.push(r); if (hits.length === 5) break; }
    const terms = q.split(/\s+/).map((t) => t.replace(/[^\p{L}\p{N}\-]/gu, "")).filter((t) => t && !STOP.has(fold(t)));
    if (!hits.length) { box.innerHTML = `<p class="mx-status">Nenhum trecho encontrado para <b>${esc(q)}</b>. Tente outras palavras ou limpe os filtros.</p>`; $("kb-scores").innerHTML = ""; return; }
    box.innerHTML = hits.map((h, i) => {
      const text = plain(h.text);
      const excerpt = text.length > 420 ? text.slice(0, 420) + "…" : text;
      const chips = (h.terms || []).map((t) => `<span class="mx-term">${esc(t)}</span>`).join("");
      return `<article class="mx-card mx-hit is-in">
        <div class="mx-hit-head"><span class="mx-hit-rank">${i + 1}</span><div style="min-width:0"><div class="mx-hit-title">${esc(h.title)}</div><div class="mx-hit-sub">${esc(h.heading)} · <code>${esc(h.project)}</code>/<code>${esc(h.topic)}</code> · score ${h.score.toFixed(2)}</div></div></div>
        <p class="mx-hit-text">${highlight(excerpt, terms)}</p>
        <div class="mx-terms">${chips}</div>
        <div class="mx-hit-src">fonte: <code>${esc(h.path)}</code> › ${esc(h.heading)}</div>
      </article>`;
    }).join("") + `<p class="mx-status">Equivalente na CLI: <code>maestro kb ask "${esc(q)}"${project ? " -p " + esc(project) : ""}${topic ? " -t " + esc(topic) : ""}</code></p>`;
    vegaEmbed($("kb-scores"), scoresSpec(hits), EMBED()).catch(() => {});
    history.replaceState(null, "", "?q=" + encodeURIComponent(q));
  }

  if (typeof document$ !== "undefined") document$.subscribe(init); else document.addEventListener("DOMContentLoaded", init);
})();
