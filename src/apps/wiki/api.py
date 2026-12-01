"""Bridge between the demo's web UI and df-wiki-search, running in Pyodide.

The UI asks for /api/search, /api/article, /api/info, /api/suggest and
/api/random. Search and article retrieval are answered by the project's own
`search.py`, vendored unmodified, against the project's own FTS5 index. Ranking,
query escaping, namespace prefixes, redirects and every error message come from
there.

What this file adds is only what the UI needs and the library does not expose:
per-namespace hit counts (facets), the version timeline of an article, its
categories and links, title suggestions, a random page, and the strata layout.
Those are plain SQL over the same database. If something here starts
re-ranking or re-parsing queries, it is a bug.
"""
from __future__ import annotations

import json
import random as _random
import sys

sys.path.insert(0, "/vendor/df_wiki_search")

import schema  # noqa: E402
import search  # noqa: E402

DB = "/data/wiki.db"
conn = search.open_index(DB)

# Presentation only: how the namespaces are drawn as rock strata, newest on top.
STRATA = [
    (116, "surface", "The current game"),
    (0, "topsoil", "Unversioned pages"),
    (1000, "vein", "The Masterwork mod"),
    (114, "shallow", "2012 release"),
    (112, "deep", "Version 0.31"),
    (106, "deeper", "Version 0.28 / 40d"),
    (110, "bedrock", "The 2D original"),
    (14, "deposit", "Category pages"),
    (102, "deposit", "Third-party tools"),
    (104, "deposit", "Modding"),
    (100, "deposit", "Bloodline game"),
    (12, "deposit", "Help pages"),
]
VERSION_NS = (116, 0, 1000, 114, 112, 106, 110)   # where one article can recur


class ApiError(Exception):
    pass


def _ok(body) -> str:
    return json.dumps({"status": 200, "body": body})


def _err(msg, status=400) -> str:
    return json.dumps({"status": status, "body": {"error": msg}})


# ----------------------------------------------------------------- endpoints

def info(manifest_json: str) -> dict:
    meta = search.build_info(conn)
    rows = {r["name"]: r for r in meta.pop("namespaces")}
    meta["strata"] = [
        {"id": ns, "name": schema.NS_NAMES[ns], "kind": kind, "blurb": blurb,
         "rows": rows.get(schema.NS_NAMES[ns], {}).get("rows", 0),
         "indexed": rows.get(schema.NS_NAMES[ns], {}).get("indexed", 0) or 0,
         "default": ns in schema.DEFAULT_NS}
        for ns, kind, blurb in STRATA
    ]
    man = json.loads(manifest_json)
    meta["server_version"] = f"{man['version']} @ {man['commit']}"
    meta["text_namespaces"] = [schema.NS_NAMES[n] for n in man["index"]["text_namespaces"]]
    return meta


def _scope(ns_param):
    if not ns_param:
        return None
    names = [n.strip() for n in ns_param.split(",") if n.strip()]
    if any(n.lower() == "all" for n in names):
        return "all"
    return search.resolve_namespaces(names)


def _facets(match: str) -> dict:
    """Hits per namespace for the expression search.py built, across all of them."""
    rows = conn.execute("""
        SELECT a.ns_name, COUNT(*)
        FROM articles_fts f JOIN articles a ON f.rowid = a.id
        WHERE articles_fts MATCH ? GROUP BY a.ns""", (match,)).fetchall()
    return {name: n for name, n in rows}


def do_search(p: dict) -> dict:
    q = (p.get("q") or "").strip()
    if not q:
        raise ApiError("type something to search for")
    res = search.search(
        conn, q,
        namespaces=_scope(p.get("ns")),
        limit=max(1, min(50, int(p.get("limit") or 20))),
        offset=max(0, int(p.get("offset") or 0)),
        advanced=(p.get("advanced") or "") in ("1", "true", "yes"),
    )
    res["facets"] = _facets(res["match_expression"])
    return res


def _strata_of(base_title: str, current: str) -> list:
    ids = ",".join(str(n) for n in VERSION_NS)
    rows = conn.execute(f"""
        SELECT full_title, ns_name, last_modified FROM articles
        WHERE lower(base_title) = lower(?) AND ns IN ({ids}) AND is_redirect = 0
        ORDER BY CASE ns {" ".join(f"WHEN {n} THEN {i}" for i, n in enumerate(VERSION_NS))} END
    """, (base_title,)).fetchall()
    return [{"title": t, "namespace": n, "last_modified": m, "current": t == current}
            for t, n, m in rows]


def do_article(p: dict) -> dict:
    a = search.read_article(conn, p.get("title") or "")
    aid, ns, base = conn.execute(
        "SELECT id, ns, base_title FROM articles WHERE full_title = ?", (a["title"],)).fetchone()
    a["categories"] = [c for (c,) in conn.execute(
        "SELECT category FROM categories WHERE article_id = ? ORDER BY category", (aid,))]
    a["links"] = sorted({t.replace("_", " ").strip().lower() for (t,) in conn.execute(
        "SELECT target FROM links WHERE from_id = ?", (aid,))})
    a["backlinks"] = [t for (t,) in conn.execute("""
        SELECT DISTINCT a.full_title FROM links l JOIN articles a ON a.id = l.from_id
        WHERE a.ns = ? AND lower(replace(l.target, '_', ' ')) = lower(?)
        ORDER BY a.full_title LIMIT 40""", (ns, base))]
    a["strata"] = _strata_of(base, a["title"])
    a["text_bundled"] = ns in schema.DEFAULT_NS
    return a


PRI = "CASE ns WHEN 116 THEN 0 WHEN 0 THEN 1 WHEN 1000 THEN 2 ELSE 3 END"


def do_suggest(p: dict) -> dict:
    q = (p.get("q") or "").strip()
    if len(q) < 2:
        return {"titles": []}
    rows = conn.execute(f"""
        SELECT full_title, ns_name FROM articles
        WHERE lower(base_title) LIKE lower(?) ESCAPE '\\' AND is_redirect = 0
          AND id IN (SELECT id FROM articles_fts_docsize)
        ORDER BY {PRI}, length(base_title) LIMIT 8""",
        (q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%",)).fetchall()
    return {"titles": [{"title": t, "namespace": n} for t, n in rows]}


def do_random(p: dict) -> dict:
    ids = ",".join(str(n) for n in sorted(schema.DEFAULT_NS))
    n = conn.execute(f"""SELECT COUNT(*) FROM articles WHERE ns IN ({ids})
        AND id IN (SELECT id FROM articles_fts_docsize)""").fetchone()[0]
    row = conn.execute(f"""SELECT full_title FROM articles WHERE ns IN ({ids})
        AND id IN (SELECT id FROM articles_fts_docsize)
        LIMIT 1 OFFSET ?""", (_random.randrange(n),)).fetchone() if n else None
    return {"title": row[0] if row else None}


ROUTES = {"/api/search": do_search, "/api/article": do_article,
          "/api/suggest": do_suggest, "/api/random": do_random}


def handle(path: str, params_json: str, manifest_json: str) -> str:
    """One entry point for every UI request. Returns {status, body} as JSON."""
    try:
        if path == "/api/info":
            return _ok(info(manifest_json))
        route = ROUTES.get(path)
        if route is None:
            return _err(f"no endpoint {path}", 404)
        return _ok(route(json.loads(params_json)))
    except (search.SearchError, ApiError) as e:
        return _err(str(e))
    except search.IndexUnavailable as e:
        return _err(str(e), 503)
