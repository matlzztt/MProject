/* Legends Codex — the UI. It draws what api.py returns and nothing else.
 * Every record shows the calls that produced it: legends_query functions in
 * gold, bridge SQL in grey. */
"use strict";

const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", "\"": "&quot;" }[c]));
const title = (s) => String(s ?? "").replace(/(^|[\s-])\p{Ll}/gu, (m) => m.toUpperCase());
const fmt = (n) => Number(n || 0).toLocaleString("en-US");
const cap = (s) => (s ? s[0].toUpperCase() + s.slice(1) : "");

/* ---------- glyphs and colours ---------- */
const RACE_COL = { dwarf: "var(--gold)", human: "var(--bone)", elf: "var(--verd)", goblin: "var(--blood)", kobold: "var(--violet)" };
const raceCol = (r) => RACE_COL[r] || "var(--amber)";
const BEINGS = new Set(["megabeast", "semimegabeast", "titan", "generated", "deity", "night creature", "forgotten beast"]);
const figGlyph = (f) => (BEINGS.has(f.being_kind) ? "&amp;" : "☺");
const SITE_TYPES = {
  "fortress": ["Ω", "var(--gold)"], "mountain halls": ["Ω", "var(--gold-dim)"], "hillocks": ["∩", "var(--s-hill)"],
  "dark fortress": ["π", "var(--blood)"], "dark pits": ["▼", "var(--blood)"], "town": ["#", "var(--bone)"],
  "hamlet": ["+", "var(--dust)"], "castle": ["Ψ", "var(--azure)"], "fort": ["■", "var(--azure)"],
  "tower": ["Î", "var(--azure)"], "forest retreat": ["♣", "var(--verd)"], "camp": ["^", "var(--amber)"],
  "lair": ["♠", "var(--amber)"], "mysterious lair": ["♠", "var(--violet)"], "cave": ["○", "var(--violet)"],
  "monastery": ["‡", "var(--bone)"], "tomb": ["†", "var(--ash)"], "mysterious dungeon": ["◘", "var(--violet)"],
  "vault": ["◙", "var(--gold-dim)"], "shrine": ["¤", "var(--gold)"], "labyrinth": ["▒", "var(--violet)"],
};
const siteG = (t) => SITE_TYPES[t] || ["·", "var(--dust)"];

/* event labels -> strip categories */
const CAT = {
  died: { c: "var(--death)", k: "Deaths", m: ["Death", "Devoured"] },
  war: { c: "var(--blood)", k: "Violence", m: ["Skirmish", "Wounding", "Abduction", "Theft", "Field battle", "Attacked site", "Destroyed site", "Razed structure", "Body abused"] },
  office: { c: "var(--gold)", k: "Offices & entities", m: ["Joined entity", "Position gained", "Position lost", "Entity created", "Site taken over", "Created site"] },
  culture: { c: "var(--verd)", k: "Culture", m: ["Authored work", "Performance", "Ceremony", "Competition", "Procession", "Artifact created"] },
  bonds: { c: "var(--violet)", k: "Bonds", m: ["Bond formed", "Bond ended"] },
};
const catOf = (label) => Object.keys(CAT).find((k) => CAT[k].m.includes(label));

/* ---------- state ---------- */
const st = { tab: "fig", q: "", facet: "", page: 1, yr: null, sel: null, off: 0, world: null, facets: {} };
const KIND = { hf: "fig", site: "site", entity: "civ" };
const R = (kind, id, label) => `<button class="ref" data-k="${kind}" data-id="${id}">${esc(title(label))}</button>`;
const role = (r) => String(r || "").replace(/_hfid$|_id$|_enid$/, "").replace(/_/g, " ");
const entLabel = (e) => e.display_name || e.name || `${(e.race || "").replace(/_/g, " ")} ${e.type || "entity"} (entity ${e.id})`;

