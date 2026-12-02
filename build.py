#!/usr/bin/env python3
"""mvltt.com build.

`src/` is the site and the only thing you edit. This turns it into the
versioned folder + zip that the Drive pipeline expects, so the ship
nomenclature is an *output* of the build rather than the layout you work in.

    python build.py                     build the next version
    python build.py --version 4         build v4 explicitly
    python build.py --label mobile      -> "v4 · 2026-11-30 (mobile)"
    python build.py --dry-run           report, write nothing

    python build.py verify-claims       re-check every claim against its source
    python build.py pages               build the GitHub Pages site into _site/
    python build.py vendor-gurps        copy json2gcs out of its own repo
    python build.py vendor-wiki         copy df-wiki-search + a trimmed index
    python build.py vendor-legends      copy the Legends Codex (its own repo)
    python build.py vendor-pyodide      download the Pyodide runtime

Stdlib only, on purpose: the site has no dependencies and neither does this.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import io
import os
import re
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
DIST = ROOT / "dist"
VENDOR = ROOT / "vendor"

HOME_URL = "https://mvltt.com/"   # where src/ says the page lives
PAGES_URL = "https://matlzztt.github.io/"  # where `pages` builds say it lives
SITE_NAME = "mvltt-site"          # the folder the zip wraps everything in
MIDDOT = "\u00b7"                 # the "·" the Drive nomenclature uses

# Files that live in src/ for development but must never ship.
EXCLUDE_NAMES = {".DS_Store", "Thumbs.db", "desktop.ini"}
EXCLUDE_SUFFIXES = {".pyc", ".map", ".orig", ".rej", ".bak"}
EXCLUDE_DIRS = {"__pycache__", ".git", "node_modules"}

# Where json2gcs lives. Override with JSON2GCS_REPO.
GURPS_REPO = Path(os.environ.get("JSON2GCS_REPO", r"C:\GURPS Sheet Migrator"))

# Where df-wiki-search lives, with its built index. Override with DF_WIKI_REPO.
WIKI_REPO = Path(os.environ.get("DF_WIKI_REPO", r"C:\DFProject\wiki"))

# The Legends Codex: its own repository, which vendors df-legends-interpreter's
# query layer and a real world. Override with LEGENDS_CODEX_REPO.
CODEX_REPO = Path(os.environ.get("LEGENDS_CODEX_REPO", r"C:\DFProject\legends-codex"))

# The portfolio already ships these files; the Codex links them instead of
# inlining its own copies (S5: they were 335 KB of byte-identical base64).
CODEX_FONTS = [(100, "Thin"), (200, "ExtraLight"), (400, "Regular"),
               (600, "SemiBold"), (700, "Bold"), (900, "Black")]

# Pyodide: pinned, because "latest" is not a version.
PYODIDE_VERSION = "0.28.0"
PYODIDE_BASE = f"https://cdn.jsdelivr.net/pyodide/v{PYODIDE_VERSION}/full/"
PYODIDE_FILES = [
    "pyodide.js",
    "pyodide.asm.js",
    "pyodide.asm.wasm",
    "python_stdlib.zip",
    "pyodide-lock.json",
    "sqlite3-1.0.0-cp313-cp313-pyodide_2025_0_wasm32.whl",
]


# ---------------------------------------------------------------- helpers


def log(msg: str = "") -> None:
    print(msg, flush=True)


def git_rev(repo: Path, paths: tuple[str, ...] = ()) -> str:
    """Short commit of *repo*, or "nogit" if it is not a working tree.

    "+dirty" means uncommitted changes under *paths* (the whole tree if none):
    the build passes only what can change its output, so an edit to the docs
    does not mark a release as unreproducible."""
    try:
        out = subprocess.run(
            ["git", "-C", str(repo), "rev-parse", "--short", "HEAD"],
            capture_output=True, text=True, timeout=15,
        )
        if out.returncode == 0:
            rev = out.stdout.strip()
            dirty = subprocess.run(
                ["git", "-C", str(repo), "status", "--porcelain", "--", *paths],
                capture_output=True, text=True, timeout=15,
            ).stdout.strip()
            return rev + ("+dirty" if dirty else "")
    except (OSError, subprocess.SubprocessError):
        pass
    return "nogit"


def shippable(path: Path) -> bool:
    if path.name in EXCLUDE_NAMES or path.suffix in EXCLUDE_SUFFIXES:
        return False
    return not any(part in EXCLUDE_DIRS for part in path.parts)


def walk_src() -> list[Path]:
    return sorted(
        p for p in SRC.rglob("*")
        if p.is_file() and shippable(p.relative_to(SRC))
    )


def next_version() -> int:
    """One past the highest vN already sitting in the repo or in dist/."""
    highest = 0
    for base in (ROOT, DIST):
        if not base.is_dir():
            continue
        for entry in base.iterdir():
            m = re.match(r"^v(\d+)\b", entry.name)
            if entry.is_dir() and m:
                highest = max(highest, int(m.group(1)))
    return highest + 1


def ship_dirname(version: int, date: str, label: str | None) -> str:
    name = f"v{version} {MIDDOT} {date}"
    return f"{name} ({label})" if label else name


# ---------------------------------------------------------------- stamping


STAMP_RE = re.compile(r'\n?<meta name="build" content="[^"]*">')


def stamp_html(text: str, build_id: str) -> str:
    """Record which build this is, so the live site can say so (S10)."""
    text = STAMP_RE.sub("", text)
    meta = f'\n<meta name="build" content="{build_id}">'
    marker = "<title>"
    if marker in text:
        return text.replace(marker, meta.strip() + "\n" + marker, 1)
    return text.replace("<head>", "<head>" + meta, 1)


# The tags that say where the page lives: the canonical link and every Open
# Graph / Twitter URL. src/ points them at mvltt.com, which is right for a
# Drive release. A copy served elsewhere must point them at itself, or its
# share card is fetched from a host that may not have it, and search engines
# are told the page they found is a duplicate of whatever mvltt.com serves.
HOME_TAG_RE = re.compile(
    r'<(?:link rel="canonical" href|meta (?:property|name)="(?:og|twitter):[a-z:]+" content)'
    r'="(https?://[^"]*)"')


def rehome_html(text: str, home: str, base_url: str) -> tuple[str, int]:
    """Point the page's own-location tags from `home` to `base_url`."""
    n = 0

    def swap(m: re.Match) -> str:
        nonlocal n
        url = m.group(1)
        if not url.startswith(home):
            return m.group(0)
        n += 1
        return m.group(0).replace(url, base_url + url[len(home):], 1)

    text = HOME_TAG_RE.sub(swap, text)
    left = [u for u in HOME_TAG_RE.findall(text) if not u.startswith(base_url)]
    if left:
        sys.exit(f"pages: own-location tags still point elsewhere: {left}")
    return text, n


