"""Local OpenAI-compatible proxy that lets Auto Ontology run without an NVIDIA key.

Auto Ontology talks to three kinds of endpoint: chat (reasoning + non-reasoning),
embeddings, and a NeMo reranker. In this run:

  chat        -> OpenRouter, model forced to $CHAT_MODEL (default: NVIDIA Nemotron 3.5 Lightning,
                 the same model family Auto Ontology ships with)
  embeddings  -> OpenAI text-embedding-3-large at 2048 dims (Auto Ontology's vector size)
  rerank      -> cosine similarity on those same embeddings (stand-in for the NeMo reranker)

Every call is logged to $PROXY_LOG as one JSON line with the current tag, tokens and cost,
so the harness can report cost per question and per arm. Keys come from the environment
(GitHub Actions secrets) and are never logged.
Stdlib only.
"""
from __future__ import annotations

import json
import math
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

OR_KEY = os.environ.get("OPENROUTER_API_KEY", "")
OA_KEY = os.environ.get("OPENAI_API_KEY", "")
CHAT_MODEL = os.environ.get("CHAT_MODEL", "nvidia/nemotron-3.5-lightning")
EMBED_MODEL = os.environ.get("EMBED_REAL_MODEL", "text-embedding-3-large")
EMBED_DIMS = int(os.environ.get("EMBED_DIMS", "2048"))
EMBED_PRICE = float(os.environ.get("EMBED_PRICE_PER_TOKEN", "0.00000013"))
LOG = os.environ.get("PROXY_LOG", "proxy-calls.jsonl")
# "openai-direct/<model>" sends chat straight to OpenAI instead of OpenRouter (used after the
# OpenRouter balance ran out). Cost is computed from usage with these prices (USD per token).
DIRECT = CHAT_MODEL.startswith("openai-direct/")
DIRECT_MODEL = CHAT_MODEL.split("/", 1)[1] if DIRECT else ""
PRICE_IN = float(os.environ.get("CHAT_PRICE_IN", "0.00000025"))
PRICE_CACHED = float(os.environ.get("CHAT_PRICE_CACHED", "0.000000025"))
PRICE_OUT = float(os.environ.get("CHAT_PRICE_OUT", "0.000002"))
OPENAI_CHAT_PARAMS = {"model", "messages", "max_completion_tokens", "stream", "stream_options", "tools",
                      "tool_choice", "response_format", "parallel_tool_calls", "n", "stop", "seed",
                      "reasoning_effort", "user", "logit_bias", "temperature", "top_p"}
PORT = int(os.environ.get("PROXY_PORT", "8787"))
# Optional guards (off unless set): stop all paid calls once this proxy has spent MAX_SPEND_USD,
# and cap the output tokens of any one chat call at MAX_OUTPUT_TOKENS.
MAX_SPEND = float(os.environ.get("MAX_SPEND_USD", "0") or 0)
MAX_OUT = int(os.environ.get("MAX_OUTPUT_TOKENS", "0") or 0)
_spent = {"usd": 0.0}

_tag = {"value": "untagged"}
_lock = threading.Lock()


def log(rec: dict) -> None:
    _spent["usd"] += float(rec.get("cost") or 0)
    rec["ts"] = round(time.time(), 3)
    rec["tag"] = _tag["value"]
    with _lock, open(LOG, "a") as f:
        f.write(json.dumps(rec) + "\n")


def upstream(url: str, key: str, body: dict, timeout: float = 600):
    data = json.dumps(body).encode()
    req = urllib.request.Request(url, data=data, method="POST", headers={
        "Content-Type": "application/json", "Authorization": f"Bearer {key}",
        "X-Title": "auto-ontology-test"})
    return urllib.request.urlopen(req, timeout=timeout)


