#!/usr/bin/env python3
"""Quality evaluation on the hidden set (spec/README.md "การวัดคุณภาพบนชุดวัดผลลับ", track B · hw-75b-7fhuqx).

  python3 ai/eval/eval_hidden.py --hidden ~/hidden_eval --manifest ~/hidden_eval/manifest.csv \
      --labels ~/hw/results/train/labels.json --model baseline --out ~/hw/results/quality/baseline_predictions.jsonl
  python3 ai/eval/eval_hidden.py ... --model trained  --out ~/hw/results/quality/predictions.jsonl

* ids come from manifest.csv, sent in ORDER (hw.order), 4 requests in flight (semaphore, FIFO = ORDER)
* 1 request per item, NO retry, timeout 60 s up to the last chunk; always via NGINX
  http://127.0.0.1:8080/v1/chat/completions (loopback only: hidden images never leave the machine)
* body = ai.common.prompt.build_body(served_model, build_system_prompt(labels), data_url, stream=True)
  -> stream=true · logprobs=true · top_logprobs=1 · temperature=0 · max_tokens=160 · include_usage
  same prompt / image bytes / temperature for baseline and trained; only the served model name differs
  (baseline -> $SERVED_BASE or "Qwen3-VL-2B-Instruct", trained -> "shopsnap"; override with --served-model)
* Authorization: Bearer $AI_API_KEY (or $VLLM_API_KEY) when set
* exactly one line per id (schema of predictions.jsonl, track B); each line flushed at once (dashboard reads progress)
  raw = hw.build_raw(text, logprobs, completion_tokens)  (logprobs = only the tokens of the category value)
  answer = hw.answer_from_raw(raw)  ALWAYS (K9: `python -m ai.common.hw check --pred <out>` must pass)
* failure -> answer null + error, never dropped, never resent:
    http != 200                      status = HTTP code, raw = {}
    timeout / connection error       status = 0 (request_id / x_upstream kept if headers arrived)
    stream cut before [DONE]         raw keeps the partial text but logprobs = [] (so answer_from_raw(raw) = null)
    text/logprobs not convertible    status 200, raw as received, answer_from_raw(raw) = null
"""
from __future__ import annotations

import argparse
import asyncio
import csv
import json
import mimetypes
import os
import sys
import time
from collections import Counter
from pathlib import Path
from urllib.parse import urlparse

APP_DIR = Path(__file__).resolve().parents[2]
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from ai.common.hw import TAG, answer_from_raw, build_raw, collect_stream, order, utc_ms  # noqa: E402
from ai.common.prompt import build_body, build_system_prompt, image_to_data_url  # noqa: E402

URL = "http://127.0.0.1:8080/v1/chat/completions"
CONCURRENCY = 4
TIMEOUT_S = 60
EXTS = (".jpg", ".jpeg", ".png", ".webp", ".bmp", "")
LOOPBACK = {"127.0.0.1", "localhost", "::1"}
DEFAULT_LABELS = "~/hw/results/train/labels.json"
SERVED = {"baseline": os.environ.get("SERVED_BASE") or "Qwen3-VL-2B-Instruct", "trained": "shopsnap"}
ERR_BODY_MAX = 300


def read_manifest(path: Path) -> list[str]:
    with open(path, newline="", encoding="utf-8") as f:
        ids = [str(r["id"]).strip() for r in csv.DictReader(f) if str(r.get("id", "")).strip()]
    if len(set(ids)) != len(ids):
        raise SystemExit("manifest has duplicate ids")
    if not ids:
        raise SystemExit(f"manifest has no ids: {path}")
    return ids


def find_image(hidden: Path, item_id: str) -> Path | None:
    for ext in EXTS:
        p = hidden / f"{item_id}{ext}"
        if p.is_file():
            return p
    found = sorted(p for p in hidden.glob(f"{item_id}.*") if p.is_file())
    return found[0] if found else None


