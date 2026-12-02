# mvltt.com — bug ledger

Running list of everything found. One row per finding, stable ID, never
renumbered. Detail for the `A` and `B` series is in [AUDIT.md](AUDIT.md);
detail for the `S` series is in [ARCHITECTURE.md](ARCHITECTURE.md).

**Baseline:** `v3 · 2026-11-30 (mobile)`, audited 2026-11-30.
**Status values:** `open` · `in progress` · `fixed in vN` · `wontfix` · `verify`

**Severity:**

| | |
|---|---|
| **S1** | Shipped and wrong. A visitor sees it break, or reads something untrue. |
| **S2** | Real defect with a workaround, or a structural risk that will cause S1s. |
| **S3** | Minor correctness, polish, or housekeeping. |
| **S4** | Note. Not a defect; recorded so it is not rediscovered. |

Counts: **44 findings** — 16 fixed in v4 (live), 2 fixed in v5 (`A7`, `A8`),
5 fixed in v6 (`A3`, `S2`, `S2a`, `S2b`, `S2c`), 1 fixed in v7 (`B8`), 2 fixed in
v8 (`S6`, `S7`), 1 fixed in v9 (`B9`; v5–v9 not shipped), 1 closed (`S11`),
2 fixed in `src/` and live on matlzztt.github.io (`A4`, `A5`), 1 accepted (`S17`),
1 note (`S15`), **12 open** (`S5` partly fixed).
**No open S1 remains in `src/`.** Two are live on mvltt.com (v4) until a newer
version ships: `B8` and `B9`, both found 2026-12-01.

`checks/known.json` is empty: every static check passes.

**Live-site status (measured 2026-12-01):** mvltt.com serves **v4**. The page
carries `<meta name="build" content="v4 · 2026-11-30 · 739c10b+dirty">`, and
`css/site.css` from production is byte-identical to `dist/v4 · 2026-11-30/`
(sha256 `9f413d62…`). **`A2` is fixed in production**: measured there at scrollY
1500, `.nav` bounding top is `0` and `body` computes `overflow-y: visible`.

When v4 reached the origin is not known; only that it is what is served now.

**`v5` is built in `dist/` and fixes `A7` and `A8`. It has not been shipped, and
nothing in this repository can ship it** — deployment happens only by placing a
correctly-named folder in the project's Google Drive folder, which is outside
this machine. See [CHANGELOG.md](CHANGELOG.md).

---

## A — Rendering and behaviour

