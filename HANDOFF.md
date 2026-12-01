# Handoff — read this first

Written 2026-11-30 at the end of a long session, updated 2026-12-01, for
whoever picks this up next. Everything here was measured, not remembered.

---

## What this is

A fork of **mvltt.com**, a one-page portfolio site. `src/` is the site.
`build.py` turns it into the versioned folder the deploy expects.

**You cannot deploy.** Shipping happens only by a human placing a correctly
named folder in this Google Drive folder:

```
https://drive.google.com/drive/folders/1tJlmYmLFxn2dsNwSQ4VV7k7oLgbLHSdO
```

Nothing in this repository touches the live site. Do not imply otherwise, and
do not claim a version is live without checking (see *Is it live?* below).

---

## State in one table

| | |
|---|---|
| Live on mvltt.com | **v4** (measured 2026-12-01) — `A2` is fixed in production |
| Merged, not shipped | **v5** — fixes `A7`, `A8` (h1, description, OG card) |
| Local, not shipped | **v6** in `dist/v6 · 2026-12-01/` — Tier 1: rail geometry single-sourced, `measure()` coalesced (`A3`, `S2`–`S2c`) |
| Findings | 42 total · 16 fixed in v4 · 2 in v5 · 5 in v6 · **16 open** · **0 open S1** |
| Checks | 10 static (in the build) + 11 layout (in a browser), all green; `known.json` empty |

**Work is local-only for now.** The owner cannot upload to the Drive folder at
the moment, so new versions are built and tested locally until they say
otherwise. v4 is live and has no S1, so nothing is urgent.

---

## The documents, and which to trust

| file | what it is |
|---|---|
| **[BUGS.md](BUGS.md)** | **The ledger. The live status of everything. Start here.** Stable ids, never renumbered. |
| [CHANGELOG.md](CHANGELOG.md) | What landed in each version and why |
| [ARCHITECTURE.md](ARCHITECTURE.md) | Structural assessment and the Tier 0–4 plan |
| [FEASIBILITY.md](FEASIBILITY.md) | Whether each demo can be made genuinely live. Measured numbers |
| [AUDIT.md](AUDIT.md) | The original v3 audit. **Point-in-time** — findings, not their current state |

`AUDIT.md` and `FEASIBILITY.md` both contain claims that were true when written
and were later corrected; both carry a notice saying so. When two documents
disagree about the present, **BUGS.md wins**.

---

## Commands

```powershell
python build.py
```

```powershell
python build.py check
```

```powershell
python build.py serve
```

`build` runs the static checks before and after it writes and **stops on a new
failure**. With no `--version` it builds the *next* number, and says so if
`dist/` already holds one. Nothing has shipped since v4, so while working
locally **rebuild the newest version in place (`python build.py --version 6`)**
rather than starting a new number for every change.
Build from a clean tree: the stamp records the commit, with `+dirty` if there
are uncommitted changes. `serve` puts the repo root on `http://127.0.0.1:8800`
(`.claude/launch.json` has it as `serve` for the browser pane); the layout
checks are at `/checks/layout.html` and take about 15 seconds.

`tools/og_card.py` renders the share card `src/img/og.jpg`. It needs Pillow,
so it is not part of the build; rerun it if the name, role or portrait changes.

Also: `build.py vendor-gurps` re-copies json2gcs from its own repo and pins the
commit; `build.py vendor-pyodide` downloads the runtime into `vendor/` (not
used by default — see *Decisions* below).

---

## Is it live? — how to check, properly

The artefact carries `<meta name="build">` since v4, so for anything from v4 on:

```powershell
(Invoke-WebRequest https://mvltt.com/ -UseBasicParsing).Content | Select-String 'name="build"'
```

For v3 and earlier there is no stamp, so compare bytes:

```powershell
Invoke-WebRequest https://mvltt.com/css/site.css -OutFile live.css -UseBasicParsing; (Get-FileHash live.css -Algorithm SHA256).Hash
```

```powershell
(Get-FileHash 'src\css\site.css' -Algorithm SHA256).Hash
```

