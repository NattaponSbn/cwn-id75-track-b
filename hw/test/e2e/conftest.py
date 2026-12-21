"""conftest.py · ชุดทดสอบ E2E ของ ShopSnap (โจทย์ข้อ 4 · แทร็ก B · ระยะ D · AI_MODE=mock)

ดัดแปลงจาก refA/e2e/conftest.py (ส่วน Api/Recorder/GIF/results hook คงเดิม) ให้ตรงกับโค้ด B จริง
- ส่งงาน: POST /api/submit (multipart ส่วน `files` ซ้ำได้ + `urgent`) · สำเร็จ 201 · G1–G3 = 422 + code · G6 = 429 + Retry-After
- แก้ผล: POST /api/override {itemId,status,reason} · รายการ: GET /api/results · รายงาน: GET /api/report?date= และ /api/report/csv?date=
- ฝั่ง B อ่านขนาดภาพจาก header จริง (PNG IHDR / JPEG SOFn) → ไฟล์ที่อ่านไม่ได้ (hello, 0 ไบต์) = 422 G2
  และ R4 ใช้ด้านสั้นของภาพจริง (< 50 px = INVALID) จึงต้องสร้างภาพขนาดพิกเซลจริง

สิ่งที่ไฟล์นี้ให้
- ค่าตั้ง: BASE_URL (หรือ SS_BASE_URL) ค่าเริ่ม http://localhost:8080 · TEST_KEY ค่าเริ่ม hw-test-key
  · SS_PASSWORD ค่าเริ่ม Hw-test-pass · EVIDENCE_DIR ค่าเริ่ม test/evidence/gif · HEADLESS=0 เปิดหน้าต่างเบราว์เซอร์
  · RECORD_GIF=0 ปิดการอัด GIF · KEEP_FRAMES=1 เก็บ PNG ดิบไว้ · RESULTS_RESET=1 ล้าง results.jsonl ตอนเริ่มรอบ
- fixture: base_url · test_key · api (reset/dispatcher/login/submit/results/override/report ผ่าน urllib)
  · page · new_page (หน้าใหม่ cookie แยก) · login (ล็อกอินผ่าน UI จริง) · logout · goto · snap · evidence_card · note
  · make_image (กำหนด กว้าง×สูง / รูปแบบ / ขนาดไบต์ได้) · td_file (สร้างไฟล์ตามชื่อใน TEST-DATA.md เช่น 's49/kA_f90_d100.jpg')
  · sized_files (5242879/5242880/5242881 ไบต์ ยังเป็น PNG/JPEG ที่อ่าน header ได้) · fake_jpg (ข้อความ hello) · empty_file (0 ไบต์)
- ตัวช่วยไม่ใช่ fixture: mock_name(k, f, d) · expect_status(conf, desc_len, cat, w, h) (คำนวณจากกติกา R1–R4 ของ B)
  · ok_rate(ok, warn, alert) · is_red(rate) (เส้นแดง G10 ของ B = 75.0) · read_short_side(bytes) · wait_until
- marker: @pytest.mark.tc('TC-R1-1') · ใช้ต่อ param ได้: pytest.param(..., marks=pytest.mark.tc('TC-R1-2'))
  หรือใส่ที่ฟังก์ชันเป็น tc('TC-A', 'TC-B', ...) ตามลำดับ param · หรือ tc({'<param id>': 'TC-A'})
- GIF ต่อ TC: บันทึกเฟรมทุกครั้งที่เรียก snap(page) (login/goto เรียกให้อัตโนมัติ และเก็บเฟรมสุดท้ายตอนจบเทสต์เสมอ)
  แล้วประกอบเป็น EVIDENCE_DIR/<TC>.gif · 10 fps · กว้าง 960 px · ≤ 20 วินาที (≤ 200 เฟรม) · ≤ 3 MB
  ทั้งเทสต์ที่ผ่านและล้ม · ใช้ Pillow ถ้าไม่ได้ใช้ ffmpeg
- ผลต่อ TC: ต่อท้าย EVIDENCE_DIR/results.jsonl 1 บรรทัดต่อ 1 test item
  {"tc", "outcome" (PASS/FAIL/BLOCKED), "duration", "note", "nodeid", "pytest_outcome", "gif", "gif_bytes", "gif_frames", "ts"}
"""
from __future__ import annotations

import base64
import io
import json
import os
import re
import shutil
import struct
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import zlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable

import pytest

try:  # Pillow เป็นตัวเลือก: ใช้สร้างภาพจริงและประกอบ GIF
    from PIL import Image, ImageDraw

    HAVE_PIL = True
except Exception:  # pragma: no cover
    HAVE_PIL = False

# ---------------------------------------------------------------- ค่าตั้ง
BASE_URL = (os.environ.get("BASE_URL") or os.environ.get("SS_BASE_URL") or "http://localhost:8080").rstrip("/")
TEST_KEY = os.environ.get("TEST_KEY", "hw-test-key")
PASSWORD = os.environ.get("SS_PASSWORD", "Hw-test-pass")
EVIDENCE_DIR = Path(os.environ.get("EVIDENCE_DIR") or Path(__file__).resolve().parent.parent / "evidence" / "gif")
HEADLESS = os.environ.get("HEADLESS", "1") != "0"
RECORD_GIF = os.environ.get("RECORD_GIF", "1") != "0"
KEEP_FRAMES = os.environ.get("KEEP_FRAMES", "0") == "1"
VIEWPORT = {"width": 1280, "height": 800}

GIF_W, GIF_H = 960, 600          # 1280×800 ย่อเหลือ 960×600
GIF_FPS = 10
GIF_MAX_FRAMES = 20 * GIF_FPS    # ≤ 20 วินาที
GIF_MAX_BYTES = 3 * 1024 * 1024  # ≤ 3 MB
BAR_H = 6                        # แถบเวลาด้านล่าง ทำให้ทุกเฟรมต่างกัน (Pillow จะไม่รวมเฟรมซ้ำ → 10 fps จริง)

# บัญชีทดสอบ (REQUIREMENTS FR-01 · โจทย์กลาง) · รหัสผ่าน Hw-test-pass ทุกบัญชี · ค่า = หน่วยงาน
ACCOUNTS = {"staff1": "U1", "staff2": "U2", "reviewer1": "*", "admin1": None}
ROLE_ALIASES = {"staff": "staff1", "staff_u1": "staff1", "staff_u2": "staff2", "reviewer": "reviewer1", "admin": "admin1"}

# G2 ของ B: ขนาด > 5,242,880 ไบต์ = ปฏิเสธ (เท่ากับรับ) · นามสกุล .jpg .jpeg .png เท่านั้น
G2_LIMIT = 5 * 1024 * 1024       # 5,242,880 ไบต์
SIZED = {"below": G2_LIMIT - 1, "exact": G2_LIMIT, "above": G2_LIMIT + 1}