| ID | Sev | Area | Finding | Evidence | Status |
|---|---|---|---|---|---|
| A1 | S1 | cover, about | Portrait's white background paints a hard rectangle over the ghost wordmark and the logo. `mix-blend-mode:multiply` on the `<img>` is nullified by the stacking context its `.obj` parent creates (`will-change:transform` + inline `transform`). | `css/site.css:157`, `css/site.css:97`, `js/site.js:57`; portraits are VP8 with no alpha. Fix verified live by moving the blend to `.obj`. | **fixed in v4** |
| A2 | S1 | nav, stack | **v3 regression, live until v4.** `html{overflow-x:clip}` added in v3 meets `body{overflow-x:hidden}` from v1 → body becomes the scroll container → sticky nav never pins → `navh()` returns a negative mid-scroll → `measure()` writes `top:-1442px` on all 11 sections → the stacked-slides mechanic never runs at all. Production served v3 with this bug until v4 shipped. | `css/site.css:285` + `:38`; `js/site.js:125,137`. Measured at scrollY 1500: v2 nav top `-2`, v3 nav top `-1501`. Live CSS now *has* `overflow-x:clip`; production nav top `-1502`. | **fixed in v4** — live; production nav top `0` at scrollY 1500 (2026-12-01) |
| A3 | S2 | stack | `ResizeObserver` on `<body>` calls `measure()`, and `measure()` mutates layout → feedback loop. Five separate entry points call it (inline, `load`, `resize`, observer, `setTimeout(…,2600)`). | `js/site.js:159–166` | **fixed in v6** — the five triggers now call `schedule()`, one `requestAnimationFrame`-coalesced `measure()` per frame; the `ResizeObserver` ignores the body size `measure()` itself left. Guarded by the `measure-settles` layout check |
| A4 | S2 | router | Apps open with `history.replaceState`, so the Back button leaves the site instead of closing the app. On mobile this loses the visitor. Section links `preventDefault()` without updating the URL, so `#work`, `#p3`, `#contact` are not linkable. | `js/site.js:35,164` | **fixed in `src/`** (2026-12-02; live on matlzztt.github.io, ships to mvltt.com with the next numbered build) — an app opened from its card pushes its own history entry, so Back closes it; ✕ and Escape step back over it. Section links and rail tabs write the section into the URL with `replaceState`, and a link like `/#contact` lands under the nav. Layout checks `section-link-url`, `app-is-history-entry`, `back-closes-app`, `deep-link-lands` |
| A5 | S2 | a11y | `role="dialog" aria-modal="true"` with no focus trap and no `inert` on the page behind. Tab walks out of the covered dialog. | `index.html` `.appview`; `js/site.js:20–26` | **fixed in `src/`** (2026-12-02, as `A4`) — everything behind an open app is `inert`; closing removes the app's frame at once (an app still loading could call `focus()` and strand focus on `<body>`) and returns focus to the card that opened it. Layout checks `app-modal`, `app-close-restores` |
| A6 | S3 | dead code | `decode()` base64-decodes an element that does not exist. Nothing calls it. | `js/site.js:16` | open |
| A7 | S2 | a11y, SEO | No `<h1>` on the page. Project names are `<h3>` in the index and `<h2>` on their own slides, so the outline runs backwards. | `document.querySelectorAll('h1').length === 0` | **fixed in v5, not yet shipped** — a visually hidden `<h1>` on the cover names the page; the three draggable name words are `aria-hidden`, since they must stay direct children of `.play` |
| A8 | S2 | SEO, sharing | No meta description, no Open Graph tags, no canonical. `<title>` is the single word `mvltt`. Previews as a bare URL when sent to anyone. | `index.html` `<head>` | **fixed in v5, not yet shipped** — real `<title>`, description (the About lede), canonical, Open Graph and `twitter:card`; `img/og.jpg` is a 1200×630 card rendered by `tools/og_card.py` |
| A9 | S2 | perf | All 12 images eager, none with `width`/`height` or `srcset`, served at ~2.6× displayed width. All 8 Petrov weights fetched on first paint, every one `font-display:block`. 2.4 s intro replays on every visit. | network log; `css/site.css:1–8` | open |
| A9a | S3 | perf | `font-weight:500` is used but never declared in any `@font-face` → synthesised or snapped to 400. | `.sl-top b`, `.tab b`, `.cols h4` | open |
| A9b | S3 | perf | `index.html` preconnects `fonts.googleapis.com` but not `fonts.gstatic.com`, where the bytes actually come from. | `index.html` `<head>` | open |
| A10 | S2 | legal | Display face is `PetrovSans-**Trial**`. Trial licences generally do not cover a public production domain. | all 10 files in `fonts/` | open |

## B — Claims that are not true