function queryBox(calls) {
  const seen = new Map();
  for (const c of calls) {
    const key = c.src === "bridge" ? c.fn : `${c.fn}(${[...c.args.map((a) => JSON.stringify(a)), ...Object.entries(c.kwargs).map(([k, v]) => `${k}=${JSON.stringify(v)}`)].join(", ")})`;
    seen.set(key, { ...c, key, n: (seen.get(key)?.n || 0) + 1 });
  }
  const lines = [...seen.values()].map((c) => c.src === "bridge"
    ? `<span class="bridge"><b>${esc(c.key)}</b>${c.n > 1 ? ` ×${c.n}` : ""}</span>`
    : `legends_query.<b>${esc(c.fn)}</b>(${esc(c.key.slice(c.fn.length + 1, -1)).replace(/=([^,)]+)/g, "=<i>$1</i>")})${c.n > 1 ? ` ×${c.n}` : ""}`);
  return `<div class="query" aria-label="Calls that produced this record">${lines.join("\n")}</div>`;
}

function who(e, skip) {
  const ps = (e.participants || []).filter((p) => p.name && !(skip && p.ref_type === skip[0] && p.ref_id === skip[1]));
  const parts = ps.slice(0, 5).map((p) => `<span class="role">${esc(role(p.role))}</span>${R(KIND[p.ref_type], p.ref_id, p.name)}`);
  if (ps.length > 5) parts.push(`<span class="role">+${ps.length - 5} more</span>`);
  return parts.join(" · ");
}

function chronicle(page, route, args) {
  if (!page.total) return `<p class="note">Nothing recorded.</p>`;
  const skip = route === "fig" ? ["hf", args.hf_id] : route === "site" ? ["site", args.site_id] : route === "civ" ? ["entity", args.entity_id] : null;
  const rows = page.items.map((e) => {
    const k = catOf(e.label);
    return `<li><span class="y">${e.year}</span><span class="dot" style="color:${k ? CAT[k].c : "var(--ash)"}"></span>
      <span class="t"><span class="lbl">${esc(e.label)}</span>${e.role ? ` <span class="ev-who"><span class="role">as ${esc(role(e.role))}</span></span>` : ""}<br><span class="ev-who">${who(e, skip)}</span></span></li>`;
  }).join("");
  const from = page.offset + 1, to = page.offset + page.items.length;
  return `<ol class="chron">${rows}</ol>
    <div class="morebar"><button data-more="-1" ${page.offset ? "" : "disabled"}>‹ earlier</button>
    <span>${fmt(from)}–${fmt(to)} of ${fmt(page.total)} · paged by the query layer, ${page.limit} at a time</span>
    <button data-more="1" ${page.has_more ? "" : "disabled"}>later ›</button></div>`;
}

/* ---------- index ---------- */
const TABS = [["fig", "Figures"], ["site", "Sites"], ["civ", "Entities"], ["event", "Events"]];

async function renderTabs() {
  $("#tabs").innerHTML = TABS.map(([k, l]) => `<button role="tab" aria-selected="${st.tab === k}" data-tab="${k}">${l}</button>`).join("");
  if (!st.facets[st.tab]) st.facets[st.tab] = (await codex.call("facets", { kind: st.tab })).body;
  const all = { fig: "All races", site: "All site types", civ: "All entity types", event: "All events" }[st.tab];
  $("#facet").innerHTML = `<option value="">${all}</option>` + st.facets[st.tab]
    .map((f) => `<option value="${esc(f.v)}"${f.v === st.facet ? " selected" : ""}>${esc(cap(String(f.v).replace(/_/g, " ")))} · ${fmt(f.n)}</option>`).join("");
  $("#q").disabled = st.tab === "event";
  $("#q").placeholder = st.tab === "event" ? "Filter events by type or years" : "Search names…";
}