# ขนาดภาพมาตรฐานของ TEST-DATA.md (กว้าง × สูง) · โฟลเดอร์ sNN = NN×80 · sNNl = 80×NN (แนวนอน)
DEFAULT_WH = (60, 80)
MOCK_DEFAULT = "kA_f90_d100"     # ชื่อที่ไม่ตรงแบบ → mock ใช้ค่าตั้งต้นนี้

# กติกา B (คำนวณผลคาดหวังเอง ไม่ import จากโค้ดเว็บ)
CONF_OK_MIN, CONF_WARN_MIN = 80, 50     # R1: ≥80 OK · 50–79 WARN · <50 ALERT
DESC_MIN, DESC_MAX = 20, 200            # R2: <20 หรือ >200 → อย่างน้อย WARN
LABEL_CHECK_KIND = "P"                  # R3: Personal Care → อย่างน้อย WARN
MIN_SHORT_SIDE = 50                     # R4: ด้านสั้น < 50 px → INVALID
SUBMIT_PATH = "/api/submit"             # เอกสารเขียน /api/batches แต่โค้ดจริงคือ /api/submit
RED_BELOW = 75.0                        # G10 ของ B (แทร็ก A ใช้ 60.0)
KIND_NAMES = {"A": "Apparel", "P": "Personal Care", "C": "C", "F": "F"}  # ใช้ตรวจ R3 เท่านั้น (เฉพาะ P ที่มีผล)

# JPEG 8×8 ที่ถอดรหัสได้จริง (ใช้เมื่อไม่มี Pillow; ขนาดอื่นจะแก้ค่าใน SOF0 ให้ header ตรงกับที่ขอ)
_FALLBACK_JPEG = base64.b64decode(
    "/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAYEBQYFBAYGBQYHBwYIChAKCgkJChQODwwQFxQYGBcUFhYaHSUfGhsjHBYWICwgIyYnKSop"
    "GR8tMC0oMCUoKSj/2wBDAQcHBwoIChMKChMoGhYaKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgo"
    "KCj/wAARCAAIAAgDASIAAhEBAxEB/8QAHwAAAQUBAQEBAQEAAAAAAAAAAAECAwQFBgcICQoL/8QAtRAAAgEDAwIEAwUFBAQAAAF9AQID"
    "AAQRBRIhMUEGE1FhByJxFDKBkaEII0KxwRVS0fAkM2JyggkKFhcYGRolJicoKSo0NTY3ODk6Q0RFRkdISUpTVFVWV1hZWmNkZWZnaGlq"
    "c3R1dnd4eXqDhIWGh4iJipKTlJWWl5iZmqKjpKWmp6ipqrKztLW2t7i5usLDxMXGx8jJytLT1NXW19jZ2uHi4+Tl5ufo6erx8vP09fb3"
    "+Pn6/8QAHwEAAwEBAQEBAQEBAQAAAAAAAAECAwQFBgcICQoL/8QAtREAAgECBAQDBAcFBAQAAQJ3AAECAxEEBSExBhJBUQdhcRMiMoEI"
    "FEKRobHBCSMzUvAVYnLRChYkNOEl8RcYGRomJygpKjU2Nzg5OkNERUZHSElKU1RVVldYWVpjZGVmZ2hpanN0dXZ3eHl6goOEhYaHiImK"
    "kpOUlZaXmJmaoqOkpaanqKmqsrO0tba3uLm6wsPExcbHyMnK0tPU1dbX2Nna4uPk5ebn6Onq8vP09fb3+Pn6/9oADAMBAAIRAxEAPwDA"
    "ooor70+JP//Z"
)


# ---------------------------------------------------------------- pytest hooks: marker · header · ผล
def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "tc(*ids): รหัส TC ของเทสต์ (ใช้ต่อ param ได้) เช่น tc('TC-R1-1')")
    config.addinivalue_line("markers", "tz_window: รันเฉพาะช่วง 00:10–06:50 เวลาไทย (pytest -m tz_window)")
    config.addinivalue_line("markers", "slow: เทสต์ที่ใช้รายการจำนวนมาก/นาน")
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    if os.environ.get("RESULTS_RESET") == "1" and not hasattr(config, "workerinput"):
        (EVIDENCE_DIR / "results.jsonl").write_text("", encoding="utf-8")


def pytest_report_header(config: pytest.Config) -> list[str]:
    try:
        with urllib.request.urlopen(f"{BASE_URL}/api/health", timeout=5) as r:
            health = f"{r.status} {r.read(200).decode('utf-8', 'replace')}"
    except Exception as e:  # ไม่ล้มทั้งรอบ ให้ TC-SYS-1 เป็นตัวตัดสิน
        health = f"ไม่ตอบ ({e.__class__.__name__}: {e})"
    return [f"ShopSnap (B) BASE_URL={BASE_URL} · /api/health → {health}",
            f"EVIDENCE_DIR={EVIDENCE_DIR} · GIF={'on' if RECORD_GIF else 'off'} · Pillow={'yes' if HAVE_PIL else 'no'}"]


def _safe(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", s).strip("_") or "test"


def resolve_tc(item: pytest.Item) -> str:
    """หารหัส TC ของ item: มาร์กระดับ param ก่อน → มาร์กระดับฟังก์ชัน (หลายค่า = ตามลำดับ param / dict = ตาม param id)."""
    callspec = getattr(item, "callspec", None)
    if callspec is not None:
        for m in callspec.marks:
            if m.name == "tc" and m.args and isinstance(m.args[0], str):
                return m.args[0]
    m = item.get_closest_marker("tc")
    if m is None or not m.args:
        return _safe(item.name)  # ไม่มี marker: ใช้ชื่อเทสต์แทน (หมายเหตุใน results.jsonl)
    first = m.args[0]
    if isinstance(first, dict):
        if callspec is not None and callspec.id in first:
            return first[callspec.id]
        return _safe(item.name)
    if len(m.args) == 1 or callspec is None:
        return first
    idx = list(callspec.indices.values())
    if len(idx) == 1 and idx[0] < len(m.args):
        return m.args[idx[0]]
    return f"{first}[{callspec.id}]"


_RESULT_KEY = pytest.StashKey[dict]()
_NOTES_KEY = pytest.StashKey[list]()
_GIF_KEY = pytest.StashKey[dict]()


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item: pytest.Item, call: pytest.CallInfo):
    outcome = yield
    rep: pytest.TestReport = outcome.get_result()
    reports = item.stash.setdefault(_RESULT_KEY, {})
    reports[rep.when] = rep
    if rep.when == "teardown":
        _write_result(item, reports)


def _short(rep: pytest.TestReport) -> str:
    crash = getattr(rep.longrepr, "reprcrash", None)
    if crash is not None:
        msg = str(crash.message)
    elif isinstance(rep.longrepr, tuple) and len(rep.longrepr) == 3:  # skip: (file, line, reason)
        msg = re.sub(r"^Skipped:\s*", "", str(rep.longrepr[2]))
    else:
        msg = str(rep.longrepr or "")
    return re.sub(r"\s*\n\s*", " ⏎ ", msg.strip())[:400]


