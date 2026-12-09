"""Ask the 20 questions under the two setups, one run each, one model call per question.

  names     the question + every table name and its column names (nothing else)
  ontology  the same names + everything Auto Ontology drafted for these tables (render_full.py)

Both setups use NVIDIA's own one-shot text-to-SQL prompt from auto-ontology-eval
(SYSTEM_PROMPT + _user_prompt), so the only thing that changes is the extra context.
Setups run one after the other through one local proxy, so spend is counted in one place.
If a model call fails, the run stops there (no automatic re-runs) and says so.

Run from the auto-ontology-eval checkout with its venv:
  uv run python run_setups.py --questions EVAL.json --names NAMES.txt --draft DRAFT.txt --dsn DSN --out DIR
"""
from __future__ import annotations

import argparse
import datetime as dt
import decimal
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

PORT = os.environ.get("PROXY_PORT", "8787")
MAX_TOKENS = int(os.environ.get("ANSWER_MAX_TOKENS", "8000"))
EFFORT = os.environ.get("ANSWER_REASONING_EFFORT", "")  # e.g. "low"; empty = the model's default


def proxy(path: str, body: dict, timeout: float = 900) -> dict:
    req = urllib.request.Request(f"http://127.0.0.1:{PORT}{path}", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", "Authorization": "Bearer local"},
                                 method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def jsonable(v):
    if isinstance(v, decimal.Decimal):
        return float(v)
    if isinstance(v, (dt.date, dt.datetime)):
        return v.isoformat()
    return v


def execute(dsn: str, sql: str | None, cap: int = 200):
    if not sql:
        return None, "no_sql"
    import psycopg
    try:
        with psycopg.connect(dsn, autocommit=False) as c:
            c.execute("set transaction read only")
            c.execute("set statement_timeout = 60000")
            cur = c.execute(sql)
            rows = cur.fetchmany(cap + 1) if cur.description else []
            c.rollback()
        return [[jsonable(v) for v in r] for r in rows[:cap]] + ([["__truncated__"]] if len(rows) > cap else []), None
    except Exception as e:  # noqa: BLE001
        return None, repr(e)[:400]


def context_for(setup: str, names: str, draft: str) -> str:
    if setup == "names":
        return names
    return (names + "\n\n-- Everything Auto Ontology generated for these tables "
            "(drafted automatically by the model, may contain mistakes):\n\n" + draft)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--questions", required=True)
    ap.add_argument("--names", required=True)
    ap.add_argument("--draft", required=True)
    ap.add_argument("--dsn", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--setups", default="names,ontology")
    ap.add_argument("--dry-run", action="store_true", help="build the prompts and run the gold SQL, no model calls")
    a = ap.parse_args()

    from auto_ontology_eval.gym.exec_match import extract_sql
    from auto_ontology_eval.gym.tasks import SYSTEM_PROMPT, _user_prompt

    qs = json.loads(Path(a.questions).read_text())
    names, draft = Path(a.names).read_text(), Path(a.draft).read_text()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    # one question at a time, both setups back to back, so a spend cap stops both setups at the same place
    setups = a.setups.split(",")
    ctxs, paths, done = {}, {}, {}
    for setup in setups:
        ctxs[setup] = context_for(setup, names, draft)
        (out / f"context-{setup}.txt").write_text(ctxs[setup])
        paths[setup] = out / f"answers-{setup}.jsonl"
        done[setup] = {json.loads(l)["question_id"] for l in paths[setup].read_text().splitlines() if l.strip()} if paths[setup].exists() else set()
    for q in qs:
        for setup in setups:
            ctx, path = ctxs[setup], paths[setup]
            if q["question_id"] in done[setup]:
                continue
            msgs = [{"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": _user_prompt(q["question"], "", "postgres", ctx)}]
            gold_rows, gold_err = execute(a.dsn, q["SQL"])
            if gold_err:
                print(f"gold SQL failed for Q{q['question_id']}: {gold_err}")
                return 2
            if a.dry_run:
                print(f"dry-run {setup} Q{q['question_id']:02d} prompt={len(msgs[1]['content'])} chars gold={gold_rows[:2]}")
                continue
            proxy("/_tag", {"tag": f"{setup}:Q{q['question_id']:02d}"})
            t0 = time.time()
            try:
                body = {"model": "answer", "messages": msgs, "max_tokens": MAX_TOKENS}
                if EFFORT:
                    body["reasoning"] = {"effort": EFFORT}
                resp = proxy("/v1/chat/completions", body)
            except urllib.error.HTTPError as e:
                print(f"STOP: model call failed on {setup} Q{q['question_id']:02d}: http {e.code} {e.read()[:300]!r}")
                return 3
            except Exception as e:  # noqa: BLE001
                print(f"STOP: model call failed on {setup} Q{q['question_id']:02d}: {e!r}"[:400])
                return 3
            secs = round(time.time() - t0, 1)
            proxy("/_tag", {"tag": "idle"})
            choice = (resp.get("choices") or [{}])[0]
            text = (choice.get("message") or {}).get("content") or ""
            sql = extract_sql(text) if text else None
            pred_rows, pred_err = execute(a.dsn, sql)
            rec = {"setup": setup, "question_id": q["question_id"], "kind": q["kind"], "question": q["question"],
                   "gold_sql": q["SQL"], "pred_sql": sql, "finish_reason": choice.get("finish_reason"),
                   "response": text[-3000:], "secs": secs, "usage": resp.get("usage"),
                   "gold_rows": gold_rows, "pred_rows": pred_rows, "pred_error": pred_err}
            with path.open("a") as f:
                f.write(json.dumps(rec, default=str) + "\n")
            print(f"{setup} Q{q['question_id']:02d} {secs}s sql={bool(sql)} finish={choice.get('finish_reason')} err={(pred_err or '')[:100]}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