let listSeq = 0;
async function renderList() {
  const seq = ++listSeq;
  const res = (await codex.call("list", { kind: st.tab, text: st.q, facet: st.facet, page: st.page, years: st.tab === "event" ? st.yr : null })).body;
  if (seq !== listSeq) return;
  const L = $("#list");
  if (!res.items.length) L.innerHTML = `<li class="empty">No records match. Try a shorter name or clear the filter.</li>`;
  else if (st.tab === "event") L.innerHTML = res.items.map((e) => {
    const p = (e.participants || []).find((x) => x.name && x.ref_type === "hf") || (e.participants || []).find((x) => x.name);
    return `<li><button class="ev" ${p ? `data-k="${KIND[p.ref_type]}" data-id="${p.ref_id}"` : ""}><span class="y">${e.year}</span><span>${esc(e.label)}${p ? ` · ${esc(title(p.name))}` : ""}</span></button></li>`;
  }).join("");
  else L.innerHTML = res.items.map((r) => {
    const cur = st.sel && st.sel.k === st.tab && st.sel.id === r.id;
    const [g, col, meta, name] = st.tab === "fig" ? [figGlyph(r), raceCol(r.race), esc(r.race || ""), r.name]
      : st.tab === "site" ? [...siteG(r.type), esc(r.type), r.name]
      : ["¶", raceCol(r.race), esc((r.type || "").replace(/_/g, " ")), entLabel(r)];
    return `<li><button data-k="${st.tab}" data-id="${r.id}" aria-current="${cur}"><span class="g" style="color:${col}">${g}</span><span class="n">${esc(title(name))}</span><span class="m">${meta}</span></button></li>`;
  }).join("");
  const pages = Math.max(1, Math.ceil(res.total / 25));
  $("#pageinfo").textContent = `${res.total ? fmt(res.offset + 1) : 0}–${fmt(res.offset + res.items.length)} of ${fmt(res.total)}`;
  $("#prev").disabled = st.page <= 1; $("#next").disabled = st.page >= pages;
}

