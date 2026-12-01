"""Claims on the page, and the sources that prove them (Tier 2, S6).

Every factual claim in src/index.html carries `data-claim="id"`. Its entry in
content/claims.json records the exact text the page shows, a `source` a person
can follow, and one or more `verify` steps a machine can re-run.

Two consumers:

  checks/static.py  `claims-sourced` - structure only, no other repos needed:
                    every claim slot is annotated, every annotation has an
                    entry, the text matches, numbers the source must produce
                    appear in the text, and nothing in claims.json is stale.

  build.py verify-claims - re-runs each `verify` step against the source
                    repositories on this machine (or GitHub, through `gh`).
                    A mismatch fails. A source that is not available is
                    reported as skipped, never as passed.

Stdlib only, like the rest of the build.
"""
from __future__ import annotations

import ast
import base64
import glob
import json
import os
import re
import shutil
import sqlite3
import subprocess
import zipfile
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CLAIMS = ROOT / "content" / "claims.json"

KINDS = {"sql", "lines", "files", "json-items", "npy-rows", "matches", "regex", "size",
         "gh-regex", "gh-tag", "sum", "check", "manual"}
COUNTING = {"sql", "lines", "files", "json-items", "npy-rows", "matches", "size", "sum"}

# ----------------------------------------------------------------- the page

INLINE = {"b", "i", "em", "code", "a", "q", "mark", "abbr"}   # no space around these
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link",
        "meta", "source", "track", "wbr"}


class _Node:
    __slots__ = ("tag", "attrs", "children", "parent")

    def __init__(self, tag, attrs, parent):
        self.tag, self.attrs, self.children, self.parent = tag, attrs, [], parent

    @property
    def classes(self):
        return set((self.attrs.get("class") or "").split())


class _Tree(HTMLParser):
    def __init__(self):
        super().__init__()
        self.root = _Node("#root", {}, None)
        self.cur = self.root

    def handle_starttag(self, tag, attrs):
        n = _Node(tag, dict(attrs), self.cur)
        self.cur.children.append(n)
        if tag not in VOID:
            self.cur = n

    def handle_startendtag(self, tag, attrs):
        self.cur.children.append(_Node(tag, dict(attrs), self.cur))

    def handle_endtag(self, tag):
        n = self.cur
        while n is not self.root and n.tag != tag:
            n = n.parent
        if n is not self.root:
            self.cur = n.parent

    def handle_data(self, data):
        self.cur.children.append(data)


def _text(node) -> str:
    """Visible text, with a space wherever a non-inline element starts or ends."""
    out = []

    def walk(n):
        for c in n.children:
            if isinstance(c, str):
                out.append(c)
            else:
                sep = c.tag not in INLINE
                if sep:
                    out.append(" ")
                walk(c)
                if sep:
                    out.append(" ")

    walk(node)
    return re.sub(r"\s+", " ", "".join(out)).strip()


def _walk(node):
    for c in node.children:
        if not isinstance(c, str):
            yield c
            yield from _walk(c)


def _ancestors(node):
    n = node.parent
    while n is not None:
        yield n
        n = n.parent


def page_claims(html: str):
    """Return (claims, unannotated_slots, loose_numbers).

    claims: {id: text}. Slots are the elements that hold claims by design
    (bullets, stat cells, demo notes...) - every one must be annotated, so a new
    bullet cannot slip in unsourced. Loose numbers are digits in a project or
    About section that sit outside any annotated element.
    """
    t = _Tree()
    t.feed(html)
    claims, dupes, slots, loose = {}, [], [], []
    for n in _walk(t.root):
        cid = n.attrs.get("data-claim")
        if cid:
            if cid in claims:
                dupes.append(cid)
            label = n.attrs.get("aria-label")
            claims[cid] = (label + " | " if label else "") + _text(n)
        if _is_slot(n) and not cid:
            slots.append(_describe(n))
    for sec in _walk(t.root):
        if sec.attrs.get("id") not in CLAIM_SECTIONS:
            continue
        for n in [sec, *_walk(sec)]:
            for c in n.children:
                if n.tag == "caption" or (n.tag == "th" and n.attrs.get("scope") == "col"):
                    continue   # table labels name the source and the metric; the rows are the claims
                if isinstance(c, str) and re.search(r"\d", c) and not ALLOWED_DIGITS.search(c):
                    if not n.attrs.get("data-claim") and not any(
                            a.attrs.get("data-claim") for a in _ancestors(n)):
                        loose.append(f"#{sec.attrs['id']}: {c.strip()[:60]!r}")
    return claims, dupes, slots, loose


