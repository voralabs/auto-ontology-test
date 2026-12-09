#!/usr/bin/env bash
# One run of the ERP test inside GitHub Actions: generate and load the sample distributor ERP data, build Auto Ontology with one
# model, ask the questions under the two setups (one run each), score. Options: ../run.json.
# Needs OPENROUTER_API_KEY (chat) and OPENAI_API_KEY (embeddings Auto Ontology needs while building),
# Postgres+pgvector on localhost:5432.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BUILD="$(dirname "$HERE")"
SHARED="$HERE"
CFG="$BUILD/run.json"
RUN_ID="$(jq -r '.run_id' "$CFG")"
export CHAT_MODEL="$(jq -r '.chat_model' "$CFG")"
MIN_BALANCE="$(jq -r '.min_openrouter_balance // 6' "$CFG")"
export MAX_SPEND_USD="$(jq -r '.max_spend_usd // 5' "$CFG")"
BUILD_MAX_OUT="$(jq -r '.build_max_output_tokens // 16000' "$CFG")"
export ANSWER_MAX_TOKENS="$(jq -r '.answer_max_output_tokens // 8000' "$CFG")"
DRY="$(jq -r '.dry_run // false' "$CFG")"
REUSE="$(jq -r '.reuse_build_from // ""' "$CFG")"
export ANSWER_REASONING_EFFORT="$(jq -r '.answer_reasoning_effort // ""' "$CFG")"
EVAL_COMMIT="6f83da4ce59846da653a41766062d5c97f3c1a41"
OUT="$BUILD/results/$RUN_ID"
mkdir -p "$OUT"
exec > >(tee -a "$OUT/run-log.txt") 2>&1
echo "== run=$RUN_ID model=$CHAT_MODEL cap=\$$MAX_SPEND_USD dry=$DRY $(date -u +%FT%TZ)"

# ---------- free checks before any paid call: the model exists and takes structured output; the balance is enough
curl -sS https://openrouter.ai/api/v1/models -o /tmp/models.json
jq -c --arg m "$CHAT_MODEL" '.data[] | select(.id==$m) | {id, prompt: .pricing.prompt, completion: .pricing.completion, ctx: .context_length, params: .supported_parameters}' /tmp/models.json > "$OUT/model-check.json" || true
cat "$OUT/model-check.json"
if [ ! -s "$OUT/model-check.json" ]; then echo "STOP: $CHAT_MODEL is not listed on OpenRouter"; exit 1; fi
if ! jq -e '.params | index("structured_outputs") or index("response_format")' "$OUT/model-check.json" >/dev/null; then
  echo "STOP: $CHAT_MODEL does not list structured output, which Auto Ontology needs"; exit 1; fi
BAL="$(curl -sS https://openrouter.ai/api/v1/credits -H "Authorization: Bearer ${OPENROUTER_API_KEY:-}" | jq -r '((.data.total_credits // 0) - (.data.total_usage // 0))' 2>/dev/null || echo 0)"
echo "openrouter balance before: \$$BAL (need \$$MIN_BALANCE)"
echo "{\"balance_before\": $BAL}" > "$OUT/balance-before.json"
if ! awk -v b="$BAL" -v m="$MIN_BALANCE" 'BEGIN{exit !(b+0 >= m+0)}'; then echo "STOP: balance too low"; exit 1; fi

# ---------- data: sample legacy ERP dataset of a supplies distributor (seeded, so every run gets the same rows)
export PGPASSWORD=postgres
P="psql -h localhost -U postgres -v ON_ERROR_STOP=1 -q"
python3 "$BUILD/dataset/generate.py" /tmp/erp
( cd /tmp/erp && sha256sum *.csv ) > "$OUT/data.sha256"
bash "$BUILD/dataset/load.sh" /tmp/erp erp -h localhost -U postgres
$P -c "create database auto_ontology" || true
$P -d auto_ontology -c "create extension if not exists vector" -c "create extension if not exists pg_trgm"
$P -c "do \$\$ begin if not exists (select from pg_roles where rolname='reader') then create role reader login password 'reader'; end if; end \$\$"
$P -d erp -c "grant usage on schema erp to reader" -c "grant select on all tables in schema erp to reader"
echo "loaded: $($P -d erp -Atc 'select count(*) from erp.oh') orders"
# the names-only context: every table and its column names, nothing else
$P -d erp -Atc "select 'erp.'||table_name||': '||string_agg(column_name, ', ' order by ordinal_position) from information_schema.columns where table_schema='erp' group by table_name order by table_name" > "$OUT/names.txt"
sed -i '1i -- Tables in this database and their columns' "$OUT/names.txt"

# ---------- NVIDIA's eval harness (pinned) + Auto Ontology (pinned by the harness)
EVAL=/tmp/auto-ontology-eval
[ -d "$EVAL" ] || git clone -q https://github.com/NVIDIA/auto-ontology-eval "$EVAL"
git -C "$EVAL" checkout -q "$EVAL_COMMIT"
cat > "$EVAL/.env" <<ENV
POSTGRES_HOST=localhost
POSTGRES_PORT=5432
POSTGRES_USER=postgres
POSTGRES_PASSWORD=postgres
POSTGRES_DATABASE=auto_ontology
CONNECTION_STRINGS=postgresql://reader:reader@localhost:5432/erp
DEFAULT_MODELS_API_KEY=local-proxy
REASONING_ENDPOINT=http://127.0.0.1:8787/v1
REASONING_MODEL=openai/auto-ontology-chat
REASONING_API_KEY=local-proxy
NON_REASONING_ENDPOINT=http://127.0.0.1:8787/v1
NON_REASONING_MODEL=openai/auto-ontology-chat
NON_REASONING_API_KEY=local-proxy
EMBED_ENDPOINT=http://127.0.0.1:8787/v1
EMBED_MODEL=openai/text-embedding-3-large
EMBED_API_KEY=local-proxy
RERANK_ENDPOINT=http://127.0.0.1:8787/v1/rerank
RERANK_MODEL=embedding-cosine
RERANK_API_KEY=local-proxy
ENV
cd "$EVAL"
uv sync -q
DSN="postgresql://reader:reader@localhost:5432/erp"