# ---------------------------------------------------------------- build


def build(version: int | None, label: str | None, dry_run: bool) -> Path | None:
    if not SRC.is_dir():
        sys.exit(f"no src/ at {SRC}")

    explicit = version is not None
    version = version or next_version()
    date = dt.date.today().isoformat()
    if not explicit and DIST.is_dir():
        others = sorted(d.name for d in DIST.iterdir()
                        if d.is_dir() and re.match(r"^v\d+", d.name))
        if others:
            log(f"note    dist/ already holds {', '.join(others)}.")
            log(f"        Building v{version} alongside it. If one of those is "
                f"waiting to ship,")
            log(f"        rebuild it in place instead: python build.py --version N")
    rev = git_rev(ROOT, ("src", "build.py"))
    build_id = f"v{version} {MIDDOT} {date} {MIDDOT} {rev}"
    ship = ship_dirname(version, date, label)

    files = walk_src()
    total = sum(f.stat().st_size for f in files)
    log(f"build   {build_id}")
    log(f"source  {len(files)} files, {total/1048576:.2f} MB")

    # A floor, before anything is written. A2 shipped because nothing looked.
    run_checks(SRC, built=False, label="source")
    # And the claims, re-checked against their sources. B8 shipped because
    # its source was a misnamed field nobody re-counted.
    verify_claims(quiet=True)

    if dry_run:
        log(f"ship    {ship}/  (dry run, nothing written)")
        return None

    out_root = DIST / ship
    staged = out_root / SITE_NAME
    # Clear the contents rather than the directory itself: on Windows a folder
    # that something else is sitting in (a preview server, an open explorer)
    # cannot be removed, and that should not fail a build.
    if out_root.exists():
        for child in out_root.iterdir():
            shutil.rmtree(child) if child.is_dir() else child.unlink()
    staged.mkdir(parents=True, exist_ok=True)

    stamped = 0
    for f in files:
        rel = f.relative_to(SRC)
        dest = staged / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        if rel.suffix == ".html" and len(rel.parts) == 1:
            text = f.read_text(encoding="utf-8")
            dest.write_text(stamp_html(text, build_id), encoding="utf-8", newline="")
            stamped += 1
        else:
            shutil.copy2(f, dest)
    log(f"stamped {stamped} top-level html file(s)")

    # the zip the pipeline consumes: everything under a single SITE_NAME root
    zip_path = out_root / f"{SITE_NAME}.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for f in sorted(staged.rglob("*")):
            if f.is_file():
                z.write(f, f.relative_to(out_root).as_posix())

    # and the same tree unpacked beside it, matching how v1-v3 are laid out
    for f in sorted(staged.rglob("*")):
        if f.is_file():
            dest = out_root / f.relative_to(staged)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, dest)
    shutil.rmtree(staged)

    log(f"ship    dist/{ship}/")
    log(f"zip     {zip_path.stat().st_size/1048576:.2f} MB")
    verify(out_root)
    run_checks(out_root, built=True, label="release")
    return out_root


