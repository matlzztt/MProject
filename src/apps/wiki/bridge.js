/* DF Wiki Search — runs the project's own engine in the browser.
 *
 * Boots CPython (Pyodide), writes df-wiki-search's search.py and schema.py
 * into its filesystem unmodified, downloads the project's FTS5 index, and
 * answers the web UI's /api/* requests through api.py. Nothing here ranks,
 * parses or filters: every answer comes from search.py and SQLite.
 *
 * Replaces shim.js, which reimplemented ranking in JavaScript over a 49-page
 * sample (B4, B4a).
 */
(() => {
  'use strict';

  // Same pinned runtime and CDN as the P/04 demo; see the note in
  // apps/gurps/app.js for why it is not self-hosted (S17).
  const PYODIDE_URL = 'https://cdn.jsdelivr.net/pyodide/v0.28.0/full/';

  const $ = (s) => document.querySelector(s);
  const MB = (n) => (n / 1e6).toFixed(1);
  let manifestText = null;

  function status(stage, detail, frac) {
    const v = $('#vintage');
    if (v) v.textContent = stage + (detail ? ' · ' + detail : '');
    const r = $('#results');
    if (!r || r.dataset.ready) return;
    r.innerHTML =
      `<div class="boot"><p class="loading">${stage}</p>` +
      (detail ? `<p class="boot-detail">${detail}</p>` : '') +
      (frac != null ? `<div class="boot-bar"><i style="width:${Math.round(frac * 100)}%"></i></div>` : '') +
      `<p class="boot-why">Python, the project's search.py and its full-text index all run in this tab. ` +
      `First open downloads about 19 MB; nothing is sent anywhere.</p></div>`;
  }

  function loadScript(src) {
    return new Promise((res, rej) => {
      const s = document.createElement('script');
      s.src = src;
      s.onload = res;
      s.onerror = () => rej(new Error('could not load ' + src));
      document.head.appendChild(s);
    });
  }

  async function get(url) {
    const r = await fetch(url);
    if (!r.ok) throw new Error(`${r.status} fetching ${url}`);
    return r;
  }

  /* The index ships gzipped. Read it with progress, check it against the
   * manifest, and inflate it here, so the transfer is 13.7 MB whatever the
   * host does about compression. */
  async function fetchIndex(man) {
    const want = man.index.bytes_gzip;
    const r = await get('vendor/' + man.index.file);
    const reader = r.body.getReader();
    const parts = [];
    let got = 0;
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      parts.push(value);
      got += value.length;
      status('Downloading the index…', `${MB(got)} / ${MB(want)} MB`, Math.min(1, got / want));
    }
    const blob = new Blob(parts);
    const bytes = new Uint8Array(await blob.arrayBuffer());

    // A host that sends Content-Encoding: gzip has already inflated it for us.
    const gzipped = bytes[0] === 0x1f && bytes[1] === 0x8b;
    if (gzipped) {
      const hash = Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', bytes)))
        .map((b) => b.toString(16).padStart(2, '0')).join('');
      if (hash !== man.index.sha256_gzip)
        throw new Error('the downloaded index does not match the manifest (sha256 ' + hash.slice(0, 12) + '…)');
      status('Unpacking the index…', `${MB(man.index.bytes_raw)} MB`);
      const out = new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip')));
      return new Uint8Array(await out.arrayBuffer());
    }
    return bytes;
  }

  async function start() {
    status('Downloading Python…', 'Pyodide 0.28 from jsDelivr');
    await loadScript(PYODIDE_URL + 'pyodide.js');
    const pyP = loadPyodide({ indexURL: PYODIDE_URL });

    manifestText = await (await get('vendor/manifest.json')).text();
    const man = JSON.parse(manifestText);
    const [db, py] = await Promise.all([fetchIndex(man), pyP]);

    status('Starting SQLite…', 'FTS5, from the Pyodide sqlite3 package');
    await py.loadPackage('sqlite3');

    status('Loading search.py…', `df-wiki-search ${man.version} @ ${man.commit}`);
    py.FS.mkdirTree('/vendor/df_wiki_search');
    py.FS.mkdirTree('/data');
    const mods = await Promise.all(
      man.modules.map(async (m) => [m, await (await get('vendor/df_wiki_search/' + m)).text()]));
    for (const [m, src] of mods) py.FS.writeFile('/vendor/df_wiki_search/' + m, src);
    py.FS.writeFile('/data/wiki.db', db);

    status('Opening the index…', `${man.index.indexed.toLocaleString('en-US')} pages`);
    py.runPython(await (await get('api.py')).text());
    return py.globals.get('handle');
  }

  const ready = start();
  ready.catch((e) => {
    status('Could not start the search engine.', String(e && e.message || e));
  });

  const json = (body, status) =>
    new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });

  const realFetch = window.fetch.bind(window);
  window.fetch = async function (u, opts) {
    const url = new URL(String(u), 'http://demo.local');
    if (url.origin !== 'http://demo.local' || !url.pathname.startsWith('/api/')) return realFetch(u, opts);
    let handle;
    try { handle = await ready; } catch (e) { return json({ error: String(e && e.message || e) }, 503); }
    const params = JSON.stringify(Object.fromEntries(url.searchParams));
    let out;
    try {
      out = JSON.parse(handle(url.pathname, params, manifestText));
    } catch (e) {
      // An unexpected Python exception: show it rather than hide it (L5).
      out = { status: 500, body: { error: String(e && e.message || e).trim().split('\n').pop() } };
    }
    const r = $('#results');
    if (r) r.dataset.ready = '1';
    return json(out.body, out.status);
  };
})();
