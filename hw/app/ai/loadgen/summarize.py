#!/usr/bin/env python3
"""ShopSnap serving summary (stage C3/C4, track B · vLLM stream): loadgen_raw.jsonl (+ failover_timeline.json) -> summary.json

  python3 ai/loadgen/summarize.py                       # ~/hw/results/serving/{loadgen_raw.jsonl,failover_timeline.json}
  python3 ai/loadgen/summarize.py --raw R.jsonl --timeline T.json --out summary.json

Definitions are the ones hw_checker uses (spec/README.md "การวัด Serving", track B column),
applied to loadgen_raw.jsonl only:

  D1 counted request of a level = t_start in [level_start + 10 s, level_start + 70 s)
     (lower bound counted, upper bound not; a request that starts inside and ends later still counts)
  D2 error = HTTP status != 200 · timeout (60 s to the last chunk) · cannot connect · stream broken
     before [DONE] · completion_tokens < 2.  Row is an error when: status != 200, or `error` set, or
     `stream_broken` true, or t_end / t_first null, or completion_tokens missing or < 2, or
     t_end - t_start > 60 s.
  D3 error_rate_pct = counted errors / counted requests x 100
  D4 per successful request (times in seconds):  ttft_ms   = (t_first - t_start) * 1000
                                                speed_tps = (completion_tokens - 1) / max(t_end - t_first, 0.001)
     percentiles nearest-rank over counted *successful* requests: xs sorted ascending,
     p(q) = xs[ceil(q * len(xs)) - 1]  (20 values -> p95 = 19th, p5 = 1st)
  D5 throughput_rps = counted successful / 60 · tokens_per_s = sum(completion_tokens of counted successful) / 60
  D6 pass = ttft_p95_ms <= 2000 and speed_p5_tps >= 15.0 (spec/04 §8) and error_rate_pct < 1
  D7 capacity of c1/c2/c3 = largest N whose run 1 passed; none -> 0 (later runs are listed but not used)
  D8 failover: errors by t_start - t0 in [0,30) [30,40) [40,90); a request that started before 30 s but
     had not ended at stop_utc (t_end > stop_utc or null) belongs to [30,40); pass = errors_40_90 == 0.
     stream_broken_* = rows of that bucket whose stream started and broke before [DONE]
     (row field `stream_broken`; if absent: t_first set, status 200, and the row is an error).

Values are not rounded beyond 3-4 decimals (hw_checker tolerance 1 %; capacity and error counts exact).
level_stats() is also imported by loadgen.py to apply the stop rule (2 failing levels in a row).
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP_DIR = HERE.parents[1]
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

try:  # contract of ai/common/hw.py
    from ai.common.hw import TAG  # type: ignore
except Exception:  # pragma: no cover
    TAG = "hw-75b-7fhuqx"

SLO_TTFT_P95_MS = 2000.0   # spec/04 §8: p95 ttft_ms <= 2,000 ms
SLO_SPEED_P5_TPS = 15.0    # spec/04 §8: p5 speed_tps >= 15.0 token/s
SLO_ERROR_PCT_LT = 1       # error rate < 1 %
MAX_TOKENS = 160           # spec/04 §8 (reported in slo for reference only)
TIMEOUT_S = 60             # per request, counted to the last chunk
WARMUP_S = 10
MEASURE_S = 60
CONFIGS = ("c1", "c2", "c3")
FAILOVER_STOP_S = 30
FAILOVER_SETTLE_S = 40
FAILOVER_END_S = 90
BUCKETS = ("0_30", "30_40", "40_90")
DEFAULT_DIR = "~/hw/results/serving"


# ----------------------------------------------------------------------------- time
def to_ms(v) -> float | None:
    """UTC time -> epoch milliseconds. Accepts '2026-12-20T08:15:30.123Z' (hw.utc_ms format, any
    fraction, any offset) or a number (epoch seconds if < 1e11 else epoch milliseconds). None -> None."""
    if v is None or v == "":
        return None
    if isinstance(v, bool):
        raise ValueError(f"bad time value {v!r}")
    if isinstance(v, (int, float)):
        return float(v) * 1000.0 if abs(v) < 1e11 else float(v)
    s = str(v).strip()
    if s.endswith("Z") or s.endswith("z"):
        s = s[:-1] + "+00:00"
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    # exact integer arithmetic (avoid float drift on the [lo, hi) boundaries)
    delta = dt - datetime(1970, 1, 1, tzinfo=timezone.utc)
    us = (delta.days * 86400 + delta.seconds) * 1_000_000 + delta.microseconds
    return us / 1000.0


# ----------------------------------------------------------------------------- per-request helpers
def _int_or_none(v):
    if v is None or isinstance(v, bool):
        return None
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def is_success(r: dict) -> bool:
    """D2: success = HTTP 200, no error, stream not broken, t_first and t_end set,
    completion_tokens >= 2, and t_end - t_start <= 60 s."""
    if _int_or_none(r.get("status")) != 200:
        return False
    if r.get("error") not in (None, ""):
        return False
    if r.get("stream_broken"):
        return False
    ct = _int_or_none(r.get("completion_tokens"))
    if ct is None or ct < 2:
        return False
    ts, tf, te = to_ms(r.get("t_start")), to_ms(r.get("t_first")), to_ms(r.get("t_end"))
    if ts is None or tf is None or te is None:
        return False
    return te - ts <= TIMEOUT_S * 1000.0


def is_stream_broken(r: dict) -> bool:
    """Stream that started and broke before [DONE]. Uses the row's `stream_broken` when present."""
    v = r.get("stream_broken")
    if v is not None:
        return bool(v)
    return (r.get("t_first") not in (None, "") and _int_or_none(r.get("status")) == 200
            and not is_success(r))


