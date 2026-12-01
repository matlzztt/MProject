#!/usr/bin/env python3
"""Static checks over src/. Stdlib only; run by build.py before it writes.

These are a floor, not a test suite. Each one exists because something actually
went wrong: the ids in brackets are findings in BUGS.md. A check that has never
caught anything is a check worth deleting.

    python checks/static.py            # check src/
    python checks/static.py --offline  # skip the checks that need the network
    python checks/static.py --path X   # check a built tree instead

Exit code 1 means a NEW failure. Failures listed in checks/known.json are
reported and tolerated - they are open findings, not regressions. If a known
failure starts passing, that is also reported, so the list cannot rot.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.error
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

# -I (as build.py runs this) does not put the script's directory on sys.path.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import claims  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
KNOWN = Path(__file__).resolve().parent / "known.json"

# Strings that were on the site and were not true. They must not come back.
# Each maps to the finding that removed it.
BANNED = {
    "v0.4": "B1 - thermo-scout has no v0.4; the dashboard is an open to-do",
    "the real Legends Codex front end": "B3 - that repo has no front end",
    "the real web UI": "B4 - df-wiki-search has no web UI",
    # "Advanced FTS5" (B4a) was banned while the demo had no FTS5. Since v7 the
    # wiki demo runs search.py's advanced=True against a real FTS5 index, so the
    # label is true again and is no longer listed.
    "Drop boolean words": "B4a - the stand-in label; the toggle now really passes FTS5 syntax",
    "JavaScript stand-in": "B4 - the wiki demo now runs the project's own search.py",
    "unit-tested query layer": "B9 - df-legends-interpreter has no tests; its README overstates it",
    "generated sample world": "B3 - since v9 the Codex runs on a real world through legends_query.py",
    "stands in for the SQLite build": "B3 - the Codex's invented world is gone",
    '28,880</strong><span class="mono">Wiki pages searchable':
        "B8 - 9,128 pages are in the FTS index; 28,880 is the dump, redirects and talk pages included",
    "ported from its curses UI": "B2 - there is no ui.c upstream",
    "demo generator (sensor.c)": "B2 - sensor.c reads real chips; there is no demo generator",
    "fused through reciprocal rank fusion": "B6 - BM25/dense are blended 0.8/0.2; RRF fuses rephrasings",
    "live hardware temperatures": "B1/B2 - nothing on this page reads hardware",
}
# Files whose comments may legitimately quote a banned string while explaining it.
BANNED_EXEMPT = {"js/site.js"}

results: list[tuple[str, bool, str]] = []


def check(cid: str, ok: bool, detail: str = "") -> None:
    results.append((cid, ok, detail))


def read(base: Path, rel: str) -> str:
    return (base / rel).read_text(encoding="utf-8")


# ----------------------------------------------------------------- checks


def no_banned_strings(base: Path) -> None:
    """[B1-B6] The copy pass must not quietly regress."""
    hits = []
    for f in sorted(base.rglob("*")):
        if f.suffix.lower() not in {".html", ".js", ".css"} or not f.is_file():
            continue
        rel = f.relative_to(base).as_posix()
        if rel in BANNED_EXEMPT:
            continue
        text = f.read_text(encoding="utf-8", errors="replace")
        for needle, why in BANNED.items():
            if needle in text:
                hits.append(f"{rel}: {needle!r} - {why}")
    check("no-false-claims", not hits, "; ".join(hits))


def body_is_not_a_scroll_container(base: Path) -> None:
    """[A2, S18] `overflow-x:hidden` on body makes it the scroll container,
    which silently kills every position:sticky child. `clip` does not."""
    css = read(base, "css/site.css")
    m = re.search(r"^body\{([^}]*)\}", css, re.M)
    if not m:
        return check("body-overflow", False, "no top-level body{} rule found")
    decls = m.group(1)
    bad = "overflow-x:hidden" in decls or "overflow:hidden" in decls
    check("body-overflow", not bad,
          "body declares overflow-x:hidden - use clip" if bad else "")


def rail_geometry_agrees(base: Path) -> None:
    """[S2] The tab rail's heights are defined once, as CSS custom properties,
    and site.js reads them. No pixel height may be written in JS or as a
    literal on the rail rules, or the two copies can drift again (S2a)."""
    css = read(base, "css/site.css")
    js = read(base, "js/site.js")
    problems = []
    for var in ("--tab-slim", "--tab-last", "--tab-peek"):
        if not re.search(re.escape(var) + r":\s*\d+(?:\.\d+)?px", css):
            problems.append(f"{var} is not defined in px in site.css")
    uses = {".tab.on{": "--tab-slim", ".tab.on.last{": "--tab-last",
            ".tabs:hover .tab.on{": "--tab-peek"}
    for sel, var in uses.items():
        m = re.search(re.escape(sel) + r"[^}]*height:([^;}]+)", css)
        if not m or m.group(1).strip() != f"var({var})":
            problems.append(f"{sel[:-1]} height is not var({var})")
    for var in ("--tab-slim", "--tab-last"):
        if f"'{var}'" not in js:
            problems.append(f"site.js does not read {var}")
    if re.search(r"const SL=\(\)=>\d|LT=\(\)=>\d", js):
        problems.append("site.js hard-codes SL/LT again")
    check("rail-geometry", not problems, "; ".join(problems))


def app_registry_agrees(base: Path) -> None:
    """[S7] The app card is the only registry: its href names apps/<key>/ and
    its data-* attributes carry the title and badge site.js shows. Every card
    needs a directory, every directory a card, and site.js must not grow its
    own list again."""
    html = read(base, "index.html")
    js = read(base, "js/site.js")
    cards = {m.group(1): m.group(0) for m in
             re.finditer(r'<a class="app-card" href="#(\w+)"[^>]*>', html)}
    on_disk = {p.name for p in (base / "apps").iterdir() if p.is_dir()}
    problems = []
    for key in sorted(cards.keys() - on_disk):
        problems.append(f"a card links #{key} but apps/{key}/ does not exist")
    for key in sorted(on_disk - cards.keys()):
        problems.append(f"apps/{key}/ exists but no card opens it")
    for key in sorted(cards.keys() & on_disk):
        if not (base / "apps" / key / "index.html").is_file():
            problems.append(f"apps/{key}/index.html missing")
    for key, tag in sorted(cards.items()):
        for attr in ("data-app-title", "data-badge", "data-real"):
            if f'{attr}="' not in tag:
                problems.append(f"card #{key} has no {attr}")
    if re.search(r"^\s*\w+\s*:\s*\{\s*title\s*:", js, re.M):
        problems.append("site.js lists apps itself again; the cards are the registry")
    check("app-registry", not problems, "; ".join(problems))


def vendored_package_is_complete(base: Path) -> None:
    """A gitignore rule once matched src/apps/gurps/vendor/ and would have
    shipped the demo with no package in it. Check the manifest against disk."""
    man = base / "apps" / "gurps" / "vendor" / "manifest.json"
    if not man.is_file():
        return check("vendor-complete", False, "manifest.json missing")
    data = json.loads(man.read_text(encoding="utf-8"))
    pkg = man.parent / "json2gcs"
    missing = [m for m in data["modules"] if not (pkg / m).is_file()]
    samples = man.parent / "samples"
    missing += ["samples/" + s for s in data["samples"] if not (samples / s).is_file()]
    check("vendor-complete", not missing,
          f"{len(missing)} file(s) in the manifest are not on disk: {missing[:4]}")


def legends_engine_is_vendored(base: Path) -> None:
    """[B3, S5] The Codex runs df-legends-interpreter's own legends_query.py over
    a real world. Both must be on disk, the world must be the bytes its manifest
    pinned, the invented world must not come back, and the fonts must be links
    to the portfolio's files, not inlined copies."""
    import hashlib
    app = base / "apps" / "legends"
    man = app / "vendor" / "manifest.json"
    if not man.is_file():
        return check("legends-engine", False, "apps/legends/vendor/manifest.json missing - run build.py vendor-legends")
    data = json.loads(man.read_text(encoding="utf-8"))
    problems = []
    q = app / "vendor" / data["query_layer"]["file"]
    if not q.is_file():
        problems.append("legends_query.py missing")
    elif hashlib.sha256(q.read_bytes()).hexdigest() != data["query_layer"]["sha256"]:
        problems.append("legends_query.py is not the file the manifest pinned")
    w = app / "vendor" / data["world"]["file"]
    if not w.is_file():
        problems.append("world.db.gz missing")
    elif hashlib.sha256(w.read_bytes()).hexdigest() != data["world"]["sha256_gzip"]:
        problems.append("world.db.gz does not match the manifest's sha256")
    page = read(base, "apps/legends/index.html")
    if "bridge.js" not in page:
        problems.append("index.html does not load bridge.js")
    for f in ("index.html", "codex.css", "fonts.css"):
        if (app / f).is_file() and "base64," in read(base, f"apps/legends/{f}"):
            problems.append(f"{f} inlines base64 data again (S5)")
    js = read(base, "apps/legends/codex.js") if (app / "codex.js").is_file() else ""
    if "rnd()" in js or "seed^=" in js:
        problems.append("codex.js generates data again")
    check("legends-engine", not problems, "; ".join(problems))


