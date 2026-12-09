"""Render a saved Auto Ontology draft (ontology-export.json) as one block of text for a prompt.

Used by setup H: the whole draft pasted into NVIDIA's schema-only control prompt in place of the
schema dump, with no retrieval. Everything the draft holds for one database goes in: tables with
their business terms, columns with types, formats, sample values and descriptions, and every
drafted link. Saved analyst queries are left out (setup B on this database had none).
Usage: python3 render_draft.py EXPORT_JSON DBNAME > draft.txt
"""
import collections, json, sys


def render(export: dict, dbname: str) -> str:
    rows = lambda t: export.get(t) or []
    dbs = {r["id"]: r["name"] for r in rows("catalog_database")}
    schemas = {r["id"]: (dbs.get(r["database_id"]), r["name"]) for r in rows("catalog_schema")}
    tables = {}
    for r in rows("catalog_table"):
        db, sch = schemas.get(r["schema_id"], (None, None))
        if db == dbname:
            tables[r["id"]] = dict(r, full=f"{sch}.{r['name']}")
    terms = {r["id"]: r for r in rows("term")}
    tterms = collections.defaultdict(list)
    for r in rows("table__term"):
        if r["table_id"] in tables and r["term_id"] in terms:
            tterms[r["table_id"]].append(terms[r["term_id"]])
    cols = {r["id"]: r for r in rows("catalog_column") if r["table_id"] in tables}
    attrs = {r["id"]: r for r in rows("column_attribute")}
    col_attrs = collections.defaultdict(list)
    for r in rows("column__has_attribute"):
        if r["column_id"] in cols and r["attribute_id"] in attrs:
            col_attrs[r["column_id"]].append(attrs[r["attribute_id"]])
    cname = lambda c: f"{tables[c['table_id']]['full']}.{c['name']}"

    out = [f"-- Ontology draft for database {dbname} (auto-drafted, may contain errors)", ""]
    for tid, t in sorted(tables.items(), key=lambda kv: kv[1]["full"]):
        tl = ", ".join(f"{x['name']}" + (f" ({x['description']})" if x.get("description") else "") for x in tterms[tid])
        out.append(f"TABLE {t['full']}" + (f"  -- term: {tl}" if tl else ""))
        if t.get("description"):
            out.append(f"  description: {t['description']}")
        if t.get("pk"):
            out.append(f"  primary key: {t['pk']}")
        for c in sorted((c for c in cols.values() if c["table_id"] == tid), key=lambda c: c.get("ordinal_position") or 0):
            bits = [f"  {c['name']} {c.get('data_type') or ''}".rstrip()]
            if c.get("format"):
                bits.append(f"format: {c['format']}")
            sv = c.get("sample_values")
            if sv:
                sv = sv if isinstance(sv, list) else [sv]
                bits.append("samples: " + ", ".join(str(v) for v in sv[:6]))
            line = " | ".join(bits)
            descs = [c.get("description")] + [f"{a['name']}: {a['description']}" for a in col_attrs[c["id"]] if a.get("description")]
            descs = [d for d in descs if d]
            if descs:
                line += " | " + " / ".join(descs)
            out.append(line)
        out.append("")
    edges = []
    for t in ("column__foreign_key", "column__join"):
        for r in rows(t):
            a, b = cols.get(r["source_column_id"]), cols.get(r["target_column_id"])
            if a and b:
                edges.append(f"{cname(a)} = {cname(b)}")
    for r in rows("column__semantic_fk"):
        a, at = cols.get(r["column_id"]), attrs.get(r["attribute_id"])
        if a and at and at.get("table_id") in tables:
            edges.append(f"{cname(a)} -> {tables[at['table_id']]['full']}.{at['source_column']}")
    out.append("-- Drafted links between tables (none are declared foreign keys)")
    out += sorted(set(edges)) or ["(none)"]
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    sys.stdout.write(render(json.load(open(sys.argv[1])), sys.argv[2]))
