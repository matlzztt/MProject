/* GURPS Sheet Migrator — demo shell.
 *
 * This file does no conversion. It boots CPython, writes the vendored
 * json2gcs package into Pyodide's filesystem, hands run.py the two files and
 * renders whatever comes back. Every verdict on this page was decided by the
 * package, not here.
 */
(() => {
  'use strict';

  // Pinned to 0.28.0, loaded from a CDN. Self-hosting it is better on
  // principle - this is the page's only third-party runtime dependency - but it
  // costs 12.2 MB in the shipped folder and takes the zip from 1.9 MB to
  // 7.7 MB, which matters because releases are uploaded to Drive by hand.
  //
  // To self-host:  python build.py vendor-pyodide
  //                then set PYODIDE_URL = '../../vendor/pyodide/'
  //                and copy vendor/pyodide/ to src/vendor/pyodide/
  const PYODIDE_URL = 'https://cdn.jsdelivr.net/pyodide/v0.28.0/full/';

  const $ = (id) => document.getElementById(id);
  const el = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  };

  const files = { foundry: null, sheet: null, ancestor: null };
  const names = { foundry: null, sheet: null, ancestor: null };
  let py = null, merged = null, mergedName = 'merged.gcs';

  /* ------------------------------------------------------------ booting */

  function boot(msg) { $('boot-text').textContent = msg; }

  function prov(text, state) {
    $('prov-text').textContent = text;
    $('prov').className = 'prov' + (state ? ' ' + state : '');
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

  async function text(url) {
    const r = await fetch(url);
    if (!r.ok) throw new Error(`${r.status} fetching ${url}`);
    return r.text();
  }

  async function start() {
    try {
      boot('Downloading Python…');
      await loadScript(PYODIDE_URL + 'pyodide.js');

      boot('Starting Python…');
      py = await loadPyodide({ indexURL: PYODIDE_URL });

      boot('Loading the json2gcs package…');
      const manifest = JSON.parse(await text('vendor/manifest.json'));

      py.FS.mkdirTree('/vendor/json2gcs');
      const sources = await Promise.all(
        manifest.modules.map((m) => text('vendor/json2gcs/' + m))
      );
      manifest.modules.forEach((m, i) => {
        const path = '/vendor/json2gcs/' + m;
        const dir = path.slice(0, path.lastIndexOf('/'));
        py.FS.mkdirTree(dir);
        py.FS.writeFile(path, sources[i]);
      });

      py.runPython(await text('run.py'));
      const v = JSON.parse(py.runPython('versions()'));

      prov(`json2gcs ${v.json2gcs} · ${manifest.commit}`, 'ready');
      $('src-note').textContent =
        `json2gcs ${v.json2gcs} @ ${manifest.commit}, vendored ${manifest.vendored}` +
        ` · CPython ${v.python} · ${manifest.modules.length} modules, unmodified`;

      $('boot').hidden = true;
      $('run').disabled = !(files.foundry && files.sheet);
    } catch (e) {
      prov('failed to start', 'failed');
      boot('Could not start Python.');
      $('boot').querySelector('.spinner').hidden = true;
      $('boot').querySelector('.boot-note').textContent = String(e);
    }
  }

  /* ------------------------------------------------------------- inputs */

  function setFile(slot, name, content) {
    files[slot] = content;
    names[slot] = name;
    $('n-' + slot).textContent = name;
    document.querySelector(`.slot[data-slot="${slot}"]`).classList.add('filled');
    if (slot === 'sheet') {
      mergedName = name.replace(/\.(gcs|json)$/i, '') + '.merged.gcs';
    }
    $('run').disabled = !(py && files.foundry && files.sheet);
  }

  ['foundry', 'sheet', 'ancestor'].forEach((slot) => {
    const input = $('f-' + slot);
    const label = document.querySelector(`.slot[data-slot="${slot}"]`);
    input.addEventListener('change', async () => {
      const f = input.files[0];
      if (f) setFile(slot, f.name, await f.text());
      document.querySelectorAll('.sample').forEach((b) => b.classList.remove('on'));
    });
    ['dragenter', 'dragover'].forEach((ev) =>
      label.addEventListener(ev, (e) => {
        e.preventDefault();
        label.classList.add('drag');
      })
    );
    ['dragleave', 'drop'].forEach((ev) =>
      label.addEventListener(ev, () => label.classList.remove('drag'))
    );
    label.addEventListener('drop', async (e) => {
      e.preventDefault();
      const f = e.dataTransfer.files[0];
      if (f) setFile(slot, f.name, await f.text());
      document.querySelectorAll('.sample').forEach((b) => b.classList.remove('on'));
    });
  });

  const SAMPLES = {
    sturm: {
      foundry: 'vendor/samples/sturm/sturm.foundry.json',
      sheet: 'vendor/samples/sturm/sturm.gcs',
    },
    // The sheet here is `container.gcs` with two edits applied at build time,
    // standing in for edits made in GCS after the export was taken. build.py
    // records exactly which two; the repository ships no such pair.
    container: {
      foundry: 'vendor/samples/container/container-played.foundry.json',
      sheet: 'vendor/samples/container/container-edited.gcs',
      ancestor: 'vendor/samples/container/container.gcs',
    },
  };

  document.querySelectorAll('.sample').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const spec = SAMPLES[btn.dataset.sample];
      document.querySelectorAll('.sample').forEach((b) => b.classList.remove('on'));
      btn.classList.add('on');
      ['foundry', 'sheet', 'ancestor'].forEach((s) => {
        files[s] = names[s] = null;
        $('n-' + s).textContent = 'no file';
        document.querySelector(`.slot[data-slot="${s}"]`).classList.remove('filled');
      });
      for (const slot of Object.keys(spec)) {
        setFile(slot, spec[slot].split('/').pop(), await text(spec[slot]));
      }
    });
  });

  /* ------------------------------------------------------------ running */

  $('run').addEventListener('click', () => {
    $('err').hidden = true;
    $('run').disabled = true;
    $('run').textContent = 'Reconciling…';
    // let the button repaint before Python blocks the thread
    setTimeout(() => {
      try {
        py.globals.set('_f', files.foundry);
        py.globals.set('_s', files.sheet);
        py.globals.set('_a', files.ancestor);
        const out = JSON.parse(py.runPython('run(_f, _s, _a)'));
        merged = out.merged;
        render(out);
      } catch (e) {
        $('err').hidden = false;
        $('err').textContent = String(e).split('\n').slice(-6).join('\n');
        $('out').hidden = true;
      } finally {
        $('run').disabled = false;
        $('run').textContent = 'Reconcile';
      }
    }, 20);
  });

  $('download').addEventListener('click', () => {
    const blob = new Blob([merged], { type: 'application/json' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = mergedName;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  });

  /* ----------------------------------------------------------- renderer */

  function changeLine(c) {
    const n = el('span', 'ch');
    n.append(el('i', null, c.label || c.field), ' ');
    n.append(el('s', null, c.old), ' → ', el('u', null, c.new));
    if (c.blocked) n.append(' ', el('em', null, '· ' + c.blocked));
    else if (!c.applicable) n.append(' ', el('em', null, '· ' + c.fidelity));
    return n;
  }

  function rowsOf(list, opts = {}) {
    const box = el('div', 'rows');
    if (!list.length) {
      box.append(el('p', 'empty', opts.empty || 'none'));
      return box;
    }
    for (const d of list) {
      const r = el('div', 'row');
      r.append(el('span', 'nm', d.name || d.row || d.tid));
      r.append(el('span', 'sec', d.section || ''));
      const changes = d.change ? [d.change] : d.changes || [];
      if (changes.length) {
        const wrap = el('div', 'ch');
        changes.forEach((c) => wrap.append(changeLine(c)));
        r.append(wrap);
      } else if (d.moved) {
        r.append(el('div', 'ch', 'moved to a different container'));
      }
      box.append(r);
    }
    return box;
  }

  function group(title, count, why, body, cls) {
    const g = el('section', 'group' + (cls ? ' ' + cls : ''));
    const h = el('h2');
    h.append(el('b', null, String(count)), title);
    if (why) h.append(el('span', 'why', why));
    g.append(h, body);
    return g;
  }

  function render(out) {
    const s = out.summary;
    const tiles = $('tiles');
    tiles.textContent = '';
    const spec = [
      ['matched', s.matched, ''],
      ['changed', s.changed, 'ac'],
      ['added', s.added, 'ok'],
      ['missing', s.missing, s.missing ? 'warn' : ''],
      ['moved', s.moved, ''],
      ['conflicts', out.conflicts.length, out.conflicts.length ? 'warn' : ''],
    ];
    for (const [label, n, cls] of spec) {
      const t = el('div', 'tile' + (cls ? ' ' + cls : ''));
      t.append(el('b', null, String(n)), el('span', null, label));
      tiles.append(t);
    }

    const v = $('verdicts');
    v.textContent = '';

    if (out.warnings.length) {
      const w = el('div', 'warns');
      w.append(el('h2', null, 'Warnings from the parser'));
      const ul = el('ul');
      out.warnings.forEach((x) => ul.append(el('li', null, x)));
      w.append(ul);
      v.append(w);
    }

    if (!out.threeWay) {
      const n = el('div', 'warns');
      n.append(el('h2', null, 'Two-way merge'));
      const ul = el('ul');
      ul.append(el('li', null,
        'No snapshot was given, so every disagreement resolves in the export’s ' +
        'favour. "Superseded" is empty because nothing could tell — not ' +
        'because there were none.'));
      n.append(ul);
      v.append(n);
    }

    v.append(group(' conflicts', out.conflicts.length,
      'both sides changed this — reported, never written',
      rowsOf(out.conflicts, { empty: 'none — nothing was changed on both sides' }),
      'g-conflict'));

    v.append(group(' superseded', out.superseded.length,
      'the sheet has moved past the export — left alone',
      rowsOf(out.superseded, {
        empty: out.threeWay
          ? 'none — the sheet has not moved past the export'
          : 'needs a snapshot to detect',
      }),
      'g-superseded'));

    v.append(group(' rows changed', out.changed.length,
      'carried back from the export', rowsOf(out.changed)));

    v.append(group(' added in Foundry', out.added.length,
      'new rows the sheet does not have', rowsOf(out.added)));

    v.append(group(' missing from the export', out.missing.length,
      'ambiguous — deleted in play, or added in GCS after', rowsOf(out.missing)));

    if (out.plan.skipped.length) {
      v.append(group(' skipped', out.plan.skipped.length,
        'found, but not safe to write automatically',
        rowsOf(out.plan.skipped.map((x) => ({
          name: x.row, section: '', changes: [{ label: x.field, old: '', new: '', blocked: x.reason, applicable: false }],
        })))));
    }

    $('raw').textContent = out.report;
    $('out').hidden = false;
    $('download').hidden = false;
    $('out').scrollIntoView({ behavior: 'smooth', block: 'start' });
  }

  start();
})();
