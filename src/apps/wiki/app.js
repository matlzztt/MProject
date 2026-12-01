/* DF Wiki Search: browser front end. No framework, no build step. */
"use strict";

const $ = (s, el = document) => el.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const nsVar = (name) => `var(--ns-${String(name).replace(/[^A-Za-z0-9]/g, "")}, var(--dust))`;
const fmt = (n) => Number(n || 0).toLocaleString("en-US");
const day = (ts) => (ts || "").slice(0, 10);
const PAGE = 20;
const wikiUrl = (t) => "https://dwarffortresswiki.org/index.php/" + encodeURI(String(t).replace(/ /g, "_"));
const textNs = () => new Set((state.info && state.info.text_namespaces) || []);

const state = {
  info: null,
  strata: [],          // from /api/info
  scope: null,         // Set of namespace names, or null for the default
  q: "", offset: 0, advanced: false,
  article: null,
  res: null, sel: -1,
};

async function api(path, params = {}) {
  const u = new URL(path, "http://demo.local");
  for (const [k, v] of Object.entries(params)) if (v !== "" && v != null) u.searchParams.set(k, v);
  const r = await fetch(u);
  const body = await r.json().catch(() => ({ error: `HTTP ${r.status}` }));
  if (!r.ok) throw new Error(body.error || `HTTP ${r.status}`);
  return body;
}

/* ── URL hash ─────────────────────────────────────────────────────────── */
function readHash() {
  const p = new URLSearchParams(location.hash.slice(1));
  state.q = p.get("q") || "";
  state.offset = +p.get("o") || 0;
  state.advanced = p.get("adv") === "1";
  state.article = p.get("a");
  const ns = p.get("ns");
  state.scope = ns ? new Set(ns.split(",")) : null;
}
function writeHash(replace = false) {
  const p = new URLSearchParams();
  if (state.q) p.set("q", state.q);
  if (state.offset) p.set("o", state.offset);
  if (state.advanced) p.set("adv", "1");
  if (state.scope) p.set("ns", [...state.scope].join(","));
  if (state.article) p.set("a", state.article);
  const h = "#" + p.toString();
  if (h === location.hash || (h === "#" && !location.hash)) return;
  replace ? history.replaceState(null, "", h) : history.pushState(null, "", h);
}
const scopeNames = () => state.scope ?? new Set(state.strata.filter((s) => s.default).map((s) => s.name));

/* ── strata column ────────────────────────────────────────────────────── */
function renderStrata(facets) {
  const on = scopeNames();
  const row = (s) => {
    const hits = facets ? facets[s.name] || 0 : null;
    const cls = ["stratum", on.has(s.name) ? "on" : "", (facets ? hits : s.indexed) ? "" : "empty"].join(" ");
    return `<li class="${cls}" data-ns="${esc(s.name)}" data-kind="${s.kind}" style="--c:${nsVar(s.name)}"
              role="checkbox" aria-checked="${on.has(s.name)}" tabindex="0">
        <span class="tick"></span>
        <span class="n">${esc(s.name)}</span>
        <span class="b">${esc(s.blurb)}</span>
        <span class="c">${hits != null ? `<span class="hit ${hits ? "" : "zero"}">${fmt(hits)}</span><span class="of">of ${fmt(s.indexed)}</span>` : fmt(s.indexed)}</span>
      </li>`;
  };
  $("#strata").innerHTML = state.strata.filter((s) => s.kind !== "deposit").map(row).join("");
  $("#deposits").innerHTML = state.strata.filter((s) => s.kind === "deposit").map(row).join("");
}

function toggleStratum(name) {
  const on = new Set(scopeNames());
  on.has(name) ? on.delete(name) : on.add(name);
  if (!on.size) return; // keep at least one layer
  const def = new Set(state.strata.filter((s) => s.default).map((s) => s.name));
  state.scope = on.size === def.size && [...on].every((n) => def.has(n)) ? null : on;
  state.offset = 0;
  writeHash();
  state.q ? runSearch() : renderStrata();
}

