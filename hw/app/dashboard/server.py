#!/usr/bin/env python3
"""Live Training Dashboard server (ShopSnap · track B · hw-75b-7fhuqx) — Python stdlib only.

Serves dashboard/index.html plus the JSON endpoints that the page polls:

  GET /            index.html
  GET /api/gpu     {"gpus": [{index, uuid, name, utilization, memory_used, memory_total, power_draw,
                    temperature}], "utc", "source", "error"}          nvidia-smi on the rented box, cache <= 2 s
  GET /api/train   {"train": [{step, epoch, train_loss, lr, gpu_mem_mb, ts_utc}],
                    "val": [{step, epoch, val_loss, val_metric, ts_utc}], "val_metric_name": "acc_mean", ...}
                    from ~/hw/results/train/train-log.csv + val-log.csv (cat/tail over ssh)
  GET /api/eval    {"total", "baseline": {done, lines, errors, per_upstream, per_address, ...}, "trained": {...}}
                    counts only: baseline_predictions.jsonl / predictions.jsonl vs manifest.csv, errors,
                    answers per upstream (x_upstream 127.0.0.1:8001 = GPU0, :8002 = GPU1). The counting runs
                    ON the rented machine (python3 script piped over ssh stdin), so no id / answer / text of
                    the hidden set ever leaves it — only numbers come back.
  GET /api/meta    {"nonce", "tag", "phase" (~/hw/PHASE), "commit" (git -C ~/evidence rev-parse --short HEAD),
                    "utc"}
  GET /vast.jpg    the file at --vast-image (written atomically by scripts/vast_capture.py); 404 if missing so
                    the page shows its fallback

Modes
  remote  --remote user@host [--port N] [--ssh-key PATH]   every read goes through ssh
          (BatchMode=yes, ConnectTimeout=5, StrictHostKeyChecking=accept-new, one multiplexed connection).
          All remote command strings are constants; the only user value that reaches the remote shell
          (--manifest) is shlex.quote()d and passed as an argv of `python3 -`.
  local   --root DIR   DIR plays the role of $HOME of the rented box (DIR/hw/results/..., DIR/hw/PHASE,
          DIR/evidence); nvidia-smi runs locally, or --fake-gpu returns 2 synthetic GPUs.
          Use it for tests / rehearsal with fixtures, no GPU / Internet / Vast.ai needed.

Examples
  # through the SSH tunnel-less path (the server itself runs ssh):
  python3 dashboard/server.py --remote root@ssh5.vast.ai --port 12345 --ssh-key ~/.ssh/id_ed25519
  # rehearsal with a fixture folder:
  python3 dashboard/server.py --root /tmp/fx --fake-gpu --listen 8765
  # then open http://127.0.0.1:8765/  (capture.py points Playwright at this URL)
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import math
import os
import random
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
INDEX_HTML = HERE / "index.html"
DEFAULT_VAST_IMAGE = HERE / "runtime" / "vast.jpg"

TAG = "hw-75b-7fhuqx"
NONCE = "7fhuqxvpywzk"
VAL_METRIC_NAME = "acc_mean"
UPSTREAM_LABELS = {"8001": "GPU0 :8001", "8002": "GPU1 :8002"}

GPU_FIELDS = ("index", "uuid", "name", "utilization.gpu", "memory.used", "memory.total",
              "power.draw", "temperature.gpu")
GPU_KEYS = ("index", "uuid", "name", "utilization", "memory_used", "memory_total", "power_draw", "temperature")
NVIDIA_SMI_ARGS = ["nvidia-smi", "--query-gpu=" + ",".join(GPU_FIELDS), "--format=csv,noheader,nounits"]

TRAIN_COLS = ("ts_utc", "step", "epoch", "train_loss", "lr", "gpu_mem_mb")
VAL_COLS = ("ts_utc", "epoch", "step", "val_loss", "val_metric")
TAIL_LINES = 50000          # rows read per CSV (train <= 60 min, far below this)
END_MARK = "@@END"          # printed right after each file: a last line without "\n" ends up glued to it
FILE_MARK = "@@FILE "
SHA_MARK = "@@SHA"

GPU_CACHE_MAX = 2.0         # spec: nvidia-smi on every call, cache <= 2 s
SSH_CONNECT_TIMEOUT = 5
SSH_RUN_TIMEOUT = 20
ERR_MAX = 200

# ---- remote shell commands: constants only, never formatted with user input ----
REMOTE_GPU_CMD = " ".join(shlex.quote(a) for a in NVIDIA_SMI_ARGS)
REMOTE_TRAIN_CMD = (
    'for f in train-log.csv val-log.csv; do p="$HOME/hw/results/train/$f"; '
    f'printf "\\n{FILE_MARK}%s\\n" "$f"; '
    f'if [ -f "$p" ]; then head -n 1 "$p"; tail -n +2 "$p" | tail -n {TAIL_LINES}; fi; '
    f'printf "{END_MARK}\\n"; done'
)
REMOTE_META_CMD = (
    'p="$HOME/hw/PHASE"; [ -f "$p" ] && head -c 64 "$p"; '
    f'printf "\\n{SHA_MARK}\\n"; git -C "$HOME/evidence" rev-parse --short HEAD 2>/dev/null; true'
)

# ---- eval counter: runs in-process (--root) or on the rented box (python3 - <manifest>, source on stdin) ----
EVAL_PY = r'''
import csv, json, os, sys

def _label(addr):
    port = addr.rsplit(":", 1)[-1] if ":" in addr else ""
    return {"8001": "GPU0 :8001", "8002": "GPU1 :8002"}.get(port, "other")

def _safe(s):
    s = "".join(c for c in str(s) if c.isalnum() or c in ".:-_[]")
    return s[:40] or "?"

def _count(path, ids):
    out = {"exists": os.path.isfile(path), "lines": 0, "done": 0, "errors": 0, "duplicates": 0,
           "not_in_manifest": 0, "bad_json": 0, "partial": 0, "per_upstream": {}, "per_address": {}}
    if not out["exists"]:
        return out
    with open(path, "rb") as f:
        data = f.read()
    parts = data.split(b"\n")
    if parts and parts[-1].strip():       # last line still being written: not counted yet
        out["partial"] = 1
    seen = set()
    for raw in parts[:-1]:
        if not raw.strip():
            continue
        out["lines"] += 1
        try:
            rec = json.loads(raw.decode("utf-8"))
            if not isinstance(rec, dict):
                raise ValueError
        except Exception:
            out["bad_json"] += 1
            continue
        rid = rec.get("id")
        if rid in seen:
            out["duplicates"] += 1
        elif ids is not None and rid not in ids:
            out["not_in_manifest"] += 1
        else:
            seen.add(rid)
        if rec.get("error") is not None or rec.get("status") != 200 or rec.get("answer") is None:
            out["errors"] += 1
        xu = rec.get("x_upstream")
        if isinstance(xu, str) and xu.strip():
            last = xu.split(",")[-1].strip()      # NGINX retry list: the last address answered
            key = _label(last)
            addr = _safe(last)
            if addr in out["per_address"] or len(out["per_address"]) < 16:
                out["per_address"][addr] = out["per_address"].get(addr, 0) + 1
        else:
            key = "no header"
        out["per_upstream"][key] = out["per_upstream"].get(key, 0) + 1
    out["done"] = len(seen)
    return out

def eval_summary(home, manifest=None):
    q = os.path.join(home, "hw", "results", "quality")
    if manifest:
        cands = [os.path.expanduser(manifest)]
    else:
        cands = [os.path.join(q, "manifest.csv"), os.path.join(home, "hidden_eval", "manifest.csv"),
                 os.path.join(home, "hw", "hidden_eval", "manifest.csv")]
    ids = None
    for c in cands:
        if os.path.isfile(c):
            with open(c, newline="", encoding="utf-8-sig") as f:
                ids = {(r.get("id") or "").strip() for r in csv.DictReader(f)} - {""}
            break
    return {"total": len(ids) if ids is not None else 0, "manifest_found": ids is not None,
            "baseline": _count(os.path.join(q, "baseline_predictions.jsonl"), ids),
            "trained": _count(os.path.join(q, "predictions.jsonl"), ids)}

if __name__ == "__main__":
    print(json.dumps(eval_summary(os.path.expanduser("~"), (sys.argv[1] if len(sys.argv) > 1 else "") or None)))
'''

_eval_ns: dict = {"__name__": "hw_eval_counter"}
exec(compile(EVAL_PY, "<eval_counter>", "exec"), _eval_ns)
eval_summary = _eval_ns["eval_summary"]


def utc_now() -> str:
    dt = datetime.now(timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%S.") + f"{dt.microsecond // 1000:03d}Z"


class SourceError(Exception):
    """Reading from the rented machine (or the fixture) failed; message is short and safe to show."""


def _short(msg: str) -> str:
    msg = " ".join(str(msg).split())
    return msg[:ERR_MAX]


def to_num(v):
    """CSV cell -> int / float / None (never NaN or inf: they are not valid JSON for the browser)."""
    if v is None:
        return None
    s = str(v).strip()
    if not s or s.lower() in ("nan", "none", "null", "n/a", "[n/a]", "[not supported]"):
        return None
    try:
        if re.fullmatch(r"[+-]?\d+", s):
            return int(s)
        f = float(s)
    except ValueError:
        return None
    return f if math.isfinite(f) else None


# ---------------------------------------------------------------------------
# parsers (shared by remote and local mode)
# ---------------------------------------------------------------------------

def parse_gpu_csv(text: str) -> list[dict]:
    gpus = []
    for row in csv.reader(io.StringIO(text)):
        if not row or not "".join(row).strip():
            continue
        row = [c.strip() for c in row]
        if len(row) != len(GPU_KEYS):
            raise SourceError(f"unexpected nvidia-smi line ({len(row)} fields)")
        g = {}
        for k, v in zip(GPU_KEYS, row):
            g[k] = v if k in ("uuid", "name") else to_num(v)
        gpus.append(g)
    return gpus


def _csv_rows(lines: list[str], cols: tuple) -> list[dict]:
    if not lines:
        return []
    reader = csv.reader(io.StringIO("\n".join(lines) + "\n"))
    header = None
    rows = []
    for row in reader:
        if not row:
            continue
        if header is None:
            header = [h.strip() for h in row]
            continue
        if len(row) != len(header):
            continue
        if [c.strip() for c in row] == header:     # repeated header line
            continue
        rec = dict(zip(header, (c.strip() for c in row)))
        out = {}
        for c in cols:
            out[c] = rec.get(c) if c == "ts_utc" else to_num(rec.get(c))
        if out.get("step") is None:
            continue
        rows.append(out)
    return rows


def split_files(text: str) -> dict[str, list[str]]:
    """Output of REMOTE_TRAIN_CMD -> {filename: complete lines}. A last line without '\\n' is glued to the
    END_MARK and dropped (row still being written)."""
    files: dict[str, list[str]] = {}
    cur = None
    for line in text.split("\n"):
        if line.startswith(FILE_MARK):
            cur = line[len(FILE_MARK):].strip()
            files[cur] = []
            continue
        if cur is None:
            continue
        if line.endswith(END_MARK):
            cur = None                 # == END_MARK: clean end · longer: partial row + mark, dropped
            continue
        if line.strip():
            files[cur].append(line)
    return files


def downsample(rows: list, max_points: int) -> list:
    n = len(rows)
    if max_points <= 1 or n <= max_points:
        return rows
    idx = sorted({round(i * (n - 1) / (max_points - 1)) for i in range(max_points)})
    return [rows[i] for i in idx]       # first and last row always kept (last = what the screenshot shows)


def build_train(text: str, max_points: int) -> dict:
    files = split_files(text)
    tr = _csv_rows(files.get("train-log.csv", []), TRAIN_COLS)
    va = _csv_rows(files.get("val-log.csv", []), VAL_COLS)
    return {"train": downsample(tr, max_points), "val": downsample(va, max_points),
            "train_rows": len(tr), "val_rows": len(va), "val_metric_name": VAL_METRIC_NAME,
            "files": {"train-log.csv": "train-log.csv" in files and bool(files["train-log.csv"]),
                      "val-log.csv": "val-log.csv" in files and bool(files["val-log.csv"])},
            "utc": utc_now()}


PHASE_RE = re.compile(r"[^A-Za-z0-9_.-]")


def build_meta(text: str) -> dict:
    phase_part, _, sha_part = text.partition("\n" + SHA_MARK + "\n")
    if not _:
        phase_part, sha_part = text, ""
    phase = PHASE_RE.sub("", phase_part.strip().splitlines()[0] if phase_part.strip() else "")[:32] or None
    sha = sha_part.strip().splitlines()[0].strip() if sha_part.strip() else ""
    sha = sha if re.fullmatch(r"[0-9a-f]{4,40}", sha) else None
    return {"nonce": NONCE, "tag": TAG, "phase": phase, "commit": sha, "evidence_sha": sha, "utc": utc_now()}


def tidy_eval(d: dict) -> dict:
    """Keep only the numeric summary fields (defence in depth: nothing else is forwarded to the page)."""
    if not isinstance(d, dict):
        raise SourceError("eval counter returned no object")

    def side(s):
        s = s if isinstance(s, dict) else {}
        out = {k: int(s.get(k) or 0) for k in ("lines", "done", "errors", "duplicates", "not_in_manifest",
                                                 "bad_json", "partial")}
        out["exists"] = bool(s.get("exists"))
        for k in ("per_upstream", "per_address"):
            m = s.get(k) if isinstance(s.get(k), dict) else {}
            out[k] = {re.sub(r"[^A-Za-z0-9 .:_\[\]-]", "", str(a))[:40]: int(v) for a, v in list(m.items())[:16]
                      if isinstance(v, (int, float))}
        return out

    return {"total": int(d.get("total") or 0), "manifest_found": bool(d.get("manifest_found")),
            "baseline": side(d.get("baseline")), "trained": side(d.get("trained")), "utc": utc_now()}


# ---------------------------------------------------------------------------
# sources
# ---------------------------------------------------------------------------

class RemoteSource:
    name = "remote"

    def __init__(self, dest: str, port: int | None, key: str | None, manifest: str | None):
        if not re.fullmatch(r"[A-Za-z0-9._][A-Za-z0-9._-]*@[A-Za-z0-9._][A-Za-z0-9._-]*", dest or ""):
            raise ValueError("--remote must look like user@host (letters, digits, '.', '_', '-')")
        if port is not None and not 1 <= port <= 65535:
            raise ValueError("--port must be 1..65535")
        if key and not Path(key).expanduser().is_file():
            raise ValueError(f"--ssh-key not found: {key}")
        self.dest, self.port, self.manifest = dest, port, manifest
        self.key = str(Path(key).expanduser()) if key else None
        self._ctl_dir = tempfile.mkdtemp(prefix="hwdash-ssh-")   # 0700, holds only the mux socket

    def _base(self) -> list[str]:
        cmd = ["ssh", "-o", "BatchMode=yes", "-o", f"ConnectTimeout={SSH_CONNECT_TIMEOUT}",
               "-o", "StrictHostKeyChecking=accept-new", "-o", "ServerAliveInterval=5",
               "-o", "ServerAliveCountMax=2", "-o", "ControlMaster=auto",
               "-o", f"ControlPath={self._ctl_dir}/%C", "-o", "ControlPersist=120", "-o", "LogLevel=ERROR"]
        if self.port:
            cmd += ["-p", str(self.port)]
        if self.key:
            cmd += ["-i", self.key, "-o", "IdentitiesOnly=yes"]
        return cmd + ["--", self.dest]

    def run(self, remote_cmd: str, stdin: str | None = None) -> str:
        try:
            p = subprocess.run(self._base() + [remote_cmd], input=stdin, capture_output=True, text=True,
                               timeout=SSH_RUN_TIMEOUT, stdin=None if stdin is not None else subprocess.DEVNULL)
        except FileNotFoundError:
            raise SourceError("ssh not found on this machine")
        except subprocess.TimeoutExpired:
            raise SourceError(f"ssh timed out after {SSH_RUN_TIMEOUT}s")
        if p.returncode != 0:
            raise SourceError(f"ssh exit {p.returncode}: {_short(p.stderr) or 'no output'}")
        return p.stdout

    def gpu(self) -> list[dict]:
        return parse_gpu_csv(self.run(REMOTE_GPU_CMD))

    def train_text(self) -> str:
        return self.run(REMOTE_TRAIN_CMD)

    def meta_text(self) -> str:
        return self.run(REMOTE_META_CMD)

    def eval(self) -> dict:
        cmd = "python3 - " + shlex.quote(self.manifest or "")
        out = self.run(cmd, stdin=EVAL_PY)
        try:
            return json.loads(out.strip().splitlines()[-1])
        except (ValueError, IndexError):
            raise SourceError("eval counter: unreadable output")

    def close(self):
        try:
            subprocess.run(self._base()[:-2] + ["-O", "exit", "--", self.dest], capture_output=True, timeout=5,
                           stdin=subprocess.DEVNULL)
        except Exception:
            pass
        shutil.rmtree(self._ctl_dir, ignore_errors=True)


def _tail_text(path: Path) -> str:
    """Local equivalent of `head -n 1; tail -n +2 | tail -n N` (bytes kept as is, so a partial last line
    stays partial and is dropped by split_files like in remote mode)."""
    data = path.read_bytes().decode("utf-8", "replace")
    if not data:
        return ""
    first, sep, rest = data.partition("\n")
    if not sep:
        return first
    lines = rest.split("\n")
    tail = lines[-(TAIL_LINES + 1):] if len(lines) > TAIL_LINES + 1 else lines
    return first + "\n" + "\n".join(tail)


class LocalSource:
    name = "local"

    def __init__(self, root: str, fake_gpu: bool, manifest: str | None):
        self.root = Path(root).expanduser().resolve()
        if not self.root.is_dir():
            raise ValueError(f"--root is not a folder: {root}")
        self.fake_gpu, self.manifest = fake_gpu, manifest

    def gpu(self) -> list[dict]:
        if self.fake_gpu:
            return fake_gpus()
        if not shutil.which("nvidia-smi"):
            raise SourceError("nvidia-smi not found (use --fake-gpu for rehearsal)")
        try:
            p = subprocess.run(NVIDIA_SMI_ARGS, capture_output=True, text=True, timeout=10,
                               stdin=subprocess.DEVNULL)
        except subprocess.TimeoutExpired:
            raise SourceError("nvidia-smi timed out")
        if p.returncode != 0:
            raise SourceError(f"nvidia-smi exit {p.returncode}: {_short(p.stderr)}")
        return parse_gpu_csv(p.stdout)

    def train_text(self) -> str:
        parts = []
        for f in ("train-log.csv", "val-log.csv"):
            parts.append(f"\n{FILE_MARK}{f}\n")
            p = self.root / "hw" / "results" / "train" / f
            if p.is_file():
                parts.append(_tail_text(p))
            parts.append(f"{END_MARK}\n")
        return "".join(parts)

    def meta_text(self) -> str:
        phase = ""
        p = self.root / "hw" / "PHASE"
        if p.is_file():
            phase = p.read_bytes()[:64].decode("utf-8", "replace")
        sha = ""
        ev = self.root / "evidence"
        if ev.is_dir() and shutil.which("git"):
            try:
                r = subprocess.run(["git", "-C", str(ev), "rev-parse", "--short", "HEAD"], capture_output=True,
                                   text=True, timeout=5, stdin=subprocess.DEVNULL)
                sha = r.stdout if r.returncode == 0 else ""
            except subprocess.TimeoutExpired:
                sha = ""
        return f"{phase}\n{SHA_MARK}\n{sha}"

    def eval(self) -> dict:
        return eval_summary(str(self.root), self.manifest)

    def close(self):
        pass


def fake_gpus() -> list[dict]:
    t = time.time()
    out = []
    for i in range(2):
        util = int(70 + 20 * math.sin(t / 7 + i) + random.uniform(-3, 3))
        out.append({"index": i, "uuid": f"GPU-fake{i}-0000-0000-0000-000000000000", "name": "FAKE GPU (rehearsal)",
                    "utilization": max(0, min(100, util)), "memory_used": 18000 + 400 * i + int(200 * math.sin(t)),
                    "memory_total": 24564, "power_draw": round(250 + util, 2), "temperature": 55 + i})
    return out


# ---------------------------------------------------------------------------
# cache (single flight per key: concurrent polls share one ssh call)
# ---------------------------------------------------------------------------

class Cache:
    def __init__(self):
        self._lock = threading.Lock()
        self._key_locks: dict[str, threading.Lock] = {}
        self._entries: dict[str, tuple[float, tuple[int, dict]]] = {}

    def get(self, key: str, ttl: float, fn):
        with self._lock:
            kl = self._key_locks.setdefault(key, threading.Lock())
        with kl:
            e = self._entries.get(key)
            if e and time.monotonic() - e[0] < ttl:
                return e[1]
            started = time.monotonic()          # age counted from the start of the read (conservative)
            val = fn()
            self._entries[key] = (started, val)
            return val


class App:
    def __init__(self, source, vast_image: Path, gpu_ttl: float, ttl: float, max_points: int):
        self.source, self.vast_image = source, vast_image
        self.gpu_ttl, self.ttl, self.max_points = gpu_ttl, ttl, max_points
        self.cache = Cache()

    def _wrap(self, fn, empty: dict) -> tuple[int, dict]:
        try:
            body = fn()
            body.setdefault("source", self.source.name)
            body.setdefault("error", None)
            return 200, body
        except SourceError as e:
            return 502, {**empty, "source": self.source.name, "error": str(e), "utc": utc_now()}
        except Exception as e:  # never leak a traceback to the page
            return 500, {**empty, "source": self.source.name, "error": f"{type(e).__name__}", "utc": utc_now()}

    def api_gpu(self):
        return self.cache.get("gpu", self.gpu_ttl, lambda: self._wrap(
            lambda: {"gpus": self.source.gpu(), "utc": utc_now()}, {"gpus": []}))

    def api_train(self):
        return self.cache.get("train", self.ttl, lambda: self._wrap(
            lambda: build_train(self.source.train_text(), self.max_points), {"train": [], "val": []}))

    def api_eval(self):
        return self.cache.get("eval", self.ttl, lambda: self._wrap(
            lambda: tidy_eval(self.source.eval()), {"total": 0}))

    def api_meta(self):
        def fn():
            return build_meta(self.source.meta_text())
        return self.cache.get("meta", min(self.ttl, 5.0), lambda: self._wrap(
            fn, {"nonce": NONCE, "tag": TAG, "phase": None, "commit": None}))


class Handler(BaseHTTPRequestHandler):
    server_version = "hwdash/1"
    sys_version = ""
    app: App = None  # set in main()
    quiet = False

    def log_message(self, fmt, *args):
        if not self.quiet:
            sys.stderr.write(f"[server] {self.address_string()} {fmt % args}\n")

    def _send(self, status: int, body: bytes, ctype: str):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, status: int, obj: dict):
        self._send(status, json.dumps(obj, allow_nan=False, ensure_ascii=False).encode("utf-8"),
                   "application/json; charset=utf-8")

    def do_GET(self):
        path = urlsplit(self.path).path
        app = self.app
        try:
            if path in ("/", "/index.html"):
                try:
                    self._send(200, INDEX_HTML.read_bytes(), "text/html; charset=utf-8")
                except OSError:
                    self._json(500, {"error": "index.html missing"})
            elif path == "/api/gpu":
                self._json(*app.api_gpu())
            elif path == "/api/train":
                self._json(*app.api_train())
            elif path == "/api/eval":
                self._json(*app.api_eval())
            elif path == "/api/meta":
                self._json(*app.api_meta())
            elif path == "/vast.jpg":
                try:
                    data = app.vast_image.read_bytes()
                except OSError:
                    data = b""
                if data:
                    self._send(200, data, "image/jpeg")
                else:
                    self._send(404, b"no vast image yet\n", "text/plain; charset=utf-8")
            elif path == "/healthz":
                self._json(200, {"status": "ok", "source": app.source.name})
            else:
                self._send(404, b"not found\n", "text/plain; charset=utf-8")
        except (BrokenPipeError, ConnectionResetError):
            pass

    do_HEAD = do_GET


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        description="Live Training Dashboard server (stdlib). Serves index.html, /api/gpu /api/train /api/eval "
                    "/api/meta and /vast.jpg. Reads the rented box over ssh (--remote) or a local folder (--root).",
        epilog="examples:\n"
               "  %(prog)s --remote root@ssh5.vast.ai --port 12345 --ssh-key ~/.ssh/id_ed25519\n"
               "  %(prog)s --root /tmp/fixture --fake-gpu --listen 8765\n"
               "--root DIR mirrors $HOME of the rented box: DIR/hw/results/train/{train-log,val-log}.csv, "
               "DIR/hw/results/quality/{manifest.csv,baseline_predictions.jsonl,predictions.jsonl}, DIR/hw/PHASE, "
               "DIR/evidence (git repo).",
        formatter_class=argparse.RawDescriptionHelpFormatter)
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--remote", metavar="USER@HOST", help="rented machine, read through ssh (BatchMode=yes)")
    src.add_argument("--root", metavar="PATH", help="test/rehearsal: read files under PATH instead of ssh")
    ap.add_argument("--port", type=int, default=None, help="ssh port of --remote (Vast.ai gives a high port)")
    ap.add_argument("--ssh-key", metavar="PATH", default=None, help="ssh private key file (-i)")
    ap.add_argument("--fake-gpu", action="store_true", help="with --root: synthetic 2-GPU telemetry (no nvidia-smi)")
    ap.add_argument("--manifest", metavar="PATH", default=None,
                    help="manifest.csv path on the source machine (default: ~/hw/results/quality/manifest.csv, "
                         "then ~/hidden_eval/manifest.csv, then ~/hw/hidden_eval/manifest.csv)")
    ap.add_argument("--vast-image", metavar="PATH", default=str(DEFAULT_VAST_IMAGE),
                    help="JPEG served at /vast.jpg, written by scripts/vast_capture.py (default: %(default)s)")
    ap.add_argument("--listen", type=int, default=8765, help="HTTP port (default: %(default)s)")
    ap.add_argument("--bind", default="127.0.0.1", help="HTTP bind address (default: %(default)s, local only)")
    ap.add_argument("--gpu-cache", type=float, default=GPU_CACHE_MAX,
                    help=f"seconds a /api/gpu reading is reused (clamped to 0..{GPU_CACHE_MAX:g}, default %(default)s)")
    ap.add_argument("--cache", type=float, default=4.0,
                    help="seconds /api/train /api/eval /api/meta are reused (default: %(default)s)")
    ap.add_argument("--max-points", type=int, default=300,
                    help="max rows per curve sent to the page, evenly sampled, last row kept (default: %(default)s)")
    ap.add_argument("--quiet", action="store_true", help="no access log on stderr")
    return ap


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    if args.fake_gpu and not args.root:
        print("--fake-gpu is only for --root mode", file=sys.stderr)
        return 2
    if not 1 <= args.listen <= 65535:
        print("--listen must be 1..65535", file=sys.stderr)
        return 2
    try:
        source = (RemoteSource(args.remote, args.port, args.ssh_key, args.manifest) if args.remote
                  else LocalSource(args.root, args.fake_gpu, args.manifest))
    except ValueError as e:
        print(str(e), file=sys.stderr)
        return 2
    app = App(source, Path(args.vast_image).expanduser(), max(0.0, min(GPU_CACHE_MAX, args.gpu_cache)),
              max(0.0, args.cache), max(2, args.max_points))
    Handler.app, Handler.quiet = app, args.quiet
    try:
        httpd = ThreadingHTTPServer((args.bind, args.listen), Handler)
    except OSError as e:
        source.close()
        print(f"cannot listen on {args.bind}:{args.listen}: {e}", file=sys.stderr)
        return 1
    httpd.daemon_threads = True
    where = args.remote or f"root={source.root}" + (" (fake gpu)" if args.fake_gpu else "")
    print(f"[server] http://{args.bind}:{args.listen}/  source={source.name} {where}", file=sys.stderr, flush=True)
    def _term(signum, frame):     # SIGTERM -> same clean exit as Ctrl-C (closes the ssh mux, removes its dir)
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, _term)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
        source.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
