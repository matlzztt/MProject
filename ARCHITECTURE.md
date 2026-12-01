# mvltt.com — foundation assessment

An honest read on whether this codebase can be built on, and what it would take
to make changing it safe. Findings referenced as `S1`…`S12` are in
[BUGS.md](BUGS.md); rendering and copy defects are in [AUDIT.md](AUDIT.md).

---

## Verdict

**The base is not solid, but it is not rotten either, and the difference
matters.**

This is a competent single-author prototype that grew a second architecture on
top of a first one without removing the first. The craftsmanship inside any
given file is good. What is missing is everything *between* files: no build, no
single source of truth for values that appear twice, no data layer, and no
check of any kind. Nothing here needs rewriting. It needs a spine.

The sharpest evidence is v3 itself. Someone added one line of CSS —
`html{overflow-x:clip}` — and silently disabled the site's entire signature
interaction. That is not carelessness. It is a codebase where a one-line change
has a three-file blast radius and **nothing in the project is capable of
noticing**. Until that is fixed, every change carries the same risk, and "don't
break everything" is a hope rather than a property.

So: fix the live regression now, then spend the effort on the spine, then do
the long tail of tweaks. Doing the tweaks first means doing them again.

---

## What this project actually is

| | |
|---|---|
| Code you wrote and will maintain | **~173 KB** (`index.html` 20 · `site.css` 28 · `site.js` 11 · wiki app 49 · legends 41 · thermo 20) |
| Generated data | 394 KB (`apps/wiki/data.js`) |
| Binary assets | ~2.4 MB (fonts, images) |
| On disk, three versions | 7.15 MB + 4.86 MB of zips |
| Dependencies | **zero** |

Worth staring at: the thing you actually maintain is about 173 KB, and it is
wrapped in 12 MB of repetition. Every structural problem below is a consequence
of that ratio, and the zero-dependency line is an asset worth protecting.

---

## What is genuinely solid — keep all of it

I checked these rather than assuming them, and they are better than the average
portfolio site:

- **The JavaScript is disciplined.** Three IIFEs, zero globals leaked, zero
  listener accumulation across resize cycles. Measured in the running page.
- **`prefers-reduced-motion` is honoured in eleven places** — 5 CSS blocks, 6 JS
  branches. Drag tilt, coasting, spring-back, the intro, the ticker and the
  footer pulse all degrade. Most sites that animate this much honour it in zero.
- **The CSS token system is the right pattern.** Dark slides invert by
  overriding `--paper`/`--ink`/`--line` on `.sl.dark`, not by duplicating rules.
  Whatever else changes, this should survive.
- **`apps/wiki/shim.js` is a real seam.** The UI is written against an HTTP
  contract (`/api/search`, `/api/article`, …) and the shim intercepts `fetch`.
  Delete one file and it points at a real backend. This is the only properly
  designed boundary in the project, and it is the model for the rest.
- **The apps tell the truth.** `SAMPLE WORLD`, `DEMO DATA`,
  `"pages_indexed":"49"`. Every fabrication is in the prose wrapped around the
  code, never in the code.
- **The ship artifact is trustworthy.** All three zips are byte-identical to
  their folders — 34/34 files, zero drift, in all three versions.

None of this needs to be touched. Say so explicitly to whoever works here next,
or it will get "improved" away.

---

## The five structural faults

### 1. A version is a copy, so there is no diff (`S1`, `S9`, `S10`)

Three versions, 7.15 MB. **30 of the 34 files are byte-identical across all
three.** 62% of the bytes are duplication, and only four files have ever
changed: `index.html`, `site.css`, `site.js`, `apps/thermo/index.html`. The
three zips add another 4.86 MB of exact duplicates, all tracked in git.

The cost is not disk. The cost is that **a change has no reviewable shape.**
Shipping a 3-line CSS fix means producing a new 2.4 MB folder; to find out what
actually changed, you have to diff two directory trees by hand — which is
exactly how `html{overflow-x:clip}` reached production unexamined.

The Drive nomenclature is not the problem and does not have to change. The
problem is that the ship format is also the source format.

### 2. Numbers that must agree are written twice, in two languages (`S2`)

The tab rail's geometry exists in both files with no link between them:

| Value | CSS | JS |
|---|---|---|
| collapsed tab height | `.tab.on{height:7px}` | `const SL=()=>7` |
| last tab height | `.tab.on.last{height:34px}` | `const LT=()=>34` |
| nav height | `--navh:56px` | `navh()` re-measures it from the DOM |