def pages(out: Path, base_url: str = PAGES_URL) -> Path:
    """Build the site for GitHub Pages: the same files and checks as a release,
    written flat into `out` (default _site/), with no zip and no version folder.

    The stamp says "pages" instead of a version number, so the Pages copy is
    never mistaken for a numbered release of mvltt.com, and the canonical and
    share-card URLs point at `base_url` instead of mvltt.com.
    """
    base_url = base_url.rstrip("/") + "/"
    if not SRC.is_dir():
        sys.exit(f"no src/ at {SRC}")
    rev = git_rev(ROOT, ("src", "build.py"))
    build_id = f"pages {MIDDOT} {dt.date.today().isoformat()} {MIDDOT} {rev}"
    files = walk_src()
    log(f"build   {build_id}")
    log(f"source  {len(files)} files, "
        f"{sum(f.stat().st_size for f in files)/1048576:.2f} MB")

    run_checks(SRC, built=False, label="source")
    verify_claims(quiet=True)

    if out.exists():
        shutil.rmtree(out)
    for f in files:
        rel = f.relative_to(SRC)
        dest = out / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        if rel.suffix == ".html" and len(rel.parts) == 1:
            text, n = rehome_html(f.read_text(encoding="utf-8"), HOME_URL, base_url)
            log(f"rehome  {rel.as_posix()}: {n} URL(s) -> {base_url}")
            dest.write_text(stamp_html(text, build_id), encoding="utf-8", newline="")
        else:
            shutil.copy2(f, dest)
    # Pages runs Jekyll on branch deploys; this keeps it from touching anything.
    (out / ".nojekyll").write_text("", encoding="utf-8")

    log(f"site    {out.relative_to(ROOT) if out.is_relative_to(ROOT) else out}/")
    run_checks(out, built=True, label="pages")
    return out


def verify_claims(quiet: bool = False) -> None:
    """Re-run every claim's verify steps against its source (checks/claims.py).

    A mismatch stops the build. A source that is not on this machine is
    reported as unavailable - never as a pass - and does not stop it, so a
    build still works on a machine without the other repositories.
    """
    sys.path.insert(0, str(ROOT / "checks"))
    import claims  # type: ignore

    lines: list[str] = []
    n = claims.verify(claims.load(), log=lines.append)
    if not quiet or n["failed"]:
        for l in lines:
            if not quiet or "FAIL" in l:
                log(l)
    log(f"claims  {n['ok']} source checks passed, {n['manual']} recorded notes, "
        f"{n['unavailable']} unavailable, {n['failed']} failed")
    if n["unavailable"]:
        log("        unavailable sources were NOT checked - run on a machine that has them")
    if n["failed"]:
        sys.exit("build stopped: a claim no longer matches its source. Fix the page "
                 "or the source, then update content/claims.json")