/* ---------- record ---------- */
let recSeq = 0;
async function renderRecord() {
  const s = st.sel, el = $("#record");
  if (!s) return;
  const seq = ++recSeq;
  const args = s.k === "fig" ? { hf_id: s.id } : s.k === "site" ? { site_id: s.id } : { entity_id: s.id };
  let out;
  try { out = await codex.call(s.k, { ...args, offset: st.off }); }
  catch (e) { el.innerHTML = `<p class="note">${esc(e.message)}</p>`; return; }
  if (seq !== recSeq) return;
  const r = out.body;
  let h = "";
  if (s.k === "fig") {
    const fam = Object.entries(r.relationships.family || {}), soc = Object.entries(r.relationships.social || {});
    h = `<div><div class="kicker"><span class="glyph" style="color:${raceCol(r.race)}">${figGlyph(r)}</span>Historical figure · #${r.id}</div>
      <div class="rec-name" role="heading" aria-level="2">${esc(title(r.name))}</div>
      <div class="rec-tr">${esc(cap(r.race))}${r.being_kind && r.being_kind !== "mundane" ? " · " + esc(r.being_kind) : ""}${r.caste && r.caste !== "DEFAULT" ? " · " + esc(r.caste.toLowerCase()) : ""}</div></div>
      <div class="chips"><span class="chip">${esc(r.lifespan)}</span>${(r.spheres || []).map((x) => `<span class="chip">${esc(x)}</span>`).join("")}
        ${Object.entries(r.affiliations || {}).map(([k, n]) => `<span class="chip">${esc(k)} · ${n}</span>`).join("")}</div>
      <div class="cols">
        <div class="sect"><h3>Kin <em>${r.kin.length}</em></h3>${r.kin.length ? `<ul class="links">${r.kin.map((k) => `<li><span class="rel">${esc(k.rel)}</span>${R("fig", k.id, k.name)}</li>`).join("")}</ul>` : `<p class="note">No recorded kin.</p>`}</div>
        <div class="sect"><h3>Allegiances <em>typed links</em></h3>${r.links.length ? `<ul class="links">${r.links.map((l) => `<li><span class="rel" style="color:${l.cat === "opposition" ? "var(--blood)" : l.cat === "custody" ? "var(--violet)" : "var(--dust)"}">${esc(l.rel)}</span>${R("civ", l.id, entLabel(l))}</li>`).join("")}</ul>` : `<p class="note">Belongs to no entity.</p>`}</div>
        <div class="sect"><h3>Offices <em>tenures only</em></h3>${r.positions_held.length ? `<ul class="links">${r.positions_held.map((p) => `<li><span class="rel" style="color:var(--gold)">${esc(p.position_name)}</span>${R("civ", p.entity_id, p.entity || "entity " + p.entity_id)}<span class="m mono" style="color:var(--ash);font-size:12px">&nbsp;${p.start_year ?? "?"}–${p.end_year ?? ""}</span></li>`).join("")}</ul>` : `<p class="note">Held no office.</p>`}</div>
        <div class="sect"><h3>Relationships <em>counts</em></h3>${fam.length || soc.length ? `<ul class="links">${[...fam, ...soc].map(([k, n]) => `<li><span class="rel">${esc(k)}</span>${n}</li>`).join("")}</ul>` : `<p class="note">None recorded.</p>`}</div>
      </div>
      <div class="sect"><h3>Chronicle <em>${fmt(r.timeline.total)} events</em></h3>${chronicle(r.timeline, "fig", args)}</div>`;
  } else if (s.k === "site") {
    const [g, col] = siteG(r.type);
    h = `<div><div class="kicker"><span class="glyph" style="color:${col}">${g}</span>${esc(cap(r.type))} · #${r.id}${r.coords ? ` · <span class="mono">${esc(r.coords)}</span>` : ""}</div>
      <div class="rec-name" role="heading" aria-level="2">${esc(title(r.name))}</div></div>
      <div class="chips"><span class="chip">${esc(r.type)}</span><span class="chip">${r.owner ? "held by " + esc(title(r.owner)) : "unclaimed"}</span><span class="chip">${fmt(r.event_count)} events</span><span class="chip">${r.structures.length} structures</span></div>
      <div class="cols">
        <div class="sect"><h3>Holder</h3>${r.owner_entity_id != null ? `<ul class="links"><li><span class="rel">entity</span>${R("civ", r.owner_entity_id, r.owner)}</li></ul>` : `<p class="note">No entity holds this site.</p>`}</div>
        <div class="sect"><h3>Structures <em>${r.structures.length}</em></h3>${r.structures.length ? `<ul class="links">${r.structures.slice(0, 12).map((x) => `<li><span class="rel">${esc(x.type)}</span>${esc(title(x.name || ""))}</li>`).join("")}</ul>` : `<p class="note">No structures recorded.</p>`}</div>
      </div>
      <div class="sect"><h3>Chronicle <em>${fmt(r.timeline.total)} events</em></h3>${chronicle(r.timeline, "site", args)}</div>`;
  } else {
    const mc = r.member_counts || {};
    h = `<div><div class="kicker"><span class="glyph" style="color:${raceCol(r.race)}">¶</span>${esc(cap((r.race || "").replace(/_/g, " ")))} ${esc(r.type || "entity")} · #${r.id}</div>
      <div class="rec-name" role="heading" aria-level="2">${esc(title(entLabel(r)))}</div></div>
      <div class="chips"><span class="chip">${esc(r.type)}</span><span class="chip">${fmt(r.site_count)} sites</span><span class="chip">${fmt(r.war_count)} wars</span>
        ${Object.entries(mc).flatMap(([cat, d]) => Object.entries(d).map(([k, n]) => `<span class="chip">${esc(k)} · ${fmt(n)}</span>`)).join("")}</div>
      <div class="cols">
        <div class="sect"><h3>Leaders <em>governance tenures only</em></h3>${r.current_leaders.length ? `<ul class="links">${r.current_leaders.map((l) => `<li><span class="rel" style="color:var(--gold)">${esc(l.position_name)}</span>${R("fig", l.hf_id, l.name)}<span class="m mono" style="color:var(--ash);font-size:12px">&nbsp;since ${l.start_year ?? "?"}</span></li>`).join("")}</ul>` : `<p class="note">No current office holders.</p>`}</div>
        <div class="sect"><h3>Wars <em>entity vs entity</em></h3>${r.wars.length ? `<ul class="links">${r.wars.slice(0, 12).map((w) => `<li><span class="rel" style="color:var(--blood)">${w.start_year}–${w.end_year ?? ""}</span>${R("civ", w.opponent_id, w.opponent)}</li>`).join("")}</ul>${r.wars.length > 12 ? `<p class="note">and ${r.wars.length - 12} more</p>` : ""}` : `<p class="note">Fought no wars.</p>`}</div>
        <div class="sect"><h3>Members <em>${fmt(r.members.total)}</em></h3>${r.members.items.length ? `<ul class="links">${r.members.items.map((m) => `<li><span class="rel">${esc(m.link_detail)}</span>${R("fig", m.hf_id, m.name)}</li>`).join("")}</ul>${r.members.has_more ? `<p class="note">first ${r.members.items.length} of ${fmt(r.members.total)}, paged</p>` : ""}` : `<p class="note">No affiliated figures.</p>`}</div>
        <div class="sect"><h3>Sites <em>${fmt(r.site_count)}</em></h3>${r.sites.length ? `<ul class="links">${r.sites.map((x) => `<li><span class="rel" style="color:${siteG(x.type)[1]}">${siteG(x.type)[0]} ${esc(x.type)}</span>${R("site", x.id, x.name)}</li>`).join("")}</ul>` : `<p class="note">Holds no sites.</p>`}</div>
      </div>
      <div class="sect"><h3>Chronicle <em>${fmt(r.timeline.total)} events</em></h3>${chronicle(r.timeline, "civ", args)}</div>`;
  }
  el.innerHTML = h + queryBox(out.calls);
  if (!st.keepScroll) el.scrollTop = 0;
  st.keepScroll = false;
  drawMap();
}

