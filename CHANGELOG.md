# Changelog

Versions are built from `src/` with `python build.py`. The folder name and the
zip are build outputs; the source of truth is git.

## v9 — 2026-12-01 (local, not shipped)

P/01 runs the real engine. The Legends Codex used to invent its world in
JavaScript with a seeded random generator. It now runs df-legends-interpreter's
own `legends_query.py`, unmodified, on CPython compiled to WebAssembly, against
a real world: 13,946 figures, 96,081 events, 402 sites and 819 entities over
250 years, exported from Dwarf Fortress and parsed by that project's pipeline.

### The Codex is its own project now

As HANDOFF.md recorded ("Legends is a product"), the Codex moved to its own
repository, `C:\DFProject\legends-codex`. It's local only; publishing it is the
owner's call. That repository holds:

- **`tools/build_world.py`.** It copies `legends_query.py` byte-for-byte from
  df-legends-interpreter, pinned at `31db739`. It then keeps only the 12 tables
  that file reads, plus `_meta`, and drops the other 20, giving 36.9 MB, or
  **8.2 MB gzipped**, written deterministically.
- **`web/api.py`, the bridge.** Records, timelines, relationships, wars,
  members and event cards come from `legends_query`. The bridge adds only what
  a browsing UI needs that the query layer doesn't offer: lists with filters,
  names for event participants, site positions for the map, the events-per-year
  strip, and the ledger's checks. Every record lists the calls behind it,
  `legends_query` calls in gold and bridge SQL in grey.
- **The ledger now checks for real.** Five of the parser's invariants run live,
  in the browser, against the shipped database. All pass, across up to 196,582
  rows. The old ledger's ticks were decoration over invented data.
- **The map** plots the 402 sites at their recorded coordinates. The export
  carries no terrain, so none is drawn, and the page says so.

The portfolio gets it through **`build.py vendor-legends`**. That copies the
Codex's `web/` folder, records its commit, and replaces its empty `fonts.css`
with links to the portfolio's own Petrov files.

### Fixed

- **`B3`, properly this time.** The badge says "Real engine", and the P/01 note
  says what runs.
- **`B9` (new, S1, live on v4).** "A pure, **unit-tested** query layer":
  df-legends-interpreter has no tests at all. It now reads "a pure query layer,
  importable and testable on its own", sourced to `legends_query.py`'s own
  docstring. The repo's README makes the same overstatement. Tier 2 had sourced
  the old claim to that README and passed it, a limit now recorded in HANDOFF.
- **`S5`, in part.** The Codex no longer inlines 335 KB of base64 copies of
  fonts the site already ships. `apps/thermo`'s 537 KB inline font remains.

### Checks

- New static check **`legends-engine`**. It requires:
  - `legends_query.py` and the world to be the bytes the manifest pinned;
  - the page to load `bridge.js`;
  - no generated data in `codex.js`;
  - no base64 in its CSS.

  It was proven against a corrupted world, a reinserted random generator and an
  inlined font.
- `no-false-claims` now bans "unit-tested query layer", "generated sample
  world", and the old world's comment.
- Claims: `p1.note` re-verifies 13,946 and 96,081 by SQL against `legends.db`.
  94 source checks pass.
- Static checks: 13 on the source, 14 on the release. Layout: 11. All pass.

### Measured

- About 3.4 s to the first record from the P/01 card with Pyodide cached.
  First open downloads about 14 MB: Pyodide 5.6 MB plus the world 8.2 MB.
- Release zip: **22.25 MB**, up from 14.93 MB.
- Tested standalone and from the built v9: figures, sites, entities and events;
  filters, search and paging; the year strip; chronicle paging (25 at a time,
  through the query layer); phone width with no overflow; no console errors.

## v8 — 2026-12-01 (local, not shipped)

Tier 2: every claim on the page has a source, and the build re-checks it. Nothing
on the page looks different.

### How it works

- **49 claims are annotated.** The About stats, the project descriptors, and
  every subtitle, chip row, bullet, stat cell, eval row, method paragraph and
  demo note on P/01–P/05 carry `data-claim="id"`.
