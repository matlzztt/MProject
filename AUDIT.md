# mvltt.com — audit of v3 · 2026-11-30 (mobile)

> **Point-in-time document.** This is the original audit of v3 and is kept as
> written. It records findings, not their current state — many are fixed in v4.
> **[BUGS.md](BUGS.md) is the live status**; start there.

Everything below was checked against the files in this folder, against the real
repositories under `github.com/matlzztt`, and against the page running in a
browser at 1440×900 and 375×812. Where a claim is marked false, the counter-
evidence is named. Nothing here is recalled from memory.

Versions in this fork:

| | changed from the previous version |
|---|---|
| `v1 · 2026-11-29` | baseline |
| `v2 · 2026-11-29` | `apps/thermo/index.html` only — JetBrains Mono inlined as base64 (20 KB → 736 KB), braille/box glyphs wrapped in `<i>` so sparklines align |
| `v3 · 2026-11-30 (mobile)` | `index.html` (added `<!doctype>`/`<html>`/`<head>`/`<body>`, viewport, theme-color, favicon), `css/site.css` (+3 lines), `js/site.js` (stack mode now desktop-only) |

---

## A. Bugs

### A1 — The portrait's white background paints over everything behind it

**The bug the site is most visibly wrong about.** On the cover, the white box
around the photo of you sits on top of the ghost `mvltt` outline and the logo
mark, as a hard rectangle.

`img/p_front.webp` and `img/p_up.webp` are lossy WebP with **no alpha channel**
— verified by reading the VP8 chunk header. The white is real pixels, and the
only thing knocking it out is:

```css
.o-portrait img{mix-blend-mode:multiply}      /* css/site.css:157 */
```

That blend never runs. `mix-blend-mode` only blends with the backdrop inside
the nearest ancestor stacking context, and the image's parent `.obj` creates
one twice over:

```css
.obj{position:absolute;...;will-change:transform}   /* css/site.css:97 */
```

plus the inline `transform:translate3d(...)` that `draw()` writes on every
object (`js/site.js:57`). Confirmed in the browser: the computed
`mix-blend-mode` is `multiply`, the computed `transform` is a live matrix, and
the ghost text is occluded.

**Fix** — move the blend one level up, onto the element that is *inside* the
section's stacking context rather than the one that creates its own:

```css
.o-portrait{mix-blend-mode:multiply}
.o-portrait img{mix-blend-mode:normal}
```

Verified live: with that change the ghost `mvltt` reads straight through the
photo. The durable fix is to re-export both portraits with a real alpha channel
and drop `mix-blend-mode` entirely — multiply also tints the photo against the
dark sections and cannot work at all on `.sl.dark`.

### A2 — The sticky nav does not stick, and the stacked-slides mechanic never runs

This is a **v3 regression**, and it breaks the signature interaction of the
whole design. v3 added one line:

```css
html{overflow-x:clip}        /* css/site.css:285, new in v3 */
```

`body` already had `overflow-x:hidden` (`css/site.css:38`, since v1). While
`html` was `overflow:visible`, the body's overflow was propagated up to the
viewport and body was not a scroll container. With `html{overflow-x:clip}` that
propagation stops, **body itself becomes the scroll container**, and every
`position:sticky` child of body now resolves against a box that never scrolls.

Measured at `scrollY = 1500`, 1440×900:

| | v2 | v3 |
|---|---|---|
| `getComputedStyle(html).overflowX` | `visible` | `clip` |
| `.nav` bounding top | `-2` (pinned) | `-1501` (scrolled away) |
| `.sl` inline `top` written by `measure()` | `56px`, `34px`, `-43px` … | `-1442.32px` on **every** section |

The second row poisons the third. `measure()` does:

```js
const navh=()=>document.querySelector('.nav').getBoundingClientRect().bottom;
...
secs.forEach(s=>{s.style.top=Math.min(navh(),innerHeight-s.offsetHeight)+'px'});
```

`navh()` is read at the *current* scroll position. Once the nav stops sticking,
that is a large negative number, `Math.min` picks it, and all eleven sections
get `top:-1442px` — so nothing ever pins under the nav, the `--c` dim/scale
overlay never fires, and the tab rail toggles `.on` against positions that do
not match what is on screen.

**Fix, in order:**

1. Delete `overflow-x:hidden` from `body` and keep the clipping on `html` only.
   `.cover{overflow:hidden}`, `.about`, `.skills`, `.contact` and the new
   `.cover .ghost{overflow:clip}` already contain the overflow that rule was
   there for.
2. Make `navh()` scroll-independent — `var(--navh)` plus the safe-area inset,
   or measure it once at `scrollY === 0`. Reading layout geometry mid-scroll and
   writing it back as a layout constant is the underlying mistake.

