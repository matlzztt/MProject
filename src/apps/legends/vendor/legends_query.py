"""
legends_query.py — Phase 2 query layer over the Phase 1 SQLite schema.

Pure functions: each takes an open sqlite3.Connection and returns plain dicts.
No MCP dependency here, so it is unit-testable on its own. The MCP server
(`legends_mcp_v2.py`) is a thin wrapper around these.

Design contract (fixes for Part I findings):
  • Every list-returning function uses a pagination ENVELOPE and never dumps
    unbounded rows (fixes the 995-row entity dump / context overflow).
  • Relationship/member counts are CATEGORY-SPLIT and DEDUPED
    (fixes "member_count counts enemies").
  • Leadership resolves from entity_position_tenures, governance-only
    (fixes "leaders" that were prisoners/enemies).
  • "Wars" (entity-vs-entity) and "enemies" (figure-vs-entity) are DISTINCT
    tools with documented definitions (fixes the two contradictory tools).
  • NULL sentinels never surface; lifespans/coords render as human phrases
    (fixes "Died: -1" and post-death phantom events).
"""

from __future__ import annotations
import sqlite3
from typing import Optional

DEFAULT_LIMIT = 25
MAX_LIMIT = 100


# ── helpers ──────────────────────────────────────────────────────────────────
def _conn(db_path: str) -> sqlite3.Connection:
    c = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    c.row_factory = sqlite3.Row
    return c


def _clamp(limit: Optional[int], offset: Optional[int]) -> tuple[int, int]:
    limit = DEFAULT_LIMIT if limit is None else max(1, min(int(limit), MAX_LIMIT))
    offset = 0 if offset is None else max(0, int(offset))
    return limit, offset


def _page(conn, select_expr, from_where, params, order, limit, offset, count_only):
    """Return a pagination envelope. `from_where` includes 'FROM ... [WHERE ...]'."""
    total = conn.execute(f"SELECT COUNT(*) {from_where}", params).fetchone()[0]
    if count_only:
        return {"total": total, "limit": 0, "offset": 0, "has_more": False, "items": []}
    limit, offset = _clamp(limit, offset)
    rows = conn.execute(
        f"SELECT {select_expr} {from_where} {order} LIMIT ? OFFSET ?",
        (*params, limit, offset),
    ).fetchall()
    items = [dict(r) for r in rows]
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "has_more": offset + len(items) < total,
        "items": items,
    }


def _lifespan(birth, death, death_known) -> str:
    b = f"b. {birth}" if birth is not None else "birth unknown"
    if death_known and death is not None:
        return f"{b} – d. {death}"
    return f"{b} – no recorded death"


def _coords(x, y) -> Optional[str]:
    return f"({x}, {y})" if x is not None and y is not None else None


def _entity_label(name, etype, race, eid) -> str:
    """Best human label for an entity. Real name if present; else a race+type
    descriptor (e.g. 'goblin civilization') so unnamed groups don't render as
    a bare id; else 'entity N' as a last resort."""
    if name:
        return name
    desc = " ".join(b for b in (race, etype) if b)
    return f"{desc} (entity {eid})" if desc else f"entity {eid}"


# ── search & events ──────────────────────────────────────────────────────────
def search_world(conn, name_query, kinds=None, limit=None, offset=None):
    """Grouped, capped name search across figures / entities / sites.
    Returns per-kind envelopes so a broad query can never flood the context."""
    like = f"%{name_query.lower()}%"
    want = set(kinds) if kinds else {"figure", "entity", "site"}
    out = {}
    if "figure" in want:
        out["figures"] = _page(
            conn, "id, name, race_name AS race, being_kind",
            "FROM historical_figures WHERE lower(name) LIKE ?",
            (like,), "ORDER BY id", limit, offset, False)
    if "entity" in want:
        out["entities"] = _page(
            conn, "id, name, type, race",
            "FROM entities WHERE lower(name) LIKE ?",
            (like,), "ORDER BY id", limit, offset, False)
    if "site" in want:
        out["sites"] = _page(
            conn, "id, name, type",
            "FROM sites WHERE lower(name) LIKE ?",
            (like,), "ORDER BY id", limit, offset, False)
    return out