CLAIM_SECTIONS = {"about", "work", "p1", "p2", "p3", "p4", "p5"}
ALLOWED_DIGITS = re.compile(r"^\s*P/0\d\b")   # the project numbers themselves


SLOT_CLASSES = {"psub", "chips", "demo-note", "flowcap", "flow", "rag-big"}


def _is_slot(n) -> bool:
    p = n.parent
    pc = p.classes if p is not None else set()
    c = n.classes
    if n.tag == "li" and p is not None and p.tag == "ul" and "bul" in pc:
        return True
    if n.tag == "div" and ("stats" in pc or "raggrid" in pc):
        return True
    if n.tag in {"p", "div"} and c & SLOT_CLASSES:
        return True
    if n.tag == "tr" and p is not None and p.tag == "tbody" and \
            p.parent is not None and "evals" in p.parent.classes:
        return True
    if n.tag == "p" and any("method" in a.classes for a in _ancestors(n)):
        return True
    return False


def _describe(n) -> str:
    sec = next((a.attrs["id"] for a in _ancestors(n) if a.tag in {"section", "header"}
                and a.attrs.get("id")), "?")
    cls = n.attrs.get("class", "")
    return f"#{sec} <{n.tag}{' class=' + repr(cls) if cls else ''}> {_text(n)[:50]!r}"


def load() -> dict:
    return json.loads(CLAIMS.read_text(encoding="utf-8"))


def numbers_in(text: str) -> set[str]:
    return {m.replace(",", "") for m in re.findall(r"\d[\d,]*(?:\.\d+)?", text)}


def structure_problems(html: str, data: dict) -> list[str]:
    """Everything static.py can say without touching another repository."""
    claims, dupes, slots, loose = page_claims(html)
    entries = data.get("claims", {})
    repos = data.get("repos", {})
    out = [f"duplicate data-claim {d!r}" for d in dupes]
    out += [f"unannotated claim slot {s}" for s in slots]
    out += [f"number outside any claim {s}" for s in loose]
    for cid, text in claims.items():
        e = entries.get(cid)
        if e is None:
            out.append(f"{cid}: on the page but not in content/claims.json")
            continue
        if e.get("text") != text:
            out.append(f"{cid}: text changed - update claims.json and re-check the source. "
                       f"Page now says: {text!r}")
        if not (e.get("source") or "").strip():
            out.append(f"{cid}: no source")
        steps = e.get("verify") or []
        if not steps:
            out.append(f"{cid}: no verify step (use kind 'manual' with a note if nothing can run)")
        for st in _flatten(steps):
            k = st.get("kind")
            if k not in KINDS:
                out.append(f"{cid}: unknown verify kind {k!r}")
            if st.get("repo") and st["repo"] not in repos:
                out.append(f"{cid}: repo {st['repo']!r} not in claims.json 'repos'")
            if k == "manual" and not (st.get("note") or "").strip():
                out.append(f"{cid}: a manual step needs a note saying how it was checked")
            if k in COUNTING and st.get("in_text", True) and "expect" in st:
                if str(st["expect"]).replace(",", "") not in numbers_in(text):
                    out.append(f"{cid}: the source must produce {st['expect']}, "
                               f"which the claim text does not show")
    for cid in entries:
        if cid not in claims:
            out.append(f"{cid}: in content/claims.json but no longer on the page (stale)")
    return out


def _flatten(steps):
    for st in steps:
        yield st
        if st.get("kind") == "sum":
            yield from _flatten([{**s, "in_text": False} for s in st.get("of", [])])


# -------------------------------------------------------------- verification

class Skip(Exception):
    """The source is not reachable from here. Reported, never counted as a pass."""


class NotRunnable(Exception):
    """A step a machine cannot re-run here: a manual note, or a static check."""


def _local(data, name) -> Path:
    env = "MVLTT_REPO_" + re.sub(r"\W", "_", name).upper()
    path = os.environ.get(env) or data["repos"][name].get("local")
    if not path or not Path(path).is_dir():
        raise Skip(f"{name} is not checked out here (set {env})")
    return Path(path)


def _gh(args: list[str]) -> str:
    if not shutil.which("gh"):
        raise Skip("gh is not installed")
    r = subprocess.run(["gh", "api", *args], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=30)
    if r.returncode != 0:
        raise Skip(f"gh api failed: {r.stderr.strip()[:120]}")
    return r.stdout