def _write_result(item: pytest.Item, reports: dict) -> None:
    setup, callr, teardown = reports.get("setup"), reports.get("call"), reports.get("teardown")
    notes: list[str] = list(item.stash.get(_NOTES_KEY, []))
    xfail = hasattr(callr, "wasxfail") or hasattr(setup, "wasxfail")
    if setup is not None and setup.failed:
        outcome, raw = "BLOCKED", "error"
        notes.insert(0, f"setup error: {_short(setup)}")
    elif setup is not None and setup.skipped:
        outcome, raw = "BLOCKED", "xfailed" if xfail else "skipped"
        notes.insert(0, f"{'xfail' if xfail else 'skipped'}: {_short(setup)}")
    elif callr is not None and callr.skipped and xfail:
        outcome, raw = "FAIL", "xfailed"
        notes.insert(0, f"xfail: {callr.wasxfail}")
    elif callr is not None and callr.skipped:
        outcome, raw = "BLOCKED", "skipped"
        notes.insert(0, f"skipped: {_short(callr)}")
    elif callr is not None and callr.failed:
        outcome, raw = "FAIL", "failed"
        notes.insert(0, _short(callr))
    else:
        outcome, raw = "PASS", "xpassed" if xfail else "passed"
    if teardown is not None and teardown.failed:
        notes.append(f"teardown error: {_short(teardown)}")
        if outcome == "PASS":
            outcome, raw = "FAIL", "error"
    tc = resolve_tc(item)
    if item.get_closest_marker("tc") is None and not any(
            m.name == "tc" for m in getattr(getattr(item, "callspec", None), "marks", [])):
        notes.append("ไม่มี marker tc ใช้ชื่อเทสต์แทน")
    gif = item.stash.get(_GIF_KEY, {})
    if gif.get("error"):
        notes.append(f"gif: {gif['error']}")
    row = {
        "tc": tc,
        "outcome": outcome,
        "duration": round(sum(r.duration for r in reports.values()), 3),
        "note": " | ".join(n for n in notes if n),
        "nodeid": item.nodeid,
        "pytest_outcome": raw,
        "gif": gif.get("path"),
        "gif_bytes": gif.get("bytes"),
        "gif_frames": gif.get("frames"),
        "ts": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
    }
    with open(EVIDENCE_DIR / "results.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


# ---------------------------------------------------------------- ค่าพื้นฐาน
@pytest.fixture(scope="session")
def base_url() -> str:
    return BASE_URL


@pytest.fixture(scope="session")
def test_key() -> str:
    return TEST_KEY


@pytest.fixture
def note(request: pytest.FixtureRequest) -> Callable[[str], None]:
    """note('ข้อความ') → ไปอยู่ในช่อง note ของ results.jsonl"""
    notes = request.node.stash.setdefault(_NOTES_KEY, [])
    return lambda text: notes.append(str(text))


# ---------------------------------------------------------------- API ผ่าน urllib
class Resp:
    def __init__(self, status: int, headers: dict[str, str], body: bytes, set_cookies: list[str]):
        self.status, self.headers, self.body, self.set_cookies = status, headers, body, set_cookies

    @property
    def text(self) -> str:
        return self.body.decode("utf-8", "replace")

    def json(self) -> Any:
        return json.loads(self.body or b"null")

    def header(self, name: str) -> str | None:
        return self.headers.get(name.lower())

    def __repr__(self) -> str:
        return f"<Resp {self.status} {self.text[:120]!r}>"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **kw):  # ให้เห็นรหัส 3xx ตรง ๆ (ตรวจการพากลับ /login)
        return None


class Api:
    """เรียก API ของเว็บด้วย urllib · ไม่ raise เมื่อได้ 4xx/5xx (คืน Resp ให้ assert เอง)"""

    def __init__(self, base_url: str, test_key: str):
        self.base_url, self.test_key = base_url, test_key
        self.paused = False
        self._sessions: dict[str, str] = {}
        self._opener = urllib.request.build_opener(_NoRedirect)

    def request(self, method: str, path: str, *, json_body: Any = None, data: bytes | None = None,
                headers: dict[str, str] | None = None, cookie: str | None = None,
                content_type: str | None = None, timeout: float = 30) -> Resp:
        h = dict(headers or {})
        if json_body is not None:
            data, content_type = json.dumps(json_body).encode(), "application/json"
        if content_type:
            h["Content-Type"] = content_type
        if cookie:
            h["Cookie"] = cookie
        url = path if path.startswith("http") else f"{self.base_url}{path}"
        req = urllib.request.Request(url, data=data, method=method.upper(), headers=h)
        try:
            r = self._opener.open(req, timeout=timeout)
        except urllib.error.HTTPError as e:
            r = e
        with r:
            body = r.read()
            hdrs = {k.lower(): v for k, v in r.headers.items()}
            return Resp(r.status if hasattr(r, "status") else r.code, hdrs, body, r.headers.get_all("Set-Cookie") or [])

    def get(self, path: str, **kw) -> Resp:
        return self.request("GET", path, **kw)

    def post(self, path: str, **kw) -> Resp:
        return self.request("POST", path, **kw)

    # --- API ทดสอบ (X-Test-Key)
    def _test_post(self, path: str, body: Any = None) -> Resp:
        r = self.post(path, json_body=body if body is not None else {}, headers={"X-Test-Key": self.test_key})
        assert r.status == 200, f"{path} ตอบ {r.status}: {r.text[:200]}"
        return r

    def reset(self) -> dict:
        """POST /api/test/reset: ล้างข้อมูล · Dispatcher ทำงาน · data-seq กลับ 0"""
        self.paused = False
        return self._test_post("/api/test/reset").json()

    def dispatcher(self, paused: bool) -> dict:
        r = self._test_post("/api/test/dispatcher", {"paused": bool(paused)}).json()
        self.paused = bool(paused)
        return r

    def pause(self) -> dict:
        return self.dispatcher(True)

    def resume(self) -> dict:
        return self.dispatcher(False)

    def health(self) -> Resp:
        return self.get("/api/health", timeout=10)

    # --- ล็อกอินและส่งงานผ่าน API
    def login(self, username: str, password: str = PASSWORD) -> tuple[str | None, Resp]:
        """คืน ('cc_session=...', Resp) · ล็อกอินไม่ได้คืน (None, Resp) · cookie ของ B ชื่อ cc_session (lib/auth.ts)"""
        r = self.post("/api/auth/login", json_body={"username": username, "password": password})
        for c in r.set_cookies:
            m = re.match(r"\s*(cc_session=[^;]*)", c)
            if m and m.group(1) != "cc_session=":
                return m.group(1), r
        return None, r

    def session(self, user: str) -> str:
        """cookie ของบัญชี (ล็อกอินผ่าน API ครั้งเดียวต่อ fixture) · ล็อกอินไม่ได้ = AssertionError"""
        user = ROLE_ALIASES.get(user, user)
        if user not in self._sessions:
            cookie, r = self.login(user)
            assert cookie, f"ล็อกอิน {user} ผ่าน API ไม่ได้: {r}"
            self._sessions[user] = cookie
        return self._sessions[user]

    def submit(self, cookie: str | None, files: Iterable[str | Path | tuple[str, bytes]], urgent: bool = False,
               timeout: float = 60) -> Resp:
        """POST /api/submit แบบ multipart (ส่วน `files` ซ้ำได้ + `urgent`) ตาม web/app/api/submit/route.ts
        files: Path (ใช้ชื่อไฟล์ส่วนท้ายเป็น filename เช่น .../s49/kA_f90_d100.jpg → kA_f90_d100.jpg)
               หรือ (ชื่อไฟล์, ไบต์) · cookie: 'cc_session=...' หรือชื่อบัญชี เช่น 'staff1'"""
        if cookie and "=" not in cookie:
            cookie = self.session(cookie)
        boundary = f"----ss{uuid.uuid4().hex}"
        parts: list[bytes] = []
        for f in files:
            if isinstance(f, tuple):
                name, data = f
            else:
                name, data = Path(f).name, Path(f).read_bytes()
            ext = Path(name).suffix.lower()
            ctype = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif",
                     ".webp": "image/webp", ".pdf": "application/pdf"}.get(ext, "application/octet-stream")
            parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="files"; filename="{name}"\r\n'
                         f"Content-Type: {ctype}\r\n\r\n".encode() + data + b"\r\n")
        if urgent:
            parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="urgent"\r\n\r\ntrue\r\n'.encode())
        parts.append(f"--{boundary}--\r\n".encode())
        return self.post(SUBMIT_PATH, data=b"".join(parts), cookie=cookie,
                         content_type=f"multipart/form-data; boundary={boundary}", timeout=timeout)

    # --- อ่าน/แก้ผล (เส้นทางตามโค้ด B จริง)
    def _cookie(self, who: str | None) -> str | None:
        return self.session(who) if who and "=" not in who else who

    def results(self, who: str | None = "reviewer1", **params: Any) -> Resp:
        """GET /api/results (ไม่ใช่ /api/items)"""
        q = f"?{urllib.parse.urlencode(params)}" if params else ""
        return self.get(f"/api/results{q}", cookie=self._cookie(who))

    def override(self, who: str | None, item_id: str, status: str, reason: str) -> Resp:
        """POST /api/override {itemId,status,reason} (ไม่ใช่ /api/items/:id/override)"""
        return self.post("/api/override", json_body={"itemId": item_id, "status": status, "reason": reason},
                         cookie=self._cookie(who))

    def report(self, who: str | None = "reviewer1", date: str | None = None) -> Resp:
        q = f"?date={urllib.parse.quote(date)}" if date else ""
        return self.get(f"/api/report{q}", cookie=self._cookie(who))

    def report_csv(self, who: str | None = "reviewer1", date: str | None = None) -> Resp:
        q = f"?date={urllib.parse.quote(date)}" if date else ""
        return self.get(f"/api/report/csv{q}", cookie=self._cookie(who))

    def telemetry(self, who: str | None = "admin1") -> Resp:
        return self.get("/api/telemetry", cookie=self._cookie(who))

    def me(self, who: str | None) -> Resp:
        return self.get("/api/auth/me", cookie=self._cookie(who))