def ttft_ms(r: dict) -> float:
    """t_first - t_start in milliseconds."""
    return to_ms(r["t_first"]) - to_ms(r["t_start"])


def speed_tps(r: dict) -> float:
    """(completion_tokens - 1) / max(t_end - t_first, 0.001), times in seconds."""
    dt_s = (to_ms(r["t_end"]) - to_ms(r["t_first"])) / 1000.0
    return (int(r["completion_tokens"]) - 1) / max(dt_s, 0.001)


def percentile(xs, q: float):
    """Nearest-rank: xs sorted ascending, p(q) = xs[ceil(q*len) - 1]. Empty -> None."""
    xs = sorted(xs)
    if not xs:
        return None
    k = math.ceil(round(q * len(xs), 9)) - 1      # round(): 0.95*20 = 19.000000000000004 -> 19
    return xs[min(max(k, 0), len(xs) - 1)]


def _num(x: float | None, nd: int = 4):
    if x is None:
        return None
    return round(float(x), nd)


# ----------------------------------------------------------------------------- one level
def counted_rows(rows, warmup_s: float = WARMUP_S, measure_s: float = MEASURE_S):
    """D1: rows whose t_start is in [level_start + warmup, level_start + warmup + measure)."""
    out = []
    for r in rows:
        ls, ts = to_ms(r.get("level_start")), to_ms(r.get("t_start"))
        if ls is None or ts is None:
            continue
        if ls + warmup_s * 1000.0 <= ts < ls + (warmup_s + measure_s) * 1000.0:
            out.append(r)
    return out


def level_stats(rows, warmup_s: float = WARMUP_S, measure_s: float = MEASURE_S,
                slo_ttft_p95_ms: float = SLO_TTFT_P95_MS, slo_speed_p5_tps: float = SLO_SPEED_P5_TPS,
                slo_error_pct_lt: float = SLO_ERROR_PCT_LT) -> dict:
    """Stats of ONE level (rows of one config/n/run, warm-up rows included; the window filters them).

    Returns {n, run, requests, errors, error_rate_pct, throughput_rps, tokens_per_s,
             ttft_p95_ms, speed_p5_tps, pass}.
    A level with no counted request, or no successful one, has no percentiles and fails."""
    rows = list(rows)
    counted = counted_rows(rows, warmup_s, measure_s)
    ok = [r for r in counted if is_success(r)]
    n_req, n_err = len(counted), len(counted) - len(ok)
    ttft_p95 = percentile([ttft_ms(r) for r in ok], 0.95)
    speed_p5 = percentile([speed_tps(r) for r in ok], 0.05)
    err_pct = (100.0 * n_err / n_req) if n_req else 100.0
    passed = (bool(n_req) and ttft_p95 is not None and speed_p5 is not None
              and ttft_p95 <= slo_ttft_p95_ms and speed_p5 >= slo_speed_p5_tps
              and err_pct < slo_error_pct_lt)
    first = rows[0] if rows else {}
    return {
        "n": first.get("n"),
        "run": first.get("run"),
        "requests": n_req,
        "errors": n_err,
        "error_rate_pct": _num(err_pct),
        "throughput_rps": _num(len(ok) / float(measure_s)),
        "tokens_per_s": _num(sum(int(r["completion_tokens"]) for r in ok) / float(measure_s)),
        "ttft_p95_ms": _num(ttft_p95, 3),
        "speed_p5_tps": _num(speed_p5, 4),
        "pass": bool(passed),
    }