def with_retries(fn, tries: int = 5):
    """Retry transient upstream errors. OpenRouter answers 402 with reason
    in_flight_budget_exhausted when too many requests are open at once for the
    account's credit balance: wait (Retry-After if given) and try again, up to
    about 10 minutes, instead of failing the question."""
    import io
    i, waited = 0, 0.0
    while True:
        try:
            return fn()
        except urllib.error.HTTPError as e:
            if e.code == 402:
                body = e.read()
                if b"in_flight" in body and waited < 600:
                    try:
                        ra = float(e.headers.get("Retry-After") or 0)
                    except (TypeError, ValueError):
                        ra = 0
                    pause = max(ra, min(30.0, 3.0 * (i + 1)))
                    log({"kind": "wait", "status": 402, "secs": pause})
                    time.sleep(pause)
                    waited += pause
                    i += 1
                    continue
                raise urllib.error.HTTPError(e.url, e.code, e.msg, e.headers, io.BytesIO(body))
            if e.code in (408, 409, 429, 500, 502, 503, 504) and i < tries - 1:
                time.sleep(2 ** i + 1)
                i += 1
                continue
            raise
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if i < tries - 1:
                time.sleep(2 ** i + 1)
                i += 1
                continue
            raise


def direct_cost(usage: dict) -> float:
    cached = ((usage.get("prompt_tokens_details") or {}).get("cached_tokens") or 0)
    fresh = (usage.get("prompt_tokens") or 0) - cached
    return round(fresh * PRICE_IN + cached * PRICE_CACHED + (usage.get("completion_tokens") or 0) * PRICE_OUT, 8)