### A3 — `measure()` is wired to a `ResizeObserver` on `<body>`, and `measure()` resizes the body

```js
new ResizeObserver(()=>measure()).observe(document.body);   /* js/site.js:163 */
```

`measure()` sets `position:relative` on every section, reads, then writes
`position:''` and a new `top` — which changes the document height, which fires
the observer again. It is also called inline, on `load`, on `resize`, and on a
bare `setTimeout(measure,2600)` timed to the intro. Five entry points for one
function that mutates what it measures. Once A2 is fixed this will still
thrash; it wants a single `requestAnimationFrame`-coalesced call with a guard.

### A4 — Opening an app replaces the history entry instead of pushing one

```js
try{history.replaceState(null,'','#'+k)}catch(_){}openApp(k);   /* js/site.js:35 */
```

`replaceState` means the browser Back button does not close the full-screen app
— it leaves the site. On a phone, where Back is the primary gesture, a visitor
who opens Legends Codex and swipes back is gone. Use `pushState` to open and
`history.back()` to close, and let `hashchange`/`popstate` drive `route()`.

Related: the in-page nav links call `preventDefault()` and scroll manually
(`js/site.js:164`), so the URL never reflects the section. `#work`, `#p3`,
`#contact` are not linkable.

### A5 — The full-screen app view is a dialog with no focus trap

`role="dialog" aria-modal="true"`, but the page behind it is neither `inert`
nor `aria-hidden`, and only the close button is focused. Tabbing walks straight
out of the dialog into the portfolio underneath while it is covered. Add
`inert` to the sections while the view is open.

### A6 — Dead code

`decode()` (`js/site.js:16`) base64-decodes the text of an element by id.
Nothing calls it and no such element exists in `index.html`. Left over from an
earlier build where the apps were inlined.

### A7 — No `<h1>` anywhere on the page

Verified in the DOM: `document.querySelectorAll('h1').length === 0`. Your name
on the cover is three `<div class="o-word">`. The first heading on the page is
`<h2>Philosophy, then code.</h2>`, and the project names appear as `<h3>` in the
index *before* the `<h2>` on their own slides, so the outline runs backwards.

### A8 — No sharing or search metadata

No `meta[name=description]`, no Open Graph tags, no `link[rel=canonical]`, and
`<title>` is the single word `mvltt`. Pasted into LinkedIn or a message, the
site previews as a bare URL. For a portfolio whose job is to be sent to
recruiters, this is the cheapest fix with the largest effect.

### A9 — Load weight and font strategy

- 2.6 MB of assets outside the zip. **All 12 images load eagerly** — none has
  `loading="lazy"`, and `fx1–fx4`, `g1/g2/g4` are nine screens down.
- Images are served at ~2.6× their displayed width: `p_front.webp` is 1208 px
  wide into a 490 px box, `fx1–4` are 900 px into 298 px. No `srcset`, no
  `width`/`height` attributes (so every image is a layout shift).
- **All eight Petrov weights download on first paint** (~290 KB), every one
  `font-display:block` — up to 3 s of invisible text, on top of the 2.4 s intro
  animation that runs on every single visit with no "seen it" flag.
- `font-weight:500` is used (`.sl-top b`, `.tab b`, `.cols h4`) but **not
  declared** in any `@font-face`, so it renders synthesised or snaps to 400.
- `fonts/PetrovSans-Trial-Book.woff2` and `PetrovSans-Trial-RegularItalic.woff2`
  (74 KB) ship but are never declared or used.
- `index.html` preconnects to `fonts.googleapis.com` but not to
  `fonts.gstatic.com`, which is where the actual font bytes come from.
- `apps/thermo/index.html` is **736 KB**, of which ~716 KB is two base64 TTFs of
  JetBrains Mono — the same family the parent page already pulls from Google
  Fonts. Subset it to the glyphs the terminal actually draws, or reuse the
  parent's copy.

### A10 — Licensing: the display face is a trial

Every weight is `PetrovSans-`**`Trial`**`-*.woff2`. Trial licences generally do
not cover a public production site. Worth settling before this is the font on a
live domain with your name on it.

---

## B. False claims

I checked each project claim against its repository. **P/01, P/02, P/03 and
P/04 hold up** — including the numbers, which I verified line by line (see §C).
**P/05 does not.**

### B1 — thermo-scout: "v0.4 adds a full-screen dashboard with live graphs"

> `index.html`, P/05 bullet 3

There is no v0.4. The repository's `README.md` version history stops at
**0.3.0**, and the only tag or release is **v1.0.0** (19 July 2024). The repo
has not been pushed to since 29 July 2024.