- **[content/claims.json](content/claims.json)** holds, for each claim: the
  exact text the page shows, a `source` a person can follow, and `verify`
  steps a machine can re-run. The step kinds are: a SQL count against the
  project's database, line, file and JSON-item counts, `.npy` row counts read
  from the header (no numpy), regexes over repo files, GitHub file regexes and
  tag dates through `gh`, sums, a pointer to a static check, or a `manual` note
  saying how it was checked.
- **[checks/claims.py](checks/claims.py)** reads the page and runs the steps.
  Standard library only.

### Checks

- **`claims-sourced` (static, every build).** It fails when:
  - a bullet, stat or note slot isn't annotated;
  - a digit in the About or project sections sits outside any claim;
  - a claim's text no longer matches `claims.json` (the error shows the new
    text);
  - the number a counting step must produce doesn't appear in the text;
  - an entry has no source or no steps;
  - `claims.json` has an entry that's no longer on the page.
- **`build.py verify-claims`** re-runs every step: 91 machine checks against
  df-wiki-search, df-legends-interpreter, dm-project, got-project,
  gurps-sheet-migrator and, through GitHub, thermo-scout. A mismatch **stops
  the build**. A repo that isn't on this machine is reported as *unavailable*,
  never as passed. There are 7 recorded notes, such as the copyright decision
  for P/03. Takes about 26 s, mostly GitHub API calls.
- **Proven:** each of these made a check fail —
  - an edited number;
  - a new unannotated bullet;
  - a loose number on a slide;
  - an app list back in `site.js`;
  - a card missing its badge;
  - **B8 replayed** ("28,880 searchable", recorded with the count it came
    from), which fails with *expected 28880, source says 9128*.

### Fixed

- **`S6`**: the content was unauditable prose. It's now annotated and verified.
- **`S7`**: the app card is the only registry. Its `href` names `apps/<key>/`,
  and `data-app-title`, `data-badge` and `data-real` carry what `site.js`
  shows. `site.js` builds its list from the page. `app-registry` now compares
  cards with folders on disk, and fails if `site.js` grows its own list again.
- `demos-labelled` no longer assumes `class` is the first attribute.

### Re-checked while sourcing

Every number on the site matched its source. Recounted from data, not read
from docs:
- 9,107 V5 chunks across 21 book files, and 828 stat blocks;
- 13,165 vectors (`.npz` header);
- 8,424 GURPS chunks and embeddings, across 25 book files;
- 9,128 and 28,880 wiki pages;
- the 64,013,168-byte dump;
- three MCP tools;
- thermo-scout's v1.0.0 tag, dated 2024-07-19.

"CI in GitHub Actions" for P/04 holds: `.github/workflows/test.yml` exists, and
GitHub shows a successful run.

## v7 — 2026-12-01 (local, not shipped)

P/02 runs the real engine. The wiki demo used to be a JavaScript stand-in over a
49-page sample. It now runs df-wiki-search's own `search.py`, unmodified, in
CPython compiled to WebAssembly, against the project's own FTS5 index: all
9,128 searchable pages.

### Added

- **`build.py vendor-wiki`** copies `search.py` and `schema.py` byte-for-byte
  from the df-wiki-search checkout (`DF_WIKI_REPO`, pinned at `5220db2`). It
  then builds a trimmed copy of `df_wiki_v2.db`: `raw_text` is dropped, and
  `body_text`, links and categories are kept only for Main, DF2014 and
  Masterwork, the namespaces `search.py` searches by default. The FTS5 index
  itself is untouched, so what MATCH finds and how bm25() ranks it are
  identical to the source. It writes `vendor/wiki.db.gz` (13.7 MB, gzip with
  `mtime=0` so rebuilds are byte-identical) and a manifest with the commit,
  the source's sha256 and the index's sha256.
- **`apps/wiki/bridge.js`** replaces `shim.js` and boots Pyodide 0.28 from the
  same CDN as P/04. It streams the index with a progress bar, checks its
  sha256 against the manifest, inflates it with `DecompressionStream`, and
  routes the UI's `/api/*` calls to Python. It accepts an index the host has
  already decompressed.
- **`apps/wiki/api.py`** is the bridge. Search and article reading are
  `search.search()` and `search.read_article()`. It adds only what the UI needs
  that the library doesn't expose: per-namespace hit counts, the version
  timeline, categories, links and backlinks, title suggestions, a random page
  and the strata layout. All of it is plain SQL over the same database.
