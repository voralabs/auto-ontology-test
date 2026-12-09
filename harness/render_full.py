"""Render everything Auto Ontology drafted for one database as one block of text.

Starts from render_draft.py (tables, business terms, column types, formats, sample values, descriptions, attributes and the
drafted links between tables) and adds the parts that test never produced: term families,
SQL attributes (computed measures), union/table-level joins and saved analyses, if any.
Left out: the precomputed join-path graph (join_path_edge), which is derived from the links listed.
Usage: python3 render_full.py EXPORT_JSON DBNAME > draft.txt
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from render_draft import render  # noqa: E402


def extra(export: dict) -> str:
    rows = lambda t: export.get(t) if isinstance(export.get(t), list) else []
    terms = {r["id"]: r.get("name") for r in rows("term")}
    out = []
    fams = rows("term_family")
    if fams:
        members = {}
        for r in rows("term__term_family"):
            members.setdefault(r.get("term_family_id"), []).append(terms.get(r.get("term_id"), "?"))
        out.append("-- Term families")
        for f in fams:
            out.append(f"{f.get('name')}: {f.get('description') or ''} [{', '.join(sorted(members.get(f['id'], [])))}]")
        out.append("")
    attrs = rows("sql_attribute")
    if attrs:
        out.append("-- SQL attributes (computed measures)")
        for a in attrs:
            bits = [a.get("name") or "", a.get("description") or "", a.get("expression") or a.get("sql") or ""]
            out.append(" | ".join(b for b in bits if b))
        out.append("")
    for t in ("column__union", "table__join"):
        if rows(t):
            out.append(f"-- {t}")
            out += [json.dumps({k: v for k, v in r.items() if k not in ("created", "modified")}, default=str) for r in rows(t)]
            out.append("")
    if rows("custom_analysis"):
        out.append("-- Saved analyses")
        out += [f"{r.get('name')}: {r.get('description') or ''}\n{r.get('sql') or ''}" for r in rows("custom_analysis")]
        out.append("")
    return "\n".join(out)


if __name__ == "__main__":
    export = json.load(open(sys.argv[1]))
    sys.stdout.write(render(export, sys.argv[2]) + ("\n" + extra(export) if extra(export) else ""))
