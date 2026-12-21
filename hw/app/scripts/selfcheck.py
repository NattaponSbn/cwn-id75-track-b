#!/usr/bin/env python3
"""ShopSnap (โจทย์ 4 · แทร็ก B) · ตรวจตัวเองก่อนส่ง — รันบนเครื่องเรา ไม่ใช้ GPU / อินเทอร์เน็ต / Vast.ai

  python3 scripts/selfcheck.py --results ~/cwn-id75-track-b/hw/results \\
      --evidence ~/evidence-live-clone --repo ~/cwn-id75-track-b [--release-dir ~/release]
  python3 scripts/selfcheck.py --selftest          # สร้าง fixture ในโฟลเดอร์ชั่วคราวแล้วทดสอบตัวเอง

  --results DIR      hw/results (train/ quality/ serving/ cost.md)
  --evidence DIR     clone ของ branch evidence-live (มี evidence/live/heartbeat.jsonl)
  --repo DIR         root ของ repository ที่ส่ง (README.md · submission.json · hw/evidence/gif · git ทุก branch)
  --release-dir DIR  โฟลเดอร์ที่มี asset ของ Release hw-final (adapter.tar.gz)

พิมพ์ PASS / FAIL / WARN / SKIP ต่อข้อพร้อมเหตุผลและตัวเลข · exit code = จำนวน FAIL (สูงสุด 255)
ข้อที่ไฟล์ยังไม่มี = SKIP พร้อมเหตุผล (ไม่ใช่ PASS) · ใช้ --final ให้ไฟล์ที่ต้องมีตอนส่งแต่ยังไม่มีเป็น FAIL

ครอบ: K1 hash chain + sha256 ของ recorder · K2 tag/nonce/label/seed · K3 ช่วงห่าง heartbeat/push ·
K4 GPU · K5 train-log ในช่วง train ≤ 60 นาที + asset ↔ model-card ↔ heartbeat ก่อน teardown ·
sha256 ไฟล์ใน results/ = ค่าล่าสุดใน heartbeat · K7 request_id 1:1 กับ nginx_access.log ·
K8 upstream 127.0.0.1:8001/8002 และแต่ละกลุ่ม ≥ 20% · K9 จำนวน/schema/answer คำนวณซ้ำจาก raw (ai/common/hw.py) ·
K10 summary.json เทียบคำนวณอิสระจาก loadgen_raw.jsonl (≤ 1% · ความจุ/error เท่ากันพอดี) และเทียบ ai/loadgen/summarize.py ·
K11 failover · K12 cost.md ↔ vast_billing.csv · K15 timelapse · เพดานขนาดไฟล์ · JSON ของเครื่องไม่มีค่าลับ ·
สแกนความลับทุก ref/ทุก commit ของ git · README header ↔ submission.json

ไม่อ่านค่าใด ๆ ในไฟล์ storage state (ตรวจเฉพาะชื่อไฟล์) · ค่าที่ดูเหมือนความลับพิมพ์แบบปิดบัง (6 ตัวแรก + …)
Python stdlib เท่านั้น
"""
from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1]
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))
try:
    from ai.common import hw as HW  # answer_from_raw · TAG · NONCE · SEED
except Exception:  # pragma: no cover
    HW = None
try:
    from ai.loadgen import summarize as SUMM  # ใช้เทียบไขว้กับการคำนวณอิสระ
except Exception:  # pragma: no cover
    SUMM = None

DEFAULT_TAG = getattr(HW, "TAG", "hw-75b-7fhuqx")
DEFAULT_NONCE = getattr(HW, "NONCE", "7fhuqxvpywzk")
DEFAULT_EXAMINEE = "75b"
DEFAULT_PROBLEM = 4
DEFAULT_PROBLEM_NAME = "ShopSnap"
DEFAULT_TRACK = "B"
DEFAULT_REPO_NAME = "cwn-id75-track-b"
RECORDER_SHA256 = "954d3c36115e00a9f0d90f5f1024283e3d6addc6126e3ac0ead50517545d4f3a"
RECORDER_VERSION = "1.0-rc1"

PORT_GROUP = {"127.0.0.1:8001": 0, "127.0.0.1:8002": 1}   # แทร็ก B: GPU0 8001 · GPU1 8002
LEVELS_B = [1, 2, 4, 8, 16, 32, 64, 128, 256, 512]
SLO_TTFT_P95_MS = float(getattr(SUMM, "SLO_TTFT_P95_MS", 2000.0))
SLO_SPEED_P5_TPS = float(getattr(SUMM, "SLO_SPEED_P5_TPS", 15.0))
WARMUP_US, MEASURE_US, TIMEOUT_US = 10_000_000, 60_000_000, 60_000_000
TOL = 0.01
MIN_US = 60_000_000
FAST_PHASES = {"eval", "load", "failover", "teardown"}
ASSET_NAMES = ("adapter.tar.gz",)
ANSWER_KEYS = {"category", "gender", "colour", "conf_pct", "desc_len"}
TRAIN_LOG_COLS = ["tag", "ts_utc", "step", "epoch", "train_loss", "lr", "gpu_mem_mb"]
VAL_LOG_COLS = ["tag", "ts_utc", "epoch", "step", "val_loss", "val_metric"]
MACHINE_FILES = ("train/split.json", "train/train-log.csv", "train/val-log.csv", "train/train-config.json",
                 "train/val_predictions.jsonl", "quality/baseline_predictions.jsonl", "quality/predictions.jsonl",
                 "serving/loadgen_raw.jsonl", "serving/nginx_access.log", "serving/nginx_error.log",
                 "serving/failover_timeline.json")
LIVE_REQUIRED = ("TAG", "heartbeat.jsonl", "vast_instance_start.json", "vast_instance_end.json",
                 "instances_empty.txt", "vast_billing.csv", "vast_backcheck.mp4",
                 "timelapse/train.mp4", "timelapse/eval.mp4")
SECRET_JSON_KEYS = ("extra_env", "jupyter_token", "onstart", "ssh_key")
ISO_MS = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z$")
HEX32 = re.compile(r"^[0-9a-f]{32}$")
KB, MB = 1024, 1024 * 1024

STATUSES = ("PASS", "FAIL", "WARN", "SKIP")


# ============================================================================ report
class Report:
    def __init__(self, quiet=False):
        self.items = []
        self.quiet = quiet

    def add(self, status, code, title, detail="", examples=None):
        assert status in STATUSES
        it = {"status": status, "code": code, "title": title, "detail": detail, "examples": list(examples or [])[:5]}
        self.items.append(it)
        if not self.quiet:
            line = f"{status:<4}  {code:<5} {title}"
            if detail:
                line += f" — {detail}"
            print(line, flush=True)
            for e in it["examples"]:
                print(f"            · {e}", flush=True)
        return it

    def count(self, status):
        return sum(1 for i in self.items if i["status"] == status)

    def by_code(self, code):
        return [i for i in self.items if i["code"] == code]


def guard(fn):
    """ข้อตรวจที่โยน exception = FAIL พร้อมสาเหตุ (ไม่ปล่อยให้ผ่านเงียบ ๆ)."""
    def wrap(ctx, rep):
        try:
            fn(ctx, rep)
        except Exception as e:  # noqa: BLE001
            rep.add("FAIL", "ERR", f"{fn.__name__} ตรวจไม่สำเร็จ", f"{type(e).__name__}: {e}")
    wrap.__name__ = fn.__name__
    return wrap


# ============================================================================ helpers
def parse_us(v):
    """เวลา UTC → epoch µs (int) · รับ ISO 8601 (Z/offset/ไม่มีโซน=UTC) หรือ epoch วินาที/มิลลิวินาที · ผิดรูป → None."""
    if v is None or v == "" or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        if not math.isfinite(v):
            return None
        return int(round(v * 1_000_000)) if abs(v) < 1e11 else int(round(v * 1000))
    s = str(v).strip()
    m = re.match(r"^(\d{4}-\d\d-\d\d)[T ](\d\d:\d\d:\d\d)(?:[.,](\d{1,9}))?\s*(Z|z|UTC|[+-]\d\d:?\d\d)?$", s)
    if not m:
        return None
    frac = (m.group(3) or "0")[:6].ljust(6, "0")
    tz = m.group(4) or "Z"
    if tz in ("Z", "z", "UTC"):
        tz = "+00:00"
    elif ":" not in tz:
        tz = tz[:3] + ":" + tz[3:]
    try:
        dt = datetime.fromisoformat(f"{m.group(1)}T{m.group(2)}.{frac}{tz}")
    except ValueError:
        return None
    d = dt - datetime(1970, 1, 1, tzinfo=timezone.utc)
    return (d.days * 86400 + d.seconds) * 1_000_000 + d.microseconds