def run_checks(path: Path, built: bool, label: str) -> None:
    """Run checks/static.py. A new failure stops the build."""
    script = ROOT / "checks" / "static.py"
    if not script.is_file():
        return log("checks  (none found)")
    cmd = [sys.executable, "-I", str(script), "--path", str(path)]
    if built:
        cmd.append("--built")
    out = subprocess.run(cmd, capture_output=True, text=True)
    lines = [l for l in out.stdout.splitlines() if l.strip()]
    bad = [l for l in lines if l.strip().startswith("FAIL")]
    known = [l for l in lines if l.strip().startswith("known")]
    if out.returncode != 0:
        log(f"checks  {label}: FAILED")
        for l in lines:
            log("        " + l)
        sys.exit("build stopped: fix the failures above, or record them in "
                 "checks/known.json with the BUGS.md id if they are known-open")
    n = sum(1 for l in lines if l.strip().startswith(("PASS", "known")))
    log(f"checks  {label}: {n - len(known)} passed, {len(known)} known-open")
    # A known-open failure that now passes must be closed, or known.json rots.
    for l in lines:
        if "now passes" in l:
            log("        " + l.strip())


def verify(out_root: Path) -> None:
    """The zip and the folder beside it must be the same bytes (G6)."""
    zip_path = out_root / f"{SITE_NAME}.zip"
    with zipfile.ZipFile(zip_path) as z:
        entries = {
            n.split("/", 1)[1]: hashlib.sha256(z.read(n)).hexdigest()
            for n in z.namelist() if not n.endswith("/")
        }
    disk = {
        p.relative_to(out_root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in out_root.rglob("*")
        if p.is_file() and p.name != f"{SITE_NAME}.zip"
    }
    if entries == disk:
        log(f"verify  OK - {len(disk)} files, zip matches folder")
    else:
        only_zip = sorted(set(entries) - set(disk))
        only_disk = sorted(set(disk) - set(entries))
        differ = sorted(k for k in set(entries) & set(disk) if entries[k] != disk[k])
        sys.exit(f"verify FAILED\n  only in zip: {only_zip}\n"
                 f"  only on disk: {only_disk}\n  differ: {differ}")


# ---------------------------------------------------------------- vendoring


# Everything except the tkinter GUI and the multiprocessing entry point, which
# cannot cross into Pyodide and which the demo does not call.
GURPS_SKIP = {"gui.py", "__main__.py"}


def vendor_gurps() -> None:
    """Copy json2gcs out of its own repo, recording the commit it came from.

    The demo is the real package or it is nothing; pinning the revision is what
    stops it drifting away from the project it claims to be.
    """
    pkg = GURPS_REPO / "src" / "json2gcs"
    if not pkg.is_dir():
        sys.exit(f"json2gcs not found at {pkg}\n"
                 f"set JSON2GCS_REPO to the repository root")

    dest = SRC / "apps" / "gurps" / "vendor" / "json2gcs"
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)

    copied = []
    for f in sorted(pkg.rglob("*")):
        if not f.is_file() or "__pycache__" in f.parts:
            continue
        rel = f.relative_to(pkg)
        if rel.name in GURPS_SKIP:
            continue
        if f.suffix not in {".py", ".gcs", ".json"}:
            continue
        (dest / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, dest / rel)
        copied.append(rel.as_posix())

    samples_src = GURPS_REPO / "samples"
    samples_dest = SRC / "apps" / "gurps" / "vendor" / "samples"
    if samples_dest.exists():
        shutil.rmtree(samples_dest)
    wanted = ["sturm/sturm.foundry.json", "sturm/sturm.gcs",
              "container/container.foundry.json",
              "container/container-played.foundry.json",
              "container/container.gcs"]
    for rel in wanted:
        s = samples_src / rel
        if s.is_file():
            d = samples_dest / rel
            d.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(s, d)
            copied.append("samples/" + rel)

    edits = make_three_way_sample(samples_dest)
    copied.extend(edits["files"])

    rev = git_rev(GURPS_REPO)

    # The app has to write these into Pyodide's virtual filesystem, so it needs
    # the list. Generated here rather than hand-kept in the JS (S7).
    import json as _json
    modules = sorted(p.relative_to(dest).as_posix()
                     for p in dest.rglob("*") if p.is_file())
    samples = sorted(p.relative_to(samples_dest).as_posix()
                     for p in samples_dest.rglob("*")
                     if p.is_file()) if samples_dest.exists() else []
    (dest.parent / "manifest.json").write_text(
        _json.dumps({"package": "json2gcs", "commit": rev,
                     "vendored": dt.date.today().isoformat(),
                     "modules": modules, "samples": samples}, indent=1),
        encoding="utf-8")

    (dest.parent / "SOURCE.txt").write_text(
        f"json2gcs vendored from {GURPS_REPO}\n"
        f"commit: {rev}\n"
        f"vendored: {dt.date.today().isoformat()}\n"
        f"skipped: {', '.join(sorted(GURPS_SKIP))} "
        f"(tkinter / multiprocessing do not exist in Pyodide)\n"
        f"files:\n" + "".join(f"  {c}\n" for c in copied),
        encoding="utf-8",
    )
    size = sum(f.stat().st_size for f in dest.parent.rglob("*") if f.is_file())
    log(f"vendored json2gcs @ {rev}: {len(copied)} files, {size/1024:.0f} KB")
    log(f"        -> {dest.parent.relative_to(ROOT)}")