Worse, the dashboard and the graphs are the two items on the README's own
**To-do** list:

> - Implement TUI and GUI for smoother user experience.
> - Add visualization of the temperature data using real-time graphs.

The site advertises as shipped the exact two features the project records as
not started.

What the program actually is: `ts.c` opens one fixed 24×80 ncurses window,
calls `read_and_log_sensors(win)` in a loop, sleeps, and quits on `q`. Root of
the repo is `ts.c`, `sensor.c/h`, `logger.c/h`, `Makefile`, `COPYING`,
`README.md`, `log/`. That is all of it.

**Bullets 1 and 2 of P/05 are true** — it does read lm_sensors into a curses
UI, and it does have its own logger split into headers (`-lncurses -lsensors`
in the Makefile). Only the version-and-dashboard bullet is invented.

### B2 — "the curses dashboard ported to the browser, fed by the app's own demo sensor generator"

> `index.html`, P/05 demo note

Both halves are false, and the app's own source comment repeats them:

```js
/* thermo-scout, ported from its curses UI (ui.c) and demo generator (sensor.c)
   to the browser. Same layout rules, glyphs, colour ramp and synthetic sensors */
```

There is **no `ui.c`** in the repository — the file list above is complete.
There is no demo generator and no `--demo` flag; `sensor.c` reads real
lm_sensors chips and logs them. The colour ramp, the braille sparklines, the
history buffer, the min/avg/max/trend footer, the `p`/`u`/`+`/`-`/`r`
keybindings and the `DEMO` data set are all original to
`apps/thermo/index.html`. It is a nice piece of work, but it is a browser
*re-imagining* of an unbuilt TUI, not a port of an existing one.

The demo data makes this concrete: it reports an **`amdgpu-pci-0300`** card and
an `nvme-pci-0100` drive. Your machine has Intel UHD graphics. `img/th1.webp`
bakes the same fiction into the poster image, labelled `v0.4`.

### B3 — "Opens the real Legends Codex front end"

> `index.html`, P/01 demo note

`df-legends-interpreter` has no front end. Its root is `legends_parser.py`,
`legends_query.py`, `legends_mcp_v2.py`, `parse_schema.py`, `requirements.txt`,
two READMEs and `.mcp.json.example`. "Legends Codex" exists only in
`apps/legends/index.html`.

