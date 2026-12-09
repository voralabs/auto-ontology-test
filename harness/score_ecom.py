"""Score the ERP test: answers right per setup, by question type, and what each step cost.

    python3 score_ecom.py RUN_DIR
    python3 score_ecom.py --selftest EVALUATION_JSON   (checks the matcher, no data needed)

An answer counts as right when its result matches the checked answer (score.py's tolerant
rule: numbers equal to 1 part in 10,000, column order ignored, extra columns ignored, a single
ratio may be given as a percent). Writes RUN_DIR/score.json and RUN_DIR/score.md.
"""
import collections
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from score import tolerant  # noqa: E402

LABEL = {"names": "Table and column names only", "ontology": "Names plus everything Auto Ontology generated"}


def costs(run: Path) -> dict:
    c = collections.Counter()
    tok = collections.Counter()
    f = run / "proxy-calls.jsonl"
    if not f.exists():
        return {}
    for line in f.read_text().splitlines():
        r = json.loads(line)
        tag = r.get("tag", "")
        step = "build" if tag.startswith("build") else tag.split(":")[0] if ":" in tag else "other"
        c[step] += float(r.get("cost") or 0)
        if r.get("kind") == "chat":
            tok[step + ":in"] += r.get("prompt_tokens") or 0
            tok[step + ":out"] += r.get("completion_tokens") or 0
    return {"usd": {k: round(v, 4) for k, v in c.items()}, "tokens": dict(tok)}


def main():
    if sys.argv[1] == "--selftest":
        assert tolerant([[3.8877]], [[3.88773242]]) and tolerant([[0.038877]], [[3.8877324]])
        assert tolerant([["SP"]], [["SP", 41746]]) and not tolerant([["SP"]], [["RJ"]])
        print("selftest ok")
        return
    run = Path(sys.argv[1])
    res = {}
    for setup in LABEL:
        f = run / f"answers-{setup}.jsonl"
        recs = [json.loads(l) for l in f.read_text().splitlines()] if f.exists() else []
        for r in recs:
            r["right"] = tolerant(r["gold_rows"], r["pred_rows"])
        res[setup] = recs
    cost = costs(run)
    out = {"setups": {}, "cost": cost}
    md = ["# ERP test: results", ""]
    md.append("| Setup | Right | Questions that only need joins | Questions that need codes, units or meaning | Cost of the answers |")
    md.append("|---|---|---|---|---|")
    for s, recs in res.items():
        right = sum(r["right"] for r in recs)
        plain = [r for r in recs if r["kind"] == "plain"]
        other = [r for r in recs if r["kind"] != "plain"]
        out["setups"][s] = {"answered": len(recs), "right": right,
                            "plain_right": sum(r["right"] for r in plain), "plain_n": len(plain),
                            "other_right": sum(r["right"] for r in other), "other_n": len(other),
                            "by_question": {r["question_id"]: r["right"] for r in recs}}
        md.append(f"| {LABEL[s]} | {right} of {len(recs)} | {sum(r['right'] for r in plain)} of {len(plain)} | "
                  f"{sum(r['right'] for r in other)} of {len(other)} | ${cost.get('usd', {}).get(s, 0):.2f} |")
    md += ["", f"Building the ontology cost ${cost.get('usd', {}).get('build', 0):.2f}. "
           f"Total ${sum(cost.get('usd', {}).values()):.2f}.", "", "## Question by question", "",
           "| # | Type | Question | Names only | Names + ontology |", "|---|---|---|---|---|"]
    byq = {s: {r["question_id"]: r for r in recs} for s, recs in res.items()}
    for qid in sorted(set(byq["names"]) | set(byq["ontology"])):
        q = byq["names"].get(qid) or byq["ontology"].get(qid)
        mark = lambda s: ("right" if byq[s][qid]["right"] else "wrong") if qid in byq[s] else "not asked"
        md.append(f"| {qid} | {q['kind']} | {q['question']} | {mark('names')} | {mark('ontology')} |")
    (run / "score.json").write_text(json.dumps(out, indent=1))
    (run / "score.md").write_text("\n".join(md) + "\n")
    print("\n".join(md[:8]))


if __name__ == "__main__":
    main()
