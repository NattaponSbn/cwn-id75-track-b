"""End-to-end check: loadgen -> fake OpenAI SSE upstream -> summarize (Track B)."""
from __future__ import annotations

import json
import math
import os
import socket
import subprocess
import sys
import threading
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[2]
LOADGEN_DIR = APP_DIR / "ai" / "loadgen"
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from ai.loadgen import fake_upstream


def _free_loopback_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _ms(value: str | None) -> float | None:
    if value is None:
        return None
    from datetime import datetime
    return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp() * 1000


def _independent_level(rows: list[dict], warmup: float, measure: float) -> dict:
    """Recompute the public summary contract without importing summarize helpers."""
    start = _ms(rows[0]["level_start"])
    counted = [r for r in rows if start + warmup * 1000 <= _ms(r["t_start"]) <
               start + (warmup + measure) * 1000]

    def successful(r: dict) -> bool:
        ts, tf, te = (_ms(r.get(k)) for k in ("t_start", "t_first", "t_end"))
        return (r["status"] == 200 and r["error"] is None and not r["stream_broken"] and
                r["completion_tokens"] is not None and r["completion_tokens"] >= 2 and
                ts is not None and tf is not None and te is not None and te - ts <= 60_000)

    ok = [r for r in counted if successful(r)]
    ttft = sorted(_ms(r["t_first"]) - _ms(r["t_start"]) for r in ok)
    speed = sorted((r["completion_tokens"] - 1) /
                   max((_ms(r["t_end"]) - _ms(r["t_first"])) / 1000, .001) for r in ok)
    n, errors = len(counted), len(counted) - len(ok)
    p95 = ttft[math.ceil(.95 * len(ttft)) - 1] if ttft else None
    p5 = speed[math.ceil(.05 * len(speed)) - 1] if speed else None
    rate = errors * 100 / n if n else 100.0
    return {
        "requests": n, "errors": errors, "error_rate_pct": round(rate, 4),
        "throughput_rps": round(len(ok) / measure, 4),
        "tokens_per_s": round(sum(r["completion_tokens"] for r in ok) / measure, 4),
        "ttft_p95_ms": round(p95, 3) if p95 is not None else None,
        "speed_p5_tps": round(p5, 4) if p5 is not None else None,
        "pass": bool(n) and p95 is not None and p5 is not None and
                p95 <= 2000 and p5 >= 15 and rate < 1,
    }


def test_loadgen_two_levels_match_independent_summary(tmp_path: Path) -> None:
    port = _free_loopback_port()
    server = fake_upstream.FakeNGINX(
        ("127.0.0.1", port), latency_ms=8, error_rate=0,
        upstreams=("127.0.0.1:8001", "127.0.0.1:8002"), seed=75, tps=200,
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        hidden = tmp_path / "hidden"
        hidden.mkdir()
        (hidden / "manifest.csv").write_text("id,sha256\nitem-a,\nitem-b,\n", encoding="utf-8")
        (hidden / "item-a.jpg").write_bytes(b"fake image a")
        (hidden / "item-b.jpg").write_bytes(b"fake image b")
        labels = tmp_path / "labels.json"
        labels.write_text(json.dumps({"category": ["Apparel"], "gender": ["Unisex"],
                                      "colour": ["Black"]}), encoding="utf-8")
        raw_path, summary_path = tmp_path / "loadgen_raw.jsonl", tmp_path / "summary.json"

        env = os.environ.copy()
        env["HW_LOADGEN_FAKE_NGINX_PORT"] = str(port)
        run = subprocess.run(
            [sys.executable, str(LOADGEN_DIR / "loadgen.py"), "--config", "c1",
             "--levels", "1,2", "--warmup", "0.2", "--measure", "1", "--pause", "0",
             "--procs", "2", "--timeout", "2", "--hidden", str(hidden), "--labels", str(labels),
             "--out", str(raw_path)], cwd=APP_DIR, env=env, capture_output=True, text=True, timeout=15,
        )
        assert run.returncode == 0, f"loadgen failed:\n{run.stdout}\n{run.stderr}"

        rows = [json.loads(line) for line in raw_path.read_text(encoding="utf-8").splitlines()]
        required = {"tag", "config", "n", "run", "user", "item_id", "level_start", "t_start",
                    "t_first", "t_end", "status", "error", "request_id", "x_upstream",
                    "completion_tokens", "stream_broken"}
        assert rows and all(set(r) == required for r in rows)
        assert all(r["config"] == "c1" and r["status"] == 200 and r["error"] is None and
                   r["stream_broken"] is False and r["completion_tokens"] >= 2 for r in rows)
        assert all(r["request_id"] and len(r["request_id"]) == 32 for r in rows)
        assert all(r["x_upstream"] in {"127.0.0.1:8001", "127.0.0.1:8002"} for r in rows)

        summarize_run = subprocess.run(
            [sys.executable, str(LOADGEN_DIR / "summarize.py"), "--raw", str(raw_path),
             "--out", str(summary_path), "--warmup", "0.2", "--measure", "1"],
            cwd=APP_DIR, capture_output=True, text=True, timeout=5,
        )
        assert summarize_run.returncode == 0, (
            f"summarize failed:\n{summarize_run.stdout}\n{summarize_run.stderr}")
        summary = json.loads(summary_path.read_text(encoding="utf-8"))
        assert summary["slo"] == {"ttft_p95_ms": 2000.0, "speed_p5_tps": 15.0,
                                  "error_rate_pct_lt": 1, "max_tokens": 160}
        assert [level["n"] for level in summary["c1"]["levels"]] == [1, 2]
        assert all(level["run"] == 1 for level in summary["c1"]["levels"])

        for level in summary["c1"]["levels"]:
            expected = _independent_level([r for r in rows if r["n"] == level["n"]], .2, 1)
            for key, value in expected.items():
                actual = level[key]
                if isinstance(value, (int, float)) and not isinstance(value, bool):
                    assert abs(actual - value) <= max(abs(value) * .01, .01), (
                        f"N={level['n']} {key}: {actual} != {value}")
                else:
                    assert actual == value, f"N={level['n']} {key}: {actual} != {value}"
        capacity = max((x["n"] for x in summary["c1"]["levels"] if x["run"] == 1 and x["pass"]), default=0)
        assert summary["c1"]["capacity"] == capacity
        assert summary["c2"] == {"capacity": 0, "levels": []}
        assert summary["c3"] == {"capacity": 0, "levels": []}
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
