"""Offline pytest coverage for scripts/selfcheck.py.

Run with ``python3 -m pytest -q scripts/test_selfcheck.py``. All evidence is
synthetic and created in pytest's temporary directory; no GPU, network, or
Vast.ai access is used.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))
import selfcheck


@pytest.fixture(scope="module")
def valid_fixture(tmp_path_factory):
    """Complete synthetic ShopSnap evidence, including recorder-shaped chain."""
    root = tmp_path_factory.mktemp("shopsnap-selfcheck") / "base"
    fx = selfcheck.build_fixture(root)
    rep = _run(fx)
    assert rep.count("FAIL") == 0, _failures(rep)
    assert any(i["status"] == "PASS" and i["code"] == "K1" and "hash chain" in i["title"]
               for i in rep.items)
    return root, fx


def _run(fx):
    args = selfcheck.build_parser().parse_args([])
    args.results = str(fx["results"])
    args.evidence = str(fx["evidence"])
    args.repo = str(fx["repo"])
    args.release_dir = str(fx["release"])
    args.capture_log = [str(fx["capture_log"])]
    return selfcheck.run(args, quiet=True)


def _failures(rep):
    return [f'{i["code"]} {i["title"]}: {i["detail"]}'
            for i in rep.items if i["status"] == "FAIL"]


def _copy_fixture(base, fx, destination):
    shutil.copytree(base, destination)
    return {key: (destination / Path(value).relative_to(base)
                  if isinstance(value, Path) else value)
            for key, value in fx.items()}


def _edit_jsonl(path, index, update):
    lines = path.read_text(encoding="utf-8").splitlines()
    row = json.loads(lines[index])
    update(row)
    lines[index] = json.dumps(row, ensure_ascii=False, separators=(",", ":"))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _sync_result_hash_and_chain(fx, rel):
    """Model the recorder's next heartbeat after a result file changed."""
    path = fx["results"] / rel
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    hb_path = fx["evidence"] / "evidence" / "live" / "heartbeat.jsonl"
    rows = [json.loads(line) for line in hb_path.read_text(encoding="utf-8").splitlines()]
    key = "results/" + rel.replace(os.sep, "/")
    rows[-1].setdefault("files", {})[key] = {"sha256": digest, "bytes": path.stat().st_size}
    prev = "0" * 64
    encoded = []
    for row in rows:
        row["prev_hash"] = prev
        line = json.dumps(row, ensure_ascii=False, separators=(",", ":"))
        encoded.append(line)
        prev = hashlib.sha256(line.encode("utf-8")).hexdigest()
    hb_path.write_text("\n".join(encoded) + "\n", encoding="utf-8")


def _assert_only_code_fails(rep, code, title_part):
    failures = [i for i in rep.items if i["status"] == "FAIL"]
    assert failures, "expected a targeted FAIL"
    assert {i["code"] for i in failures} == {code}, _failures(rep)
    assert any(title_part in i["title"] for i in failures), _failures(rep)


def test_valid_complete_fixture_has_zero_failures(valid_fixture):
    _, fx = valid_fixture
    rep = _run(fx)
    assert rep.count("FAIL") == 0
    assert any(i["status"] == "PASS" and i["code"] == "K1" and "hash chain" in i["title"]
               for i in rep.items)


def test_missing_request_id_from_nginx_log_fails_only_k7(valid_fixture, tmp_path):
    base, source = valid_fixture
    fx = _copy_fixture(base, source, tmp_path / "missing-request-id")
    log = fx["results"] / "serving" / "nginx_access.log"
    log.write_text("\n".join(log.read_text().splitlines()[1:]) + "\n", encoding="utf-8")
    _sync_result_hash_and_chain(fx, "serving/nginx_access.log")
    rep = _run(fx)
    _assert_only_code_fails(rep, "K7", "request_id พบใน nginx_access.log")


def test_broken_heartbeat_chain_fails_only_k1(valid_fixture, tmp_path):
    base, source = valid_fixture
    fx = _copy_fixture(base, source, tmp_path / "broken-chain")
    heartbeat = fx["evidence"] / "evidence" / "live" / "heartbeat.jsonl"
    _edit_jsonl(heartbeat, 3, lambda row: row.__setitem__("phase", "broken"))
    rep = _run(fx)
    _assert_only_code_fails(rep, "K1", "hash chain")


def test_summary_over_one_percent_fails_only_k10(valid_fixture, tmp_path):
    base, source = valid_fixture
    fx = _copy_fixture(base, source, tmp_path / "bad-summary")
    summary_path = fx["results"] / "serving" / "summary.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    summary["c1"]["levels"][0]["tokens_per_s"] *= 1.02
    summary_path.write_text(json.dumps(summary), encoding="utf-8")
    _sync_result_hash_and_chain(fx, "serving/summary.json")
    rep = _run(fx)
    _assert_only_code_fails(rep, "K10", "c1: ทุกค่าของทุกขั้น")


def test_secret_on_other_git_branch_fails_only_sec(valid_fixture, tmp_path):
    base, source = valid_fixture
    if not source["git"]:
        pytest.skip("git is unavailable")
    fx = _copy_fixture(base, source, tmp_path / "secret-branch")
    repo = fx["repo"]
    env = {**os.environ, "GIT_AUTHOR_NAME": "pytest", "GIT_AUTHOR_EMAIL": "pytest@example.invalid",
           "GIT_COMMITTER_NAME": "pytest", "GIT_COMMITTER_EMAIL": "pytest@example.invalid",
           "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull}

    def git(*args):
        subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, env=env)

    git("switch", "-q", "-c", "secret-fixture-branch", "main")
    # A synthetic scanner sentinel only; assembled so no token-like literal is stored in this test.
    secret = "github_" + "pat_" + "A1b2C3d4E5f6G7h8J9k0L1m2"
    (repo / "branch-only.txt").write_text(secret + "\n", encoding="utf-8")
    git("add", "branch-only.txt")
    git("commit", "-q", "-m", "synthetic secret scanner fixture")
    git("switch", "-q", "main")
    rep = _run(fx)
    _assert_only_code_fails(rep, "SEC", "git (--repo): ไม่มี")


def test_training_log_over_sixty_minutes_fails_only_k5(valid_fixture, tmp_path):
    base, source = valid_fixture
    fx = _copy_fixture(base, source, tmp_path / "long-training")
    train_log = fx["results"] / "train" / "train-log.csv"
    lines = train_log.read_text(encoding="utf-8").splitlines()
    # Extend the recorded train interval beyond the checker limit while keeping
    # the fixture's heartbeat chain valid and the edited result hash recorded.
    fields = lines[-1].split(",")
    fields[1] = "2026-12-20T04:11:00.000Z"
    lines[-1] = ",".join(fields)
    train_log.write_text("\n".join(lines) + "\n", encoding="utf-8")
    _sync_result_hash_and_chain(fx, "train/train-log.csv")
    rep = _run(fx)
    _assert_only_code_fails(rep, "K5", "train-log.csv")
    assert any("≤ 60 นาที" in i["title"] for i in rep.items if i["status"] == "FAIL" and i["code"] == "K5")


if __name__ == "__main__":
    raise SystemExit(pytest.main())