def _npy_rows(f) -> int:
    f.read(6)
    ver = f.read(2)
    hl = int.from_bytes(f.read(2 if ver[0] == 1 else 4), "little")
    return ast.literal_eval(f.read(hl).decode("latin1"))["shape"][0]


def run_step(data: dict, st: dict):
    """Return the value a step produces (int) or True for a match."""
    k = st["kind"]
    if k == "manual":
        raise NotRunnable(st["note"])
    if k == "check":
        raise NotRunnable(f"enforced by the static check '{st['id']}' on every build")
    if k == "sum":
        return sum(run_step(data, s) for s in st["of"])
    if k in {"gh-regex", "gh-tag"}:
        slug = data["repos"][st["repo"]]["github"]
        if k == "gh-tag":
            sha = json.loads(_gh([f"repos/{slug}/git/refs/tags/{st['tag']}"]))["object"]["sha"]
            date = json.loads(_gh([f"repos/{slug}/commits/{sha}"]))["commit"]["committer"]["date"]
            if st.get("year") and not date.startswith(str(st["year"])):
                raise AssertionError(f"tag {st['tag']} is dated {date}, not {st['year']}")
            return True
        body = base64.b64decode(json.loads(_gh([f"repos/{slug}/contents/{st['path']}"]))["content"])
        text = body.decode("utf-8", "replace")
        if not re.search(st["pattern"], text, re.M):
            raise AssertionError(f"{st['path']} no longer matches /{st['pattern']}/")
        return True
    repo = _local(data, st["repo"])
    if k == "sql":
        db = repo / st["db"]
        if not db.is_file():
            raise Skip(f"{db} not found")
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        try:
            return con.execute(st["query"]).fetchone()[0]
        finally:
            con.close()
    if k in {"lines", "files", "json-items"}:
        files = sorted(glob.glob(str(repo / st["glob"])))
        if not files:
            raise AssertionError(f"nothing matches {st['glob']}")
        if k == "files":
            return len(files)
        if k == "json-items":
            return sum(len(json.load(open(f, encoding="utf-8"))) for f in files)
        return sum(sum(1 for _ in open(f, encoding="utf-8")) for f in files)
    if k == "matches":
        text = (repo / st["path"]).read_text(encoding="utf-8", errors="replace")
        return len(re.findall(st["pattern"], text, re.M))
    if k == "npy-rows":
        path = repo / st["path"]
        if st.get("member"):
            with zipfile.ZipFile(path) as z, z.open(st["member"]) as f:
                return _npy_rows(f)
        with open(path, "rb") as f:
            return _npy_rows(f)
    if k == "size":
        return (repo / st["path"]).stat().st_size
    if k == "regex":
        text = (repo / st["path"]).read_text(encoding="utf-8", errors="replace")
        if not re.search(st["pattern"], text, re.M):
            raise AssertionError(f"{st['path']} no longer matches /{st['pattern']}/")
        return True
    raise AssertionError(f"unknown kind {k}")


def head(data, name) -> str:
    try:
        repo = _local(data, name)
    except Skip:
        return "github"
    r = subprocess.run(["git", "-C", str(repo), "rev-parse", "--short", "HEAD"],
                       capture_output=True, text=True)
    return r.stdout.strip() or "?"


def verify(data: dict, log=print) -> dict:
    """Re-run every step. Returns counts: ok, failed, unavailable, manual."""
    n = {"ok": 0, "failed": 0, "unavailable": 0, "manual": 0}
    for cid, e in data["claims"].items():
        for st in e["verify"]:
            label = st["kind"] + (f" {st['repo']}" if st.get("repo") else "")
            try:
                got = run_step(data, st)
                if "expect" in st and got != st["expect"]:
                    raise AssertionError(f"expected {st['expect']}, source says {got}")
                n["ok"] += 1
                shown = "" if got is True else f" = {got:,}" if isinstance(got, int) else f" = {got}"
                log(f"  ok    {cid:22} {label}{shown}")
            except NotRunnable as s:
                n["manual"] += 1
                log(f"  note  {cid:22} {label}: {s}")
            except Skip as s:
                n["unavailable"] += 1
                log(f"  skip  {cid:22} {label}: {s}")
            except (AssertionError, OSError, sqlite3.Error, KeyError, ValueError) as x:
                n["failed"] += 1
                log(f"  FAIL  {cid:22} {label}: {x}")
    return n