# The repository ships no sample where the GCS sheet was edited *after* the
# export, so a three-way merge has nothing to show. These two edits construct
# that case from `container.gcs`, deterministically, and the demo labels the
# result as constructed. Chosen against what `container-played.foundry.json`
# actually changed:
#   Arrow.quantity    export 10 -> 4, sheet 10 -> 12   both sides  -> CONFLICT
#   Backpack.quantity export leaves it at 1, sheet -> 3            -> SUPERSEDED
THREE_WAY_EDITS = [
    ("Arrow", "quantity", 12, "conflict: the export also changed this (10 -> 4)"),
    ("Backpack", "quantity", 3, "superseded: the export left this alone"),
]


def make_three_way_sample(samples_dest: Path) -> dict:
    """Write `container-edited.gcs` — the sheet as if edited in GCS after export."""
    sys.path.insert(0, str(GURPS_REPO / "src"))
    try:
        from json2gcs import gcs, jsonio  # type: ignore
    except ImportError as e:
        log(f"  (skipping three-way sample: {e})")
        return {"files": [], "edits": []}

    base = samples_dest / "container" / "container.gcs"
    if not base.is_file():
        return {"files": [], "edits": []}

    sheet = gcs.loads(base.read_text(encoding="utf-8"))
    applied = []
    for name, field_name, value, why in THREE_WAY_EDITS:
        for entry in sheet.by_tid.values():
            label = entry.data.get("description") or entry.data.get("name")
            if label == name:
                before = entry.data.get(field_name)
                entry.data[field_name] = value
                applied.append(f"{name}.{field_name}: {before} -> {value}  ({why})")
                break

    out = samples_dest / "container" / "container-edited.gcs"
    out.write_text(jsonio.dumps(sheet.data), encoding="utf-8")
    for line in applied:
        log(f"  3-way  {line}")
    return {"files": ["samples/container/container-edited.gcs"], "edits": applied}


# The namespaces the demo carries text for: search.py's own DEFAULT_NS (Main,
# DF2014, Masterwork). Every page stays in the FTS index, so search covers all
# 28,880; only these keep the body, links and categories needed to show a
# snippet and open the article. Measured 2026-12-01: 13.7 MB gzipped, against
# 24.5 MB for every body and 10.2 MB for none (which loses all snippets).
WIKI_TEXT_NS = (0, 116, 1000)
WIKI_MODULES = ("search.py", "schema.py")   # search.py imports only re, sqlite3, schema