def image_mime(path: Path) -> str:
    mime = mimetypes.guess_type(path.name)[0]
    return mime if mime and mime.startswith("image/") else "image/jpeg"


def api_key() -> str | None:
    return os.environ.get("AI_API_KEY") or os.environ.get("VLLM_API_KEY") or None


def parse_sse_lines(lines) -> tuple[list[dict], bool, str | None]:
    """SSE lines (str, already stripped of CR/LF) -> (chunks, saw_done, error-from-stream)."""
    chunks, done, err = [], False, None
    for line in lines:
        if not line.startswith("data:"):
            continue
        data = line[5:].strip()
        if data == "[DONE]":
            done = True
            break
        try:
            obj = json.loads(data)
        except ValueError:
            err = err or f"bad SSE chunk: {data[:80]!r}"
            continue
        if isinstance(obj, dict) and obj.get("error"):
            e = obj["error"]
            err = err or f"stream error: {(e.get('message') if isinstance(e, dict) else e)!s:.200}"
            continue
        chunks.append(obj)
    return chunks, done, err


def finish(rec: dict, text: str, lps: list[dict], ct: int | None, done: bool, err: str | None) -> dict:
    """Fill raw / answer / error of a record whose HTTP status was 200 (answer == answer_from_raw(raw) always)."""
    if ct is None and done and lps:
        ct = len(lps)  # vLLM returns exactly one logprob entry per generated token
    if not done and err is None:
        err = "stream ended before [DONE]"
    if err is not None:
        # incomplete answer: keep what the model sent as text, drop logprobs so the answer is null by construction
        rec["raw"] = {"text": text, "logprobs": [], "completion_tokens": ct}
        rec["answer"], rec["error"] = None, err
        return rec
    rec["raw"] = build_raw(text, lps, ct)
    rec["answer"] = answer_from_raw(rec["raw"])
    if rec["answer"] is None:
        rec["error"] = f"unparsable answer: {text[:120]!r}"
    return rec


async def one(session, aiohttp, url: str, model: str, served: str, system_prompt: str,
              item_id: str, path: Path | None, headers: dict) -> dict:
    rec = {"tag": TAG, "id": item_id, "model": model, "request_id": None, "x_upstream": None,
           "t_send": None, "t_recv": None, "status": 0, "raw": {}, "answer": None, "error": None}
    if path is None:
        rec["t_send"] = rec["t_recv"] = utc_ms()
        rec["error"] = "image file not found"
        return rec
    body = build_body(served, system_prompt, image_to_data_url(path.read_bytes(), image_mime(path)), stream=True)
    lines: list[str] = []
    rec["t_send"] = utc_ms()
    try:
        async with session.post(url, json=body, headers=headers) as resp:
            rec["status"] = resp.status
            rec["request_id"] = resp.headers.get("X-Request-Id")
            rec["x_upstream"] = resp.headers.get("X-Upstream")
            if resp.status != 200:
                txt = (await resp.read()).decode("utf-8", "replace")
                rec["t_recv"] = utc_ms()
                rec["error"] = f"http {resp.status}: {txt[:ERR_BODY_MAX]}".rstrip(": ")
                return rec
            cut = None
            try:
                async for raw_line in resp.content:
                    line = raw_line.decode("utf-8", "replace").rstrip("\r\n")
                    lines.append(line)
                    if line.strip() == "data: [DONE]":
                        break
            except aiohttp.ClientError as exc:  # connection dropped mid-stream (HTTP status stays 200)
                cut = f"stream ended before [DONE]: {type(exc).__name__}"
        rec["t_recv"] = utc_ms()
        chunks, done, err = parse_sse_lines(lines)
        text, lps, ct = collect_stream(chunks)
        return finish(rec, text, lps, ct, done, cut or err)
    except asyncio.TimeoutError:
        rec["t_recv"] = utc_ms()
        rec["status"], rec["raw"], rec["error"] = 0, {}, f"timeout {TIMEOUT_S}s"
    except Exception as exc:  # connection refused / reset / payload error
        rec["t_recv"] = utc_ms()
        rec["status"], rec["raw"], rec["error"] = 0, {}, f"{type(exc).__name__}: {exc}"
    return rec