LEVEL_KEYS = ("n", "run", "requests", "errors", "error_rate_pct", "throughput_rps", "tokens_per_s",
              "ttft_p95_ms", "speed_p5_tps", "pass")


# ----------------------------------------------------------------------------- one config
def config_summary(rows, config: str, **kw) -> dict:
    """{capacity, levels:[{n,run,requests,errors,error_rate_pct,throughput_rps,tokens_per_s,
    ttft_p95_ms,speed_p5_tps,pass}]} for c1/c2/c3."""
    groups: dict = {}
    for r in rows:
        if r.get("config") != config:
            continue
        groups.setdefault((int(r["n"]), int(r.get("run") or 1)), []).append(r)
    levels = []
    for (n, run) in sorted(groups):
        st = level_stats(groups[(n, run)], **kw)
        st["n"], st["run"] = n, run
        levels.append({k: st[k] for k in LEVEL_KEYS})
    capacity = max((lv["n"] for lv in levels if lv["run"] == 1 and lv["pass"]), default=0)
    return {"capacity": capacity, "levels": levels}


# ----------------------------------------------------------------------------- failover
def failover_stats(rows, timeline: dict | None = None) -> dict | None:
    """D8 over rows with config == 'failover' (run 1 only). t0 = timeline.t0_utc (else level_start),
    stop = timeline.stop_utc (else t0 + 30 s)."""
    frows = [r for r in rows if r.get("config") == "failover"]
    runs = sorted({int(r.get("run") or 1) for r in frows})
    if runs:
        frows = [r for r in frows if int(r.get("run") or 1) == runs[0]]
    timeline = timeline or {}
    if not frows and not timeline:
        return None
    t0 = to_ms(timeline.get("t0_utc"))
    if t0 is None and frows:
        starts = [to_ms(r["level_start"]) for r in frows if r.get("level_start") is not None]
        t0 = min(starts) if starts else None
    stop = to_ms(timeline.get("stop_utc"))
    if stop is None and t0 is not None:
        stop = t0 + FAILOVER_STOP_S * 1000.0
    errors = {b: 0 for b in BUCKETS}
    broken = {b: 0 for b in BUCKETS}
    requests = {b: 0 for b in BUCKETS}
    for r in frows:
        ts = to_ms(r.get("t_start"))
        if ts is None or t0 is None:
            continue
        rel = (ts - t0) / 1000.0
        if rel < 0 or rel >= FAILOVER_END_S:
            continue
        if rel < FAILOVER_STOP_S:
            te = to_ms(r.get("t_end"))
            still_running = te is None or (stop is not None and te > stop)
            key = "30_40" if still_running else "0_30"
        elif rel < FAILOVER_SETTLE_S:
            key = "30_40"
        else:
            key = "40_90"
        requests[key] += 1
        if not is_success(r):
            errors[key] += 1
        if is_stream_broken(r):
            broken[key] += 1
    n_users = timeline.get("n_users")
    if n_users is None and frows:
        n_users = frows[0].get("n")
    out = {"n_users": int(n_users) if n_users is not None else None}
    out.update({f"errors_{b}": errors[b] for b in BUCKETS})
    out.update({f"stream_broken_{b}": broken[b] for b in BUCKETS})
    out.update({f"requests_{b}": requests[b] for b in BUCKETS})
    out["pass"] = bool(frows) and errors["40_90"] == 0
    return out