Match that against `src/css/site.css` or a folder under `dist/`. **Do not infer
a deploy event from a change in what production serves** — a stale edge copy
looks the same. Say what you measured and when. This exact overreach was
called out in session and withdrawn from the docs.

---

## Decisions already made — do not re-litigate

| decision | why |
|---|---|
| **thermo is a mock-up** | the real tool is a plain ncurses readout; the TUI and graphs are open to-dos in its README |
| **Legends is a product** | it should get its own repo; it is not part of `df-legends-interpreter` |
| **P/03 shows the method, no live demo** | the corpora are copyrighted books and cannot ship to a browser |
| **Pyodide loads from a CDN** | self-hosting was built, tested, reverted: it took the zip from 1.9 MB to 7.7 MB, paid on every hand-upload (`S17`) |
| **P/04 runs the real package** | json2gcs is stdlib-only, so Pyodide runs it unmodified |

---

## Traps, every one of which drew blood

- **`overflow-x: hidden` vs `clip` on `body`.** `hidden` makes body the scroll
  container and silently kills every `position:sticky` child. That *is* `A2`,
  the bug v3 shipped. `clip` contains overflow without doing that. Never
  swap one for the other (`S18`).
- **`vendor/` in `.gitignore` must keep its leading slash.** A bare `vendor/`
  also matches `src/apps/gurps/vendor/`, which holds the json2gcs package — a
  fresh clone would then build a demo with no package in it. `vendor-complete`
  now checks this.
- **`html{scroll-behavior:smooth}`** means `scrollTo(0, n)` animates. Any check
  that measures straight after a scroll must pass `behavior: 'instant'`, or it
  reads a page that has barely moved.
- **`all:unset` outranks the `hidden` attribute**, so `<button hidden>` still
  renders. Each app page needs its own `[hidden]{display:none!important}`.
- **Folder names contain `·` (U+00B7)** and spaces. Quote paths. Bash mangles
  the character when passing argv to Windows Python — glob inside Python
  instead of passing the path in.
- **A hidden browser pane throttles frames.** `requestAnimationFrame`, smooth
  scrolling and CSS transitions stall or crawl while the pane is hidden, so
  layout checks fail in ways the code does not. `measure()` is rAF-scheduled
  since v6. The layout checks now wait on frames and on finished transitions
  rather than fixed delays, but if they fail oddly, show the pane and rerun
  before debugging.
- **The browser pane caches hard.** Verifying a change through an already-open
  iframe can read the previous build. Navigate with a cache-busting query.
- **`git ls-files` quotes paths with non-ASCII**, so `grep '\.zip$'` misses
  them. Use `git -c core.quotePath=false`.

---

## What is worth doing next

1. **Upload v5/v6** once the owner can (nothing urgent is live).
2. **P/02, the wiki demo.** Proven feasible in `FEASIBILITY.md`: 9.5 MB gzipped
   for real FTS5 over all 28,880 pages, with `search.py` running unmodified in
   Pyodide. Same shape as the P/04 demo, which works.
3. **Tier 2** — content as data, so a claim with no source cannot build. This is
   the structural fix for the whole `B` series.

---

## Loose ends

- v4 and v5 are on `main` (v5 merged as `628aa66`). Tier 1 (v6) is on branch
  `tier1-rail`.
- `v1 · …`, `v2 · …` and `v3 · … (mobile)` were moved from the repo root into
  `dist/`, which is gitignored, so git reports their 105 tracked files as
  deleted. That deletion is unstaged on purpose: dropping them from git is the
  owner's call, and v4 being live means it is now safe.
- `vendor/pyodide/` holds 12.2 MB that nothing currently loads. It is gitignored
  and kept so switching back to self-hosting costs no download.
- Background HTTP servers were left running on ports **8777, 8779, 8780 and
  8800** at the end of the 2026-11-30 session. On 2026-12-01, 8800 was free.
- The portraits still have no alpha channel. `A1` is fixed by moving the blend,
  but `mix-blend-mode: multiply` cannot work on the dark slides at all, so a
  proper re-export is still owed.
