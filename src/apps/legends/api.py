"""Bridge between the Codex UI and df-legends-interpreter's query layer, in Pyodide.

Figure, entity and site records, timelines, relationships, wars, members and
event cards come from `legends_query.py`, vendored unmodified. Every call made
to it is recorded and returned with the answer, so the page can show exactly
which function produced what it displays.

What this file adds is only what the query layer does not offer and a browsing
UI needs: browsing lists with filters, names for the ids inside event cards,
the map's site positions, the events-per-year strip and the live invariant
checks in the ledger. Those are plain SQL over the same database, and the page
labels them as "bridge" rather than as the project's code.
"""
from __future__ import annotations

import json
import sqlite3
import sys

sys.path.insert(0, "/vendor")

import legends_query as lq  # noqa: E402

conn = sqlite3.connect("file:/data/world.db?mode=ro", uri=True)
conn.row_factory = sqlite3.Row
PER = 25
_calls: list[dict] = []


def q(fn, *args, **kwargs):
    """Call a legends_query function and record the call for the page."""
    shown = {k: v for k, v in kwargs.items() if v is not None}
    _calls.append({"fn": fn.__name__, "args": list(args), "kwargs": shown, "src": "legends_query"})
    return fn(conn, *args, **kwargs)


def sql(label, query, params=()):
    """Bridge SQL - recorded too, and marked as not the project's code."""
    _calls.append({"fn": label, "args": [], "kwargs": {}, "src": "bridge"})
    return [dict(r) for r in conn.execute(query, params)]


def one(query, params=()):
    r = conn.execute(query, params).fetchone()
    return r[0] if r else None


# ----------------------------------------------------------------- resolving

def names(refs):
    """{(ref_type, id): label} for event participants."""
    out = {}
    by = {}
    for t, i in refs:
        by.setdefault(t, set()).add(i)
    table = {"hf": ("historical_figures", "name, race_name AS extra"),
             "site": ("sites", "name, type AS extra"),
             "entity": ("entities", "name, coalesce(race,'') || ' ' || coalesce(type,'') AS extra")}
    for t, ids in by.items():
        if t not in table or not ids:
            continue
        tab, cols = table[t]
        marks = ",".join("?" * len(ids))
        for r in conn.execute(f"SELECT id, {cols} FROM {tab} WHERE id IN ({marks})", tuple(ids)):
            label = r["name"] or (f"{r['extra'].strip()} ({t} {r['id']})" if r["extra"] else f"{t} {r['id']}")
            out[(t, r["id"])] = {"name": label, "extra": (r["extra"] or "").strip()}
    return out


def cards(event_ids):
    """Event cards from the query layer, with every participant named."""
    evs = q(lq.get_events, list(event_ids))
    refs = {(p["ref_type"], p["ref_id"]) for e in evs for p in e["participants"]}
    refs |= {("site", e["site_id"]) for e in evs if e.get("site_id") is not None}
    nm = names(refs)
    for e in evs:
        e["participants"] = [
            {**p, **nm.get((p["ref_type"], p["ref_id"]), {"name": None, "extra": ""})}
            for p in e["participants"] if p["ref_type"] in ("hf", "site", "entity")
        ]
        if e.get("site_id") is not None:
            e["site"] = nm.get(("site", e["site_id"]), {}).get("name")
    return evs


def chronicle(page):
    """A paged timeline from the query layer, turned into named event cards."""
    ids = [r["id"] for r in page["items"]]
    by_id = {c["id"]: c for c in cards(ids)}
    page["items"] = [{**r, **by_id.get(r["id"], {})} for r in page["items"]]
    return page


# ------------------------------------------------------------------- records

