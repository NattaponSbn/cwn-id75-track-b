#!/usr/bin/env python3
"""Fake NGINX + vLLM (OpenAI chat/completions, SSE stream) for ShopSnap track B.

Local tests only (no GPU).  Any POST path is treated as chat/completions.
  * stream=true  -> SSE chunks: each token is one chunk with delta.content and
    choices[0].logprobs.content=[{token, logprob, top_logprobs}], then (if
    stream_options.include_usage) a usage chunk with choices=[], then `data: [DONE]`.
  * stream=false -> one JSON body (same text/logprobs/usage).
  * Headers: X-Request-Id (32 hex), X-Upstream (rotates over --upstreams, default 8001/8002).
  * Bearer: when --api-key / env AI_API_KEY is set the header must match (else 401);
    when no key is configured the check is skipped.
  * Timing: first content chunk after --latency-ms (= TTFT), then --tps tokens/s.
  * Errors: --error-rate (random), --mode, or per-request header `X-Fake-Mode`.
    modes: ok | http503 | hang (never answers) | truncate (stream cut before [DONE])
           | short (completion_tokens = 1) | badjson (text is not JSON)
GET /health and GET /v1/models are answered too.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import random
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from itertools import cycle

TAG = "hw-75b-7fhuqx"
MODEL = "shopsnap-vlm"
MODES = ("ok", "http503", "hang", "truncate", "short", "badjson")
CATEGORIES = ("Apparel", "Accessories", "Footwear", "Personal Care")
GENDERS = ("Men", "Women", "Unisex")
COLOURS = ("Black", "White", "Blue", "Red")
DESCRIPTION = "A plain product photographed on a white background."
PROMPT_TOKENS = 280


def build_pieces(seed_bytes: bytes, conf_pct: int, mode: str = "ok"):
    """Return [(token, logprob)] whose concatenation is the JSON answer.

    The category value is exactly one token; its logprob = ln(conf_pct/100) (conf_pct>=1)
    so floor(exp(sum)*100) == conf_pct up to float rounding; every other token is 0.0.
    """
    h = hashlib.sha256(seed_bytes).digest()
    cat, gen, col = CATEGORIES[h[0] % 4], GENDERS[h[1] % 3], COLOURS[h[2] % 4]
    if mode == "badjson":
        return [("not", 0.0), (" json", 0.0)]
    lp = math.log(max(conf_pct, 1) / 100.0 + 1e-9) if conf_pct < 100 else 0.0
    pieces = [('{"category": "', 0.0), (cat, lp), ('", "gender": "', 0.0), (gen, 0.0),
              ('", "colour": "', 0.0), (col, 0.0), ('", "description": "', 0.0)]
    words = DESCRIPTION.split(" ")
    pieces += [((w if i == 0 else " " + w), 0.0) for i, w in enumerate(words)]
    pieces.append(('"}', 0.0))
    return pieces


class FakeNGINX(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 1024

    def __init__(self, address, *, latency_ms: float = 20.0, error_rate: float = 0.0,
                 upstreams: tuple[str, ...] = ("127.0.0.1:8001", "127.0.0.1:8002"), seed: int = 1,
                 tps: float = 200.0, conf_pct: int = 90, mode: str = "ok",
                 api_key: str | None = None, hang_s: float = 120.0):
        super().__init__(address, Handler)
        self.latency_ms = latency_ms
        self.error_rate = error_rate
        self.upstreams = cycle(upstreams)
        self.upstream_lock = threading.Lock()
        self.rng = random.Random(seed)
        self.rng_lock = threading.Lock()
        self.tps = tps
        self.conf_pct = conf_pct
        self.mode = mode
        self.api_key = api_key or None
        self.hang_s = hang_s

    def handle_error(self, request, client_address):
        pass  # clients that drop the connection (timeouts, truncate tests) are expected

    def next_upstream(self) -> str:
        with self.upstream_lock:
            return next(self.upstreams)

    def should_error(self) -> bool:
        with self.rng_lock:
            return self.rng.random() < self.error_rate


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        return

    # ---- helpers
    def _headers(self, status, ctype, rid, up, length=None, chunked=False):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        if length is not None:
            self.send_header("Content-Length", str(length))
        if chunked:
            self.send_header("Transfer-Encoding", "chunked")
            self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Request-Id", rid)
        self.send_header("X-Upstream", up)
        self.end_headers()

    def _json(self, status, obj, rid, up):
        body = json.dumps(obj).encode()
        self._headers(status, "application/json", rid, up, length=len(body))
        self._write(body)

    def _write(self, data: bytes):
        self.wfile.write(data)
        self.wfile.flush()

    def _chunk(self, text: str):
        data = text.encode()
        self._write(f"{len(data):x}\r\n".encode() + data + b"\r\n")

    def _sse(self, obj):
        self._chunk("data: " + (obj if isinstance(obj, str) else json.dumps(obj)) + "\n\n")

    def _authorized(self) -> bool:
        key = self.server.api_key
        return key is None or self.headers.get("Authorization", "") == f"Bearer {key}"

    # ---- routes
    def do_GET(self):
        s: FakeNGINX = self.server
        rid, up = uuid.uuid4().hex, s.next_upstream()
        if self.path.startswith("/health"):
            return self._json(200, {"status": "ok"}, rid, up)
        if not self._authorized():
            return self._json(401, {"error": {"message": "unauthorized", "type": "authentication_error"}}, rid, up)
        if self.path.rstrip("/").endswith("/models"):
            return self._json(200, {"object": "list", "data": [{"id": MODEL, "object": "model"}]}, rid, up)
        self._json(200, {"status": "ok"}, rid, up)

    def do_POST(self):
        s: FakeNGINX = self.server
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        raw = self.rfile.read(length) if length > 0 else b""
        rid, up = uuid.uuid4().hex, s.next_upstream()
        if not self._authorized():
            return self._json(401, {"error": {"message": "unauthorized", "type": "authentication_error"}}, rid, up)
        try:
            body = json.loads(raw) if raw[:1] == b"{" else {}
        except ValueError:
            body = {}
        stream = bool(body.get("stream"))
        include_usage = bool((body.get("stream_options") or {}).get("include_usage"))
        want_lp = bool(body.get("logprobs"))
        max_tokens = int(body.get("max_tokens") or 160)

        mode = (self.headers.get("X-Fake-Mode") or s.mode).lower()
        if mode not in MODES:
            mode = "ok"
        if mode == "ok" and s.should_error():
            mode = "http503"
        try:
            if mode == "hang":
                time.sleep(s.hang_s)
                return
            time.sleep(s.latency_ms / 1000.0)
            if mode == "http503":
                return self._json(503, {"error": {"message": "simulated upstream error", "type": "server_error"}}, rid, up)
            pieces = build_pieces(raw, s.conf_pct, mode)[:max_tokens]
            if mode == "short":
                pieces = pieces[:1]
            text = "".join(t for t, _ in pieces)
            usage = {"prompt_tokens": PROMPT_TOKENS, "completion_tokens": len(pieces),
                     "total_tokens": PROMPT_TOKENS + len(pieces)}
            lp_items = [{"token": t, "logprob": lp, "bytes": list(t.encode()), "top_logprobs": []}
                        for t, lp in pieces]
            base = {"id": "chatcmpl-" + rid, "object": "chat.completion.chunk",
                    "created": int(time.time()), "model": MODEL}
            if not stream:
                obj = {**base, "object": "chat.completion",
                       "choices": [{"index": 0, "message": {"role": "assistant", "content": text},
                                    "logprobs": {"content": lp_items} if want_lp else None,
                                    "finish_reason": "stop"}], "usage": usage}
                return self._json(200, obj, rid, up)
            self._headers(200, "text/event-stream", rid, up, chunked=True)
            gap = 1.0 / s.tps if s.tps > 0 else 0.0
            cut = len(pieces) // 2 if mode == "truncate" else len(pieces)
            for i, (tok, lp) in enumerate(pieces[:cut]):
                if i:
                    time.sleep(gap)
                choice = {"index": 0, "delta": {"content": tok}, "finish_reason": None}
                if want_lp:
                    choice["logprobs"] = {"content": [lp_items[i]]}
                self._sse({**base, "choices": [choice]})
            if mode == "truncate":
                self.close_connection = True  # no usage, no [DONE], no terminating chunk
                return
            self._sse({**base, "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]})
            if include_usage:
                self._sse({**base, "choices": [], "usage": usage})
            self._sse("[DONE]")
            self._write(b"0\r\n\r\n")
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8080)
    p.add_argument("--latency-ms", type=float, default=20.0, help="delay before the first content chunk (TTFT)")
    p.add_argument("--tps", type=float, default=200.0, help="tokens/s after the first token (0 = no pacing)")
    p.add_argument("--conf-pct", type=int, default=90, help="confidence encoded in the category logprob (1..100)")
    p.add_argument("--error-rate", type=float, default=0.0, help="probability 0..1 of HTTP 503")
    p.add_argument("--mode", default="ok", choices=MODES)
    p.add_argument("--upstreams", default="127.0.0.1:8001,127.0.0.1:8002",
                   help="comma-separated labels rotated per request for X-Upstream")
    p.add_argument("--api-key-env", default="AI_API_KEY", help="env var holding the Bearer key (empty = no check)")
    p.add_argument("--seed", type=int, default=1)
    a = p.parse_args(argv)
    upstreams = tuple(x.strip() for x in a.upstreams.split(",") if x.strip())
    if not 1 <= a.port <= 65535 or a.latency_ms < 0 or a.tps < 0:
        p.error("port must be 1..65535; latency-ms and tps must be non-negative")
    if not 0 <= a.error_rate <= 1:
        p.error("error-rate must be between 0 and 1")
    if not 1 <= a.conf_pct <= 100:
        p.error("conf-pct must be 1..100")
    if not upstreams:
        p.error("at least one upstream is required")
    server = FakeNGINX((a.host, a.port), latency_ms=a.latency_ms, error_rate=a.error_rate,
                       upstreams=upstreams, seed=a.seed, tps=a.tps, conf_pct=a.conf_pct,
                       mode=a.mode, api_key=os.environ.get(a.api_key_env))
    print(f"fake NGINX/vLLM ({TAG}) listening on http://{a.host}:{a.port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
