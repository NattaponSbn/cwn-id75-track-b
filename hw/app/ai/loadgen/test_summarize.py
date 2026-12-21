"""Synthetic edge cases for the Track B streaming serving summary contract."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from ai.loadgen import summarize as sm


BASE = datetime(2026, 12, 21, 0, 0, tzinfo=timezone.utc)


def iso(seconds: float) -> str:
    return (BASE + timedelta(seconds=seconds)).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def row(*, start: float, first: float | None = None, end: float | None = None,
        level: float = 0, status: int = 200, error: str | None = None,
        completion_tokens: int | None = 20, stream_broken: bool = False,
        config: str = "c1", n: int = 1, run: int = 1, user: int = 0) -> dict:
    return {
        "tag": "hw-75b-7fhuqx", "config": config, "n": n, "run": run, "user": user,
        "item_id": f"item-{user}", "level_start": iso(level), "t_start": iso(start),
        "t_first": iso(first) if first is not None else None,
        "t_end": iso(end) if end is not None else None,
        "completion_tokens": completion_tokens, "stream_broken": stream_broken,
        "status": status, "error": error, "request_id": None, "x_upstream": None,
    }


def fast_row(**kw) -> dict:
    """A successful measured request with 50 ms TTFT and 50 tokens/s."""
    start = kw.pop("start", 10.0)
    first = kw.pop("first", start + 0.05)
    end = kw.pop("end", start + 0.43)
    return row(start=start, first=first, end=end, completion_tokens=20, **kw)


def test_nearest_rank_percentiles_and_empty_input():
    assert sm.percentile(list(range(1, 21)), 0.95) == 19
    assert sm.percentile(list(range(1, 21)), 0.05) == 1
    assert sm.percentile([], 0.95) is None


def test_measure_window_is_start_based_lower_inclusive_upper_exclusive():
    rows = [fast_row(start=9.999), fast_row(start=10),
            fast_row(start=69.999, end=71), fast_row(start=70)]
    got = sm.level_stats(rows)
    assert got["requests"] == 2
    assert got["errors"] == 0
    assert got["throughput_rps"] == pytest.approx(2 / 60, abs=0.00005)
    assert got["tokens_per_s"] == pytest.approx(40 / 60, abs=0.00005)


@pytest.mark.parametrize("overrides", [
    {"status": 503},
    {"error": "timeout"},
    {"status": 0, "error": "connect"},
    {"stream_broken": True},
    {"completion_tokens": 1},
    {"completion_tokens": None},
    {"first": None},
    {"end": None},
    {"end": 70.001},  # >60 seconds from request start
])
def test_track_b_failure_shapes_are_counted_as_errors(overrides):
    args = dict(start=10, first=10.1, end=10.5, completion_tokens=20)
    args.update(overrides)
    got = sm.level_stats([row(**args)])
    assert got["requests"] == got["errors"] == 1
    assert got["error_rate_pct"] == 100.0
    assert got["throughput_rps"] == got["tokens_per_s"] == 0.0
    assert got["ttft_p95_ms"] is got["speed_p5_tps"] is None
    assert got["pass"] is False


def test_metrics_use_ttft_and_speed_and_slo_boundaries():
    # Inclusive TTFT/speed boundaries pass; an error rate of exactly 1% fails.
    exact = row(start=10, first=12, end=13, completion_tokens=16)
    assert sm.level_stats([exact], slo_ttft_p95_ms=2000, slo_speed_p5_tps=15)["pass"] is True
    assert sm.level_stats([exact], slo_ttft_p95_ms=1999)["pass"] is False
    assert sm.level_stats([exact], slo_speed_p5_tps=15.001)["pass"] is False
    rows = [fast_row(start=10 + i * 0.01) for i in range(99)]
    rows.append(row(start=11, status=503, first=None, end=None))
    assert sm.level_stats(rows)["error_rate_pct"] == 1.0
    assert sm.level_stats(rows)["pass"] is False


def test_speed_uses_first_to_end_and_clamps_zero_duration():
    ordinary = row(start=10, first=10.1, end=10.6, completion_tokens=11)
    immediate = row(start=11, first=11.1, end=11.1, completion_tokens=11)
    assert sm.speed_tps(ordinary) == pytest.approx(20.0)
    assert sm.speed_tps(immediate) == pytest.approx(10_000.0)


def test_capacity_is_largest_passing_run_one_and_all_levels_remain_reported():
    rows = [fast_row(n=1, run=1),
            row(start=10, n=2, run=1, status=503, first=None, end=None),
            fast_row(n=2, run=2),  # retry is listed but never establishes capacity
            fast_row(n=4, run=1)]
    got = sm.config_summary(rows, "c1")
    assert got["capacity"] == 4
    assert [(x["n"], x["run"]) for x in got["levels"]] == [(1, 1), (2, 1), (2, 2), (4, 1)]
    assert got["levels"][1]["pass"] is False
    assert sm.config_summary([row(start=10, n=8, status=503)], "c1")["capacity"] == 0


def test_failover_buckets_boundaries_crossing_requests_and_broken_streams():
    timeline = {"t0_utc": iso(0), "stop_utc": iso(30), "n_users": 3}
    rows = [
        fast_row(start=0, config="failover", n=3),
        row(start=29.999, first=30, end=30.001, status=503, config="failover", n=3),
        row(start=29, first=29.1, end=None, status=200, stream_broken=True, config="failover", n=3),
        row(start=30, first=None, end=None, status=503, config="failover", n=3),
        fast_row(start=39.999, config="failover", n=3),
        fast_row(start=40, config="failover", n=3),
        fast_row(start=89.999, config="failover", n=3),
        row(start=90, first=None, end=None, status=503, config="failover", n=3),
        fast_row(start=20, config="failover", n=3, run=2),  # first run only
    ]
    assert sm.failover_stats(rows, timeline) == {
        "n_users": 3, "errors_0_30": 0, "errors_30_40": 3, "errors_40_90": 0,
        "stream_broken_0_30": 0, "stream_broken_30_40": 1, "stream_broken_40_90": 0,
        "requests_0_30": 1, "requests_30_40": 4, "requests_40_90": 2, "pass": True,
    }


def test_failover_pass_requires_rows_and_zero_errors_after_settle():
    timeline = {"t0_utc": iso(0), "stop_utc": iso(30), "n_users": 2}
    assert sm.failover_stats([], timeline)["pass"] is False
    bad_late = row(start=40, first=None, end=None, status=503, config="failover")
    assert sm.failover_stats([bad_late], timeline)["pass"] is False


def test_whole_summary_has_track_b_schema_and_all_three_configs():
    rows = [fast_row(config=c) for c in ("c1", "c2", "c3")]
    got = sm.summarize(rows, {"t0_utc": iso(0), "stop_utc": iso(30), "n_users": 1})
    assert got["tag"] == "hw-75b-7fhuqx"
    assert got["slo"] == {"ttft_p95_ms": 2000.0, "speed_p5_tps": 15.0,
                           "error_rate_pct_lt": 1, "max_tokens": 160}
    assert all(got[c]["capacity"] == 1 for c in ("c1", "c2", "c3"))
    level = got["c1"]["levels"][0]
    assert set(level) == set(sm.LEVEL_KEYS)
    assert "p95_ms" not in level
    assert got["failover"]["n_users"] == 1