| ID | Sev | Area | Finding | Evidence | Status |
|---|---|---|---|---|---|
| B1 | S1 | P/05 copy | "v0.4 adds a full-screen dashboard with live graphs." There is no v0.4 — the README's history stops at 0.3.0, the only tag is v1.0.0 (Jul 2024), and the dashboard **and** the graphs are the two open items on that README's own To-do list. | `matlzztt/thermo-scout` README + tags | **fixed in v4** — rewritten to v1.0.0 (2024), TUI and graphs named as open to-dos |
| B2 | S1 | P/05 copy, app | "the curses dashboard ported to the browser, fed by the app's own demo sensor generator." There is no `ui.c` in the repo and no demo generator. The app's own source comment repeats the claim. Demo data reports an AMD GPU; the machine has Intel UHD. | repo root is `ts.c sensor.c/h logger.c/h Makefile COPYING README.md log/`; `apps/thermo/index.html` header comment | **fixed in v4** — relabelled "interface mock-up", `v0.4` and "live hardware temperatures" gone from the app, source comment corrected |
| B3 | S1 | P/01 copy | "Opens **the real** Legends Codex front end." That repo has no front end — it is a parser, a query layer and an MCP server. | `matlzztt/df-legends-interpreter` file list | **fixed in v4** by relabelling; **fixed properly in v9** — the Codex runs df-legends-interpreter's `legends_query.py`, unmodified, over a real world (13,946 figures, 96,081 events). The invented JS world is gone; `legends-engine` keeps it out. The Codex is its own repository (`legends-codex`, local), vendored by `build.py vendor-legends` |
| B4 | S1 | P/02 copy | "Opens **the real** web UI with a search index built by the project's own Python engine." No web UI exists in the repo; `shim.js` reimplements ranking in JavaScript; corpus is 49 pages under a headline reading 28,880. | `apps/wiki/shim.js`; `data.js` → `"pages_indexed":"49"` | **fixed in v4** by relabelling (49-page sample, JavaScript stand-in); **fixed properly in v7** — the demo runs `search.py` unmodified in Pyodide over the real index (all 9,128 searchable pages). `shim.js` and `data.js` deleted; the `wiki-engine` check keeps them out |
| B4a | S1 | wiki app | "Advanced FTS5 — pass the query to FTS5 verbatim: NEAR(), OR, column filters." There is no FTS5 in the browser; the flag's only effect is to drop `and/or/not/near` as stopwords. | `apps/wiki/index.html`, `shim.js` `STOP` | **fixed in v4** by relabelling; **fixed properly in v7** — the toggle is "Advanced FTS5" again and is true: it calls `search(advanced=True)` against SQLite FTS5. `NEAR(magma pump, 3)` → 25 hits, `base_title:magma` → 14, and FTS5 syntax errors come back verbatim |
| B5 | S1 | app chrome | Green **Live** dot is hard-coded for every app. Nothing is live. Sits next to the words "live hardware temperatures". | `css/site.css:252`; `index.html` `.av-bar` | **fixed in v4** — per-app badge: Sample world / Demo corpus / Mock-up / Real package |
| B6 | S3 | P/03 copy | "8,424 GURPS chunks fused through reciprocal rank fusion." BM25 and dense are fused by a swept alpha (0.2/0.8); RRF fuses across query *rephrasings*. The diagram also attaches "errata" — a V5-only correction layer — to the GURPS side. | `GOTProject/DATABASE.md:30,234` | **fixed in v4** — diagram now shows the 0.8/0.2 blend; caption separates it from RRF-across-rephrasings and keeps errata on the V5 side |
| B7 | S3 | P/03 copy | The slide carrying the site's largest numbers is the only one with no repository link. `matlzztt/dm-project` and `matlzztt/got-project` are both public. | `index.html` §06 | **fixed in v4** — both repos linked, and the slide now shows the held-out eval table including the 0% paraphrase row |
| B9 | S1 | P/01 copy | "a pure, **unit-tested** query layer." df-legends-interpreter ships **no tests**: no test file in the checkout or on GitHub. The phrase comes from the repo's own README ("Pure, unit-tested query functions"), which overstates it; `legends_query.py` itself says only that it is "unit-testable on its own". Tier 2 had sourced the claim to that README line and passed it, so a README-regex source proves only that the site agrees with the README. Found while vendoring the query layer. | `git ls-files` (11 files, no tests); GitHub tree | **fixed in v9, not yet shipped** — now "a pure query layer, importable and testable on its own", sourced to `legends_query.py`'s docstring; `no-false-claims` bans "unit-tested query layer". The README itself is df-legends-interpreter's to fix |
| B8 | S1 | About stat | "**28,880** Wiki pages searchable." 28,880 is the number of pages in the dump; the FTS index holds **9,128**. `schema.INDEXABLE_PREDICATE` leaves out 5,535 redirects, talk/user/file/template namespaces, empty pages and `/raw` shells by design. The project's own `build_meta.pages_indexed` says 28,880, which is where the number came from: it counts rows ingested, not rows indexed. Found while vendoring the index. Also repeated in `FEASIBILITY.md` and `G10`. | `SELECT COUNT(*) FROM articles_fts_docsize` → 9,128 on `df_wiki_v2.db` (sha256 `090e5c2a…`) | **fixed in v7, not yet shipped** — stat reads 9,128; the P/02 note explains the gap; `no-false-claims` bans the old string. The P/02 headline "28,880 pages from a 64 MB dump" is true and stays |

