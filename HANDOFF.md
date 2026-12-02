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
| Live on mvltt.com | **v4** (measured 2026-12-01) — `A2` fixed in production; **carries `B8`** (false "28,880 searchable" stat) |
| Merged, not shipped | **v5** (`A7`, `A8`), **v6** (Tier 1), **v7** (P/02 real engine; `B8`), **v8** (Tier 2) |
| Local, not shipped | **v9** in `dist/v9 · 2026-12-01/` — P/01 runs the real `legends_query.py` over a real world (`B3`, `B9`, part of `S5`) |
| Findings | 44 total · 16 fixed in v4 · 2 in v5 · 5 in v6 · 1 in v7 · 2 in v8 · 1 in v9 · 2 in `src/` (`A4`, `A5`, live on Pages) · **12 open** · 0 open S1 in `src/`; `B8`, `B9` live until a newer version ships |
| Checks | 13 static + 94 claim-source checks (in the build) + 19 layout (in a browser), all green; `known.json` empty |

**Work is local-only for now.** The owner cannot upload to the Drive folder at
the moment, so new versions are built and tested locally until they say
otherwise. The one live S1 is `B8`, a wrong number on the About slide; v7
fixes it whenever uploads resume.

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

### GitHub Pages

```powershell
python build.py pages
```

writes the site flat into `_site/` (gitignored): same files, same static and
claim checks, stamped `pages · <date> · <rev>` instead of a version number, no
zip. It also points the canonical link and the Open Graph URLs at
`https://matlzztt.github.io/` (`--base-url` to change), so the Pages copy's
share card comes from Pages, not from whatever mvltt.com serves; the visible
"mvltt.com" text and the contact link are left alone. `.github/workflows/pages.yml` runs it on every push to `main` and
publishes `_site/` to GitHub Pages at `https://matlzztt.github.io/` (the repo
is named `matlzztt.github.io` for that reason). That copy is separate from
mvltt.com, which still ships only through the Drive folder. All paths are
relative, so the site also works under a subpath; to try that locally, start
the `pages` entry in `.claude/launch.json` and open
`http://127.0.0.1:8802/_site/`.

`tools/og_card.py` renders the share card `src/img/og.jpg`. It needs Pillow,
so it is not part of the build; rerun it if the name, role or portrait changes.

Also: `build.py vendor-gurps` re-copies json2gcs from its own repo and pins the
commit; `build.py vendor-wiki` does the same for df-wiki-search (`DF_WIKI_REPO`,
default `C:\DFProject\wiki`) and rebuilds the trimmed index from its
`df_wiki_v2.db` (about a minute; the output is byte-identical if the source has
not changed); `build.py vendor-pyodide` downloads the runtime into `vendor/`
(not used by default — see *Decisions* below).

`build.py vendor-legends` copies the **Legends Codex** from its own repository
(`LEGENDS_CODEX_REPO`, default `C:\DFProject\legends-codex`, local only, not
on GitHub) into `src/apps/legends/`, and points its fonts at the portfolio's
files. The Codex's own `tools/build_world.py` builds what it ships:
`legends_query.py` copied from df-legends-interpreter (pinned) and the world
database trimmed to the tables it reads (8.2 MB gzipped). Change the Codex
there, commit, then re-vendor here.

---

## Editing the page's copy (since v8)

Every factual sentence or number on the About and project slides is a *claim*:
it carries `data-claim="id"`, and `content/claims.json` holds its exact text,
its source and how to re-check it. So:

- **Change a claim's wording** → the build fails with the page's new text.
  Paste it into that entry's `text`, and re-read the `source` to make sure it
  still says so.
- **Add a bullet, stat or number** → the build fails until it has a
  `data-claim` and an entry. Give it a runnable `verify` step if anything can
  run (a SQL count, a regex over a repo file, a GitHub tag); `manual` with a
  note only when nothing can.
- **A source changes** (a repo's numbers move) → `python build.py verify-claims`
  says which claim and what the source says now.

Re-checking needs the source repos on this machine (paths in
`content/claims.json` → `repos`, or `MVLTT_REPO_<NAME>` env vars) and `gh`
for thermo-scout. Without them the build still runs and says what it could not
check.

```powershell
python build.py verify-claims
```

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
| **Legends is a product** | it has its own repo now (`C:\DFProject\legends-codex`, local, since 2026-12-01); it is not part of `df-legends-interpreter`. The portfolio vendors it |
| **P/03 shows the method, no live demo** | the corpora are copyrighted books and cannot ship to a browser |
| **Pyodide loads from a CDN** | self-hosting was built, tested, reverted: it took the zip from 1.9 MB to 7.7 MB, paid on every hand-upload (`S17`) |
| **P/04 runs the real package** | json2gcs is stdlib-only, so Pyodide runs it unmodified |
| **P/02 runs the real engine; text only for the current game** | all 9,128 indexed pages are searchable, but body text, links and categories ship only for Main/DF2014/Masterwork: 13.7 MB gzipped, against 24.5 MB for everything and 10.2 MB for none (which kills every snippet). Owner's call, 2026-12-01 |
| **Tier 2 annotates the page instead of generating it** | the slides are not one shape; generating them meant a template per slide and copy edits in JSON. Annotation gives the same guarantee — no source, no build — with no visual risk. Owner's call, 2026-12-01 |
| **The wiki index ships inside the zip** | self-contained and host-independent; the release is 14.9 MB. An external CDN was the alternative. Owner's call, 2026-12-01 |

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

1. **Upload v9** once the owner can. It takes `B8` and `B9` off the live site.
2. **The visitor-facing S2s:** `A4` (Back leaves the site instead of closing an
   app), `A5` (the app dialog has no focus trap), `A9` (eager images, every font
   weight blocking first paint). Each is small and testable in the layout checks.
3. **`S5` remainder:** `apps/thermo` still inlines 537 KB of JetBrains Mono.
4. **Owner decisions:** `A10` (the Petrov fonts are a trial licence), a licence
   for `legends-codex` (it ships GPL-3.0 code), and whether to publish it.
5. **In the source projects, not here:** df-wiki-search's
   `build_meta.pages_indexed` counts rows ingested, not indexed (`B8`);
   df-legends-interpreter's README calls its query layer "unit-tested" with no
   tests in the repo (`B9`).

---

## Loose ends

- v4–v8 are on `main` (Tier 2 merged as `11bd5af`). P/01 (v9) is on branch
  `p01-legends-live`.
- **Tier 2's limit, learned from `B9`:** a claim sourced to a regex over a
  README proves only that the site agrees with the README. Prefer sources that
  count or read the thing itself (SQL, files, code), as most claims now do.
- Background, Skills and Contact are not annotated: they are self-reported CV
  facts with no repository to check them against. The cover and the work index
  headers carry no numbers.
- `src/apps/wiki/vendor/wiki.db.gz` is a 13.7 MB binary in git. It is
  deterministic, so re-vendoring an unchanged index adds nothing to history;
  a changed index adds about 14 MB each time.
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