if [ "$DRY" = "true" ]; then
  echo "== dry run: no model calls"
  cp "$OUT/names.txt" /tmp/fake-draft.txt   # stand-in for the ontology text, so the prompts can be checked
  uv run python "$HERE/run_setups.py" --questions "$BUILD/dataset/evaluation.json" --names "$OUT/names.txt" \
    --draft /tmp/fake-draft.txt --dsn "$DSN" --out "$OUT/dry" --dry-run
  python3 "$HERE/score_ecom.py" --selftest "$BUILD/dataset/evaluation.json"
  exit 0
fi

# ---------- one proxy for everything, with the spend cap and a per-call output cap
start_proxy() {
  PROXY_PORT=8787 PROXY_LOG="$OUT/proxy-calls.jsonl" python3 "$SHARED/proxy.py" >> "$OUT/proxy.out" 2>&1 &
  echo $! > /tmp/proxy-pid
  for i in $(seq 1 30); do curl -sf http://127.0.0.1:8787/_health >/dev/null && return 0; sleep 1; done
  echo "proxy did not start"; return 1
}
stop_proxy() { kill "$(cat /tmp/proxy-pid)" 2>/dev/null || true; sleep 1; }
trap stop_proxy EXIT

if [ -n "$REUSE" ]; then
  # reuse the ontology an earlier run already built (no build calls, nothing spent on it)
  echo "== reusing the ontology built in results/$REUSE"
  cp "$BUILD/results/$REUSE/ontology-export.json" "$BUILD/results/$REUSE/ontology-as-text.txt" "$OUT/"
  : > "$OUT/proxy-calls.jsonl"
else
# ---------- 1) build the ontology once with the model
  MAX_OUTPUT_TOKENS="$BUILD_MAX_OUT" start_proxy
  echo "== build"
  PROXY_PORT=8787 uv run python "$SHARED/pipeline.py" build --db erp --out "$OUT" || echo "BUILD FAILED"
  PROXY_PORT=8787 uv run python "$SHARED/pipeline.py" export --out "$OUT" || echo "EXPORT FAILED"
  echo "spent after build: $(curl -sf http://127.0.0.1:8787/_health | jq -r .spent_usd)"
  stop_proxy
  if grep -q '"kind": "spend_cap"' "$OUT/proxy-calls.jsonl" 2>/dev/null; then echo "STOP: spend cap reached during the build"; exit 1; fi
  N_DESC="$(jq '[.catalog_column[]? | select(.description != null and .description != "")] | length' "$OUT/ontology-export.json" 2>/dev/null || echo 0)"
  echo "columns with a drafted description: $N_DESC"
  if [ "${N_DESC:-0}" -lt 10 ]; then echo "STOP: the build produced too little to test; not asking any questions"; exit 1; fi
  python3 "$HERE/render_full.py" "$OUT/ontology-export.json" erp > "$OUT/ontology-as-text.txt"
  echo "ontology text: $(wc -c < "$OUT/ontology-as-text.txt") chars"
fi

# ---------- 2) ask the questions: names only, then names plus the ontology (one run each)
BUILD_SPENT="$(jq -s '[.[] | .cost // 0] | add // 0' "$OUT/proxy-calls.jsonl")"
echo "answer reasoning effort: ${ANSWER_REASONING_EFFORT:-model default}"
LEFT="$(awk -v c="$MAX_SPEND_USD" -v s="$BUILD_SPENT" 'BEGIN{printf "%.4f", c - s}')"
echo "build spent \$$BUILD_SPENT; cap left for the answers \$$LEFT"
if ! awk -v l="$LEFT" 'BEGIN{exit !(l+0 >= 0.5)}'; then echo "STOP: less than \$0.50 of the cap left for the answers"; exit 1; fi
MAX_SPEND_USD="$LEFT" MAX_OUTPUT_TOKENS="$ANSWER_MAX_TOKENS" start_proxy
uv run python "$HERE/run_setups.py" --questions "$BUILD/dataset/evaluation.json" --names "$OUT/names.txt" \
  --draft "$OUT/ontology-as-text.txt" --dsn "$DSN" --out "$OUT" || echo "ANSWERS STOPPED EARLY"
echo "spent on the answers: \$$(curl -sf http://127.0.0.1:8787/_health | jq -r .spent_usd)"
stop_proxy

python3 "$HERE/score_ecom.py" "$OUT" || echo "SCORE FAILED"
BAL2="$(curl -sS https://openrouter.ai/api/v1/credits -H "Authorization: Bearer ${OPENROUTER_API_KEY:-}" | jq -r '((.data.total_credits // 0) - (.data.total_usage // 0))' 2>/dev/null || echo 0)"
echo "openrouter balance after: \$$BAL2"
echo "{\"balance_before\": $BAL, \"balance_after\": $BAL2}" > "$OUT/balance.json"

for f in $(find "$OUT" -type f); do
  for v in "${OPENROUTER_API_KEY:-}" "${OPENAI_API_KEY:-}"; do
    [ -n "$v" ] && grep -qF "$v" "$f" && sed -i "s|$v|***|g" "$f" && echo "scrubbed a secret from $(basename "$f")" || true
  done
done
echo "== done $(date -u +%FT%TZ)"
