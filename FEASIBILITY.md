# Can the demos be genuinely live?

Asked before committing to Tier 0, because the answer changes what `src/` has to
hold. Every number below was measured on this machine or in a browser today, not
estimated. Findings feed [BUGS.md](BUGS.md); context in
[ARCHITECTURE.md](ARCHITECTURE.md).

---

## Short answer

**Three of the five can be genuinely live, running the project's own code.
One is blocked by copyright. One is impossible in a browser and should stop
pretending otherwise.**

The reason it is possible at all is a fact I did not expect to find: **every
query layer you wrote is pure Python stdlib.**

| module | imports | runs in Pyodide? |
|---|---|---|
| `df-wiki-search/search.py` + `wikitext.py` | `re`, `sqlite3`, `schema` | yes, unmodified |
| `df-legends-interpreter/legends_query.py` | `sqlite3`, `typing` | yes, unmodified |
| `json2gcs/*` (minus `gui.py`) | stdlib only — `pyproject.toml` declares `dependencies = []` | yes, unmodified |

That means the honest version of the site is not "a browser re-creation of X".
It is **X, running.**

---

## What the host can and cannot do — measured

| | |
|---|---|
| Fronted by | Cloudflare (`Server: cloudflare`, `CF-RAY`, `/cdn-cgi/` present) |
| Served from | webroot — `https://mvltt.com/css/site.css` is `200`, so the deploy **does** strip the zip's `mvltt-site/` wrapper (resolves `S11`) |
| Live version | **v2**, byte-identical to `v2 · 2026-11-29/index.html` plus Cloudflare's injected bot script |
| **HTTP Range requests** | **not supported.** `Range: bytes=0-1023` returns `200` with the full body on three different assets; no `Accept-Ranges` header at all |
| Backend | none observable. Unknown whether Cloudflare Pages Functions / Workers are available — **ask whoever owns the deploy** |

Two consequences:

1. **The lazy-remote-SQLite trick is off the table.** `sql.js-httpvfs` and friends
   query a large remote `.db` by fetching only the pages they need over byte
   ranges. Without `Accept-Ranges` that degrades to downloading the whole file.
   Everything below therefore assumes **the whole artefact ships to the browser**.
2. **Assume static-only.** Every recommendation here works with nothing but files
   on a CDN. If Pages Functions turn out to be available, P/05 gets a real
   option; nothing else needs it.

> ### Superseded — read the note below
> This section originally recorded that v3 had never shipped and that `A2` was
> not in production. **That was true when written and is no longer true.** v3
> shipped later the same day; production now serves it byte-for-byte and the
> sticky nav is broken there. Re-measured on mvltt.com: `.nav` bounding top
> `-1502` at scrollY 1500, `body` computed `overflow-y: auto`.
> The "Live version" row in the table above is likewise out of date — it is
> v3, not v2.

---

## Browser runtime, measured today

Both tested live in the browser pane, not quoted from documentation.

| Runtime | Transfer | Boot | FTS5? |
|---|---|---|---|
| **Pyodide 0.28** + `sqlite3` package | **5.6 MB** (`pyodide.asm.wasm` 2.55 · `python_stdlib.zip` 2.27 · `asm.js` 0.22 · sqlite3 wheel 0.54) | ~8 s cold | **yes** — Python 3.13.2, SQLite 3.39.0, `MATCH` + `bm25()` confirmed |
| **`@sqlite.org/sqlite-wasm` 3.50.1** | ~1 MB | ~1 s warm | **yes** — `MATCH`, `bm25()`, `snippet()` all confirmed |
| `sql.js` 1.11 (the obvious default) | 0.27 MB | <1 s | **NO** — `Error: no such module: fts5` |

That last row matters: the library most people reach for first cannot run your
index at all. Use the official SQLite build or Pyodide.

---

## The index is far smaller than the database

`df_wiki_v2.db` is 113 MB, which sounds fatal. It is not, because
`articles_fts` is already declared `content='articles'` — an external-content
FTS5 table that does **not** duplicate the text. Measured contents:

| | |
|---|---|
| `articles.raw_text` (original wikitext, needed only to re-ingest) | **45.9 MB** |
| `articles.body_text` (rendered text, needed only to *display* an article) | **38.5 MB** |
| `articles_fts_data` — **the entire inverted index, 28,880 pages** | **11.9 MB** |
| titles, namespaces, links, categories | ~3 MB |