def fmt_us(us):
    if us is None:
        return "-"
    return datetime.fromtimestamp(us / 1e6, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def fmt_dur(us):
    s = us / 1e6
    return f"{s / 60:.1f} นาที" if abs(s) >= 120 else f"{s:.1f} วินาที"


def find(base, rel):
    """base/rel หรือ base/rel.gz · ไม่มี → None."""
    if base is None:
        return None
    for cand in (base / rel, base / (rel + ".gz")):
        if cand.is_file():
            return cand
    return None


def open_text(p):
    if p.suffix == ".gz":
        return io.TextIOWrapper(gzip.open(p, "rb"), encoding="utf-8", errors="replace")
    return open(p, encoding="utf-8", errors="replace")


def read_jsonl(p):
    rows, bad = [], []
    with open_text(p) as f:
        for i, line in enumerate(f, 1):
            s = line.strip()
            if not s:
                continue
            try:
                o = json.loads(s)
                if not isinstance(o, dict):
                    raise ValueError("ไม่ใช่ object")
                rows.append(o)
            except ValueError as e:
                bad.append(f"บรรทัด {i}: {e}")
    return rows, bad


def read_json(p):
    with open_text(p) as f:
        return json.load(f)


def sha256_file(p, decompress=False):
    h = hashlib.sha256()
    opener = gzip.open if decompress else open
    with opener(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def close_enough(rep_v, calc_v, tol=TOL):
    if calc_v is None or rep_v is None:
        return calc_v is None and rep_v is None
    if isinstance(rep_v, bool) or not isinstance(rep_v, (int, float)):
        return False
    return abs(float(rep_v) - float(calc_v)) <= tol * abs(float(calc_v)) + 1e-6


def addr_list(s):
    """$upstream_addr: ', ' ระหว่าง server ที่ลอง · ' : ' ระหว่างกลุ่ม upstream."""
    if s is None:
        return []
    s = str(s).strip()
    if not s or s == "-":
        return []
    return [a.strip() for a in re.split(r"\s*,\s*|\s+:\s+", s) if a.strip()]


def mask(s):
    s = str(s)
    return s[:6] + "…" + f"({len(s)} ตัว)"


def is_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


# ============================================================================ context
class Ctx:
    def __init__(self, a):
        self.a = a
        self.results = Path(a.results).expanduser().resolve() if a.results else None
        self.repo = Path(a.repo).expanduser().resolve() if a.repo else None
        self.release = Path(a.release_dir).expanduser().resolve() if a.release_dir else None
        self.evidence_root = Path(a.evidence).expanduser().resolve() if a.evidence else None
        self.live = None
        if self.evidence_root:
            for cand in (self.evidence_root / "evidence" / "live", self.evidence_root / "live", self.evidence_root):
                if (cand / "heartbeat.jsonl").is_file() or (cand / "TAG").is_file():
                    self.live = cand
                    break
            if self.live is None and (self.evidence_root / "evidence" / "live").is_dir():
                self.live = self.evidence_root / "evidence" / "live"
        self.tag, self.nonce, self.examinee = a.tag, a.nonce, a.examinee
        self.final = a.final
        self._cache = {}

    def res(self, rel):
        return find(self.results, rel)

    def livef(self, rel):
        return find(self.live, rel)

    def missing(self, rep, code, title, what, required=True):
        st = "FAIL" if (self.final and required) else "SKIP"
        rep.add(st, code, title, f"ยังไม่มี {what}" + (" (ต้องมีตอนส่ง)" if required else ""))

    def jsonl(self, rel):
        key = ("jsonl", rel)
        if key not in self._cache:
            p = self.res(rel)
            self._cache[key] = (p, *read_jsonl(p)) if p else (None, [], [])
        return self._cache[key]

    def hb(self):
        if "hb" not in self._cache:
            p = self.livef("heartbeat.jsonl")
            self._cache["hb"] = Heartbeat(p) if p else None
        return self._cache["hb"]

    def access_log(self):
        if "nginx" not in self._cache:
            p = self.res("serving/nginx_access.log")
            self._cache["nginx"] = NginxLog(p) if p else None
        return self._cache["nginx"]


class Heartbeat:
    def __init__(self, path):
        self.path = path
        with open(path, "rb") as f:
            data = f.read()
        self.ends_with_nl = data.endswith(b"\n") or not data
        self.raw = data.splitlines()
        self.recs, self.bad = [], []
        for i, b in enumerate(self.raw):
            try:
                o = json.loads(b.decode("utf-8"))
                if not isinstance(o, dict):
                    raise ValueError("ไม่ใช่ object")
            except (ValueError, UnicodeDecodeError) as e:
                self.bad.append(f"บรรทัด {i + 1}: {e}")
                o = {}
            self.recs.append(o)
        self.ts = [parse_us(r.get("ts_utc")) for r in self.recs]
        self.phase = [r.get("phase") for r in self.recs]
        self.latest = {}      # key -> (sha, bytes, idx)
        self.sha_first = {}   # sha -> idx
        self.key_first = {}   # key -> idx
        for i, r in enumerate(self.recs):
            files = r.get("files") or {}
            if not isinstance(files, dict):
                continue
            for k, v in files.items():
                if not isinstance(v, dict):
                    continue
                sha = v.get("sha256")
                self.latest[k] = (sha, v.get("bytes"), i)
                self.key_first.setdefault(k, i)
                if sha:
                    self.sha_first.setdefault(sha, i)
        self.first_teardown = next((i for i, p in enumerate(self.phase) if p == "teardown"), None)

    def segments(self, phase):
        """[(i_first, i_last)] ของช่วงติดกันที่ phase นี้."""
        out, start = [], None
        for i, p in enumerate(self.phase):
            if p == phase and start is None:
                start = i
            if p != phase and start is not None:
                out.append((start, i - 1))
                start = None
        if start is not None:
            out.append((start, len(self.phase) - 1))
        return out

    def window(self, phase):
        """(ts บรรทัดแรก, ts บรรทัดสุดท้าย, ts บรรทัดถัดไปที่ไม่ใช่ phase นี้หรือ None) ของ phase · ไม่มี → None."""
        segs = self.segments(phase)
        if not segs:
            return None
        i0, i1 = segs[0][0], segs[-1][1]
        nxt = self.ts[i1 + 1] if i1 + 1 < len(self.ts) else None
        return self.ts[i0], self.ts[i1], nxt


class NginxLog:
    def __init__(self, path):
        self.path = path
        self.lines, self.bad = [], []
        self.by_id = defaultdict(list)
        with open_text(path) as f:
            for i, line in enumerate(f, 1):
                s = line.rstrip("\n")
                if not s.strip():
                    continue
                p = s.split("|")
                if len(p) < 9:
                    self.bad.append(f"บรรทัด {i}: {len(p)} ช่อง (ต้องมี 9)")
                    continue
                if len(p) > 9:  # uri มี '|' → รวมช่องกลาง
                    p = p[:7] + ["|".join(p[7:-1]), p[-1]]
                try:
                    msec = float(p[1])
                except ValueError:
                    msec = None
                rec = {"line": i, "request_id": p[0], "msec": msec, "upstream": p[2], "status": p[5],
                       "method": p[6], "uri": p[7], "tag": p[8].strip()}
                self.lines.append(rec)
                self.by_id[p[0]].append(rec)


# ============================================================================ K1 · hash chain + recorder
@guard
def check_k1(ctx, rep):
    if ctx.a.recorder_file:
        p = Path(ctx.a.recorder_file).expanduser()
        if not p.is_file():
            rep.add("SKIP", "K1", "sha256 ของไฟล์ recorder.py ที่ใช้", f"ไม่มีไฟล์ {p}")
        else:
            got = sha256_file(p)
            rep.add("PASS" if got == ctx.a.recorder_sha256 else "FAIL", "K1", "sha256 ของไฟล์ recorder.py ที่ใช้",
                    f"{p.name} = {got[:12]}… คาด {ctx.a.recorder_sha256[:12]}…")
    hb = ctx.hb()
    if hb is None:
        return ctx.missing(rep, "K1", "hash chain ของ heartbeat.jsonl", "evidence/live/heartbeat.jsonl")
    if not hb.raw:
        return rep.add("FAIL", "K1", "hash chain ของ heartbeat.jsonl", "ไฟล์ว่าง")
    breaks, seq_bad = [], []
    prev = "0" * 64
    for i, b in enumerate(hb.raw):
        r = hb.recs[i]
        if r.get("prev_hash") != prev:
            breaks.append(f"บรรทัด {i + 1}: prev_hash={str(r.get('prev_hash'))[:12]}… คาด {prev[:12]}…")
        if r.get("seq") != i:
            seq_bad.append(f"บรรทัด {i + 1}: seq={r.get('seq')} คาด {i}")
        prev = hashlib.sha256(b).hexdigest()
    if hb.bad:
        rep.add("FAIL", "K1", "heartbeat.jsonl อ่านเป็น JSON ได้ทุกบรรทัด", f"{len(hb.bad)} บรรทัดเสีย", hb.bad)
    if not hb.ends_with_nl:
        rep.add("WARN", "K1", "heartbeat.jsonl จบด้วยขึ้นบรรทัดใหม่", "บรรทัดสุดท้ายไม่มี \\n (เขียนไม่ครบ?)")
    if breaks:
        rep.add("FAIL", "K1", "hash chain ของ heartbeat.jsonl ไม่ขาด", f"ขาด {len(breaks)} จุดจาก {len(hb.raw)} บรรทัด", breaks)
    else:
        rep.add("PASS", "K1", "hash chain ของ heartbeat.jsonl ไม่ขาด",
                f"{len(hb.raw)} บรรทัด prev_hash ตรงทุกบรรทัด (บรรทัดแรก = 0×64)")
    if seq_bad:
        rep.add("WARN", "K1", "seq ต่อเนื่อง 0,1,2,…", f"{len(seq_bad)} บรรทัดไม่ตรง", seq_bad)
    statics = [(i, r["static"]) for i, r in enumerate(hb.recs) if isinstance(r.get("static"), dict)]
    if not statics:
        return rep.add("FAIL", "K1", "sha256 ของ recorder ใน heartbeat", "ไม่มีบรรทัดที่มี static.recorder_sha256")
    wrong = [f"บรรทัด {i + 1}: {s.get('recorder_sha256')}" for i, s in statics
             if s.get("recorder_sha256") != ctx.a.recorder_sha256]
    vers = sorted({str(s.get("recorder_version")) for _, s in statics})
    if wrong:
        rep.add("FAIL", "K1", "sha256 ของ recorder ตรงค่าที่ผู้สอนประกาศ", f"{len(wrong)}/{len(statics)} บรรทัดไม่ตรง", wrong)
    else:
        rep.add("PASS", "K1", "sha256 ของ recorder ตรงค่าที่ผู้สอนประกาศ",
                f"{len(statics)} บรรทัดที่มี static = {ctx.a.recorder_sha256[:12]}… · version {','.join(vers)}")
    if vers != [RECORDER_VERSION]:
        rep.add("WARN", "K1", "recorder_version", f"พบ {vers} คาด {RECORDER_VERSION}")


# ============================================================================ K2 · tag / nonce / label / seed
@guard
def check_k2(ctx, rep):
    exp_tag = f"hw-{ctx.examinee}-{ctx.nonce[:6]}"
    if ctx.tag != exp_tag:
        rep.add("FAIL", "K2", "ป้ายเครื่องตามสูตร hw-<เลขผู้สอบ><a|b>-<nonce6>", f"--tag {ctx.tag} แต่สูตรได้ {exp_tag}")
    else:
        rep.add("PASS", "K2", "ป้ายเครื่องตามสูตร", f"{ctx.tag} = hw-{ctx.examinee}-{ctx.nonce[:6]}")
    seed = int(hashlib.sha256(ctx.nonce.encode()).hexdigest()[:8], 16)
    any_checked = False

    def tally(title, values, extra=""):
        nonlocal any_checked
        any_checked = True
        bad = [f"{w}: {v!r}" for w, v in values if v != ctx.tag]
        if bad:
            rep.add("FAIL", "K2", f"tag ทุกบรรทัด · {title}", f"{len(bad)}/{len(values)} ไม่ตรง {ctx.tag}", bad)
        elif not values:
            rep.add("WARN", "K2", f"tag ทุกบรรทัด · {title}", "ไม่มีบรรทัดข้อมูล")
        else:
            rep.add("PASS", "K2", f"tag ทุกบรรทัด · {title}", f"{len(values)} บรรทัด{extra}")

    hb = ctx.hb()
    if hb is not None:
        tally("heartbeat.jsonl", [(f"บรรทัด {i + 1}", r.get("tag")) for i, r in enumerate(hb.recs)])
        bad_n = [f"บรรทัด {i + 1}" for i, r in enumerate(hb.recs) if r.get("nonce") != ctx.nonce]
        rep.add("FAIL" if bad_n else "PASS", "K2", "nonce ใน heartbeat",
                f"{len(bad_n)} บรรทัดไม่ใช่ {ctx.nonce}" if bad_n else f"ทุกบรรทัด = {ctx.nonce}", bad_n)
    for rel in ("quality/predictions.jsonl", "quality/baseline_predictions.jsonl", "train/val_predictions.jsonl",
                "serving/loadgen_raw.jsonl"):
        p, rows, _ = ctx.jsonl(rel)
        if p:
            tally(rel, [(f"บรรทัด {i + 1}", r.get("tag")) for i, r in enumerate(rows)])
    for rel in ("train/train-log.csv", "train/val-log.csv"):
        p = ctx.res(rel)
        if p:
            with open_text(p) as f:
                rows = list(csv.DictReader(f))
            tally(rel, [(f"แถว {i + 2}", r.get("tag")) for i, r in enumerate(rows)])
    nl = ctx.access_log()
    if nl:
        tally("nginx_access.log (ช่องสุดท้าย)", [(f"บรรทัด {r['line']}", r["tag"]) for r in nl.lines])
    for rel in ("serving/failover_timeline.json", "train/model-card.json", "train/train-config.json"):
        p = ctx.res(rel)
        if p:
            o = read_json(p)
            tally(rel, [("tag", o.get("tag") if isinstance(o, dict) else None)])
    p = ctx.res("train/train-config.json")
    if p:
        o = read_json(p)
        s = o.get("seed") if isinstance(o, dict) else None
        rep.add("PASS" if s == seed else "FAIL", "K2", "train-config.json seed = สูตรจาก nonce",
                f"seed={s} คาด {seed}")
    else:
        ctx.missing(rep, "K2", "train-config.json seed = สูตรจาก nonce", "results/train/train-config.json")
    p = ctx.livef("TAG")
    if p:
        v = p.read_text(encoding="utf-8", errors="replace").strip()
        rep.add("PASS" if v == ctx.tag else "FAIL", "K2", "evidence/live/TAG", f"{v!r}")
    for name in ("vast_instance_start.json", "vast_instance_end.json"):
        p = ctx.livef(name)
        if not p:
            continue
        o = read_json(p)
        label = None
        if isinstance(o, dict):
            label = o.get("label")
            if label is None and isinstance(o.get("instances"), dict):
                label = o["instances"].get("label")
        ok = isinstance(label, str) and ctx.tag in label and ctx.nonce[:6] in label
        rep.add("PASS" if ok else "FAIL", "K2", f"label ของเครื่องใน {name} มี tag/nonce", f"label={label!r}")
    if ctx.repo:
        envs = [p for p in (ctx.repo / "hw" / "app" / ".env.example", ctx.repo / "app" / ".env.example",
                            ctx.repo / ".env.example") if p.is_file()]
        if envs:
            txt = envs[0].read_text(encoding="utf-8", errors="replace")
            m = re.search(r"^\s*STUDENT_TAG\s*=\s*\"?([^\s\"#]*)", txt, re.M)
            v = m.group(1) if m else None
            rep.add("PASS" if v == ctx.tag else "FAIL", "K2", "STUDENT_TAG ใน .env.example",
                    f"{envs[0].relative_to(ctx.repo)}: {v!r}")
        else:
            rep.add("SKIP", "K2", "STUDENT_TAG ใน .env.example", "ไม่พบ hw/app/.env.example ใน --repo")
    if not any_checked and hb is None:
        rep.add("SKIP", "K2", "tag ในล็อก", "ยังไม่มีล็อกใดให้ตรวจ")


# ============================================================================ K3 · ช่วงห่าง heartbeat / push
@guard
def check_k3(ctx, rep):
    hb = ctx.hb()
    if hb is None:
        return ctx.missing(rep, "K3", "ช่วงห่างของ heartbeat / push ≤ 15 นาที", "heartbeat.jsonl")
    ts = [t for t in hb.ts if t is not None]
    if len(ts) < 2:
        return rep.add("SKIP", "K3", "ช่วงห่างของ heartbeat", f"มีเวลาเพียง {len(ts)} บรรทัด")
    big, odd, back = [], [], []
    for i in range(1, len(hb.ts)):
        a, b = hb.ts[i - 1], hb.ts[i]
        if a is None or b is None:
            continue
        d = b - a
        if d < 0:
            back.append(f"บรรทัด {i + 1}: ถอยหลัง {fmt_dur(-d)}")
        elif d > 15 * MIN_US:
            big.append(f"บรรทัด {i} → {i + 1}: {fmt_dur(d)} ({fmt_us(a)} → {fmt_us(b)})")
        else:
            lim = 15e6 if hb.phase[i - 1] in FAST_PHASES else 75e6
            if d > lim:
                odd.append(f"บรรทัด {i} → {i + 1} ({hb.phase[i - 1]}): {fmt_dur(d)}")
    maxgap = max(b - a for a, b in zip(ts, ts[1:]))
    if big or back:
        rep.add("FAIL", "K3", "ช่วงห่างของ heartbeat ≤ 15 นาที", f"{len(big)} ช่วงเกิน · {len(back)} ช่วงเวลาถอย", big + back)
    else:
        rep.add("PASS", "K3", "ช่วงห่างของ heartbeat ≤ 15 นาที",
                f"{len(ts)} บรรทัด {fmt_us(ts[0])} → {fmt_us(ts[-1])} · ห่างสุด {fmt_dur(maxgap)}")
    if odd:
        rep.add("WARN", "K3", "ช่วงห่างตามรอบของ recorder (60 วินาที / 5 วินาที)", f"{len(odd)} ช่วงช้ากว่ารอบ", odd)
    # push ที่ recorder บันทึกว่าสำเร็จ (last_push_ok_utc) — ใกล้เคียงเวลา push ฝั่ง server ที่สุดที่ตรวจได้จากไฟล์
    oks = []
    for r in hb.recs:
        t = parse_us(r.get("last_push_ok_utc"))
        if t is not None and (not oks or t != oks[-1]):
            oks.append(t)
    if not oks:
        rep.add("FAIL", "K3", "push สำเร็จระหว่างเช่าเครื่อง", "ไม่มี last_push_ok_utc ใน heartbeat เลย (push ก้อนเดียวตอนท้าย?)")
    else:
        pts = [ts[0]] + oks
        gaps = [(a, b) for a, b in zip(pts, pts[1:]) if b - a > 15 * MIN_US]
        tail = ts[-1] - oks[-1]
        ex = [f"{fmt_us(a)} → {fmt_us(b)} = {fmt_dur(b - a)}" for a, b in gaps]
        if tail > 15 * MIN_US:
            ex.append(f"push สำเร็จล่าสุด {fmt_us(oks[-1])} แต่ heartbeat สุดท้าย {fmt_us(ts[-1])} (≥ {fmt_dur(tail)})")
        rep.add("FAIL" if ex else "PASS", "K3", "ช่วงห่างของ push ≤ 15 นาที (จาก last_push_ok_utc)",
                f"{len(oks)} push · heartbeat แรก→push แรก {fmt_dur(oks[0] - ts[0])}"
                + ("" if ex else f" · ห่างสุด {fmt_dur(max([b - a for a, b in zip(pts, pts[1:])] + [max(tail, 0)]))}")
                + " · เวลาฝั่ง server ของ GitHub ตรวจจากไฟล์ไม่ได้", ex)
    last = hb.recs[-1]
    if last.get("reason") != "exit":
        rep.add("WARN", "K3", "heartbeat สุดท้ายเป็นบรรทัด exit ของ recorder",
                f"reason={last.get('reason')!r} (ยังไม่ kill recorder หรือ clone ก่อน push สุดท้าย)")
    if hb.first_teardown is None:
        rep.add("WARN" if not ctx.final else "FAIL", "K3", "มี heartbeat ช่วง teardown", "ยังไม่มี phase=teardown")
    # เวลา commit ของ branch evidence-live (เวลานาฬิกาเครื่องที่เช่า ไม่ใช่เวลา push ฝั่ง server)
    if ctx.evidence_root and (ctx.evidence_root / ".git").exists():
        r = _git(ctx.evidence_root, "log", "--format=%ct", "HEAD")
        if r and r.returncode == 0:
            cts = sorted(int(x) * 1_000_000 for x in r.stdout.split())
            cts = [t for t in cts if ts[0] - MIN_US <= t <= ts[-1] + 15 * MIN_US]
            pts = [ts[0]] + cts
            g = [f"{fmt_us(a)} → {fmt_us(b)} = {fmt_dur(b - a)}" for a, b in zip(pts, pts[1:]) if b - a > 15 * MIN_US]
            rep.add("WARN" if g else "PASS", "K3", "ช่วงห่างของ commit ใน clone evidence-live ≤ 15 นาที",
                    f"{len(cts)} commit ในช่วง heartbeat (เวลาเครื่องที่เช่า)", g)


# ============================================================================ K4 · GPU
@guard
def check_k4(ctx, rep):
    hb = ctx.hb()
    if hb is None:
        return ctx.missing(rep, "K4", "GPU 2 ใบ uuid คงที่ / ทำงานตามช่วง", "heartbeat.jsonl")
    uu = Counter()
    sets = Counter()
    for r in hb.recs:
        g = r.get("gpus") or []
        s = tuple(sorted(str(x.get("uuid")) for x in g if isinstance(x, dict)))
        if s:
            sets[s] += 1
            uu.update(s)
    if not sets:
        return rep.add("FAIL", "K4", "GPU uuid ใน heartbeat", "ไม่มีข้อมูล GPU เลย")
    main = sets.most_common(1)[0][0]
    ok = len(main) == 2 and len(uu) == 2
    rep.add("PASS" if ok else "FAIL", "K4", "GPU uuid 2 ค่าคงที่ตลอด",
            f"พบ uuid {len(uu)} ค่า · ชุดที่พบ {len(sets)} แบบ · ชุดหลัก {len(main)} ใบ")

    def rows_of(phase):
        out = defaultdict(list)
        for r in hb.recs:
            if r.get("phase") == phase:
                for g in r.get("gpus") or []:
                    if isinstance(g, dict):
                        out[g.get("index")].append(g)
        return out
    tr = rows_of("train")
    if not tr:
        ctx.missing(rep, "K4", "ช่วง train: มัธยฐาน util ≥ 30% อย่างน้อย 1 ใบ", "heartbeat ช่วง train")
    else:
        meds = {}
        for idx, gs in tr.items():
            u = sorted(float(g["util_pct"]) for g in gs if isinstance(g.get("util_pct"), (int, float)))
            meds[idx] = u[(len(u) - 1) // 2] if u else None
        best = max((m for m in meds.values() if m is not None), default=None)
        rep.add("PASS" if best is not None and best >= 30 else "FAIL", "K4", "ช่วง train: มัธยฐาน util ≥ 30% อย่างน้อย 1 ใบ",
                ", ".join(f"GPU{k}={v}" for k, v in sorted(meds.items(), key=lambda kv: str(kv[0]))))
    for ph in ("eval", "load"):
        rs = rows_of(ph)
        if not rs:
            ctx.missing(rep, "K4", f"ช่วง {ph}: GPU ทั้ง 2 ใบ mem ≥ 500 MB และ util > 0%", f"heartbeat ช่วง {ph}")
            continue
        info, good = [], len(rs) >= 2
        for idx, gs in sorted(rs.items(), key=lambda kv: str(kv[0])):
            mem = [float(g["mem_used_mb"]) for g in gs if isinstance(g.get("mem_used_mb"), (int, float))]
            util = [float(g["util_pct"]) for g in gs if isinstance(g.get("util_pct"), (int, float))]
            mem_ok = bool(mem) and min(mem) >= 500
            util_ok = any(u > 0 for u in util)
            good = good and mem_ok and util_ok
            info.append(f"GPU{idx}: mem ต่ำสุด {min(mem) if mem else '-'} MB · util>0 {sum(u > 0 for u in util)}/{len(util)}")
        rep.add("PASS" if good else "FAIL", "K4", f"ช่วง {ph}: GPU ทั้ง 2 ใบ mem ≥ 500 MB และ util > 0%", " · ".join(info))


# ============================================================================ K5 · train-log ในช่วง train
@guard
def check_k5_train(ctx, rep):
    p = ctx.res("train/train-log.csv")
    hb = ctx.hb()
    if not p:
        return ctx.missing(rep, "K5", "train-log.csv อยู่ในช่วง train", "results/train/train-log.csv")
    with open_text(p) as f:
        rdr = csv.reader(f)
        header = next(rdr, [])
        rows = [r for r in rdr if any(c.strip() for c in r)]
    if [h.strip() for h in header] != TRAIN_LOG_COLS:
        rep.add("FAIL", "K5", "หัวคอลัมน์ train-log.csv", f"{header} คาด {TRAIN_LOG_COLS}")
        return
    ti = TRAIN_LOG_COLS.index("ts_utc")
    ts = [parse_us(r[ti]) if len(r) > ti else None for r in rows]
    badts = [f"แถว {i + 2}: {rows[i][ti] if len(rows[i]) > ti else ''!r}" for i, t in enumerate(ts) if t is None]
    if badts:
        rep.add("FAIL", "K5", "ts_utc ของ train-log.csv อ่านได้ทุกแถว", f"{len(badts)} แถวอ่านไม่ได้", badts)
    if not rows:
        return rep.add("FAIL", "K5", "train-log.csv มีข้อมูล", "ไม่มีแถว")
    if hb is None:
        return ctx.missing(rep, "K5", "train-log.csv อยู่ในช่วง train", "heartbeat.jsonl (ใช้หาช่วง train)")
    w = hb.window("train")
    if w is None:
        return rep.add("FAIL", "K5", "ช่วง train ใน heartbeat", "ไม่มีบรรทัด phase=train")
    t0, t1, nxt = w
    segs = hb.segments("train")
    dur = t1 - t0
    rep.add("PASS" if dur <= 60 * MIN_US else "FAIL", "K5", "ช่วง train ≤ 60 นาที (บรรทัดแรก→สุดท้ายของ phase train)",
            f"{fmt_us(t0)} → {fmt_us(t1)} = {fmt_dur(dur)} · {len(segs)} ช่วงย่อย")
    if len(segs) > 1:
        rep.add("WARN", "K5", "phase train ต่อเนื่องช่วงเดียว", f"แยกเป็น {len(segs)} ช่วง (มี phase อื่นคั่น)")
    valid = [t for t in ts if t is not None]
    outside = [f"แถว {i + 2}: {fmt_us(t)}" for i, t in enumerate(ts) if t is not None and not (t0 <= t <= t1)]
    hard = [f"แถว {i + 2}: {fmt_us(t)}" for i, t in enumerate(ts)
            if t is not None and not (t0 <= t and (t <= t1 or (nxt is not None and t < nxt)))]
    span = f"{len(valid)} แถว {fmt_us(min(valid))} → {fmt_us(max(valid))} · ช่วง train {fmt_us(t0)} → {fmt_us(t1)}"
    if hard:
        rep.add("FAIL", "K5", "ts_utc ทุกแถวของ train-log.csv อยู่ในช่วง train", f"{len(hard)} แถวอยู่นอกช่วง · {span}", hard)
    elif outside:
        rep.add("WARN", "K5", "ts_utc ทุกแถวของ train-log.csv อยู่ในช่วง train",
                f"{len(outside)} แถวอยู่หลัง heartbeat train บรรทัดสุดท้ายแต่ก่อนเปลี่ยน phase · {span}", outside)
    else:
        rep.add("PASS", "K5", "ts_utc ทุกแถวของ train-log.csv อยู่ในช่วง train", span)
    if max(valid) - min(valid) > 60 * MIN_US:
        rep.add("FAIL", "K5", "train-log.csv ครอบเวลา ≤ 60 นาที", fmt_dur(max(valid) - min(valid)))
    vp = ctx.res("train/val-log.csv")
    if vp:
        with open_text(vp) as f:
            rdr = csv.reader(f)
            vh = [h.strip() for h in next(rdr, [])]
            vrows = [r for r in rdr if any(c.strip() for c in r)]
        if vh != VAL_LOG_COLS:
            rep.add("FAIL", "K5", "หัวคอลัมน์ val-log.csv", f"{vh} คาด {VAL_LOG_COLS}")
        else:
            vts = [parse_us(r[1]) for r in vrows if len(r) > 1]
            out = [fmt_us(t) for t in vts if t is not None and not (t0 <= t and (t <= t1 or (nxt and t < nxt)))]
            rep.add("WARN" if out else "PASS", "K5", "val-log.csv อยู่ในช่วง train", f"{len(vrows)} แถว · นอกช่วง {len(out)}", out)


# ============================================================================ K5 · asset ↔ model-card ↔ heartbeat
@guard
def check_k5_assets(ctx, rep):
    mp = ctx.res("train/model-card.json")
    hb = ctx.hb()
    card = read_json(mp) if mp else None
    files = {}
    if card is not None:
        for f in (card.get("files") or []) if isinstance(card, dict) else []:
            if isinstance(f, dict) and f.get("name"):
                files[f["name"]] = f
        miss = [n for n in ASSET_NAMES if n not in files]
        rep.add("FAIL" if miss else "PASS", "K5", "model-card.json ระบุ asset ของ Release",
                f"files = {sorted(files)}" + (f" · ขาด {miss}" if miss else ""))
    else:
        ctx.missing(rep, "K5", "model-card.json ระบุ asset", "results/train/model-card.json")
    if ctx.release is None:
        rep.add("SKIP", "K5", "sha256 ของ asset ตรง model-card.json", "ไม่ได้ใส่ --release-dir")
    elif not ctx.release.is_dir():
        rep.add("SKIP", "K5", "sha256 ของ asset ตรง model-card.json", f"ไม่มีโฟลเดอร์ {ctx.release}")
    else:
        assets = {p.name: p for p in sorted(ctx.release.iterdir()) if p.is_file() and not p.name.startswith(".")}
        for n in ASSET_NAMES:
            if n not in assets:
                ctx.missing(rep, "K5", f"asset {n} ใน --release-dir", n)
        for n, p in assets.items():
            sha, size = sha256_file(p), p.stat().st_size
            f = files.get(n)
            if card is None:
                rep.add("SKIP", "K5", f"{n} ตรง model-card.json", "ไม่มี model-card.json")
            elif f is None:
                rep.add("FAIL", "K5", f"{n} ตรง model-card.json", "ไม่มีชื่อนี้ใน model-card.json files")
            else:
                ok = f.get("sha256") == sha and f.get("bytes") == size
                rep.add("PASS" if ok else "FAIL", "K5", f"{n} ตรง model-card.json",
                        f"sha256 {sha[:12]}… {'=' if f.get('sha256') == sha else '≠'} {str(f.get('sha256'))[:12]}… · "
                        f"bytes {size} {'=' if f.get('bytes') == size else '≠'} {f.get('bytes')}")
            _asset_in_hb(ctx, rep, n, sha, hb)
    if card is not None and ctx.release is None:
        for n, f in files.items():
            _asset_in_hb(ctx, rep, n, f.get("sha256"), hb, src="model-card")


def _asset_in_hb(ctx, rep, name, sha, hb, src="asset"):
    title = f"sha256 ของ {name} ({src}) อยู่ใน heartbeat ก่อน teardown"
    if hb is None:
        return ctx.missing(rep, "K5", title, "heartbeat.jsonl")
    i = hb.sha_first.get(sha)
    if i is None:
        return rep.add("FAIL", "K5", title, f"{str(sha)[:12]}… ไม่เคยปรากฏใน heartbeat")
    keys = [k for k, v in hb.latest.items() if v[0] == sha]
    if hb.first_teardown is None:
        return rep.add("WARN", "K5", title, f"ปรากฏบรรทัด {i + 1} ({keys[:1]}) แต่ heartbeat ยังไม่มีช่วง teardown")
    ok = i < hb.first_teardown
    rep.add("PASS" if ok else "FAIL", "K5", title,
            f"ปรากฏครั้งแรกบรรทัด {i + 1} phase={hb.phase[i]} · teardown เริ่มบรรทัด {hb.first_teardown + 1}")


# ============================================================================ results/ sha256 = ค่าล่าสุดใน heartbeat
@guard
def check_results_sha(ctx, rep):
    hb = ctx.hb()
    if ctx.results is None or not ctx.results.is_dir():
        return rep.add("SKIP", "RES", "sha256 ไฟล์ใน results/ = ค่าล่าสุดใน heartbeat", "ไม่มี --results")
    if hb is None:
        return ctx.missing(rep, "RES", "sha256 ไฟล์ใน results/ = ค่าล่าสุดใน heartbeat", "heartbeat.jsonl")
    ok, bad, missing_machine, local_only = [], [], [], []
    for p in sorted(ctx.results.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(ctx.results).as_posix()
        if rel.startswith("train/weights/"):
            continue
        gz = rel.endswith(".gz")
        base = rel[:-3] if gz else rel
        key = "results/" + base
        if key not in hb.latest:
            (missing_machine if base in MACHINE_FILES else local_only).append(rel)
            continue
        want = hb.latest[key][0]
        got = sha256_file(p, decompress=gz)
        (ok if got == want else bad).append(f"{rel}: {got[:12]}… vs heartbeat บรรทัด {hb.latest[key][2] + 1} {str(want)[:12]}…")
    if bad:
        rep.add("FAIL", "RES", "sha256 ไฟล์ใน results/ = ค่าล่าสุดใน heartbeat", f"{len(bad)} ไฟล์ไม่ตรง (ถูกแก้หลังคัดลอก?)", bad)
    elif ok:
        rep.add("PASS", "RES", "sha256 ไฟล์ใน results/ = ค่าล่าสุดใน heartbeat", f"{len(ok)} ไฟล์ตรง")
    else:
        rep.add("SKIP", "RES", "sha256 ไฟล์ใน results/ = ค่าล่าสุดใน heartbeat", "ไม่มีไฟล์ใน results/ ที่อยู่ใน heartbeat")
    if missing_machine:
        rep.add("FAIL", "RES", "ไฟล์ที่ต้องเขียนบนเครื่องเช่ามี sha256 ใน heartbeat",
                f"{len(missing_machine)} ไฟล์ไม่เคยปรากฏ (สร้างทีหลังแล้วคัดลอกเข้า?)", missing_machine)
    if local_only:
        rep.add("WARN", "RES", "ไฟล์ใน results/ ที่ไม่อยู่ใน heartbeat",
                f"{len(local_only)} ไฟล์ (เอกสารที่เขียนบนเครื่องเราได้ เช่น cost.md · COMPARE.md · SERVING.md)", local_only)


# ============================================================================ K9 · จำนวน / schema / answer
PRED_FILES = (("quality/predictions.jsonl", "trained"), ("quality/baseline_predictions.jsonl", "baseline"))


def manifest_ids(ctx):
    p = Path(ctx.a.manifest).expanduser() if ctx.a.manifest else ctx.res("quality/manifest.csv")
    if not p or not p.is_file():
        return None, None
    with open_text(p) as f:
        rows = list(csv.DictReader(f))
    return p, [str(r.get("id", "")).strip() for r in rows]


def schema_errors(r, model, val=False):
    e = []
    for k, typ in (("tag", str), ("id", str), ("model", str), ("status", int), ("raw", dict)):
        if k not in r:
            e.append(f"ไม่มี {k}")
        elif not isinstance(r[k], typ) or isinstance(r[k], bool):
            e.append(f"{k} ชนิดผิด")
    for k in ("request_id", "x_upstream", "t_send", "t_recv", "answer", "error"):
        if k not in r:
            e.append(f"ไม่มี {k}")
    if model and r.get("model") != model:
        e.append(f"model={r.get('model')!r}")
    for k in ("t_send", "t_recv"):
        if r.get(k) is not None and not ISO_MS.match(str(r.get(k))):
            e.append(f"{k} ไม่ใช่ ISO ms Z")
    rid = r.get("request_id")
    if rid is not None and not (isinstance(rid, str) and HEX32.match(rid)):
        e.append("request_id ไม่ใช่ hex 32 ตัว")
    if r.get("status") == 200 and rid is None and not val:
        e.append("status 200 แต่ไม่มี request_id")
    a = r.get("answer")
    if a is not None:
        if not isinstance(a, dict) or set(a) != ANSWER_KEYS:
            e.append(f"answer keys {sorted(a) if isinstance(a, dict) else type(a).__name__}")
    err = r.get("error")
    if err is not None and not isinstance(err, str):
        e.append("error ไม่ใช่ string/null")
    if a is None and not err:
        e.append("answer null แต่ไม่มี error")
    raw = r.get("raw")
    if isinstance(raw, dict) and r.get("status") == 200:
        if not isinstance(raw.get("text"), str):
            e.append("raw.text")
        if not isinstance(raw.get("logprobs"), list):
            e.append("raw.logprobs")
        if not is_int(raw.get("completion_tokens")) and a is not None:
            e.append("raw.completion_tokens")
    if val and "truth" not in r:
        e.append("ไม่มี truth")
    if not val and "truth" in r:
        e.append("มี truth (ใช้ได้เฉพาะ val_predictions)")
    return e


@guard
def check_k9_counts(ctx, rep):
    mpath, ids = manifest_ids(ctx)
    if ids is None:
        ctx.missing(rep, "K9", "manifest.csv", "results/quality/manifest.csv")
    else:
        dup_m = [k for k, c in Counter(ids).items() if c > 1]
        rep.add("FAIL" if dup_m or not ids else "PASS", "K9", "manifest.csv อ่านได้",
                f"{len(ids)} id · ซ้ำ {len(dup_m)}", dup_m)
    for rel, model in PRED_FILES:
        p, rows, bad = ctx.jsonl(rel)
        name = rel.split("/")[-1]
        if not p:
            ctx.missing(rep, "K9", f"{name} ครบตาม manifest", f"results/{rel}")
            continue
        if bad:
            rep.add("FAIL", "K9", f"{name} เป็น JSONL ที่อ่านได้", f"{len(bad)} บรรทัดเสีย", bad)
        got = [str(r.get("id")) for r in rows]
        dups = [k for k, c in Counter(got).items() if c > 1]
        if ids is None:
            rep.add("SKIP", "K9", f"{name} จำนวนบรรทัด = manifest", f"{len(rows)} บรรทัด · ไม่มี manifest ให้เทียบ")
        else:
            extra = sorted(set(got) - set(ids))
            miss = sorted(set(ids) - set(got))
            ok = len(rows) == len(ids) and not dups and not extra and not miss and not bad
            rep.add("PASS" if ok else "FAIL", "K9", f"{name} จำนวนบรรทัด = manifest ไม่มี id ซ้ำ",
                    f"{len(rows)}/{len(ids)} บรรทัด · ซ้ำ {len(dups)} · ขาด {len(miss)} · เกิน {len(extra)}",
                    [f"ซ้ำ {d}" for d in dups] + [f"ขาด {m}" for m in miss] + [f"ไม่อยู่ใน manifest {x}" for x in extra])
        errs = []
        for i, r in enumerate(rows, 1):
            e = schema_errors(r, model)
            if e:
                errs.append(f"บรรทัด {i} id={r.get('id')}: {', '.join(e)}")
        rep.add("FAIL" if errs else "PASS", "K9", f"{name} ตรง schema", f"{len(errs)}/{len(rows)} บรรทัดผิด", errs)
        n_err = sum(1 for r in rows if r.get("answer") is None)
        if n_err:
            rep.add("WARN", "K9", f"{name} รายการที่ตอบไม่สำเร็จ", f"{n_err} บรรทัด answer=null (นับเป็นตอบผิด)",
                    [f"{r.get('id')}: {r.get('error')}" for r in rows if r.get("answer") is None])
    p, rows, bad = ctx.jsonl("train/val_predictions.jsonl")
    if p:
        sp = ctx.res("train/split.json")
        val_ids = None
        if sp:
            s = read_json(sp)
            val_ids = [str(x.get("id")) for x in (s.get("val") or []) if isinstance(x, dict)] if isinstance(s, dict) else None
        errs = [f"บรรทัด {i}: {', '.join(e)}" for i, r in enumerate(rows, 1) if (e := schema_errors(r, None, val=True))]
        rep.add("FAIL" if errs or bad else "PASS", "K9", "val_predictions.jsonl ตรง schema (มี truth)",
                f"{len(rows)} บรรทัด · ผิด {len(errs)} · อ่านไม่ได้ {len(bad)}", errs + bad)
        if val_ids is not None:
            for model in sorted({str(r.get("model")) for r in rows}):
                got = [str(r.get("id")) for r in rows if str(r.get("model")) == model]
                ok = sorted(got) == sorted(val_ids)
                rep.add("PASS" if ok else "WARN", "K9", f"val_predictions ({model}) ครบตาม split.json val",
                        f"{len(got)}/{len(val_ids)} · ซ้ำ {len(got) - len(set(got))}")


@guard
def check_k9_answer(ctx, rep):
    if HW is None or not hasattr(HW, "answer_from_raw"):
        return rep.add("SKIP", "K9", "answer คำนวณซ้ำจาก raw", "import ai/common/hw.py ไม่ได้")
    for rel in ("quality/predictions.jsonl", "quality/baseline_predictions.jsonl", "train/val_predictions.jsonl"):
        p, rows, _ = ctx.jsonl(rel)
        name = rel.split("/")[-1]
        if not p:
            continue
        mism, nolp, warn = [], [], []
        confs, lps = set(), set()
        n_ans = 0
        for i, r in enumerate(rows, 1):
            raw, ans = r.get("raw"), r.get("answer")
            calc = HW.answer_from_raw(raw) if isinstance(raw, dict) else None
            if ans is not None:
                n_ans += 1
                if calc != ans:
                    mism.append(f"บรรทัด {i} id={r.get('id')}: answer={ans} คำนวณซ้ำ={calc}")
                lp = raw.get("logprobs") if isinstance(raw, dict) else None
                if not lp:
                    nolp.append(f"บรรทัด {i} id={r.get('id')}")
                else:
                    lps.add(json.dumps(lp, sort_keys=True))
                if isinstance(ans, dict):
                    confs.add(ans.get("conf_pct"))
            elif calc is not None:
                (mism if r.get("status") == 200 and not r.get("error") else warn).append(
                    f"บรรทัด {i} id={r.get('id')}: answer=null แต่ raw คำนวณได้ {calc} (error={r.get('error')!r})")
        rep.add("FAIL" if mism else "PASS", "K9", f"{name}: answer = answer_from_raw(raw)",
                f"{n_ans} บรรทัดที่มี answer · ไม่ตรง {len(mism)}", mism)
        if warn:
            rep.add("WARN", "K9", f"{name}: บรรทัด error ที่ raw ยังแปลงได้", f"{len(warn)} บรรทัด", warn)
        rep.add("FAIL" if nolp else "PASS", "K9", f"{name}: มี logprobs ทุกบรรทัดที่ไม่ใช่ error",
                f"ไม่มี logprobs {len(nolp)}/{n_ans}", nolp)
        if n_ans >= 2:
            const = len(confs) <= 1 or len(lps) <= 1
            rep.add("FAIL" if const else "PASS", "K9", f"{name}: conf_pct / logprobs ไม่เป็นค่าคงที่",
                    f"conf_pct {len(confs)} ค่า · logprobs {len(lps)} แบบ")
        else:
            rep.add("WARN", "K9", f"{name}: conf_pct / logprobs ไม่เป็นค่าคงที่", f"มีคำตอบเพียง {n_ans} บรรทัด")
    rep.add("SKIP", "K9", "trained ดีกว่า baseline บนชุดลับ", "ต้องใช้เฉลยลับของผู้สอน ตรวจจากเครื่องเราไม่ได้")


# ============================================================================ K7 · request_id 1:1 กับ nginx_access.log
def result_sources(ctx):
    out = []
    for rel in ("quality/predictions.jsonl", "quality/baseline_predictions.jsonl", "serving/loadgen_raw.jsonl"):
        p, rows, _ = ctx.jsonl(rel)
        if p:
            out.append((rel.split("/")[-1], rows, "t_recv" if "predictions" in rel else "t_end"))
    return out


@guard
def check_k7(ctx, rep):
    nl = ctx.access_log()
    srcs = result_sources(ctx)
    if not srcs:
        return ctx.missing(rep, "K7", "request_id พบใน nginx_access.log 1:1", "predictions/baseline/loadgen_raw")
    if nl is None:
        return ctx.missing(rep, "K7", "request_id พบใน nginx_access.log 1:1", "results/serving/nginx_access.log")
    if nl.bad:
        rep.add("WARN", "K7", "nginx_access.log ตามรูปแบบ log_format hw", f"{len(nl.bad)} บรรทัดผิดรูป", nl.bad)
    dup_log = {k for k, v in nl.by_id.items() if len(v) > 1}
    refs = Counter()
    for _, rows, _ in srcs:
        refs.update(r.get("request_id") for r in rows if r.get("request_id"))
    for name, rows, tkey in srcs:
        n = 0
        miss, dup, ups, tim, nohdr = [], [], [], [], []
        for i, r in enumerate(rows, 1):
            rid = r.get("request_id")
            if not rid:
                nohdr.append(f"บรรทัด {i} status={r.get('status')}")
                continue
            n += 1
            if rid not in nl.by_id:
                miss.append(f"บรรทัด {i}: {rid}")
                continue
            if rid in dup_log or refs[rid] > 1:
                dup.append(f"บรรทัด {i}: {rid} (ในล็อก {len(nl.by_id[rid])} · ในไฟล์ผล {refs[rid]})")
            lg = nl.by_id[rid][0]
            if addr_list(r.get("x_upstream")) != addr_list(lg["upstream"]):
                ups.append(f"บรรทัด {i}: x_upstream={r.get('x_upstream')!r} ล็อก={lg['upstream']!r}")
            te = parse_us(r.get(tkey))
            if te is not None and lg["msec"] is not None:
                d = abs(te / 1e6 - lg["msec"])
                if d > 2.0:
                    tim.append(f"บรรทัด {i}: |{tkey} − $msec| = {d:.3f} วินาที")
        title = f"{name}: request_id พบใน nginx_access.log 1:1"
        if not n:
            rep.add("FAIL" if rows else "SKIP", "K7", title, "ไม่มี request_id ให้ตรวจ")
            continue
        rep.add("FAIL" if miss or dup else "PASS", "K7", title,
                f"{n - len(miss)}/{n} พบ · ไม่พบ {len(miss)} · ไม่ 1:1 {len(dup)}", miss + dup)
        rep.add("FAIL" if ups else "PASS", "K7", f"{name}: x_upstream ตรง $upstream_addr", f"ไม่ตรง {len(ups)}/{n}", ups)
        rep.add("FAIL" if tim else "PASS", "K7", f"{name}: |เวลาจบฝั่งผู้เรียก − $msec| ≤ 2.0 วินาที", f"เกิน {len(tim)}/{n}", tim)
        if nohdr:
            st = "FAIL" if name != "loadgen_raw.jsonl" and any("status=200" in x for x in nohdr) else "WARN"
            rep.add(st, "K7", f"{name}: บรรทัดที่ไม่มี request_id", f"{len(nohdr)} บรรทัด (ยอมได้เฉพาะคำขอที่ไม่ได้ header กลับ)", nohdr)
    used = set(refs)
    unref = [r for r in nl.lines if r["request_id"] not in used]
    if unref:
        rep.add("WARN", "K7", "บรรทัดใน nginx_access.log ที่ไม่อยู่ในไฟล์ผล",
                f"{len(unref)}/{len(nl.lines)} บรรทัด (เช่น E2E ผ่านเว็บ · smoke test)", [f"บรรทัด {r['line']} {r['uri']} {r['status']}" for r in unref])


# ============================================================================ K8 · upstream 127.0.0.1 + สัดส่วน GPU
def _share(groups):
    c = Counter(groups)
    tot = sum(c.values())
    if not tot:
        return False, "ไม่มีคำขอ"
    s0, s1 = c.get(0, 0) / tot * 100, c.get(1, 0) / tot * 100
    return (s0 >= 20 and s1 >= 20), f"GPU0 {c.get(0, 0)} ({s0:.1f}%) · GPU1 {c.get(1, 0)} ({s1:.1f}%) จาก {tot}"


@guard
def check_k8(ctx, rep):
    nl = ctx.access_log()
    if nl is None:
        return ctx.missing(rep, "K8", "$upstream_addr เป็น 127.0.0.1:8001/8002", "results/serving/nginx_access.log")
    badaddr, dash = [], []
    for r in nl.lines:
        al = addr_list(r["upstream"])
        if not al:
            dash.append(f"บรรทัด {r['line']} status={r['status']} {r['uri']}")
        for a in al:
            if a not in PORT_GROUP:
                badaddr.append(f"บรรทัด {r['line']}: {a}")
    rep.add("FAIL" if badaddr else "PASS", "K8", "$upstream_addr ทุกบรรทัดเป็น 127.0.0.1:8001 หรือ :8002",
            f"{len(nl.lines)} บรรทัด · ผิด {len(badaddr)}", badaddr)
    if dash:
        rep.add("WARN", "K8", "บรรทัดที่ไม่มี upstream ('-')", f"{len(dash)} บรรทัด (เช่น 401 ที่ NGINX ตอบเอง)", dash)

    def final_group(rec):
        rid = rec.get("request_id")
        src = nl.by_id[rid][0]["upstream"] if rid in nl.by_id else rec.get("x_upstream")
        al = addr_list(src)
        return PORT_GROUP.get(al[-1]) if al else None

    for rel, label in (("quality/predictions.jsonl", "eval · predictions.jsonl"),
                       ("quality/baseline_predictions.jsonl", "eval · baseline_predictions.jsonl")):
        p, rows, _ = ctx.jsonl(rel)
        if not p:
            ctx.missing(rep, "K8", f"{label}: แต่ละกลุ่ม GPU ≥ 20%", f"results/{rel}")
            continue
        ok, d = _share([g for g in (final_group(r) for r in rows) if g is not None])
        rep.add("PASS" if ok else "FAIL", "K8", f"{label}: แต่ละกลุ่ม GPU ≥ 20%", d)
    p, rows, _ = ctx.jsonl("serving/loadgen_raw.jsonl")
    if not p:
        ctx.missing(rep, "K8", "แบบที่ 3 (c3): แต่ละกลุ่ม GPU ≥ 20%", "results/serving/loadgen_raw.jsonl")
    else:
        c3 = [r for r in rows if r.get("config") == "c3"]
        if not c3:
            rep.add("FAIL", "K8", "แบบที่ 3 (c3): แต่ละกลุ่ม GPU ≥ 20%", "ไม่มีแถว config=c3")
        else:
            ok, d = _share([g for g in (final_group(r) for r in c3) if g is not None])
            rep.add("PASS" if ok else "FAIL", "K8", "แบบที่ 3 (c3): แต่ละกลุ่ม GPU ≥ 20%", d)


# ============================================================================ K10 · summary.json (คำนวณอิสระ)
def _is_err(r):
    if not is_int(r.get("status")) or r.get("status") != 200:
        return True
    if r.get("error") not in (None, "") or r.get("stream_broken"):
        return True
    ct = r.get("completion_tokens")
    if not is_int(ct) or ct < 2:
        return True
    ts, tf, te = parse_us(r.get("t_start")), parse_us(r.get("t_first")), parse_us(r.get("t_end"))
    if ts is None or tf is None or te is None:
        return True
    return te - ts > TIMEOUT_US


def _pct(xs, q):
    xs = sorted(xs)
    if not xs:
        return None
    k = math.ceil(round(q * len(xs), 9)) - 1
    return xs[min(max(k, 0), len(xs) - 1)]


def recompute_level(rows):
    ls = parse_us(rows[0].get("level_start")) if rows else None
    counted = []
    for r in rows:
        lsr, ts = parse_us(r.get("level_start")), parse_us(r.get("t_start"))
        base = lsr if lsr is not None else ls
        if base is None or ts is None:
            continue
        if base + WARMUP_US <= ts < base + WARMUP_US + MEASURE_US:
            counted.append(r)
    ok = [r for r in counted if not _is_err(r)]
    ttft = [(parse_us(r["t_first"]) - parse_us(r["t_start"])) / 1000.0 for r in ok]
    spd = [(r["completion_tokens"] - 1) / max((parse_us(r["t_end"]) - parse_us(r["t_first"])) / 1e6, 0.001) for r in ok]
    n, e = len(counted), len(counted) - len(ok)
    er = 100.0 * e / n if n else 100.0
    p95, p5 = _pct(ttft, 0.95), _pct(spd, 0.05)
    passed = bool(n) and p95 is not None and p5 is not None and p95 <= SLO_TTFT_P95_MS and p5 >= SLO_SPEED_P5_TPS and er < 1
    return {"requests": n, "errors": e, "error_rate_pct": er, "throughput_rps": len(ok) / 60.0,
            "tokens_per_s": sum(r["completion_tokens"] for r in ok) / 60.0,
            "ttft_p95_ms": p95, "speed_p5_tps": p5, "pass": passed}


def recompute_config(rows, cfg):
    groups = defaultdict(list)
    for r in rows:
        if r.get("config") == cfg:
            try:
                groups[(int(r["n"]), int(r.get("run") or 1))].append(r)
            except (KeyError, TypeError, ValueError):
                groups[("?", 0)].append(r)
    levels = {}
    for k in sorted(groups, key=lambda x: (str(type(x[0])), x)):
        if k[0] == "?":
            continue
        levels[k] = recompute_level(groups[k])
    cap = max((n for (n, run), v in levels.items() if run == 1 and v["pass"]), default=0)
    return cap, levels, len(groups.get(("?", 0), []))


def recompute_failover(rows, tl):
    fr = [r for r in rows if r.get("config") == "failover"]
    runs = sorted({int(r.get("run") or 1) for r in fr})
    if runs:
        fr = [r for r in fr if int(r.get("run") or 1) == runs[0]]
    tl = tl or {}
    t0 = parse_us(tl.get("t0_utc"))
    if t0 is None and fr:
        st = [parse_us(r.get("level_start")) for r in fr if parse_us(r.get("level_start")) is not None]
        t0 = min(st) if st else None
    stop = parse_us(tl.get("stop_utc"))
    if stop is None and t0 is not None:
        stop = t0 + 30_000_000
    err = {"0_30": 0, "30_40": 0, "40_90": 0}
    brk = dict(err)
    for r in fr:
        ts = parse_us(r.get("t_start"))
        if ts is None or t0 is None:
            continue
        rel = (ts - t0) / 1e6
        if rel < 0 or rel >= 90:
            continue
        if rel < 30:
            te = parse_us(r.get("t_end"))
            key = "30_40" if (te is None or (stop is not None and te > stop)) else "0_30"
        elif rel < 40:
            key = "30_40"
        else:
            key = "40_90"
        e = _is_err(r)
        err[key] += e
        sb = r.get("stream_broken")
        if sb is None:
            sb = r.get("t_first") not in (None, "") and r.get("status") == 200 and e
        brk[key] += bool(sb)
    return fr, t0, stop, err, brk


@guard
def check_k10(ctx, rep):
    p, rows, bad = ctx.jsonl("serving/loadgen_raw.jsonl")
    sp = ctx.res("serving/summary.json")
    if not p:
        return ctx.missing(rep, "K10", "summary.json ตรงกับคำนวณซ้ำจาก loadgen_raw.jsonl", "results/serving/loadgen_raw.jsonl")
    if bad:
        rep.add("FAIL", "K10", "loadgen_raw.jsonl อ่านได้ทุกบรรทัด", f"{len(bad)} บรรทัดเสีย", bad)
    lerr = []
    for i, r in enumerate(rows, 1):
        miss = [k for k in ("tag", "request_id", "x_upstream", "status", "error", "config", "n", "run", "user", "item_id",
                            "level_start", "t_start", "t_first", "t_end", "completion_tokens", "stream_broken") if k not in r]
        if miss or r.get("config") not in ("c1", "c2", "c3", "failover"):
            lerr.append(f"บรรทัด {i}: ขาด {miss} config={r.get('config')!r}")
    rep.add("FAIL" if lerr else "PASS", "K10", "loadgen_raw.jsonl ตรง schema", f"{len(rows)} บรรทัด · ผิด {len(lerr)}", lerr)
    summ = read_json(sp) if sp else None
    if summ is None:
        ctx.missing(rep, "K10", "summary.json ตรงกับคำนวณซ้ำ", "results/serving/summary.json")
    calc_caps = {}
    for cfg in ("c1", "c2", "c3"):
        cap, levels, nbad = recompute_config(rows, cfg)
        calc_caps[cfg] = cap
        if nbad:
            rep.add("FAIL", "K10", f"{cfg}: n/run อ่านได้", f"{nbad} แถว n/run ผิดรูป")
        if not levels:
            rep.add("FAIL", "K10", f"{cfg}: มีข้อมูลใน loadgen_raw.jsonl (C3a)", "ไม่มีแถว config นี้")
            continue
        ns = [n for (n, run) in levels if run == 1]
        _check_stop_rule(rep, cfg, ns, {n: levels[(n, 1)]["pass"] for n in ns})
        if summ is None:
            continue
        s = summ.get(cfg) if isinstance(summ, dict) else None
        if not isinstance(s, dict):
            rep.add("FAIL", "K10", f"{cfg}: มีใน summary.json", "ไม่มี key")
            continue
        rep.add("PASS" if s.get("capacity") == cap else "FAIL", "K10", f"{cfg}: capacity เท่ากันพอดี",
                f"summary={s.get('capacity')} คำนวณซ้ำ={cap}")
        slv = {}
        for lv in s.get("levels") or []:
            if isinstance(lv, dict):
                slv[(lv.get("n"), lv.get("run") or 1)] = lv
        diffs = []
        for k, c in levels.items():
            lv = slv.get(k)
            if lv is None:
                diffs.append(f"n={k[0]} run={k[1]}: ไม่มีใน summary")
                continue
            for f in ("requests",):
                if lv.get(f) != c[f]:
                    diffs.append(f"n={k[0]} run={k[1]} {f}: {lv.get(f)} ≠ {c[f]}")
            rep_err = lv.get("errors")
            if rep_err is None and isinstance(lv.get("error_rate_pct"), (int, float)) and is_int(lv.get("requests")):
                rep_err = round(lv["error_rate_pct"] * lv["requests"] / 100.0)
            if rep_err != c["errors"]:
                diffs.append(f"n={k[0]} run={k[1]} errors: {rep_err} ≠ {c['errors']}")
            for f in ("error_rate_pct", "throughput_rps", "tokens_per_s", "ttft_p95_ms", "speed_p5_tps"):
                if not close_enough(lv.get(f), c[f]):
                    diffs.append(f"n={k[0]} run={k[1]} {f}: {lv.get(f)} vs {c[f] if c[f] is None else round(c[f], 4)}")
            if lv.get("pass") is not c["pass"]:
                diffs.append(f"n={k[0]} run={k[1]} pass: {lv.get('pass')} ≠ {c['pass']}")
        for k in slv:
            if k not in levels:
                diffs.append(f"n={k[0]} run={k[1]}: อยู่ใน summary แต่ไม่มีใน loadgen_raw")
        rep.add("FAIL" if diffs else "PASS", "K10", f"{cfg}: ทุกค่าของทุกขั้น ≤ 1% (requests/errors/pass เท่ากันพอดี)",
                f"{len(levels)} ขั้น · ต่าง {len(diffs)} ค่า", diffs)
    # failover
    tlp = ctx.res("serving/failover_timeline.json")
    tl = read_json(tlp) if tlp else None
    fr, t0, stop, err, brk = recompute_failover(rows, tl)
    if not fr:
        ctx.missing(rep, "K10", "failover: errors 3 ช่วงเท่ากันพอดี", "แถว config=failover ใน loadgen_raw.jsonl")
    else:
        nf = max(1, math.floor(calc_caps.get("c3", 0) * 0.5))
        n_users = (tl or {}).get("n_users", fr[0].get("n"))
        rep.add("PASS" if n_users == nf and fr[0].get("n") == nf else "FAIL", "K10", "failover: N_f = max(1, ⌊ความจุ c3 × 0.5⌋)",
                f"n_users={n_users} · n ใน raw={fr[0].get('n')} · คาด {nf} (c3 capacity {calc_caps.get('c3')})")
        rep.add("PASS" if err["40_90"] == 0 else "FAIL", "K10", "failover: error ช่วง [40, 90) = 0 (C4c)",
                f"errors 0_30={err['0_30']} 30_40={err['30_40']} 40_90={err['40_90']}")
        if summ is not None:
            sf = summ.get("failover") if isinstance(summ, dict) else None
            if not isinstance(sf, dict):
                rep.add("FAIL", "K10", "failover: มีใน summary.json", "ไม่มี key failover")
            else:
                d = [f"errors_{b}: {sf.get('errors_' + b)} ≠ {err[b]}" for b in err if sf.get("errors_" + b) != err[b]]
                d += [f"stream_broken_{b}: {sf.get('stream_broken_' + b)} ≠ {brk[b]}" for b in brk
                      if sf.get("stream_broken_" + b) != brk[b]]
                if sf.get("n_users") != n_users:
                    d.append(f"n_users: {sf.get('n_users')} ≠ {n_users}")
                if sf.get("pass") is not (err["40_90"] == 0):
                    d.append(f"pass: {sf.get('pass')} ≠ {err['40_90'] == 0}")
                rep.add("FAIL" if d else "PASS", "K10", "failover: errors/stream_broken 3 ช่วงเท่ากันพอดี (C4b)",
                        f"0_30={err['0_30']}/{brk['0_30']} 30_40={err['30_40']}/{brk['30_40']} 40_90={err['40_90']}/{brk['40_90']}", d)
    # เทียบไขว้กับ ai/loadgen/summarize.py
    if SUMM is None:
        rep.add("SKIP", "K10", "เทียบไขว้กับ ai/loadgen/summarize.py", "import ไม่ได้")
    else:
        try:
            other = SUMM.summarize(rows, tl)
        except Exception as e:  # noqa: BLE001
            rep.add("WARN", "K10", "เทียบไขว้กับ ai/loadgen/summarize.py", f"summarize() ล้ม: {e}")
            return
        d = []
        for cfg in ("c1", "c2", "c3"):
            cap, levels, _ = recompute_config(rows, cfg)
            o = other.get(cfg) or {}
            if o.get("capacity") != cap:
                d.append(f"{cfg} capacity {o.get('capacity')} ≠ {cap}")
            for lv in o.get("levels") or []:
                c = levels.get((lv.get("n"), lv.get("run")))
                if c is None:
                    d.append(f"{cfg} n={lv.get('n')} ไม่มีในการคำนวณอิสระ")
                    continue
                for f in ("requests", "errors", "pass"):
                    if lv.get(f) != c[f]:
                        d.append(f"{cfg} n={lv.get('n')} {f}: {lv.get(f)} ≠ {c[f]}")
                for f in ("throughput_rps", "tokens_per_s", "ttft_p95_ms", "speed_p5_tps", "error_rate_pct"):
                    if not close_enough(lv.get(f), c[f], 0.001):
                        d.append(f"{cfg} n={lv.get('n')} {f}: {lv.get(f)} vs {c[f]}")
        rep.add("WARN" if d else "PASS", "K10", "การคำนวณอิสระตรงกับ ai/loadgen/summarize.py",
                f"ต่าง {len(d)} ค่า" + (" (นิยามใน summarize.py ต่างจาก spec?)" if d else ""), d)


def _check_stop_rule(rep, cfg, ns, passed):
    """C3a: รันขั้นตามลำดับจากขั้นแรก ไม่ข้าม หยุดเมื่อไม่ผ่าน 2 ขั้นติดกันหรือครบทุกขั้น."""
    ns = sorted(ns)
    prefix = LEVELS_B[:len(ns)]
    probs = []
    if ns != prefix:
        probs.append(f"ขั้นที่รัน {ns} ไม่ใช่ลำดับ {prefix}")
    else:
        fails = 0
        for i, n in enumerate(ns):
            fails = fails + 1 if not passed[n] else 0
            if fails >= 2 and i < len(ns) - 1:
                probs.append(f"รันต่อหลังไม่ผ่าน 2 ขั้นติดกันที่ n={n}")
                break
        if ns and len(ns) < len(LEVELS_B) and not (len(ns) >= 2 and not passed[ns[-1]] and not passed[ns[-2]]):
            probs.append(f"หยุดที่ n={ns[-1]} ก่อนกติกาหยุด (ยังไม่ครบทุกขั้นและไม่ได้ไม่ผ่าน 2 ขั้นติดกัน)")
    rep.add("FAIL" if probs else "PASS", "K10", f"{cfg}: รันขั้นตามลำดับจนถึงกติกาหยุด (C3a)",
            f"ขั้น {ns} · ผ่าน {[n for n in ns if passed[n]]}", probs)


# ============================================================================ K11 · failover สอดคล้อง
@guard
def check_k11(ctx, rep):
    tlp = ctx.res("serving/failover_timeline.json")
    if not tlp:
        return ctx.missing(rep, "K11", "failover_timeline / nginx_error.log / heartbeat สอดคล้อง", "results/serving/failover_timeline.json")
    tl = read_json(tlp)
    t0, stop, rst = parse_us(tl.get("t0_utc")), parse_us(tl.get("stop_utc")), parse_us(tl.get("restart_utc"))
    if t0 is None or stop is None:
        return rep.add("FAIL", "K11", "failover_timeline.json มี t0_utc / stop_utc", f"t0={tl.get('t0_utc')!r} stop={tl.get('stop_utc')!r}")
    d = (stop - t0) / 1e6
    rep.add("PASS" if abs(d - 30) <= 2 else "FAIL", "K11", "หยุด upstream ที่วินาทีที่ 30 ±2", f"stop − t0 = {d:.2f} วินาที")
    if rst is not None:
        r = (rst - t0) / 1e6
        rep.add("PASS" if r >= 90 else "FAIL", "K11", "ไม่เปิดกลับก่อนครบ 90 วินาที", f"restart − t0 = {r:.2f} วินาที")
    su = tl.get("stopped_upstreams") or []
    rep.add("PASS" if su and all(a == "127.0.0.1:8002" for a in su) else "FAIL", "K11", "stopped_upstreams = กลุ่ม GPU1 (8002)", f"{su}")
    ep = ctx.res("serving/nginx_error.log")
    if not ep:
        ctx.missing(rep, "K11", "nginx_error.log มีเหตุการณ์ upstream 8002 ภายใน 10 วินาทีหลังหยุด", "results/serving/nginx_error.log")
    else:
        hits = []
        with open_text(ep) as f:
            for line in f:
                m = re.match(r"^(\d{4})/(\d\d)/(\d\d) (\d\d:\d\d:\d\d) \[(\w+)\]", line)
                if not m or "127.0.0.1:8002" not in line:
                    continue
                t = parse_us(f"{m.group(1)}-{m.group(2)}-{m.group(3)}T{m.group(4)}Z")
                if t is not None and stop - 1_000_000 <= t <= stop + 11_000_000:
                    hits.append(line.strip()[:160])
        rep.add("PASS" if hits else "FAIL", "K11", "nginx_error.log มีเหตุการณ์ upstream 8002 ภายใน 10 วินาทีหลังหยุด (±1 วินาที, เวลา UTC)",
                f"พบ {len(hits)} บรรทัด", hits[:2])
    hb = ctx.hb()
    if hb is None:
        return ctx.missing(rep, "K11", "heartbeat: หน่วยความจำ GPU1 ลดลงภายใน 15 วินาที", "heartbeat.jsonl")

    def mem1(r):
        for g in r.get("gpus") or []:
            if isinstance(g, dict) and g.get("index") == 1 and isinstance(g.get("mem_used_mb"), (int, float)):
                return float(g["mem_used_mb"])
        return None
    before = [(t, mem1(r)) for t, r in zip(hb.ts, hb.recs) if t is not None and t <= stop and mem1(r) is not None]
    after = [(t, mem1(r)) for t, r in zip(hb.ts, hb.recs) if t is not None and stop < t <= stop + 15_000_000 and mem1(r) is not None]
    if not before or not after:
        return rep.add("FAIL", "K11", "heartbeat: หน่วยความจำ GPU1 ลดลงภายใน 15 วินาที", f"บรรทัดก่อนหยุด {len(before)} · หลังหยุด≤15 วินาที {len(after)}")
    drop = before[-1][1] - min(m for _, m in after)
    st = "PASS" if drop >= 500 else ("WARN" if drop > 0 else "FAIL")
    rep.add(st, "K11", "heartbeat: หน่วยความจำ GPU1 ลดลงภายใน 15 วินาที", f"{before[-1][1]:.0f} → {min(m for _, m in after):.0f} MB (ลด {drop:.0f})")


# ============================================================================ K15 · timelapse
@guard
def check_k15(ctx, rep):
    fd = ctx.live / "timelapse" / "frames" if ctx.live else None
    hb = ctx.hb()
    frames = sorted(fd.glob("*.jpg")) if fd and fd.is_dir() else []
    if not frames:
        return ctx.missing(rep, "K15", "timelapse: sha256 ของทุกภาพอยู่ใน heartbeat", "evidence/live/timelapse/frames/*.jpg")
    if hb is None:
        return ctx.missing(rep, "K15", "timelapse: sha256 ของทุกภาพอยู่ใน heartbeat", "heartbeat.jsonl")
    cap_t = {}
    for lp in ctx.a.capture_log or []:
        p = Path(lp).expanduser()
        if p.is_file():
            for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
                m = re.match(r"^(\S+)\s+captured\s+(\S+\.jpg)\b", line)
                if m and parse_us(m.group(1)) is not None:
                    cap_t[m.group(2)] = parse_us(m.group(1))
    byphase = defaultdict(list)
    badname = []
    for p in frames:
        m = re.match(r"^(train|eval)_(\d{4,})\.jpg$", p.name)
        if not m:
            badname.append(p.name)
            continue
        byphase[m.group(1)].append((int(m.group(2)), p))
    if badname:
        rep.add("WARN", "K15", "ชื่อภาพ train_NNNN.jpg / eval_NNNN.jpg", f"{len(badname)} ไฟล์ชื่อผิดรูป", badname)
    for ph in ("train", "eval"):
        fs = sorted(byphase.get(ph, []))
        if not fs:
            ctx.missing(rep, "K15", f"timelapse ช่วง {ph}", f"frames/{ph}_*.jpg")
            continue
        notin, order_bad, late = [], [], []
        first_idx = []
        w = hb.window(ph)
        for num, p in fs:
            sha = sha256_file(p)
            i = hb.sha_first.get(sha)
            if i is None:
                notin.append(p.name)
                continue
            first_idx.append((num, i, p.name))
            if w is not None and hb.ts[i] is not None:
                end = w[2] if w[2] is not None else w[1]
                if not (w[0] <= hb.ts[i] <= end + 120_000_000):
                    late.append(f"{p.name}: ปรากฏใน heartbeat บรรทัด {i + 1} ({fmt_us(hb.ts[i])}, phase={hb.phase[i]}) นอกช่วง {ph}")
        for (n1, i1, a), (n2, i2, b) in zip(first_idx, first_idx[1:]):
            if i2 < i1:
                order_bad.append(f"{b} ปรากฏก่อน {a}")
        rep.add("FAIL" if notin else "PASS", "K15", f"timelapse {ph}: sha256 ของทุกภาพอยู่ใน heartbeat",
                f"{len(fs) - len(notin)}/{len(fs)} ภาพ", notin)
        if w is None:
            rep.add("FAIL", "K15", f"timelapse {ph}: อยู่ในช่วง {ph}", f"heartbeat ไม่มี phase={ph}")
        else:
            rep.add("FAIL" if late or order_bad else "PASS", "K15", f"timelapse {ph}: ภาพเข้า heartbeat เรียงลำดับและอยู่ในช่วง {ph}",
                    f"ช่วง {fmt_us(w[0])} → {fmt_us(w[1])} · ผิดช่วง {len(late)} · สลับลำดับ {len(order_bad)}", late + order_bad)
            nums = [n for n, _ in fs]
            gaps = [f"ขาด {ph}_{n:04d}.jpg" for n in range(nums[0], nums[-1]) if n not in set(nums)]
            if nums[0] != 1 or gaps:
                rep.add("WARN", "K15", f"timelapse {ph}: เลขภาพต่อเนื่องจาก 0001", f"เริ่ม {nums[0]} · ขาด {len(gaps)}", gaps)
            dur_s = (w[1] - w[0]) / 1e6
            if dur_s > 60:
                exp = dur_s / 20
                ratio = len(fs) / exp
                rep.add("PASS" if 0.8 <= ratio <= 1.15 else "WARN", "K15", f"timelapse {ph}: จำนวนภาพ ≈ ระยะเวลาช่วง ÷ 20 วินาที",
                        f"{len(fs)} ภาพ · คาด ≈ {exp:.0f} ({fmt_dur(w[1] - w[0])})")
            if ph == "train" and len(fs) > 181:
                rep.add("WARN", "K15", "timelapse train ≤ 180 ภาพ", f"{len(fs)} ภาพ")
        known = [(n, cap_t[p.name], p.name) for n, p in fs if p.name in cap_t]
        if not known:
            rep.add("SKIP", "K15", f"timelapse {ph}: ห่างกัน 20±5 วินาที",
                    "ไม่มีเวลาจับภาพ (ใส่ --capture-log ของ dashboard/capture.py) · เวลาในภาพต้องดูด้วยตา")
            continue
        sp = [f"{b}: {((t2 - t1) / 1e6):.1f} วินาที" for (n1, t1, a), (n2, t2, b) in zip(known, known[1:])
              if n2 == n1 + 1 and not (15 <= (t2 - t1) / 1e6 <= 25)]
        arr = []
        for n, t, name in known:
            sha_i = next((i for num, i, nm in first_idx if nm == name), None)
            if sha_i is not None and hb.ts[sha_i] is not None:
                dly = (hb.ts[sha_i] - t) / 1e6
                if dly < -2 or dly > 120:
                    arr.append(f"{name}: เข้า heartbeat หลังจับ {dly:.0f} วินาที")
        rep.add("FAIL" if sp else "PASS", "K15", f"timelapse {ph}: ห่างกัน 20±5 วินาที (จาก capture log)",
                f"{len(known)}/{len(fs)} ภาพมีเวลา · ผิด {len(sp)}", sp)
        rep.add("FAIL" if arr else "PASS", "K15", f"timelapse {ph}: ภาพเข้า heartbeat ภายในรอบ (≤ 60 วินาที + รอบ heartbeat)",
                f"ผิด {len(arr)}", arr)
    for name in ("train.mp4", "eval.mp4"):
        p = ctx.livef("timelapse/" + name)
        if not p:
            ctx.missing(rep, "K15", f"timelapse/{name}", f"evidence/live/timelapse/{name}")
            continue
        i = hb.sha_first.get(sha256_file(p))
        if i is None:
            rep.add("FAIL", "K15", f"timelapse/{name} อยู่ใน heartbeat", "sha256 ไม่เคยปรากฏ (ต้องสร้างบนเครื่องเช่า)")
        else:
            pre = hb.first_teardown is None or i < hb.first_teardown
            rep.add("PASS" if pre else "WARN", "K15", f"timelapse/{name} อยู่ใน heartbeat ก่อน teardown",
                    f"บรรทัด {i + 1} phase={hb.phase[i]}")


# ============================================================================ เพดานขนาดไฟล์
def jpeg_size(p):
    with open(p, "rb") as f:
        d = f.read(min(p.stat().st_size, 512 * 1024))
    if d[:2] != b"\xff\xd8":
        return None
    i = 2
    while i + 9 < len(d):
        if d[i] != 0xFF:
            i += 1
            continue
        mk = d[i + 1]
        if mk in (0xD8, 0x01) or 0xD0 <= mk <= 0xD7:
            i += 2
            continue
        ln = struct.unpack(">H", d[i + 2:i + 4])[0]
        if mk in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
            h, w = struct.unpack(">HH", d[i + 5:i + 9])
            return w, h
        i += 2 + ln
    return None


def mp4_info(p):
    """(duration วินาที, width, height) จาก mvhd/tkhd · อ่านไม่ได้ → None ในช่องนั้น."""
    dur, wh = None, None
    with open(p, "rb") as f:
        data = f.read()

    def walk(buf, start, end):
        nonlocal dur, wh
        i = start
        while i + 8 <= end:
            size, typ = struct.unpack(">I4s", buf[i:i + 8])
            hdr = 8
            if size == 1:
                size = struct.unpack(">Q", buf[i + 8:i + 16])[0]
                hdr = 16
            elif size == 0:
                size = end - i
            if size < hdr or i + size > end:
                return
            body = i + hdr
            if typ in (b"moov", b"trak"):
                walk(buf, body, i + size)
            elif typ == b"mvhd" and dur is None:
                v = buf[body]
                if v == 1:
                    ts, du = struct.unpack(">IQ", buf[body + 20:body + 32])
                else:
                    ts, du = struct.unpack(">II", buf[body + 12:body + 20])
                dur = du / ts if ts else None
            elif typ == b"tkhd":
                v = buf[body]
                off = body + (88 if v == 1 else 76)   # tkhd: width/height (16.16) หลัง matrix
                if off + 8 <= i + size:
                    w, h = struct.unpack(">II", buf[off:off + 8])
                    if w and h and wh is None:
                        wh = (w >> 16, h >> 16)
            i += size
    walk(data, 0, len(data))
    return dur, (wh or (None, None))[0], (wh or (None, None))[1]


def gif_info(p):
    """(duration วินาที, width) · delay หน่วย 1/100 วินาที · ผิดรูป → (None, None)."""
    d = p.read_bytes()
    if d[:6] not in (b"GIF87a", b"GIF89a") or len(d) < 13:
        return None, None
    w = struct.unpack("<H", d[6:8])[0]
    packed = d[10]
    i = 13 + (3 * (2 ** ((packed & 7) + 1)) if packed & 0x80 else 0)
    total, frames = 0, 0
    try:
        while i < len(d):
            b = d[i]
            if b == 0x3B:
                break
            if b == 0x21:
                label = d[i + 1]
                if label == 0xF9:
                    total += struct.unpack("<H", d[i + 4:i + 6])[0]
                i += 2
                while d[i]:
                    i += d[i] + 1
                i += 1
            elif b == 0x2C:
                frames += 1
                pk = d[i + 9]
                i += 10 + (3 * (2 ** ((pk & 7) + 1)) if pk & 0x80 else 0)
                i += 1
                while d[i]:
                    i += d[i] + 1
                i += 1
            else:
                return None, w
    except IndexError:
        return None, w
    return total / 100.0, w


@guard
def check_sizes(ctx, rep):
    any_ = False
    if ctx.live:
        fd = ctx.live / "timelapse" / "frames"
        frames = sorted(fd.glob("*.jpg")) if fd.is_dir() else []
        if frames:
            any_ = True
            big = [f"{p.name}: {p.stat().st_size / KB:.1f} KB" for p in frames if p.stat().st_size > 150 * KB]
            tot = sum(p.stat().st_size for p in frames)
            rep.add("FAIL" if big or tot > 30 * MB else "PASS", "SIZE", "ภาพ timelapse ≤ 150 KB ต่อภาพ · รวม ≤ 30 MB",
                    f"{len(frames)} ภาพ รวม {tot / MB:.2f} MB · เกิน {len(big)}", big)
            wbad = [f"{p.name}: {jpeg_size(p)}" for p in frames if (jpeg_size(p) or (None,))[0] != 1280]
            if wbad:
                rep.add("WARN", "SIZE", "ภาพ timelapse กว้าง 1280 px", f"{len(wbad)} ภาพไม่ใช่", wbad)
        tot_mp4 = 0
        for name, lim_s in (("timelapse/train.mp4", 180), ("timelapse/eval.mp4", 180), ("vast_backcheck.mp4", 60)):
            p = ctx.livef(name)
            if not p:
                continue
            any_ = True
            sz = p.stat().st_size
            if name.startswith("timelapse"):
                tot_mp4 += sz
            dur, w, h = mp4_info(p)
            probs = []
            if sz > 10 * MB:
                probs.append(f"{sz / MB:.2f} MB > 10 MB")
            if dur is None:
                probs.append("อ่านความยาวไม่ได้")
            elif dur > lim_s + 0.5:
                probs.append(f"ยาว {dur:.1f} วินาที > {lim_s}")
            rep.add("FAIL" if probs else "PASS", "SIZE", f"{name} ≤ 10 MB · ยาว ≤ {lim_s} วินาที",
                    f"{sz / MB:.2f} MB · {dur if dur is None else round(dur, 1)} วินาที · {w}×{h}", probs)
            if (w, h) != (1280, 720):
                rep.add("WARN", "SIZE", f"{name} ขนาด 1280×720", f"{w}×{h}")
        if tot_mp4:
            rep.add("PASS" if tot_mp4 <= 20 * MB else "FAIL", "SIZE", "train.mp4 + eval.mp4 รวม ≤ 20 MB", f"{tot_mp4 / MB:.2f} MB")
    gifs = []
    if ctx.repo:
        for d in (ctx.repo / "hw" / "evidence" / "gif", ctx.repo / "evidence" / "gif"):
            if d.is_dir():
                gifs = sorted(d.glob("*.gif"))
                break
    if gifs:
        any_ = True
        bad, wbad = [], []
        for p in gifs:
            dur, w = gif_info(p)
            sz = p.stat().st_size
            if sz > 3 * MB or dur is None or dur > 20.05:
                bad.append(f"{p.name}: {sz / MB:.2f} MB · {dur if dur is None else round(dur, 1)} วินาที")
            if w != 960:
                wbad.append(f"{p.name}: กว้าง {w}")
        tot = sum(p.stat().st_size for p in gifs)
        rep.add("FAIL" if bad or tot > 90 * MB else "PASS", "SIZE", "GIF ≤ 3 MB · ≤ 20 วินาที · รวม ≤ 90 MB",
                f"{len(gifs)} ไฟล์ รวม {tot / MB:.2f} MB · เกิน {len(bad)}", bad)
        if wbad:
            rep.add("WARN", "SIZE", "GIF กว้าง 960 px", f"{len(wbad)} ไฟล์", wbad)
    roots = []
    if ctx.evidence_root and (ctx.evidence_root / "evidence").is_dir():
        roots.append(ctx.evidence_root / "evidence")
    elif ctx.live:
        roots.append(ctx.live)
    if ctx.repo and (ctx.repo / "hw" / "evidence").is_dir():
        roots.append(ctx.repo / "hw" / "evidence")
    allf = [p for r in roots for p in r.rglob("*") if p.is_file() and ".git" not in p.parts]
    if allf:
        any_ = True
        big = [f"{p}: {p.stat().st_size / MB:.1f} MB" for p in allf if p.stat().st_size > 25 * MB]
        tot = sum(p.stat().st_size for p in allf)
        rep.add("FAIL" if big or tot > 200 * MB else "PASS", "SIZE", "evidence/ ทั้ง 2 branch: ไม่มีไฟล์ > 25 MB · รวม ≤ 200 MB",
                f"{len(allf)} ไฟล์ รวม {tot / MB:.1f} MB", big)
    rfiles = [p for p in ctx.results.rglob("*") if p.is_file()] if ctx.results and ctx.results.is_dir() else []
    if rfiles:
        big = []
        for p in rfiles:
            if "weights" in p.relative_to(ctx.results).parts:
                continue
            sz = p.stat().st_size
            if sz > 50 * MB and p.suffix != ".gz":
                big.append(f"{p.relative_to(ctx.results)}: {sz / MB:.1f} MB (> 50 MB ต้องบีบอัด .gz)")
            elif sz > 100 * MB:
                big.append(f"{p.relative_to(ctx.results)}: {sz / MB:.1f} MB (GitHub ไม่รับ > 100 MB)")
        any_ = True
        rep.add("FAIL" if big else "PASS", "SIZE", "ไฟล์ใน results/ > 50 MB บีบอัด .gz แล้ว", f"เกิน {len(big)}", big)
    if not any_:
        rep.add("SKIP", "SIZE", "เพดานขนาดไฟล์", "ยังไม่มีไฟล์ภาพ/วิดีโอ/GIF/evidence ให้ตรวจ")


# ============================================================================ JSON ของเครื่อง
def _find_keys(obj, path=""):
    out = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            p = f"{path}.{k}" if path else str(k)
            if str(k).lower() in SECRET_JSON_KEYS:
                out.append((p, v))
            out += _find_keys(v, p)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            out += _find_keys(v, f"{path}[{i}]")
    return out


@guard
def check_machine_json(ctx, rep):
    if not ctx.live:
        return ctx.missing(rep, "SEC", "JSON ของเครื่องไม่มี extra_env/jupyter_token/onstart/ssh_key", "--evidence")
    files = [p for p in sorted(ctx.live.rglob("*.json")) if p.is_file()]
    for need in ("vast_instance_start.json", "vast_instance_end.json"):
        if not (ctx.live / need).is_file():
            ctx.missing(rep, "SEC", f"{need} ไม่มีค่าลับ", f"evidence/live/{need}")
    for p in files:
        try:
            o = read_json(p)
        except ValueError as e:
            rep.add("FAIL", "SEC", f"{p.name} อ่านได้", str(e))
            continue
        hits = _find_keys(o)
        filled = [f"{k} = {mask(json.dumps(v))}" for k, v in hits if v not in (None, "", [], {})]
        empty = [k for k, v in hits if v in (None, "", [], {})]
        if filled:
            rep.add("FAIL", "SEC", f"{p.name} ไม่มี extra_env/jupyter_token/onstart/ssh_key", f"{len(filled)} key ยังมีค่า", filled)
        elif empty:
            rep.add("WARN", "SEC", f"{p.name} ไม่มี extra_env/jupyter_token/onstart/ssh_key", f"key ยังอยู่แต่ค่าว่าง: {empty}")
        else:
            rep.add("PASS", "SEC", f"{p.name} ไม่มี extra_env/jupyter_token/onstart/ssh_key", "ไม่พบ key ลับ")


# ============================================================================ สแกนความลับ
SECRET_RX = [
    ("github_pat", re.compile(r"github_pat_[A-Za-z0-9_]{22,}")),
    ("gh_token", re.compile(r"\bgh[opsur]_[A-Za-z0-9]{30,}")),
    ("sk-key", re.compile(r"(?<![A-Za-z0-9_-])sk-(?:ant-|proj-)?[A-Za-z0-9_-]{20,}")),
    ("private_key", re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY")),
    ("hf_token", re.compile(r"\bhf_[A-Za-z0-9]{30,}")),
]
GIT_GREP_ERE = [r"github_pat_[A-Za-z0-9_]{22,}", r"gh[opsur]_[A-Za-z0-9]{30,}", r"sk-[A-Za-z0-9_-]{20,}",
                r"BEGIN [A-Z0-9 ]*PRIVATE KEY", r"hf_[A-Za-z0-9]{30,}"]
LOOSE_RX = re.compile(r"\b(VAST_API_KEY|HF_TOKEN|ROBOFLOW_API_KEY|AI_API_KEY|VLLM_API_KEY|GH_EVIDENCE_TOKEN|"
                      r"OPENAI_API_KEY|ANTHROPIC_API_KEY)\s*[=:]\s*[\"']?([^\s\"'<>$]{16,})")


def _real_secret(kind, tok):
    if kind == "private_key":
        return True
    body = re.sub(r"^(github_pat_|gh[opsur]_|sk-(ant-|proj-)?|hf_)", "", tok)
    return bool(re.search(r"\d", body)) and bool(re.search(r"[A-Za-z]", body)) and len(set(body)) >= 8


def _bad_name(path):
    b = path.rsplit("/", 1)[-1]
    if b == ".env" or (b.startswith(".env.") and b not in (".env.example", ".env.sample", ".env.template")):
        return ".env"
    if re.search(r"storage.*\.json$", b, re.I):
        return "storage state"
    return None


def _git(repo, *args, timeout=180):
    try:
        return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, timeout=timeout,
                              errors="replace")
    except (OSError, subprocess.TimeoutExpired):
        return None


FAKE_BODY = re.compile(r"^(test|fake|dummy|example|sample|placeholder|xxx)", re.I)


def _is_fake(tok):
    """ค่าทดสอบที่ตั้งใจใส่ (เช่น sk-test…) → WARN ไม่ใช่ FAIL แต่ยังแสดงให้เห็น เพราะเครื่องสแกนของผู้ตรวจอาจจับได้."""
    return bool(FAKE_BODY.match(re.sub(r"^(github_pat_|gh[opsur]_|sk-(ant-|proj-)?|hf_)", "", tok)))


def _scan_text(text):
    out = []
    for kind, rx in SECRET_RX:
        for m in rx.finditer(text):
            if _real_secret(kind, m.group(0)):
                out.append((kind, m.group(0)))
    return out


def _scan_git(rep, repo, label):
    r = _git(repo, "rev-parse", "--git-dir")
    if r is None or r.returncode != 0:
        return False
    refs = _git(repo, "for-each-ref", "--format=%(objectname) %(refname)")
    reflist = [l.split(" ", 1) for l in (refs.stdout.splitlines() if refs else []) if " " in l]
    commits = (_git(repo, "rev-list", "--all").stdout or "").split()
    if not commits:
        rep.add("SKIP", "SEC", f"สแกนความลับใน git ({label})", "ยังไม่มี commit")
        return True
    names = {}
    for sha, ref in reflist:
        names.setdefault(sha, []).append(ref)
    hits, loose = {}, {}
    args = ["grep", "-I", "-n", "-E"]
    for p in GIT_GREP_ERE + [LOOSE_RX.pattern.replace("\\b", "").replace("\\s", "[[:space:]]")]:
        args += ["-e", p]
    for i in range(0, len(commits), 200):
        g = _git(repo, *args, *commits[i:i + 200], "--")
        if g is None:
            rep.add("FAIL", "SEC", f"สแกนความลับใน git ({label})", "git grep ล้มหรือหมดเวลา")
            return True
        for line in g.stdout.splitlines():
            parts = line.split(":", 3)
            if len(parts) < 4:
                continue
            rev, path, ln, text = parts
            for kind, tok in _scan_text(text):
                hits.setdefault((path, tok), (kind, rev, ln))
            for m in LOOSE_RX.finditer(text):
                if not _scan_text(m.group(2)) and not path.endswith(".example"):
                    loose.setdefault((path, m.group(1)), (rev, ln, m.group(2)))
    tips = {sha for sha, _ in reflist}
    ex, fake = [], []
    for (path, tok), (kind, rev, ln) in sorted(hits.items()):
        where = ",".join(names.get(rev, [])) or ("tip" if rev in tips else f"commit {rev[:8]} (ประวัติ)")
        (fake if _is_fake(tok) else ex).append(f"{kind} {mask(tok)} ใน {path}:{ln} @ {where}")
    rep.add("FAIL" if ex else "PASS", "SEC", f"git ({label}): ไม่มี github_pat_/gho_/ghp_/sk-/hf_/PRIVATE KEY",
            f"สแกน {len(reflist)} ref · {len(commits)} commit · พบ {len(ex)}", ex)
    if fake:
        rep.add("WARN", "SEC", f"git ({label}): ค่าทดสอบที่หน้าตาเหมือน key",
                f"{len(fake)} จุด (ขึ้นต้น test/fake/… · ควรประกอบสตริงตอนรันแทนการเขียนตรง ๆ)", fake)
    if loose:
        rep.add("WARN", "SEC", f"git ({label}): ตัวแปร key/token ที่มีค่า", f"{len(loose)} จุด (ตรวจว่าเป็นค่าจริงหรือไม่)",
                [f"{k[1]}={mask(v[2])} ใน {k[0]}:{v[1]} @ {v[0][:8]}" for k, v in loose.items()])
    ob = _git(repo, "rev-list", "--all", "--objects")
    badf = sorted({(_bad_name(l.split(" ", 1)[1]), l.split(" ", 1)[1]) for l in (ob.stdout.splitlines() if ob else [])
                   if " " in l and _bad_name(l.split(" ", 1)[1])})
    rep.add("FAIL" if badf else "PASS", "SEC", f"git ({label}): ไม่มีไฟล์ .env / *storage*.json ในทุก branch และประวัติ",
            f"พบ {len(badf)} (ไม่เปิดอ่านเนื้อหา)", [f"{k}: {p}" for k, p in badf])
    return True


def _scan_fs(rep, root, label):
    hits, fake, badf, n = [], [], [], 0
    for p in root.rglob("*"):
        if (not p.is_file() or ".git" in p.parts or "node_modules" in p.parts or "__pycache__" in p.parts
                or p.suffix in (".pyc", ".pyo")):
            continue
        rel = p.relative_to(root).as_posix()
        if _bad_name(rel):
            badf.append(f"{_bad_name(rel)}: {rel}")
            continue                         # ไม่อ่านเนื้อหาของ storage state / .env
        if p.stat().st_size > 20 * MB:
            continue
        n += 1
        try:
            if p.suffix == ".gz":
                with gzip.open(p, "rb") as f:
                    text = f.read(50 * MB).decode("utf-8", "replace")
            else:
                text = p.read_bytes().decode("utf-8", "replace")
        except OSError:
            continue
        for kind, tok in _scan_text(text):
            (fake if _is_fake(tok) else hits).append(f"{kind} {mask(tok)} ใน {rel}")
    title = f"ไฟล์ใน {label}: ไม่มี key/token/.env/storage state"
    if not n and not badf:
        rep.add("SKIP", "SEC", title, "ไม่มีไฟล์ให้สแกน")
    else:
        rep.add("FAIL" if hits or badf else "PASS", "SEC", title,
                f"สแกน {n} ไฟล์ · พบ {len(hits)} · ชื่อไฟล์ต้องห้าม {len(badf)}", hits + badf)
    if fake:
        rep.add("WARN", "SEC", f"ไฟล์ใน {label}: ค่าทดสอบที่หน้าตาเหมือน key",
                f"{len(fake)} จุด (ขึ้นต้น test/fake/… · ควรประกอบสตริงตอนรันแทนการเขียนตรง ๆ)", fake)


@guard
def check_secrets(ctx, rep):
    did = False
    if ctx.repo and ctx.repo.is_dir():
        did = True
        if not _scan_git(rep, ctx.repo, "--repo"):
            rep.add("SKIP", "SEC", "สแกนความลับทุก branch ของ git (--repo)", "--repo ไม่ใช่ git repository · สแกนไฟล์บนดิสก์แทน")
            _scan_fs(rep, ctx.repo, "--repo (ไฟล์บนดิสก์)")
    if ctx.evidence_root and ctx.evidence_root.is_dir():
        did = True
        if not _scan_git(rep, ctx.evidence_root, "--evidence"):
            _scan_fs(rep, ctx.evidence_root, "--evidence (ไฟล์บนดิสก์)")
    if ctx.results and ctx.results.is_dir():
        did = True
        _scan_fs(rep, ctx.results, "--results")
        confs = [p for p in sorted((ctx.results / "serving").glob("nginx*.conf"))] if (ctx.results / "serving").is_dir() else []
        bad = []
        for p in confs:
            for i, line in enumerate(p.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                for m in re.finditer(r"Bearer\s+([^\s\"';]+)", line):
                    if not m.group(1).startswith(("<", "$")):
                        bad.append(f"{p.name}:{i} Bearer {mask(m.group(1))}")
        if confs:
            rep.add("FAIL" if bad else "PASS", "SEC", "nginx*.conf ไม่มีค่า API key จริง (ใช้ <AI_API_KEY> หรือ include)",
                    f"{len(confs)} ไฟล์ · พบ {len(bad)}", bad)
    if not did:
        rep.add("SKIP", "SEC", "สแกนความลับ", "ไม่ได้ใส่ --repo / --evidence / --results")


# ============================================================================ README ↔ submission.json
def _readme_header(text):
    kv, lines = {}, []
    for raw in text.splitlines()[:60]:
        s = raw.strip()
        if s.startswith("```"):
            continue
        s = re.sub(r"<br\s*/?>$", "", s).replace("**", "").strip()
        s = re.sub(r"^#+\s*", "", s)
        if not s:
            continue
        lines.append(s)
        m = re.match(r"^([^:：]{2,30}?)\s*[:：]\s*(.+)$", s)
        if m and m.group(1) not in kv and not m.group(1).startswith("http"):
            kv[m.group(1).strip()] = m.group(2).strip()
    return lines, kv


@guard
def check_readme(ctx, rep):
    if not ctx.repo:
        return rep.add("SKIP", "SUB", "README header ↔ submission.json", "ไม่ได้ใส่ --repo")
    rp, sp = ctx.repo / "README.md", ctx.repo / "submission.json"
    if not rp.is_file() or not sp.is_file():
        return ctx.missing(rep, "SUB", "README header ↔ submission.json",
                           " · ".join(x.name for x in (rp, sp) if not x.is_file()))
    sub = json.loads(sp.read_text(encoding="utf-8"))
    lines, kv = _readme_header(rp.read_text(encoding="utf-8", errors="replace"))
    probs = []
    if not lines or lines[0] != "แบบทดสอบจบการศึกษา Teaching CWN":
        probs.append(f"บรรทัดแรก {lines[0] if lines else ''!r} ไม่ใช่ 'แบบทดสอบจบการศึกษา Teaching CWN'")
    for k in ("examinee", "employee_id", "full_name", "problem", "track", "tag", "hw_final_commit"):
        if k not in sub:
            probs.append(f"submission.json ไม่มี {k}")
    ex_num = re.sub(r"\D", "", ctx.examinee)

    def cmp(label, rv, sv):
        if rv is None:
            probs.append(f"README ไม่มีบรรทัด '{label}:'")
        elif re.sub(r"\s+", " ", str(rv)).strip() != re.sub(r"\s+", " ", str(sv)).strip():
            probs.append(f"{label}: README={rv!r} submission={sv!r}")
    cmp("ชื่อ-นามสกุล", kv.get("ชื่อ-นามสกุล"), sub.get("full_name"))
    cmp("รหัสพนักงาน", kv.get("รหัสพนักงาน"), sub.get("employee_id"))
    cmp("เลขผู้สอบ", kv.get("เลขผู้สอบ"), sub.get("examinee"))
    for k in ("full_name", "employee_id"):
        v = str(sub.get(k) or "")
        if not v.strip() or "<" in v or ">" in v:
            probs.append(f"{k} ยังเป็นค่าว่างหรือ placeholder: {v!r}")
    if not is_int(sub.get("examinee")) or str(sub.get("examinee")) != ex_num:
        probs.append(f"submission.examinee={sub.get('examinee')!r} คาด {ex_num} (จำนวนเต็ม)")
    if sub.get("problem") != ctx.a.problem:
        probs.append(f"submission.problem={sub.get('problem')!r} คาด {ctx.a.problem}")
    if sub.get("track") != DEFAULT_TRACK:
        probs.append(f"submission.track={sub.get('track')!r} คาด {DEFAULT_TRACK}")
    if sub.get("tag") != ctx.tag:
        probs.append(f"submission.tag={sub.get('tag')!r} คาด {ctx.tag}")
    this = kv.get("repository นี้", "")
    m = re.match(r"^แทร็ก\s*([AB])\s*ข้อ\s*(\d+)\s*(.*)$", this)
    if not m:
        probs.append(f"'repository นี้: {this}' ไม่ใช่รูปแบบ 'แทร็ก B ข้อ 4 ShopSnap'")
    else:
        if m.group(1) != sub.get("track"):
            probs.append(f"repository นี้ แทร็ก {m.group(1)} ≠ submission.track {sub.get('track')}")
        if str(m.group(2)) != str(sub.get("problem")):
            probs.append(f"repository นี้ ข้อ {m.group(2)} ≠ submission.problem {sub.get('problem')}")
        if ctx.a.problem_name and ctx.a.problem_name.lower() not in m.group(3).lower():
            probs.append(f"repository นี้: ชื่อโจทย์ {m.group(3)!r} ไม่มี {ctx.a.problem_name}")
    tb = kv.get("แทร็ก B", "")
    if not re.match(rf"^ข้อ\s*{ctx.a.problem}\b", tb):
        probs.append(f"'แทร็ก B: {tb}' ไม่ตรงข้อ {ctx.a.problem}")
    ta = kv.get("แทร็ก A", "")
    ma = re.match(r"^ข้อ\s*(\d+)", ta)
    if not ma or int(ma.group(1)) not in (1, 7, 9, 10):
        probs.append(f"'แทร็ก A: {ta}' ต้องเป็นข้อ 1 · 7 · 9 · 10")
    head = "\n".join(lines[:20])
    if not re.search(rf"github\.com/[^/\s]+/{re.escape(ctx.a.repo_name)}\b", head):
        probs.append(f"ไม่มีลิงก์ github.com/<owner>/{ctx.a.repo_name} ในส่วนหัว")
    if not re.search(rf"github\.com/[^/\s]+/cwn-id{ex_num}-track-a\b", head):
        probs.append(f"ไม่มีลิงก์ github.com/<owner>/cwn-id{ex_num}-track-a ในส่วนหัว")
    rep.add("FAIL" if probs else "PASS", "SUB", "README header ตรงกับ submission.json (full_name employee_id problem track)",
            f"full_name={sub.get('full_name')!r} problem={sub.get('problem')} track={sub.get('track')}", probs)
    hc = str(sub.get("hw_final_commit") or "")
    r = _git(ctx.repo, "rev-list", "-n", "1", "hw-final")
    if r is not None and r.returncode == 0 and r.stdout.strip():
        tip = r.stdout.strip()
        ok = len(hc) >= 7 and tip.startswith(hc)
        rep.add("PASS" if ok else "FAIL", "SUB", "hw_final_commit = commit ของ tag hw-final", f"{hc[:12]!r} vs {tip[:12]}")
    else:
        rep.add("SKIP" if not ctx.final else "FAIL", "SUB", "hw_final_commit = commit ของ tag hw-final", "ยังไม่มี tag hw-final ใน --repo")


# ============================================================================ K12 · cost.md ↔ vast_billing.csv
def _md_tables(text):
    tabs, cur = [], []
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("|") and s.endswith("|"):
            cells = [c.strip() for c in s.strip("|").split("|")]
            if all(re.match(r"^:?-{2,}:?$", c) for c in cells if c):
                continue
            cur.append(cells)
        elif cur:
            tabs.append(cur)
            cur = []
    if cur:
        tabs.append(cur)
    return tabs


def _money(s):
    nums = re.findall(r"-?\$?\s?-?\d[\d,]*\.?\d*", str(s))
    vals = []
    for n in nums:
        try:
            vals.append(float(n.replace("$", "").replace(",", "").replace(" ", "")))
        except ValueError:
            pass
    return vals


def _instance_id(ctx):
    hb = ctx.hb()
    if hb:
        c = Counter(str(r.get("instance_id")) for r in hb.recs if r.get("instance_id"))
        if c:
            return c.most_common(1)[0][0]
    p = ctx.livef("vast_instance_start.json")
    if p:
        o = read_json(p)
        if isinstance(o, dict) and o.get("id"):
            return str(o["id"])
    return None


@guard
def check_k12(ctx, rep):
    cp, bp = ctx.res("cost.md"), ctx.livef("vast_billing.csv")
    iid = _instance_id(ctx)
    ep = ctx.livef("instances_empty.txt")
    if ep:
        txt = ep.read_text(encoding="utf-8", errors="replace")
        first = txt.splitlines()[0] if txt.strip() else ""
        m = re.search(r"\d{4}-\d\d-\d\d[T ]\d\d:\d\d:\d\d(?:\.\d+)?\s*(?:Z|UTC|[+-]\d\d:?\d\d)?", first)
        t = parse_us(m.group(0)) if m else None
        hb = ctx.hb()
        last = max((x for x in hb.ts if x is not None), default=None) if hb else None
        probs = []
        if t is None:
            probs.append(f"บรรทัดแรกไม่มีเวลา UTC: {first[:80]!r}")
        elif last is not None and t <= last:
            probs.append(f"เวลา {fmt_us(t)} ไม่หลัง heartbeat สุดท้าย {fmt_us(last)}")
        if ctx.tag in txt or (iid and re.search(rf"\b{re.escape(iid)}\b", txt.split("\n", 1)[-1])):
            probs.append("ยังพบป้ายเครื่อง/instance id ของข้อนี้ในรายการ")
        rep.add("FAIL" if probs else "PASS", "K12", "instances_empty.txt: เวลาหลัง heartbeat สุดท้าย และไม่มีเครื่องของข้อนี้",
                f"{fmt_us(t)} · heartbeat สุดท้าย {fmt_us(last)}", probs)
    else:
        ctx.missing(rep, "K12", "instances_empty.txt", "evidence/live/instances_empty.txt")
    if not cp or not bp:
        return ctx.missing(rep, "K12", "cost.md ยอดรวมต่างจาก vast_billing.csv ≤ 1%",
                           " · ".join(n for n, x in (("results/cost.md", cp), ("evidence/live/vast_billing.csv", bp)) if not x))
    with open_text(bp) as f:
        rows = list(csv.DictReader(f))
    hdr = list(rows[0].keys()) if rows else []
    amt_col = next((h for pat in (r"^amount", r"amount|charge|cost", r"total", r"usd|\$") for h in hdr
                    if h and re.search(pat, h, re.I)), None)
    keys = [k for k in (iid, ctx.tag) if k]
    mine = [r for r in rows if any(k and any(re.search(rf"(?<![\w]){re.escape(k)}(?![\w])", str(v or "")) for v in r.values()) for k in keys)]
    if amt_col is None or not mine:
        return rep.add("WARN", "K12", "cost.md ยอดรวมต่างจาก vast_billing.csv ≤ 1%",
                       f"อ่าน vast_billing.csv ไม่ได้แน่ชัด: คอลัมน์ยอด={amt_col!r} · แถวของ instance {iid}/{ctx.tag} = {len(mine)} (ตรวจด้วยตา)")
    bill = abs(sum((_money(r.get(amt_col)) or [0.0])[-1] for r in mine))
    text = cp.read_text(encoding="utf-8", errors="replace")
    total = None
    for t in _md_tables(text):
        head = t[0]
        ci = next((i for i, c in enumerate(head) if re.search(r"ยอดรวม|total", c, re.I)), None)
        if ci is None:
            continue
        data = [r for r in t[1:] if len(r) > ci and _money(r[ci])]
        pick = [r for r in data if any(k and k in " ".join(r) for k in keys)] or (data if len(data) == 1 else [])
        if pick:
            total = sum(_money(r[ci])[-1] for r in pick)
            break
    if total is None:
        for line in text.splitlines():
            if re.search(r"ยอดรวม|total", line, re.I) and not line.strip().startswith("|"):
                v = _money(line)
                if v:
                    total = v[-1]
    if total is None:
        return rep.add("WARN", "K12", "cost.md ยอดรวมต่างจาก vast_billing.csv ≤ 1%",
                       f"หา 'ยอดรวม' ใน cost.md ไม่เจอ · billing = {bill:.4f} (ตรวจด้วยตา)")
    diff = abs(total - bill) / bill * 100 if bill else (0 if total == 0 else 100)
    rep.add("PASS" if diff <= 1 else "FAIL", "K12", "cost.md ยอดรวมต่างจาก vast_billing.csv ≤ 1%",
            f"cost.md={total:.4f} · billing ({len(mine)} แถว คอลัมน์ {amt_col!r})={bill:.4f} · ต่าง {diff:.2f}%")


# ============================================================================ evidence-live ครบ
@guard
def check_presence(ctx, rep):
    if not ctx.live:
        return ctx.missing(rep, "LIVE", "branch evidence-live มีไฟล์ครบ", "--evidence (evidence/live/)")
    miss = [n for n in LIVE_REQUIRED if not ctx.livef(n)]
    if miss:
        ctx.missing(rep, "LIVE", "branch evidence-live มีไฟล์ครบ", ", ".join(miss))
    else:
        rep.add("PASS", "LIVE", "branch evidence-live มีไฟล์ครบ", f"{len(LIVE_REQUIRED)} ไฟล์")


CHECKS = [check_presence, check_k1, check_k2, check_k3, check_k4, check_k5_train, check_k5_assets, check_results_sha,
          check_k9_counts, check_k9_answer, check_k7, check_k8, check_k10, check_k11, check_k15, check_sizes,
          check_machine_json, check_secrets, check_readme, check_k12]


def run(a, quiet=False):
    ctx = Ctx(a)
    rep = Report(quiet=quiet)
    if not quiet:
        print(f"selfcheck · {a.tag} · results={ctx.results} · evidence={ctx.live} · repo={ctx.repo} · release={ctx.release}")
    for fn in CHECKS:
        fn(ctx, rep)
    return rep


def build_parser():
    ap = argparse.ArgumentParser(prog="selfcheck.py", description=__doc__.split("\n\n")[0],
                                 epilog=__doc__.split("\n\n", 1)[1], formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--results", help="โฟลเดอร์ hw/results")
    ap.add_argument("--evidence", help="clone ของ branch evidence-live (มี evidence/live/)")
    ap.add_argument("--repo", help="root ของ repository ที่ส่ง")
    ap.add_argument("--release-dir", help="โฟลเดอร์ asset ของ Release hw-final (adapter.tar.gz)")
    ap.add_argument("--manifest", help="manifest.csv (ค่าเริ่มต้น results/quality/manifest.csv)")
    ap.add_argument("--capture-log", action="append", help="capture.log ของ dashboard/capture.py (ใส่ซ้ำได้) ใช้ตรวจช่วง 20±5 วินาที")
    ap.add_argument("--recorder-file", help="recorder.py ที่ใช้จริง (ตรวจ sha256 ของไฟล์ด้วย)")
    ap.add_argument("--recorder-sha256", default=RECORDER_SHA256)
    ap.add_argument("--tag", default=DEFAULT_TAG)
    ap.add_argument("--nonce", default=DEFAULT_NONCE)
    ap.add_argument("--examinee", default=DEFAULT_EXAMINEE)
    ap.add_argument("--problem", type=int, default=DEFAULT_PROBLEM)
    ap.add_argument("--problem-name", default=DEFAULT_PROBLEM_NAME)
    ap.add_argument("--repo-name", default=DEFAULT_REPO_NAME)
    ap.add_argument("--final", action="store_true", help="ไฟล์ที่ต้องมีตอนส่งแต่ยังไม่มี = FAIL (ค่าเริ่มต้น SKIP)")
    ap.add_argument("--json", help="เขียนผลทุกข้อเป็น JSON ลงไฟล์นี้")
    ap.add_argument("--selftest", action="store_true", help="สร้าง fixture ในโฟลเดอร์ชั่วคราวแล้วทดสอบตัวเอง (ไม่ใช้เน็ต/GPU)")
    return ap


def main(argv=None):
    ap = build_parser()
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    if not (a.results or a.evidence or a.repo or a.release_dir):
        ap.error("ใส่อย่างน้อย 1 ใน --results / --evidence / --repo / --release-dir (หรือ --selftest)")
    rep = run(a)
    c = {s: rep.count(s) for s in STATUSES}
    print(f"\nสรุป: PASS {c['PASS']} · FAIL {c['FAIL']} · WARN {c['WARN']} · SKIP {c['SKIP']}")
    if a.json:
        Path(a.json).write_text(json.dumps({"tag": a.tag, "summary": c, "items": rep.items}, ensure_ascii=False, indent=1),
                                encoding="utf-8")
    return min(c["FAIL"], 255)


# ============================================================================ selftest (fixture ในโฟลเดอร์ชั่วคราว)
def _iso(us):
    return fmt_us(us)


def _mp4(path, seconds, w=1280, h=720):
    def box(t, body):
        return struct.pack(">I4s", 8 + len(body), t) + body
    mvhd = bytes(4) + struct.pack(">IIII", 0, 0, 1000, int(seconds * 1000)) + bytes(80)
    tkhd = bytes(4) + bytes(72) + struct.pack(">II", w << 16, h << 16)
    path.write_bytes(box(b"ftyp", b"isom" + bytes(4)) + box(b"moov", box(b"mvhd", mvhd) + box(b"trak", box(b"tkhd", tkhd))))


def _jpeg(path, salt):
    sof = b"\xff\xc0" + struct.pack(">HBHHB", 17, 8, 720, 1280, 3) + bytes(9)
    path.write_bytes(b"\xff\xd8" + sof + b"\xff\xfe" + struct.pack(">H", 2 + len(salt)) + salt + b"\xff\xd9")


def _gif(path, frames=10, delay=10, w=960):
    d = b"GIF89a" + struct.pack("<HHBBB", w, 540, 0, 0, 0)
    for _ in range(frames):
        d += b"\x21\xf9\x04\x00" + struct.pack("<H", delay) + b"\x00\x00"
        d += b"\x2c" + struct.pack("<HHHHB", 0, 0, w, 540, 0) + b"\x02\x02\x44\x01\x00"
    path.write_bytes(d + b"\x3b")


class _HB:
    """เขียน heartbeat.jsonl แบบเดียวกับ recorder.py (hash chain · files ที่เปลี่ยน)."""

    def __init__(self, path, tag, nonce, roots):
        self.path, self.tag, self.nonce, self.roots = path, tag, nonce, roots
        self.prev, self.seq, self.seen, self.last_ok = "0" * 64, 0, {}, None

    def beat(self, us, phase, reason="interval", mem1=20000.0, util=60.0, push_ok=False):
        files = {}
        for label, root in self.roots:
            for p in sorted(root.rglob("*")):
                if not p.is_file() or p.name == "heartbeat.jsonl" or ".git" in p.parts:
                    continue
                sha = sha256_file(p)
                rel = label + "/" + p.relative_to(root).as_posix()
                if self.seen.get(rel) != sha:
                    self.seen[rel] = sha
                    files[rel] = {"sha256": sha, "bytes": p.stat().st_size}
        if push_ok:
            self.last_ok = _iso(us)
        gpus = [{"index": 0, "uuid": "GPU-aaaa", "model": "RTX 4090", "util_pct": util, "mem_used_mb": 21000.0,
                 "mem_total_mb": 24564.0, "power_w": 300.0, "temp_c": 60.0},
                {"index": 1, "uuid": "GPU-bbbb", "model": "RTX 4090", "util_pct": util, "mem_used_mb": mem1,
                 "mem_total_mb": 24564.0, "power_w": 300.0, "temp_c": 60.0}]
        rec = {"seq": self.seq, "ts_utc": _iso(us), "nonce": self.nonce, "tag": self.tag, "instance_id": "1234567",
               "phase": phase, "reason": reason, "gpus": gpus, "files": files, "last_push": "ok" if self.last_ok else "none",
               "last_push_ok_utc": self.last_ok, "prev_hash": self.prev}
        if self.seq == 0 or reason in ("phase-change", "exit"):
            rec["static"] = {"recorder_sha256": RECORDER_SHA256, "recorder_version": RECORDER_VERSION}
        line = json.dumps(rec, ensure_ascii=False, separators=(",", ":"))
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(line + "\n")
        self.prev = hashlib.sha256(line.encode()).hexdigest()
        self.seq += 1


def build_fixture(root):
    """สร้างชุดหลักฐานที่สอดคล้องกันทั้งหมด (ควรได้ FAIL = 0)."""
    tag, nonce = DEFAULT_TAG, DEFAULT_NONCE
    res, ev, repo, rel_dir = root / "results", root / "evidence", root / "repo", root / "release"
    live = ev / "evidence" / "live"
    for d in (res / "train" / "weights", res / "quality", res / "serving", live / "timelapse" / "frames", repo, rel_dir):
        d.mkdir(parents=True, exist_ok=True)
    (live / "TAG").write_text(tag + "\n")
    hb = _HB(live / "heartbeat.jsonl", tag, nonce, [("results", res), ("live", live)])
    T = parse_us("2026-12-20T03:00:00.000Z")
    t = T
    hb.beat(t, "setup", "start", push_ok=True)
    (live / "vast_instance_start.json").write_text(json.dumps({"id": 1234567, "label": tag, "gpu_name": "RTX 4090",
                                                                "num_gpus": 2, "extra_env": None}))
    (res / "train" / "split.json").write_text(json.dumps({"train": [{"id": "t1", "sha256": "0" * 64}],
                                                          "val": [{"id": "v1", "sha256": "1" * 64}, {"id": "v2", "sha256": "2" * 64}]}))
    t += 60_000_000
    hb.beat(t, "setup")
    # ---- train 10 นาที · ภาพทุก 20 วินาที · log ทุก 30 วินาที
    seed = int(hashlib.sha256(nonce.encode()).hexdigest()[:8], 16)
    (res / "train" / "train-config.json").write_text(json.dumps({"tag": tag, "base_model": "Qwen/Qwen3-VL-2B-Instruct",
                                                                 "method": "lora", "seed": seed, "epochs": 1, "gpus": 1}))
    t_train0 = t + 1_000_000
    hb.beat(t_train0, "train", "phase-change")
    cap_lines = []
    tl_rows, frame_n = [], 0
    with open(res / "train" / "train-log.csv", "w", newline="") as f:
        f.write(",".join(TRAIN_LOG_COLS) + "\n")
    with open(res / "train" / "val-log.csv", "w", newline="") as f:
        f.write(",".join(VAL_LOG_COLS) + "\n")
    tt = t_train0
    step = 0
    while tt < t_train0 + 10 * MIN_US:
        tt += 20_000_000
        frame_n += 1
        _jpeg(live / "timelapse" / "frames" / f"train_{frame_n:04d}.jpg", f"tr{frame_n}".encode())
        cap_lines.append(f"{_iso(tt)[:19]}Z captured train_{frame_n:04d}.jpg 1000 bytes")
        step += 1
        with open(res / "train" / "train-log.csv", "a") as f:
            f.write(f"{tag},{_iso(tt)},{step},0,{2.0 / step:.4f},0.0002,15000\n")
        if frame_n % 3 == 0:
            hb.beat(tt + 500_000, "train", push_ok=(frame_n % 9 == 0))
    with open(res / "train" / "val-log.csv", "a") as f:
        f.write(f"{tag},{_iso(tt)},1,{step},0.5,0.8\n")
    asset = rel_dir / "adapter.tar.gz"
    with gzip.open(asset, "wb") as g:
        g.write(b"fake lora adapter for selftest")
    shutil.copy(asset, res / "train" / "weights" / "adapter.tar.gz")
    (res / "train" / "model-card.json").write_text(json.dumps({"tag": tag, "base_model": "Qwen/Qwen3-VL-2B-Instruct",
                                                               "train_seconds": 600, "best_epoch": 1, "files": [
        {"name": "adapter.tar.gz", "sha256": sha256_file(asset), "bytes": asset.stat().st_size}]}))
    t = tt + 1_000_000
    hb.beat(t, "train", push_ok=True)
    _mp4(live / "timelapse" / "train.mp4", frame_n)
    # ---- eval: predictions ผ่าน NGINX
    t += 2_000_000
    hb.beat(t, "eval", "phase-change")
    ids = [f"img{i:03d}" for i in range(10)]
    with open(res / "quality" / "manifest.csv", "w") as f:
        f.write("id,sha256\n" + "".join(f"{i},{hashlib.sha256(i.encode()).hexdigest()}\n" for i in ids))
    nginx = []
    rid_n = [0]

    def rid():
        rid_n[0] += 1
        return hashlib.md5(f"rid{rid_n[0]}".encode()).hexdigest()
    te = t
    for model, fname in (("baseline", "baseline_predictions.jsonl"), ("trained", "predictions.jsonl")):
        with open(res / "quality" / fname, "w") as f:
            for k, i in enumerate(ids):
                te += 300_000
                up = "127.0.0.1:8001" if k % 2 == 0 else "127.0.0.1:8002"
                text = json.dumps({"category": "Apparel" if k % 3 else "Footwear", "gender": "Men", "colour": "Blue",
                                   "description": "A blue cotton shirt with short sleeves"})
                cat = "Apparel" if k % 3 else "Footwear"
                raw = {"text": text, "logprobs": [{"token": cat, "logprob": -0.01 * (k + 1)}], "completion_tokens": 30}
                r = {"tag": tag, "id": i, "model": model, "request_id": rid(), "x_upstream": up,
                     "t_send": _iso(te - 250_000), "t_recv": _iso(te), "status": 200, "raw": raw,
                     "answer": HW.answer_from_raw(raw) if HW else None, "error": None}
                f.write(json.dumps(r) + "\n")
                nginx.append(f"{r['request_id']}|{te / 1e6:.3f}|{up}|0.240|0.250|200|POST|/v1/chat/completions|{tag}")
        hb.beat(te + 500_000, "eval")
    with open(res / "train" / "val_predictions.jsonl", "w") as f:
        for i in ("v1", "v2"):
            text = json.dumps({"category": "Apparel", "gender": "Men", "colour": "Blue", "description": "short"})
            raw = {"text": text, "logprobs": [{"token": "Apparel", "logprob": -0.1 if i == "v1" else -0.3}], "completion_tokens": 20}
            f.write(json.dumps({"tag": tag, "id": i, "model": "trained", "request_id": None, "x_upstream": None,
                                "t_send": _iso(te), "t_recv": _iso(te), "status": 200, "raw": raw,
                                "answer": HW.answer_from_raw(raw) if HW else None, "error": None,
                                "truth": {"category": "Apparel", "gender": "Men", "colour": "Blue"}}) + "\n")
    _jpeg(live / "timelapse" / "frames" / "eval_0001.jpg", b"ev1")
    cap_lines.append(f"{_iso(te)[:19]}Z captured eval_0001.jpg 1000 bytes")
    t = te + 1_000_000
    hb.beat(t, "eval", push_ok=True)
    _mp4(live / "timelapse" / "eval.mp4", 1)
    # ---- load: c1 c2 c3 (ขั้นละ 1 คำขอ/วินาที/ผู้ใช้ แบบย่อ) แล้ว failover
    t += 2_000_000
    hb.beat(t, "load", "phase-change")
    rows = []

    def level(cfg, n, start, fail=False, ttft_ms=200, tokens=40, gen_s=1.0):
        out = []
        for u in range(n):
            s = start + 1_000_000 + u * 1000
            while s < start + 75_000_000:
                tf = s + ttft_ms * 1000
                e = tf + int(gen_s * 1e6)
                up = "127.0.0.1:8001" if (cfg != "c3" or u % 2 == 0) else "127.0.0.1:8002"
                r = {"tag": tag, "request_id": rid(), "x_upstream": up, "status": 200 if not fail else 500,
                     "error": None if not fail else "http 500", "config": cfg, "n": n, "run": 1, "user": u,
                     "item_id": ids[u % len(ids)], "level_start": _iso(start), "t_start": _iso(s),
                     "t_first": _iso(tf) if not fail else None, "t_end": _iso(e),
                     "completion_tokens": tokens if not fail else None, "stream_broken": False}
                out.append(r)
                nginx.append(f"{r['request_id']}|{e / 1e6:.3f}|{up}|1.2|1.2|{r['status']}|POST|/v1/chat/completions|{tag}")
                s = e
        return out
    ls = t + 1_000_000
    for cfg, plan in (("c1", [(1, False), (2, True), (4, True)]), ("c2", [(1, False), (2, False), (4, True), (8, True)]),
                      ("c3", [(1, False), (2, False), (4, False), (8, True), (16, True)])):
        for n, fail in plan:
            rows += level(cfg, n, ls, fail)
            ls += 80_000_000
            hb.beat(ls, "load", push_ok=True)
    # failover: N_f = max(1, floor(4 × 0.5)) = 2
    t0 = ls + 1_000_000
    hb.beat(t0, "failover", "phase-change", push_ok=True)
    stop = t0 + 30_000_000
    for u in range(2):
        s = t0 + u * 1000
        while s < t0 + 90_000_000:
            e = s + 1_200_000
            up = "127.0.0.1:8001" if (u == 0 or s >= stop) else "127.0.0.1:8002"
            r = {"tag": tag, "request_id": rid(), "x_upstream": up, "status": 200, "error": None, "config": "failover",
                 "n": 2, "run": 1, "user": u, "item_id": ids[u], "level_start": _iso(t0), "t_start": _iso(s),
                 "t_first": _iso(s + 200_000), "t_end": _iso(e), "completion_tokens": 40, "stream_broken": False}
            rows.append(r)
            nginx.append(f"{r['request_id']}|{e / 1e6:.3f}|{up}|1.2|1.2|200|POST|/v1/chat/completions|{tag}")
            s = e
    for k in range(6):
        hb.beat(stop - 10_000_000 + k * 5_000_000, "failover", mem1=20000.0 if k < 3 else 300.0)
    with open(res / "serving" / "loadgen_raw.jsonl", "w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    (res / "serving" / "nginx_access.log").write_text("\n".join(nginx) + "\n")
    st = datetime.fromtimestamp((stop + 1_000_000) / 1e6, tz=timezone.utc).strftime("%Y/%m/%d %H:%M:%S")
    (res / "serving" / "nginx_error.log").write_text(
        f'{st} [error] 77#77: *9 connect() failed (111: Connection refused) while connecting to upstream, '
        f'upstream: "http://127.0.0.1:8002/v1/chat/completions"\n')
    tl = {"tag": tag, "t0_utc": _iso(t0), "stop_utc": _iso(stop), "restart_utc": _iso(t0 + 91_000_000),
          "stopped_upstreams": ["127.0.0.1:8002"], "n_users": 2}
    (res / "serving" / "failover_timeline.json").write_text(json.dumps(tl))
    summ = {"tag": tag, "slo": {"ttft_p95_ms": SLO_TTFT_P95_MS, "speed_p5_tps": SLO_SPEED_P5_TPS}}
    for cfg in ("c1", "c2", "c3"):
        cap, levels, _ = recompute_config(rows, cfg)
        summ[cfg] = {"capacity": cap, "levels": [dict(n=k[0], run=k[1], **{x: (round(v, 4) if isinstance(v, float) else v)
                                                                            for x, v in c.items()}) for k, c in levels.items()]}
    _, _, _, err, brk = recompute_failover(rows, tl)
    summ["failover"] = {"n_users": 2, **{f"errors_{b}": err[b] for b in err}, **{f"stream_broken_{b}": brk[b] for b in brk},
                        "pass": err["40_90"] == 0}
    (res / "serving" / "summary.json").write_text(json.dumps(summ))
    (res / "serving" / "nginx.conf").write_text('if ($http_authorization != "Bearer <AI_API_KEY>") { return 401; }\n')
    t = t0 + 95_000_000
    hb.beat(t, "failover", push_ok=True)
    # ---- teardown
    (live / "vast_instance_end.json").write_text(json.dumps({"id": 1234567, "label": tag, "jupyter_token": ""}))
    hb.beat(t + 5_000_000, "teardown", "phase-change", mem1=300.0)
    hb.beat(t + 10_000_000, "teardown", "exit", mem1=300.0)
    (live / "instances_empty.txt").write_text(f"{_iso(t + 120_000_000)}\nID  Machine  Status  Label\n")
    (live / "vast_billing.csv").write_text("Type,Instance ID,Label,Start,End,Amount\n"
                                           f"instance,1234567,{tag},x,y,-1.2345\nstorage,1234567,{tag},x,y,-0.0500\n"
                                           "instance,999,other,x,y,-5.00\n")
    _mp4(live / "vast_backcheck.mp4", 45)
    (res / "cost.md").write_text("| instance id | ป้ายเครื่อง | ยอดรวม (USD) |\n|---|---|---|\n"
                                 f"| 1234567 | {tag} | 1.2845 |\n")
    caplog = root / "capture.log"
    caplog.write_text("\n".join(cap_lines) + "\n")
    # ---- repo (git) : main + evidence-live
    gif_dir = repo / "hw" / "evidence" / "gif"
    gif_dir.mkdir(parents=True)
    _gif(gif_dir / "gpu-e2e.gif")
    (repo / "hw" / "app").mkdir(parents=True)
    (repo / "hw" / "app" / ".env.example").write_text(f"AI_MODE=mock\nSTUDENT_TAG={tag}\nAI_API_KEY=<AI_API_KEY>\n")
    (repo / "README.md").write_text(
        "แบบทดสอบจบการศึกษา Teaching CWN\n\nชื่อ-นามสกุล: ทดสอบ ระบบ\nรหัสพนักงาน: E0001\nเลขผู้สอบ: 75\n"
        "repository นี้: แทร็ก B ข้อ 4 ShopSnap\n\nแทร็ก A: ข้อ 10 CoolerCheck\ngithub.com/someone/cwn-id75-track-a\n\n"
        "แทร็ก B: ข้อ 4 ShopSnap\ngithub.com/someone/cwn-id75-track-b\n")
    sub = {"examinee": 75, "employee_id": "E0001", "full_name": "ทดสอบ ระบบ", "problem": 4, "track": "B", "tag": tag,
           "hw_final_commit": ""}
    (repo / "submission.json").write_text(json.dumps(sub, ensure_ascii=False))
    git_ok = shutil.which("git") is not None
    if git_ok:
        env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
               "GIT_COMMITTER_EMAIL": "t@t", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull}

        def g(*args):
            subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, env=env)
        g("init", "-q", "-b", "main")
        g("add", "-A")
        g("commit", "-q", "-m", "init")
        g("tag", "hw-final")
        head = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
        sub["hw_final_commit"] = head
        (repo / "submission.json").write_text(json.dumps(sub, ensure_ascii=False))
        g("commit", "-q", "-am", "commit id")
        g("tag", "-f", "hw-final", head)
        g("switch", "-q", "--orphan", "evidence-live")
        (repo / "evidence-note.txt").write_text("evidence branch\n")
        g("add", "evidence-note.txt")
        g("commit", "-q", "-m", "evidence-live: init")
        g("switch", "-q", "main")
    return {"results": res, "evidence": ev, "repo": repo, "release": rel_dir, "capture_log": caplog, "git": git_ok}


def selftest():
    if HW is None:
        print("selftest: import ai/common/hw.py ไม่ได้", file=sys.stderr)
        return 1
    failures = []

    def args_for(fx, **kw):
        a = build_parser().parse_args([])
        a.results, a.evidence, a.repo, a.release_dir = str(fx["results"]), str(fx["evidence"]), str(fx["repo"]), str(fx["release"])
        a.capture_log = [str(fx["capture_log"])]
        for k, v in kw.items():
            setattr(a, k, v)
        return a

    def expect(name, rep, code, status, title_part=""):
        hit = [i for i in rep.items if i["code"] == code and i["status"] == status and title_part in i["title"]]
        if not hit:
            failures.append(f"{name}: คาด {status} {code} '{title_part}'")
            print(f"  ✗ {name}: ไม่พบ {status} {code} '{title_part}'")
            for i in rep.items:
                if i["status"] in ("FAIL", "WARN") and i["code"] in (code, "ERR"):
                    print(f"      ({i['status']} {i['code']} {i['title']} — {i['detail']})")
        else:
            print(f"  ✓ {name}: {status} {code} {hit[0]['title']}")

    with tempfile.TemporaryDirectory(prefix="selfcheck_") as td:
        base = Path(td) / "base"
        fx = build_fixture(base)
        print("== fixture ปกติ (คาด FAIL = 0)")
        rep = run(args_for(fx), quiet=True)
        fails = [i for i in rep.items if i["status"] == "FAIL"]
        for i in fails:
            print(f"  ✗ FAIL {i['code']} {i['title']} — {i['detail']} {i['examples'][:2]}")
            failures.append(f"fixture ปกติ: FAIL {i['code']} {i['title']}")
        print(f"  PASS {rep.count('PASS')} · FAIL {rep.count('FAIL')} · WARN {rep.count('WARN')} · SKIP {rep.count('SKIP')}")
        for code, part in (("K1", "hash chain"), ("K1", "recorder"), ("K5", "ts_utc ทุกแถว"), ("K5", "adapter.tar.gz ตรง"),
                           ("K7", "predictions.jsonl: request_id"), ("K8", "c3"), ("K9", "answer = answer_from_raw"),
                           ("K10", "c3: capacity"), ("K10", "C4b"), ("K11", "8002 ภายใน"), ("K15", "20±5"),
                           ("RES", "ค่าล่าสุด"), ("SEC", "git (--repo)"), ("SUB", "README header"), ("K12", "≤ 1%"),
                           ("SIZE", "GIF")):
            expect("ปกติ", rep, code, "PASS", part)

        def mutate(name, fn, code, status="FAIL", part="", **kw):
            d = Path(td) / name
            shutil.copytree(base, d, symlinks=True)
            fx2 = {k: (d / Path(v).relative_to(base) if isinstance(v, Path) else v) for k, v in fx.items()}
            fn(fx2)
            expect(name, run(args_for(fx2, **kw), quiet=True), code, status, part)

        def drop_line(p, idx=0):
            ls = p.read_text().splitlines(True)
            del ls[idx]
            p.write_text("".join(ls))

        def edit_json_line(p, idx, fn):
            ls = p.read_text().splitlines()
            o = json.loads(ls[idx])
            fn(o)
            ls[idx] = json.dumps(o, separators=(",", ":"), ensure_ascii=False)
            p.write_text("\n".join(ls) + "\n")
        print("== mutation (คาด FAIL ตามข้อ)")
        mutate("k9_missing_line", lambda f: drop_line(f["results"] / "quality/predictions.jsonl"), "K9", part="predictions.jsonl จำนวน")
        mutate("k9_answer_edit", lambda f: edit_json_line(f["results"] / "quality/predictions.jsonl", 1,
                                                          lambda o: o["answer"].__setitem__("conf_pct", 1)), "K9", part="answer = answer_from_raw")
        mutate("k1_chain", lambda f: edit_json_line(f["evidence"] / "evidence/live/heartbeat.jsonl", 3,
                                                    lambda o: o.__setitem__("phase", "x")), "K1", part="hash chain")
        mutate("k10_capacity", lambda f: (lambda p: p.write_text(p.read_text().replace('"capacity": 4', '"capacity": 8')))(
            f["results"] / "serving/summary.json"), "K10", part="c3: capacity")
        mutate("k7_upstream", lambda f: edit_json_line(f["results"] / "quality/baseline_predictions.jsonl", 0,
                                                       lambda o: o.__setitem__("x_upstream", "127.0.0.1:8002")), "K7", part="x_upstream")
        mutate("k7_missing", lambda f: drop_line(f["results"] / "serving/nginx_access.log", 0), "K7", part="1:1")
        mutate("k8_external", lambda f: (lambda p: p.write_text(p.read_text() + f"abc|1.0|10.0.0.5:8001|0|0|200|POST|/x|{DEFAULT_TAG}\n"))(
            f["results"] / "serving/nginx_access.log"), "K8", part="ทุกบรรทัด")
        mutate("k5_trainlog", lambda f: (lambda p: p.write_text(p.read_text() + f"{DEFAULT_TAG},2026-12-20T09:00:00.000Z,999,0,0.1,0.0002,1\n"))(
            f["results"] / "train/train-log.csv"), "K5", part="ts_utc ทุกแถว")
        mutate("res_modified", lambda f: (lambda p: p.write_text(p.read_text() + "\n"))(f["results"] / "serving/nginx_error.log"),
               "RES", part="ค่าล่าสุด")
        mutate("k5_asset", lambda f: (f["release"] / "adapter.tar.gz").write_bytes(b"other"), "K5", part="adapter.tar.gz ตรง")
        mutate("k2_tag", lambda f: edit_json_line(f["results"] / "quality/predictions.jsonl", 0,
                                                  lambda o: o.__setitem__("tag", "hw-3b-k7m2qx")), "K2", part="predictions.jsonl")
        mutate("sec_json", lambda f: (f["evidence"] / "evidence/live/vast_instance_end.json").write_text(
            json.dumps({"label": DEFAULT_TAG, "onstart": "export X=1"})), "SEC", part="vast_instance_end.json")
        mutate("k12_cost", lambda f: (f["results"] / "cost.md").write_text(
            "| instance id | ยอดรวม (USD) |\n|---|---|\n| 1234567 | 1.50 |\n"), "K12", part="≤ 1%")
        mutate("k15_frame", lambda f: _jpeg(f["evidence"] / "evidence/live/timelapse/frames/train_0002.jpg", b"changed"),
               "K15", part="sha256 ของทุกภาพ")
        mutate("size_frame", lambda f: (lambda p: p.write_bytes(p.read_bytes() + bytes(160 * KB)))(
            f["evidence"] / "evidence/live/timelapse/frames/train_0003.jpg"), "SIZE", part="timelapse ≤ 150 KB")
        mutate("readme", lambda f: (lambda p: p.write_text(p.read_text().replace("รหัสพนักงาน: E0001", "รหัสพนักงาน: E9999")))(
            f["repo"] / "README.md"), "SUB", part="README header")
        mutate("missing_summary", lambda f: (f["results"] / "serving/summary.json").unlink(), "K10", "SKIP", "summary.json ตรงกับ")
        mutate("missing_summary_final", lambda f: (f["results"] / "serving/summary.json").unlink(), "K10", "FAIL",
               "summary.json ตรงกับ", final=True)
        if fx["git"]:
            def add_secret(f):
                repo = f["repo"]
                env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
                       "GIT_COMMITTER_EMAIL": "t@t", "GIT_CONFIG_GLOBAL": os.devnull}
                fake = "gh" + "p_" + "Ab3dE5gH7jK9mN1pQ3sT5vX7zA9cE1gI3kM5"
                subprocess.run(["git", "-C", str(repo), "switch", "-q", "evidence-live"], check=True, env=env)
                (repo / "leak.txt").write_text(f"token={fake}\n")
                subprocess.run(["git", "-C", str(repo), "add", "leak.txt"], check=True, env=env)
                subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", "x"], check=True, env=env)
                subprocess.run(["git", "-C", str(repo), "rm", "-q", "leak.txt"], check=True, env=env)
                subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", "rm"], check=True, env=env)
                subprocess.run(["git", "-C", str(repo), "switch", "-q", "main"], check=True, env=env)
            mutate("sec_history", add_secret, "SEC", part="github_pat_")

            def add_env(f):
                repo = f["repo"]
                env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
                       "GIT_COMMITTER_EMAIL": "t@t", "GIT_CONFIG_GLOBAL": os.devnull}
                (repo / "vast_storage_state.json").write_text("{}")
                subprocess.run(["git", "-C", str(repo), "add", "vast_storage_state.json"], check=True, env=env)
                subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", "x"], check=True, env=env)
            mutate("sec_storage", add_env, "SEC", part=".env / *storage*.json")
        else:
            print("  - ไม่มี git: ข้าม mutation ของ git")
    print(f"\nselftest: {'ผ่าน' if not failures else 'ไม่ผ่าน ' + str(len(failures)) + ' ข้อ'}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
