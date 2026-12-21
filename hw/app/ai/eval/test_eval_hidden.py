"""Track B contract tests for the hidden evaluation runner."""
from __future__ import annotations

import asyncio
import csv
import json
import math
import sys
import threading
from pathlib import Path

from ai.common.hw import TAG, answer_from_raw, order
from ai.eval import eval_hidden


def _inputs(tmp_path: Path, ids: list[str]) -> tuple[Path, Path, Path]:
    hidden = tmp_path / "hidden"
    hidden.mkdir()
    for item_id in ids:
        (hidden / f"{item_id}.jpg").write_bytes(b"not-decoded-by-fake")
    manifest = hidden / "manifest.csv"
    with manifest.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["id", "sha256"])
        writer.writerows((item_id, "unused") for item_id in ids)
    labels = tmp_path / "labels.json"
    labels.write_text(json.dumps({"category": ["Apparel"], "gender": ["Men"],
                                  "colour": ["Blue"]}), encoding="utf-8")
    return hidden, manifest, labels


def test_read_manifest_rejects_duplicate_and_empty_ids(tmp_path: Path) -> None:
    manifest = tmp_path / "manifest.csv"
    manifest.write_text("id,sha256\na,one\na,two\n", encoding="utf-8")
    try:
        eval_hidden.read_manifest(manifest)
    except SystemExit as exc:
        assert "duplicate" in str(exc)
    else:
        raise AssertionError("duplicate manifest ids must be rejected")
    manifest.write_text("id,sha256\n,one\n", encoding="utf-8")
    try:
        eval_hidden.read_manifest(manifest)
    except SystemExit as exc:
        assert "no ids" in str(exc)
    else:
        raise AssertionError("empty manifest must be rejected")


def test_parse_sse_and_finish_recompute_answer_from_raw() -> None:
    text = '{"category":"Apparel","gender":"Men","colour":"Blue","description":"A blue shirt for daily wear."}'
    cat_start = text.index("Apparel")
    chunks = [
        {"choices": [{"delta": {"content": text[:cat_start]}, "logprobs": {"content": [
            {"token": text[:cat_start], "logprob": 0.0}]}}]},
        {"choices": [{"delta": {"content": "Apparel"}, "logprobs": {"content": [
            {"token": "Apparel", "logprob": math.log(0.91)}]}}]},
        {"choices": [{"delta": {"content": text[cat_start + len("Apparel"): ]}, "logprobs": {"content": [
            {"token": text[cat_start + len("Apparel"): ], "logprob": 0.0}]}}]},
        {"choices": [], "usage": {"completion_tokens": 3}},
    ]
    lines = [*("data: " + json.dumps(chunk) for chunk in chunks), "data: [DONE]"]
    parsed, done, error = eval_hidden.parse_sse_lines(lines)
    assert parsed == chunks and done and error is None
    text_out, lps, count = eval_hidden.collect_stream(parsed)
    rec = eval_hidden.finish({"status": 200, "error": None}, text_out, lps, count, done, error)
    assert rec["raw"] == {"text": text, "logprobs": [{"token": "Apparel", "logprob": math.log(0.91)}],
                          "completion_tokens": 3}
    assert rec["answer"] == answer_from_raw(rec["raw"])
    assert rec["answer"]["conf_pct"] == 91
    assert rec["error"] is None


def test_parse_sse_rejects_bad_chunks_and_incomplete_stream_is_null() -> None:
    chunks, done, error = eval_hidden.parse_sse_lines(["event: message", "data: nope", "data: [DONE]"])
    assert chunks == [] and done and error.startswith("bad SSE chunk:")
    rec = eval_hidden.finish({"status": 200}, '{"category":"Apparel"}', [], 1, False, None)
    assert rec["answer"] is None
    assert rec["raw"] == {"text": '{"category":"Apparel"}', "logprobs": [], "completion_tokens": 1}
    assert "before [DONE]" in rec["error"]


