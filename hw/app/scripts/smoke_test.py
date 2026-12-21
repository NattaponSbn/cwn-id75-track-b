#!/usr/bin/env python3
"""ShopSnap smoke test V1–V17 (mock mode) over HTTP + server-rendered HTML.

    cd hw/app
    cp .env.example .env && docker compose up -d --build
    python3 scripts/smoke_test.py --base http://127.0.0.1:3430
    # V17: BUG_MODE=1 docker compose up -d --force-recreate web
    python3 scripts/smoke_test.py --base http://127.0.0.1:3430 --expect-bugmode
    # no server needed: oracle table + generated JPG/PNG headers
    python3 scripts/smoke_test.py --self-test

Python standard library only.  Every check prints PASS/FAIL; the exit code is the number of
FAIL lines.  Lines marked INFO are reported but never counted.  Each section starts with
POST /api/test/reset, so never point this at a system holding real data.

Assertions read the same things the instructor's Playwright suite reads: `data-testid`
elements and their `data-*` attributes in the HTML of /results /report /telemetry /submit
/login, HTTP status codes, `Retry-After`, the CSV export and hw/app/logs/nginx_access.log.
Expected values: spec/04 §4–§5 §9 (boundary table) · docs/TEST-DATA.md §1–§14 · spec/README
"ข้อกำหนดของเว็บเพื่อการตรวจ".  Batch submission goes to POST /api/submit (multipart field
`files`, field `urgent`) — the endpoint behind `submit-send`.  The override uses
POST /api/override {itemId,status,reason} — the endpoint behind `override-submit`; the item id
comes from GET /api/results, the list the results table polls.

Test images (no Pillow needed): mock answers come from the file name `k<หมวด>_f<conf>_d<L>`
(A Apparel · C Accessories · F Footwear · P Personal Care · other names = kA_f90_d100), but
S (short side, R4) comes from the real JPG/PNG header, so every upload is a real image of the
size under test.  TEST-DATA keeps the same name in folders s49/ s50/ s51/ s49l/ s50l/; only the
base name is uploaded, so here the size goes into a suffix the mock ignores:
`s49/kA_f90_d100.jpg` → upload `kA_f90_d100_px49x80.jpg` (49 × 80).  Default size 60 × 80.

--expect-bugmode flips the expectation only at the three boundary points of the hidden bug
list (R1 conf_pct=80 · R4 S=50 · G6 P+n=200); every other check keeps the normal expectation.
The summary lists which rules deviate from the specification (must be exactly R1 R4 G6).
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import struct
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
import zlib
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser

TAG = "hw-75b-7fhuqx"
PASSWORD = "Hw-test-pass"
ACCOUNTS = {
    "staff1": ("staff", "U1"),
    "staff2": ("staff", "U2"),
    "reviewer1": ("reviewer", None),
    "admin1": ("admin", None),
}
SESSION_COOKIE = "cc_session"
FINAL = {"OK", "WARN", "ALERT", "INVALID", "ERROR"}
APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUG_RULES = {"R1", "R4", "G6"}
SECTIONS = [f"V{i}" for i in range(1, 18)]
RED_BELOW = 75.0  # G10 · spec/04 §5

# ---------------------------------------------------------------------------
# test images (stdlib only) — real JPG/PNG of any size; the web reads S from the header
# ---------------------------------------------------------------------------
DEFAULT_DIMS = (60, 80)
FOLDER_DIMS = {"s49": (49, 80), "s50": (50, 80), "s51": (51, 80), "s60": (60, 80),
               "s49l": (80, 49), "s50l": (80, 50)}
PX_RE = re.compile(r"_px(\d+)x(\d+)")


def _png_chunk(kind: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)


def make_png(w: int, h: int) -> bytes:
    """RGB PNG w × h · same deterministic gradient as TEST-DATA §16."""
    rows = []
    for y in range(h):
        row = bytearray(b"\x00")
        for x in range(w):
            row += bytes(((x * 5) % 256, (y * 3) % 256, ((x + y) * 2) % 256))
        rows.append(bytes(row))
    return (b"\x89PNG\r\n\x1a\n" + _png_chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + _png_chunk(b"IDAT", zlib.compress(b"".join(rows))) + _png_chunk(b"IEND", b""))


def make_jpeg(w: int, h: int) -> bytes:
    """Baseline grayscale JPEG w × h (uniform mid-grey), decodable by any decoder.

    One component, 8 × 8 MCUs; both Huffman tables hold a single 1-bit code "0" (DC category 0 ·
    AC EOB) so every block is the two bits "00" and the scan never contains 0xFF."""
    seg = lambda marker, body: b"\xff" + bytes([marker]) + struct.pack(">H", len(body) + 2) + body  # noqa: E731
    one_code = bytes([1] + [0] * 15) + b"\x00"  # BITS: one code of length 1 · HUFFVAL: [0]
    blocks = math.ceil(w / 8) * math.ceil(h / 8)
    nbits = 2 * blocks
    scan = bytearray(b"\x00" * (nbits // 8))
    if nbits % 8:
        scan.append((1 << (8 - nbits % 8)) - 1)  # pad the last byte with 1-bits
    return (b"\xff\xd8"
            + seg(0xE0, b"JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00")
            + seg(0xDB, b"\x00" + b"\x01" * 64)
            + seg(0xC0, struct.pack(">BHHB", 8, h, w, 1) + b"\x01\x11\x00")
            + seg(0xC4, b"\x00" + one_code + b"\x10" + one_code)
            + seg(0xDA, b"\x01\x01\x00\x00\x3f\x00")
            + bytes(scan) + b"\xff\xd9")


def pad_png_to(data: bytes, total: int) -> bytes:
    """Insert a safe ancillary chunk `prVt` before IEND so the file is exactly `total` bytes (TEST-DATA §16)."""
    at = data.rfind(b"IEND") - 4
    need = total - len(data) - 12
    assert need >= 0, (len(data), total)
    out = data[:at] + _png_chunk(b"prVt", b"\x00" * need) + data[at:]
    assert len(out) == total
    return out


OTHER = {
    ".gif": b"GIF89a\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00\xff\xff\xff!\xf9\x04\x01\x00\x00\x00\x00,"
            b"\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02D\x01\x00;",
    ".webp": b"RIFF\x1a\x00\x00\x00WEBPVP8L\x0d\x00\x00\x00/\x00\x00\x00\x10\x07\x10\x11\x11\x88\x88\xfe\x07\x00",
    ".pdf": b"%PDF-1.4\n%%EOF\n",
}
MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif",
        ".webp": "image/webp", ".pdf": "application/pdf"}
_IMG_CACHE: dict[tuple[str, int, int], bytes] = {}


def dims_of(name: str) -> tuple[int, int]:
    """(width, height) of the image uploaded under `name` (suffix `_px<W>x<H>`, else 60 × 80)."""
    m = PX_RE.search(name)
    return (int(m.group(1)), int(m.group(2))) if m else DEFAULT_DIMS


def upload_name(fixture: str) -> str:
    """TEST-DATA fixture path → unique base name: `s49/kA_f90_d100.jpg` → `kA_f90_d100_px49x80.jpg`."""
    folder, _, base = fixture.rpartition("/")
    if folder not in FOLDER_DIMS or FOLDER_DIMS[folder] == DEFAULT_DIMS:
        return base
    stem, ext = os.path.splitext(base)
    w, h = FOLDER_DIMS[folder]
    return f"{stem}_px{w}x{h}{ext}"


def file_bytes(name: str, size: int | None = None) -> tuple[bytes, str]:
    ext = os.path.splitext(name)[1].lower()
    mime = MIME.get(ext, "application/octet-stream")
    if ext in (".png", ".jpg", ".jpeg"):
        w, h = dims_of(name)
        key = (ext, w, h)
        if key not in _IMG_CACHE:
            _IMG_CACHE[key] = make_png(w, h) if ext == ".png" else make_jpeg(w, h)
        data = _IMG_CACHE[key]
        if size is not None:
            if ext == ".png":
                data = pad_png_to(data, size)
            else:
                data = data + b"\x00" * (size - len(data))  # zero padding after EOI
    else:
        data = OTHER.get(ext, b"x")
    if size is not None:
        assert len(data) == size, (name, len(data), size)
    return data, mime


def header_short_side(b: bytes) -> int | None:
    """Same header walk as web/app/api/submit/route.ts imageShortSide (used by --self-test)."""
    w = h = 0
    if len(b) >= 24 and b[:8] == b"\x89PNG\r\n\x1a\n" and b[12:16] == b"IHDR":
        w, h = struct.unpack(">II", b[16:24])
    elif len(b) >= 4 and b[0] == 0xFF and b[1] == 0xD8:
        i = 2
        while i + 4 <= len(b):
            if b[i] != 0xFF:
                i += 1
                continue
            m = b[i + 1]
            if m == 0xFF:
                i += 1
                continue
            if m in (0xD8, 0x01) or 0xD0 <= m <= 0xD7:
                i += 2
                continue
            if m in (0xD9, 0xDA):
                break
            ln = struct.unpack(">H", b[i + 2:i + 4])[0]
            if ln < 2:
                break
            if 0xC0 <= m <= 0xCF and m not in (0xC4, 0xC8, 0xCC):
                if i + 9 > len(b):
                    break
                h, w = struct.unpack(">HH", b[i + 5:i + 9])
                break
            i += 2 + ln
    s = min(w, h)
    return s if s > 0 else None


# ---------------------------------------------------------------------------
# oracle for R1–R4 + G7 (spec/04 §5) — mirrors the mock's name parsing (spec/04 §4 · mock-ai/app.py)
# ---------------------------------------------------------------------------
NAME_RE = re.compile(r"^k([ACFP])_f(\d{1,3})_d(\d{1,4})")
CATEGORIES = {"A": "Apparel", "C": "Accessories", "F": "Footwear", "P": "Personal Care"}
MOCK_GENDER, MOCK_COLOUR = "Unisex", "Black"
RANK = {"OK": 0, "WARN": 1, "ALERT": 2, "INVALID": 3}


def spec_of(name: str) -> tuple[str, int, int]:
    """(category, conf_pct, L) the mock answers for an uploaded file name."""
    stem = name.replace("\\", "/").rsplit("/", 1)[-1]
    if "." in stem[1:]:
        stem = stem.rsplit(".", 1)[0]
    m = NAME_RE.match(stem)
    if m and 0 <= int(m.group(2)) <= 100:
        return CATEGORIES[m.group(1)], int(m.group(2)), int(m.group(3))
    return "Apparel", 90, 100


def worse(a: str, b: str) -> str:
    return a if RANK[a] >= RANK[b] else b


def rule_status(category: str, conf: int, length: int, side: int, bug_r1: bool = False, bug_r4: bool = False) -> str:
    """R4 → INVALID · R1 conf ≥ 80 OK · 50–79 WARN · < 50 ALERT · R2 L<20|L>200 ≥ WARN · R3 Personal Care ≥ WARN."""
    if side < 50 or (bug_r4 and side == 50):
        return "INVALID"
    st = "OK" if (conf > 80 if bug_r1 else conf >= 80) else "WARN" if conf >= 50 else "ALERT"
    if length < 20 or length > 200:
        st = worse(st, "WARN")
    if category.strip().lower() == "personal care":
        st = worse(st, "WARN")
    return st


def expected_status(name: str, bug_r1: bool = False, bug_r4: bool = False) -> str:
    cat, conf, length = spec_of(name)
    return rule_status(cat, conf, length, min(dims_of(name)), bug_r1, bug_r4)


# TEST-DATA §1–§6 · spec/04 §9: (TC id, V, rule, fixture (TEST-DATA path), expected status with BUG_MODE=0)
STATUS_CASES = [
    ("TC-R1-1", "V2", "R1", "kA_f49_d100.jpg", "ALERT"),
    ("TC-R1-2", "V2", "R1", "kA_f50_d100.jpg", "WARN"),
    ("TC-R1-3", "V2", "R1", "kA_f51_d100.jpg", "WARN"),
    ("TC-R1-4", "V2", "R1", "kA_f79_d100.jpg", "WARN"),
    ("TC-R1-5", "V2", "R1", "kA_f80_d100.jpg", "OK"),
    ("TC-R1-6", "V2", "R1", "kA_f81_d100.jpg", "OK"),
    ("TC-R1-x0", "V2", "R1", "kA_f0_d100.jpg", "ALERT"),
    ("TC-R1-x100", "V2", "R1", "kA_f100_d100.jpg", "OK"),
    ("TC-R2-1", "V3", "R2", "kA_f90_d19.jpg", "WARN"),
    ("TC-R2-2", "V3", "R2", "kA_f90_d20.jpg", "OK"),
    ("TC-R2-3", "V3", "R2", "kA_f90_d21.jpg", "OK"),
    ("TC-R2-4", "V3", "R2", "kA_f90_d199.jpg", "OK"),
    ("TC-R2-5", "V3", "R2", "kA_f90_d200.jpg", "OK"),
    ("TC-R2-6", "V3", "R2", "kA_f90_d201.jpg", "WARN"),
    ("TC-R2-x0", "V3", "R2", "kA_f90_d0.jpg", "WARN"),
    ("TC-R3-1", "V4", "R3", "kP_f90_d100.jpg", "WARN"),
    ("TC-R3-2", "V4", "R3", "kA_f90_d100.jpg", "OK"),
    ("TC-R3-3", "V4", "R3", "kC_f90_d100.jpg", "OK"),
    ("TC-R3-4", "V4", "R3", "kF_f90_d100.jpg", "OK"),
    ("TC-R4-1", "V5", "R4", "s49/kA_f90_d100.jpg", "INVALID"),
    ("TC-R4-2", "V5", "R4", "s50/kA_f90_d100.jpg", "OK"),
    ("TC-R4-3", "V5", "R4", "s51/kA_f90_d100.jpg", "OK"),
    ("TC-R4-4", "V5", "R4", "s49l/kA_f90_d100.jpg", "INVALID"),
    ("TC-R4-5", "V5", "R4", "s50l/kA_f90_d100.jpg", "OK"),
    ("TC-R4-6", "V5", "R4", "s49/kA_f90_d100.png", "INVALID"),
    ("TC-PRI-1", "V6", "G7", "kP_f40_d100.jpg", "ALERT"),
    ("TC-PRI-2", "V6", "G7", "s49/kA_f40_d100.jpg", "INVALID"),
    ("TC-PRI-3", "V6", "G7", "kP_f90_d19.jpg", "WARN"),
    ("TC-PRI-4", "V6", "G7", "kA_f60_d201.jpg", "WARN"),
    ("TC-PRI-5", "V6", "G7", "kA_f49_d19.jpg", "ALERT"),
    ("TC-PRI-6", "V6", "G7", "s49/kP_f40_d19.jpg", "INVALID"),
    ("TC-MOCK-1", "V1", "—", "shirt.jpg", "OK"),
    ("TC-MOCK-2", "V1", "—", "kA_f90_d100_a.jpg", "OK"),
    ("TC-MOCK-3", "V1", "—", "kA_f90_d100.png", "OK"),
]
for _tc, _v, _r, _f, _want in STATUS_CASES:  # the oracle must agree with the hand-checked table
    assert expected_status(upload_name(_f)) == _want, (_tc, _f)
# the three hidden bugs flip exactly TC-R1-5 · TC-R4-2 · TC-R4-5 (G6 is checked in V11)
assert {c[0] for c in STATUS_CASES
        if expected_status(upload_name(c[3]), True, True) != c[4]} == {"TC-R1-5", "TC-R4-2", "TC-R4-5"}


# ---------------------------------------------------------------------------
# HTTP + HTML helpers
# ---------------------------------------------------------------------------
class Response:
    def __init__(self, status: int, headers, body: bytes):
        self.status, self.headers, self.body = status, headers, body

    @property
    def text(self) -> str:
        return self.body.decode("utf-8", "replace")

    def json(self):
        try:
            return json.loads(self.text)
        except ValueError:
            return None

    @property
    def location(self) -> str:
        return (self.headers.get("Location") or "") if self.headers else ""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):  # surface 3xx to the caller
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


def http(base: str, method: str, path: str, *, body=None, headers=None, cookie=None, timeout=60) -> Response:
    headers = dict(headers or {})
    if cookie:
        headers["Cookie"] = cookie
    if isinstance(body, (dict, list)):
        body = json.dumps(body).encode()
        headers.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(base + path, data=body, method=method, headers=headers)
    try:
        with _OPENER.open(req, timeout=timeout) as res:
            return Response(res.status, res.headers, res.read())
    except urllib.error.HTTPError as err:
        return Response(err.code, err.headers, err.read())
    except (urllib.error.URLError, OSError) as err:
        return Response(0, None, str(err).encode())


def multipart(files: list[tuple[str, bytes, str]], fields: dict[str, str]) -> tuple[bytes, dict]:
    boundary = "----ss" + uuid.uuid4().hex
    out = []
    for k, v in fields.items():
        out.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode())
    for name, data, mime in files:
        out.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"files\"; filename=\"{name}\"\r\n"
                   f"Content-Type: {mime}\r\n\r\n".encode() + data + b"\r\n")
    out.append(f"--{boundary}--\r\n".encode())
    return b"".join(out), {"Content-Type": f"multipart/form-data; boundary={boundary}"}


_VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}


class TestIds(HTMLParser):
    """Collects every element with data-testid: tag, attributes, text, nested testids."""

    def __init__(self, html: str):
        super().__init__(convert_charrefs=True)
        self.items: list[dict] = []
        self._stack: list[tuple[str, dict | None]] = []
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        a = {k: ("" if v is None else v) for k, v in attrs}
        rec = None
        if a.get("data-testid"):
            rec = {"testid": a["data-testid"], "tag": tag, "attrs": a, "text": "", "children": []}
            for _, parent in reversed(self._stack):
                if parent is not None:
                    parent["children"].append(rec["testid"])
                    break
            self.items.append(rec)
        if tag not in _VOID:
            self._stack.append((tag, rec))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in _VOID:
            self._stack.pop()

    def handle_endtag(self, tag):
        for i in range(len(self._stack) - 1, -1, -1):
            if self._stack[i][0] == tag:
                del self._stack[i:]
                break

    def handle_data(self, data):
        for _, rec in self._stack:
            if rec is not None:
                rec["text"] += data

    def all(self, testid: str) -> list[dict]:
        return [x for x in self.items if x["testid"] == testid]


def bangkok_today() -> str:
    return datetime.now(timezone(timedelta(hours=7))).strftime("%Y-%m-%d")


def retry_after_expected(p: int, n: int) -> int:
    return max(60, math.ceil(max(0, p + n - 200) / 8) * 60)


def ok_rate(ok: int, warn: int, alert: int) -> str:
    """G9 half-up to 1 decimal in integer arithmetic (TEST-DATA §15.3)."""
    d = ok + warn + alert
    return "NA" if d == 0 else f"{(2000 * ok + d) // (2 * d) / 10:.1f}"


def red_of(rate: str) -> str:
    return "red" if rate != "NA" and float(rate) < RED_BELOW else "none"


def short(name: str) -> str:
    return os.path.splitext(name)[0].rsplit("_", 1)[-1]


# ---------------------------------------------------------------------------
# the test run
# ---------------------------------------------------------------------------
class Smoke:
    def __init__(self, args):
        self.a = args
        self.base = args.base.rstrip("/")
        self.bug = args.expect_bugmode
        self.failures = 0
        self.fail_lines: list[str] = []
        self.deviations: dict[str, list[str]] = {}  # rule → checks whose result differs from the spec
        self.cookies: dict[str, str | None] = {}

    # -- reporting ---------------------------------------------------------
    def check(self, vid: str, name: str, ok: bool, detail: str = "") -> bool:
        line = f"{'PASS' if ok else 'FAIL'}  {vid:<4} {name}{('  · ' + detail) if detail else ''}"
        print(line, flush=True)
        if not ok:
            self.failures += 1
            self.fail_lines.append(line)
        return ok

    def info(self, vid: str, name: str, detail: str = "") -> None:
        print(f"INFO  {vid:<4} {name}{('  · ' + detail) if detail else ''}", flush=True)

    def deviate(self, rule: str, what: str) -> None:
        self.deviations.setdefault(rule, []).append(what)

    def check_value(self, vid: str, rule: str, name: str, actual, correct, buggy, detail: str = "") -> bool:
        """Bug-aware check: expectation = buggy value under --expect-bugmode, else the spec value."""
        expected = buggy if self.bug else correct
        if actual != correct:
            self.deviate(rule, name)
        mark = " [จุดบั๊ก]" if correct != buggy else ""
        return self.check(vid, f"{name}{mark}", actual == expected,
                          f"ได้ {actual} · คาด {expected}" + (f" · {detail}" if detail else ""))

    def check_status(self, vid: str, rule: str, label: str, name: str, row: dict | None) -> bool:
        correct = expected_status(name)
        buggy = expected_status(name, True, True)
        if correct != buggy:  # the only places where the two modes differ: R1 conf=80 · R4 S=50
            rule = "R1" if expected_status(name, bug_r1=True) != correct else "R4"
        actual = (row or {}).get("data-status", "<ไม่มีแถว>")
        cat, conf, length = spec_of(name)
        w, h = dims_of(name)
        return self.check_value(vid, rule, f"{label} → data-status", actual, correct, buggy,
                                f"{cat} conf={conf} L={length} ภาพ {w}×{h} S={min(w, h)}")

    def check_answer_cols(self, vid: str, names: list[str], rows: dict) -> bool:
        """data-category/gender/colour/conf-pct/desc-len of every non-ERROR row = the mock's answer."""
        bad = []
        for n in names:
            row = rows.get(n, {})
            if row.get("data-status") == "ERROR":
                continue
            cat, conf, length = spec_of(n)
            want = {"data-category": cat, "data-gender": MOCK_GENDER, "data-colour": MOCK_COLOUR,
                    "data-conf-pct": str(conf), "data-desc-len": str(min(length, 2000))}
            got = {k: row.get(k) for k in want}
            if got != want:
                bad.append(f"{n}: {got}")
        return self.check(vid, f"result-row {len(names)} แถว: data-category data-gender data-colour "
                               "data-conf-pct data-desc-len ตรงคำตอบ mock (conf_pct จาก logprobs)",
                          not bad, " | ".join(bad[:3]))

    # -- HTTP wrappers -----------------------------------------------------
    def req(self, method, path, *, user=None, **kw) -> Response:
        if "cookie" not in kw:
            kw["cookie"] = self.cookies.get(user) if user else None
        return http(self.base, method, path, timeout=self.a.http_timeout, **kw)

    def test_api(self, path: str, body: dict) -> Response:
        return self.req("POST", path, body=body, headers={"X-Test-Key": self.a.test_key})

    def reset(self, vid: str) -> bool:
        r = self.test_api("/api/test/reset", {})
        return r.status == 200 or self.check(vid, "POST /api/test/reset → 200", False, f"HTTP {r.status} {r.text[:120]}")

    def pause(self, vid: str, paused: bool) -> bool:
        r = self.test_api("/api/test/dispatcher", {"paused": paused})
        return r.status == 200 or self.check(vid, f"POST /api/test/dispatcher paused={paused} → 200", False,
                                             f"HTTP {r.status} {r.text[:120]}")

    def login(self, username: str, password: str) -> tuple[Response, str | None]:
        r = self.req("POST", "/api/auth/login", body={"username": username, "password": password})
        cookie = None
        for sc in (r.headers.get_all("Set-Cookie") or []) if r.headers else []:
            first = sc.split(";", 1)[0]
            if first.startswith(SESSION_COOKIE + "=") and len(first) > len(SESSION_COOKIE) + 1:
                cookie = first
        return r, cookie

    def submit(self, user: str, names: list[str], urgent: bool = False, sizes: dict | None = None,
               raw: dict | None = None) -> Response:
        """`sizes`: exact byte size per name · `raw`: exact bytes per name (wrong-type fixtures)."""
        files = []
        for n in names:
            if raw and n in raw:
                files.append((n, raw[n], MIME.get(os.path.splitext(n)[1].lower(), "application/octet-stream")))
            else:
                files.append((n, *file_bytes(n, (sizes or {}).get(n))))
        body, headers = multipart(files, {"urgent": "true" if urgent else "false"})
        return self.req("POST", "/api/submit", user=user, body=body, headers=headers)

    def submit_ok(self, vid: str, user: str, names: list[str], urgent: bool = False) -> bool:
        """Submit in chunks of ≤ 30 (setup step: only failures are reported)."""
        for i in range(0, len(names), 30):
            chunk = names[i:i + 30]
            r = self.submit(user, chunk, urgent)
            if r.status != 201:
                return self.check(vid, f"ส่งชุด {len(chunk)} รูป ({chunk[0]}…) → 201", False,
                                  f"HTTP {r.status} {r.text[:160]}")
        return True

    def page(self, user: str | None, path: str) -> tuple[Response, TestIds]:
        r = self.req("GET", path, user=user)
        return r, TestIds(r.text if r.status == 200 else "")

    def rows(self, user: str) -> dict[str, dict]:
        """/results as `user` → data-item → attributes (+ has_override)."""
        _, doc = self.page(user, "/results")
        out = {}
        for row in doc.all("result-row"):
            a = dict(row["attrs"])
            a["has_override"] = "override-open" in row["children"]
            out[a.get("data-item", "")] = a
        return out

    def row_count(self, user: str) -> int:
        _, doc = self.page(user, "/results")
        return len(doc.all("result-row"))

    def wait_final(self, user: str, names: list[str], timeout: float | None = None) -> tuple[dict, float]:
        t0 = time.monotonic()
        deadline = t0 + (timeout or self.a.timeout)
        rows: dict = {}
        while True:
            rows = self.rows(user)
            if all(rows.get(n, {}).get("data-status") in FINAL for n in names):
                break
            if time.monotonic() > deadline:
                break
            time.sleep(0.5)
        return rows, time.monotonic() - t0

    def telemetry(self) -> tuple[int | None, list[dict]]:
        _, doc = self.page("admin1", "/telemetry")
        pend = doc.all("telemetry-pending")
        try:
            p = int(pend[0]["text"].strip()) if pend else None
        except ValueError:
            p = None
        return p, [x["attrs"] for x in doc.all("upstream-row")]

    def pending(self) -> int | None:
        return self.telemetry()[0]

    def report(self, date: str | None = None) -> tuple[dict[str, dict], TestIds]:
        _, doc = self.page("reviewer1", "/report" + (f"?date={date}" if date else ""))
        return {x["attrs"].get("data-unit", ""): x["attrs"] for x in doc.all("report-row")}, doc

    def item_ids(self) -> dict[str, str]:
        body = self.req("GET", "/api/results", user="reviewer1").json() or {}
        rows = body.get("rows", body) if isinstance(body, dict) else body
        return {r.get("filename"): r.get("id") for r in rows or [] if isinstance(r, dict)}

    def override(self, user: str, item_id: str, status: str, reason: str) -> Response:
        return self.req("POST", "/api/override", user=user,
                        body={"itemId": item_id, "status": status, "reason": reason})

    def denied(self, r: Response, doc: TestIds, testid: str) -> bool:
        return (r.status == 403 or (r.status in (302, 303, 307, 308) and "/login" in r.location)) \
            and not doc.all(testid)

    # =======================================================================
    def v1(self):
        v = "V1"
        # health (poll up to --wait-health seconds; V1 needs 200 {"status":"ok"} within 600 s)
        t0 = time.monotonic()
        while True:
            r = self.req("GET", "/api/health")
            if r.status == 200 or time.monotonic() - t0 > self.a.wait_health:
                break
            time.sleep(2)
        body = r.json() or {}
        self.check(v, 'GET /api/health → 200 {"status":"ok"}', r.status == 200 and body.get("status") == "ok",
                   f"HTTP {r.status} {r.text[:80]} · รอ {time.monotonic() - t0:.1f} วินาที")
        if r.status != 200:
            return False

        # login page testids
        r, doc = self.page(None, "/login")
        have = {x["testid"] for x in doc.items}
        self.check(v, "/login มี login-username · login-password · login-submit",
                   r.status == 200 and {"login-username", "login-password", "login-submit"} <= have, f"HTTP {r.status}")

        # 4 accounts
        for user, (role, unit) in ACCOUNTS.items():
            res, cookie = self.login(user, PASSWORD)
            me = self.req("GET", "/api/auth/me", cookie=cookie).json() if cookie else None
            me = me or {}
            self.cookies[user] = cookie
            self.check(v, f"login {user} / {PASSWORD} → role {role}" + (f" · unit {unit}" if unit else ""),
                       res.status == 200 and cookie is not None and me.get("role") == role and me.get("unit") == unit,
                       f"HTTP {res.status} me={me}")
        res, cookie = self.login("staff1", "wrong-pass")
        self.check(v, "login staff1 / wrong-pass → 401 ไม่มี cookie (TC-AUTH-2)",
                   res.status == 401 and cookie is None, f"HTTP {res.status}")
        if res.status == 401:
            self.info(v, "login-error แสดงฝั่ง client หลังได้ 401 (หน้า /login เป็น client component)")

        # build-stamp on every page (exactly one element: Playwright getByTestId is strict)
        for user, path in ((None, "/login"), ("staff1", "/submit"), ("staff1", "/results"),
                           ("reviewer1", "/report"), ("admin1", "/telemetry")):
            r, doc = self.page(user, path)
            stamps = doc.all("build-stamp")
            txt = stamps[0]["text"].strip() if stamps else ""
            self.check(v, f"{path} ({user or 'anon'}) มี build-stamp 1 ชิ้น แสดง {TAG} · mock · เวลา UTC",
                       r.status == 200 and len(stamps) == 1 and TAG in txt and "mock" in txt
                       and bool(re.search(r"\d{4}-\d\d-\d\dT\d\d:\d\d", txt)),
                       f"HTTP {r.status} · พบ {len(stamps)} ชิ้น · {txt[:80]!r}")

        # submit page testids
        r, doc = self.page("staff1", "/submit")
        f = doc.all("submit-files")
        u = doc.all("submit-urgent")
        self.check(v, "/submit มี submit-files (file multiple) · submit-urgent (checkbox) · submit-send · submit-error",
                   bool(f) and f[0]["attrs"].get("type") == "file" and "multiple" in f[0]["attrs"]
                   and bool(u) and u[0]["attrs"].get("type") == "checkbox"
                   and bool(doc.all("submit-send")) and bool(doc.all("submit-error")), f"HTTP {r.status}")

        # TC-MOCK-1..3 → OK and the row attributes
        if not self.reset(v):
            return False
        cases = [c for c in STATUS_CASES if c[1] == v]
        names = [upload_name(c[3]) for c in cases]
        if not self.submit_ok(v, "staff1", names):
            return False
        rows, took = self.wait_final("staff1", names)
        for tc, vid, rule, fixture, _ in cases:
            self.check_status(v, rule, f"{tc} {fixture}", upload_name(fixture), rows.get(upload_name(fixture)))
        self.check_answer_cols(v, names, rows)
        row = rows.get("shirt.jpg", {})
        self.check(v, "result-row มี data-item data-unit=U1 data-urgent=false data-original-status data-seq "
                      "data-attempts=1 data-upstream data-request-id",
                   row.get("data-unit") == "U1" and row.get("data-urgent") == "false"
                   and row.get("data-original-status") == "OK" and row.get("data-seq", "").isdigit()
                   and row.get("data-attempts") == "1" and bool(row.get("data-upstream"))
                   and bool(row.get("data-request-id")),
                   json.dumps({k: row.get(k) for k in ("data-unit", "data-urgent", "data-original-status", "data-seq",
                                                      "data-attempts", "data-upstream", "data-request-id")})
                   + f" · {took:.1f} วินาที")
        return True

    # V2–V6 share one batch of boundary/priority files (31 files → 2 chunks)
    def v2_v6(self, wanted: set[str]):
        cases = [c for c in STATUS_CASES if c[1] in wanted]
        if not cases:
            return
        v = cases[0][1]
        print(f"--- {' '.join(sorted(wanted, key=lambda s: int(s[1:])))}", flush=True)
        if not self.reset(v):
            return
        names = [upload_name(c[3]) for c in cases]
        if not self.submit_ok(v, "staff1", names):
            return
        rows, took = self.wait_final("staff1", names)
        for tc, vid, rule, fixture, _ in cases:
            name = upload_name(fixture)
            label = f"{tc} {fixture}" + (f" (อัปโหลดเป็น {name})" if name != fixture else "")
            self.check_status(vid, rule, label, name, rows.get(name))
        for vid in sorted({c[1] for c in cases}, key=lambda s: int(s[1:])):
            self.check_answer_cols(vid, [upload_name(c[3]) for c in cases if c[1] == vid], rows)

    def v7(self):
        v = "V7"
        if not self.reset(v):
            return

        def accepted(label: str, names: list[str], sizes=None):
            before = self.row_count("staff1")
            r = self.submit("staff1", names, sizes=sizes)
            rows = self.rows("staff1")
            self.check(v, f"{label} → 201 · +{len(names)} result-row",
                       r.status == 201 and all(n in rows for n in names) and len(rows) == before + len(names),
                       f"HTTP {r.status} · แถว {before}→{len(rows)}")
            return r.status == 201

        def rejected(label: str, names: list[str], sizes=None, raw=None):
            before = self.row_count("staff1")
            r = self.submit("staff1", names, sizes=sizes, raw=raw)
            after = self.rows("staff1")
            err = (r.json() or {}).get("error") if r.status else None
            self.check(v, f"{label} → ปฏิเสธทั้งชุด · มีข้อความ submit-error · 0 แถวใหม่",
                       400 <= r.status < 500 and r.status != 429 and bool(err) and len(after) == before
                       and not any(n in after for n in names), f"HTTP {r.status} · {err!r} · แถว {before}→{len(after)}")

        rejected("TC-G1-1 ชุด 0 รูป", [])
        if accepted("TC-G1-2 ชุด 1 รูป", ["kA_f90_d100_g1a01.jpg"]):
            rows, took = self.wait_final("staff1", ["kA_f90_d100_g1a01.jpg"])
            self.check(v, "TC-G1-2 รายการเดียวได้ OK", rows.get("kA_f90_d100_g1a01.jpg", {}).get("data-status") == "OK",
                       f"{rows.get('kA_f90_d100_g1a01.jpg', {}).get('data-status')} · {took:.1f} วินาที")
        accepted("TC-G1-3 ชุด 29 รูป", [f"kA_f90_d100_g1b{i:02d}.jpg" for i in range(1, 30)])
        accepted("TC-G1-4 ชุด 30 รูป", [f"kA_f90_d100_g1c{i:02d}.jpg" for i in range(1, 31)])
        rejected("TC-G1-5 ชุด 31 รูป", [f"kA_f90_d100_g1d{i:02d}.jpg" for i in range(1, 32)])
        accepted("TC-G2-1 PNG 5,242,879 ไบต์", ["kA_f90_d100_a.png"], {"kA_f90_d100_a.png": 5242879})
        accepted("TC-G2-2 PNG 5,242,880 ไบต์", ["kA_f90_d100_b.png"], {"kA_f90_d100_b.png": 5242880})
        rejected("TC-G2-3 PNG 5,242,881 ไบต์", ["kA_f90_d100_c.png"], {"kA_f90_d100_c.png": 5242881})
        rejected("TC-G2-4 ชุด 2 รูปถูกต้อง + anim.gif (2 รูปก็ไม่ถูกบันทึก)",
                 ["kA_f90_d100_g24a.jpg", "kA_f90_d100_g24b.jpg", "anim.gif"])
        rejected("TC-G2-5 pic.webp", ["pic.webp"])
        rejected("TC-G2-6 fake.jpg (ข้อความ hello)", ["fake.jpg"], raw={"fake.jpg": b"hello"})
        rejected("TC-G2-7 empty.png (0 ไบต์)", ["empty.png"], raw={"empty.png": b""})
        rejected("TC-G2-8 doc.pdf", ["doc.pdf"])
        rejected("TC-G2-9 kA_f90_d100.jpg + PNG 5,242,881 ไบต์ (ไฟล์แรกก็ไม่ถูกบันทึก)",
                 ["kA_f90_d100_g29.jpg", "kA_f90_d100_g29c.png"], {"kA_f90_d100_g29c.png": 5242881})
        accepted("TC-MOCK-3 PNG 60×80", ["kA_f90_d100_g2png.png"])

    def v8(self):
        v = "V8"
        if not self.reset(v):
            return
        for k in (4, 5):
            names = [f"kA_f90_d100_urg{k}_{i}.jpg" for i in range(1, k + 1)]
            r = self.submit("staff1", names, urgent=True)
            rows = self.rows("staff1")
            self.check(v, f"TC-G3-{k - 3} ชุดด่วน {k} รูป → 201 · ทุกแถว data-urgent=true",
                       r.status == 201 and all(rows.get(n, {}).get("data-urgent") == "true" for n in names),
                       f"HTTP {r.status} · {[rows.get(n, {}).get('data-urgent') for n in names]}")
        names = [f"kA_f90_d100_urg6_{i}.jpg" for i in range(1, 7)]
        before = self.row_count("staff1")
        r = self.submit("staff1", names, urgent=True)
        after = self.rows("staff1")
        self.check(v, "TC-G3-3 ชุดด่วน 6 รูป → ปฏิเสธ · submit-error · 0 แถวใหม่",
                   400 <= r.status < 500 and bool((r.json() or {}).get("error")) and len(after) == before
                   and not any(n in after for n in names), f"HTTP {r.status} · แถว {before}→{len(after)}")
        names = [f"kA_f90_d100_nrm6_{i}.jpg" for i in range(1, 7)]
        r = self.submit("staff1", names, urgent=False)
        rows = self.rows("staff1")
        self.check(v, "TC-G3-4 ชุดปกติ 6 รูป → 201 · data-urgent=false",
                   r.status == 201 and all(rows.get(n, {}).get("data-urgent") == "false" for n in names),
                   f"HTTP {r.status}")

    def _seq_order(self, rows: dict, names: list[str]) -> list[str] | None:
        try:
            pairs = sorted((int(rows[n]["data-seq"]), n) for n in names)
        except (KeyError, ValueError):
            return None
        return [n for _, n in pairs] if [s for s, _ in pairs] == list(range(1, len(names) + 1)) else None

    def _g4(self, v: str, label: str, plan: list[tuple[list[str], bool]], want: list[str]) -> list[str] | None:
        """reset → pause → submit `plan` in order → unpause → compare data-seq order with `want`."""
        if not (self.reset(v) and self.pause(v, True)):
            return None
        names = [n for chunk, _ in plan for n in chunk]
        if not all(self.submit_ok(v, "staff1", chunk, urgent) for chunk, urgent in plan):
            self.pause(v, False)
            return None
        rows = self.rows("staff1")
        self.check(v, f"{label}: ขณะหยุด Dispatcher แถวยังไม่มี data-seq",
                   all(rows.get(n, {}).get("data-seq", "x") == "" for n in names))
        if not self.pause(v, False):
            return None
        rows, _ = self.wait_final("staff1", names)
        order = self._seq_order(rows, names)
        self.check(v, f"{label}: data-seq 1–{len(names)} ไม่ซ้ำ ไม่ข้าม เริ่มที่ 1", order is not None,
                   str(sorted(rows.get(n, {}).get("data-seq") for n in names)))
        self.check(v, f"{label}: ลำดับ {' '.join(short(x) for x in want)}", order == want,
                   " ".join(short(x) for x in order or []))
        return order

    def v9(self):
        v = "V9"
        # TC-G4-1: normal 10 → urgent 5 → urgent 5
        normal = [f"kA_f90_d100_N{i:02d}.jpg" for i in range(1, 11)]
        urg = [f"kA_f90_d100_U{i:02d}.jpg" for i in range(1, 11)]
        want = [*urg[0:4], normal[0], *urg[4:8], normal[1], urg[8], urg[9], *normal[2:]]
        order = self._g4(v, "TC-G4-1", [(normal, False), (urg[:5], True), (urg[5:], True)], want)
        if order:
            streak, worst = 0, 0
            for i, n in enumerate(order):
                if n in urg:
                    streak += 1
                    if any(m in normal for m in order[i + 1:]):  # a normal item was still waiting
                        worst = max(worst, streak)
                else:
                    streak = 0
            self.check(v, "TC-G4-1 ไม่มีด่วนติดกันเกิน 4 ขณะมีปกติรอ", worst <= 4, f"ยาวสุด {worst}")
            n03 = order.index(normal[2])
            self.check(v, "TC-G4-1 ด่วนทุกรายการถูกหยิบก่อนปกติรายการที่ 3 (N03 seq 13)",
                       all(order.index(u) < n03 for u in urg), f"seq N03 = {n03 + 1}")
        # TC-G4-3: normal 3 → urgent 5 (also proves seq restarts at 1 after reset)
        normal = [f"kA_f90_d100_M{i}.jpg" for i in range(1, 4)]
        urg = [f"kA_f90_d100_V{i}.jpg" for i in range(1, 6)]
        self._g4(v, "TC-G4-3", [(normal, False), (urg, True)], [*urg[:4], normal[0], urg[4], normal[1], normal[2]])
        # TC-G4-5: urgent 3 → normal 2 → urgent 2
        normal = [f"kA_f90_d100_P{i}.jpg" for i in range(1, 3)]
        urg = [f"kA_f90_d100_W{i}.jpg" for i in range(1, 6)]
        self._g4(v, "TC-G4-5", [(urg[:3], True), (normal, False), (urg[3:], True)],
                 [*urg[:4], normal[0], urg[4], normal[1]])

    def v10(self):
        v = "V10"
        if not self.reset(v):
            return
        single = ["kA_f90_d100_g5.jpg", "kA_f90_d100_fail2.jpg", "kA_f90_d100_poison.jpg"]
        batch = ["kA_f90_d100_fail2_b1.jpg", "kA_f90_d100_poison_b2.jpg", "kA_f90_d100_b3.jpg",
                 "kA_f79_d100_b4.jpg", "kP_f90_d100_b5.jpg"]
        if not (self.submit_ok(v, "staff1", single) and self.submit_ok(v, "staff1", batch)):
            return
        rows, took = self.wait_final("staff1", single + batch)
        for name, attempts in (("kA_f90_d100_g5.jpg", "1"), ("kA_f90_d100_fail2.jpg", "3"),
                               ("kA_f90_d100_fail2_b1.jpg", "3"), ("kA_f90_d100_b3.jpg", "1"),
                               ("kA_f79_d100_b4.jpg", "1"), ("kP_f90_d100_b5.jpg", "1")):
            row = rows.get(name, {})
            self.check_status(v, "G5", name, name, row)
            self.check(v, f"{name} → data-attempts={attempts}", row.get("data-attempts") == attempts,
                       f"ได้ {row.get('data-attempts')}")
        for name in ("kA_f90_d100_poison.jpg", "kA_f90_d100_poison_b2.jpg"):
            row = rows.get(name, {})
            self.check(v, f"{name} → ERROR · data-attempts=3 (ไม่มีครั้งที่ 4)",
                       row.get("data-status") == "ERROR" and row.get("data-attempts") == "3",
                       f"{row.get('data-status')} attempts={row.get('data-attempts')} · {took:.1f} วินาที")

    def v11(self):
        v, rule = "V11", "G6"

        def admit(label: str, p: int, n: int, prefix: str, user: str = "staff1") -> bool:
            names = [f"kA_f90_d100_{prefix}{i:02d}.jpg" for i in range(1, n + 1)]
            before = self.row_count(user)
            r = self.submit(user, names)
            after = self.row_count(user)
            correct, buggy = p + n <= 200, p + n <= 199
            got = r.status == 201
            self.check_value(v, rule, f"{label} P={p} n={n} P+n={p + n} → {'รับ' if correct else '429'}",
                             got, correct, buggy, f"HTTP {r.status} · แถว {before}→{after}")
            if got:
                self.check(v, f"{label} รับแล้วได้ +{n} แถว", after == before + n, f"{before}→{after}")
            else:
                ra = r.headers.get("Retry-After") if r.headers else None
                want_ra = retry_after_expected(p, n)
                self.check(v, f"{label} 429 · Retry-After: {want_ra} · 0 แถวใหม่ · มี error",
                           r.status == 429 and ra == str(want_ra) and after == before
                           and bool((r.json() or {}).get("error")), f"HTTP {r.status} Retry-After={ra}")
            return got

        def fill(tag: str, plan: list[tuple[str, int]]) -> int | None:
            """reset → pause → submit normal batches (≤ 30 each) per (user, count) → P."""
            if not (self.reset(v) and self.pause(v, True)):
                return None
            total = 0
            for k, (user, count) in enumerate(plan):
                names = [f"kA_f90_d100_{tag}{k}_{i:03d}.jpg" for i in range(1, count + 1)]
                if not self.submit_ok(v, user, names):
                    return None
                total += count
            p = self.pending()
            desc = " + ".join(f"{u}:{c}" for u, c in plan)
            return p if self.check(v, f"[{tag}] หยุด Dispatcher · ส่งปกติ {desc} → telemetry-pending = {total}",
                                   p == total, f"{p}") else None

        s1 = lambda total: [("staff1", 30)] * (total // 30) + ([("staff1", total % 30)] if total % 30 else [])  # noqa: E731
        # TC-G6-1 (199) then 201 / 208 / 209 / urgent from P = 199 (identical in both modes)
        if fill("a", s1(169)) is not None:
            admit("TC-G6-1", 169, 30, "a30_")
            p = self.pending()
            self.check(v, "telemetry-pending = 199", p == 199, f"{p}")
            admit("รายการที่ 201", 199, 2, "a201_")
            admit("TC-G6-5 (P+n=208)", 199, 9, "a208_")
            admit("TC-G6-6 (P+n=209)", 199, 10, "a209_")
            names = [f"kA_f90_d100_aurg{i}.jpg" for i in range(1, 6)]
            r = self.submit("staff1", names, urgent=True)
            p = self.pending()
            self.check(v, "ชุดด่วน 5 รูปที่ P = 199 → รับ · telemetry-pending ยัง 199", r.status == 201 and p == 199,
                       f"HTTP {r.status} pending={p}")
        # TC-G6-3
        if fill("b", s1(171)) is not None:
            admit("TC-G6-3", 171, 30, "b30_")
            p = self.pending()
            self.check(v, "หลัง 429 telemetry-pending ยัง 171", p == 171, f"{p}")
        # TC-G6-10: the cap counts every unit (U1 100 + U2 99, staff1 sends 2 → 201)
        if fill("d", [("staff1", 30), ("staff1", 30), ("staff1", 30), ("staff1", 10),
                      ("staff2", 30), ("staff2", 30), ("staff2", 30), ("staff2", 9)]) is not None:
            admit("TC-G6-10 U1 100 + U2 99 · staff1", 199, 2, "d2_")
        # TC-G6-2 (boundary P+n = 200) → G6-4 · G6-7 · G6-8 · G6-9 → drain → 30 again
        if fill("c", s1(170)) is not None:
            took = admit("TC-G6-2", 170, 30, "c30_")
            p = self.pending()
            self.check_value(v, rule, "TC-G6-2 telemetry-pending หลังส่ง", p, 200, 170)
            if took:  # BUG_MODE=0: P is now 200
                admit("TC-G6-4", 200, 1, "c1_")
                admit("TC-G6-7", 200, 30, "c230_")
                names = [f"kA_f90_d100_curg{i}.jpg" for i in range(1, 6)]
                r = self.submit("staff1", names, urgent=True)
                p = self.pending()
                self.check(v, "TC-G6-8 ชุดด่วน 5 รูปที่ P = 200 → รับ · telemetry-pending ยัง 200",
                           r.status == 201 and p == 200, f"HTTP {r.status} pending={p}")
                r = self.submit("staff1", [])
                self.check(v, "TC-G6-9 ชุดว่างที่ P = 200 → ปฏิเสธด้วย G1 (ไม่ใช่ 429)",
                           400 <= r.status < 500 and r.status != 429, f"HTTP {r.status}")
            else:
                self.info(v, "ข้าม TC-G6-4/7/8/9 (ไปถึง P = 200 ไม่ได้เพราะ 200 ถูกปฏิเสธ)")
            self.pause(v, False)
            t0 = time.monotonic()
            while time.monotonic() - t0 < max(self.a.timeout, 120) and self.pending() != 0:
                time.sleep(1)
            p = self.pending()
            names = [f"kA_f90_d100_c30b_{i:02d}.jpg" for i in range(1, 31)]
            r = self.submit("staff1", names)
            self.check(v, "เปิด Dispatcher รอคิวว่าง (P → 0) → ส่งปกติ 30 รูป → รับ", p == 0 and r.status == 201,
                       f"pending={p} · HTTP {r.status} · รอ {time.monotonic() - t0:.1f} วินาที")
        self.reset(v)  # leaves the dispatcher running

    def v12(self):
        v = "V12"
        if not self.reset(v):
            return
        names = ["kA_f79_d100.jpg", "kA_f90_d100_poison_v12.jpg"]
        if not self.submit_ok(v, "staff1", names):
            return
        rows, _ = self.wait_final("staff1", names)
        target, err_item = names
        self.check(v, "รายการตั้งต้น kA_f79_d100.jpg → WARN · data-original-status=WARN",
                   rows.get(target, {}).get("data-status") == "WARN"
                   and rows.get(target, {}).get("data-original-status") == "WARN", str(rows.get(target)))
        rev = self.rows("reviewer1")
        self.check(v, "reviewer1 เห็น override-open ในแถว WARN", rev.get(target, {}).get("has_override") is True)
        self.check(v, "แถว ERROR ไม่มี override-open", rows.get(err_item, {}).get("data-status") == "ERROR"
                   and rev.get(err_item, {}).get("has_override") is False, str(rev.get(err_item, {}).get("data-status")))
        for user in ("staff1", "staff2", "admin1"):
            _, doc = self.page(user, "/results")
            self.check(v, f"TC-G8-6/7 {user} ไม่เห็น override-open", not doc.all("override-open"))
        ids = self.item_ids()
        iid = ids.get(target)
        if not self.check(v, "หา item id ของ kA_f79_d100.jpg จาก GET /api/results (reviewer1)", bool(iid)):
            return
        for user in ("staff1", "staff2", "admin1"):
            r = self.override(user, iid, "OK", "เหตุผลยาวพอแน่นอน")
            self.check(v, f"TC-G8-6/7 {user} POST /api/override → 403", r.status == 403, f"HTTP {r.status}")
        steps = [  # (TC, reason, target status, accepted?)
            ("TC-G8-1", "123456789", "OK", False),
            ("TC-G8-4", "  123456789  ", "OK", False),
            ("TC-G8-5", "ตรวจแล้ว", "OK", False),
            ("TC-G8-2", "1234567890", "OK", True),
            ("TC-G8-3", "12345678901", "ALERT", True),
            ("TC-G8-5", "ตรวจแล้วถูกต้อง", "WARN", True),
            ("TC-G8-8", "เหตุผลรอบสอง10", "INVALID", True),
        ]
        current = "WARN"
        for tc, reason, to, ok in steps:
            r = self.override("reviewer1", iid, to, reason)
            row = self.rows("reviewer1").get(target, {})
            n = len(reason.strip())
            if ok:
                good = r.status == 200 and row.get("data-status") == to and row.get("data-original-status") == "WARN"
                current = to if r.status == 200 else current
                self.check(v, f"{tc} เหตุผล {n} ตัว ({reason!r}) → รับ · data-status={to} · data-original-status=WARN",
                           good, f"HTTP {r.status} · {row.get('data-status')}/{row.get('data-original-status')}")
            else:
                self.check(v, f"{tc} เหตุผล {n} ตัว ({reason!r}) → ปฏิเสธ · override-error · สถานะไม่เปลี่ยน",
                           400 <= r.status < 500 and bool((r.json() or {}).get("error"))
                           and row.get("data-status") == current,
                           f"HTTP {r.status} · {row.get('data-status')}")
        self.check(v, "TC-G8-8 แก้หลายครั้งแล้ว data-original-status ยังเป็น WARN",
                   self.rows("staff1").get(target, {}).get("data-original-status") == "WARN")
        self.info(v, "TC-G8-8 จำนวนแถวในตาราง overrides ตรวจผ่าน HTTP ไม่ได้ (ต้องดู DB)")
        eid = ids.get(err_item)
        r = self.override("reviewer1", eid, "OK", "12345678901") if eid else None
        self.check(v, "แก้รายการ ERROR ผ่าน API → ปฏิเสธ",
                   r is not None and 400 <= r.status < 500 and self.rows("reviewer1").get(err_item, {}).get("data-status") == "ERROR",
                   f"HTTP {r.status if r else '-'}")

    def v13(self):
        v = "V13"
        today = bangkok_today()

        def mk(kind: str, k: int, tag: str) -> list[str]:
            pre = {"OK": "kA_f90_d100", "WARN": "kA_f79_d100", "ALERT": "kA_f40_d100",
                   "INVALID": "kA_f90_d100_px49x80", "ERROR": "kA_f90_d100_poison"}[kind]
            return [f"{pre}_{tag}{i:03d}.jpg" for i in range(1, k + 1)]

        def send(user: str, plan: dict, tag: str) -> list[str]:
            names = [n for kind, k in plan.items() for n in mk(kind, k, tag)]
            if not self.submit_ok(v, user, names):
                return []
            rows, took = self.wait_final("reviewer1", names, max(self.a.timeout, 180))
            done = sum(rows.get(n, {}).get("data-status") in FINAL for n in names)
            if done != len(names):
                self.check(v, f"รอสถานะสุดท้าย {len(names)} รายการ", False, f"เสร็จ {done} · {took:.0f} วินาที")
            return names

        def expect_row(label: str, unit: str, rate: str, **counts) -> dict:
            alert = red_of(rate)
            rows, doc = self.report()
            row = rows.get(unit, {})
            got = {"rate": row.get("data-ok-rate"), "alert": row.get("data-alert"),
                   **{k: row.get(f"data-{k.replace('_', '-')}") for k in counts}}
            want = {"rate": rate, "alert": alert, **{k: str(x) for k, x in counts.items()}}
            self.check(v, f"{label} report-row {unit} → data-ok-rate={rate} data-alert={alert}"
                          + "".join(f" {k}={x}" for k, x in counts.items()), got == want, f"ได้ {got}")
            return rows

        def override_by_name(name: str, to: str):
            iid = self.item_ids().get(name)
            r = self.override("reviewer1", iid or "", to, "ตรวจภาพซ้ำแล้วแก้ผล")
            if r.status != 200:
                self.check(v, f"แก้ผล {name} → {to}", False, f"HTTP {r.status} {r.text[:100]}")

        def csv_vs_rows(label: str) -> list[str]:
            rows, doc = self.report()
            link = doc.all("report-export-csv")
            href = link[0]["attrs"].get("href", "") if link else ""
            r = self.req("GET", href or "/api/report/csv", user="reviewer1")
            lines = [ln.strip() for ln in r.text.replace("\r\n", "\n").split("\n") if ln.strip()]
            self.check(v, f"{label} CSV บรรทัดแรก date,unit,total,ok,warn,alert,invalid,error,ok_rate",
                       r.status == 200 and bool(lines) and lines[0] == "date,unit,total,ok,warn,alert,invalid,error,ok_rate",
                       f"HTTP {r.status} · href={href!r} · {lines[:1]}")
            want = sorted(",".join([today, u, a.get("data-total", ""), a.get("data-n-ok", ""), a.get("data-n-warn", ""),
                                    a.get("data-n-alert", ""), a.get("data-n-invalid", ""), a.get("data-n-error", ""),
                                    a.get("data-ok-rate", "")]) for u, a in rows.items())
            self.check(v, f"{label} CSV ตรงกับ report-row ทุกคอลัมน์",
                       sorted(lines[1:]) == want and len(want) == 2, f"csv={lines[1:]} · rows={want}")
            return lines

        # page contract + TC-RPT-1 (no items)
        if not self.reset(v):
            return
        rows, doc = self.report()
        d = doc.all("report-date")
        self.check(v, f"/report เปิดมาเป็นวันนี้ (Asia/Bangkok {today}) · report-date type=date · 1 แถวต่อหน่วยงาน",
                   bool(d) and d[0]["attrs"].get("type") == "date" and d[0]["attrs"].get("value") == today
                   and sorted(rows) == ["U1", "U2"], f"{d[0]['attrs'] if d else None} · {sorted(rows)}")
        expect_row("TC-RPT-1 ไม่มีรายการ", "U1", "NA", total=0)
        rows, _ = self.report("2000-01-01")
        self.check(v, "/report?date=2000-01-01 (วันไม่มีข้อมูล) → U1 data-ok-rate=NA data-total=0",
                   rows.get("U1", {}).get("data-ok-rate") == "NA" and rows.get("U1", {}).get("data-total") == "0",
                   str(rows.get("U1")))
        # TC-RPT-2: only INVALID + ERROR
        if send("staff1", {"INVALID": 3, "ERROR": 2}, "a"):
            expect_row("TC-RPT-2 INVALID 3 + ERROR 2", "U1", "NA", total=5, n_invalid=3, n_error=2)
        # TC-RPT-3 (on the 75.0 line) · RPT-4 · CSV · RPT-10 · RPT-9
        if not self.reset(v):
            return
        names = send("staff1", {"OK": 3, "WARN": 1}, "b")
        if names:
            expect_row("TC-RPT-3 OK 3 + WARN 1 (เท่ากับเส้น)", "U1", "75.0", total=4, n_ok=3, n_warn=1)
            if send("staff1", {"INVALID": 5, "ERROR": 2}, "c"):
                expect_row("TC-RPT-4 + INVALID 5 + ERROR 2", "U1", "75.0", total=11, n_invalid=5, n_error=2)
                lines = csv_vs_rows("TC-CSV (RPT-4)")
                self.check(v, f"CSV มี {today},U1,11,3,1,0,5,2,75.0 และ {today},U2,0,0,0,0,0,0,NA",
                           f"{today},U1,11,3,1,0,5,2,75.0" in lines and f"{today},U2,0,0,0,0,0,0,NA" in lines,
                           str(lines[1:]))
            ok1, warn1 = mk("OK", 1, "b")[0], mk("WARN", 1, "b")[0]
            override_by_name(ok1, "INVALID")
            expect_row("TC-RPT-10 แก้ OK→INVALID (2 ÷ 3)", "U1", "66.7", n_ok=2)
            override_by_name(ok1, "OK")
            expect_row("แก้กลับ INVALID→OK", "U1", "75.0", n_ok=3)
            override_by_name(warn1, "OK")
            expect_row("TC-RPT-9 แก้ WARN→OK", "U1", "100.0", n_ok=4, n_warn=0)
            csv_vs_rows("หลังแก้ผล")
        # TC-RPT-7 (half-up 6.25 → 6.3) on U1 · TC-RPT-8 (ALERT counts) on U2
        if not self.reset(v):
            return
        if send("staff1", {"OK": 1, "WARN": 15}, "d") and send("staff2", {"OK": 3, "WARN": 1, "ALERT": 1}, "e"):
            expect_row("TC-RPT-7 OK 1 + WARN 15", "U1", "6.3", total=16)
            expect_row("TC-RPT-8 OK 3 + WARN 1 + ALERT 1", "U2", "60.0", total=5, n_alert=1)
        # TC-RPT-11 + TC-CSV-1 (two units, exact CSV lines)
        if not self.reset(v):
            return
        if send("staff1", {"OK": 4}, "f") and send("staff2", {"OK": 2, "WARN": 2}, "g"):
            expect_row("TC-RPT-11 staff1 OK 4", "U1", "100.0", total=4)
            expect_row("TC-RPT-11 staff2 OK 2 + WARN 2", "U2", "50.0", total=4)
            lines = csv_vs_rows("TC-CSV-1")
            self.check(v, f"TC-CSV-1 CSV มี {today},U1,4,4,0,0,0,0,100.0 และ {today},U2,4,2,2,0,0,0,50.0",
                       f"{today},U1,4,4,0,0,0,0,100.0" in lines and f"{today},U2,4,2,2,0,0,0,50.0" in lines,
                       str(lines[1:]))
        # TC-RPT-5 (74.9 · 0.1 below the line) → TC-RPT-6 (75.1)
        if not self.reset(v):
            return
        if send("staff1", {"OK": 125, "WARN": 30, "ALERT": 12}, "h"):
            expect_row("TC-RPT-5 OK 125 + WARN 30 + ALERT 12", "U1", ok_rate(125, 30, 12), total=167)
            if send("staff1", {"OK": 2}, "i"):
                expect_row("TC-RPT-6 OK 127 + WARN 30 + ALERT 12", "U1", ok_rate(127, 30, 12), total=169)
        self.info(v, "TC-RPT-12 (ตัดวันตามเวลาไทย) ต้องตั้ง created_at ใน DB โดยตรง · ไม่ตรวจที่นี่")

    def v14(self):
        v = "V14"
        if not self.reset(v):
            return
        u1 = ["kA_f90_d100_g12u1a.jpg", "kA_f90_d100_g12u1b.jpg"]
        u2 = ["kA_f90_d100_g12u2a.jpg", "kA_f90_d100_g12u2b.jpg"]
        if not (self.submit_ok(v, "staff1", u1) and self.submit_ok(v, "staff2", u2)):
            return
        self.wait_final("reviewer1", u1 + u2)  # override-open only renders on final OK/WARN/ALERT/INVALID rows
        s2 = self.rows("staff2")
        self.check(v, "TC-G12-1 staff2 เปิด /results เห็นเฉพาะ U2 2 แถว",
                   sorted(s2) == sorted(u2) and all(a.get("data-unit") == "U2" for a in s2.values()), f"{sorted(s2)}")
        body = self.req("GET", "/api/results?unit=U1", user="staff2").json() or {}
        api_rows = body.get("rows", []) if isinstance(body, dict) else body
        self.check(v, "TC-G12-1 staff2 ยิง GET /api/results?unit=U1 โดยตรงไม่ได้ข้อมูล U1",
                   not any(isinstance(r, dict) and r.get("unit") == "U1" for r in api_rows or []))
        rv = self.rows("reviewer1")
        self.check(v, "TC-G12-2 reviewer1 เห็น 4 แถว (U1 + U2) · มี override-open",
                   set(u1 + u2) <= set(rv) and all(rv[n].get("has_override") for n in u1 + u2), f"{sorted(rv)}")
        before = self.row_count("reviewer1")
        r = self.submit("admin1", ["kA_f90_d100_admin.jpg"])
        self.check(v, "TC-G12-7 admin1 POST /api/submit → 403 · ไม่มีรายการใหม่",
                   r.status == 403 and self.row_count("reviewer1") == before, f"HTTP {r.status}")
        for path, tid in (("/submit", "submit-files"), ("/results", "result-row"), ("/report", "report-row")):
            r, doc = self.page("admin1", path)
            ok = self.denied(r, doc, tid)
            soft = r.status == 200 and "403" in r.text and not TestIds(r.text).all(tid)
            self.check(v, f"TC-G12-3 admin1 เปิด {path} → 403/redirect /login · ไม่มี {tid}", ok or soft,
                       f"HTTP {r.status} {r.location}")
            if soft and not ok:
                self.info(v, f"admin1 {path} ได้ HTTP 200 พร้อมข้อความ 403 (ไม่ใช่สถานะ 403) · ควรใช้ forbidden()")
        iid = self.item_ids().get(u1[0], "")
        r = self.override("admin1", iid, "WARN", "12345678901")
        self.check(v, "TC-G8-7 admin1 แก้ผล → 403", r.status == 403, f"HTTP {r.status}")
        for user, path, tid in (("staff1", "/telemetry", "telemetry-pending"), ("staff1", "/report", "report-row"),
                                ("staff2", "/telemetry", "telemetry-pending")):
            r, doc = self.page(user, path)
            self.check(v, f"TC-G12-4 {user} เปิด {path} → 403 หรือ redirect /login", self.denied(r, doc, tid),
                       f"HTTP {r.status} {r.location}")
        r, doc = self.page("admin1", "/telemetry")
        self.check(v, "TC-G12-5 admin1 เปิด /telemetry เห็น telemetry-pending และ upstream-row",
                   r.status == 200 and bool(doc.all("telemetry-pending")) and bool(doc.all("upstream-row")),
                   f"HTTP {r.status} · upstream-row {len(doc.all('upstream-row'))}")
        for path in ("/results", "/submit", "/report", "/telemetry"):
            r = self.req("GET", path)
            self.check(v, f"TC-G12-6 ยังไม่ล็อกอินเปิด {path} → redirect /login",
                       r.status in (302, 303, 307, 308) and "/login" in r.location, f"HTTP {r.status} {r.location}")
        r = self.req("GET", "/api/results")
        self.check(v, "ยังไม่ล็อกอิน GET /api/results → 401", r.status == 401, f"HTTP {r.status}")

    def v15(self):
        v = "V15"
        if not self.reset(v):
            return
        names = [f"kA_f90_d100_lb{i:02d}.jpg" for i in range(1, 31)]
        if not self.submit_ok(v, "staff1", names):
            return
        rows, took = self.wait_final("staff1", names, 90)
        self.check(v, "TC-TIME-1 ชุด 30 รายการได้สถานะสุดท้ายครบภายใน 60 วินาที",
                   all(rows.get(n, {}).get("data-status") in FINAL for n in names) and took <= 60, f"{took:.1f} วินาที")
        self.check(v, "ทั้ง 30 รายการ → OK", all(rows.get(n, {}).get("data-status") == "OK" for n in names))
        _, ups = self.telemetry()
        counts = [int(u.get("data-count") or 0) for u in ups]
        self.check(v, "TC-LB-1 upstream-row 2 แถว · data-count > 0 ทั้งคู่",
                   len(ups) == 2 and all(c > 0 for c in counts),
                   " · ".join(f"{u.get('data-upstream')}={u.get('data-count')}/{u.get('data-state')}" for u in ups))
        self.check(v, "TC-LB-1 ผลรวม data-count = 30", sum(counts) == 30, f"{sum(counts)}")
        row_up = {rows.get(n, {}).get("data-upstream") for n in names} - {None, ""}
        self.check(v, "data-upstream ของแถวมี 2 ค่า และตรงกับ data-upstream ของ upstream-row",
                   len(row_up) == 2 and row_up <= {u.get("data-upstream") for u in ups}, f"{sorted(row_up)}")
        log = self.a.log
        try:
            with open(log, encoding="utf-8", errors="replace") as fh:
                lines = [ln.rstrip("\n") for ln in fh if ln.strip()]
        except OSError as err:
            self.check(v, f"อ่าน {log}", False, str(err))
            return
        self.check(v, f"nginx_access.log ทุกบรรทัดลงท้าย |{TAG} (log_format hw 9 ช่อง)",
                   bool(lines) and all(ln.endswith("|" + TAG) and len(ln.split("|")) == 9 for ln in lines),
                   f"{len(lines)} บรรทัด")
        rids = {rows.get(n, {}).get("data-request-id") for n in names} - {None, ""}
        by_rid = {ln.split("|")[0]: ln.split("|") for ln in lines}
        addrs = set()
        for rid in rids:
            if rid in by_rid:
                addrs.update(a.strip() for a in re.split(r",| : ", by_rid[rid][2]) if a.strip() and a.strip() != "-")
        self.check(v, "ทุก data-request-id ของ 30 รายการพบใน nginx_access.log", len(rids) == 30 and rids <= set(by_rid),
                   f"พบ {len(rids & set(by_rid))}/{len(rids)}")
        self.check(v, "nginx_access.log มี upstream_addr 2 ที่อยู่ (ของ 30 รายการนี้)", len(addrs) >= 2, f"{sorted(addrs)}")
        for ln in lines[-3:]:
            self.info(v, "ตัวอย่างล็อก", ln)

    def v16(self):
        v = "V16"
        compose = self.a.compose.split() + (["-p", self.a.project_name] if self.a.project_name else [])
        label = " ".join(compose)

        def dc(*args: str) -> subprocess.CompletedProcess:
            return subprocess.run([*compose, *args], cwd=self.a.compose_dir, capture_output=True, text=True, timeout=180)

        try:
            res = dc("stop", "mock-ai-1")
        except (OSError, subprocess.SubprocessError) as err:
            self.check(v, f"{label} stop mock-ai-1", False, str(err))
            return
        if not self.check(v, f"{label} stop mock-ai-1", res.returncode == 0, (res.stderr or res.stdout).strip()[-160:]):
            return
        try:
            time.sleep(10)
            names = [f"kA_f90_d100_fo{i:02d}.jpg" for i in range(1, 21)]
            if self.submit_ok(v, "staff1", names):
                rows, took = self.wait_final("staff1", names, max(self.a.timeout, 120))
                st = [rows.get(n, {}).get("data-status") for n in names]
                self.check(v, "TC-FO-1 ส่ง 20 รายการหลัง stop mock-ai-1 → สถานะสุดท้ายครบ 20 ไม่มี ERROR",
                           all(s in FINAL and s != "ERROR" for s in st),
                           f"{ {s: st.count(s) for s in set(st)} } · {took:.1f} วินาที")
                _, ups = self.telemetry()
                self.info(v, "upstream-row หลัง stop (TC-FO-1 คาด data-state=down 1 แถว)",
                          " · ".join(f"{u.get('data-upstream')}={u.get('data-state')}/{u.get('data-count')}" for u in ups))
        finally:
            res = dc("start", "mock-ai-1")
            self.check(v, f"{label} start mock-ai-1 (คืนสภาพ)", res.returncode == 0,
                       (res.stderr or res.stdout).strip()[-160:])
        # TC-LB-3 (informational): both upstreams take work again
        time.sleep(12)
        _, before = self.telemetry()
        names = [f"kA_f90_d100_fb{i:02d}.jpg" for i in range(1, 21)]
        if self.submit_ok(v, "staff1", names):
            self.wait_final("staff1", names, 60)
            _, after = self.telemetry()
            b = {u.get("data-upstream"): int(u.get("data-count") or 0) for u in before}
            grew = {u.get("data-upstream"): int(u.get("data-count") or 0) - b.get(u.get("data-upstream"), 0) for u in after}
            self.info(v, "TC-LB-3 หลัง start ส่ง 20 รายการ: งานที่แต่ละ upstream ได้เพิ่ม", json.dumps(grew))

    # =======================================================================
    def run(self) -> int:
        only = {s.strip().upper() for s in self.a.only.split(",") if s.strip()} if self.a.only else set(SECTIONS)
        mode = "BUG_MODE=1 (--expect-bugmode)" if self.bug else "BUG_MODE=0"
        print(f"ShopSnap smoke test · {TAG} · {self.base} · {mode} · "
              f"{datetime.now(timezone.utc).isoformat(timespec='seconds')}")
        print("--- V1", flush=True)
        if not self.v1():
            print("\nหยุด: /api/health ไม่ตอบ 200")
            return max(self.failures, 1)
        if not all(self.cookies.values()):
            print("\nหยุด: ล็อกอินไม่ครบ 4 บัญชี")
            return max(self.failures, 1)
        try:
            self.v2_v6(only & {"V2", "V3", "V4", "V5", "V6"})
        except Exception as err:  # keep going
            self.check("V2", "ข้อยกเว้นระหว่างทดสอบ V2–V6", False, f"{type(err).__name__}: {err}")
        steps = [("V7", self.v7), ("V8", self.v8), ("V9", self.v9), ("V10", self.v10), ("V11", self.v11),
                 ("V12", self.v12), ("V13", self.v13), ("V14", self.v14), ("V15", self.v15)]
        if not self.a.skip_docker:
            steps.append(("V16", self.v16))
        for vid, fn in steps:
            if vid in only:
                print(f"--- {vid}", flush=True)
                try:
                    fn()
                except Exception as err:  # keep going: one broken section must not hide the others
                    self.check(vid, "ข้อยกเว้นระหว่างทดสอบ", False, f"{type(err).__name__}: {err}")
                    self.test_api("/api/test/dispatcher", {"paused": False})
        if self.a.skip_docker and "V16" in only:
            self.info("V16", "ข้าม (--skip-docker) · ต้องรันซ้ำโดยไม่ใส่ตัวเลือกนี้ก่อนส่ง")
        self.test_api("/api/test/reset", {})

        failed_rules = sorted(self.deviations)
        print("\nกติกาที่ผลต่างจาก spec: " + (" ".join(failed_rules) if failed_rules else "ไม่มี")
              + f" ({len(failed_rules)} ข้อ)")
        for rule in failed_rules:
            print(f"  {rule}: " + " | ".join(self.deviations[rule]))
        if self.bug:
            ran = only & {"V2", "V5", "V11"}
            if ran != {"V2", "V5", "V11"}:
                self.info("V17", f"--only ไม่ครอบ V2 V5 V11 ครบ ({' '.join(sorted(ran)) or '-'}) · เทียบเฉพาะกติกาที่รัน")
            want = {r for r, vid in (("R1", "V2"), ("R4", "V5"), ("G6", "V11")) if vid in only}
            self.check("V17", "BUG_MODE=1 ล้มเฉพาะ R1(conf_pct=80) R4(S=50) G6(P+n=200) · ≥ 3 กติกาในกลุ่ม R1–R4/G3–G6",
                       set(failed_rules) == want, f"ล้ม {failed_rules} · คาด {sorted(want)}")
        print(f"\n{'ALL PASSED' if self.failures == 0 else f'{self.failures} FAILED'}")
        for ln in self.fail_lines:
            print("  " + ln)
        return self.failures


def self_test() -> int:
    """Offline: oracle table (asserted at import) + every generated image's header size + exact byte sizes."""
    bad = 0
    names = [upload_name(c[3]) for c in STATUS_CASES] + ["kA_f90_d100_px49x80_a001.jpg"]
    for n in names:
        data, mime = file_bytes(n)
        s = header_short_side(data)
        if s != min(dims_of(n)):
            print(f"FAIL  {n}: S={s} คาด {min(dims_of(n))}")
            bad += 1
    for n, size in (("kA_f90_d100_a.png", 5242879), ("kA_f90_d100_b.png", 5242880), ("kA_f90_d100_c.png", 5242881)):
        data, _ = file_bytes(n, size)
        if len(data) != size or header_short_side(data) != 60:
            print(f"FAIL  {n}: {len(data)} ไบต์")
            bad += 1
    for tc, vid, rule, fixture, want in STATUS_CASES:
        n = upload_name(fixture)
        print(f"{tc:<11} {vid:<3} {fixture:<24} → {n:<28} {dims_of(n)[0]}×{dims_of(n)[1]}  {want:<7}"
              f" bug={expected_status(n, True, True)}")
    print(f"self-test: {len(STATUS_CASES)} กรณี · {len(names) + 3} ภาพ · {'OK' if bad == 0 else f'{bad} FAILED'}")
    return bad


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--base", default="http://127.0.0.1:3430")
    ap.add_argument("--test-key", default="hw-test-key", help="X-Test-Key (TEST_KEY in .env.example)")
    ap.add_argument("--expect-bugmode", action="store_true", help="web runs with BUG_MODE=1 (V17)")
    ap.add_argument("--only", default="", help="comma list, e.g. V2,V5,V11 (V1 always runs: health + login)")
    ap.add_argument("--timeout", type=float, default=90.0, help="seconds to wait for final statuses")
    ap.add_argument("--http-timeout", type=float, default=60.0)
    ap.add_argument("--wait-health", type=float, default=600.0, help="poll /api/health up to N seconds")
    ap.add_argument("--log", default=os.path.join(APP_DIR, "logs", "nginx_access.log"))
    ap.add_argument("--compose-dir", default=APP_DIR, help="folder holding docker-compose.yml (V16)")
    ap.add_argument("--compose", default="docker compose", help="compose command (V16)")
    ap.add_argument("--project-name", default=os.environ.get("COMPOSE_PROJECT_NAME", ""),
                    help="compose project (-p) for V16 · default $COMPOSE_PROJECT_NAME")
    ap.add_argument("--skip-docker", action="store_true", help="skip V16 (needs docker on this host)")
    ap.add_argument("--self-test", action="store_true", help="check the oracle and generated images only (no server)")
    args = ap.parse_args()
    if args.self_test:
        return self_test()
    return Smoke(args).run()


if __name__ == "__main__":
    sys.exit(main())
