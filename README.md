# Auto Ontology on tables a model has never seen

Everyone building a data agent is told the same thing: give the model a semantic layer, an ontology, and it will stop guessing. NVIDIA open sourced Auto Ontology in early November to build that layer for you. It reads a database and drafts business terms, column descriptions, sample values and the links between tables. (I also built [MetaGen](https://github.com/voralabs/metagen), which lets you connect local Excel or CSV files and uses LLMs to write context definitions for them.)

**This repo tests it on tables no model can have seen.** A sample eight-table dataset modeled on an old ERP (enterprise resource planning) system, for a janitorial and safety supplies distributor, stored the way those systems store things: short cryptic names, money in cents, dates as numbers like `20251231`, status codes explained in a separate code table (and some not explained anywhere). 19 questions a finance or ops person would ask, each needing joins across tables, each with a checked answer. One model for everything, Google's Gemini 4 Neon. Two setups that differ in one thing only:

- **Table and column names only:** the agent gets the question plus every table and column name.
- **Table and column names + Auto Ontology:** the same agent gets the same question and names, plus the guide Auto Ontology wrote after reading the data.

**Table and column names only: 1 of 19. Table and column names + Auto Ontology: 18 of 19.**

**Most of the gap is one line.** Without the ontology, the model treated the number dates as real dates and the SQL failed on 18 of the 19 questions. The ontology said "stored as an integer in YYYYMMDD format" and that alone fixed most of it. When I patched only the dates in the names-only answers afterwards, they would have got about 12 of 19. The other 6 came from codes the code table doesn't explain (invoice types, regions), which the ontology showed with sample values, and from credit memos stored as positive amounts that have to be subtracted.

![What Auto Ontology adds to the context: data types, sample values, table definitions, column definitions and join relationships](charts/what-the-guide-added.svg)

I wrote the questions for this test, so they could favour the guide. Thats the main caveat. Read them in `dataset/evaluation.json` and judge for yourself.

Fork it, break it, tell me where it's wrong. Issues and PRs welcome.

## Run it

You need Docker, [uv](https://docs.astral.sh/uv/), jq, psql, Python 3, an OpenRouter key and an OpenAI key (the OpenAI key is only for the embeddings Auto Ontology uses while it builds).

```bash
git clone https://github.com/voralabs/auto-ontology-test.git
cd auto-ontology-test
cp .env.example .env   # add your own keys
set -a; . ./.env; set +a
docker run -d --name ao-pg -e POSTGRES_PASSWORD=postgres -p 5432:5432 pgvector/pgvector:pg17
bash harness/run_stage.sh
```

`run.json` holds the settings. Set `"dry_run": true` first: it makes and loads the data, checks the model is listed on OpenRouter, checks your balance and runs the answer key, with no model calls. Then set it to `false`. Results land in `results/<run_id>/`, with `score.md` on top.

Set `"answer_reasoning_effort": "low"`. Without it the model thinks so long on unfamiliar tables that half the answers run out of room before they write any SQL (that happened to me).

You can also run it from GitHub Actions: add the two keys as repo secrets and press Run workflow.

## How it works

![Two setups: same tables, question and agent; the second also gets the Auto Ontology guide](charts/setups-v2.png)

1. Make the data with `dataset/generate.py`. Its seeded, so every run gets exactly the same 267,000 rows, and loads them into Postgres as plain tables with no keys declared.
2. Build the ontology once with Auto Ontology, with Gemini 4 Neon as its model.
3. Ask the 19 questions, one model call per question per setup, using NVIDIA's own one-shot text-to-SQL prompt from their eval code. The two setups take turns question by question, so a spend cap would stop both at the same place.
4. Run every SQL answer on the data and compare it to the checked answer.

The schema is in both setups on purpose. A real analyst always has it, so the fair question is what the ontology adds on top of it.

A local proxy sits between Auto Ontology and the model. It logs every call with its cost and stops the run at a spend cap (`max_spend_usd` in `run.json`). If a model call fails, the run stops and says so instead of trying again.

## Results

![Right answers out of 19 for both setups](charts/right-answers.svg)

| | Table and column names only | Table and column names + Auto Ontology |
|---|---|---|
| Right answers | **1 of 19** | **18 of 19** |
| SQL that ran at all | 1 of 19 | 19 of 19 |

Two honest notes on the 18. One "right" answer is a near miss the matcher allows (a fill rate of 0.948 where I expected 0.947, because the model counted orders with a shipment and I counted orders marked shipped). The one "wrong" answer is a fair reading of a question I worded loosely: I asked how many orders "were shipped to" another state, the model counted only orders that actually shipped, and my answer counted all of them.

<details>
<summary>What the ontology got right and what it missed</summary>

| what | detail |
|---|---|
| Dates | all 6 date columns described as numbers in YYYYMMDD format |
| Links | all 10 links between tables found, including the two inside a table (child account to parent account, credit memo to the invoice it credits) |
| Code table | described `cd` as the lookup that turns codes into business labels |
| Cents | caught it on `amt_c` and `crlim_c`, missed it on `tot_c` and `frt_c` ("stored as an integer") |
| Units | called `up` the price per single unit. Its actually the price per pack (a case or box) |
| Codes it couldn't know | region, carrier and account status codes are explained nowhere, and it didn't pretend they were |

It describes 46 of the 56 columns.

</details>

## So should you use it?

If your tables look like this, yes. On data the model has never seen, the names alone weren't enough to even write SQL that runs, and the draft got the agent almost all the way. Check the money and unit lines before you trust it, those are the ones it got wrong here.

If your data is famous or tidy, you probably don't need it.

## Make it yours

Point it at your own database by replacing `dataset/generate.py`, `dataset/schema.sql`, `dataset/load.sh` and the questions in `dataset/evaluation.json` (each needs a question, a checked `SQL` and a `kind`). Change the model in `run.json`. Keep the dry run step, it catches a broken answer key before you spend anything.

## Data

Generated by `dataset/generate.py` from a fixed seed. No real people or companies. `dataset/SOURCE.md` lists the tables and row counts.

## License

MIT for the code (NVIDIA's Auto Ontology and eval code keep their Apache-2.0 licence).