def get_events(conn, event_ids):
    """Event cards with humanized label + resolved participants. No sentinel echoes."""
    result = []
    for eid in event_ids:
        ev = conn.execute(
            "SELECT id, year, type_token, type_label, site_id, coord_x, coord_y "
            "FROM historical_events WHERE id=?", (eid,)).fetchone()
        if ev is None:
            continue
        parts = conn.execute(
            "SELECT role, ref_type, ref_id FROM event_participants WHERE event_id=?",
            (eid,)).fetchall()
        card = {
            "id": ev["id"], "year": ev["year"],
            "label": ev["type_label"] or ev["type_token"],
            "type": ev["type_token"],
            "participants": [dict(p) for p in parts],
        }
        loc = _coords(ev["coord_x"], ev["coord_y"])
        if loc:
            card["coords"] = loc
        if ev["site_id"] is not None:
            card["site_id"] = ev["site_id"]
        result.append(card)
    return result


# ── figures ──────────────────────────────────────────────────────────────────
def get_figure(conn, hf_id):
    """Identity card: null-safe lifespan, humanized race/kind, affiliation summary."""
    f = conn.execute(
        "SELECT id,name,race_name,race_token,being_kind,caste,birth_year,"
        "death_year,death_year_known FROM historical_figures WHERE id=?",
        (hf_id,)).fetchone()
    if f is None:
        return None
    # affiliation summary (category-split, deduped)
    cats = conn.execute(
        "SELECT link_category, COUNT(DISTINCT entity_id||'/'||link_detail) n "
        "FROM figure_entity_links WHERE hf_id=? GROUP BY link_category",
        (hf_id,)).fetchall()
    spheres = [r["sphere"] for r in conn.execute(
        "SELECT sphere FROM figure_spheres WHERE hf_id=?", (hf_id,))]
    tenures = conn.execute(
        "SELECT entity_id, position_name, start_year, end_year "
        "FROM entity_position_tenures WHERE hf_id=? ORDER BY start_year", (hf_id,)).fetchall()
    return {
        "id": f["id"], "name": f["name"],
        "race": f["race_name"] or f["race_token"],
        "being_kind": f["being_kind"], "caste": f["caste"],
        "lifespan": _lifespan(f["birth_year"], f["death_year"], f["death_year_known"]),
        "affiliations": {r["link_category"]: r["n"] for r in cats},
        "spheres": spheres,
        "positions_held": [dict(t) for t in tenures],
    }


def get_figure_timeline(conn, hf_id, limit=None, offset=None,
                        start_year=None, end_year=None, count_only=False):
    """Events where the figure is a participant (via event_participants). Paginated."""
    where = ("FROM historical_events e JOIN event_participants p ON p.event_id=e.id "
             "WHERE p.ref_type='hf' AND p.ref_id=?")
    params = [hf_id]
    if start_year is not None:
        where += " AND e.year>=?"; params.append(start_year)
    if end_year is not None:
        where += " AND e.year<=?"; params.append(end_year)
    return _page(
        conn,
        "DISTINCT e.id, e.year, COALESCE(e.type_label,e.type_token) AS label, p.role",
        where, tuple(params), "ORDER BY e.year, e.id", limit, offset, count_only)


def get_figure_relationships(conn, hf_id, kind="all"):
    """family/deity (figure_figure_links) and social/reputation (figure_relationships),
    both populated. kind ∈ {family, social, all}."""
    out = {}
    if kind in ("family", "all"):
        fam = conn.execute(
            "SELECT link_type, COUNT(*) n FROM figure_figure_links "
            "WHERE hf_id=? GROUP BY link_type ORDER BY n DESC", (hf_id,)).fetchall()
        out["family"] = {r["link_type"]: r["n"] for r in fam}
    if kind in ("social", "all"):
        soc = conn.execute(
            "SELECT relationship, COUNT(*) n FROM figure_relationships "
            "WHERE source_hf=? OR target_hf=? GROUP BY relationship ORDER BY n DESC",
            (hf_id, hf_id)).fetchall()
        out["social"] = {r["relationship"]: r["n"] for r in soc}
    return out