# ----------------------------------------------------------------------------- whole file
def load_rows(path) -> list:
    rows = []
    p = Path(os.path.expanduser(str(path)))
    if not p.is_file():
        return rows
    with open(p, encoding="utf-8") as fh:
        for i, line in enumerate(fh, 1):
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as e:   # a torn last line from an interrupted run
                print(f"[summarize] skip bad line {i} of {p}: {e}", file=sys.stderr)
    return rows


def load_timeline(path) -> dict | None:
    if path is None:
        return None
    p = Path(os.path.expanduser(str(path)))
    if not p.is_file():
        return None
    with open(p, encoding="utf-8") as fh:
        return json.load(fh)


def summarize(rows, timeline: dict | None = None, slo_ttft_p95_ms: float = SLO_TTFT_P95_MS,
              slo_speed_p5_tps: float = SLO_SPEED_P5_TPS,
              warmup_s: float = WARMUP_S, measure_s: float = MEASURE_S) -> dict:
    kw = {"warmup_s": warmup_s, "measure_s": measure_s,
          "slo_ttft_p95_ms": slo_ttft_p95_ms, "slo_speed_p5_tps": slo_speed_p5_tps}
    out = {"tag": TAG,
           "slo": {"ttft_p95_ms": _num(slo_ttft_p95_ms), "speed_p5_tps": _num(slo_speed_p5_tps),
                   "error_rate_pct_lt": SLO_ERROR_PCT_LT, "max_tokens": MAX_TOKENS}}
    for c in CONFIGS:
        out[c] = config_summary(rows, c, **kw)
    out["failover"] = failover_stats(rows, timeline)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--raw", default=f"{DEFAULT_DIR}/loadgen_raw.jsonl")
    ap.add_argument("--timeline", default=None, help="default: failover_timeline.json next to --raw")
    ap.add_argument("--out", default=None, help="default: summary.json next to --raw")
    ap.add_argument("--slo-ttft-p95-ms", "--slo-p95-ms", dest="slo_ttft_p95_ms", type=float,
                    default=SLO_TTFT_P95_MS, help="p95 ttft_ms limit (spec/04: 2000)")
    ap.add_argument("--slo-speed-p5-tps", type=float, default=SLO_SPEED_P5_TPS,
                    help="p5 speed_tps floor (spec/04: 15.0)")
    ap.add_argument("--warmup", type=float, default=WARMUP_S, help="warm-up seconds (protocol: 10; tests only change it)")
    ap.add_argument("--measure", type=float, default=MEASURE_S, help="measured seconds (protocol: 60)")
    args = ap.parse_args(argv)

    raw = Path(os.path.expanduser(args.raw))
    timeline_path = Path(os.path.expanduser(args.timeline)) if args.timeline else raw.parent / "failover_timeline.json"
    out = Path(os.path.expanduser(args.out)) if args.out else raw.parent / "summary.json"
    rows = load_rows(raw)
    if not rows:
        print(f"[summarize] no rows in {raw}", file=sys.stderr)
        return 1
    summary = summarize(rows, load_timeline(timeline_path), slo_ttft_p95_ms=args.slo_ttft_p95_ms,
                        slo_speed_p5_tps=args.slo_speed_p5_tps,
                        warmup_s=args.warmup, measure_s=args.measure)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(out.suffix + ".tmp")
    tmp.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, out)

    print(f"[summarize] {len(rows)} rows from {raw} -> {out}")
    for c in CONFIGS:
        s = summary[c]
        print(f"  {c}: capacity={s['capacity']}")
        for lv in s["levels"]:
            print(f"    N={lv['n']:>3} run={lv['run']} req={lv['requests']:>6} err={lv['error_rate_pct']}% "
                  f"thr={lv['throughput_rps']} rps tok={lv['tokens_per_s']}/s "
                  f"ttft_p95={lv['ttft_p95_ms']} ms speed_p5={lv['speed_p5_tps']} tok/s "
                  f"{'PASS' if lv['pass'] else 'FAIL'}")
    f = summary["failover"]
    if f:
        print(f"  failover: n_users={f['n_users']} errors 0-30={f['errors_0_30']} 30-40={f['errors_30_40']} "
              f"40-90={f['errors_40_90']} broken 0-30={f['stream_broken_0_30']} "
              f"30-40={f['stream_broken_30_40']} 40-90={f['stream_broken_40_90']} "
              f"-> {'PASS' if f['pass'] else 'FAIL'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
