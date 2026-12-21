#!/usr/bin/env python3
"""ShopSnap smoke test V1–V17 (mock mode) over HTTP + server-rendered HTML.

    cd hw/app
    cp .env.example .env && docker compose up -d --build
    python3 scripts/smoke_test.py --base http://127.0.0.1:3430
    # V17: BUG_MODE=1 docker compose up -d --force-recreate web
    python3 scripts/smoke_test.py --base http://127.0.0.1:3430 --expect-bugmode

Python standard library only.  Every check prints PASS/FAIL; the exit code is the number of
FAIL lines.  Lines marked INFO are reported but never counted.  Each section starts with
POST /api/test/reset, so never point this at a system holding real data.

Assertions read the same things the instructor's Playwright suite reads: `data-testid`
elements and their `data-*` attributes in the HTML of /results /report /telemetry /submit
/login, HTTP status codes, `Retry-After`, the CSV export and hw/app/logs/nginx_access.log.
Expected values: spec/10 §5 (boundary table) · docs/TEST-DATA.md §2–§4 · spec/README
"ข้อกำหนดของเว็บเพื่อการตรวจ".  Batch submission goes to POST /api/submit (multipart field
`files`, field `urgent`) — the endpoint behind `submit-send`.  The override uses
POST /api/override {itemId,status,reason} — the endpoint behind `override-submit`; the item id
comes from GET /api/results, the list the results table polls.

--expect-bugmode flips the expectation only at the three boundary points of the hidden bug
list (R1 T=20 · R4 T=45 · G6 P+n=200); every other check keeps the normal expectation.  The
summary lists which rules deviate from the specification (must be exactly R1 R4 G6).
"""

from __future__ import annotations

import argparse
import base64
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

# ---------------------------------------------------------------------------
# test files (the system judges type by extension only; mock reads counts from the name)
# ---------------------------------------------------------------------------
JPEG = base64.b64decode(
    "/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDABALDA4MChAODQ4SERATGCgaGBYWGDEjJR0oOjM9PDkzODdASFxOQERXRTc4UG1RV19i"
    "Z2hnPk1xeXBkeFxlZ2P/2wBDARESEhgVGC8aGi9jQjhCY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2NjY2Nj"
    "Y2NjY2NjY2P/wAARCAAYACADASIAAhEBAxEB/8QAHwAAAQUBAQEBAQEAAAAAAAAAAAECAwQFBgcICQoL/8QAtRAAAgEDAwIEAwUF"
    "BAQAAAF9AQIDAAQRBRIhMUEGE1FhByJxFDKBkaEII0KxwRVS0fAkM2JyggkKFhcYGRolJicoKSo0NTY3ODk6Q0RFRkdISUpTVFVW"
    "V1hZWmNkZWZnaGlqc3R1dnd4eXqDhIWGh4iJipKTlJWWl5iZmqKjpKWmp6ipqrKztLW2t7i5usLDxMXGx8jJytLT1NXW19jZ2uHi"
    "4+Tl5ufo6erx8vP09fb3+Pn6/8QAHwEAAwEBAQEBAQEBAQAAAAAAAAECAwQFBgcICQoL/8QAtREAAgECBAQDBAcFBAQAAQJ3AAEC"
    "AxEEBSExBhJBUQdhcRMiMoEIFEKRobHBCSMzUvAVYnLRChYkNOEl8RcYGRomJygpKjU2Nzg5OkNERUZHSElKU1RVVldYWVpjZGVm"
    "Z2hpanN0dXZ3eHl6goOEhYaHiImKkpOUlZaXmJmaoqOkpaanqKmqsrO0tba3uLm6wsPExcbHyMnK0tPU1dbX2Nna4uPk5ebn6Onq"
    "8vP09fb3+Pn6/9oADAMBAAIRAxEAPwCSiiivGPWCiiigAooooAKKKKAP/9k="
)


def _png() -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    raw = b"".join(b"\x00" + b"\x40\x80\xc0" * 8 for _ in range(8))  # 8×8 RGB
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 8, 8, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


PNG = _png()
OTHER = {
    ".gif": b"GIF89a\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00\xff\xff\xff!\xf9\x04\x01\x00\x00\x00\x00,"
            b"\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02D\x01\x00;",
    ".webp": b"RIFF\x1a\x00\x00\x00WEBPVP8L\x0d\x00\x00\x00/\x00\x00\x00\x10\x07\x10\x11\x11\x88\x88\xfe\x07\x00",
    ".pdf": b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n",
}


def file_bytes(name: str, size: int | None = None) -> tuple[bytes, str]:
    ext = os.path.splitext(name)[1].lower()
    if ext == ".png":
        data, mime = PNG, "image/png"
    elif ext in (".jpg", ".jpeg"):
        data, mime = JPEG, "image/jpeg"
    else:
        data, mime = OTHER.get(ext, b"x"), {".gif": "image/gif", ".webp": "image/webp",
                                            ".pdf": "application/pdf"}.get(ext, "application/octet-stream")
    if size is not None:
        data = data + b"\x00" * (size - len(data))  # zero padding after EOI/IEND (TEST-DATA §1)
        assert len(data) == size
    return data, mime