I built both trimmed variants and verified search still works on them:

```
source                        113.4 MB raw
wiki_trim_withbody.db          59.2 MB raw    23.3 MB gzip
wiki_trim_searchonly.db        16.2 MB raw     9.5 MB gzip
  steel        -> ['40d:Equipment', '23a:Steel', '40d:Steel']
  magma pump   -> ['v0.31:Screw pump', 'DF2012:Screw pump', 'DF2014:Screw pump']
  strange mood -> ["40d:What's the easiest way to...", '40d:Strange mood', ...]
  total rows: 28880
```

**9.5 MB over the wire buys real FTS5 search across all 28,880 pages.** Fetch
article bodies on demand, or ship 23 MB and have everything offline.

---

> ### Corrected 2026-12-01, while building P/02 — read before using the numbers above
> - **The index covers 9,128 pages, not 28,880.** 28,880 is every page in the
>   dump; `schema.INDEXABLE_PREDICATE` keeps redirects, talk, user, file and
>   template pages, empty pages and `/raw` shells out of FTS5. `build_meta`'s
>   `pages_indexed` counts rows ingested, which is where 28,880 came from (`B8`).
> - **Search-only loses every snippet.** `articles_fts` is external-content, so
>   `snippet()` reads `articles.body_text`; blank it and results are bare
>   titles. Reading an article needs the text too.
> - **Re-measured sizes** (gzipped): search-only 10.2 MB, every body 24.5 MB,
>   **text for Main/DF2014/Masterwork plus their links and categories 13.7 MB**
>   — what v7 ships. The 9.5 MB / 23.3 MB figures above were from builds that
>   also dropped other tables.
> - **Measured boot:** about 8 s cold on localhost, about 3 s warm.

## Verdict per project

### P/02 — DF Wiki Search · **feasible, and the highest-value one**

Everything needed already exists. `ingest.py` gains a `--trim` flag that emits
the search-only database; the browser loads it with Pyodide and calls
`search.py` **unmodified**; `shim.js` is deleted.

The slide's current claim — *"the real web UI with a search index built by the
project's own Python engine"* (`B4`) — stops being a lie and becomes a
description. The `Advanced FTS5` toggle (`B4a`) starts actually passing the
query to FTS5, because there is now an FTS5 to pass it to.

**Cost:** ~15 MB first open (5.6 runtime + 9.5 index), ~8 s with a progress bar,
behind an existing click-to-open card. **Effort: 1–2 days.**
Cheaper variant: sqlite-wasm + a thin JS query layer — ~10.5 MB, ~1 s, but it is
then your index rather than your engine. I would pay the 5 MB for the truth.

### P/04 — GURPS Sheet Migrator · **feasible, cheapest, and the most convincing**

`dependencies = []`. The conversion path (`foundry.py`, `fields.py`,
`reconcile.py`, `gcs.py`, `apply.py`, `jsonio.py`) is stdlib-only. Pyodide runs
it as-is. `gui.py` (tkinter) and the `subprocess` GCS-verifier path are the only
parts that cannot cross, and neither is needed.

A visitor drops a Foundry export and a base `.gcs`, watches the three-way merge
classify rows as *carry back* / *superseded* / *conflict*, and downloads a real
sheet. `samples/` already has fixtures for a no-upload default run.

No index, no database, no corpus. **5.6 MB, no legal issue. Effort: 1–2 days.**
This is the one where a hiring engineer sees your actual code do actual work.

### P/01 — DF Legends · **feasible, slightly more work**

`legends_query.py` is 63 SQL statements behind 19 stdlib-only functions — a thin
layer, which is exactly what ports well. `legends.db` is 42 MB (25.7 MB of
content; `historical_events` alone is 15.1 MB) across 33 tables and a real world:
96,081 events, 13,946 figures, 196,582 participants.

Two routes:

- **Ship a smaller real world.** The README is explicit that the database is
  reproducible from any world's exports in one command. Generate a small world,
  run the *real* parser, ship a few MB. The pipeline is genuine; only the world
  is modest — and you can say so.
- **Trim and ship this world.** Drop `historical_events.description`-style bulk,
  expect ~10–13 MB gzipped.

The existing Legends Codex UI stays; only its data source changes. `B3` resolves.
**Effort: 2–3 days**, most of it generating a good small world.

### P/03 — Rulebook search · **blocked, and not by engineering**