@pytest.fixture
def api(base_url: str, test_key: str):
    """api.reset() · api.pause()/resume()/dispatcher(bool) · api.login(u) · api.session(u)
    · api.submit('staff1' หรือ cookie, files, urgent) · api.results() · api.override(who, id, status, reason)
    · api.report(who, date) · api.report_csv(who, date) · api.telemetry() · api.get/post"""
    a = Api(base_url, test_key)
    yield a
    if a.paused:  # กันค้าง: ถ้าเทสต์หยุด Dispatcher แล้วไม่เปิดคืน ให้เปิดคืนเสมอ
        try:
            a.resume()
        except Exception:
            pass


# ---------------------------------------------------------------- กติกา B (ผลคาดหวังคำนวณตามสเปค ไม่อ่านจากโค้ดเว็บ)
_MOCK_RE = re.compile(r"k([APCF])_f(\d+)_d(\d+)")


def mock_name(k: str = "A", f: int = 90, d: int = 100, suffix: str = "", ext: str = ".jpg") -> str:
    """mock_name('P', 40, 19) → 'kP_f40_d19.jpg' · suffix='_01' → 'kA_f90_d100_01.jpg'"""
    return f"k{k}_f{f}_d{d}{suffix}{ext}"


def parse_mock_name(name: str) -> tuple[str, int, int]:
    """อ่าน (หมวด, conf_pct, desc_len) จากชื่อไฟล์ตามแบบ mock · ไม่ตรงแบบ = ค่าตั้งต้น kA_f90_d100"""
    m = _MOCK_RE.search(Path(name).name) or _MOCK_RE.search(MOCK_DEFAULT)
    return m.group(1), int(m.group(2)), int(m.group(3))


def expect_status(conf: int, desc_len: int, kind: str = "A", w: int = DEFAULT_WH[0], h: int = DEFAULT_WH[1]) -> str:
    """สถานะคาดหวังของ B: R4 (ด้านสั้น < 50 → INVALID) > R1 (conf) · R2 (ความยาวคำบรรยาย) · R3 (หมวด P) · G7 เอาตัวแย่สุด"""
    if min(w, h) < MIN_SHORT_SIDE:
        return "INVALID"
    rank = {"OK": 0, "WARN": 1, "ALERT": 2}
    s = "OK" if conf >= CONF_OK_MIN else ("WARN" if conf >= CONF_WARN_MIN else "ALERT")
    if desc_len < DESC_MIN or desc_len > DESC_MAX:
        s = max(s, "WARN", key=rank.get)
    if kind.upper() == LABEL_CHECK_KIND:
        s = max(s, "WARN", key=rank.get)
    return s


def expect_status_for(rel: str) -> str:
    """สถานะคาดหวังจากชื่อไฟล์ตามแบบ TEST-DATA.md เช่น 's49/kP_f40_d19.jpg' → INVALID"""
    k, f, d = parse_mock_name(rel)
    w, h = dims_for(rel)
    return expect_status(f, d, k, w, h)