# ---------------------------------------------------------------------------
# oracle for R1–R4 + G7 (spec/10 §5) — mirrors the mock's name parsing (TEST-DATA §1)
# ---------------------------------------------------------------------------
NAME_RE = re.compile(r"^a(\d+)_f(\d+)_s(\d+)(?:_.*)?\.[A-Za-z]+$")
RANK = {"OK": 0, "WARN": 1, "ALERT": 2, "INVALID": 3}


def counts_of(name: str) -> tuple[int, int, int]:
    m = NAME_RE.match(name)
    if not m:
        return (8, 8, 8)
    v = tuple(int(x) for x in m.groups())
    return (8, 8, 8) if any(x > 999 for x in v) else v  # type: ignore[return-value]


def rule_status(c: int, f: int, s: int, bug: bool = False) -> str:
    b = 1 if bug else 0
    t, n = c + f + s, min(c, f, s)
    if t == 0 or t > 45 - b:
        return "INVALID"
    st = "OK" if t >= 20 + b else "WARN" if t >= 10 else "ALERT"
    floor = "ALERT" if n == 0 else "WARN" if n <= 2 else "OK"
    return st if RANK[st] >= RANK[floor] else floor


# TEST-DATA §2: (TC id, V, rule, file, expected status with BUG_MODE=0)
STATUS_CASES = [
    ("TC-R1-1", "V2", "R1", "a3_f3_s3.jpg", "ALERT"),
    ("TC-R1-2", "V2", "R1", "a4_f3_s3.jpg", "WARN"),
    ("TC-R1-3", "V2", "R1", "a5_f3_s3.jpg", "WARN"),
    ("TC-R1-4", "V2", "R1", "a7_f6_s6.jpg", "WARN"),
    ("TC-R1-5", "V2", "R1", "a8_f6_s6.jpg", "OK"),
    ("TC-R1-6", "V2", "R1", "a9_f6_s6.jpg", "OK"),
    ("TC-R2-1", "V3", "R2", "a12_f12_s0.jpg", "ALERT"),
    ("TC-R2-2", "V3", "R2", "a12_f12_s1.jpg", "WARN"),
    ("TC-R2-3", "V3", "R2", "a12_f12_s2.jpg", "WARN"),
    ("TC-R3-1", "V4", "R3", "a12_f12_s1_b.jpg", "WARN"),
    ("TC-R3-2", "V4", "R3", "a12_f12_s2_b.jpg", "WARN"),
    ("TC-R3-3", "V4", "R3", "a12_f12_s3.jpg", "OK"),
    ("TC-R3-4", "V4", "R3", "a12_f12_s4.jpg", "OK"),
    ("TC-R4-1", "V5", "R4", "a0_f0_s0.jpg", "INVALID"),
    ("TC-R4-2", "V5", "R4", "a1_f0_s0.jpg", "ALERT"),
    ("TC-R4-3", "V5", "R4", "a1_f1_s0.jpg", "ALERT"),
    ("TC-R4-4", "V5", "R4", "a20_f18_s6.jpg", "OK"),
    ("TC-R4-5", "V5", "R4", "a20_f19_s6.jpg", "OK"),
    ("TC-R4-6", "V5", "R4", "a20_f20_s6.jpg", "INVALID"),
    ("TC-PRI-1", "V6", "G7", "a0_f0_s0_pri.jpg", "INVALID"),
    ("TC-PRI-2", "V6", "G7", "a30_f15_s1.jpg", "INVALID"),
    ("TC-PRI-3", "V6", "G7", "a3_f3_s3_pri.jpg", "ALERT"),
    ("TC-PRI-4", "V6", "G7", "a12_f12_s2_pri.jpg", "WARN"),
    ("TC-PRI-5", "V6", "G7", "a15_f0_s0_pri.jpg", "ALERT"),
    ("TC-MOCK-1", "V1", "—", "cooler.jpg", "OK"),
    ("TC-MOCK-2", "V1", "—", "a9_f7_s5_a.jpg", "OK"),
    ("TC-MOCK-3", "V1", "—", "a1000_f1_s1.jpg", "OK"),
]
for _tc, _v, _r, _f, _want in STATUS_CASES:  # the oracle must agree with the hand-checked table
    assert rule_status(*counts_of(_f)) == _want, (_tc, _f)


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
    boundary = "----cc" + uuid.uuid4().hex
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

    def check_status(self, vid: str, rule: str, label: str, row: dict | None) -> bool:
        name = label.split(" ")[-1] if " " in label else label
        c, f, s = counts_of(name)
        correct, buggy = rule_status(c, f, s), rule_status(c, f, s, True)
        actual = (row or {}).get("data-status", "<ไม่มีแถว>")
        if correct != buggy:  # the only place where the two modes differ: R1 T=20 · R4 T=45
            rule = "R1" if c + f + s == 20 else "R4"
        return self.check_value(vid, rule, f"{label} → data-status", actual, correct, buggy,
                                f"T={c + f + s} N={min(c, f, s)}")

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

    def submit(self, user: str, names: list[str], urgent: bool = False, sizes: dict | None = None) -> Response:
        files = [(n, *file_bytes(n, (sizes or {}).get(n))) for n in names]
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

        # cooler.jpg → OK (TC-MOCK-1) and the row attributes
        if not self.reset(v):
            return False
        mock_names = ["cooler.jpg", "a9_f7_s5_a.jpg", "a1000_f1_s1.jpg"]
        if not self.submit_ok(v, "staff1", mock_names):
            return False
        rows, took = self.wait_final("staff1", mock_names)
        row = rows.get("cooler.jpg", {})
        self.check(v, "cooler.jpg → data-status OK (TC-MOCK-1)", row.get("data-status") == "OK",
                   f"{row.get('data-status')} · {took:.1f} วินาที")
        for n in mock_names[1:]:
            self.check_status(v, "—", n, rows.get(n))
        self.check(v, "result-row มี data-item data-unit=U1 data-urgent=false data-original-status data-seq "
                      "data-attempts=1 data-upstream data-request-id",
                   row.get("data-unit") == "U1" and row.get("data-urgent") == "false"
                   and row.get("data-original-status") == "OK" and row.get("data-seq", "").isdigit()
                   and row.get("data-attempts") == "1" and bool(row.get("data-upstream"))
                   and bool(row.get("data-request-id")),
                   json.dumps({k: row.get(k) for k in ("data-unit", "data-urgent", "data-original-status", "data-seq",
                                                      "data-attempts", "data-upstream", "data-request-id")}))
        return True

    # V2–V6 share one batch of 24 boundary/priority files
    def v2_v6(self, wanted: set[str]):
        cases = [c for c in STATUS_CASES if c[1] in wanted]
        if not cases:
            return
        v = cases[0][1]
        if not self.reset(v):
            return
        names = [c[3] for c in cases]
        if not self.submit_ok(v, "staff1", names):
            return
        rows, took = self.wait_final("staff1", names)
        for tc, vid, rule, name, _ in cases:
            self.check_status(vid, rule, f"{tc} {name}", rows.get(name))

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

        def rejected(label: str, names: list[str], sizes=None, urgent=False, vid=v):
            before = self.row_count("staff1")
            r = self.submit("staff1", names, urgent=urgent, sizes=sizes)
            after = self.rows("staff1")
            err = (r.json() or {}).get("error") if r.status else None
            self.check(vid, f"{label} → ปฏิเสธทั้งชุด · มีข้อความ submit-error · 0 แถวใหม่",
                       400 <= r.status < 500 and r.status != 429 and bool(err) and len(after) == before
                       and not any(n in after for n in names), f"HTTP {r.status} · {err!r} · แถว {before}→{len(after)}")

        accepted("TC-G1-1 ชุด 29 รูป", [f"a8_f8_s8_g1a{i:02d}.jpg" for i in range(1, 30)])
        accepted("TC-G1-2 ชุด 30 รูป", [f"a8_f8_s8_g1b{i:02d}.jpg" for i in range(1, 31)])
        rejected("TC-G1-3 ชุด 31 รูป", [f"a8_f8_s8_g1c{i:02d}.jpg" for i in range(1, 32)])
        rejected("TC-G1-4 ชุด 0 รูป", [])
        accepted("TC-G1-5 ชุด 1 รูป", ["a8_f8_s8_g1d01.jpg"])
        accepted("TC-G1-6 ชุด 2 รูป", ["a8_f8_s8_g1e01.jpg", "a8_f8_s8_g1e02.jpg"])
        accepted("TC-G2-1 5,242,879 ไบต์", ["a8_f8_s8_size_a.jpg"], {"a8_f8_s8_size_a.jpg": 5242879})
        accepted("TC-G2-2 5,242,880 ไบต์", ["a8_f8_s8_size_b.jpg"], {"a8_f8_s8_size_b.jpg": 5242880})
        rejected("TC-G2-3 5,242,881 ไบต์", ["a8_f8_s8_size_c.jpg"], {"a8_f8_s8_size_c.jpg": 5242881})
        mixed = [f"a8_f8_s8_g2m{i}.jpg" for i in range(1, 5)] + ["a8_f8_s8_size_d.jpg"]
        rejected("TC-G2-4 ชุด 4 ปกติ + 1 รูป 5,242,881 ไบต์ (4 รูปปกติก็ไม่ถูกบันทึก)", mixed,
                 {"a8_f8_s8_size_d.jpg": 5242881})
        accepted("TC-G2-5 PNG", ["a8_f8_s8_x.png"])
        for ext in (".gif", ".webp", ".pdf"):
            rejected(f"TC-G2-6/7 a8_f8_s8_x{ext}", [f"a8_f8_s8_x{ext}"])

    def v8(self):
        v = "V8"
        if not self.reset(v):
            return
        for k in (4, 5):
            names = [f"a8_f8_s8_urg{k}_{i}.jpg" for i in range(1, k + 1)]
            r = self.submit("staff1", names, urgent=True)
            rows = self.rows("staff1")
            self.check(v, f"TC-G3-{k - 3} ชุดด่วน {k} รูป → 201 · ทุกแถว data-urgent=true",
                       r.status == 201 and all(rows.get(n, {}).get("data-urgent") == "true" for n in names),
                       f"HTTP {r.status} · {[rows.get(n, {}).get('data-urgent') for n in names]}")
        names = [f"a8_f8_s8_urg6_{i}.jpg" for i in range(1, 7)]
        before = self.row_count("staff1")
        r = self.submit("staff1", names, urgent=True)
        after = self.rows("staff1")
        self.check(v, "TC-G3-3 ชุดด่วน 6 รูป → ปฏิเสธ · submit-error · 0 แถวใหม่",
                   400 <= r.status < 500 and bool((r.json() or {}).get("error")) and len(after) == before
                   and not any(n in after for n in names), f"HTTP {r.status} · แถว {before}→{len(after)}")
        names = [f"a8_f8_s8_nrm6_{i}.jpg" for i in range(1, 7)]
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

    def v9(self):
        v = "V9"
        # TC-G4-1
        if not (self.reset(v) and self.pause(v, True)):
            return
        normal = [f"a8_f8_s8_n{i:02d}.jpg" for i in range(1, 11)]
        urg = [f"a8_f8_s8_u{i:02d}.jpg" for i in range(1, 11)]
        ok = self.submit_ok(v, "staff1", normal) and self.submit_ok(v, "staff1", urg[:5], True) \
            and self.submit_ok(v, "staff1", urg[5:], True)
        rows = self.rows("staff1")
        self.check(v, "ขณะหยุด Dispatcher แถวยังไม่มี data-seq",
                   ok and all(rows.get(n, {}).get("data-seq", "x") == "" for n in normal + urg))
        if not (ok and self.pause(v, False)):
            return
        rows, took = self.wait_final("staff1", normal + urg)
        order = self._seq_order(rows, normal + urg)
        self.check(v, "data-seq 1–20 ไม่ซ้ำ ไม่ข้าม เริ่มที่ 1 (TC-G4-4)", order is not None,
                   str(sorted(rows.get(n, {}).get("data-seq") for n in normal + urg)))
        if order:
            streak, worst = 0, 0
            for i, n in enumerate(order):
                if n in urg:
                    streak += 1
                    if any(m in normal for m in order[i + 1:]):  # a normal item was still waiting
                        worst = max(worst, streak)
                else:
                    streak = 0
            self.check(v, "ไม่มีด่วนติดกันเกิน 4 ขณะมีปกติรอ", worst <= 4, f"ยาวสุด {worst}")
            n03 = order.index("a8_f8_s8_n03.jpg")
            self.check(v, "ด่วนทุกรายการถูกหยิบก่อนปกติรายการที่ 3 (n03)",
                       all(order.index(u) < n03 for u in urg), f"seq n03 = {n03 + 1}")
            want = [*urg[0:4], normal[0], *urg[4:8], normal[1], urg[8], urg[9], *normal[2:]]
            short = lambda xs: " ".join(x.split("_")[3][:3] for x in xs)  # noqa: E731
            self.check(v, "ลำดับตรง TC-G4-1 (u01–u04 · n01 · u05–u08 · n02 · u09 · u10 · n03…n10)",
                       order == want, short(order))
        # TC-G4-3 (also proves seq restarts at 1 after reset)
        if not (self.reset(v) and self.pause(v, True)):
            return
        normal = [f"a8_f8_s8_m{i}.jpg" for i in range(1, 4)]
        urg = [f"a8_f8_s8_v{i}.jpg" for i in range(1, 6)]
        if not (self.submit_ok(v, "staff1", normal) and self.submit_ok(v, "staff1", urg, True) and self.pause(v, False)):
            return
        rows, _ = self.wait_final("staff1", normal + urg)
        order = self._seq_order(rows, normal + urg)
        want = [*urg[:4], normal[0], urg[4], normal[1], normal[2]]
        self.check(v, "TC-G4-3 ปกติ 3 + ด่วน 5 → u1–u4 · n1 · u5 · n2 · n3 · seq เริ่ม 1 หลัง reset",
                   order == want, str(order and [x.split("_")[3][:2] for x in order]))

    def v10(self):
        v = "V10"
        if not self.reset(v):
            return
        single = ["a8_f8_s8_g5.jpg", "a8_f6_s6_fail2.jpg", "a8_f8_s8_poison.jpg"]
        batch = ["a8_f8_s8_p1.jpg", "a3_f3_s3_p2.jpg", "a8_f8_s8_poison_p3.jpg", "a12_f12_s0_fail2_p4.jpg"]
        if not (self.submit_ok(v, "staff1", single) and self.submit_ok(v, "staff1", batch)):
            return
        rows, took = self.wait_final("staff1", single + batch)
        for name, attempts in (("a8_f8_s8_g5.jpg", "1"), ("a8_f6_s6_fail2.jpg", "3"),
                               ("a8_f8_s8_p1.jpg", "1"), ("a3_f3_s3_p2.jpg", "1"), ("a12_f12_s0_fail2_p4.jpg", "3")):
            row = rows.get(name, {})
            self.check_status(v, "G5", name, row)
            self.check(v, f"{name} → data-attempts={attempts}", row.get("data-attempts") == attempts,
                       f"ได้ {row.get('data-attempts')}")
        for name in ("a8_f8_s8_poison.jpg", "a8_f8_s8_poison_p3.jpg"):
            row = rows.get(name, {})
            self.check(v, f"{name} → ERROR · data-attempts=3 (ไม่มีครั้งที่ 4)",
                       row.get("data-status") == "ERROR" and row.get("data-attempts") == "3",
                       f"{row.get('data-status')} attempts={row.get('data-attempts')} · {took:.1f} วินาที")

    def v11(self):
        v, rule = "V11", "G6"

        def admit(label: str, p: int, n: int, prefix: str) -> bool:
            names = [f"a8_f8_s8_{prefix}{i:02d}.jpg" for i in range(1, n + 1)]
            before = self.row_count("staff1")
            r = self.submit("staff1", names)
            after = self.row_count("staff1")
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

        def fill(tag: str) -> bool:
            if not (self.reset(v) and self.pause(v, True)):
                return False
            for b in range(6):
                if not self.submit_ok(v, "staff1", [f"a8_f8_s8_{tag}{b}_{i:02d}.jpg" for i in range(1, 31)]):
                    return False
            p = self.pending()
            return self.check(v, f"[{tag}] หยุด Dispatcher · ส่งปกติ 30 × 6 → telemetry-pending = 180", p == 180, f"{p}")

        # TC-G6-1 then 201 / 208 / 209 / urgent from P = 199 (identical in both modes)
        if fill("a"):
            admit("TC-G6-1", 180, 19, "a19_")
            p = self.pending()
            self.check(v, "telemetry-pending = 199", p == 199, f"{p}")
            admit("รายการที่ 201", 199, 2, "a201_")
            admit("TC-G6-6", 199, 9, "a208_")
            admit("TC-G6-7", 199, 10, "a209_")
            names = [f"a8_f8_s8_aurg{i}.jpg" for i in range(1, 6)]
            r = self.submit("staff1", names, urgent=True)
            p = self.pending()
            self.check(v, "ชุดด่วน 5 รูปที่ P = 199 → รับ · telemetry-pending ยัง 199", r.status == 201 and p == 199,
                       f"HTTP {r.status} pending={p}")
        # TC-G6-3
        if fill("b"):
            admit("TC-G6-3", 180, 21, "b21_")
            p = self.pending()
            self.check(v, "หลัง 429 telemetry-pending ยัง 180", p == 180, f"{p}")
        # TC-G6-2 (boundary P+n = 200) → G6-4 · G6-5 · G6-8
        if fill("c"):
            took = admit("TC-G6-2", 180, 20, "c20_")
            p = self.pending()
            self.check_value(v, rule, "TC-G6-2 telemetry-pending หลังส่ง", p, 200, 180)
            if took:  # BUG_MODE=0: P is now 200
                admit("TC-G6-4", 200, 1, "c1_")
                names = [f"a8_f8_s8_curg{i}.jpg" for i in range(1, 6)]
                r = self.submit("staff1", names, urgent=True)
                p = self.pending()
                self.check(v, "TC-G6-5 ชุดด่วน 5 รูปที่ P = 200 → รับ · telemetry-pending ยัง 200",
                           r.status == 201 and p == 200, f"HTTP {r.status} pending={p}")
            else:
                self.info(v, "ข้าม TC-G6-4/5 (ไปถึง P = 200 ไม่ได้เพราะ 200 ถูกปฏิเสธ)")
            self.pause(v, False)
            t0 = time.monotonic()
            while time.monotonic() - t0 < self.a.timeout and self.pending() != 0:
                time.sleep(1)
            p = self.pending()
            names = [f"a8_f8_s8_c30_{i:02d}.jpg" for i in range(1, 31)]
            r = self.submit("staff1", names)
            self.check(v, "TC-G6-8 เปิด Dispatcher รอคิวว่าง → ส่งปกติ 30 รูป → รับ", p == 0 and r.status == 201,
                       f"pending={p} · HTTP {r.status} · รอ {time.monotonic() - t0:.1f} วินาที")
        self.reset(v)  # leaves the dispatcher running

    def v12(self):
        v = "V12"
        if not self.reset(v):
            return
        names = ["a7_f6_s6.jpg", "a8_f8_s8_poison_v12.jpg"]
        if not self.submit_ok(v, "staff1", names):
            return
        rows, _ = self.wait_final("staff1", names)
        target, err_item = names
        self.check(v, "รายการตั้งต้น a7_f6_s6.jpg → WARN · data-original-status=WARN",
                   rows.get(target, {}).get("data-status") == "WARN"
                   and rows.get(target, {}).get("data-original-status") == "WARN", str(rows.get(target)))
        rev = self.rows("reviewer1")
        self.check(v, "reviewer1 เห็น override-open ในแถว WARN", rev.get(target, {}).get("has_override") is True)
        self.check(v, "TC-G8-10 แถว ERROR ไม่มี override-open", rows.get(err_item, {}).get("data-status") == "ERROR"
                   and rev.get(err_item, {}).get("has_override") is False, str(rev.get(err_item, {}).get("data-status")))
        for user in ("staff1", "staff2", "admin1"):
            _, doc = self.page(user, "/results")
            self.check(v, f"TC-G8-8 {user} ไม่เห็น override-open", not doc.all("override-open"))
        ids = self.item_ids()
        iid = ids.get(target)
        if not self.check(v, "หา item id ของ a7_f6_s6.jpg จาก GET /api/results (reviewer1)", bool(iid)):
            return
        for user in ("staff1", "staff2", "admin1"):
            r = self.override(user, iid, "OK", "เหตุผลยาวพอแน่นอน")
            self.check(v, f"TC-G8-8 {user} POST /api/override → 403", r.status == 403, f"HTTP {r.status}")
        steps = [  # (TC, reason, target status, accepted?)
            ("TC-G8-1", "abcdefghi", "OK", False),
            ("TC-G8-7", "   abcdefghi  ", "OK", False),
            ("TC-G8-4", "ตู้ว่างมา", "OK", False),
            ("TC-G8-2", "abcdefghij", "OK", True),
            ("TC-G8-3", "abcdefghijk", "ALERT", True),
            ("TC-G8-5", "ตู้ว่างมาก", "WARN", True),
            ("TC-G8-6", "นับพลาดจริง", "INVALID", True),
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
        self.check(v, "TC-G8-9 แก้หลายครั้งแล้ว data-original-status ยังเป็น WARN",
                   self.rows("staff1").get(target, {}).get("data-original-status") == "WARN")
        eid = ids.get(err_item)
        r = self.override("reviewer1", eid, "OK", "abcdefghijk") if eid else None
        self.check(v, "TC-G8-10 แก้รายการ ERROR ผ่าน API → ปฏิเสธ",
                   r is not None and 400 <= r.status < 500 and self.rows("reviewer1").get(err_item, {}).get("data-status") == "ERROR",
                   f"HTTP {r.status if r else '-'}")

    def v13(self):
        v = "V13"
        today = bangkok_today()

        def mk(kind: str, k: int, tag: str) -> list[str]:
            pre = {"OK": "a8_f8_s8", "WARN": "a7_f6_s6", "ALERT": "a3_f3_s3", "INVALID": "a0_f0_s0",
                   "ERROR": "a8_f8_s8_poison"}[kind]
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

        def expect_row(label: str, unit: str, rate: str, alert: str, **counts) -> dict:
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
            r = self.override("reviewer1", iid or "", to, "ตรวจภาพซ้ำแล้วนับใหม่")
            if r.status != 200:
                self.check(v, f"แก้ผล {name} → {to}", False, f"HTTP {r.status} {r.text[:100]}")

        def csv_vs_rows(label: str):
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
            self.check(v, f"{label} CSV ตรงกับ report-row ทุกคอลัมน์ (TC-G11-3)",
                       sorted(lines[1:]) == want and len(want) == 2, f"csv={lines[1:]} · rows={want}")
            return lines

        # page contract
        rows, doc = self.report()
        d = doc.all("report-date")
        self.check(v, f"/report เปิดมาเป็นวันนี้ (Asia/Bangkok {today}) · report-date type=date · 1 แถวต่อหน่วยงาน",
                   bool(d) and d[0]["attrs"].get("type") == "date" and d[0]["attrs"].get("value") == today
                   and sorted(rows) == ["U1", "U2"], f"{d[0]['attrs'] if d else None} · {sorted(rows)}")

        # TC-G10-1 / TC-G10-3: below / above the 60.0 line
        if not self.reset(v):
            return
        if send("staff1", {"OK": 82, "WARN": 27, "ALERT": 28}, "b"):
            expect_row("TC-G10-1 82·27·28", "U1", "59.9", "red", total=137, n_ok=82, n_warn=27, n_alert=28)
            if send("staff1", {"OK": 1}, "c"):
                expect_row("TC-G10-3 83·27·28", "U1", "60.1", "none", total=138, n_ok=83)
        # TC-G10-2 (on the line) · TC-G9-5 · TC-G11-1/2/3 · TC-G9-7 · TC-G9-3 · TC-G9-6 · TC-G9-9
        if not self.reset(v):
            return
        names = send("staff1", {"OK": 3, "WARN": 1, "ALERT": 1}, "d")
        if names:
            expect_row("TC-G10-2 3·1·1", "U1", "60.0", "none", total=5, n_ok=3, n_warn=1, n_alert=1)
            expect_row("TC-G9-5 ไม่มีรูป", "U2", "NA", "none", total=0)
            lines = csv_vs_rows("TC-G11")
            self.check(v, "TC-G11-2 CSV มี U1,5,3,1,1,0,0,60.0 และ U2,0,0,0,0,0,0,NA",
                       f"{today},U1,5,3,1,1,0,0,60.0" in lines and f"{today},U2,0,0,0,0,0,0,NA" in lines, str(lines[1:]))
            override_by_name(mk("OK", 1, "d")[0], "ALERT")
            expect_row("TC-G9-7 แก้ OK→ALERT", "U1", "40.0", "red", n_alert=2)
            override_by_name(mk("OK", 1, "d")[0], "OK")
            expect_row("แก้กลับ ALERT→OK", "U1", "60.0", "none", n_ok=3)
            if send("staff1", {"INVALID": 2, "ERROR": 1}, "e"):
                expect_row("TC-G9-3 + INVALID 2 + ERROR 1", "U1", "60.0", "none", total=8, n_invalid=2, n_error=1)
            override_by_name(mk("WARN", 1, "d")[0], "OK")
            expect_row("TC-G9-6 แก้ WARN→OK", "U1", "80.0", "none", n_ok=4)
            if send("staff2", {"OK": 2}, "f"):
                rows = expect_row("TC-G9-9 staff2 ส่ง OK 2", "U2", "100.0", "none", total=2)
                self.check(v, "TC-G9-9 U1 ไม่เปลี่ยน (80.0)", rows.get("U1", {}).get("data-ok-rate") == "80.0")
            csv_vs_rows("หลังแก้ผล")
        # TC-G9-1 (half-up 6.25 → 6.3) · TC-G9-2 (66.7) on separate units
        if not self.reset(v):
            return
        if send("staff1", {"OK": 1, "WARN": 7, "ALERT": 8}, "g") and send("staff2", {"OK": 2, "WARN": 1}, "h"):
            expect_row("TC-G9-1 1·7·8", "U1", "6.3", "red", total=16)
            expect_row("TC-G9-2 2·1·0", "U2", "66.7", "none", total=3)
        # TC-G9-4 (NA) → TC-G9-8 (override INVALID → OK)
        if not self.reset(v):
            return
        names = send("staff1", {"INVALID": 2}, "i")
        if names:
            expect_row("TC-G9-4 มีแต่ INVALID 2", "U1", "NA", "none", total=2, n_invalid=2)
            override_by_name(names[0], "OK")
            expect_row("TC-G9-8 แก้ INVALID→OK", "U1", "100.0", "none", n_ok=1, n_invalid=1)

    def v14(self):
        v = "V14"
        if not self.reset(v):
            return
        if not (self.submit_ok(v, "staff1", ["a8_f8_s8_g12u1.jpg"]) and self.submit_ok(v, "staff2", ["a8_f8_s8_g12u2.jpg"])):
            return
        s2 = self.rows("staff2")
        self.check(v, "TC-G12-1 staff2 เปิด /results ไม่เห็นแถว U1",
                   all(a.get("data-unit") == "U2" for a in s2.values()) and "a8_f8_s8_g12u1.jpg" not in s2,
                   f"{sorted(s2)}")
        body = self.req("GET", "/api/results", user="staff2").json() or {}
        api_rows = body.get("rows", []) if isinstance(body, dict) else body
        self.check(v, "TC-G12-1 staff2 ยิง GET /api/results โดยตรงไม่ได้ข้อมูล U1",
                   not any(isinstance(r, dict) and r.get("unit") == "U1" for r in api_rows or []))
        rv = self.rows("reviewer1")
        self.check(v, "TC-G12-2 reviewer1 เห็นแถวของ U1 และ U2", {"U1", "U2"} <= {a.get("data-unit") for a in rv.values()})
        before = self.row_count("reviewer1")
        r = self.submit("admin1", ["a8_f8_s8_admin.jpg"])
        self.check(v, "TC-G12-3 admin1 POST /api/submit → 403 · ไม่มีรายการใหม่",
                   r.status == 403 and self.row_count("reviewer1") == before, f"HTTP {r.status}")
        r, doc = self.page("admin1", "/submit")
        self.check(v, "TC-G12-3 admin1 เปิด /submit → 403/redirect /login · ไม่มี submit-files",
                   (r.status == 403 or (r.status in (302, 303, 307, 308) and "/login" in r.location))
                   and not doc.all("submit-files"), f"HTTP {r.status} {r.location}")
        iid = self.item_ids().get("a8_f8_s8_g12u1.jpg", "")
        r = self.override("admin1", iid, "WARN", "abcdefghijk")
        self.check(v, "TC-G12-4 admin1 แก้ผล → 403", r.status == 403, f"HTTP {r.status}")
        for user, path, tid in (("staff1", "/telemetry", "telemetry-pending"), ("staff1", "/report", "report-row"),
                                ("staff2", "/telemetry", "telemetry-pending")):
            r, doc = self.page(user, path)
            self.check(v, f"TC-G12-5/6 {user} เปิด {path} → 403 หรือ redirect /login",
                       (r.status == 403 or (r.status in (302, 303, 307, 308) and "/login" in r.location))
                       and not doc.all(tid), f"HTTP {r.status} {r.location}")
        r, doc = self.page("admin1", "/telemetry")
        self.check(v, "TC-G12-7 admin1 เปิด /telemetry เห็น telemetry-pending และ upstream-row",
                   r.status == 200 and bool(doc.all("telemetry-pending")) and bool(doc.all("upstream-row")),
                   f"HTTP {r.status} · upstream-row {len(doc.all('upstream-row'))}")
        for path in ("/results", "/submit", "/report", "/telemetry"):
            r = self.req("GET", path)
            self.check(v, f"TC-G12-8 ยังไม่ล็อกอินเปิด {path} → redirect /login",
                       r.status in (302, 303, 307, 308) and "/login" in r.location, f"HTTP {r.status} {r.location}")
        r = self.req("GET", "/api/results")
        self.check(v, "ยังไม่ล็อกอิน GET /api/results → 401", r.status == 401, f"HTTP {r.status}")

    def v15(self):
        v = "V15"
        if not self.reset(v):
            return
        names = [f"a8_f8_s8_lb{i:02d}.jpg" for i in range(1, 31)]
        if not self.submit_ok(v, "staff1", names):
            return
        rows, took = self.wait_final("staff1", names, 90)
        self.check(v, "ชุด 30 รายการได้สถานะสุดท้ายครบภายใน 60 วินาที",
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
        compose = self.a.compose.split()

        def dc(*args: str) -> subprocess.CompletedProcess:
            return subprocess.run([*compose, *args], cwd=self.a.compose_dir, capture_output=True, text=True, timeout=180)

        try:
            res = dc("stop", "mock-ai-1")
        except (OSError, subprocess.SubprocessError) as err:
            self.check(v, f"{self.a.compose} stop mock-ai-1", False, str(err))
            return
        if not self.check(v, f"{self.a.compose} stop mock-ai-1", res.returncode == 0, (res.stderr or res.stdout).strip()[-160:]):
            return
        try:
            time.sleep(10)
            names = [f"a8_f8_s8_fo{i:02d}.jpg" for i in range(1, 21)]
            if self.submit_ok(v, "staff1", names):
                rows, took = self.wait_final("staff1", names, max(self.a.timeout, 120))
                st = [rows.get(n, {}).get("data-status") for n in names]
                self.check(v, "TC-LB-2 ส่ง 20 รายการหลัง stop mock-ai-1 → สถานะสุดท้ายครบ 20 ไม่มี ERROR",
                           all(s in FINAL and s != "ERROR" for s in st),
                           f"{ {s: st.count(s) for s in set(st)} } · {took:.1f} วินาที")
                _, ups = self.telemetry()
                self.info(v, "upstream-row หลัง stop",
                          " · ".join(f"{u.get('data-upstream')}={u.get('data-state')}/{u.get('data-count')}" for u in ups))
        finally:
            res = dc("start", "mock-ai-1")
            self.check(v, f"{self.a.compose} start mock-ai-1 (คืนสภาพ)", res.returncode == 0,
                       (res.stderr or res.stdout).strip()[-160:])
        # TC-LB-3 (informational): both upstreams take work again
        time.sleep(12)
        _, before = self.telemetry()
        names = [f"a8_f8_s8_fb{i:02d}.jpg" for i in range(1, 21)]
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
        print(f"ShopSnap smoke test · {self.base} · {mode} · {datetime.now(timezone.utc).isoformat(timespec='seconds')}")
        if not self.v1():
            print("\nหยุด: /api/health ไม่ตอบ 200")
            return max(self.failures, 1)
        if not all(self.cookies.values()):
            print("\nหยุด: ล็อกอินไม่ครบ 4 บัญชี")
            return max(self.failures, 1)
        self.v2_v6(only & {"V2", "V3", "V4", "V5", "V6"})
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
            self.check("V17", "BUG_MODE=1 ล้มเฉพาะ R1(T=20) R4(T=45) G6(P+n=200) · ≥ 3 กติกาในกลุ่ม R1–R4/G3–G6",
                       set(failed_rules) == BUG_RULES, f"ล้ม {failed_rules}")
        print(f"\n{'ALL PASSED' if self.failures == 0 else f'{self.failures} FAILED'}")
        for ln in self.fail_lines:
            print("  " + ln)
        return self.failures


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
    ap.add_argument("--skip-docker", action="store_true", help="skip V16 (needs docker on this host)")
    return Smoke(ap.parse_args()).run()


if __name__ == "__main__":
    sys.exit(main())
