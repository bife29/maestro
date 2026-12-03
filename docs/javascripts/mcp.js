/* Servidor MCP ao vivo — as seis tools de tools.yaml executadas no navegador sobre observatory.json e kb.json,
   com o mesmo fluxo do servidor: allow-list → Audited (correlation_id + SHA-256 do input) → caso de uso.
   A trilha desta aba só cresce (não há "limpar"); a do servidor vive em disco, só em modo append. */
(function () {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  const isDark = () => document.body.getAttribute("data-md-color-scheme") === "slate";
  const fold = (s) => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
  const STOP = new Set(("a o os as um uma de do da dos das em no na nos por para com sem sob sobre e ou que se ao aos " +
    "e é foi ser ter como mais menos muito já não sim the of and to in on for").split(" "));
  const reduced = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  // Aba oculta: o navegador estrangula timers a 1 s — anima só quando alguém está olhando
  const wait = (ms) => (reduced || document.hidden) ? Promise.resolve() : new Promise((r) => setTimeout(r, ms));
  const showResult = (text, isError = false) => { const el = $("mcp-result"); if (!el) return; el.classList.toggle("mx-code--error", isError); el.innerHTML = `<pre><code>${esc(text)}</code></pre>`; };

  // Assinaturas (mesmos nomes/defaults de presentation/mcp/server.py)
  const ARGS = {
    list_repositories: [],
    get_pull_request: [{ name: "pull_request_id", type: "text", placeholder: "ex.: PR-0042", required: true }],
    dora_metrics: [{ name: "months", type: "number", value: 12, min: 1, max: 36 }, { name: "repository", type: "text", placeholder: "filtro por nome (opcional)" }],
    kb_search: [{ name: "query", type: "text", value: "rotação de chave derrubou o login", required: true }, { name: "k", type: "number", value: 5, min: 1, max: 20 }, { name: "project", type: "select", options: [] }, { name: "topic", type: "select", options: [] }],
    kb_status: [],
    audit_tail: [{ name: "n", type: "number", value: 20, min: 1, max: 500 }],
  };
  const UNLISTED = { name: "drop_database", description: "Existe no código? Não importa — não está em tools.yaml.", read_only: false, unlisted: true };

  const state = { manifest: null, obs: null, kb: null, mini: null, trail: [], current: null, busy: false };

  function vegaConfig() {
    const text = isDark() ? "#e5e7eb" : "#0f172a", muted = isDark() ? "#94a3b8" : "#64748b", grid = isDark() ? "rgba(148,163,184,.14)" : "rgba(15,23,42,.08)";
    return { background: "transparent", font: "Inter, system-ui, sans-serif",
      axis: { labelColor: muted, titleColor: muted, gridColor: grid, domainColor: grid, tickColor: grid, labelFontSize: 11 },
      legend: { labelColor: text, titleColor: muted, labelFontSize: 11 }, view: { stroke: null }, title: { color: text } };
  }

  // ── auditoria: mesma serialização canônica do Python json.dumps(sort_keys=True) ───────────────────
  function canon(v) {
    if (v === null || v === undefined) return "null";
    if (typeof v === "boolean") return v ? "true" : "false";
    if (typeof v === "number") return Number.isInteger(v) ? String(v) : String(v);
    if (typeof v === "string") return JSON.stringify(v);
    if (Array.isArray(v)) return "[" + v.map(canon).join(", ") + "]";
    return "{" + Object.keys(v).sort().map((k) => JSON.stringify(k) + ": " + canon(v[k])).join(", ") + "}";
  }
  async function sha256(text) {
    const buf = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
    return [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, "0")).join("");
  }
  const correlationId = () => (crypto.randomUUID ? crypto.randomUUID().replace(/-/g, "") : Math.random().toString(16).slice(2).padEnd(32, "0"));

  async function audited(action, payload, fn) {
    const cid = correlationId(), started = performance.now();
    let error = null, result;
    try { result = await fn(); } catch (e) { error = (e && e.name) || "Error"; throw e; }
    finally {
      state.trail.push({ correlation_id: cid, timestamp: new Date().toISOString().replace("Z", "+00:00"), actor: "mcp", action,
        input_hash: await sha256(canon(payload)), status: error ? "error" : "ok", duration_ms: Math.max(0, Math.round(performance.now() - started)),
        model: null, tokens_in: 0, tokens_out: 0, cost_usd: 0.0, verdict: null, error });
      renderTrail(); renderChart(); renderKpis(); renderManifest();
    }
    return result;
  }

  // ── implementações (espelham _catalogue em server.py, sobre os JSON públicos) ────────────────────
  const latestRun = () => state.obs.runs[state.obs.runs.length - 1];
  const impl = {
    list_repositories: () => latestRun().repositories.map((r) => ({ id: r.repository, name: r.repository, language: r.language, team: r.team })),
    get_pull_request: ({ pull_request_id }) => { if (!pull_request_id) throw new TypeError("pull_request_id is required"); return null; },
    dora_metrics: ({ months = 12, repository = null }) => {
      const m = Math.max(1, Math.min(36, Number(months) || 12));
      return latestRun().repositories.filter((r) => !repository || r.repository.toLowerCase().includes(String(repository).toLowerCase())).map((r) => ({
        repository: r.repository, months_requested: m, months_available: latestRun().months, deployments: r.dora.deployments,
        deployment_frequency_per_week: r.dora.deployment_frequency_per_week, lead_time_hours_p50: r.dora.lead_time_hours_p50,
        change_failure_rate: r.dora.change_failure_rate, mttr_hours_p50: r.dora.mttr_hours_p50,
        levels: { frequency: r.dora.frequency_level, lead_time: r.dora.lead_time_level, cfr: r.dora.cfr_level, mttr: r.dora.mttr_level, overall: r.dora.overall_level } }));
    },
    kb_search: ({ query, k = 5, project = null, topic = null }) => {
      if (!query || !String(query).trim()) throw new TypeError("query is required");
      const kk = Math.max(1, Math.min(20, Number(k) || 5));
      const raw = state.mini.search(String(query), { filter: (h) => (!project || h.project === project) && (!topic || h.topic === topic) });
      const seen = new Set(), hits = [];
      for (const h of raw) { if (seen.has(h.path)) continue; seen.add(h.path); hits.push({ score: Math.round(h.score * 1000) / 1000, title: h.title, path: h.path, heading: h.heading, project: h.project, topic: h.topic, text: h.text.slice(0, 600) }); if (hits.length >= kk) break; }
      return { hits, sources: hits.map((h) => `${h.path} > ${h.heading}`) };
    },
    kb_status: () => {
      const by = (key) => state.kb.documents.reduce((m, d) => (m[d[key]] = (m[d[key]] || 0) + 1, m), {});
      return { documents: state.kb.documents.length, chunks: state.kb.chunks.length, last_indexed_at: state.kb.generated_at, by_project: by("project"), by_topic: by("topic") };
    },
    audit_tail: ({ n = 20 }) => state.trail.slice(-Math.max(1, Math.min(500, Number(n) || 20))),
  };

  // ── UI ───────────────────────────────────────────────────────────────────────────────────────────
  function init() {
    if (!$("mcp-tools")) return;
    state.trail = []; state.manifest = null; state.current = null;
    Promise.all([
      fetch("../data/tools.json", { cache: "no-cache" }).then((r) => r.json()),
      fetch("../data/observatory.json", { cache: "no-cache" }).then((r) => r.json()),
      fetch("../data/kb.json", { cache: "no-cache" }).then((r) => r.json()),
    ]).then(([manifest, obs, kb]) => {
      state.manifest = manifest; state.obs = obs; state.kb = kb;
      if (typeof MiniSearch !== "undefined") {
        state.mini = new MiniSearch({ fields: ["heading", "text", "title"], storeFields: ["id", "path", "title", "heading", "project", "topic", "text"],
          processTerm: (t) => { const f = fold(t); return f.length >= 2 && !STOP.has(f) ? f : null; }, tokenize: (s) => s.split(/[^\p{L}\p{N}\-]+/u),
          searchOptions: { boost: { heading: 3, title: 2 }, prefix: true, fuzzy: 0.15, combineWith: "OR" } });
        state.mini.addAll(kb.chunks);
      }
      const uniq = (key) => [...new Set(kb.documents.map((d) => d[key]))].sort();
      ARGS.kb_search[2].options = uniq("project"); ARGS.kb_search[3].options = uniq("topic");
      $("mcp-live").innerHTML = `<span class="mx-dot" aria-hidden="true"></span><span><b>${manifest.tools.length}</b> tools no manifesto · <b>${manifest.tools.filter((t) => t.read_only).length}</b> read-only · <b id="mcp-live-calls">0</b> chamadas nesta sessão</span>`;
      renderPills(); renderManifest(); renderKpis(); renderTrail(); renderChart();
      select("kb_search");
      $("mcp-call").addEventListener("click", call);
      $("mcp-form").addEventListener("submit", (e) => { e.preventDefault(); call(); });
      $("mcp-form").addEventListener("keydown", (e) => e.stopPropagation());
      new MutationObserver(() => renderChart()).observe(document.body, { attributes: true, attributeFilter: ["data-md-color-scheme"] });
    }).catch((err) => { showResult(`Não foi possível carregar os dados: ${err}`, true); });
  }

  function renderPills() {
    const tools = [...state.manifest.tools, UNLISTED];
    $("mcp-tools").innerHTML = tools.map((t) => `<button type="button" class="mx-pill${t.unlisted ? " mx-pill--danger" : ""}" data-tool="${esc(t.name)}" aria-pressed="false" title="${esc(t.description)}">${t.unlisted ? "⛔ " : ""}${esc(t.name)}</button>`).join("");
    $("mcp-tools").querySelectorAll("[data-tool]").forEach((b) => b.addEventListener("click", () => select(b.getAttribute("data-tool"))));
  }

  function select(name) {
    state.current = name;
    $("mcp-tools").querySelectorAll("[data-tool]").forEach((b) => b.setAttribute("aria-pressed", String(b.getAttribute("data-tool") === name)));
    const spec = ARGS[name] || [];
    const form = $("mcp-form");
    form.innerHTML = spec.length ? spec.map((a) => {
      if (a.type === "select") return `<label>${esc(a.name)}<select class="mx-select" name="${esc(a.name)}"><option value="">(todos)</option>${a.options.map((o) => `<option value="${esc(o)}">${esc(o)}</option>`).join("")}</select></label>`;
      return `<label>${esc(a.name)}${a.required ? " *" : ""}<input class="mx-input" name="${esc(a.name)}" type="${a.type}" value="${a.value !== undefined ? esc(a.value) : ""}" placeholder="${esc(a.placeholder || "")}" ${a.min !== undefined ? `min="${a.min}" max="${a.max}"` : ""}></label>`;
    }).join("") : `<p class="mx-form-empty">sem argumentos</p>`;
    resetFlow();
    $("mcp-cli").textContent = name === UNLISTED.name ? "fora da allow-list — o servidor responde Unknown tool" : `≈ ${cliEquivalent(name, readArgs())}`;
    showResult(name === UNLISTED.name ? "Esta tool não está em tools.yaml. Chame e veja onde o fluxo para." : "Pronto. Chame a tool.");
    form.querySelectorAll("input,select").forEach((el) => el.addEventListener("input", () => { $("mcp-cli").textContent = `≈ ${cliEquivalent(name, readArgs())}`; }));
  }

  function readArgs() {
    const out = {};
    (ARGS[state.current] || []).forEach((a) => {
      const el = $("mcp-form").elements[a.name]; if (!el) return;
      const v = el.value;
      if (a.type === "number") out[a.name] = v === "" ? a.value : Number(v);
      else out[a.name] = v === "" ? null : v;
    });
    return out;
  }

  function cliEquivalent(name, args) {
    switch (name) {
      case "list_repositories": return "maestro observe  (ou provider local: maestro metrics dora)";
      case "get_pull_request": return `maestro review ${args.pull_request_id || "<id>"}  (fase 4)`;
      case "dora_metrics": return `maestro metrics dora -m ${args.months ?? 12}${args.repository ? ` -r ${args.repository}` : ""} --json`;
      case "kb_search": return `maestro kb ask "${args.query || ""}" -k ${args.k ?? 5}${args.project ? ` -p ${args.project}` : ""}${args.topic ? ` -t ${args.topic}` : ""} --json`;
      case "kb_status": return "maestro kb status";
      case "audit_tail": return `maestro audit tail -n ${args.n ?? 20} --json`;
      default: return "";
    }
  }

  const steps = () => [...$("mcp-flow").querySelectorAll(".mx-flow-step")];
  function resetFlow() { steps().forEach((s) => s.classList.remove("is-active", "is-done", "is-blocked", "is-skipped")); }
  async function light(step, cls = "is-active") { const el = $("mcp-flow").querySelector(`[data-step="${step}"]`); el.classList.remove("is-active"); el.classList.add(cls); await wait(220); }
  function done(step) { const el = $("mcp-flow").querySelector(`[data-step="${step}"]`); el.classList.remove("is-active"); el.classList.add("is-done"); }

  async function call() {
    if (state.busy || !state.current) return;
    state.busy = true; $("mcp-call").disabled = true;
    const name = state.current, args = readArgs();
    resetFlow();
    try {
      await light("client"); done("client");
      await light("server"); done("server");
      await light("allow");
      const listed = state.manifest.tools.some((t) => t.name === name);
      if (!listed) {
        await light("allow", "is-blocked");
        ["audit", "usecase"].forEach((s) => $("mcp-flow").querySelector(`[data-step="${s}"]`).classList.add("is-skipped"));
        showResult(JSON.stringify({ isError: true, content: [{ type: "text", text: `Unknown tool: ${name}` }] }, null, 2) + "\n\n// recusada antes do Audited — por isso não há linha nova na trilha", true);
        return;
      }
      done("allow");
      await light("audit");
      const result = await audited(name, args, async () => { await light("usecase"); const r = impl[name](args); done("usecase"); return r; });
      done("audit");
      showResult(JSON.stringify({ structuredContent: Array.isArray(result) || result === null ? { result } : result }, null, 2));
    } catch (e) {
      $("mcp-flow").querySelector('[data-step="usecase"]').classList.add("is-blocked"); done("audit");
      showResult(JSON.stringify({ isError: true, content: [{ type: "text", text: `${e.name}: ${e.message}` }] }, null, 2) + "\n\n// o erro também foi auditado (status=error)", true);
    } finally {
      state.busy = false; $("mcp-call").disabled = false;
    }
  }

  function renderTrail() {
    const el = $("mcp-audit"); if (!el) return;
    const live = $("mcp-live-calls"); if (live) live.textContent = String(state.trail.length);
    if (!state.trail.length) { el.innerHTML = `<p class="mx-audit-empty">Nenhuma chamada ainda. Cada chamada aceita acrescenta uma linha aqui — e nenhuma ação desta página remove linhas.</p>`; return; }
    const rows = [...state.trail].reverse().map((e, i) => `<tr class="${i === 0 ? "is-new" : ""}"><td>${esc(e.timestamp.slice(11, 23))}</td><td>${esc(e.actor)}</td><td>${esc(e.action)}</td><td class="${e.status}">${esc(e.status)}${e.error ? ` · ${esc(e.error)}` : ""}</td><td>${e.duration_ms}</td><td title="${esc(e.correlation_id)}">${esc(e.correlation_id.slice(0, 12))}…</td><td title="${esc(e.input_hash)}">${esc(e.input_hash.slice(0, 12))}…</td></tr>`).join("");
    el.innerHTML = `<div class="mx-audit-wrap"><table class="mx-audit"><thead><tr><th>ts (UTC)</th><th>ator</th><th>ação</th><th>status</th><th>ms</th><th>correlation_id</th><th>input_hash</th></tr></thead><tbody>${rows}</tbody></table></div>`;
  }

  function renderChart() {
    const el = $("mcp-chart"); if (!el || typeof vegaEmbed === "undefined") return;
    const order = state.manifest.tools.map((t) => t.name);
    const values = order.map((name) => ({ tool: name, ok: state.trail.filter((e) => e.action === name && e.status === "ok").length, error: state.trail.filter((e) => e.action === name && e.status === "error").length, ms: (() => { const d = state.trail.filter((e) => e.action === name).map((e) => e.duration_ms); return d.length ? Math.round(d.reduce((a, b) => a + b, 0) / d.length) : null; })() }));
    const long = values.flatMap((v) => [{ tool: v.tool, status: "ok", n: v.ok, ms: v.ms }, { tool: v.tool, status: "error", n: v.error, ms: v.ms }]);
    const spec = { $schema: "https://vega.github.io/schema/vega-lite/v5.json", width: "container", height: { step: 28 }, data: { values: long },
      mark: { type: "bar", cornerRadiusEnd: 4 },
      encoding: { y: { field: "tool", type: "nominal", sort: order, title: null, axis: { labelFontSize: 11 } }, x: { field: "n", type: "quantitative", title: "chamadas", stack: true, axis: { tickMinStep: 1, format: "d" } },
        color: { field: "status", type: "nominal", scale: { domain: ["ok", "error"], range: ["#22c55e", "#ef4444"] }, legend: { orient: "top", title: null } },
        tooltip: [{ field: "tool" }, { field: "status" }, { field: "n", title: "chamadas" }, { field: "ms", title: "média ms" }] } };
    vegaEmbed(el, spec, { actions: false, renderer: "svg", config: vegaConfig() }).catch((e) => console.warn("vega mcp-chart", e));
  }

  function renderKpis() {
    const el = $("mcp-kpis"); if (!el) return;
    const ok = state.trail.filter((e) => e.status === "ok").length, err = state.trail.length - ok;
    const avg = state.trail.length ? Math.round(state.trail.reduce((a, e) => a + e.duration_ms, 0) / state.trail.length) : 0;
    const cards = [
      ["Tools expostas", state.manifest.tools.length, `${state.manifest.tools.filter((t) => t.read_only).length} read-only · 0 com escrita`],
      ["Chamadas auditadas", state.trail.length, `${ok} ok · ${err} erro · recusadas não contam`],
      ["Duração média", `${avg} ms`, "medida como no servidor (perf_counter)"],
      ["Dados por trás", `${latestRun().repositories.length} · ${state.kb.documents.length}`, `repositórios (observatório ${latestRun().run_date}) · documentos (kb)`],
    ];
    el.innerHTML = cards.map(([l, v, h]) => `<div class="mx-card mx-kpi is-in"><div class="mx-kpi-label">${esc(l)}</div><div class="mx-kpi-value">${esc(v)}</div><div class="mx-kpi-hint">${esc(h)}</div></div>`).join("");
  }

  function renderManifest() {
    const el = $("mcp-manifest"); if (!el) return;
    const sig = (name) => `${name}(${(ARGS[name] || []).map((a) => a.name + (a.value !== undefined ? `=${JSON.stringify(a.value)}` : a.required ? "" : "=None")).join(", ")})`;
    el.innerHTML = state.manifest.tools.map((t) => {
      const calls = state.trail.filter((e) => e.action === t.name).length;
      return `<div class="mx-card mx-tool mx-card--clickable" data-tool="${esc(t.name)}"><div class="mx-tool-head"><span class="mx-tool-name">${esc(t.name)}</span><span class="mx-badge mx-badge--elite">read_only</span></div><div class="mx-tool-sig">${esc(sig(t.name))}</div><p>${esc(t.description)}</p><div class="mx-tool-calls"><b>${calls}</b> chamada${calls === 1 ? "" : "s"} nesta sessão</div></div>`;
    }).join("");
    el.querySelectorAll("[data-tool]").forEach((c) => c.addEventListener("click", () => { select(c.getAttribute("data-tool")); $("mcp-tools").scrollIntoView({ behavior: reduced ? "auto" : "smooth", block: "center" }); }));
  }

  if (typeof document$ !== "undefined") document$.subscribe(init); else document.addEventListener("DOMContentLoaded", init);
})();