/* ── landing survey ───────────────────────────────────────────────────── */
function renderSurvey() {
  const el = $("#results");
  el.innerHTML = "";
  el.append($("#survey-tpl").content.cloneNode(true));
  const i = state.info;
  $("#s-pages").textContent = fmt(i.pages_indexed);
  $("#s-from").textContent = (i.dump_revision_min || "").slice(0, 4);
  $("#s-to").textContent = (i.dump_revision_max || "").slice(0, 4);
  const layers = state.strata.filter((s) => s.kind !== "deposit" && s.indexed);
  const max = Math.max(...layers.map((s) => s.indexed), 1);
  $("#section").innerHTML = `<div class="layer grass"></div>` + layers.map((s) => `
    <div class="layer" data-kind="${s.kind}" data-ns="${esc(s.name)}" style="--c:${nsVar(s.name)};min-height:${Math.round(30 + 70 * Math.sqrt(s.indexed / max))}px" title="Search only ${esc(s.name)}">
      <span class="ln">${esc(s.name)}</span><span class="lb">${esc(s.blurb)}</span><span class="lc">${fmt(s.indexed)} pages</span>
    </div>`).join("") + `<div class="layer magma-floor"><span>oldest</span></div>`;
  const seeds = [
    ["magma pump", "magma pump"], ["steel", "steel"], ['"strange mood"', "a phrase"],
    ["DF2012:Steel", "version prefix"], ["mining", "stemmed"], ["carp", "an old favourite"],
  ];
  $("#seeds").innerHTML = seeds.map(([q, why]) =>
    `<button class="seed" data-q="${esc(q)}">${esc(q)} <code>${esc(why)}</code></button>`).join("");
}

/* ── search ───────────────────────────────────────────────────────────── */
let searchSeq = 0;
async function runSearch() {
  const seq = ++searchSeq;
  const el = $("#results");
  document.body.classList.toggle("searching", !!state.q);
  if (!state.q) { state.res = null; renderStrata(); renderSurvey(); return; }
  if (!state.res) el.innerHTML = `<p class="loading">digging…</p>`;
  try {
    const res = await api("/api/search", {
      q: state.q, ns: state.scope ? [...state.scope].join(",") : "",
      limit: PAGE, offset: state.offset, advanced: state.advanced ? 1 : "",
    });
    if (seq !== searchSeq) return;
    state.res = res; state.sel = -1;
    renderStrata(res.facets);
    renderResults(res);
  } catch (e) {
    if (seq !== searchSeq) return;
    state.res = null;
    renderStrata();
    el.innerHTML = `<div class="err">Cannot run that search: ${esc(e.message)}</div>`;
  }
}

function quality(r, top) {
  // Dwarf Fortress item-quality marks, repurposed as relevance tiers.
  if (r.score <= -1000) return ["☼", "t5", "exact title"];
  if (r.score <= -50) return ["≡", "t4", "title starts with your query"];
  const ratio = top ? r.score / top : 0;
  if (ratio >= .75) return ["*", "t3", "strong match"];
  if (ratio >= .45) return ["+", "t2", "good match"];
  return ["-", "t1", "weak match"];
}