The engineering is fine. 13,165 vectors at 384 dims is `vectors.baai-bge-small`
= 17.9 MB, ~4.5 MB at int8. Browser vector search over that is routine.

**The corpus cannot be published.** `phase-1-extraction/out/*.chunks.jsonl` is
verbatim extracted text from *Vampire: The Masquerade* 5th Edition, and the
GURPS side is Steve Jackson Games material. Shipping chunks to a browser is
redistributing the books, whatever the UI chooses to display. There is no
client-side demo that avoids this, because the client must hold the corpus to
search it.

A second, smaller blocker: semantic search needs the query embedded with the
same model, so `bge-small-en-v1.5` (~30 MB via transformers.js) rides along.

Three honest options:

1. **Do not make it live.** Show the *method* instead: the parameter sweep that
   produced 0.2 dense / 0.8 BM25, the eval table with its 70% row visible, a
   worked retrieval trace. For an engineer reading your portfolio this is more
   persuasive than a search box, and it fixes `B6` on the way.
2. **Rebuild the pipeline over a corpus you may publish** — the D&D 5e SRD is
   CC-BY-4.0. Same code, same evaluation, legally shippable. **~1 week.**
3. Ship citations only — **not viable**; the corpus still has to be in the
   browser.

Recommendation: option 1 now, option 2 later if you want it. Either way, add the
repo links (`B7`).

### P/05 — thermo-scout · **not possible in a browser, in any honest form**

`ts.c` links `-lsensors` and reads `/sys/class/hwmon` through lm_sensors. There
is no hardware to read in a browser sandbox. A WASM build would have to invent
its sensor values — which is precisely what `apps/thermo/index.html` already
does, and precisely what `B1`/`B2` are about.

| Option | Honest? | Cost |
|---|---|---|
| **Recorded real session** — run `ts` on your own Linux box, capture with asciinema, embed the player | **Yes** — it is literally the real program on real sensors | **~2 hours**, and it ends `B1`/`B2`/`B5` |
| Real binary in a container, streamed over a websocket to xterm.js | Yes — live, reading *that server's* sensors | needs a backend, a host that allows it, and ongoing cost |
| Keep the current browser app, relabelled | Only if the copy says what it is | ~1 hour of copy |

**Recommendation: the asciinema recording.** It is cheaper than what already
exists, completely truthful, and it shows the thing the fabricated copy was
reaching for — the real tool, really running. If you keep the browser app,
it must be labelled a mock-up of an interface the README still lists as a to-do.

---

## Summary

| | Live? | Runs real code? | Payload | Effort | Blocker |
|---|---|---|---|---|---|
| P/04 GURPS Migrator | **yes** | the actual package | 5.6 MB | 1–2 d | — |
| P/02 DF Wiki Search | **yes** | `search.py` unmodified | ~15 MB | 1–2 d | — |
| P/01 DF Legends | **yes** | `legends_query.py` unmodified | ~15–20 MB | 2–3 d | world size |
| P/03 Rulebook search | **no** | — | — | ~1 wk for a legal rebuild | **copyright** |
| P/05 thermo-scout | **no** | recording only | ~1 MB | ~2 h | no sensors in a browser |

---

## What this means for Tier 0

`src/` must be able to hold more than a static page, so plan for it now rather
than retrofitting:

```
src/apps/<app>/          page + glue
vendor/pyodide/          self-hosted runtime, shared by all three apps
data/<app>/*.db          build artefacts, produced by the real projects
```

Four things follow:

- **Self-host Pyodide.** One 5.6 MB copy shared across three demos, not a CDN
  dependency on a page whose whole appeal is that it has none.
- **Databases are build outputs, not source.** `build.py` should invoke the real
  `ingest.py --trim` / `legends_parser.py`, so a demo can never drift from the
  project it claims to be. Nothing large belongs in git — this is the moment to
  get `.gitignore` right (`S9`).
- **Keep the `shim.js` seam** (`G4`). It is already the correct boundary; the
  work is swapping what sits behind it, not redesigning the UI.
- **The honest-labelling work is not optional and is not deferred.** P/03 and
  P/05 will still be mock-ups or absences after all of this. `B1`–`B5` get fixed
  in copy regardless of what gets built.

**Suggested order:** P/04 first — it is the cheapest, needs no data pipeline, and
proves the Pyodide approach end to end on something small. Then P/02, then P/01.
Decide P/03 and P/05 by picking an option above and writing it down.