def claims_are_sourced(base: Path) -> None:
    """[S6, Tier 2] Every claim slot on the page is annotated, every annotation
    has an entry in content/claims.json with a source and a verify step, the
    text matches, and nothing there is stale. Re-running the sources is
    `build.py verify-claims`; this part needs no other repository."""
    if not claims.CLAIMS.is_file():
        return check("claims-sourced", False, "content/claims.json missing")
    probs = claims.structure_problems(read(base, "index.html"), claims.load())
    check("claims-sourced", not probs,
          f"{len(probs)} problem(s): " + "; ".join(probs[:4]) + (" ..." if len(probs) > 4 else ""))


def wiki_engine_is_vendored(base: Path) -> None:
    """[B4, B4a] The wiki demo runs df-wiki-search's own search.py over its
    real index. Both must be on disk, the index must be the bytes the manifest
    pinned, and the JavaScript stand-in must not come back."""
    import hashlib
    app = base / "apps" / "wiki"
    man = app / "vendor" / "manifest.json"
    if not man.is_file():
        return check("wiki-engine", False, "apps/wiki/vendor/manifest.json missing - run build.py vendor-wiki")
    data = json.loads(man.read_text(encoding="utf-8"))
    problems = [f"missing {m}" for m in data["modules"]
                if not (app / "vendor" / "df_wiki_search" / m).is_file()]
    idx = app / "vendor" / data["index"]["file"]
    if not idx.is_file():
        problems.append(f"missing {idx.name}")
    elif hashlib.sha256(idx.read_bytes()).hexdigest() != data["index"]["sha256_gzip"]:
        problems.append(f"{idx.name} does not match the manifest's sha256")
    page = read(base, "apps/wiki/index.html")
    if "bridge.js" not in page:
        problems.append("index.html does not load bridge.js")
    for stand_in in ("shim.js", "data.js"):
        if stand_in in page or (app / stand_in).exists():
            problems.append(f"{stand_in} is back")
    check("wiki-engine", not problems, "; ".join(problems))