def figure(hf_id, offset=0):
    f = q(lq.get_figure, hf_id)
    if f is None:
        raise LookupError(f"no figure {hf_id}")
    f["relationships"] = q(lq.get_figure_relationships, hf_id)
    f["kin"] = sql("bridge: kin, named", """
        SELECT l.link_type AS rel, l.other_hf_id AS id, o.name
        FROM figure_figure_links l JOIN historical_figures o ON o.id = l.other_hf_id
        WHERE l.hf_id = ? AND l.link_type <> 'deity'
        ORDER BY CASE l.link_type WHEN 'mother' THEN 0 WHEN 'father' THEN 1
                 WHEN 'spouse' THEN 2 WHEN 'child' THEN 3 ELSE 4 END, o.id LIMIT 40""", (hf_id,))
    f["links"] = sql("bridge: entity links, named", """
        SELECT DISTINCT l.link_category AS cat, l.link_detail AS rel, l.entity_id AS id,
               e.name, e.type, e.race
        FROM figure_entity_links l JOIN entities e ON e.id = l.entity_id
        WHERE l.hf_id = ? ORDER BY l.link_category, l.link_detail LIMIT 40""", (hf_id,))
    for p in f["positions_held"]:
        p["entity"] = (q(lq.get_entity, p["entity_id"]) or {}).get("display_name")
    f["timeline"] = chronicle(q(lq.get_figure_timeline, hf_id, limit=PER, offset=offset))
    return f


def site(site_id, offset=0):
    s = q(lq.get_site, site_id)
    if s is None:
        raise LookupError(f"no site {site_id}")
    if s.get("owner_entity_id") is not None:
        s["owner"] = (q(lq.get_entity, s["owner_entity_id"]) or {}).get("display_name")
    s["timeline"] = chronicle(q(lq.get_site_timeline, site_id, limit=PER, offset=offset))
    return s


def entity(entity_id, offset=0):
    e = q(lq.get_entity, entity_id)
    if e is None:
        raise LookupError(f"no entity {entity_id}")
    e["wars"] = q(lq.get_entity_wars, entity_id)["wars"]
    e["members"] = q(lq.get_entity_members, entity_id, category="affiliation", limit=12)
    e["sites"] = sql("bridge: sites held", """
        SELECT id, name, type FROM sites WHERE civ_id = ? OR cur_owner_id = ?
        ORDER BY id LIMIT 30""", (entity_id, entity_id))
    e["timeline"] = chronicle(q(lq.get_entity_timeline, entity_id, limit=PER, offset=offset))
    return e


# --------------------------------------------------------------------- lists

FACETS = {
    "fig": ("race_name", "historical_figures"),
    "site": ("type", "sites"),
    "civ": ("type", "entities"),
    "event": ("coalesce(type_label, type_token)", "historical_events"),
}


def facets(kind):
    col, tab = FACETS[kind]
    return sql(f"bridge: {kind} facets", f"""
        SELECT {col} AS v, COUNT(*) AS n FROM {tab} WHERE {col} IS NOT NULL
        GROUP BY v ORDER BY n DESC LIMIT 24""")


def listing(kind, text="", facet="", page=1, years=None):
    offset = (max(1, int(page)) - 1) * PER
    if kind == "event":
        where, params = ["1=1"], []
        if facet:
            where.append("coalesce(type_label, type_token) = ?"); params.append(facet)
        if years:
            where.append("year >= ? AND year < ?"); params += list(years)
        w = " AND ".join(where)
        total = one(f"SELECT COUNT(*) FROM historical_events WHERE {w}", params)
        ids = [r["id"] for r in sql("bridge: events by year", f"""
            SELECT id FROM historical_events WHERE {w} ORDER BY year, id LIMIT ? OFFSET ?""",
            (*params, PER, offset))]
        return {"total": total, "offset": offset, "items": cards(ids)}

    if not facet:
        # The project's own name search, exactly as its MCP server uses it.
        k = {"fig": "figure", "site": "site", "civ": "entity"}[kind]
        res = q(lq.search_world, text or "", kinds=[k], limit=PER, offset=offset)
        page_ = res[{"figure": "figures", "site": "sites", "entity": "entities"}[k]]
        return {"total": page_["total"], "offset": offset, "items": page_["items"]}

    col, tab = FACETS[kind]
    cols = {"fig": "id, name, race_name AS race, being_kind", "site": "id, name, type",
            "civ": "id, name, type, race"}[kind]
    like = f"%{(text or '').lower()}%"
    total = one(f"SELECT COUNT(*) FROM {tab} WHERE {col} = ? AND lower(coalesce(name,'')) LIKE ?",
                (facet, like))
    items = sql(f"bridge: {kind} filtered", f"""
        SELECT {cols} FROM {tab} WHERE {col} = ? AND lower(coalesce(name,'')) LIKE ?
        ORDER BY (name IS NULL OR name = ''), id LIMIT ? OFFSET ?""", (facet, like, PER, offset))
    return {"total": total, "offset": offset, "items": items}