function renderResults(res) {
  const el = $("#results");
  const where = res.namespaces === "all" ? "all namespaces" : res.namespaces.join(" · ");
  const strataHit = Object.values(res.facets || {}).filter(Boolean).length;
  let html = `<div class="tally">
      <h2><b>${fmt(res.total)}</b> ${res.total === 1 ? "match" : "matches"} for <q>${esc(res.query)}</q></h2>
      <span class="meta">${esc(where)}</span>
    </div>`;
  if (res.scoped_by_prefix)
    html += `<p class="notice">Searching only <b>${esc(res.scoped_by_prefix)}</b>, because your query started with that namespace prefix.</p>`;

  if (!res.results.length) {
    const elsewhere = Object.entries(res.facets || {}).filter(([, n]) => n);
    html += `<div class="empty-state"><h2>No matches in these namespaces.</h2>
      <p>${elsewhere.length
        ? `There are matches in ${elsewhere.map(([n, c]) => `<b>${esc(n)}</b> (${c})`).join(", ")}. Turn those on in the left column.`
        : `Nothing in any namespace either. Try fewer words, or drop the quotes.`}</p></div>`;
    el.innerHTML = html;
    return;
  }

  const scores = res.results.filter((r) => r.score > -50).map((r) => r.score);
  const top = scores.length ? Math.min(...scores) : 0;
  html += `<ol class="hits" style="--start:${res.offset}">` + res.results.map((r, i) => {
    const [mark, tier, why] = quality(r, top);
    const w = r.score <= -50 ? 100 : Math.max(6, Math.round(100 * (top ? r.score / top : 0)));
    const snip = esc(r.snippet.replace(/(^|\s)#{2,6}\s+/g, "$1· ")).replace(/\*\*(.+?)\*\*/g, "<mark>$1</mark>");
    const open = state.article && state.article.toLowerCase() === r.title.toLowerCase();
    const bundled = textNs().has(r.namespace);
    return `<li class="hit-card ${open ? "open" : ""}" data-i="${i}" data-title="${esc(r.title)}" style="--c:${nsVar(r.namespace)}">
      <div class="hit-body">
        <div class="hit-title">
          <span class="q ${tier}" title="${why}">${mark}</span>
          <h3>${esc(r.title.replace(/^[^:]+:(?=.)/, (m) => r.namespace === "Main" ? m : ""))}</h3>
          <span class="ns" style="--c:${nsVar(r.namespace)}">${esc(r.namespace)}</span>
        </div>
        <p class="snip">${bundled ? (snip || "<i class='muted'>(matched on the title)</i>")
          : "<i class='muted'>(text for older versions is not bundled in this demo; open it to read it on the wiki)</i>"}</p>
        <div class="hit-meta">
          <span>edited ${day(r.last_modified)}</span>
          <span>${bundled ? fmt(r.length) + " chars" : "text on the wiki"}</span>
          <span class="depth" title="score ${r.score}">relevance <i style="--w:${w}%"></i></span>
        </div>
      </div></li>`;
  }).join("") + `</ol>`;

  const shown = res.offset + res.returned;
  if (res.total > PAGE) {
    html += `<div class="pager">
      <button class="ghost" data-page="-1" ${res.offset ? "" : "disabled"}>← previous</button>
      <span>${fmt(res.offset + 1)}–${fmt(shown)} of ${fmt(res.total)}</span>
      <button class="ghost" data-page="1" ${shown < res.total ? "" : "disabled"}>next →</button></div>`;
  }
  el.innerHTML = html;
}

function select(i) {
  const cards = [...document.querySelectorAll(".hit-card")];
  if (!cards.length) return;
  state.sel = Math.max(0, Math.min(cards.length - 1, i));
  cards.forEach((c, j) => c.classList.toggle("sel", j === state.sel));
  cards[state.sel].scrollIntoView({ block: "nearest" });
}

/* ── article reader ───────────────────────────────────────────────────── */
function linkify(text, targets, used) {
  // Wrap the first mention of each outgoing link target in the article text.
  const spans = [];
  for (const t of targets) {
    const key = t.toLowerCase();
    if (used.has(key) || t.length < 3) continue;
    const re = new RegExp(`\\b${t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}(?:e?s)?\\b`, "i");
    const m = re.exec(text);
    if (!m) continue;
    if (spans.some(([a, b]) => m.index < b && m.index + m[0].length > a)) continue;
    spans.push([m.index, m.index + m[0].length, t]);
    used.add(key);
  }
  spans.sort((a, b) => a[0] - b[0]);
  let out = "", at = 0;
  for (const [a, b, t] of spans) {
    out += esc(text.slice(at, a)) + `<a class="wl" data-title="${esc(t)}">${esc(text.slice(a, b))}</a>`;
    at = b;
  }
  return out + esc(text.slice(at));
}

function renderBody(body, links) {
  const targets = [...links].sort((a, b) => b.length - a.length);
  const used = new Set();
  const blocks = body.split(/\n{2,}/);
  const html = [];
  for (const raw of blocks) {
    const lines = raw.split("\n").filter((l) => l.trim());
    if (!lines.length) continue;
    let i = 0;
    while (i < lines.length) {
      const l = lines[i];
      const h = /^(#{2,6})\s+(.*)$/.exec(l);
      if (h) { const n = Math.min(h[1].length, 4); html.push(`<h${n}>${esc(h[2])}</h${n}>`); i++; continue; }
      if (l.includes(" | ")) {
        const rows = [];
        while (i < lines.length && lines[i].includes(" | ")) rows.push(lines[i++].split(" | "));
        const [head, ...rest] = rows;
        html.push(`<table>${rest.length ? `<thead><tr>${head.map((c) => `<th>${esc(c)}</th>`).join("")}</tr></thead>` : ""}
          <tbody>${(rest.length ? rest : rows).map((r) => `<tr>${r.map((c) => `<td>${esc(c)}</td>`).join("")}</tr>`).join("")}</tbody></table>`);
        continue;
      }
      if (/^\s*[*#]\s/.test(l)) {
        const items = [];
        while (i < lines.length && /^\s*[*#]\s/.test(lines[i])) items.push(lines[i++].replace(/^\s*[*#]\s+/, ""));
        html.push(`<ul>${items.map((t) => `<li>${linkify(t, targets, used)}</li>`).join("")}</ul>`);
        continue;
      }
      const para = [];
      while (i < lines.length && !/^(#{2,6}\s|\s*[*#]\s)/.test(lines[i]) && !lines[i].includes(" | ")) para.push(lines[i++]);
      html.push(`<p>${linkify(para.join(" "), targets, used)}</p>`);
    }
  }
  return html.join("\n");
}

let readSeq = 0;
async function openArticle(title, push = true) {
  const seq = ++readSeq;
  state.article = title;
  if (push) writeHash();
  const el = $("#reader");
  el.hidden = false;
  $("#mine").classList.add("reading");
  el.innerHTML = `<p class="loading">hauling ${esc(title)}…</p>`;
  markOpen();
  try {
    const a = await api("/api/article", { title });
    if (seq !== readSeq) return;
    const base = a.title.replace(/^[^:]+:(?=.)/, (m) => a.namespace === "Main" ? m : "");
    const tl = a.strata.length > 1 ? `<div class="timeline"><span class="eyebrow">This article in other versions</span><div class="tl">
        ${a.strata.map((s) => `<a href="#" data-title="${esc(s.title)}" class="${s.current ? "cur" : ""}" style="--c:${nsVar(s.namespace)}">
          <span class="tn">${esc(s.namespace)}</span><span class="td">${day(s.last_modified)}</span></a>`).join("")}
      </div></div>` : "";
    el.innerHTML = `
      <div class="reader-bar">
        <span class="ns" style="--c:${nsVar(a.namespace)}">${esc(a.namespace)}</span>
        <button class="ghost" data-close title="Close (Esc)">close ✕</button>
      </div>
      <h1>${esc(base)}</h1>
      <p class="sub"><span>${esc(a.title)}</span><span>edited ${day(a.last_modified)}</span><span>${a.text_bundled === false ? "text on the wiki" : fmt(a.length) + " chars"}</span></p>
      ${a.redirected_from ? `<p class="redir">Redirected from <b>${a.redirected_from.map(esc).join(" → ")}</b></p>` : ""}
      ${tl}
      <div class="prose">${a.body ? renderBody(a.body, a.links || [])
        : a.text_bundled === false
          ? `<p class='muted'>This demo carries the full text of the current game (Main, DF2014, Masterwork) only, to keep the download to 13.7 MB. Older versions are searchable, but their text stays on the wiki: <a href="${wikiUrl(a.title)}" target="_blank" rel="noopener">read ${esc(a.title)} on dwarffortresswiki.org ↗</a></p>`
          : "<p class='muted'>This page has no text.</p>"}</div>
      <div class="ledger">
        <div><h4 class="eyebrow">Categories</h4>${a.categories.length
          ? `<div class="tags">${a.categories.map((c) => `<button class="tag" data-q="${esc(c)}">${esc(c)}</button>`).join("")}</div>`
          : `<p class="muted">None recorded.</p>`}</div>
        <div><h4 class="eyebrow">Linked from</h4>${a.backlinks.length
          ? `<div class="tags">${a.backlinks.map((t) => `<button class="tag" data-title="${esc(t)}">${esc(t)}</button>`).join("")}</div>`
          : `<p class="muted">No indexed page links here.</p>`}</div>
      </div>`;
    el.scrollTop = 0;
  } catch (e) {
    if (seq !== readSeq) return;
    el.innerHTML = `<div class="reader-bar"><span></span><button class="ghost" data-close>close ✕</button></div>
      <div class="err">${esc(e.message)}</div>
      <p><button class="ghost" data-q="${esc(title)}">Search for “${esc(title)}” instead</button></p>`;
  }
}

function closeArticle(push = true) {
  state.article = null;
  $("#reader").hidden = true;
  $("#mine").classList.remove("reading");
  if (push) writeHash();
  markOpen();
}
function markOpen() {
  document.querySelectorAll(".hit-card").forEach((c) =>
    c.classList.toggle("open", !!state.article && c.dataset.title.toLowerCase() === state.article.toLowerCase()));
}

/* ── suggest ──────────────────────────────────────────────────────────── */
let sugSeq = 0, sugSel = -1;
async function suggest(q) {
  const seq = ++sugSeq;
  const ul = $("#suggest");
  if (q.trim().length < 2 || state.advanced) { ul.hidden = true; return; }
  try {
    const { titles } = await api("/api/suggest", { q });
    if (seq !== sugSeq || document.activeElement !== $("#q")) return;
    sugSel = -1;
    ul.innerHTML = titles.map((t, i) => `<li role="option" data-i="${i}" data-title="${esc(t.title)}">
      <span class="t">${esc(t.namespace === "Main" ? t.title : t.title.replace(/^[^:]+:(?=.)/, ""))}</span><span class="ns" style="--c:${nsVar(t.namespace)}">${esc(t.namespace)}</span></li>`).join("");
    ul.hidden = !titles.length;
  } catch { ul.hidden = true; }
}

/* ── events ───────────────────────────────────────────────────────────── */
function submit(q) {
  state.q = q.trim(); state.offset = 0;
  $("#q").value = state.q;
  $("#suggest").hidden = true;
  writeHash();
  runSearch();
}

function wire() {
  const input = $("#q");
  $("#form").addEventListener("submit", (e) => { e.preventDefault(); submit(input.value); });
  input.addEventListener("input", () => suggest(input.value));
  input.addEventListener("blur", () => setTimeout(() => ($("#suggest").hidden = true), 150));
  input.addEventListener("keydown", (e) => {
    const ul = $("#suggest"), items = [...ul.children];
    if (ul.hidden || !items.length) return;
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      sugSel = (sugSel + (e.key === "ArrowDown" ? 1 : -1) + items.length) % items.length;
      items.forEach((li, i) => li.setAttribute("aria-selected", i === sugSel));
    } else if (e.key === "Enter" && sugSel >= 0) {
      e.preventDefault(); ul.hidden = true; openArticle(items[sugSel].dataset.title);
    } else if (e.key === "Escape") ul.hidden = true;
  });
  $("#suggest").addEventListener("mousedown", (e) => {
    const li = e.target.closest("li"); if (li) { e.preventDefault(); $("#suggest").hidden = true; openArticle(li.dataset.title); }
  });
  $("#advanced").addEventListener("change", (e) => { state.advanced = e.target.checked; writeHash(); if (state.q) runSearch(); });
  $("#random").addEventListener("click", async () => { const { title } = await api("/api/random"); if (title) openArticle(title); });
  $("#scope-reset").addEventListener("click", () => { state.scope = null; state.offset = 0; writeHash(); state.q ? runSearch() : renderStrata(); });
  document.querySelector("[data-home]").addEventListener("click", (e) => {
    e.preventDefault(); state.q = ""; state.offset = 0; input.value = ""; closeArticle(false); writeHash(); runSearch();
  });

  const column = $("#column");
  column.addEventListener("click", (e) => { const s = e.target.closest(".stratum"); if (s) toggleStratum(s.dataset.ns); });
  column.addEventListener("keydown", (e) => {
    const s = e.target.closest(".stratum");
    if (s && (e.key === " " || e.key === "Enter")) { e.preventDefault(); toggleStratum(s.dataset.ns); }
  });

  document.addEventListener("click", (e) => {
    const t = e.target;
    const layer = t.closest(".layer[data-ns]");
    if (layer) { state.scope = new Set([layer.dataset.ns]); writeHash(); renderStrata(); input.focus(); return; }
    const seed = t.closest("[data-q]");
    if (seed) { e.preventDefault(); submit(seed.dataset.q); return; }
    const page = t.closest("[data-page]");
    if (page) { state.offset = Math.max(0, state.offset + PAGE * +page.dataset.page); writeHash(); runSearch(); $("#results").scrollIntoView(); return; }
    if (t.closest("[data-close]")) { closeArticle(); return; }
    const ttl = t.closest("[data-title]");
    if (ttl && !ttl.closest("#suggest")) { e.preventDefault(); openArticle(ttl.dataset.title); }
  });

  document.addEventListener("keydown", (e) => {
    const typing = /INPUT|TEXTAREA/.test(document.activeElement?.tagName);
    if (e.key === "/" && !typing) { e.preventDefault(); input.focus(); input.select(); return; }
    if (e.key === "Escape") {
      if (typing) { input.blur(); return; }
      if (state.article) closeArticle();
      return;
    }
    if (typing) return;
    if (e.key === "j" || e.key === "ArrowDown") { e.preventDefault(); select(state.sel + 1); }
    else if (e.key === "k" || e.key === "ArrowUp") { e.preventDefault(); select(state.sel - 1); }
    else if (e.key === "Enter" && state.sel >= 0) {
      const c = document.querySelectorAll(".hit-card")[state.sel]; if (c) openArticle(c.dataset.title);
    }
  });

  window.addEventListener("popstate", () => sync());
}

async function sync() {
  readHash();
  $("#q").value = state.q;
  $("#advanced").checked = state.advanced;
  await runSearch();
  if (state.article) openArticle(state.article, false); else closeArticle(false);
}

async function boot() {
  wire();
  try {
    state.info = await api("/api/info");
  } catch (e) {
    $("#results").innerHTML = `<div class="err">The index is not available: ${esc(e.message)}</div>`;
    return;
  }
  state.strata = state.info.strata.filter((s) => s.indexed || s.default);
  const i = state.info;
  i.pages_indexed = state.info.strata.reduce((n, s) => n + s.indexed, 0);
  $("#vintage").innerHTML = `<b>${fmt(i.pages_indexed)}</b> pages indexed · wiki content up to <b>${day(i.dump_revision_max)}</b> · v${esc(i.server_version)}`;
  await sync();
}

boot();
