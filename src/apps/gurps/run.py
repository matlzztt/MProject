"""Bridge between the demo page and json2gcs.

This file arranges inputs and serialises outputs. It contains no conversion
logic of its own: every decision below is made by the vendored package, which
is the same code the CLI and the Windows executable run. If something here
looks like it is reimplementing json2gcs, that is a bug.
"""
from __future__ import annotations

import json
import sys
from decimal import Decimal

sys.path.insert(0, "/vendor")

from json2gcs import apply as applymod  # noqa: E402
from json2gcs import foundry, gcs, jsonio, report  # noqa: E402
from json2gcs import reconcile as rec  # noqa: E402


def _show(value) -> str:
    """Render a field value the way the project's own report does."""
    if value is None:
        return "—"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, (Decimal, int, float)):
        return jsonio.format_number(value)
    if isinstance(value, (list, tuple)):
        return ", ".join(_show(v) for v in value) or "—"
    return str(value)


def _change(c) -> dict:
    return {
        "field": c.field,
        "label": c.label,
        "old": _show(c.old),
        "new": _show(c.new),
        "fidelity": c.fidelity.value,
        "blocked": c.blocked,
        "note": c.note,
        "applicable": bool(c.applicable),
    }


def _delta(d) -> dict:
    return {
        "tid": d.tid,
        "section": d.section,
        "name": d.name,
        "status": d.status.value,
        "moved": bool(getattr(d, "moved", False)),
        "changes": [_change(c) for c in d.changes],
    }


def run(foundry_text: str, sheet_text: str, ancestor_text: str | None = None) -> str:
    actor = foundry.loads(foundry_text)
    sheet = gcs.loads(sheet_text)
    ancestor = gcs.loads(ancestor_text) if ancestor_text else None

    result = rec.reconcile(actor, sheet, ancestor=ancestor)
    plan = applymod.plan(result)

    out = {
        "ok": True,
        "threeWay": ancestor is not None,
        "character": sheet.profile.get("name") or actor.name or "(unnamed)",
        "summary": result.summary(),
        "warnings": list(result.warnings),
        "changed": [_delta(d) for d in result.changed_rows],
        "added": [_delta(d) for d in result.by_status(rec.Status.ADDED)],
        "missing": [_delta(d) for d in result.by_status(rec.Status.MISSING)],
        "conflicts": [
            {"row": d.name, "section": d.section, "change": _change(c)}
            for d, c in result.conflicts
        ],
        "superseded": [
            {"row": d.name, "section": d.section, "change": _change(c)}
            for d, c in result.superseded
        ],
        "blocked": [
            {"row": d.name, "section": d.section, "change": _change(c)}
            for d, c in result.blocked
        ],
        "plan": {
            "applied": len(plan.applied),
            "added": len(plan.added),
            "moved": len(plan.moved),
            "kept": len(plan.kept),
            "dropped": len(plan.dropped),
            "skipped": [
                {"row": d.name, "field": f, "reason": r} for d, f, r in plan.skipped
            ],
            "sheetFields": list(plan.sheet_fields),
        },
        # the project's own text report, verbatim - not re-rendered here
        "report": report.render(result, verbose=True),
    }

    # The merge mutates the sheet, so write into a fresh parse: the caller may
    # want to re-run with different options against an untouched base.
    merge_sheet = gcs.loads(sheet_text)
    merge_ancestor = gcs.loads(ancestor_text) if ancestor_text else None
    merge_result = rec.reconcile(actor, merge_sheet, ancestor=merge_ancestor)
    applymod.apply(merge_result, merge_sheet)
    out["merged"] = jsonio.dumps(merge_sheet.data)

    return json.dumps(out)


def versions() -> str:
    from json2gcs import __version__
    return json.dumps({
        "json2gcs": __version__,
        "python": sys.version.split()[0],
    })