/* ---------- map ---------- */
const cv = $("#map"), cx = cv.getContext("2d");
const cssVar = (v) => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
const rc = (c) => (c.startsWith("var(") ? cssVar(c.slice(4, -1)) : c);
let N = 66;
function drawMap() {
  const w = st.world; if (!w) return;
  const cell = cv.width / N, BG = cssVar("--bg");
  cx.fillStyle = BG; cx.fillRect(0, 0, cv.width, cv.height);
  cx.fillStyle = cssVar("--seam");
  for (let y = 0; y < N; y += 2) for (let x = 0; x < N; x += 2) cx.fillRect(x * cell + cell / 2, y * cell + cell / 2, 1, 1);
  const selSite = st.sel && st.sel.k === "site" ? st.sel.id : null;
  const selEnt = st.sel && st.sel.k === "civ" ? st.sel.id : null;
  cx.textAlign = "center"; cx.textBaseline = "middle"; cx.font = `700 ${cell * 1.35}px ${cssVar("--glyph")}`;
  for (const s of w.sites) {
    const [g, col] = siteG(s.type), px = s.x * cell + cell / 2, py = s.y * cell + cell / 2;
    const hl = s.id === selSite || (selEnt && s.owner === selEnt);
    if (hl) { cx.fillStyle = cssVar("--gold"); cx.globalAlpha = .22; cx.beginPath(); cx.arc(px, py, cell * 1.7, 0, 7); cx.fill(); cx.globalAlpha = 1; }
    cx.fillStyle = rc(col); cx.globalAlpha = selSite || selEnt ? (hl ? 1 : .4) : 1;
    cx.fillText(g, px, py + 1); cx.globalAlpha = 1;
    if (s.id === selSite) { cx.strokeStyle = cssVar("--gold"); cx.lineWidth = 1.5; cx.strokeRect(px - cell * 1.1, py - cell * 1.1, cell * 2.2, cell * 2.2); }
  }
}
function siteAt(ev) {
  const r = cv.getBoundingClientRect(), x = (ev.clientX - r.left) / r.width * N, y = (ev.clientY - r.top) / r.height * N;
  let best = null, bd = 1.8;
  for (const s of st.world.sites) { const d = Math.hypot(s.x + .5 - x, s.y + .5 - y); if (d < bd) { bd = d; best = s; } }
  return best;
}
cv.addEventListener("mousemove", (e) => {
  if (!st.world) return;
  const s = siteAt(e), [g, col] = s ? siteG(s.type) : [];
  $("#maptip").innerHTML = s ? `<span style="color:${col}" class="mono">${g}</span> ${esc(title(s.name))} · ${esc(s.type)} · (${s.x}, ${s.y})` : "Sites at their recorded coordinates. The export carries no terrain, so none is drawn.";
});
cv.addEventListener("click", (e) => { if (!st.world) return; const s = siteAt(e); if (s) select("site", s.id); });