- Older-version results and articles say their text isn't bundled, and link to
  the page on dwarffortresswiki.org.
- A credit line: wiki text from the Dwarf Fortress Wiki under GFDL & MIT (the
  wiki's own footer wording, checked on the live site), and df-wiki-search
  under GPL-3.0.

### Fixed

- **`B4`, `B4a`, properly this time.** v4 fixed them by relabelling. Now the
  "Advanced FTS5" toggle is true: `NEAR(magma pump, 3)` returns 25 hits and
  `base_title:magma` 14, and FTS5 syntax errors come back verbatim from
  `search.py`. The P/02 note and the app badge ("Real engine") say what runs.
- **`B8` (new, S1, live on v4).** The About slide said "**28,880** Wiki pages
  searchable". The index holds **9,128**: 28,880 is every page in the dump,
  including 5,535 redirects and the talk, file and template pages that
  `schema.py` keeps out of FTS5 by design. It now reads 9,128. The P/02
  headline, "28,880 pages from a 64 MB dump", is true and stays.

### Checks

- New static check **`wiki-engine`**: the vendored modules and index must be on
  disk, the index must match the manifest's sha256, the page must load
  `bridge.js`, and `shim.js`/`data.js` must stay gone. It was proven against a
  corrupted index and a restored `shim.js`.
- `no-false-claims`: "Advanced FTS5" is no longer banned, since it's true now.
  Banned instead: the stand-in label "Drop boolean words", "JavaScript
  stand-in", and the false 28,880 stat. Static checks: 11 on the source, 12 on
  the release. Layout: 11. All pass.

### Measured

- Boot is about 8 s cold on localhost and about 3 s warm. Pyodide comes from
  the CDN.
- Release zip: **14.93 MB**, up from 1.97 MB. Shipping the index inside the zip
  was the owner's call on 2026-12-01, over an external CDN.
- Tested from the P/02 card on the built v7, and at phone width with no
  sideways overflow.

## v6 — 2026-12-01 (local, not shipped)

Tier 1: the tab rail has one source of truth, and `measure()` has one way in.
Nothing visible changes. A section clicked from the rail lands in the same
place as in v5 (110.1 px for section 5 at 1280 px), and the rail is the same
55 px.

### Fixed

- **`S2`** — the rail heights live only in `:root` as `--tab-slim` (7px),
  `--tab-last` (34px) and `--tab-peek` (30px, hover). `site.js` reads the first
  two at `measure()` time instead of hard-coding `SL()=7`/`LT()=34`. Changing a
  variable now moves the rail and the scroll targets together. That was proven
  by setting `--tab-last` to 46px in a throwaway copy, and the layout checks
  still passed.
- **`S2a`** — resolved by decision. Hover expands the rail into a menu so the
  labels can be read, and that state is transient. Scroll targets keep using
  the resting rail on purpose: if JS read the hover heights, tabs would switch
  on and off as the pointer crossed the rail. The CSS comment says so.
- **`S2b`** — `railH()` deleted rather than adopted. It measured the rail live,
  which during a height transition or a hover returns the wrong number. That is
  the read-then-write-back pattern behind `A2`/`S3`.
- **`S2c`** — removed the `@media (max-width:700px)` tab rules. Stack mode is
  desktop-only, so they could never apply.
- **`A3`** — `resize`, `load`, the 2.6 s timer and the `ResizeObserver` now
  call `schedule()`, which runs at most one `measure()` per animation frame.
  The observer skips the body size `measure()` itself left behind, so
  measuring cannot trigger itself. The first `measure()` on load still runs
  synchronously, so there is no unlaid-out first frame.

### Checks

- `rail-geometry` (static) was rewritten. It used to compare JS constants with
  CSS pixels. Now it requires the three variables, requires the rail rules to
  use them, requires `site.js` to read them, and fails if `SL`/`LT` come back
  as literals. It was proven against a literal height in the CSS and against
  JS that stops reading the variable.
- **New layout check `rail-target`**: it clicks tab 5 and requires the section
  to land flush under the resting rail. It was proven against a copy with
  `.tab.on.last{height:46px}` hard-coded, where the section landed 13px under
  the rail. It waits for the rail's CSS transitions to finish rather than for
  a fixed time, because throttled frames otherwise read the rail mid-animation.
- **New layout check `measure-settles`**: with the page idle, no section may
  have its style rewritten for 1 s. It guards against a `measure()` ↔
  `ResizeObserver` loop. The v5 code did not loop in practice either, so this
  is a guard, not a reproduction.
- Layout checks: 11, all passing. Static: 10, all passing.

## v5 — 2026-12-01 (built, not shipped)

The page can now be found and shared.

> Shipping is manual and happens outside this repository: a correctly-named
> folder goes into the project's Google Drive folder. `build.py` produces that
> folder; it cannot deliver it, and nothing here touches the live site.

### Fixed

- **`A7`** — the page has exactly one `<h1>`: "Matheus Vilaverde Lazzarotto,
  software developer", visually hidden on the cover (new `.sr-only` utility).
  The visible name is three draggable `.obj` words that `site.js` finds as
  direct children of `.play`, so they cannot be wrapped in a heading; they are
  now `aria-hidden` so a screen reader hears the name once.
- **`A8`** — `<title>` is no longer the single word `mvltt`. Added a meta
  description (taken from the About lede, so it makes no new claim), a
  canonical URL, Open Graph tags and `twitter:card`. `img/og.jpg` is a 1200×630
  share card (50 KB) rendered by `tools/og_card.py`. That script needs Pillow,
  so it sits outside the stdlib-only build: rerun it and commit the JPEG when
  the name, role line or portrait changes. It sets text in Segoe UI rather than
  Petrov, which is a trial licence (`A10`).

### Build

- `build.py check` and `build.py` now pass through the "now passes — close it"
  notice from `checks/static.py`. Before, the summary line swallowed it, so a
  known-open finding that got fixed went unreported unless the script was run
  directly.
- `checks/known.json` is empty: all 10 static checks pass on source, 11 on the
  release. The 9 layout checks pass.

## v4 — 2026-11-30 (live)

First build from the new spine. **Live as of 2026-12-01**: mvltt.com carries
this build's stamp, and its `css/site.css` is byte-identical to this folder's.
`A2` is fixed in production (`.nav` top `0` at scrollY 1500).

> Before v4, production served v3, so `A2` was live: the nav did not stick
> at all, and the stack geometry degraded after any resize while scrolled.
> Measured there: `.nav` bounding top `-1502` at scrollY 1500, `body`
> computed `overflow-y: auto`.

### The foundation

- **`src/` is now the site.** One copy, edited in place. Versions are commits,
  not directory trees. v1–v3 stay on disk for reference and can be dropped once
  this build is live (`S1`).
- **`build.py`** — stdlib only, no dependencies, matching the rest of the
  project. Copies `src/` → `dist/v{N} · {date}{(label)}/`, stamps the build,
  writes `mvltt-site.zip` with the same `mvltt-site/` root the pipeline already
  expects, then **verifies the zip is byte-identical to the folder beside it**
  and fails the build if it is not (`G6` is now enforced rather than observed).
- **Every page carries `<meta name="build">`.** You can now look at mvltt.com
  and know which version is live, which you could not before (`S10`, `S14`).
- `.gitignore` for `dist/`, `vendor/` and databases (`S9`, partly).

### Fixed

- **`A1`** — the portrait's white background no longer paints over the ghost
  wordmark and the logo. `mix-blend-mode:multiply` moved from the `<img>`, which
  sits inside the stacking context `.obj` creates, to `.o-portrait`, which does
  not. The lasting fix is still to re-export both portraits with an alpha
  channel; multiply cannot work at all on the dark slides.
- **`A2`** — `body{overflow-x:hidden}` removed, so `html{overflow-x:clip}` no
  longer turns `<body>` into the scroll container. The sticky nav pins again and
  the stacked-slides mechanic runs. `navh()` is now derived from the nav's own
  height and sticky offset instead of being measured mid-scroll, which is what
  turned one CSS line into eleven sections with `top:-1442px` (`S3`).
- **`B5`** — the app view's badge was a hard-coded green "Live" for every app,
  next to the words "live hardware temperatures". Each app now states what it
  is: *Sample world*, *Demo corpus*, *Mock-up*, *Real package*. Green is
  reserved for the last of those.

### Added — P/04 runs for real

`apps/gurps/` runs **the actual `json2gcs` package**, unmodified, on CPython
compiled to WebAssembly. Not a reimplementation: the 14 vendored modules are
byte copies of `matlzztt/gurps-sheet-migrator@bf6494a`, and the page reports
that commit in its own footer.

- `build.py vendor-gurps` copies the package out of its own repository and
  pins the commit, so the demo cannot drift from the project it claims to be.
  `gui.py` and `__main__.py` are skipped — tkinter and multiprocessing do not
  exist in Pyodide, and the conversion path needs neither.
- `run.py` is a bridge, not an implementation. It arranges inputs and
  serialises results; every verdict on the page is decided by the package. The
  text report is `report.render()` verbatim.
- Two samples. **Sturm** is two-way and says so, including that "superseded" is
  empty because nothing could tell rather than because there were none.
  **Container** is three-way and shows a real conflict (`Arrow.quantity`: sheet
  12, export 4, both from 10) and a real superseded row (`Backpack.quantity`,
  which a two-way merge would silently revert to 1).
  The repository ships no sheet-edited-after-export pair, so `build.py`
  constructs one with two recorded edits, and the page labels it as constructed.
- Files never leave the tab. Drag your own, or download the merged `.gcs`.

### The Pyodide runtime loads from a CDN — a decision, not an oversight

Self-hosting was built and tested first, and then deliberately reverted.

| | self-hosted | CDN (chosen) |
|---|---|---|
| release zip | 7.66 MB | **1.92 MB** |
| release folder | 15.56 MB | **3.32 MB** |
| third-party runtime dependency | none | jsdelivr |
| runtime over the wire | ~5.1 MB from mvltt.com | ~5.1 MB from jsdelivr |

Releases are uploaded to Drive by hand, so a 4x larger artefact is a real cost
every single release, paid against a dependency risk that is reversible in one
line. Verified after the revert, with cache bypassed: the runtime comes from
`cdn.jsdelivr.net`, `/vendor/pyodide/` returns 404, and the demo still produces
1 conflict and 1 superseded row.

`python build.py vendor-pyodide` still downloads the pinned 0.28.0, now into
`vendor/` at the repo root — outside `src/`, so it is never in a release until
someone chooses to put it there. The two steps to switch are written at the top
of `src/apps/gurps/app.js`.

`.gitignore`'s rule is `/vendor/` **with a leading slash**: a bare `vendor/`
also matches `src/apps/gurps/vendor/`, which holds the vendored json2gcs
package and must be tracked. Without it a fresh clone builds a demo with no
package in it. The release is checked for this — 14 json2gcs modules present,
zero Pyodide files.

Still external either way: JetBrains Mono from Google Fonts, in both the site
shell and this app.

### The copy now matches the code

Every remaining top-severity finding was the site saying something untrue.
All of them are fixed; **zero open S1s**.

- **P/05 thermo-scout** (`B1`, `B2`) — "v0.4 adds a full-screen dashboard with
  live graphs" became "released at v1.0.0 in 2024; a full-screen TUI and live
  graphs are still on its to-do list". The browser piece is labelled **an
  interface mock-up, not the program**, and says plainly that nothing reads
  hardware because a browser cannot. Inside the app, `v0.4` and "live hardware
  temperatures" are gone, `DEMO DATA` reads `NOT REAL SENSORS`, and the source
  comment no longer claims a port from a `ui.c` that does not exist.
- **P/01 Legends** (`B3`) — "the real Legends Codex front end" became "a front
  end I built over this database", with the Codex named as separate work that
  does not live in that repository yet. Legends is a product; it should get its
  own repo.
- **P/02 wiki** (`B4`, `B4a`) — the note now says the repository has no browser
  front end, that the demo searches a **49-page sample** rather than the 28,880
  on the slide above it, and that ranking is a JavaScript stand-in for the FTS5
  query layer. The "Advanced FTS5" switch, which could not pass anything to an
  FTS5 that is not there, is now "Drop boolean words" and says so.
- **P/03 rulebook search** (`B6`, `B7`) — the diagram claimed RRF fused BM25
  with vectors and gave GURPS an errata layer it has not got. It now shows the
  **0.8 / 0.2 blend**, with the caption separating that from RRF-across-
  rephrasings. Both repositories are linked. And the slide shows the real
  held-out eval table, including the row that is not flattering:

  | V5 · dm-project | hit@1 | hit@3 |
  |---|---|---|
  | Look up a term by name | 100% | 100% |
  | Define a term only a supplement covers | 100% | 100% |
  | Define a core-rulebook term | 70% | 100% |
  | **A question in your own words** | **0%** | **11%** |

  Plus why the weights are 0.8/0.2 (hit@5 falls to 0.31 at pure dense; a stat
  table states each fact once and embeds badly) and why there is no live demo
  (the corpora are the books). Decided: P/03 shows the method, P/05 stays a
  mock-up, thermo is a mock-up and Legends is a product.

### Also fixed

- **`S18`** — removing `body{overflow-x:hidden}` for `A2` left an 11px
  horizontal overflow on mobile that v3 did not have. `body{overflow-x:clip}`
  contains it **without** making body a scroll container, so the sticky nav
  still works. `clip` and `hidden` are not interchangeable; that distinction is
  the whole of `A2`.

### A floor of checks (`S8`)

`A2` shipped because nothing in the project could notice it. Now something can.

**`checks/static.py`** — stdlib only, run by `build.py` before and after it
writes. A new failure stops the build and nothing is written.

| check | exists because |
|---|---|
| `no-false-claims` | eight strings from the `B` series must not come back |
| `body-overflow` | `overflow-x:hidden` on body is `A2`; `clip` is not (`S18`) |
| `rail-geometry` | `SL()`/`LT()` in JS must match `.tab.on` heights in CSS (`S2`) |
| `app-registry` | the app list is written in three places and they must agree (`S7`) |
| `vendor-complete` | a gitignore rule once hid the whole json2gcs package |
| `demos-labelled` | every app card must carry a note saying what it is |
| `one-h1`, `meta-description`, `og-image` | `A7`, `A8` — known-open, reported each run |
| `repo-links` | every repository the site points at must resolve |
| `build-stamped` | releases only; `S10` |

**`checks/layout.html`** — nine assertions that only hold once the page has laid
out and been scrolled, driven in an iframe at desktop and mobile widths. No
dependencies: `python build.py serve`, then open the page. It covers
`nav-sticks`, `body-not-scroller`, `measure-is-stable`, `portrait-blend`,
horizontal overflow at both widths, and that the stack actually engages with
believable offsets.

**They were tested against the bug.** Reintroducing `body{overflow-x:hidden}`
makes the build exit 1 and write nothing, and makes `nav-sticks` report
`-1502px` — the number production shows today. Worth recording: the *first*
draft of `nav-sticks` **passed** on that bug, because `win.scrollTo` does
nothing when body is the scroll container, so the nav looked pinned simply
because the page had not moved. A `page-scrolls` precondition now proves the
page moved before anything about scrolling is measured. An untested check is a
decoration.

`known.json` holds the failures that are open findings rather than regressions.
If one starts passing, the runner says so and names the `BUGS.md` id to close.

### Known, not yet done

- `A7` (no `<h1>`) and `A8` (no description, OG tags or canonical) are recorded
  in `checks/known.json` and reported on every build. *(Fixed in v5.)*
- Tier 1 (the duplicated rail constants) and Tier 2 (content as data) are not
  started. 23 findings remain open; see [BUGS.md](BUGS.md).
- P/01, P/02 and P/05 are described accurately now, but Legends and the wiki UI
  are still pieces of work that live only here rather than in their own repos.

## v3 — 2026-11-30

Mobile work, `<!doctype>`/`<head>`/`<body>` added, stack mode made desktop-only.
**Introduced `A2`**, which stayed live until v4 replaced it.

## v2 — 2026-11-29

Thermo app: JetBrains Mono inlined (20 KB → 736 KB), braille glyph alignment
fixed.

## v1 — 2026-11-29

First recorded version.
