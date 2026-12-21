#!/usr/bin/env python3
"""Run the 90 second ShopSnap GPU 1 failover measurement through NGINX."""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP_DIR = HERE.parents[1]
for _path in (str(APP_DIR), str(HERE)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from ai.common.hw import TAG, utc_ms
from ai.loadgen import loadgen

DEFAULT_RESULTS = Path("~/hw/results/serving").expanduser()
STOP_AFTER_S = 30.0
RESTART_AFTER_S = 90.0
# Track B c3 has one vLLM replica on GPU 1 (not the Track A 82xx workers).
STOPPED_UPSTREAMS = ["127.0.0.1:8002"]


def _write_json(path: Path, obj: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def _sleep_until(deadline: float) -> None:
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return
        time.sleep(min(remaining, 0.1))


def _cluster(action: str, script: Path) -> None:
    subprocess.run(["bash", str(script), action], cwd=APP_DIR, check=True)


def run(args) -> int:
    results = Path(args.results).expanduser().resolve()
    raw_path = results / "loadgen_raw.jsonl"
    timeline_path = results / "failover_timeline.json"
    summary_path = results / "summary.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    capacity = int(summary.get("c3", {}).get("capacity", 0))
    n_users = args.n_users if args.n_users is not None else max(1, capacity // 2)
    if n_users < 1:
        raise ValueError("--n-users must be positive")

    cluster_script = Path(args.cluster_script).expanduser().resolve()
    if not cluster_script.is_file():
        raise FileNotFoundError(f"cluster script not found: {cluster_script}")
    order_ids, payloads = loadgen.load_items(args.hidden, args.manifest)
    run_no = loadgen.next_run(raw_path, "failover", n_users)
    if run_no != 1:
        raise ValueError(f"failover run already exists (next run would be {run_no}); refusing to overwrite the single-run timeline")

    t0_mono = time.monotonic()
    t0_utc = utc_ms()
    marks: dict[str, str | None] = {"stop_utc": None, "restart_utc": None}
    errors: list[BaseException] = []
    done = threading.Event()

    def schedule_cluster() -> None:
        try:
            _sleep_until(t0_mono + STOP_AFTER_S)
            _cluster("stop-gpu1", cluster_script)
            marks["stop_utc"] = utc_ms()
            _sleep_until(t0_mono + RESTART_AFTER_S)
            _cluster("start-gpu1", cluster_script)
            marks["restart_utc"] = utc_ms()
        except BaseException as exc:
            errors.append(exc)
        finally:
            done.set()

    timer = threading.Thread(target=schedule_cluster, name="shopsnap-failover-timer", daemon=True)
    timer.start()
    try:
        loadgen.run_level(
            config="failover", n=n_users, run=run_no, order_ids=order_ids, payloads=payloads,
            out=raw_path, send_s=RESTART_AFTER_S, level_start_ms=loadgen.parse_iso_ms(t0_utc),
            timeout_s=args.timeout, api_key=os.environ.get(args.api_key_env) or os.environ.get("API_KEY"),
            procs=args.procs,
        )
    finally:
        # Keep the cluster transition schedule anchored to t0, even when loadgen raises.
        done.wait()
        timer.join()
        timeline = {"tag": TAG, "t0_utc": t0_utc, "stop_utc": marks["stop_utc"],
                    "restart_utc": marks["restart_utc"], "stopped_upstreams": STOPPED_UPSTREAMS,
                    "n_users": n_users}
        _write_json(timeline_path, timeline)

    if errors:
        raise RuntimeError(f"cluster failover transition failed: {errors[0]}")
    if marks["stop_utc"] is None or marks["restart_utc"] is None:
        raise RuntimeError("cluster transition did not produce both timestamps")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hidden", default="~/hidden_eval")
    parser.add_argument("--manifest", default=None)
    parser.add_argument("--results", default=str(DEFAULT_RESULTS))
    parser.add_argument("--n-users", type=int, default=None,
                        help="default max(1, floor(c3 capacity / 2)) from summary.json")
    parser.add_argument("--timeout", type=float, default=60.0)
    parser.add_argument("--procs", type=int, default=None)
    parser.add_argument("--api-key-env", default="AI_API_KEY")
    parser.add_argument("--cluster-script", default=str(APP_DIR / "ai/serve/cluster.sh"))
    args = parser.parse_args(argv)
    try:
        return run(args)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        print(f"[failover] {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