def check_url(url: str) -> None:
    host = urlparse(url).hostname or ""
    if host not in LOOPBACK:
        raise SystemExit(f"refusing non-loopback url {url!r}: hidden_eval must not leave the machine")


async def run(args) -> int:
    import aiohttp
    check_url(args.url)
    hidden = Path(args.hidden).expanduser()
    manifest = Path(args.manifest).expanduser() if args.manifest else hidden / "manifest.csv"
    ids = order(read_manifest(manifest))
    labels_path = Path(args.labels).expanduser()
    if not labels_path.is_file():
        raise SystemExit(f"labels.json not found: {labels_path} (run ai/train/prepare_data.py first)")
    system_prompt = build_system_prompt(json.loads(labels_path.read_text(encoding="utf-8")))
    served = args.served_model or SERVED[args.model]
    out = Path(args.out).expanduser()
    if out.exists() and out.stat().st_size > 0 and not args.force:
        raise SystemExit(f"{out} already has results; one request per item, no resend (use --force to overwrite)")
    out.parent.mkdir(parents=True, exist_ok=True)
    headers = {"Accept": "text/event-stream"}
    if key := api_key():
        headers["Authorization"] = f"Bearer {key}"

    sem = asyncio.Semaphore(CONCURRENCY)
    lock = asyncio.Lock()
    done = bad = 0
    per_up: Counter = Counter()
    timeout = aiohttp.ClientTimeout(total=TIMEOUT_S)
    conn = aiohttp.TCPConnector(limit=CONCURRENCY)
    t0 = time.time()
    print(f"[eval_hidden] {len(ids)} items · model={args.model} served={served} url={args.url} "
          f"auth={'yes' if 'Authorization' in headers else 'no'}", flush=True)
    with open(out, "w", encoding="utf-8") as fh:
        async with aiohttp.ClientSession(timeout=timeout, connector=conn) as session:
            async def work(item_id):
                nonlocal done, bad
                async with sem:
                    rec = await one(session, aiohttp, args.url, args.model, served, system_prompt,
                                    item_id, find_image(hidden, item_id), headers)
                async with lock:
                    fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    fh.flush()
                    done += 1
                    bad += rec["error"] is not None
                    per_up[rec["x_upstream"] or "-"] += 1
                    if done % 10 == 0 or done == len(ids):
                        print(f"[eval_hidden] {done}/{len(ids)} errors={bad} {time.time() - t0:.0f}s", flush=True)

            # tasks are created in ORDER; the semaphore admits them FIFO, so requests start in ORDER
            await asyncio.gather(*(work(i) for i in ids))
    print(f"[eval_hidden] wrote {done} lines ({bad} errors) -> {out} · per_upstream={dict(per_up)}", flush=True)
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--hidden", default="~/hidden_eval")
    ap.add_argument("--manifest", default=None, help="default: <hidden>/manifest.csv")
    ap.add_argument("--model", choices=("baseline", "trained"), required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--labels", default=DEFAULT_LABELS, help=f"labels.json for the system prompt (default {DEFAULT_LABELS})")
    ap.add_argument("--served-model", default=None,
                    help="'model' field sent to vLLM (default baseline=$SERVED_BASE|Qwen3-VL-2B-Instruct, trained=shopsnap)")
    ap.add_argument("--url", default=URL, help="always NGINX; override only for tests (loopback only)")
    ap.add_argument("--force", action="store_true", help="overwrite a non-empty --out")
    return asyncio.run(run(ap.parse_args(argv)))


if __name__ == "__main__":
    sys.exit(main())
