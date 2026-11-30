/* Portfolio demo shim: answers the web UI's /api/* calls from an index that the
   project's own Python search engine pre-built over its demo corpus. */
(function(){
  const D = window.__WIKI__;
  const NSN = D.searchable;
  const DEF_IDS = D.default;
  const json = (b, s = 200) => new Response(JSON.stringify(b), { status: s, headers: { "Content-Type": "application/json" } });
  const err = (m) => json({ error: m }, 400);
  const STOP = new Set(["and", "or", "not", "near"]);

  function resolve(ns) {
    if (!ns) return null;
    const names = ns.split(",").map(s => s.trim()).filter(Boolean);
    if (names.some(n => n.toLowerCase() === "all")) return NSN.slice();
    return names.map(n => {
      const hit = NSN.find(x => x.toLowerCase() === n.toLowerCase());
      if (!hit) throw new Error(`unknown namespace '${n}'. Searchable namespaces: ${NSN.slice().sort().join(", ")}`);
      return hit;
    });
  }

  function search(p) {
    let q = (p.get("q") || "").trim();
    if (!q) return err("type something to search for");
    let scope;
    try { scope = resolve(p.get("ns")); } catch (e) { return err(e.message); }
    const advanced = ["1", "true", "yes"].includes(p.get("advanced") || "");
    let prefix = null;
    const m = /^([^:\s]+):(.+)$/.exec(q);
    if (m) { const hit = NSN.find(x => x.toLowerCase() === m[1].toLowerCase()); if (hit) { prefix = hit; scope = [hit]; q = m[2]; } }
    if (!scope) scope = D.info.default_scope;
    const limit = Math.min(50, Math.max(1, parseInt(p.get("limit") || "20", 10)));
    const offset = Math.max(0, parseInt(p.get("offset") || "0", 10));
    let toks = [...new Set((q.toLowerCase().match(/[a-z0-9]+/g) || []))];
    if (advanced) toks = toks.filter(t => !STOP.has(t));
    const lists = toks.map(t => D.S[t] || []);
    let hits = [];
    if (toks.length && lists.every(l => l.length)) {
      const maps = lists.map(l => new Map(l.map(r => [r[0], r])));
      for (const r of lists[0]) {
        if (!maps.every(mp => mp.has(r[0]))) continue;
        let snip = r[3];
        for (const t of toks.slice(1)) snip = snip.replace(new RegExp("(?<![*\\w])(" + t + ")(?![*\\w])", "gi"), "**$1**");
        hits.push({ title: r[0], namespace: r[1], last_modified: r[2], snippet: snip,
          score: +maps.reduce((s, mp) => s + mp.get(r[0])[4], 0).toFixed(3), length: r[5] });
      }
      for (const h of hits) { const base = h.title.replace(/^[^:]+:/, "").toLowerCase(); if (toks.every(t => base.includes(t))) h.score -= 2000; }
      hits.sort((a, b) => a.score - b.score);
    }
    const facets = {};
    for (const h of hits) facets[h.namespace] = (facets[h.namespace] || 0) + 1;
    const inScope = hits.filter(h => scope.includes(h.namespace));
    const page = inScope.slice(offset, offset + limit);
    return json({ query: p.get("q"), match_expression: toks.map(t => `"${t}"`).join(" "), scoped_by_prefix: prefix,
      namespaces: scope, total: inScope.length, offset, returned: page.length, results: page, facets });
  }

  function article(p) {
    const t = (p.get("title") || "").trim();
    if (!t) return err("no title given");
    let a = D.arts[t.toLowerCase()];
    if (!a) for (const ns of ["DF2014", "Main", "Masterwork"]) { a = D.arts[(ns + ":" + t).toLowerCase()]; if (a) break; }
    if (!a) return err(`no article titled '${t}'`);
    if (a.__error) return err(a.__error);
    return json(a);
  }

  const PRI = { 116: 0, 0: 1, 1000: 2 };
  function suggest(p) {
    const q = (p.get("q") || "").trim().toLowerCase();
    if (q.length < 2) return json({ titles: [] });
    const rows = D.titles.filter(r => r.i && r.b.toLowerCase().startsWith(q))
      .sort((a, b) => ((PRI[a.ns] ?? 3) - (PRI[b.ns] ?? 3)) || (a.b.length - b.b.length)).slice(0, 8);
    return json({ titles: rows.map(r => ({ title: r.t, namespace: r.nsn })) });
  }

  function random() {
    const pool = D.titles.filter(r => r.i && DEF_IDS.includes(r.ns));
    return json({ title: pool.length ? pool[Math.floor(Math.random() * pool.length)].t : null });
  }

  const ROUTES = { "/api/info": () => json(D.info), "/api/search": search, "/api/article": article, "/api/suggest": suggest, "/api/random": random };
  const real = window.fetch ? window.fetch.bind(window) : null;
  window.fetch = async function (u, opts) {
    const url = new URL(String(u), "http://demo.local");
    const route = ROUTES[url.pathname];
    if (route) return route(url.searchParams);
    if (url.pathname.startsWith("/api/")) return json({ error: `no endpoint ${url.pathname}` }, 404);
    return real ? real(u, opts) : json({ error: "offline" }, 404);
  };
})();
