"""Build Auto Ontology's draft for one database, then export what it drafted.

Run from the auto-ontology-eval checkout with its venv:
    uv run python <this file> build  --db mergerco --out results/<run>
    uv run python <this file> export --out results/<run>

`build` is NVIDIA's own eval path, called step by step: catalog migrations, then
run_ingest (schema extract + sampling + embeddings + custom analyses if the
dataset folder has them), then run_semantic (the semantic compile: terms, term
families, semantic foreign keys, column attributes, SQL attributes).
`export` dumps the catalog tables that hold the draft ontology to JSON so it can be
scored against the hand-built answer key.
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import time
from pathlib import Path

from auto_ontology_eval.env import load_env

load_env()
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("pipeline")

EXPORT_TABLES = [
    "catalog_database", "catalog_schema", "catalog_table", "catalog_column",
    "column__foreign_key", "column__join", "column__union", "table__join",
    "term", "table__term", "term_family", "term__term_family",
    "column_attribute", "column__has_attribute", "column_attribute__term", "column__semantic_fk",
    "sql_attribute", "sql_attribute__term", "custom_analysis", "semantic_compilation_history",
]


def tag(name: str) -> None:
    import urllib.request
    port = os.environ.get("PROXY_PORT", "8787")
    req = urllib.request.Request(f"http://127.0.0.1:{port}/_tag", data=json.dumps({"tag": name}).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    urllib.request.urlopen(req, timeout=10).read()


def build(db: str, out: Path) -> None:
    from auto_ontology_eval.catalog_migrations import ensure_current
    from auto_ontology_eval.ingestion.ingest import run_ingest
    from auto_ontology_eval.ingestion.semantic import run_semantic

    conn = next(s.strip() for s in os.environ["CONNECTION_STRINGS"].split(",") if s.strip().rsplit("/", 1)[-1] == db)
    timings = {}
    t = time.time()
    ensure_current()
    timings["migrate_s"] = round(time.time() - t, 1)
    tag(f"build:{db}:ingest")
    t = time.time()
    run_ingest(conn, None)
    timings["ingest_s"] = round(time.time() - t, 1)
    tag(f"build:{db}:semantic")
    t = time.time()
    result = run_semantic(db, None)
    timings["semantic_s"] = round(time.time() - t, 1)
    tag("idle")
    out.mkdir(parents=True, exist_ok=True)
    (out / f"build-{db}.json").write_text(json.dumps({"db": db, "timings": timings, "semantic_result": str(result)}, indent=2))
    log.info("build %s done: %s", db, timings)


def export(out: Path) -> None:
    from sqlalchemy import create_engine, text
    from auto_ontology.dal.session import sqlalchemy_url

    eng = create_engine(sqlalchemy_url())
    dump = {}
    with eng.connect() as c:
        for t in EXPORT_TABLES:
            try:
                rows = c.execute(text(f'select * from "{t}"')).mappings().all()
                dump[t] = [dict(r) for r in rows]
            except Exception as e:  # noqa: BLE001
                c.rollback()
                dump[t] = {"error": repr(e)[:300]}
        try:
            rows = c.execute(text("select * from join_path_edge")).mappings().all()
            dump["join_path_edge"] = [dict(r) for r in rows]
        except Exception as e:  # noqa: BLE001
            dump["join_path_edge"] = {"error": repr(e)[:300]}
    for t in ("catalog_column",):  # keep the file readable
        if isinstance(dump.get(t), list):
            for r in dump[t]:
                for k in ("sample_values", "distinct_values"):
                    if isinstance(r.get(k), str) and len(r[k]) > 400:
                        r[k] = r[k][:400] + "..."
    out.mkdir(parents=True, exist_ok=True)
    (out / "ontology-export.json").write_text(json.dumps(dump, indent=1, default=str))
    log.info("exported %s", {k: (len(v) if isinstance(v, list) else "error") for k, v in dump.items()})


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["build", "export"])
    ap.add_argument("--db")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    if a.cmd == "build":
        build(a.db, Path(a.out))
    else:
        export(Path(a.out))