# ── entities ─────────────────────────────────────────────────────────────────
def get_entity(conn, entity_id):
    """Summary card: type/race + per-CATEGORY member counts + current leaders.
    Never dumps the full member list (use get_entity_members for that)."""
    e = conn.execute(
        "SELECT id,name,type,race FROM entities WHERE id=?", (entity_id,)).fetchone()
    if e is None:
        return None
    breakdown = conn.execute(
        "SELECT link_category, link_detail, COUNT(DISTINCT hf_id) n "
        "FROM figure_entity_links WHERE entity_id=? "
        "GROUP BY link_category, link_detail", (entity_id,)).fetchall()
    counts = {}
    for r in breakdown:
        counts.setdefault(r["link_category"], {})[r["link_detail"]] = r["n"]
    # current leaders = ongoing tenures (end_year IS NULL), now name-resolved
    leaders = conn.execute(
        "SELECT t.hf_id, f.name, t.position_name, t.start_year "
        "FROM entity_position_tenures t LEFT JOIN historical_figures f ON f.id=t.hf_id "
        "WHERE t.entity_id=? AND t.end_year IS NULL ORDER BY t.position_name", (entity_id,)).fetchall()
    n_sites = conn.execute(
        "SELECT COUNT(*) FROM sites WHERE civ_id=? OR cur_owner_id=?",
        (entity_id, entity_id)).fetchone()[0]
    n_wars = conn.execute(
        "SELECT COUNT(*) FROM event_collections WHERE type='war' AND "
        "(aggressor_entity_id=? OR defender_entity_id=?)",
        (entity_id, entity_id)).fetchone()[0]
    # distinct enemy *civilizations* (from wars) — separate from opposition figures
    n_enemy_ent = conn.execute(
        "SELECT COUNT(DISTINCT CASE WHEN aggressor_entity_id=? THEN defender_entity_id "
        "ELSE aggressor_entity_id END) FROM event_collections WHERE type='war' AND "
        "(aggressor_entity_id=? OR defender_entity_id=?)",
        (entity_id, entity_id, entity_id)).fetchone()[0]
    return {
        "id": e["id"], "name": e["name"],
        "display_name": _entity_label(e["name"], e["type"], e["race"], e["id"]),
        "type": e["type"], "race": e["race"],
        "member_counts": counts,          # {affiliation:{member:n,...}, custody:{...}, opposition:{enemy:n}}
        "current_leaders": [dict(l) for l in leaders],
        "site_count": n_sites,
        "war_count": n_wars,               # number of wars (entity-vs-entity)
        "enemy_entity_count": n_enemy_ent, # distinct rival civilizations warred with
    }


def get_entity_members(conn, entity_id, category=None, limit=None, offset=None, count_only=False):
    """Paginated drill-down into the member list, optionally filtered by category."""
    where = "FROM figure_entity_links l JOIN historical_figures f ON f.id=l.hf_id WHERE l.entity_id=?"
    params = [entity_id]
    if category:
        where += " AND l.link_category=?"; params.append(category)
    return _page(
        conn, "DISTINCT l.hf_id, f.name, l.link_category, l.link_detail",
        where, tuple(params), "ORDER BY l.hf_id", limit, offset, count_only)


def get_entity_leadership_at_year(conn, entity_id, year):
    """Governance holders whose tenure covers `year`. Empty if none — never affiliates."""
    rows = conn.execute(
        "SELECT t.hf_id, f.name, t.position_name, t.start_year, t.end_year "
        "FROM entity_position_tenures t JOIN historical_figures f ON f.id=t.hf_id "
        "WHERE t.entity_id=? "
        "AND (t.start_year IS NULL OR t.start_year<=?) "
        "AND (t.end_year   IS NULL OR t.end_year  >=?) "
        "ORDER BY t.position_name", (entity_id, year, year)).fetchall()
    return {"entity_id": entity_id, "year": year,
            "leaders": [dict(r) for r in rows]}


def get_entity_timeline(conn, entity_id, limit=None, offset=None,
                        start_year=None, end_year=None, count_only=False):
    """Events involving the entity (via event_participants). No sentinel year-range echo."""
    where = ("FROM historical_events e JOIN event_participants p ON p.event_id=e.id "
             "WHERE p.ref_type='entity' AND p.ref_id=?")
    params = [entity_id]
    if start_year is not None:
        where += " AND e.year>=?"; params.append(start_year)
    if end_year is not None:
        where += " AND e.year<=?"; params.append(end_year)
    return _page(
        conn, "DISTINCT e.id, e.year, COALESCE(e.type_label,e.type_token) AS label, p.role",
        where, tuple(params), "ORDER BY e.year, e.id", limit, offset, count_only)


