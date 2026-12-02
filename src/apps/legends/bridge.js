/* Legends Codex — boots the real engine in the browser.
 *
 * Loads CPython (Pyodide) and its sqlite3 package, writes df-legends-interpreter's
 * legends_query.py into its filesystem unmodified, downloads the world database,
 * checks it against the manifest and hands every request to api.py. Nothing in
 * JavaScript queries the world: it only draws what Python returns.
 */
(() => {
  'use strict';
  const PYODIDE_URL = 'https://cdn.jsdelivr.net/pyodide/v0.28.0/full/';
  const $ = (id) => document.getElementById(id);
  const MB = (n) => (n / 1e6).toFixed(1);

  function status(text, detail, frac) {
    const b = $('boot');
    if (!b) return;
    b.querySelector('.loading').textContent = text;
    $('boot-detail').textContent = detail || '';
    if (frac != null) $('boot-bar').style.width = Math.round(frac * 100) + '%';
  }

  function loadScript(src) {
    return new Promise((res, rej) => {
      const s = document.createElement('script');
      s.src = src; s.onload = res;
      s.onerror = () => rej(new Error('could not load ' + src));
      document.head.appendChild(s);
    });
  }

  async function get(url) {
    const r = await fetch(url);
    if (!r.ok) throw new Error(`${r.status} fetching ${url}`);
    return r;
  }

  async function sha256(bytes) {
    const d = await crypto.subtle.digest('SHA-256', bytes);
    return Array.from(new Uint8Array(d)).map((b) => b.toString(16).padStart(2, '0')).join('');
  }

  async function fetchWorld(w) {
    const r = await get('vendor/' + w.file);
    const reader = r.body.getReader();
    const parts = [];
    let got = 0;
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      parts.push(value); got += value.length;
      status('Downloading the world…', `${MB(got)} / ${MB(w.bytes_gzip)} MB`, Math.min(1, got / w.bytes_gzip));
    }
    const bytes = new Uint8Array(await new Blob(parts).arrayBuffer());
    if (bytes[0] !== 0x1f || bytes[1] !== 0x8b) return bytes;   // host already inflated it
    if ((await sha256(bytes)) !== w.sha256_gzip)
      throw new Error('the downloaded world does not match the manifest');
    status('Unpacking the world…', `${MB(w.bytes_raw)} MB`);
    const out = new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip')));
    return new Uint8Array(await out.arrayBuffer());
  }

  async function start() {
    status('Downloading Python…', 'Pyodide 0.28 from jsDelivr', 0);
    await loadScript(PYODIDE_URL + 'pyodide.js');
    const pyP = loadPyodide({ indexURL: PYODIDE_URL });
    const man = await (await get('vendor/manifest.json')).json();
    const [db, py] = await Promise.all([fetchWorld(man.world), pyP]);

    status('Starting SQLite…', 'from the Pyodide sqlite3 package');
    await py.loadPackage('sqlite3');

    status('Loading legends_query.py…', `df-legends-interpreter @ ${man.query_layer.commit}`);
    const src = await (await get('vendor/legends_query.py')).text();
    py.FS.mkdirTree('/vendor'); py.FS.mkdirTree('/data');
    py.FS.writeFile('/vendor/legends_query.py', src);
    py.FS.writeFile('/data/world.db', db);
    py.runPython(await (await get('api.py')).text());
    const handle = py.globals.get('handle');
    return { man, handle };
  }

  const ready = start();
  window.codex = {
    ready: ready.then((x) => x.man),
    async call(route, args = {}) {
      const { handle } = await ready;
      let out;
      try { out = JSON.parse(handle(route, JSON.stringify(args))); }
      catch (e) { out = { ok: false, error: String(e && e.message || e).trim().split('\n').pop(), calls: [] }; }
      if (!out.ok) { const err = new Error(out.error); err.calls = out.calls; throw err; }
      return out;
    },
  };
  ready.catch((e) => {
    const b = $('boot');
    if (b) b.classList.add('failed');
    status('Could not start the engine.', String(e && e.message || e));
  });
})();