/* ---------- ages strip ---------- */
function renderStrip() {
  const w = st.world, B = 5, hi = w.years[1] + B - (w.years[1] % B);
  const bins = new Map();
  for (const row of w.strip) {
    const k = catOf(row.label); if (!k) continue;
    const b = bins.get(row.y) || {}; b[k] = (b[k] || 0) + row.n; bins.set(row.y, b);
  }
  const order = ["office", "culture", "bonds", "war", "died"];
  const max = Math.max(...[...bins.values()].map((b) => order.reduce((s, k) => s + (b[k] || 0), 0)));
  const W = 1000, H = 120, top = 12, base = 96, n = hi / B, bw = W / n;
  let svg = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Events per five-year span, by kind">`;
  for (let i = 0; i < n; i++) {
    const y = i * B, b = bins.get(y) || {}, act = st.yr && st.yr[0] === y;
    let yy = base;
    svg += `<g class="bar" data-y="${y}" tabindex="0" role="button" aria-label="Years ${y} to ${y + B - 1}"><rect x="${i * bw}" y="${top}" width="${bw}" height="${base - top}" fill="${act ? "var(--hl)" : "transparent"}"/>`;
    for (const k of order) { const c = b[k] || 0; if (!c) continue; const hh = c / max * (base - top - 4); yy -= hh; svg += `<rect x="${i * bw + 1}" y="${yy}" width="${bw - 2}" height="${hh}" fill="${CAT[k].c}"/>`; }
    svg += `</g>`;
  }
  svg += `<line x1="0" x2="${W}" y1="${base}" y2="${base}" stroke="var(--seam-hi)"/>`;
  for (let y = 0; y <= hi; y += 25) svg += `<text x="${y / hi * W}" y="${base + 14}" text-anchor="${y === 0 ? "start" : y >= hi ? "end" : "middle"}">${y}</text>`;
  svg += `<text x="${W}" y="${base + 24}" text-anchor="end">year</text></svg>`;
  $("#strip").innerHTML = svg;
  $("#keys").innerHTML = order.map((k) => `<span><i style="background:${CAT[k].c}"></i>${CAT[k].k}</span>`).join("") +
    `<span style="color:var(--ash)">settling and job changes not drawn</span>` +
    (st.yr ? ` <button class="filter-pill" id="clearyr">${st.yr[0]}–${st.yr[1] - 1} ✕</button>` : "");
}
async function pickYears(y) {
  st.yr = st.yr && st.yr[0] === y ? null : [y, y + 5];
  if (st.tab !== "event") { st.tab = "event"; st.facet = ""; await renderTabs(); }
  st.page = 1; renderList(); renderStrip();
}
$("#strip").addEventListener("click", (e) => { const g = e.target.closest(".bar"); if (g) pickYears(+g.dataset.y); });
$("#strip").addEventListener("keydown", (e) => { const g = e.target.closest(".bar"); if (g && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); pickYears(+g.dataset.y); } });
$("#keys").addEventListener("click", (e) => { if (e.target.id === "clearyr") { st.yr = null; st.page = 1; renderList(); renderStrip(); } });

