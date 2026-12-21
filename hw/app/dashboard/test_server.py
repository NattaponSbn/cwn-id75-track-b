"""Offline integration tests for the live dashboard server."""
from __future__ import annotations

import json
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen

import pytest

APP = Path(__file__).resolve().parents[1]
SERVER = APP / "dashboard" / "server.py"


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def fixture_root(tmp_path):
    home = tmp_path / "home"
    train = home / "hw/results/train"
    quality = home / "hw/results/quality"
    train.mkdir(parents=True)
    quality.mkdir(parents=True)
    (train / "train-log.csv").write_text(
        "ts_utc,step,epoch,train_loss,lr,gpu_mem_mb\n"
        "2026-12-21T10:00:00Z,1,0.1,1.25,0.0001,1200\n", encoding="utf-8")
    (train / "val-log.csv").write_text(
        "ts_utc,epoch,step,val_loss,val_metric\n"
        "2026-12-21T10:01:00Z,0.1,1,1.10,0.75\n", encoding="utf-8")
    (quality / "manifest.csv").write_text("id\nitem-1\nitem-2\n", encoding="utf-8")
    record = {"id": "item-1", "status": 200, "answer": {"category": "shirt"},
              "error": None, "x_upstream": "127.0.0.1:8001"}
    (quality / "baseline_predictions.jsonl").write_text(json.dumps(record) + "\n", encoding="utf-8")
    (quality / "predictions.jsonl").write_text(json.dumps(record) + "\n", encoding="utf-8")
    (home / "hw/PHASE").write_text("TRAINING\n", encoding="utf-8")
    return home


@pytest.fixture
def running_server(fixture_root, tmp_path):
    port = free_port()
    proc = subprocess.Popen(
        [sys.executable, str(SERVER), "--root", str(fixture_root), "--fake-gpu",
         "--listen", str(port), "--vast-image", str(tmp_path / "absent.jpg"), "--quiet"],
        cwd=APP, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True,
    )
    base = f"http://127.0.0.1:{port}"
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            stderr = proc.stderr.read() if proc.stderr else ""
            pytest.fail(f"dashboard server exited early: {stderr}")
        try:
            with urlopen(base + "/healthz", timeout=0.2):
                break
        except Exception:
            time.sleep(0.05)
    else:
        proc.terminate()
        pytest.fail("dashboard server did not become ready")
    try:
        yield base
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=3)
        if proc.stderr:
            proc.stderr.close()


def get_json(base, path):
    with urlopen(base + path, timeout=2) as response:
        assert response.status == 200
        return json.load(response)


def test_dashboard_endpoints_match_page_contract(running_server):
    base = running_server
    gpu = get_json(base, "/api/gpu")
    assert isinstance(gpu["gpus"], list) and len(gpu["gpus"]) == 2
    assert {"index", "uuid", "utilization", "memory_used", "memory_total"} <= gpu["gpus"][0].keys()

    train = get_json(base, "/api/train")
    assert train["train"][0]["step"] == 1
    assert train["val"][0]["val_metric"] == 0.75
    assert train["val_metric_name"] == "acc_mean"

    ev = get_json(base, "/api/eval")
    assert ev["total"] == 2
    for key in ("baseline", "trained"):
        assert ev[key]["done"] == 1
        assert ev[key]["errors"] == 0
        assert ev[key]["per_upstream"]["GPU0 :8001"] == 1

    meta = get_json(base, "/api/meta")
    assert {"nonce", "tag", "phase", "commit"} <= meta.keys()
    assert meta["phase"] == "TRAINING"


def test_missing_vast_image_is_404(running_server):
    with pytest.raises(HTTPError) as exc:
        urlopen(running_server + "/vast.jpg", timeout=2)
    assert exc.value.code == 404


def test_remote_shell_values_are_rejected_or_quoted(monkeypatch):
    sys.path.insert(0, str(APP / "dashboard"))
    try:
        import server
        for value in ("user;touch", "user|host", "user$HOME", "user`id`", "user name"):
            with pytest.raises(ValueError):
                server.RemoteSource(value, None, None, None)

        manifest = "/tmp/manifest; printf hacked | $(id) `uname` $HOME.csv"
        remote = server.RemoteSource("user@host", None, None, manifest)
        seen = []
        monkeypatch.setattr(remote, "run", lambda cmd, stdin=None: seen.append((cmd, stdin)) or
                            json.dumps({"total": 0, "manifest_found": False,
                                        "baseline": {}, "trained": {}}))
        remote.eval()
        assert seen and seen[0][0].endswith(server.shlex.quote(manifest))
        assert seen[0][1] == server.EVAL_PY
    finally:
        sys.path.remove(str(APP / "dashboard"))