To its credit the app itself is honest — it carries a `SAMPLE WORLD` badge
titled *"This preview runs on a generated sample world, not a real legends
export"*, and its source says `deterministic sample world (stands in for the
SQLite build)`. The app tells the truth and the portfolio copy around it does
not.

### B4 — "Opens the real web UI with a search index built by the project's own Python engine"

> `index.html`, P/02 demo note

Three problems.

1. `df-wiki-search` has **no web UI**. It is a Python library plus an MCP server
   with three tools. The interface in `apps/wiki/` was built for this portfolio.
2. The search is **not** the project's engine. `apps/wiki/shim.js` intercepts
   `window.fetch` and ranks in JavaScript: tokenise, intersect postings, sum
   per-term scores, subtract 2000 if every token appears in the bare title. The
   real project ranks with SQLite FTS5/BM25. The *index* may have been dumped by
   Python; the *retrieval the visitor exercises* is a reimplementation.
   The UI's "Advanced FTS5" toggle is labelled *"Pass the query to FTS5
   verbatim: NEAR(), OR, column filters"* — there is no FTS5 in the browser, and
   the shim's only response to that flag is to drop `and`/`or`/`not`/`near` as
   stopwords.
3. The corpus is **49 pages** from a 23 KB `demo_wiki.xml`
   (`data.js` → `"pages_indexed":"49"`, `"source_file":"demo_wiki.xml"`), sitting
   on a slide headlined **28,880 pages from a 64 MB dump**. Both numbers are
   true of the real project; placing them beside a 49-page demo invites the
   reader to think they are seeing the big one.

### B5 — The app chrome claims "Live"

`.av-bar .live b` is hard-coded to the green dot with a glow
(`css/site.css:252`) for every app. Nothing is live: Legends is a generated
world, Wiki is a 49-page static blob, thermo is a sine-wave generator. "Live"
next to "live hardware temperatures" is the single most misleading phrase on
the site. Call it `DEMO` or `SAMPLE`.

### B6 — "fused through reciprocal rank fusion", on the GURPS numbers

> `index.html`, P/03 raggrid

Slightly wrong, and wrong in the direction of sounding more standard than what
you actually built. `GOTProject/DATABASE.md` is explicit:

> Retrieval is weighted **0.2 dense / 0.8 BM25**. That is not arbitrary — it was
> swept in `eval.py`.

and separately:

> `gurps_mcp.py` — The MCP server. RRF fusion (k=60) across rephrasings.

So BM25 and dense are fused by a **swept alpha**, and RRF fuses **across query
rephrasings**. The flow diagram (`Query → BM25 / Vectors → RRF → Page + errata`)
collapses the two mechanisms into one and attaches "errata" — which is the V5
pipeline's correction layer — to the GURPS side as well.

The honest version is more interesting than the diagram: *we swept the dense/
sparse weight and found 0.2/0.8, because a stat table states each fact once and
embeds badly.* That is a real engineering finding and it is currently thrown
away for a generic RAG box diagram.

### B7 — P/03 is the only project with no repository link

Every other slide links its repo. The RAG slide carries the largest numbers on
the site — 13,165 vectors, 46 rulebooks, 100% top-1 — and offers nothing to
check them against. The work is real and public: `matlzztt/dm-project` and
`matlzztt/got-project`. Link them, or state plainly that the corpora are
copyrighted PDFs and only the pipeline is public.

---

## C. Claims I checked that are TRUE

Worth recording so the rewrite does not throw out good copy.

| Claim | Source |
|---|---|
| 28,880 pages, 64 MB dump | `df-wiki-search/README.md` — "Source MediaWiki export (64 MB, 28,880 pages)", 64,013,168 bytes with a pinned SHA-256 |
| Three MCP tools, markup→text, stemming, phrase search | same README |
| "Atomic build: temp file, replaces the live one after checks" | `ingest.py` — `tmp_path = db_path + ".tmp"` … `os.replace(tmp_path, db_path)` after invariants |
| CI on Linux **and** Windows, Python **3.10 and 3.14**, sdist and wheel | `.github/workflows/ci.yml` — matrix `[ubuntu-latest, windows-latest] × ["3.10","3.14"]`, plus a "Build sdist and wheel" job |
| Two complementary XML exports, two-pass streaming, invariants, sentinel leaks, rebuilt after an audit, paginated query layer | `df-legends-interpreter/README.md`, near verbatim |
| 9,107 chunks · 828 stat blocks · 13,165 vectors · 21 V5 books | `DMProject/README.md` lines 60–71 |
| 25 GURPS books · 8,424 chunks · 1,946 pages | `GOTProject/DATABASE.md` line 11, table total line 75 |
| 46 rulebooks indexed | 21 + 25 ✓ |
| 100% top-1 **on terms by name, limits documented** | `DMProject/README.md` — 100%/100% by name, but 70%/100% for core-rulebook definitions. The site's qualifier is doing real work; **keep it exactly as worded** |
| Three-way merge, snapshot store, pytest, GitHub Actions, single-file Windows exe | `GURPS Sheet Migrator/CHANGELOG.md` 0.2.0, `json2gcs.spec` |
| All four repo links resolve | `df-legends-interpreter`, `df-wiki-search`, `gurps-sheet-migrator`, `thermo-scout` all exist and are public |

One loose end outside the site: `thermo-scout/README.md` tells people to clone
`github.com/matheuslazzarotto/thermo-scout`, which is not your account. Anyone
following your own README's install steps gets a 404.

---

## D. What to do, in order

1. **A2** — remove `body{overflow-x:hidden}`, make `navh()` scroll-independent.
   Without this the design's main idea does not run at all.
2. **A1** — re-export the portraits with alpha; drop `mix-blend-mode`.
3. **B1, B2, B5** — rewrite P/05 to what thermo-scout is: a 2024 C program that
   reads lm_sensors into ncurses, with its own logger. Relabel the browser piece
   as what it is — *"a browser mock-up of the TUI this project's README still
   lists as a to-do"* — or cut it. Replace every `Live` badge with `DEMO`.
4. **B3, B4** — stop calling the demo front ends "the real" anything. The apps
   already label themselves honestly; make the copy match them.
5. **B6, B7** — fix the RAG description to the 0.2/0.8 sweep and RRF-across-
   rephrasings, and link `dm-project` / `got-project`.
6. **A8, A7** — title, description, OG image, one `<h1>`.
7. **A9** — lazy-load below-fold images, add `width`/`height`, subset the fonts,
   declare weight 500 or stop using it, gate the intro behind a `sessionStorage`
   flag.
8. **A4, A5, A3, A6** — history, focus trap, the ResizeObserver loop, dead code.

The through-line: **the code tells the truth more often than the copy does.**
The Legends app says SAMPLE WORLD, the thermo app says DEMO DATA, `data.js`
says 49 pages. Every fabrication is in the prose wrapped around them.