def vendor_wiki() -> None:
    """Copy df-wiki-search's query layer and a trimmed copy of its index.

    The code is copied byte-for-byte; the demo runs it, it does not imitate it.
    The index is the project's own `df_wiki_v2.db` with text dropped outside
    WIKI_TEXT_NS. The FTS5 index itself is untouched: it is external-content,
    so blanking `articles` text does not change what MATCH finds or how bm25()
    ranks it, only what snippet() can quote.
    """
    import gzip
    import json as _json
    import sqlite3
    import tempfile

    src_db = WIKI_REPO / "df_wiki_v2.db"
    for need in (src_db, *(WIKI_REPO / m for m in WIKI_MODULES)):
        if not need.is_file():
            sys.exit(f"{need} not found\n"
                     f"set DF_WIKI_REPO to the df-wiki-search checkout")

    dest = SRC / "apps" / "wiki" / "vendor"
    if dest.exists():
        shutil.rmtree(dest)
    (dest / "df_wiki_search").mkdir(parents=True)
    for m in WIKI_MODULES:
        shutil.copy2(WIKI_REPO / m, dest / "df_wiki_search" / m)

    ns = ",".join(str(n) for n in WIKI_TEXT_NS)
    keep = f"SELECT id FROM articles WHERE ns IN ({ns})"
    trim = f"""
        UPDATE articles SET raw_text = '';
        UPDATE articles SET body_text = '' WHERE ns NOT IN ({ns});
        DELETE FROM links WHERE from_id NOT IN ({keep});
        DELETE FROM categories WHERE article_id NOT IN ({keep});
    """
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp) / "wiki.db"
        shutil.copyfile(src_db, work)
        con = sqlite3.connect(work)
        con.executescript(trim)
        con.commit()
        con.execute("VACUUM")
        counts = {
            "pages": con.execute("SELECT COUNT(*) FROM articles").fetchone()[0],
            "indexed": con.execute("SELECT COUNT(*) FROM articles_fts_docsize").fetchone()[0],
            "with_text": con.execute(
                f"SELECT COUNT(*) FROM articles WHERE ns IN ({ns}) AND body_text <> ''").fetchone()[0],
        }
        con.close()
        raw = work.read_bytes()
    # mtime=0 keeps the bytes identical across rebuilds of the same source, so
    # re-vendoring an unchanged index does not add a new 14 MB blob to git.
    gz = gzip.compress(raw, 9, mtime=0)
    (dest / "wiki.db.gz").write_bytes(gz)

    version = re.search(r'__version__\s*=\s*"([^"]+)"',
                        (WIKI_REPO / "_version.py").read_text(encoding="utf-8"))
    manifest = {
        "package": "df-wiki-search",
        "version": version.group(1) if version else "unknown",
        "commit": git_rev(WIKI_REPO, tuple(WIKI_MODULES)),
        "vendored": dt.date.today().isoformat(),
        "modules": list(WIKI_MODULES),
        "index": {
            "file": "wiki.db.gz",
            "bytes_gzip": len(gz),
            "bytes_raw": len(raw),
            "sha256_gzip": hashlib.sha256(gz).hexdigest(),
            "source": src_db.name,
            "source_sha256": hashlib.sha256(src_db.read_bytes()).hexdigest(),
            "text_namespaces": list(WIKI_TEXT_NS),
            **counts,
        },
    }
    (dest / "manifest.json").write_text(_json.dumps(manifest, indent=1), encoding="utf-8")
    log(f"vendored df-wiki-search {manifest['version']} @ {manifest['commit']}: "
        f"{counts['pages']:,} pages, {counts['indexed']:,} indexed, "
        f"{counts['with_text']:,} with text")
    log(f"        index {len(raw)/1e6:.1f} MB -> {len(gz)/1e6:.1f} MB gzip")
    log(f"        -> {dest.relative_to(ROOT)}")


def vendor_legends() -> None:
    """Copy the Legends Codex's web/ folder into src/apps/legends/.

    The Codex is its own project (HANDOFF: "Legends is a product"). Its web/
    folder already holds df-legends-interpreter's legends_query.py, unmodified
    and pinned, and the world database built by its tools/build_world.py. This
    copies it as it is, records the Codex commit, and swaps its empty
    fonts.css for one that points at the portfolio's own font files.
    """
    import json as _json

    web = CODEX_REPO / "web"
    man = web / "vendor" / "manifest.json"
    if not man.is_file():
        sys.exit(f"{man} not found\n"
                 f"build the world first: python tools/build_world.py (in {CODEX_REPO})")

    dest = SRC / "apps" / "legends"
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(web, dest, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))

    faces = "".join(
        f"@font-face{{font-family:'Petrov Sans';font-weight:{w};font-display:swap;"
        f"src:url(../../fonts/PetrovSans-Trial-{n}.woff2) format('woff2')}}\n"
        for w, n in CODEX_FONTS)
    (dest / "fonts.css").write_text(
        "/* Written by build.py vendor-legends: the portfolio's own font files. */\n" + faces,
        encoding="utf-8")

    rev = git_rev(CODEX_REPO, ("web", "tools"))
    data = _json.loads(man.read_text(encoding="utf-8"))
    (dest / "SOURCE.json").write_text(_json.dumps({
        "codex_repo": "legends-codex", "codex_commit": rev,
        "vendored": dt.date.today().isoformat(),
        "query_layer_commit": data["query_layer"]["commit"],
        "world_sha256_gzip": data["world"]["sha256_gzip"],
    }, indent=1), encoding="utf-8")
    size = sum(f.stat().st_size for f in dest.rglob("*") if f.is_file())
    log(f"vendored Legends Codex @ {rev}: legends_query.py @ {data['query_layer']['commit']}, "
        f"world {data['world']['bytes_gzip']/1e6:.1f} MB gzip, {size/1e6:.1f} MB in all")
    log(f"        -> {dest.relative_to(ROOT)}")