def every_demo_is_labelled(base: Path) -> None:
    """Every app card must carry a note saying what the thing behind it is.
    This is what the whole B series was about."""
    html = read(base, "index.html")
    cards = len(re.findall(r'<a class="app-card"', html))
    notes = len(re.findall(r'<p\b[^>]*\bclass="demo-note', html))
    check("demos-labelled", cards == notes and cards > 0,
          f"{cards} app card(s) but {notes} demo note(s)")


class _Head(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.h1 = 0
        self.metas: dict[str, str] = {}
        self.title = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "h1":
            self.h1 += 1
        elif tag == "title":
            self.title = True
        elif tag == "meta":
            key = a.get("name") or a.get("property")
            if key:
                self.metas[key.lower()] = a.get("content", "")


def document_head(base: Path, built: bool) -> None:
    """[A7, A8] One h1, a description, and something to show when shared."""
    p = _Head()
    p.feed(read(base, "index.html"))
    check("one-h1", p.h1 == 1, f"found {p.h1} <h1> elements")
    check("meta-description", bool(p.metas.get("description", "").strip()),
          "no meta[name=description]")
    check("og-image", bool(p.metas.get("og:image", "").strip()),
          "no og:image - the site previews as a bare URL when shared")
    if built:
        # src/ has no stamp by design - build.py injects it (S10).
        check("build-stamped", bool(p.metas.get("build", "").strip()),
              "the build did not inject <meta name=build>")


def repo_links_resolve(base: Path, offline: bool) -> None:
    """Every repository the site points at must exist."""
    if offline:
        return
    html = read(base, "index.html")
    urls = sorted(set(re.findall(r'href="(https://github\.com/[^"]+)"', html)))
    bad = []
    for u in urls:
        try:
            req = urllib.request.Request(u, method="HEAD",
                                         headers={"User-Agent": "mvltt-checks"})
            with urllib.request.urlopen(req, timeout=20) as r:
                if r.status >= 400:
                    bad.append(f"{u} -> {r.status}")
        except urllib.error.HTTPError as e:
            bad.append(f"{u} -> {e.code}")
        except Exception as e:  # network down; do not fail the build for that
            return check("repo-links", True, f"skipped ({e.__class__.__name__})")
    check("repo-links", not bad, "; ".join(bad) + f" (of {len(urls)} checked)")


# ------------------------------------------------------------------- main


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--path", default=str(ROOT / "src"))
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--built", action="store_true",
                    help="the path is a built tree, so expect a build stamp")
    a = ap.parse_args()
    base = Path(a.path)
    if not (base / "index.html").is_file():
        print(f"no index.html under {base}")
        return 1

    no_banned_strings(base)
    body_is_not_a_scroll_container(base)
    rail_geometry_agrees(base)
    wiki_engine_is_vendored(base)
    legends_engine_is_vendored(base)
    claims_are_sourced(base)
    app_registry_agrees(base)
    vendored_package_is_complete(base)
    every_demo_is_labelled(base)
    document_head(base, a.built)
    repo_links_resolve(base, a.offline)

    known = json.loads(KNOWN.read_text(encoding="utf-8")) if KNOWN.is_file() else {}
    new_failures, fixed = [], []
    print(f"checks on {base}")
    for cid, ok, detail in results:
        if ok:
            print(f"  PASS  {cid}")
            if cid in known:
                fixed.append(cid)
        elif cid in known:
            print(f"  known {cid}  ({known[cid]}){(' - ' + detail) if detail else ''}")
        else:
            print(f"  FAIL  {cid}  {detail}")
            new_failures.append(cid)

    if fixed:
        print()
        for cid in fixed:
            print(f"  {cid} now passes - remove it from checks/known.json "
                  f"and close {known[cid].split()[0]} in BUGS.md")
    if new_failures:
        print(f"\n{len(new_failures)} new failure(s): {', '.join(new_failures)}")
        return 1
    n_known = sum(1 for cid, ok, _ in results if not ok)
    print(f"\nall {len(results)} checks accounted for ({n_known} known-open)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