## S — Structure and foundation

| ID | Sev | Area | Finding | Evidence | Status |
|---|---|---|---|---|---|
| S1 | S2 | build | No build step. A version is a full copy of the site, so a 3-line CSS change ships 2.4 MB of unchanged binaries. 30 of 34 files are byte-identical across all three versions; 62% of 7.15 MB is duplication. Only 4 files have ever changed. | hash census across `v1`/`v2`/`v3` | **fixed in v4** — `src/` + `build.py`; v1–v3 moved into `dist/` (gitignored); removing them from git is the owner's call |
| S2 | S2 | css↔js | The tab rail's geometry is defined twice, in two languages, with no link. `SL()=7` ↔ `.tab.on{height:7px}`, `LT()=34` ↔ `.tab.on.last{height:34px}`. `--navh:56px` exists but JS re-measures it from the DOM instead. | `js/site.js:141`, `css/site.css:283,286,25` | **fixed in v6** — `--tab-slim`/`--tab-last`/`--tab-peek` in `:root` are the only definition; `site.js` reads them at `measure()` time. `rail-geometry` (static) enforces it; `rail-target` (layout) proves a clicked tab lands its section flush under the rail, and fails on a drifted copy |
| S2a | S3 | css↔js | `.tabs:hover .tab.on{height:30px}` has no counterpart in `railOffset()`, so hovering the rail desynchronises every scroll target. | `css/site.css:287` vs `js/site.js:158` | **fixed in v6, by decision** — the hover height is now `--tab-peek` and is documented as a transient overlay that scroll targets deliberately ignore. Feeding it to JS would make tabs flip on and off as the pointer enters the rail |
| S2b | S3 | dead code | `railH()` measures the rail's real height and is never called — the correct approach, started and abandoned. | `js/site.js:140` | **fixed in v6** — `railH()` deleted. Measuring the rail live is the S3 pattern (it reads mid-transition and mid-hover); reading the CSS properties at rest replaces it |
| S2c | S3 | dead code | v3 made stack mode desktop-only, so the `@media (max-width:700px)` tab-height rules are now unreachable. | `css/site.css:289` | **fixed in v6** — the unreachable `@media (max-width:700px)` tab rules removed |
| S3 | S2 | layout | `measure()` reads live geometry *during scroll* and writes it back as a layout constant. This is the defect class A2 belongs to, not bad luck — the same pattern will produce the same bug again. | `js/site.js:132–139` | **fixed in v4** for `navh()`; the read-then-write-back pattern is gone from the nav path. `measure()`'s five entry points coalesced in v6 (`A3`) |
| S4 | S2 | css | A whole superseded subsystem is still in the stylesheet: `.demo`, `.demo-stage`, `.run`, `.term*` — the inline-iframe demo system replaced by `.app-card`/`.appview`. 32 lines / 2,933 B / **10.5% of site.css** matches no element. The migration was half-done: `.demo-bar` and `.demo-note` are live, `.demo` is not. | 55 of 281 rules match nothing at load | open |
| S5 | S2 | assets | Fonts are shipped three times. `apps/legends/index.html` inlines 335 KB of base64 woff2 that is **byte-identical** (7 SHA matches) to files already at `/fonts/`. `apps/thermo/index.html` inlines 537 KB of unsubsetted JetBrains Mono TTF while the parent page loads the same family from Google Fonts. The two apps are 89% and 97% font by weight; their actual code is 41 KB and 20 KB. | SHA census of base64 blobs vs `fonts/` | **partly fixed in v9** — the Legends Codex links the portfolio's font files instead of inlining 335 KB of copies (`legends-engine` fails on base64 in its CSS). `apps/thermo` still inlines 537 KB of JetBrains Mono: open |
| S5a | S3 | assets | `PetrovSans-Trial-Book.woff2` (36 KB) ships and is referenced nowhere. `RegularItalic` is unreferenced by `site.css` but inlined inside the legends app. | `@font-face` list vs `fonts/` | open |
| S6 | S2 | content | Every project fact — bullets, numbers, repo URLs, chips — is hand-written inline in `index.html`. There is no data layer, so no claim can be checked mechanically against its source. This is the structural reason the B series survived to production. | `index.html` §04–§08 | **fixed in v8** — by annotation, not generation (owner's call): every claim element carries `data-claim`, `content/claims.json` records its exact text, a source and verify steps. `claims-sourced` (static) fails on an unannotated bullet or stat, a loose number in a project section, edited text or a stale entry; `build.py verify-claims` re-runs 91 steps (SQL, line and file counts, `.npy` rows, file regexes, GitHub tags) on every build and stops it on a mismatch. Replaying `B8` through it fails: *expected 28880, source says 9128* |
| S7 | S3 | apps | The app registry lives in three places that must agree by hand: `<a href="#legends">` in markup, the `APPS` map in JS, and the directory name on disk. | `index.html`; `js/site.js:17,22` | **fixed in v8** — the card is the registry: `href` names `apps/<key>/`, `data-app-title`/`data-badge`/`data-real` carry the rest, and `site.js` reads them. `app-registry` fails if `site.js` lists apps again, a card loses an attribute, or a card and a directory disagree |
| S8 | S2 | process | No tests, no linter, no CI, no visual check. Nothing in the project was capable of noticing `A2`. | no config files in the repo | **fixed in v4** — `checks/static.py` (9 checks, run by `build.py` before and after it writes; a new failure stops the build) and `checks/layout.html` (9 in-browser checks). Both were proven against a deliberately reintroduced `A2`. |
| S9 | S3 | repo | One commit (`initial state`), no README, no changelog, no `.gitignore`. The three `mvltt-site.zip` files are tracked — 4.86 MB of binaries that duplicate the folders beside them. | `git log`; `git ls-files` | open |
| S10 | S2 | ship | Nothing in the shipped artifact identifies which build it is. The version exists only in the Drive folder name, so you cannot look at mvltt.com and tell what is live. | `index.html` says only "Portfolio / 2026" | **fixed in v4** — every page carries `<meta name="build">` |
| S11 | S4 | ship | Each zip wraps the site in a `mvltt-site/` root directory. **Resolved:** the deploy strips it — `https://mvltt.com/css/site.css` returns 200 at the webroot. | live `curl` | closed |
| S12 | S2 | robustness | Hard JS dependency with no fallback. All object positions come from JS `transform`; with JS off every `.obj` collapses to `left:0;top:0` and the cover becomes an unreadable pile. No `<noscript>`. | `css/site.css:96`; `js/site.js:50–57` | open |
| S13 | S2 | ship | **The host does not serve HTTP Range requests.** `Range: bytes=0-1023` returns `200` with the full body on three different assets, and no `Accept-Ranges` header is sent at all. This rules out lazy remote-SQLite (`sql.js-httpvfs`): any database a demo uses must ship whole. Worth asking whoever owns the deploy whether this is configurable. | `curl -r` against `css/site.css`, `img/leg1.webp`, a `.woff2` | open |
| S14 | S2 | ship | **You cannot tell what is live without diffing bytes.** Two checks an hour apart returned different versions under different ETags, and nothing in the artefact says which build it is — so identifying the live version meant hashing production against local folders. Whether that reflected a deploy or a stale edge copy could not be determined, which is itself the point. `S10` is the fix. | `curl` + sha256 vs local, twice | open |
| S15 | S3 | apps | `sql.js` — the default choice for SQLite in the browser — **has no FTS5** (`Error: no such module: fts5`). Any demo touching the real wiki index must use `@sqlite.org/sqlite-wasm` or Pyodide's `sqlite3`. Recorded so it is not rediscovered the hard way. | tested live: sql.js 1.11 vs sqlite-wasm 3.50.1 vs Pyodide 0.28 | note |
| S17 | S3 | apps | The GURPS demo loads the Pyodide runtime from `cdn.jsdelivr.net`. Self-hosting was built, tested and reverted: it took the release zip from 1.92 MB to 7.66 MB, which is paid on every hand-uploaded release, against a risk that is one line to reverse. `python build.py vendor-pyodide` + the note atop `app.js` switch it back. Recorded so the trade is not re-discovered. *(2026-12-01: the wiki demo's 13.7 MB index ships **inside** the zip by the owner's decision, so a release is now 14.9 MB either way; Pyodide still loads from the CDN, now for both demos.)* | measured both ways; CDN path re-verified with cache bypassed | **accepted** |
| S18 | S3 | css | `overflow-x: clip` on `body` contains the `.ghost` overhang **without** making body a scroll container, which is what `hidden` did and what caused `A2`. Removing `hidden` for `A2` left an 11px horizontal overflow on mobile that v3 did not have; `clip` fixes both. The two values are not interchangeable. | measured 375 vs 386 at 375px wide, before and after | **fixed in v4** |
| S16 | S3 | apps | `all:unset` on a button outranks the `hidden` attribute's default `display:none`, so `<button hidden>` still rendered. Same class as the site's own `[hidden]{display:none!important}` rule. Fixed in `apps/gurps/app.css`; worth remembering for any new app. | observed while building the P/04 demo | **fixed in v4** |

## G — Verified good (do not regress)

| ID | Area | Finding |
|---|---|---|
| G1 | js | All three IIFEs are properly scoped. Zero globals leaked, zero listener accumulation across resize cycles. Measured, not assumed. |
| G2 | motion | `prefers-reduced-motion` honoured in 5 CSS blocks and 6 JS branches — drag tilt, coast, spring, intro, ticker, footer pulse all degrade. Unusually thorough. |
| G3 | css | Real token system, and dark slides invert by overriding the tokens (`.sl.dark{--paper:…;--ink:…}`) rather than duplicating rules. This is the right pattern and should survive any rewrite. |
| G4 | wiki app | `shim.js` intercepts `window.fetch` for `/api/*`. The UI is written against a real HTTP contract, so deleting one file points it at a real backend. The only genuine seam in the project. |
| G5 | apps | All three apps label themselves honestly in-product: `SAMPLE WORLD`, `DEMO DATA`, `"pages_indexed":"49"`. Every fabrication is in the prose wrapped around them, not in the code. |
| G6 | ship | All three `mvltt-site.zip` files are byte-identical to their folders — 34/34 files, no drift. The ship artifact is trustworthy. |
| G7 | content | Every number on the site was traced to its repo and holds: 28,880 / 64 MB, 9,107 chunks, 828 stat blocks, 13,165 vectors, 25 books, 8,424 chunks, 1,946 pages, the CI matrix, the atomic `os.replace` build, the three-way merge. The 100% top-1 claim is correctly qualified — **keep that wording verbatim**. |
| G8 | a11y | 12/12 images carry alt text; 21 aria/role attributes. The foundation for A5/A7 is already there. |
| G9 | demos | **Every query layer is pure Python stdlib** — `search.py`/`wikitext.py` (`re`, `sqlite3`), `legends_query.py` (`sqlite3`, `typing`), and `json2gcs` (`dependencies = []`). All three run unmodified in Pyodide, so the demos can be the real code rather than reimplementations. See [FEASIBILITY.md](FEASIBILITY.md). |
| G13 | checks | The checks were tested against the bug they exist for. Reintroducing `body{overflow-x:hidden}` makes the build exit 1 and write nothing, and makes `nav-sticks` report `-1502px` — the same number production shows. The first version of `nav-sticks` **passed** on that bug, because `win.scrollTo` is a no-op when body is the scroll container and nothing had moved; a `page-scrolls` precondition now proves the page moved before anything about scrolling is measured. |
| G11 | build | `build.py` now **fails the build** if the zip and the folder beside it differ, so `G6` is a checked property rather than a lucky one. |
| G12 | demos | P/04 runs the real `json2gcs` package on Pyodide: 14 modules byte-identical to `gurps-sheet-migrator@bf6494a`, commit shown in the app's own footer. Proven end to end from the built artefact. |
| G10 | demos | `articles_fts` is already external-content (`content='articles'`), so the inverted index is only **11.9 MB**. *(Corrected 2026-12-01: the index covers **9,128** pages, not 28,880 — see `B8`. And a search-only build loses every snippet, because `snippet()` on an external-content table reads the blanked text. v7 ships text for Main/DF2014/Masterwork: **13.7 MB gzipped**.)* The 113 MB figure was never the shipping cost. |

---

## Changes to the ledger

| Date | Change |
|---|---|
| 2026-11-30 | Created from the v3 audit. 32 findings open. |
| 2026-12-01 | **v9: P/01 runs the real engine.** The Legends Codex moved to its own repository and runs `legends_query.py` over a real world; `B3` fixed properly, `S5` partly. Added and fixed `B9` (S1, live in v4). |
| 2026-12-01 | **v8: Tier 2.** Every claim on the page is sourced and re-verified on each build; `S6`, `S7` fixed. The `B` series is now something the build refuses rather than something a person has to notice. |
| 2026-12-01 | **v7: P/02 runs the real engine.** `B4`/`B4a` fixed properly. Added and fixed `B8` (S1, live in v4: 9,128 searchable pages, not 28,880). `G10` corrected. |
| 2026-11-30 | **Tier 3.** `checks/static.py` + `checks/layout.html`, wired into `build.py`; `S8` fixed. Both proven against a reintroduced `A2`, which also caught a false pass in the first draft of `nav-sticks` (`G13`). |
| 2026-11-30 | **Copy pass.** `B1`–`B4a`, `B6`, `B7` fixed — thermo relabelled a mock-up, Legends and the wiki UI described as things built for the site, P/03 given both repo links and the real eval table. Added `S18` (clip vs hidden). **Zero open S1s.** |
| 2026-11-30 | Pyodide self-hosting reverted to the CDN to keep the release at 1.92 MB; recorded as `S17` (accepted). |
| 2026-11-30 | Re-checked production: it serves **v3**, so `A2` is live (sha256 match, cached and cache-busted). `A2` re-rated as a live defect; `S14` rewritten. Earlier wording claimed v3 "shipped mid-session" — **withdrawn**, the evidence shows only that what production serves changed, not when or by whom. `v4` fixes `A2`, is built in `dist/`, and is unshipped. |
| 2026-11-30 | **v4 built.** Fixed `A1`, `A2`, `B5`, `S1`, `S10`, and `S3` for the nav path. Added `S16`, `G11`, `G12`. P/04 now runs the real package — see [CHANGELOG.md](CHANGELOG.md). |
| 2026-11-30 | ~~Demo-feasibility pass. **A2 confirmed not live** — mvltt.com serves v2.~~ **Superseded by the row above**: production was re-checked an hour later and serves v3. `S11` closed; added `S13` (no HTTP Range), `S15` (sql.js lacks FTS5), `G9`, `G10`. |
| 2026-12-02 | **GitHub Pages.** The repository is now `matlzztt/matlzztt.github.io`; every push to `main` builds `src/` with `build.py pages` and deploys it to https://matlzztt.github.io/, stamped `pages · date · rev`. Visible "mvltt" became "matlzztt". mvltt.com is unchanged (v4). |
| 2026-12-02 | **`A4`, `A5` fixed** in `src/`: apps are history entries and real modals, sections are linkable. Six layout checks added (17 in all). Live on matlzztt.github.io; not yet in a numbered build. **12 open.** |