def test_loopback_guard() -> None:
    eval_hidden.check_url("http://127.0.0.1:8080/v1/chat/completions")
    for url in ("http://example.com/v1/chat/completions", "http://192.168.1.2:8080/v1/chat/completions"):
        try:
            eval_hidden.check_url(url)
        except SystemExit as exc:
            assert "non-loopback" in str(exc)
        else:
            raise AssertionError("hidden images must not be sent to a non-loopback host")


def test_order_and_fake_upstream_end_to_end(tmp_path: Path, monkeypatch) -> None:
    """Exercise actual HTTP/SSE handling against ai/loadgen/fake_upstream.py's server."""
    import aiohttp
    from ai.loadgen.fake_upstream import FakeNGINX

    ids = ["item-z", "item-a", "item-k", "item-b"]  # deliberately not ORDER
    hidden, manifest, labels = _inputs(tmp_path, ids)
    out = tmp_path / "predictions.jsonl"
    server = FakeNGINX(("127.0.0.1", 0), latency_ms=1, tps=5000, conf_pct=91,
                       upstreams=("127.0.0.1:8001", "127.0.0.1:8002"), api_key="test-key")
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    port = server.server_address[1]
    monkeypatch.setenv("AI_API_KEY", "test-key")
    args = type("Args", (), {"url": f"http://127.0.0.1:{port}/v1/chat/completions",
                              "hidden": str(hidden), "manifest": str(manifest), "labels": str(labels),
                              "model": "trained", "served_model": None, "out": str(out), "force": False})()
    try:
        assert asyncio.run(eval_hidden.run(args)) == 0
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)

    records = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()]
    expected = order(ids)
    assert len(records) == len(ids)
    assert {row["id"] for row in records} == set(expected)
    assert all(row["tag"] == TAG and row["model"] == "trained" for row in records)
    assert all(row["status"] == 200 and row["error"] is None for row in records)
    assert all(row["x_upstream"] in {"127.0.0.1:8001", "127.0.0.1:8002"} for row in records)
    assert all(row["answer"] == answer_from_raw(row["raw"]) for row in records)
    assert all(row["answer"]["conf_pct"] == 91 for row in records)
    assert all(row["raw"]["completion_tokens"] > 1 for row in records)


def test_run_sends_requests_in_order_and_flushes_one_row_per_id(tmp_path: Path, monkeypatch) -> None:
    """The send order contract is isolated from request completion timing."""
    ids = ["item-d", "item-a", "item-c", "item-b"]
    hidden, manifest, labels = _inputs(tmp_path, ids)
    out = tmp_path / "out.jsonl"
    starts: list[str] = []

    class AsyncContext:
        async def __aenter__(self):
            return self
        async def __aexit__(self, *exc):
            return False

    fake_aiohttp = type("FakeAiohttp", (), {
        "ClientTimeout": staticmethod(lambda **kwargs: kwargs),
        "TCPConnector": staticmethod(lambda **kwargs: kwargs),
        "ClientSession": staticmethod(lambda **kwargs: AsyncContext()),
    })
    monkeypatch.setitem(sys.modules, "aiohttp", fake_aiohttp)

    async def fake_one(session, aiohttp_mod, url, model, served, prompt, item_id, path, headers):
        starts.append(item_id)
        await asyncio.sleep(0.001)
        return {"tag": TAG, "id": item_id, "model": model, "request_id": f"req-{item_id}",
                "x_upstream": "127.0.0.1:8001", "t_send": "t0", "t_recv": "t1", "status": 200,
                "raw": {"text": "{}", "logprobs": [], "completion_tokens": 1}, "answer": None,
                "error": "test record"}

    monkeypatch.setattr(eval_hidden, "one", fake_one)
    args = type("Args", (), {"url": "http://127.0.0.1:8080/v1/chat/completions", "hidden": str(hidden),
                              "manifest": str(manifest), "labels": str(labels), "model": "baseline",
                              "served_model": None, "out": str(out), "force": False})()
    assert asyncio.run(eval_hidden.run(args)) == 0
    rows = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()]
    expected = order(ids)
    assert starts == expected
    assert sorted(row["id"] for row in rows) == sorted(expected)
    assert len(rows) == len({row["id"] for row in rows}) == len(ids)
    assert all(row["tag"] == TAG and row["model"] == "baseline" for row in rows)