/* ---------- chrome ---------- */
function renderChrome(man) {
  const w = st.world, c = w.counts;
  const src = (man.world.parsed_from || []).filter(Boolean);
  $("#worldname").innerHTML = `A real world, year <b>${w.years[1]}</b> · exported from <span class="mono">${esc(src[0] || "?")}</span>`;
  $("#tally").innerHTML = [["Figures", c.figures], ["Sites", c.sites], ["Entities", c.entities], ["Events", c.events]]
    .map(([k, v]) => `<div><span>${k}</span><b>${fmt(v)}</b></div>`).join("");
  $("#ledger").innerHTML = w.ledger.map((l) => `<li><span class="${l.bad ? "bad" : "ok"}">${l.bad ? "✗" : "✓"}</span><span>${esc(l.label)}</span><span class="c">${l.bad ? fmt(l.bad) + " of " : ""}${fmt(l.of)}</span></li>`).join("");
  $("#src").innerHTML = `<b>checked</b><span>live, in this tab, on the shipped database</span><b>source</b><span>${src.map(esc).join("<br>")}</span>` +
    `<b>parsed</b><span>${esc((man.world.parsed_at || "").slice(0, 10))} by legends_parser.py</span>` +
    `<b>query</b><span>legends_query.py @ ${esc(man.query_layer.commit)}</span>`;
  N = Math.max(...w.sites.map((s) => Math.max(s.x, s.y))) + 3;
  $("#mapdim").textContent = `${N}×${N} · ${fmt(w.sites.length)} sites`;
  const present = [...new Set(w.sites.map((s) => s.type))].sort((a, b) => w.sites.filter((s) => s.type === b).length - w.sites.filter((s) => s.type === a).length);
  $("#maplegend").innerHTML = present.map((t) => `<span><b style="color:${siteG(t)[1]}">${siteG(t)[0]}</b>${esc(t)}</span>`).join("");
}

/* ---------- routing + events ---------- */
function select(k, id, fromHash) {
  st.sel = { k, id }; st.off = 0;
  if (!fromHash) { try { history.replaceState(null, "", "#" + k + "-" + id); } catch (e) { location.hash = k + "-" + id; } }
  renderRecord(); renderList();
}
document.addEventListener("click", async (e) => {
  const t = e.target.closest("[data-tab]");
  if (t) { st.tab = t.dataset.tab; st.facet = ""; st.page = 1; st.q = ""; $("#q").value = ""; await renderTabs(); renderList(); return; }
  const m = e.target.closest("[data-more]");
  if (m) { st.off = Math.max(0, st.off + (+m.dataset.more) * 25); st.keepScroll = true; renderRecord(); return; }
  const r = e.target.closest("[data-k][data-id]");
  if (r && !r.closest("#tabs")) select(r.dataset.k, +r.dataset.id);
});
let qTimer;
$("#q").addEventListener("input", (e) => { clearTimeout(qTimer); qTimer = setTimeout(() => { st.q = e.target.value; st.page = 1; renderList(); }, 180); });
$("#facet").addEventListener("change", (e) => { st.facet = e.target.value; st.page = 1; renderList(); });
$("#prev").onclick = () => { st.page--; renderList(); };
$("#next").onclick = () => { st.page++; renderList(); };
function fromHash() {
  const m = /^#(fig|site|civ)-(\d+)$/.exec(location.hash);
  if (m) { select(m[1], +m[2], true); return true; }
  return false;
}
window.addEventListener("hashchange", fromHash);

(async () => {
  let man;
  try { man = await codex.ready; } catch (e) { return; }   // bridge.js shows the failure
  st.world = (await codex.call("world")).body;
  renderChrome(man); renderStrip();
  await renderTabs();
  if (!fromHash()) select("fig", st.world.star, true); else renderList();
  document.fonts && document.fonts.ready.then(drawMap);
})();