def vendor_pyodide() -> None:
    """Download the pinned Pyodide runtime into vendor/ (outside src/).

    Not shipped by default: it is 12.2 MB on disk and takes the release zip
    from 1.9 MB to 7.7 MB, and releases are uploaded to Drive by hand. The app
    loads Pyodide from a CDN unless you deliberately switch it - see the note
    at the top of src/apps/gurps/app.js. Never tracked in git; this command
    reproduces the files exactly.
    """
    dest = VENDOR / "pyodide"
    dest.mkdir(parents=True, exist_ok=True)
    log(f"downloading Pyodide {PYODIDE_VERSION} from {PYODIDE_BASE}")
    total = 0
    for name in PYODIDE_FILES:
        target = dest / name
        if target.exists():
            total += target.stat().st_size
            log(f"  have  {name} ({target.stat().st_size/1048576:.2f} MB)")
            continue
        url = PYODIDE_BASE + name
        req = urllib.request.Request(url, headers={"User-Agent": "mvltt-build"})
        with urllib.request.urlopen(req, timeout=120) as r:
            data = r.read()
        target.write_bytes(data)
        total += len(data)
        log(f"  got   {name} ({len(data)/1048576:.2f} MB)")
    log(f"total   {total/1048576:.2f} MB in {dest.relative_to(ROOT)}")
    log("        outside src/, so it is NOT in the release by default")
    log("        to use it: copy to src/vendor/pyodide/ and repoint")
    log("        PYODIDE_URL in src/apps/gurps/app.js")


# ---------------------------------------------------------------- cli


def serve(port: int = 8800) -> None:
    """Serve the repo root so checks/layout.html can reach src/ and dist/."""
    import http.server
    import socketserver
    handler = lambda *a, **k: http.server.SimpleHTTPRequestHandler(
        *a, directory=str(ROOT), **k)
    log(f"serving {ROOT} on http://127.0.0.1:{port}")
    log(f"  site    http://127.0.0.1:{port}/src/index.html")
    log(f"  checks  http://127.0.0.1:{port}/checks/layout.html")
    log("  ctrl-c to stop")
    with socketserver.TCPServer(("127.0.0.1", port), handler) as httpd:
        httpd.serve_forever()


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", nargs="?", default="build",
                   choices=["build", "pages", "check", "verify-claims", "serve", "vendor-gurps",
                            "vendor-wiki", "vendor-legends", "vendor-pyodide"])
    p.add_argument("--version", type=int, help="version number (default: next)")
    p.add_argument("--label", help='parenthesised label, e.g. "mobile"')
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--out", type=Path, default=ROOT / "_site",
                   help="output folder for `pages` (default: _site/)")
    p.add_argument("--base-url", default=PAGES_URL,
                   help=f"where the `pages` site is served (default: {PAGES_URL})")
    a = p.parse_args()

    if a.command == "build":
        build(a.version, a.label, a.dry_run)
    elif a.command == "pages":
        pages(a.out.resolve(), a.base_url)
    elif a.command == "check":
        run_checks(SRC, built=False, label="source")
        log("")
        log("For the layout checks, which need a browser:")
        log("    python build.py serve   ->  http://127.0.0.1:8800/checks/layout.html")
    elif a.command == "verify-claims":
        verify_claims()
    elif a.command == "serve":
        serve()
    elif a.command == "vendor-gurps":
        vendor_gurps()
    elif a.command == "vendor-legends":
        vendor_legends()
    elif a.command == "vendor-wiki":
        vendor_wiki()
    elif a.command == "vendor-pyodide":
        vendor_pyodide()


if __name__ == "__main__":
    main()
