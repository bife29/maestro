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
    if (!hits.length) { box.innerHTML = `<p class="mx-status">Nenhum trecho encontrado para <b>${esc(q)}</b>. Tente outras palavras ou limpe os filtros.</p>`; return; }
    box.innerHTML = hits.map((h, i) => {
      const text = plain(h.text);
      const excerpt = text.length > 420 ? text.slice(0, 420) + "…" : text;
      return `<article class="mx-card mx-hit is-in">
        <div class="mx-hit-head"><span class="mx-hit-rank">${i + 1}</span><div style="min-width:0"><div class="mx-hit-title">${esc(h.title)}</div><div class="mx-hit-sub">${esc(h.heading)} · <code>${esc(h.project)}</code>/<code>${esc(h.topic)}</code> · score ${h.score.toFixed(2)}</div></div></div>
        <p class="mx-hit-text">${highlight(excerpt, terms)}</p>
        <div class="mx-hit-src">fonte: <code>${esc(h.path)}</code> › ${esc(h.heading)}</div>
      </article>`;
    }).join("") + `<p class="mx-status">Equivalente na CLI: <code>maestro kb ask "${esc(q)}"${project ? " -p " + esc(project) : ""}${topic ? " -t " + esc(topic) : ""}</code></p>`;
    history.replaceState(null, "", "?q=" + encodeURIComponent(q));
  }

  if (typeof document$ !== "undefined") document$.subscribe(init); else document.addEventListener("DOMContentLoaded", init);
})();