Three sources of truth for one number, and the drift has already started:
`.tabs:hover .tab.on{height:30px}` has no counterpart in `railOffset()`, so
hovering the rail desynchronises every scroll target (`S2a`). Meanwhile
`railH()` — which measures the rail's real height and would make all of this
unnecessary — exists in the file and **is never called** (`S2b`). Someone
started doing it the right way and stopped.

### 3. Layout is computed imperatively from live geometry (`S3`)

This is the fault that produced A2, and it will produce A2's siblings.

```js
const navh = () => document.querySelector('.nav').getBoundingClientRect().bottom;
secs.forEach(s => { s.style.top = Math.min(navh(), innerHeight - s.offsetHeight) + 'px' });
```

`measure()` reads the nav's position **at the current scroll offset** and writes
it back as a permanent layout constant. That is only correct at `scrollY === 0`.
The moment anything upstream changes how the nav positions itself, every section
in the document gets a garbage `top` — which is precisely what happened.

It is also wired to a `ResizeObserver` on `<body>` while itself resizing the
body (`A3`), and called from five separate places.

The pattern to retire: *read live geometry → write it back as a constant.*
Either derive the value (CSS variable, known constant) or measure it at a
defined moment, never mid-scroll.

### 4. A superseded subsystem is still in the stylesheet (`S4`)

`site.css` carries the whole inline-iframe demo system — `.demo`,
`.demo:fullscreen`, `.demo-stage`, `.demo-stage .poster`, `.run`, `.term`,
`.term-keys` — that was replaced by `.app-card` + `.appview`. **55 of 281 rules
match no element; 32 lines / 2,933 B / 10.5% of the file is unreachable.**

And the migration stopped half-way: `.demo-bar` and `.demo-note` are live,
`.demo` and `.demo-stage` are not. The `.term*` rules are a second, unreachable
copy of styling that `apps/thermo/index.html` already defines for itself.

The byte cost is trivial. The real cost is that **you cannot tell what is
load-bearing**, so every CSS change is made with incomplete information. That is
what makes a stylesheet frightening to touch.

### 5. The content is prose, so the claims cannot be audited (`S6`)

Every project fact — bullets, numbers, repo links, chips, demo notes — is
hand-typed inline in `index.html`. There is no data layer, so there is no
mechanical way to ask "is this still true?"

This is the structural cause of the entire `B` series. The thermo-scout
fabrication (`B1`, `B2`) did not survive because anyone decided to lie; it
survived because **nothing could check it**. Seven true claims and five false
ones sit in the same file, in the same shape, indistinguishable.

Related and smaller: the app registry is written three times — the `href` in
markup, the `APPS` map in JS, and the directory name on disk (`S7`). Adding a
sixth project means editing three places correctly.

---

## The missing floor (`S8`)

No tests. No linter. No CI. No visual check. Nothing.

Every single finding in [AUDIT.md](AUDIT.md) was found by a person reading the
code or watching the page. A2 — a shipped regression that disabled the site's
main interaction — would have been caught by **one assertion**:

```
at scrollY = 1500, .nav's bounding top is 0, not -1501
```

That is the whole test. The absence of a floor is not a style preference at this
size; it is the direct reason a broken version is live.

---

## Proposed foundation

Proportionate to a 173 KB dependency-free static site. **The goal is a spine,
not a stack.**

### Tier 0 — one source of truth *(do this first; it makes everything after it reversible)*

```
MProject/
  src/                 ← the site; the only thing you edit
    index.html  css/  js/  img/  fonts/  apps/
  build.py             ← ~50 lines: stamp, copy, zip
  dist/                ← generated; gitignored
  content/  checks/    ← added in Tier 2 and 3
  AUDIT.md  BUGS.md  ARCHITECTURE.md  CHANGELOG.md
```

`build.py` copies `src/` → `dist/mvltt-site/`, writes a build id into the HTML,
and emits `v{n} · {date}{label}/` with `mvltt-site.zip` inside it — **the Drive
nomenclature becomes an output of the build, not the layout you work in.**
Nothing about the other agent's pipeline changes.

Version history moves into git, where it belongs. Old version folders stop being
tracked; the zips stop being tracked.

Resolves `S1`, `S9`, `S10`, `S11`. More importantly it gives every future change
a diff and a revert — which is the actual answer to "without risk of breaking
everything".

### Tier 1 — kill the duplicated constants

Put the rail geometry in CSS custom properties and have JS read them, or delete
`SL`/`LT` and call the `railH()` that is already sitting there. Make `navh()`
derive from `--navh` + the safe-area inset instead of measuring mid-scroll.
Collapse `measure()`'s five entry points into one `requestAnimationFrame`-
coalesced call with a re-entry guard.

Resolves `S2`, `S2a`, `S2b`, `S3`, `A3` — and retires the defect class that
produced `A2`.

