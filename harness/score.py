"""Score a run: answer accuracy per arm, cost per arm, and the drafted ontology against the answer key.

    python3 score.py RUN_DIR DATASET_DIR

Writes RUN_DIR/score.json and RUN_DIR/score.md. Stdlib only, so it runs anywhere.

Answer matching:
  strict   NVIDIA's/BIRD's rule: the set of result rows must be equal.
  tolerant numbers equal to 1 part in 10,000 (or within 0.01), column order ignored, extra
           predicted columns ignored if the gold columns are all present; a single ratio may be
           given as a percent. Reported as the main score, because the gold queries don't round.
"""
from __future__ import annotations

import collections
import itertools
import json
import sys
from pathlib import Path


def num(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        try:
            return float(v)
        except ValueError:
            return None
    return None


def eq(a, b) -> bool:
    x, y = num(a), num(b)
    if x is not None and y is not None:
        return abs(x - y) <= max(0.01, 1e-4 * max(abs(x), abs(y)))
    return str(a).strip().casefold() == str(b).strip().casefold()


def rows_match(gold, pred) -> bool:
    if len(gold) != len(pred):
        return False
    pending = list(pred)
    for g in gold:
        for i, p in enumerate(pending):
            if len(g) == len(p) and all(eq(x, y) for x, y in zip(g, p)):
                pending.pop(i)
                break
        else:
            return False
    return True


def tolerant(gold, pred) -> bool:
    if gold is None or pred is None:
        return False
    if not gold and not pred:
        return True
    if not gold or not pred:
        return False
    gw, pw = len(gold[0]), len(pred[0])
    if pw < gw:
        return False
    for cols in itertools.permutations(range(pw), gw):
        if rows_match(gold, [[r[c] for c in cols] for r in pred]):
            return True
    if gw == 1 and pw == 1 and len(gold) == 1 and len(pred) == 1:
        g, p = num(gold[0][0]), num(pred[0][0])
        if g is not None and p is not None and abs(g) < 1 and eq(g * 100, p):
            return True
    return False


def strict(gold, pred) -> bool:
    """BIRD's rule as NVIDIA's harness applies it: set(gold) == set(pred) over row tuples."""
    if gold is None or pred is None:
        return False
    try:
        return set(map(tuple, gold)) == set(map(tuple, pred))
    except TypeError:
        return sorted(map(repr, gold)) == sorted(map(repr, pred))


def costs(run: Path) -> dict:
    per = collections.defaultdict(lambda: {"calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "cost": 0.0, "errors": 0})
    lines = []
    for log in sorted(run.glob("proxy-calls*.jsonl")):
        lines += log.read_text().splitlines()
    for line in lines:
        r = json.loads(line)
        tag = r.get("tag", "untagged")
        key = tag.split(":")[0] if ":" in tag else tag
        if tag.startswith("build:"):
            key = ":".join(tag.split(":")[:2])
        d = per[key]
        if r.get("kind") == "error":
            d["errors"] += 1
            continue
        d["calls"] += 1
        d["prompt_tokens"] += r.get("prompt_tokens", 0) or 0
        d["completion_tokens"] += r.get("completion_tokens", 0) or 0
        d["cost"] += float(r.get("cost", 0) or 0)
    return {k: {**v, "cost": round(v["cost"], 4)} for k, v in per.items()}


# ---------------------------------------------------------------- ontology
def ontology(export: dict, key: dict, dbname: str) -> dict:
    def rows(t):
        v = export.get(t)
        return v if isinstance(v, list) else []

    dbs = {r["id"]: r["name"] for r in rows("catalog_database")}
    schemas = {r["id"]: (dbs.get(r["database_id"]), r["name"]) for r in rows("catalog_schema")}
    tables = {}
    for r in rows("catalog_table"):
        db, sch = schemas.get(r["schema_id"], (None, None))
        if db == dbname:
            tables[r["id"]] = {"name": f"{sch}.{r['name']}", "description": r.get("description"),
                               "is_junction_table": r.get("is_junction_table")}
    cols = {}
    for r in rows("catalog_column"):
        if r["table_id"] in tables:
            cols[r["id"]] = {"name": f"{tables[r['table_id']]['name']}.{r['name']}", "description": r.get("description"),
                             "format": r.get("format"), "distinct_values": r.get("distinct_values")}
    attrs = {r["id"]: r for r in rows("column_attribute")}

    edges = collections.defaultdict(set)  # frozenset({a,b}) -> sources
    for t in ("column__foreign_key", "column__join"):
        for r in rows(t):
            a, b = cols.get(r["source_column_id"]), cols.get(r["target_column_id"])
            if a and b:
                edges[frozenset((a["name"], b["name"]))].add(t)
    for r in rows("column__semantic_fk"):
        a = cols.get(r["column_id"])
        at = attrs.get(r["attribute_id"])
        if a and at and at.get("table_id") in tables:
            b = f"{tables[at['table_id']]['name']}.{at['source_column']}"
            edges[frozenset((a["name"], b))].add("semantic_fk")
    for r in rows("table__join"):
        s, t = tables.get(r["source_table_id"]), tables.get(r["target_table_id"])
        jc = r.get("join_columns")
        if isinstance(jc, str):
            try:
                jc = json.loads(jc)
            except ValueError:
                jc = None
        if s and t:
            pairs = []
            if isinstance(jc, list):
                for p in jc:
                    if isinstance(p, dict):
                        sc = p.get("source") or p.get("source_column") or p.get("from")
                        tc = p.get("target") or p.get("target_column") or p.get("to")
                        if sc and tc:
                            pairs.append((sc, tc))
                    elif isinstance(p, (list, tuple)) and len(p) == 2:
                        pairs.append(tuple(p))
            elif isinstance(jc, dict):
                pairs = [(k, v) for k, v in jc.items() if isinstance(v, str)]
            for sc, tc in pairs:
                sc = sc if sc.count(".") >= 2 else f"{s['name']}.{sc.split('.')[-1]}"
                tc = tc if tc.count(".") >= 2 else f"{t['name']}.{tc.split('.')[-1]}"
                edges[frozenset((sc, tc))].add("table_join")
            if not pairs:
                edges[frozenset((s["name"] + ".*", t["name"] + ".*"))].add("table_join(no columns)")

    keyed = {frozenset((r["from"], r["to"])): r for r in key["relationships"]}
    family_pairs = set()
    for f in key["families"]:
        a, b = f["tables"]
        family_pairs.add(frozenset((a, b)))

    def table_of(c):
        return c.rsplit(".", 1)[0]

    found, wrong, family_links = [], [], []
    for e, src in sorted(edges.items(), key=lambda kv: sorted(kv[0])):
        names = sorted(e)
        if e in keyed:
            found.append({"id": keyed[e]["id"], "edge": names, "sources": sorted(src)})
        elif len(names) == 2 and frozenset(map(table_of, names)) in family_pairs:
            family_links.append({"edge": names, "sources": sorted(src)})
        else:
            wrong.append({"edge": names, "sources": sorted(src)})
    found_ids = {f["id"] for f in found}
    missed = [r for r in key["relationships"] if r["id"] not in found_ids]

    # table-level: did it connect the two tables at all?
    tpairs = {frozenset(map(table_of, e)) for e in edges if len(e) == 2}
    table_level = [r["id"] for r in key["relationships"] if frozenset((table_of(r["from"]), table_of(r["to"]))) in tpairs]

    # term families
    terms = {r["id"]: r for r in rows("term")}
    table_terms = collections.defaultdict(list)
    for r in rows("table__term"):
        if r["table_id"] in tables and r["term_id"] in terms:
            table_terms[tables[r["table_id"]]["name"]].append(terms[r["term_id"]].get("name"))
    fam_of_term = {}
    fams = {r["id"]: r for r in rows("term_family")}
    for r in rows("term__term_family"):
        fam_of_term[r["term_id"]] = (fams.get(r["family_id"], {}).get("prefix"), r.get("base_name"))
    term_ids_by_table = collections.defaultdict(set)
    for r in rows("table__term"):
        if r["table_id"] in tables:
            term_ids_by_table[tables[r["table_id"]]["name"]].add(r["term_id"])
    fam_result = []
    for f in key["families"]:
        a, b = f["tables"]
        fa = {fam_of_term.get(t) for t in term_ids_by_table.get(a, set())} - {None}
        fb = {fam_of_term.get(t) for t in term_ids_by_table.get(b, set())} - {None}
        twin = any(x[1] == y[1] for x in fa for y in fb)
        fam_result.append({"id": f["id"], "tables": f["tables"], "family_a": sorted(map(str, fa)),
                           "family_b": sorted(map(str, fb)), "recognised_as_twins": twin})

    # code meanings
    attr_desc = collections.defaultdict(list)
    for at in attrs.values():
        if at.get("table_id") in tables:
            attr_desc[f"{tables[at['table_id']]['name']}.{at['source_column']}"].append(at.get("description") or "")
    by_name = {c["name"]: c for c in cols.values()}
    codes = []
    for c in key["codes"]:
        col = by_name.get(c["column"], {})
        text = " ".join(filter(None, [col.get("description") or "", col.get("format") or ""] + attr_desc.get(c["column"], [])))
        hits = [k for k in c["keywords"] if k.lower() in text.lower()]
        codes.append({"id": c["id"], "column": c["column"], "expected": c["meaning"], "keyword_hits": f"{len(hits)}/{len(c['keywords'])}",
                      "drafted_text": text[:600]})
    traps = []
    for t in key["traps"]:
        name = t.get("table") or t.get("column")
        d = next((x["description"] for x in tables.values() if x["name"] == name), None) if "table" in t else by_name.get(name, {}).get("description")
        traps.append({"object": name, "why": t["why"], "drafted_description": (d or "")[:500]})

    return {
        "database": dbname,
        "counts": {"tables": len(tables), "columns": len(cols), "columns_with_description": sum(1 for c in cols.values() if c["description"]),
                   "terms": len(set(t for v in table_terms.values() for t in v)), "edges": len(edges)},
        "relationships": {"found": len(found_ids), "of": len(key["relationships"]), "table_level": len(table_level),
                          "wrong_edges": len(wrong), "family_links": len(family_links),
                          "precision": round(len(found) / max(1, len(found) + len(wrong)), 3),
                          "found_list": found, "missed": [{"id": m["id"], "from": m["from"], "to": m["to"], "why": m["why"]} for m in missed],
                          "wrong_list": wrong, "family_list": family_links},
        "families": fam_result,
        "codes": codes,
        "traps": traps,
        "table_terms": dict(table_terms),
    }


def combine(run: Path, data: Path) -> None:
    qs = {q["question_id"]: q for q in json.loads((data / "evaluation.json").read_text())}
    reps = sorted(p for p in run.glob("rep*/score.json"))
    scores = [json.loads(p.read_text()) for p in reps]
    arms = sorted({a for s in scores for a in s["arms"]})
    total = collections.defaultdict(float)
    for p in [run, *[r.parent for r in reps]]:
        for k, v in costs(p).items():
            total[k] += v["cost"]
    summary = {"reps": len(scores), "arms": {}, "per_question": {}, "cost_by_tag": {k: round(v, 4) for k, v in total.items()},
               "cost_total": round(sum(total.values()), 4)}
    for a in arms:
        got = [s["arms"][a] for s in scores if a in s["arms"]]
        summary["arms"][a] = {k: [g[k]["tolerant"] for g in got] for k in ("all", "S", "D")} | {
            "n": got[0]["all"]["n"] if got else 0, "nS": got[0]["S"]["n"] if got else 0, "nD": got[0]["D"]["n"] if got else 0,
            "strict": [g["all"]["strict"] for g in got], "no_sql": [g["no_sql"] for g in got], "exec_errors": [g["exec_errors"] for g in got]}
    for q in sorted(qs):
        summary["per_question"][q] = {a: "".join(s["per_question"].get(str(q), {}).get(a, " ") for s in scores) for a in arms}
    if scores and "ontology" in scores[0]:
        summary["ontology"] = scores[0]["ontology"]
    (run / "combined.json").write_text(json.dumps(summary, indent=1, default=str))
    mean = lambda xs: round(sum(xs) / len(xs), 1) if xs else 0
    md = [f"# Combined score ({len(scores)} repeats)", "",
          "| Arm | All, mean (each repeat) | S: data only | D: needs a definition | strict | no SQL | SQL errors |", "|---|---|---|---|---|---|---|"]
    for a, d in summary["arms"].items():
        md.append(f"| {a} | {mean(d['all'])}/{d['n']} ({', '.join(map(str, d['all']))}) | {mean(d['S'])}/{d['nS']} | {mean(d['D'])}/{d['nD']} | "
                  f"{mean(d['strict'])} | {sum(d['no_sql'])} | {sum(d['exec_errors'])} |")
    md += ["", "Per question, one letter per repeat (Y right, x wrong, - no SQL):", "",
           "| Q | kind | " + " | ".join(arms) + " | challenge |", "|---|---|" + "---|" * len(arms) + "---|"]
    for q in sorted(qs):
        md.append(f"| {q} | {qs[q]['kind']} | " + " | ".join(summary["per_question"][q][a] for a in arms) + f" | {', '.join(qs[q]['challenge'])} |")
    md += ["", f"Total model spend logged by the proxy: ${summary['cost_total']}", "", "```", json.dumps(summary["cost_by_tag"], indent=1), "```"]
    (run / "combined.md").write_text("\n".join(md) + "\n")
    print("\n".join(md[:9]))


def main():
    if sys.argv[1] == "combine":
        return combine(Path(sys.argv[2]), Path(sys.argv[3]))
    run, data = Path(sys.argv[1]), Path(sys.argv[2])
    qs = {q["question_id"]: q for q in json.loads((data / "evaluation.json").read_text())}
    arms = {}
    per_q = collections.defaultdict(dict)
    for f in sorted(run.glob("arm-*.jsonl")):
        recs = [json.loads(l) for l in f.read_text().splitlines() if l.strip()]
        arm = f.stem.split("-", 1)[1]
        res = []
        for r in recs:
            t, s = tolerant(r["gold_rows"], r["pred_rows"]), strict(r["gold_rows"], r["pred_rows"])
            res.append((r, t, s))
            per_q[r["question_id"]][arm] = "Y" if t else ("x" if r.get("pred_sql") else "-")
        def acc(sel):
            sel = list(sel)
            return {"n": len(sel), "tolerant": sum(t for _, t, _ in sel), "strict": sum(s for _, _, s in sel)}
        by_ch = collections.defaultdict(list)
        for x in res:
            for ch in x[0]["challenge"] or ["none"]:
                by_ch[ch].append(x)
        arms[arm] = {"all": acc(res), "S": acc(x for x in res if x[0]["kind"] == "S"),
                     "D": acc(x for x in res if x[0]["kind"] == "D"),
                     "by_challenge": {k: acc(v) for k, v in sorted(by_ch.items())},
                     "no_sql": sum(1 for r, _, _ in res if not r.get("pred_sql")),
                     "exec_errors": sum(1 for r, _, _ in res if r.get("pred_sql") and r.get("pred_error")),
                     "median_secs": sorted(r["secs"] for r, _, _ in res)[len(res) // 2] if res else None}
    out = {"arms": arms, "per_question": {k: per_q[k] for k in sorted(per_q)}, "costs": costs(run)}
    key = json.loads((data / "answer-key.json").read_text())
    exp = run / "ontology-export.json"
    if exp.exists():
        export = json.loads(exp.read_text())
        out["ontology"] = {db: ontology(export, key, db) for db in ("mergerco", "mergerco_curated")}
    (run / "score.json").write_text(json.dumps(out, indent=1, default=str))

    md = ["# Score", "", "| Arm | All (tolerant) | All (strict) | S: data only | D: needs a definition | no SQL | SQL errors | median secs | cost $ |",
          "|---|---|---|---|---|---|---|---|---|"]
    for arm, d in sorted(arms.items()):
        c = out["costs"].get(arm, {})
        md.append(f"| {arm} | {d['all']['tolerant']}/{d['all']['n']} | {d['all']['strict']}/{d['all']['n']} | "
                  f"{d['S']['tolerant']}/{d['S']['n']} | {d['D']['tolerant']}/{d['D']['n']} | {d['no_sql']} | {d['exec_errors']} | "
                  f"{d['median_secs']} | {c.get('cost', 0)} |")
    md += ["", "Per question (Y right, x wrong, - no SQL):", "", "| Q | kind | " + " | ".join(sorted(arms)) + " | challenge |",
           "|---|---|" + "---|" * len(arms) + "---|"]
    for k in sorted(per_q):
        md.append(f"| {k} | {qs[k]['kind']} | " + " | ".join(per_q[k].get(a, "") for a in sorted(arms)) + f" | {', '.join(qs[k]['challenge'])} |")
    md += ["", "Costs by tag:", "", "```", json.dumps(out["costs"], indent=1), "```"]
    if "ontology" in out:
        for db, o in out["ontology"].items():
            r = o["relationships"]
            md += ["", f"## Drafted ontology: {db}", "", f"- counts: {o['counts']}",
                   f"- relationships found (column level): {r['found']}/{r['of']}; table level: {r['table_level']}/{r['of']}; "
                   f"wrong edges: {r['wrong_edges']}; links between copies: {r['family_links']}; precision {r['precision']}",
                   f"- missed: {', '.join(m['id'] for m in r['missed'])}",
                   f"- families recognised: {sum(f['recognised_as_twins'] for f in o['families'])}/{len(o['families'])}",
                   f"- code keyword hits: " + ", ".join(f"{c['id']} {c['keyword_hits']}" for c in o["codes"])]
    (run / "score.md").write_text("\n".join(md) + "\n")
    print("\n".join(md[:8]))


if __name__ == "__main__":
    main()