# -------------------------------------------------------------- world chrome

def world():
    meta = dict(conn.execute("SELECT key, value FROM _meta"))
    counts = {k: one(f"SELECT COUNT(*) FROM {t}") for k, t in (
        ("figures", "historical_figures"), ("sites", "sites"),
        ("entities", "entities"), ("events", "historical_events"))}
    years = conn.execute("SELECT MIN(year), MAX(year) FROM historical_events").fetchone()
    sites = sql("bridge: map sites", """
        SELECT s.id, s.name, s.type, s.coord_x AS x, s.coord_y AS y,
               coalesce(s.cur_owner_id, s.civ_id) AS owner, e.race AS owner_race
        FROM sites s LEFT JOIN entities e ON e.id = coalesce(s.cur_owner_id, s.civ_id)
        WHERE s.coord_x IS NOT NULL""")
    strip = sql("bridge: events per 5 years", """
        SELECT (year / 5) * 5 AS y, coalesce(type_label, type_token) AS label, COUNT(*) AS n
        FROM historical_events GROUP BY y, label""")
    star = one("""SELECT f.id FROM historical_figures f JOIN event_participants p
                  ON p.ref_type = 'hf' AND p.ref_id = f.id WHERE f.race_name = 'dwarf'
                  GROUP BY f.id ORDER BY COUNT(*) DESC LIMIT 1""")
    return {"meta": meta, "counts": counts, "years": list(years), "sites": sites,
            "strip": strip, "star": star, "ledger": ledger()}


def ledger():
    """The parser's invariants, re-checked live against the shipped database."""
    checks = [
        ("Every figure participant names a real figure",
         """SELECT COUNT(*) FROM event_participants p LEFT JOIN historical_figures f
            ON f.id = p.ref_id WHERE p.ref_type = 'hf' AND f.id IS NULL""",
         "SELECT COUNT(*) FROM event_participants WHERE ref_type = 'hf'"),
        ("Every site participant names a real site",
         """SELECT COUNT(*) FROM event_participants p LEFT JOIN sites s
            ON s.id = p.ref_id WHERE p.ref_type = 'site' AND s.id IS NULL""",
         "SELECT COUNT(*) FROM event_participants WHERE ref_type = 'site'"),
        ("No −1 sentinel ids in participant links",
         "SELECT COUNT(*) FROM event_participants WHERE ref_id < 0",
         "SELECT COUNT(*) FROM event_participants"),
        ("Every office tenure names a real figure",
         """SELECT COUNT(*) FROM entity_position_tenures t LEFT JOIN historical_figures f
            ON f.id = t.hf_id WHERE f.id IS NULL""",
         "SELECT COUNT(*) FROM entity_position_tenures"),
        ("No death year on a figure with no recorded death",
         """SELECT COUNT(*) FROM historical_figures
            WHERE death_year IS NOT NULL AND NOT death_year_known""",
         "SELECT COUNT(*) FROM historical_figures"),
    ]
    out = []
    for label, bad, of in checks:
        _calls.append({"fn": "bridge: ledger check", "args": [], "kwargs": {}, "src": "bridge"})
        out.append({"label": label, "bad": one(bad), "of": one(of)})
    return out


# ------------------------------------------------------------------- entry

ROUTES = {"world": world, "facets": facets, "list": listing,
          "fig": figure, "site": site, "civ": entity}


def handle(route: str, args_json: str) -> str:
    _calls.clear()
    try:
        body = ROUTES[route](**json.loads(args_json))
        return json.dumps({"ok": True, "body": body, "calls": list(_calls)}, default=str)
    except LookupError as e:
        return json.dumps({"ok": False, "error": str(e), "calls": list(_calls)})