def ok_rate(ok: int, warn: int, alert: int) -> float | None:
    """อัตรา OK (%) ทศนิยม 1 ตำแหน่ง ปัดครึ่งขึ้น · ตัวหาร = OK+WARN+ALERT (ไม่นับ INVALID/ERROR) · ตัวหาร 0 = None (NA)"""
    d = ok + warn + alert
    if d == 0:
        return None
    return ((2 * ok * 1000 + d) // (2 * d)) / 10  # จำนวนเต็มล้วน: หน่วย 0.1% ปัดครึ่งขึ้น


def is_red(rate: float | None) -> bool:
    """G10 ของ B: แดงเมื่อ < 75.0 (75.0 พอดีไม่แดง · NA ไม่แดง)"""
    return rate is not None and rate < RED_BELOW


# ---------------------------------------------------------------- ไฟล์ภาพทดสอบ (ขนาดพิกเซลจริง สำหรับ R4)
def _png_bytes(w: int = 60, h: int = 80, rgb: tuple[int, int, int] = (40, 120, 200)) -> bytes:
    """PNG RGB ขนาด w×h ที่ถอดรหัสได้จริง (ไม่ต้องใช้ Pillow)"""
    raw = b"".join(b"\x00" + bytes(rgb) * w for _ in range(h))

    def chunk(t: bytes, d: bytes) -> bytes:
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def _fallback_jpeg(w: int, h: int) -> bytes:
    """ไม่มี Pillow: ใช้ JPEG 8×8 แล้วแก้ขนาดใน SOF0 · header อ่านได้ w×h (ตัวถอดรหัสบางตัวอาจวาดไม่ครบ) · ใช้เฉพาะ mock"""
    b = bytearray(_FALLBACK_JPEG)
    i = b.find(b"\xff\xc0")
    struct.pack_into(">HH", b, i + 5, h, w)
    return bytes(b)


def render_image(w: int, h: int, fmt: str, seed: int = 0) -> bytes:
    """ภาพจริงขนาด w×h · fmt = PNG | JPEG | GIF | WEBP · ลายไล่สีคงที่ (สูตรเดียวกับ TEST-DATA.md หัวข้อ 16)"""
    fmt = fmt.upper().replace("JPG", "JPEG")
    if HAVE_PIL:
        im = Image.new("RGB", (w, h))
        px = im.load()
        for x in range(w):
            for y in range(h):
                px[x, y] = ((x * 5 + seed) % 256, (y * 3 + seed) % 256, ((x + y) * 2) % 256)
        buf = io.BytesIO()
        im.save(buf, fmt, **({"quality": 90} if fmt == "JPEG" else {}))
        return buf.getvalue()
    if fmt == "PNG":
        return _png_bytes(w, h, ((seed * 5) % 256, 120, 200))
    if fmt == "JPEG":
        return _fallback_jpeg(w, h)
    if fmt == "GIF":  # GIF 1×1
        return base64.b64decode("R0lGODlhAQABAIAAAP///wAAACH5BAEAAAAALAAAAAABAAEAAAICRAEAOw==")
    if fmt == "WEBP":  # WebP 1×1 lossless
        return base64.b64decode("UklGRhoAAABXRUJQVlA4TA0AAAAvAAAAEAcQERGIiP4HAA==")
    raise ValueError(f"ไม่รู้จักรูปแบบ {fmt}")


def read_short_side(b: bytes) -> int | None:
    """อ่านด้านสั้น (px) จาก header แบบเดียวกับฝั่ง B (PNG IHDR / JPEG SOFn) · อ่านไม่ได้ = None
    ใช้ตรวจว่าไฟล์ที่สร้าง/เติมไบต์แล้วยังเป็น PNG/JPEG ที่ B อ่านขนาดได้"""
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


def pad_to(data: bytes, total: int, fmt: str, mode: str = "chunk") -> bytes:
    """เติมไบต์ศูนย์ให้ไฟล์ยาว total ไบต์พอดี โดยยังเป็นภาพที่ถูกต้อง
    - PNG + mode='chunk' (ค่าเริ่ม): แทรก chunk เสริม `prVt` (ข้อมูลเป็นศูนย์ CRC ถูก) ก่อน IEND → PNG ถูกต้องตามมาตรฐาน
    - mode='zeros' หรือ JPEG: ต่อท้ายด้วยศูนย์หลัง IEND / EOI (ตัวถอดรหัสทั่วไปและ header ของ B ยังอ่านได้)"""
    if total < len(data):
        raise ValueError(f"ขนาดเป้าหมาย {total} เล็กกว่าภาพตั้งต้น {len(data)} ไบต์")
    if fmt.upper() == "PNG" and mode == "chunk" and total - len(data) >= 12:
        at = data.rfind(b"IEND") - 4
        need = total - len(data) - 12
        body = b"\x00" * need
        chunk = struct.pack(">I", need) + b"prVt" + body + struct.pack(">I", zlib.crc32(b"prVt" + body) & 0xFFFFFFFF)
        out = data[:at] + chunk + data[at:]
    else:
        out = data + b"\x00" * (total - len(data))
    assert len(out) == total
    return out


_SIZE_SUFFIX = {"a": G2_LIMIT - 1, "b": G2_LIMIT, "c": G2_LIMIT + 1}


def dims_for(rel: str) -> tuple[int, int]:
    """ขนาดภาพจากโฟลเดอร์ตาม TEST-DATA.md: sNN/ = NN×80 · sNNl/ = 80×NN · อื่น ๆ = 60×80"""
    m = re.match(r"(?:.*/)?s(\d+)(l?)/[^/]+$", rel.replace("\\", "/"))
    if not m:
        return DEFAULT_WH
    n = int(m.group(1))
    return (80, n) if m.group(2) else (n, 80)


def td_bytes(rel: str) -> bytes:
    """ไบต์ของไฟล์ตามชื่อใน TEST-DATA.md
    - type/fake.jpg = b'hello' · type/empty.png = 0 ไบต์ · type/doc.pdf · type/anim.gif · type/pic.webp
    - size/<ชื่อ>_a|_b|_c.png = PNG 60×80 เติมเป็น 5242879 / 5242880 / 5242881 ไบต์
    - sNN/ sNNl/ = ขนาดตามโฟลเดอร์ · อื่น ๆ (s60/ bulk/ หรือไม่มีโฟลเดอร์) = 60×80 · .jpg/.jpeg = JPEG · .png = PNG"""
    rel = rel.replace("\\", "/")
    name = Path(rel).name
    ext = Path(name).suffix.lower()
    if rel.endswith("type/fake.jpg"):
        return b"hello"
    if rel.endswith("type/empty.png"):
        return b""
    if ext == ".pdf":
        return b"%PDF-1.4\n%%EOF\n"
    fmt = {".png": "PNG", ".jpg": "JPEG", ".jpeg": "JPEG", ".gif": "GIF", ".webp": "WEBP"}.get(ext)
    if fmt is None:
        return f"not an image: {name}\n".encode()
    w, h = dims_for(rel)
    data = render_image(w, h, fmt)
    m = re.match(r"(?:.*/)?size/.*_([abc])\.(png|jpe?g)$", rel)
    if m:
        data = pad_to(data, _SIZE_SUFFIX[m.group(1)], fmt)
    return data


def write_image(directory: Path, name: str, size: int | None = None, w: int | None = None, h: int | None = None,
                fmt: str | None = None, data: bytes | None = None, pad: str = "chunk") -> Path:
    """เขียนไฟล์ทดสอบที่ directory/name (name มีโฟลเดอร์ย่อยได้ เช่น 's49/kA_f90_d100.jpg' → ชื่อที่อัปโหลด = kA_f90_d100.jpg)
    - w/h ไม่ระบุ: ใช้ขนาดจากโฟลเดอร์ (dims_for) · fmt ไม่ระบุ: ตามนามสกุล
    - size: เติมไบต์ศูนย์ให้ยาวพอดี (PNG ใช้ chunk prVt, JPEG ต่อท้ายหลัง EOI) · data: เขียนไบต์ที่ให้ตรง ๆ"""
    p = directory / name
    p.parent.mkdir(parents=True, exist_ok=True)
    if data is None:
        if w is None and h is None and fmt is None:
            data = td_bytes(name)
        else:
            dw, dh = dims_for(name)
            ext = Path(name).suffix.lower()
            fmt = fmt or {".png": "PNG", ".jpg": "JPEG", ".jpeg": "JPEG", ".gif": "GIF", ".webp": "WEBP"}.get(ext, "PNG")
            data = render_image(w or dw, h or dh, fmt)
        if size is not None:
            fmt_eff = fmt or ("PNG" if data[:4] == b"\x89PNG" else "JPEG")
            data = pad_to(data, size, fmt_eff, pad)
    p.write_bytes(data)
    assert size is None or p.stat().st_size == size
    return p


@pytest.fixture
def make_image(tmp_path: Path) -> Callable[..., Path]:
    """make_image('kA_f90_d100.jpg') · make_image('s49/kA_f90_d100.png') · make_image('x.jpg', w=80, h=49)
    · make_image('x.png', size=5242880) · make_image('fake.jpg', data=b'hello') → Path ใน tmp"""
    def _make(name: str, size: int | None = None, w: int | None = None, h: int | None = None,
              fmt: str | None = None, data: bytes | None = None, pad: str = "chunk") -> Path:
        return write_image(tmp_path / "files", name, size=size, w=w, h=h, fmt=fmt, data=data, pad=pad)
    return _make


@pytest.fixture
def td_file(make_image) -> Callable[[str], Path]:
    """td_file('s49/kA_f90_d100.jpg') · td_file('size/kA_f90_d100_c.png') · td_file('type/fake.jpg')
    สร้างไฟล์ตามตาราง TEST-DATA.md ใน tmp (ชื่อซ้ำต่างโฟลเดอร์ได้)"""
    return lambda rel: make_image(rel)


@pytest.fixture
def make_images(make_image) -> Callable[[Iterable[str]], list[Path]]:
    return lambda names: [make_image(n) for n in names]


@pytest.fixture
def make_sized(make_image) -> Callable[..., Path]:
    """make_sized('kA_f90_d100_b.png', 5242880) · ภาพ 60×80 เติมศูนย์จนพอดี (ยังอ่าน header ได้)"""
    return lambda name, nbytes, pad="chunk": make_image(name, size=nbytes, pad=pad)


@pytest.fixture
def sized_files(make_image) -> dict[str, Path]:
    """{'below': 5242879, 'exact': 5242880, 'above': 5242881 ไบต์} = size/kA_f90_d100_a|b|c.png (PNG 60×80 + chunk prVt)
    ถ้าต้องการ JPEG: make_sized('size/kA_f90_d100_b.jpg', 5242880)"""
    return {k: make_image(f"size/kA_f90_d100_{s}.png") for k, s in (("below", "a"), ("exact", "b"), ("above", "c"))}


@pytest.fixture
def fake_jpg(make_image) -> Path:
    """type/fake.jpg · เนื้อหาเป็นข้อความ 'hello' (5 ไบต์) · ไม่ใช่ JPEG"""
    return make_image("type/fake.jpg")


@pytest.fixture
def empty_file(make_image) -> Path:
    """type/empty.png · 0 ไบต์"""
    return make_image("type/empty.png")


# ---------------------------------------------------------------- เบราว์เซอร์ + การอัดเฟรม
class Recorder:
    def __init__(self, tc: str, frame_dir: Path):
        self.tc, self.frame_dir = tc, frame_dir
        self.frames: list[Path] = []
        self.pages: list[Any] = []
        self.failed = False


_CURRENT: Recorder | None = None


def snap(page, label: str = "", highlight: Any = None, full_page: bool = False) -> Path | None:
    """เก็บภาพหน้าจอ 1 เฟรมของเทสต์ปัจจุบัน · label แสดงมุมล่างซ้าย · highlight = Locator หรือ selector ที่จะตีกรอบ"""
    rec = _CURRENT
    if rec is None or page is None or not RECORD_GIF:
        return None
    try:
        if page.is_closed():
            return None
    except Exception:
        return None
    hl = None
    if highlight is not None:
        hl = page.locator(highlight) if isinstance(highlight, str) else highlight
        try:
            hl.evaluate_all("els => els.forEach(e => { e.dataset.ccSnapOutline = e.style.outline;"
                            " e.style.outline = '4px solid #f43f5e'; e.style.outlineOffset = '-2px'; })")
            hl.first.scroll_into_view_if_needed(timeout=2000)
        except Exception:
            hl = None
    text = f"{rec.tc} · {label}" if label else rec.tc
    try:
        page.evaluate("""t => { let d = document.getElementById('__cc_snap');
            if (!d) { d = document.createElement('div'); d.id = '__cc_snap'; document.documentElement.appendChild(d); }
            d.textContent = t;
            d.style.cssText = 'position:fixed;left:8px;bottom:12px;z-index:2147483647;pointer-events:none;'
              + 'background:rgba(15,23,42,.85);color:#fff;font:600 15px/1.4 sans-serif;padding:4px 10px;border-radius:6px;max-width:90vw'; }""",
                      text)
    except Exception:
        pass  # หน้ากำลังเปลี่ยน: ถ่ายโดยไม่มีป้าย
    path = rec.frame_dir / f"{len(rec.frames):04d}.png"
    try:
        page.screenshot(path=str(path), full_page=full_page, timeout=10000, animations="disabled")
        rec.frames.append(path)
    except Exception:
        path = None
    finally:
        try:
            page.evaluate("() => document.getElementById('__cc_snap')?.remove()")
        except Exception:
            pass
        if hl is not None:
            try:
                hl.evaluate_all("els => els.forEach(e => { e.style.outline = e.dataset.ccSnapOutline || '';"
                                " delete e.dataset.ccSnapOutline; })")
            except Exception:
                pass
    return path


@pytest.fixture(name="snap")
def snap_fixture() -> Callable[..., Path | None]:
    return snap


@pytest.fixture(autouse=True)
def _gif_recorder(request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory):
    """autouse: เตรียมที่เก็บเฟรมของเทสต์ · ตอนจบประกอบ GIF (ผ่านหรือล้มก็เก็บ ชื่อ <TC>.gif)"""
    global _CURRENT
    tc = resolve_tc(request.node)
    frame_dir = tmp_path_factory.mktemp(f"frames_{_safe(tc)}"[:60])
    rec = Recorder(tc, frame_dir)
    _CURRENT = rec
    yield rec
    _CURRENT = None
    info: dict[str, Any] = {}
    if RECORD_GIF and rec.frames:
        out = EVIDENCE_DIR / f"{_safe(tc)}.gif"
        try:
            info = build_gif(rec.frames, out)
        except Exception as e:
            info = {"error": f"{e.__class__.__name__}: {e}"[:300]}
    request.node.stash[_GIF_KEY] = info
    if not KEEP_FRAMES:
        shutil.rmtree(frame_dir, ignore_errors=True)


def _call_failed(node: pytest.Item) -> bool:
    reps = node.stash.get(_RESULT_KEY, {})
    return any(r.failed for r in reps.values())


@pytest.fixture(scope="session")
def _playwright():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        yield p


@pytest.fixture(scope="session")
def browser(_playwright):
    b = _playwright.chromium.launch(headless=HEADLESS)
    yield b
    b.close()


@pytest.fixture
def new_page(browser, base_url: str, request: pytest.FixtureRequest, _gif_recorder: Recorder):
    """new_page() → หน้าใหม่ใน context ใหม่ (cookie แยก) · ใช้กับหลายบัญชีในเทสต์เดียว"""
    contexts = []

    def factory():
        ctx = browser.new_context(base_url=base_url, viewport=VIEWPORT, locale="th-TH",
                                  timezone_id="Asia/Bangkok", accept_downloads=True)
        ctx.set_default_timeout(15000)
        contexts.append(ctx)
        pg = ctx.new_page()
        _gif_recorder.pages.append(pg)
        return pg

    yield factory
    failed = _call_failed(request.node)
    for pg in _gif_recorder.pages:  # เฟรมสุดท้ายของทุกหน้า (เทสต์ล้ม = สภาพตอนล้ม)
        if any(pg in c.pages for c in contexts):
            snap(pg, "FAIL · สภาพตอนจบ" if failed else "จบ")
    for ctx in contexts:
        try:
            ctx.close()
        except Exception:
            pass


@pytest.fixture
def context(page):
    return page.context


@pytest.fixture
def page(new_page):
    return new_page()


def _goto(page, base_url: str, path: str, label: str | None = None, wait: str = "networkidle"):
    resp = page.goto(path if path.startswith("http") else f"{base_url}{path}", wait_until="domcontentloaded")
    try:
        page.wait_for_load_state(wait, timeout=5000)
    except Exception:
        pass
    snap(page, label or f"เปิด {path}")
    return resp


@pytest.fixture
def goto(page, base_url: str) -> Callable[..., Any]:
    """goto('/results') หรือ goto('/report', page=p2, label='...') → เปิดหน้าแล้ว snap ให้เอง · คืน Response"""
    def _go(path: str, page=page, label: str | None = None):
        return _goto(page, base_url, path, label)
    return _go


def login_ui(page, base_url: str, user: str, password: str = PASSWORD, expect_ok: bool = True):
    """ล็อกอินผ่านหน้า /login จริง (login-username · login-password · login-submit)"""
    username = ROLE_ALIASES.get(user, user)
    _goto(page, base_url, "/login", f"เปิด /login ({username})")
    page.get_by_test_id("login-username").fill(username)
    page.get_by_test_id("login-password").fill(password)
    snap(page, f"กรอก {username}")
    page.get_by_test_id("login-submit").click()
    if expect_ok:
        page.wait_for_url(lambda u: "/login" not in u, timeout=15000)
        try:
            page.wait_for_load_state("networkidle", timeout=5000)
        except Exception:
            pass
        snap(page, f"ล็อกอินแล้ว {username} → {page.url.replace(base_url, '')}")
    else:
        page.get_by_test_id("login-error").wait_for(state="visible", timeout=15000)
        snap(page, f"ล็อกอินไม่สำเร็จ {username}", highlight=page.get_by_test_id("login-error"))
    return page


@pytest.fixture
def login(page, base_url: str) -> Callable[..., Any]:
    """login('staff1') · login('reviewer') · login('admin1', page=p2) · login('staff1', password='x', expect_ok=False)
    บัญชี: staff1 (U1) · staff2 (U2) · reviewer1 · admin1 · รหัสผ่าน Hw-test-pass · คืน page"""
    def _login(user: str, page=page, password: str = PASSWORD, expect_ok: bool = True):
        return login_ui(page, base_url, user, password, expect_ok)
    return _login


def logout_ui(page, base_url: str) -> None:
    """ออกจากระบบด้วย POST /api/auth/logout ภายใต้ cookie ของหน้า แล้วล้าง cookie"""
    try:
        page.request.post(f"{base_url}/api/auth/logout")
    finally:
        page.context.clear_cookies()


@pytest.fixture
def logout(page, base_url: str) -> Callable[..., None]:
    def _logout(page=page) -> None:
        logout_ui(page, base_url)
    return _logout


@pytest.fixture
def evidence_card(snap) -> Callable[..., Any]:
    """การ์ดหลักฐานสำหรับ TC แบบ API: evidence_card(page, 'TC-G6-1 · POST /api/submit', {'status': 429, ...})
    แสดงคำขอ/รหัส/header/ค่าที่ assert ในเบราว์เซอร์แล้ว snap"""
    import html as _html

    def _card(page, title: str, data: dict[str, Any] | list[tuple[str, Any]], verdict: str | None = None):
        rows = data.items() if isinstance(data, dict) else data
        body = "".join(
            f"<tr><th>{_html.escape(str(k))}</th><td><pre>{_html.escape(v if isinstance(v, str) else json.dumps(v, ensure_ascii=False, indent=1))[:1500]}</pre></td></tr>"
            for k, v in rows)
        color = {"PASS": "#16a34a", "FAIL": "#dc2626"}.get(verdict or "", "#475569")
        page.set_content(
            "<html><body style='font:15px sans-serif;margin:24px;background:#f8fafc'>"
            f"<h2 style='margin:0 0 12px'>{_html.escape(title)}"
            + (f" <span style='color:#fff;background:{color};padding:2px 10px;border-radius:6px'>{verdict}</span>" if verdict else "")
            + "</h2><table style='border-collapse:collapse;width:100%;background:#fff'>"
            "<style>th,td{border:1px solid #cbd5e1;padding:6px 10px;text-align:left;vertical-align:top}"
            "th{width:22%;background:#f1f5f9}pre{margin:0;white-space:pre-wrap;word-break:break-all}</style>"
            f"{body}</table><p style='color:#64748b'>BASE_URL={_html.escape(BASE_URL)} · "
            f"{datetime.now(timezone.utc).isoformat(timespec='seconds')}</p></body></html>")
        return snap(page, title)

    return _card


# ---------------------------------------------------------------- ประกอบ GIF
def _plan_frames(n: int) -> list[int]:
    """ลำดับเฟรม (ดัชนีภาพ) ที่ 10 fps · ภาพละ ≥ 3 เฟรม (0.3 วิ) สูงสุด 10 เฟรม · ภาพสุดท้ายค้างเพิ่ม · รวม ≤ 200"""
    if n == 0:
        return []
    idx = list(range(n))
    if n * 3 > GIF_MAX_FRAMES - 10:  # ภาพเยอะเกิน: เลือกภาพกระจายเท่า ๆ กัน คงภาพแรกและภาพสุดท้าย
        keep = (GIF_MAX_FRAMES - 10) // 3
        idx = sorted({round(i * (n - 1) / (keep - 1)) for i in range(keep)})
    hold = max(3, min(10, (GIF_MAX_FRAMES - 10) // len(idx)))
    seq = [i for i in idx for _ in range(hold)]
    seq += [idx[-1]] * min(15, GIF_MAX_FRAMES - len(seq))
    return seq[:GIF_MAX_FRAMES]


def _fit(path: Path) -> "Image.Image":
    im = Image.open(path).convert("RGB")
    if im.width != GIF_W:
        im = im.resize((GIF_W, max(1, round(im.height * GIF_W / im.width))), Image.LANCZOS)
    canvas = Image.new("RGB", (GIF_W, GIF_H), (255, 255, 255))
    canvas.paste(im.crop((0, 0, GIF_W, min(GIF_H, im.height))), (0, 0))
    return canvas


def _build_gif_pil(frames: list[Path], out: Path) -> dict:
    seq = _plan_frames(len(frames))
    base = {i: _fit(frames[i]) for i in sorted(set(seq))}
    for colors in (128, 64, 32, 16):
        q: dict[int, Image.Image] = {}
        for i, im in base.items():
            strip = im.copy()
            ImageDraw.Draw(strip).rectangle([0, GIF_H - BAR_H, GIF_W, GIF_H], fill=(226, 232, 240))
            strip.paste((14, 165, 233), (0, GIF_H - BAR_H, 1, GIF_H))  # ใส่สีแถบไว้ในจานสี
            q[i] = strip.quantize(colors=colors, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
        bar_idx = {}
        for i, im in q.items():  # ดัชนีสีในจานที่ใกล้สีแถบเวลาที่สุด
            pal = im.getpalette()[: 3 * colors]
            bar_idx[i] = min(range(len(pal) // 3),
                             key=lambda c: sum(abs(a - b) for a, b in zip(pal[3 * c: 3 * c + 3], (14, 165, 233))))
        out_frames = []
        total = len(seq)
        for k, i in enumerate(seq):
            fr = q[i].copy()
            x1 = max(1, round(GIF_W * (k + 1) / total)) - 1
            ImageDraw.Draw(fr).rectangle([0, GIF_H - BAR_H, x1, GIF_H - 1], fill=bar_idx[i])
            out_frames.append(fr)
        tmp = out.with_suffix(".gif.part")
        out_frames[0].save(tmp, format="GIF", save_all=True, append_images=out_frames[1:],
                           duration=1000 // GIF_FPS, loop=0, optimize=False, disposal=1)
        size = tmp.stat().st_size
        if size <= GIF_MAX_BYTES:
            tmp.replace(out)
            return {"path": str(out), "bytes": size, "frames": total, "colors": colors, "engine": "pillow"}
        tmp.unlink(missing_ok=True)
    raise RuntimeError(f"GIF เกิน 3 MB แม้ลดสีเหลือ 16 ({len(seq)} เฟรม)")


def _build_gif_ffmpeg(frames: list[Path], out: Path) -> dict:
    seq = _plan_frames(len(frames))
    work = frames[0].parent / "_ff"
    work.mkdir(exist_ok=True)
    for k, i in enumerate(seq):
        dst = work / f"{k:05d}.png"
        try:
            os.link(frames[i], dst)
        except OSError:
            shutil.copyfile(frames[i], dst)
    try:
        for colors in (128, 64, 32):
            vf = (f"scale={GIF_W}:{GIF_H}:force_original_aspect_ratio=decrease:flags=lanczos,"
                  f"pad={GIF_W}:{GIF_H}:0:0:white,split[a][b];[a]palettegen=max_colors={colors}:stats_mode=diff[p];"
                  f"[b][p]paletteuse=dither=none:diff_mode=rectangle")
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(GIF_FPS), "-i", str(work / "%05d.png"),
                            "-vf", vf, "-r", str(GIF_FPS), "-t", str(GIF_MAX_FRAMES // GIF_FPS), "-loop", "0", str(out)],
                           check=True, timeout=180)
            if out.stat().st_size <= GIF_MAX_BYTES:
                return {"path": str(out), "bytes": out.stat().st_size, "frames": len(seq), "colors": colors, "engine": "ffmpeg"}
        out.unlink(missing_ok=True)
        raise RuntimeError("GIF (ffmpeg) เกิน 3 MB")
    finally:
        shutil.rmtree(work, ignore_errors=True)


class GifTooLarge(RuntimeError):
    pass


def _build_once(frames: list[Path], out: Path) -> dict:
    if HAVE_PIL:
        try:
            return _build_gif_pil(frames, out)
        except Exception as e:
            if not shutil.which("ffmpeg"):
                raise GifTooLarge(str(e)) if "3 MB" in str(e) else e
            try:
                info = _build_gif_ffmpeg(frames, out)
            except RuntimeError as e2:
                raise GifTooLarge(str(e2)) if "3 MB" in str(e2) else e2
            info["fallback_reason"] = f"{e.__class__.__name__}: {e}"[:200]
            return info
    if shutil.which("ffmpeg"):
        try:
            return _build_gif_ffmpeg(frames, out)
        except RuntimeError as e:
            raise GifTooLarge(str(e)) if "3 MB" in str(e) else e
    raise RuntimeError("ไม่มีทั้ง Pillow และ ffmpeg")


def build_gif(frames: list[Path], out: Path) -> dict:
    """ประกอบ GIF 10 fps · 960×600 · ≤ 200 เฟรม (≤ 20 วิ) · ≤ 3 MB · Pillow ก่อน ไม่ได้ใช้ ffmpeg
    ถ้ายังเกิน 3 MB หลังลดสี: ตัดภาพ snap ลงครึ่งหนึ่ง (คงภาพแรกและภาพสุดท้าย) แล้วลองใหม่"""
    out.parent.mkdir(parents=True, exist_ok=True)
    used = list(frames)
    while True:
        try:
            info = _build_once(used, out)
            if len(used) < len(frames):
                info["dropped_snaps"] = len(frames) - len(used)
            return info
        except GifTooLarge:
            if len(used) <= 2:
                raise
            used = used[:-1:2] + [used[-1]]


# ---------------------------------------------------------------- ตัวช่วยรอ
def wait_until(fn: Callable[[], Any], timeout: float = 60, interval: float = 0.5, message: str = "") -> Any:
    """เรียก fn ซ้ำจนคืนค่าที่เป็นจริง · หมดเวลา → AssertionError"""
    deadline = time.monotonic() + timeout
    last = None
    while time.monotonic() < deadline:
        last = fn()
        if last:
            return last
        time.sleep(interval)
    raise AssertionError(f"รอเกิน {timeout} วินาที: {message} (ค่าสุดท้าย {last!r})")