### Tier 2 — content becomes data, with sources

```json
{
  "id": "p5",
  "title": "thermo-scout",
  "repo": "https://github.com/matlzztt/thermo-scout",
  "claims": [
    { "text": "Reads hardware temperatures through lm_sensors into a curses terminal UI.",
      "source": "thermo-scout/ts.c:1-7, Makefile LDFLAGS" }
  ]
}
```

`index.html` is generated from it. Every claim carries a `source` that names the
file proving it. A claim with no source does not build.

Resolves `S6`, `S7`, and turns the `B` series from a thing a person has to
notice into a thing the build refuses.

> **Done in v8 (2026-12-01), by annotation rather than generation.** The slides
> are not one shape (P/03's flow and eval table, P/04's playground), so
> `index.html` stays hand-written and each claim carries `data-claim`;
> `content/claims.json` holds its text, source and runnable verify steps. Same
> guarantee: a claim with no source, or whose source disagrees, does not build.
> See `checks/claims.py`.

### Tier 3 — a floor of about five checks

Not a test framework. One headless page script, roughly 100 lines, run by
`build.py`:

1. `.nav` bounding top is `0` at `scrollY = 1500` *(catches A2 exactly)*
2. every section's computed `top` is `>= 0`
3. no CSS rule matches zero elements across the page's reachable states
   *(catches S4 drift as it happens)*
4. every `repo` URL in `content/` returns 200
5. every claim has a non-empty `source`
6. page has exactly one `<h1>`, a description and an `og:image` *(A7, A8)*

Resolves `S8`. This is the single highest-value item on the page.

### Tier 4 — assets

Point the apps at `/fonts/` instead of inlining byte-identical copies
(`apps/legends` ships **335 KB** of fonts already on disk; `apps/thermo` ships
**537 KB** of unsubsetted TTF of a family the parent page already loads).
Subset the display face. Add `width`/`height` and `loading="lazy"`. Gate the
2.4 s intro behind a `sessionStorage` flag.

Resolves `S5`, `S5a`, `A9`. Roughly **870 KB per version**, for no visual change.

---

## What I would explicitly not do

- **No framework, bundler, TypeScript, preprocessor or npm.** Zero dependencies
  is a genuine asset here and the site is far too small to pay for them. Write
  `build.py` in Python, because that is what you already use everywhere else.
- **No rewrite of `site.js`.** It is disciplined code with two bad patterns in
  it. Fix the patterns.
- **No touching the token system or the reduced-motion work.** Both are correct.
- **No chasing the dead CSS for its byte count.** Delete it because it makes the
  file legible, not because 2.9 KB matters.

---

## One decision only you can make

`apps/legends` (41 KB of code in one file) and `apps/thermo` (20 KB, same) are
effectively frozen binaries. Nobody is going to maintain a 376 KB single-file
HTML document.

So decide, explicitly, and write it in `CHANGELOG.md`:

- **They are screenshots** — rich, interactive ones, but artefacts. Then stop
  paying the mental cost of treating them as software, label them honestly per
  `B2`/`B3`/`B5`, and keep them exactly as they are.
- **They are products** — then they need extracting into real source with their
  own build, like `apps/wiki` already half is.

Either answer is fine. Not answering is what leaves the copy claiming they are
"the real front end" of projects that do not have one.

---

## Order of work

> **Status, 2026-11-30.** Steps 1–4 are done and sit in v4, unshipped. See
> [CHANGELOG.md](CHANGELOG.md) for what landed and [HANDOFF.md](HANDOFF.md) to
> pick the work up.

1. ~~**A2** — delete `body{overflow-x:hidden}`.~~ **done in v4.** `clip`, not
   removal: `hidden` makes body the scroll container, `clip` does not (`S18`).
2. ~~**A1** — move the blend to `.o-portrait`.~~ **done in v4.** Re-exporting
   the portraits with a real alpha channel is still outstanding.
3. ~~**Tier 0** — `src/` + `build.py`.~~ **done in v4.**
4. ~~**Tier 3** — the checks.~~ **done in v4**, as `checks/static.py` (in the
   build) and `checks/layout.html` (in a browser).
5. **Tier 1** (the duplicated rail constants), then **Tier 2** (content as
   data), then **Tier 4** (assets). ← *next*
   The `B`-series copy rewrite did not wait for Tier 2; it is done.
6. The remaining `A` series: `A4` history, `A5` focus trap, `A6` dead code,
   `A7`/`A8` head metadata, `A9` payload, `A10` the font licence.

Steps 3 and 4 were the ones that changed whether this project is safe to work
in, and they are in place.