def embed(texts: list[str]) -> tuple[list[list[float]], int]:
    body = {"model": EMBED_MODEL, "input": texts, "dimensions": EMBED_DIMS, "encoding_format": "float"}
    with with_retries(lambda: upstream("https://api.openai.com/v1/embeddings", OA_KEY, body)) as r:
        out = json.loads(r.read())
    vecs = [d["embedding"] for d in sorted(out["data"], key=lambda d: d["index"])]
    return vecs, out.get("usage", {}).get("total_tokens", 0)


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):  # quiet
        pass

    def _json(self, code: int, obj) -> None:
        raw = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _body(self) -> dict:
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}")

    def do_GET(self):
        if self.path.rstrip("/").endswith("/models"):
            return self._json(200, {"object": "list", "data": [{"id": CHAT_MODEL, "object": "model"}]})
        if self.path == "/_health":
            return self._json(200, {"ok": True, "chat_model": CHAT_MODEL, "embed_model": EMBED_MODEL,
                                    "spent_usd": round(_spent["usd"], 4)})
        self._json(404, {"error": "not found"})

    def do_POST(self):
        try:
            body = self._body()
            p = self.path.rstrip("/")
            if p == "/_tag":
                _tag["value"] = str(body.get("tag", "untagged"))
                return self._json(200, {"ok": True, "spent_usd": round(_spent["usd"], 4)})
            if MAX_SPEND and _spent["usd"] >= MAX_SPEND:
                log({"kind": "spend_cap", "path": self.path, "spent": round(_spent["usd"], 4)})
                return self._json(402, {"error": {"message": f"spend cap {MAX_SPEND} reached", "code": 402}})
            if p.endswith("/chat/completions"):
                return self.chat(body)
            if p.endswith("/embeddings"):
                return self.embeddings(body)
            if p.endswith("/rerank") or p.endswith("/ranking"):
                return self.rerank(body)
            self._json(404, {"error": f"no route {self.path}"})
        except urllib.error.HTTPError as e:
            detail = e.read().decode(errors="replace")[:2000]
            log({"kind": "error", "path": self.path, "status": e.code, "detail": detail[:500]})
            self._json(e.code, {"error": {"message": detail, "code": e.code}})
        except Exception as e:  # noqa: BLE001
            log({"kind": "error", "path": self.path, "status": 500, "detail": repr(e)[:500]})
            self._json(502, {"error": {"message": repr(e)}})

    def chat(self, body: dict):
        asked = body.get("model")
        if DIRECT:
            url, key = "https://api.openai.com/v1/chat/completions", OA_KEY
            if "max_tokens" in body and "max_completion_tokens" not in body:
                body["max_completion_tokens"] = body.pop("max_tokens")
            body = {k: v for k, v in body.items() if k in OPENAI_CHAT_PARAMS}
            if DIRECT_MODEL.startswith(("gpt-5", "o")):
                body.pop("temperature", None)
                body.pop("top_p", None)
            body["model"] = DIRECT_MODEL
            if body.get("stream"):
                body["stream_options"] = {"include_usage": True}
        else:
            url, key = "https://openrouter.ai/api/v1/chat/completions", OR_KEY
            body["model"] = CHAT_MODEL
            body["usage"] = {"include": True}
            if MAX_OUT:
                asked_max = body.pop("max_completion_tokens", None) or body.get("max_tokens")
                body["max_tokens"] = min(int(asked_max), MAX_OUT) if asked_max else MAX_OUT
            if body.get("response_format") or body.get("tools"):
                body.setdefault("provider", {})["require_parameters"] = True
        t0 = time.time()
        if body.get("stream"):
            r = with_retries(lambda: upstream(url, key, body))
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            usage = {}
            for line in r:
                if line.startswith(b"data: ") and b'"usage"' in line:
                    try:
                        usage = json.loads(line[6:]).get("usage") or usage
                    except ValueError:
                        pass
                self.wfile.write(f"{len(line):x}\r\n".encode() + line + b"\r\n")
                self.wfile.flush()
            self.wfile.write(b"0\r\n\r\n")
            r.close()
        else:
            with with_retries(lambda: upstream(url, key, body)) as r:
                out = json.loads(r.read())
            usage = out.get("usage") or {}
            self._json(200, out)
        log({"kind": "chat", "asked_model": asked, "model": CHAT_MODEL, "stream": bool(body.get("stream")),
             "structured": bool(body.get("response_format")), "tools": bool(body.get("tools")),
             "prompt_tokens": usage.get("prompt_tokens", 0), "completion_tokens": usage.get("completion_tokens", 0),
             "cost": (usage.get("cost", 0) or 0) if not DIRECT else direct_cost(usage), "secs": round(time.time() - t0, 2)})

    def embeddings(self, body: dict):
        inp = body.get("input")
        texts = [inp] if isinstance(inp, str) else list(inp or [])
        vecs, toks = embed(texts)
        log({"kind": "embed", "n": len(texts), "prompt_tokens": toks, "cost": toks * EMBED_PRICE})
        self._json(200, {"object": "list", "model": EMBED_MODEL,
                         "data": [{"object": "embedding", "index": i, "embedding": v} for i, v in enumerate(vecs)],
                         "usage": {"prompt_tokens": toks, "total_tokens": toks}})

    def rerank(self, body: dict):
        q = body.get("query")
        q = q.get("text") if isinstance(q, dict) else q
        docs = body.get("documents") or [d.get("text", "") for d in body.get("passages", [])]
        docs = [d.get("text", "") if isinstance(d, dict) else str(d) for d in docs]
        if not docs:
            return self._json(200, {"results": [], "rankings": []})
        vecs, toks = embed([q or ""] + [d or " " for d in docs])
        qv = vecs[0]
        qn = math.sqrt(sum(x * x for x in qv)) or 1.0

        def cos(v):
            return sum(a * b for a, b in zip(qv, v)) / (qn * (math.sqrt(sum(x * x for x in v)) or 1.0))

        scored = sorted(((i, cos(v)) for i, v in enumerate(vecs[1:])), key=lambda t: -t[1])
        top = body.get("top_n") or len(scored)
        log({"kind": "rerank", "n": len(docs), "prompt_tokens": toks, "cost": toks * EMBED_PRICE})
        self._json(200, {"results": [{"index": i, "relevance_score": s} for i, s in scored[:top]],
                         "rankings": [{"index": i, "logit": s} for i, s in scored[:top]]})


if __name__ == "__main__":
    if not OR_KEY or not OA_KEY:
        sys.exit("OPENROUTER_API_KEY and OPENAI_API_KEY must be set")
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), H)
    print(f"proxy on 127.0.0.1:{PORT} chat={CHAT_MODEL} embed={EMBED_MODEL}/{EMBED_DIMS}", flush=True)
    srv.serve_forever()