def get_entity_wars(conn, entity_id):
    """Entity-vs-entity wars from event_collections (type='war'), with the
    opponent resolved to a name/label so callers never see a bare id.
    Distinct from figure-level 'enemies' (see get_entity → member_counts.opposition)."""
    rows = conn.execute(
        "SELECT c.id, c.name, c.start_year, c.end_year, "
        "CASE WHEN c.aggressor_entity_id=? THEN 'aggressor' ELSE 'defender' END AS side, "
        "CASE WHEN c.aggressor_entity_id=? THEN c.defender_entity_id "
        "     ELSE c.aggressor_entity_id END AS opponent_id, "
        "o.name AS opponent_name, o.type AS opponent_type, o.race AS opponent_race "
        "FROM event_collections c LEFT JOIN entities o "
        "  ON o.id = CASE WHEN c.aggressor_entity_id=? THEN c.defender_entity_id "
        "                 ELSE c.aggressor_entity_id END "
        "WHERE c.type='war' AND (c.aggressor_entity_id=? OR c.defender_entity_id=?) "
        "ORDER BY c.start_year",
        (entity_id, entity_id, entity_id, entity_id, entity_id)).fetchall()
    wars = []
    for r in rows:
        wars.append({
            "id": r["id"], "name": r["name"],
            "start_year": r["start_year"], "end_year": r["end_year"],
            "side": r["side"], "opponent_id": r["opponent_id"],
            "opponent": _entity_label(r["opponent_name"], r["opponent_type"],
                                      r["opponent_race"], r["opponent_id"]),
        })
    return {"entity_id": entity_id, "war_count": len(wars), "wars": wars}


def compare_entities(conn, id1, id2):
    """Reconciled comparison: shared wars + size/power proxies."""
    def size(eid):
        m = conn.execute(
            "SELECT COUNT(DISTINCT hf_id) FROM figure_entity_links "
            "WHERE entity_id=? AND link_category='affiliation'", (eid,)).fetchone()[0]
        s = conn.execute("SELECT COUNT(*) FROM sites WHERE civ_id=? OR cur_owner_id=?",
                         (eid, eid)).fetchone()[0]
        return {"members": m, "sites": s}
    shared = conn.execute(
        "SELECT id, name, start_year FROM event_collections WHERE type='war' AND "
        "((aggressor_entity_id=? AND defender_entity_id=?) OR "
        " (aggressor_entity_id=? AND defender_entity_id=?)) ORDER BY start_year",
        (id1, id2, id2, id1)).fetchall()
    return {"a": {"id": id1, **size(id1)}, "b": {"id": id2, **size(id2)},
            "mutual_wars": [dict(r) for r in shared]}


# ── sites ────────────────────────────────────────────────────────────────────
def get_site(conn, site_id):
    s = conn.execute(
        "SELECT id,name,type,coord_x,coord_y,civ_id,cur_owner_id FROM sites WHERE id=?",
        (site_id,)).fetchone()
    if s is None:
        return None
    structs = conn.execute(
        "SELECT type, name FROM site_structures WHERE site_id=? ORDER BY structure_id",
        (site_id,)).fetchall()
    n_events = conn.execute(
        "SELECT COUNT(DISTINCT event_id) FROM event_participants "
        "WHERE ref_type='site' AND ref_id=?", (site_id,)).fetchone()[0]
    card = {"id": s["id"], "name": s["name"], "type": s["type"],
            "owner_entity_id": s["cur_owner_id"] if s["cur_owner_id"] is not None else s["civ_id"],
            "structures": [dict(x) for x in structs], "event_count": n_events}
    loc = _coords(s["coord_x"], s["coord_y"])
    if loc:
        card["coords"] = loc
    return card


def get_site_timeline(conn, site_id, limit=None, offset=None,
                      start_year=None, end_year=None, count_only=False):
    where = ("FROM historical_events e JOIN event_participants p ON p.event_id=e.id "
             "WHERE p.ref_type='site' AND p.ref_id=?")
    params = [site_id]
    if start_year is not None:
        where += " AND e.year>=?"; params.append(start_year)
    if end_year is not None:
        where += " AND e.year<=?"; params.append(end_year)
    return _page(
        conn, "DISTINCT e.id, e.year, COALESCE(e.type_label,e.type_token) AS label, p.role",
        where, tuple(params), "ORDER BY e.year, e.id", limit, offset, count_only)