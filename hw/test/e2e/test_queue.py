"""test_queue.py · ShopSnap (โจทย์ข้อ 4 · แทร็ก B) · การรับชุด G1–G3 · Outbox · ลำดับคิว G4 · ลองซ้ำ G5
· เพดาน 429 G6 · telemetry · NGINX (กระจายงาน · ล็อก hw · API key · หน่วง mock) · หน้า /results · Failover

ครอบ TC ทุกข้อในแผน test/TEST-PLAN.md (ฉบับแก้ไขครั้งที่ 1) ที่คอลัมน์ "ไฟล์สคริปต์" = test_queue.py
53 ข้อ · 1 ฟังก์ชันต่อ 1 รหัส (หัวข้อ 2.2 = 21 · 2.3 = 11 · 2.4 = 18 · 2.5 = 3)
TC-BUG-1/2 ไม่มีฟังก์ชันในไฟล์นี้: เป็นการรันชุดทั้ง 4 ไฟล์ซ้ำด้วย BUG_MODE=1/0 (หัวข้อ 1.8 ลำดับ 5)

ลำดับฟังก์ชันในไฟล์ = ลำดับการรันตามหัวข้อ 1.8 ของแผน (pytest รันตามลำดับในไฟล์):
  G1-1…5 → G2-1…10 → G3-1…4 → OUT-1 → OUT-2 → G4-1…5 → SEQ-1 → G5-1 → G5-2 → G5-4 → G5-3 → G5-5
  → G6-1 → G6-3 → G6-5 → G6-6 → G6-10 (แต่ละข้อ FILL/RESET ของตัวเอง)
  → G6-2 → G6-4 → G6-7 → G6-8 → G6-9 → G6-11 (สายต่อเนื่อง P = 200 · คง PAUSE ข้ามเทสต์)
  → TEL-1 → TEL-2 → LB-1 → LOG-1 → MOCK-4 → KEY-1 → RES-1 → RES-3 → RES-2 → FO-1 (ท้ายสุด)
ห้ามรันขนาน (ห้าม pytest-xdist) เพราะใช้ฐานข้อมูลและ Dispatcher ร่วมกัน

วิธีรัน (ตัวอย่าง):
  SS_BASE_URL=http://localhost:3430 python -m pytest test/e2e/test_queue.py -v
ค่าตั้งเพิ่มเติมของไฟล์นี้ (ตามหัวข้อ 1.3 ของแผน):
  SS_APP_DIR       โฟลเดอร์ระบบที่ทดสอบ (ค่าเริ่ม /workspace/plans/shopsnap/app)
  SS_COMPOSE_FILE  docker-compose.yml (ค่าเริ่ม $SS_APP_DIR/docker-compose.yml)
  SS_COMPOSE       คำสั่ง compose (ค่าเริ่ม "docker compose")
  SS_NGINX_LOG     ล็อก NGINX บนเครื่อง (ค่าเริ่ม $SS_APP_DIR/logs/nginx_access.log)
ข้อที่ต้องใช้ docker compose / psql / ล็อก NGINX แล้วใช้ไม่ได้ → pytest.skip("BLOCKED: …") → conftest บันทึกเป็น BLOCKED

ข้อตกลงในไฟล์นี้
- ผลคาดหวังทุกค่าคัดจากตารางในแผน (กติกา B · ไม่อ่านค่าจากโค้ดเว็บ) · selector ใช้ data-testid ตามโค้ดหน้าเว็บจริง:
  /submit: submit-files · submit-urgent · submit-send · submit-error
  /results: result-row (data-item · data-unit · data-urgent · data-status · data-original-status · data-seq
            · data-attempts · data-upstream · data-request-id)
  /telemetry: telemetry-pending · upstream-row (data-upstream · data-state · data-count)
- เส้นทางจริง (web/app/api/*/route.ts): POST /api/submit (multipart ส่วน files ซ้ำได้ + urgent) · GET /api/results
- WAIT-FINAL / COUNT ใช้ GET /api/results ด้วย cookie reviewer1 (หัวข้อ 1.4) · poll ทุก 1 วินาที
  · timeout 60 วินาทีต่อ 30 รายการ (กลุ่ม G5 / Failover 180 วินาที) · ไม่มี sleep ตายตัวเป็นเกณฑ์ผ่าน
  ยกเว้นการรอที่แผนสั่งตรง ๆ (TC-FO-1 รอ 10 วินาทีหลังหยุด mock-ai-1)
- API ทดสอบใช้เฉพาะ /api/test/reset และ /api/test/dispatcher · SUBMIT-API = POST /api/submit ปกติด้วย cookie ของผู้ใช้
- ENQ_COL: แผนระบุให้อยู่ใน conftest.py แต่ conftest ฉบับปัจจุบันไม่มี จึงอ่านจาก information_schema ในไฟล์นี้ (TC-OUT-1)
- กลุ่ม "ต่อจาก" ถ้ารันแยกเดี่ยวจะสร้างสภาพเริ่มเองแล้วจดใน note (ไม่ข้ามเงียบ)
"""
from __future__ import annotations

import json
import math
import os
import re
import shutil
import subprocess
import time
import urllib.request
import uuid
from pathlib import Path
from typing import Any, Callable, Iterable

import pytest
from playwright.sync_api import Error as PWError
from playwright.sync_api import expect

from conftest import render_image, td_bytes

# ---------------------------------------------------------------- ค่าตั้งของไฟล์นี้
APP_DIR = Path(os.environ.get("SS_APP_DIR") or "/workspace/plans/shopsnap/app")
COMPOSE_FILE = Path(os.environ.get("SS_COMPOSE_FILE") or APP_DIR / "docker-compose.yml")
COMPOSE_BASE = (os.environ.get("SS_COMPOSE") or "docker compose").split()
NGINX_LOG = Path(os.environ.get("SS_NGINX_LOG") or APP_DIR / "logs" / "nginx_access.log")
NGINX_TEMPLATE = APP_DIR / "nginx" / "nginx.conf.template"
STUDENT_TAG = "hw-75b-7fhuqx"
AI_URI = "/v1/chat/completions"

ACTIVE = {"QUEUED", "PROCESSING"}
FINAL = {"OK", "WARN", "ALERT", "INVALID", "ERROR"}
ROW = '[data-testid="result-row"]'
ACTIVE_ROWS = f'{ROW}[data-status="QUEUED"], {ROW}[data-status="PROCESSING"]'
G5_TIMEOUT = 180.0

# สถานะที่ต้องคงไว้ข้ามเทสต์ในไฟล์ (กลุ่ม "ต่อจาก")
_STATE: dict[str, Any] = {}


# ---------------------------------------------------------------- ชื่อไฟล์ตามแผน (หัวข้อ 1.5)
def bulk(i: int) -> str:
    """bulk/kA_f90_d100_01.jpg …"""
    return f"bulk/kA_f90_d100_{i:02d}.jpg"


def bulk_n(i: int) -> str:
    return f"bulk/kA_f90_d100_N{i:02d}.jpg"


def bulk_u(i: int) -> str:
    return f"bulk/kA_f90_d100_U{i:02d}.jpg"


def bulk_range(a: int, b: int, fn: Callable[[int], str] = bulk) -> list[str]:
    return [fn(i) for i in range(a, b + 1)]


def base(rel: str) -> str:
    """ชื่อที่อัปโหลด = ส่วนท้ายของ path (data-item)"""
    return Path(rel).name


FAIL2 = "kA_f90_d100_fail2.jpg"
POISON = "kA_f90_d100_poison.jpg"


# ---------------------------------------------------------------- ตัวช่วยทั่วไป
def _poll(fn: Callable[[], Any], timeout: float, interval: float = 1.0, message: str = "") -> Any:
    """เรียก fn ซ้ำทุก interval วินาทีจนคืนค่าจริง · หมดเวลา = AssertionError (ใช้แทน sleep ตายตัว)"""
    deadline = time.monotonic() + timeout
    last = None
    while True:
        last = fn()
        if last:
            return last
        if time.monotonic() >= deadline:
            raise AssertionError(f"รอเกิน {timeout:.0f} วินาที: {message} (ค่าสุดท้าย {str(last)[:300]})")
        time.sleep(interval)


def _final_timeout(n: int) -> float:
    """WAIT-FINAL: 60 วินาทีต่อ 30 รายการ (ขั้นต่ำ 60)"""
    return 60.0 * max(1, math.ceil(n / 30))


def _multipart(files: Iterable[Path | tuple[str, bytes]], urgent: bool) -> tuple[bytes, str]:
    """multipart/form-data แบบเดียวกับหน้า /submit: ส่วน files ซ้ำได้ + urgent=true|false เสมอ (SUBMIT-API ของแผน)"""
    boundary = f"----ssq{uuid.uuid4().hex}"
    parts: list[bytes] = []
    for f in files:
        name, data = (f if isinstance(f, tuple) else (Path(f).name, Path(f).read_bytes()))
        ctype = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif",
                 ".webp": "image/webp", ".pdf": "application/pdf"}.get(Path(name).suffix.lower(),
                                                                      "application/octet-stream")
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="files"; filename="{name}"\r\n'
                     f"Content-Type: {ctype}\r\n\r\n".encode() + data + b"\r\n")
    parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="urgent"\r\n\r\n'
                 f'{"true" if urgent else "false"}\r\n'.encode())
    parts.append(f"--{boundary}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def _seq(v: Any) -> int | None:
    s = str(v if v is not None else "").strip()
    return int(s) if s.isdigit() else None


def _split_up(v: str | None) -> list[str]:
    """ค่า upstream อาจมีหลายตัว (ลองซ้ำข้าม upstream) คั่นด้วย ',' หรือ ' : ' ตามรูปแบบ $upstream_addr"""
    return [p.strip() for p in re.split(r"\s*,\s*|\s+:\s+", v or "") if p.strip()]


def _assert_checks(checks: list[tuple[str, bool, Any]]) -> None:
    failed = [f"{label} (ได้ {detail!r})" for label, ok, detail in checks if not ok]
    assert not failed, " · ".join(failed)


# ---------------------------------------------------------------- docker compose · psql · ล็อก NGINX
def compose(*args: str, input_bytes: bytes | None = None, timeout: float = 180) -> subprocess.CompletedProcess:
    """docker compose -f $SS_COMPOSE_FILE … · ไม่มีคำสั่ง/ไฟล์ = BLOCKED"""
    if not shutil.which(COMPOSE_BASE[0]):
        pytest.skip(f"BLOCKED: ไม่มีคำสั่ง {COMPOSE_BASE[0]} บนเครื่องที่รันเทสต์")
    if not COMPOSE_FILE.is_file():
        pytest.skip(f"BLOCKED: ไม่พบ {COMPOSE_FILE} (ตั้ง SS_COMPOSE_FILE)")
    cmd = [*COMPOSE_BASE, "-f", str(COMPOSE_FILE), *args]
    try:
        return subprocess.run(cmd, cwd=str(COMPOSE_FILE.parent), input=input_bytes, capture_output=True,
                              timeout=timeout)
    except subprocess.TimeoutExpired:
        pytest.skip(f"BLOCKED: {' '.join(cmd[:6])} … เกิน {timeout:.0f} วินาที")


def _out(r: subprocess.CompletedProcess) -> str:
    return (r.stdout or b"").decode("utf-8", "replace")


def _err(r: subprocess.CompletedProcess) -> str:
    return ((r.stderr or b"") + (r.stdout or b"")).decode("utf-8", "replace").strip()[-300:]


def db(sql: str) -> list[list[str]]:
    """DB(SQL) ตามแผน: docker compose exec -T db psql -U shopsnap -d shopsnap -tAc <SQL> → แถวคั่นด้วย |"""
    r = compose("exec", "-T", "db", "psql", "-U", "shopsnap", "-d", "shopsnap", "-tAc", sql)
    if r.returncode != 0:
        pytest.skip(f"BLOCKED: เรียก psql ใน service db ไม่ได้: {_err(r)}")
    return [line.split("|") for line in _out(r).splitlines() if line.strip()]


def _sql_str(s: str) -> str:
    return "'" + s.replace("'", "''") + "'"


def enq_col() -> str:
    """ENQ_COL (TC-OUT-1): ชื่อคอลัมน์ลำดับเข้าคิวจริงจาก information_schema · ต้องได้ 1 ชื่อพอดี ไม่งั้น BLOCKED"""
    if "enq_col" not in _STATE:
        rows = db("SELECT column_name FROM information_schema.columns WHERE table_name = 'items' "
                  "AND column_name IN ('enqueue_no', 'enqueue_order')")
        names = [r[0] for r in rows]
        if len(names) != 1:
            pytest.skip(f"BLOCKED: information_schema ได้ชื่อคอลัมน์ลำดับเข้าคิว {names} (ต้อง 1 ชื่อพอดี) "
                        "· จัดเป็นสคริปต์/สภาพแวดล้อม ไม่ใช่เว็บผิด")
        _STATE["enq_col"] = names[0]
    return _STATE["enq_col"]


def log_records(t_from: float, t_to: float | None = None) -> list[list[str]]:
    """NGINX-LOG: แยกช่องด้วย | · ใช้เฉพาะบรรทัดที่ $msec ≥ t_from (และ ≤ t_to ถ้ากำหนด) · RESET ไม่ล้างไฟล์ล็อก"""
    if not NGINX_LOG.is_file():
        pytest.skip(f"BLOCKED: อ่านล็อก NGINX ไม่ได้ ({NGINX_LOG}) · ตั้ง SS_NGINX_LOG")
    out: list[list[str]] = []
    with open(NGINX_LOG, "rb") as f:
        for ln in f.read().decode("utf-8", "replace").splitlines():
            if not ln.strip():
                continue
            fields = ln.split("|")
            try:
                msec = float(fields[1])
            except (IndexError, ValueError):
                out.append(fields)  # บรรทัดรูปแบบผิด: เก็บไว้ให้ข้อ LOG-1 ตัดสิน (ไม่รู้เวลา)
                continue
            if msec >= t_from and (t_to is None or msec <= t_to):
                out.append(fields)
    return out


def ai_records(t_from: float, t_to: float | None = None) -> list[list[str]]:
    return [f for f in log_records(t_from, t_to) if len(f) >= 8 and f[7] == AI_URI]


# ---------------------------------------------------------------- ตัวช่วยหลักของไฟล์ (รวม fixture ของ conftest)
class Q:
    def __init__(self, api, page, goto, login, new_page, snap, make_image, evidence_card, note):
        self.api, self.page, self.goto, self.login, self.new_page = api, page, goto, login, new_page
        self.snap, self.make_image, self.evidence_card, self.note = snap, make_image, evidence_card, note
        self._admin = None
        self.t_click: float | None = None

    # --- RESET / PAUSE (API ทดสอบ)
    def reset(self) -> None:
        """RESET → ล้างสถานะ "ต่อจาก" ทั้งหมด (RESET เปิด Dispatcher คืนด้วย)"""
        self.api.reset()
        keep = {k: _STATE[k] for k in ("enq_col",) if k in _STATE}
        _STATE.clear()
        _STATE.update(keep)

    def hold_pause(self) -> None:
        """PAUSE ที่ตั้งใจคงไว้ข้ามเทสต์ (สาย G6 P = 200) · fixture ระดับโมดูลเปิดคืนตอนจบไฟล์"""
        self.api.pause()
        self.api.paused = False  # ไม่ให้ fixture api เปิดคืนตอนจบเทสต์นี้
        _STATE["paused_held"] = True

    # --- ไฟล์
    def files(self, rels: Iterable[str]) -> list[Path]:
        return [self.make_image(r) for r in rels]

    def sized(self, rel: str, nbytes: int) -> Path:
        p = self.make_image(rel)
        assert os.path.getsize(p) == nbytes, f"สร้างไฟล์ {rel} ได้ {os.path.getsize(p)} ไบต์ ไม่ใช่ {nbytes}"
        return p

    # --- SUBMIT-API
    def submit_api(self, user: str, files: Iterable[Path | tuple[str, bytes]], urgent: bool = False):
        data, ctype = _multipart(files, urgent)
        return self.api.post("/api/submit", data=data, cookie=self.api.session(user), content_type=ctype,
                             timeout=120)

    def submit_ok(self, user: str, files: list, urgent: bool = False) -> None:
        r = self.submit_api(user, files, urgent)
        assert r.status == 201, f"SUBMIT-API {user} {len(files)} รูป (urgent={urgent}) ได้ {r.status}: {r.text[:200]}"

    # --- COUNT / WAIT-FINAL ผ่าน GET /api/results (reviewer1 เห็นทุกหน่วย)
    def rows(self, user: str = "reviewer1") -> list[dict]:
        r = self.api.results(user)
        assert r.status == 200, f"GET /api/results ({user}) ได้ {r.status}: {r.text[:200]}"
        body = r.json()
        return body["rows"] if isinstance(body, dict) else body

    def count(self) -> int:
        return len(self.rows())

    def wait_final(self, total: int, timeout: float | None = None, interval: float = 1.0) -> list[dict]:
        """WAIT-FINAL: poll ทุก 1 วินาทีจนมีอย่างน้อย total แถวและไม่มีแถว QUEUED/PROCESSING"""
        def done():
            rows = self.rows()
            return rows if len(rows) >= total and not any(x["status"] in ACTIVE for x in rows) else None
        return _poll(done, timeout or _final_timeout(total), interval, f"WAIT-FINAL {total} แถว")

    # --- SUBMIT-UI
    def ui_submit(self, files: list[Path], urgent: bool = False, page=None, label: str = "") -> tuple[int, dict]:
        """/submit → submit-files → submit-urgent → submit-send · คืน (รหัส HTTP ของ /api/submit, header)"""
        page = page or self.page
        self.goto("/submit", page=page, label=f"เปิด /submit {label}".strip())
        inp = page.get_by_test_id("submit-files")
        expect(inp).to_be_attached()
        if files:
            inp.set_input_files([str(f) for f in files])
        box = page.get_by_test_id("submit-urgent")
        box.set_checked(urgent)
        expect(box).to_be_checked(checked=urgent)
        self.snap(page, f"เลือก {len(files)} ไฟล์ · ด่วน={'ใช่' if urgent else 'ไม่'}", highlight=box if urgent else inp)
        with page.expect_response(lambda r: "/api/submit" in r.url and r.request.method == "POST",
                                  timeout=120_000) as info:
            self.t_click = time.monotonic()
            page.get_by_test_id("submit-send").click()
        resp = info.value
        return resp.status, {k.lower(): v for k, v in resp.headers.items()}

    def ui_rows(self, page=None) -> list[dict]:
        page = page or self.page
        return page.locator(ROW).evaluate_all("els => els.map(e => Object.assign({}, e.dataset))")

    def ui_wait_rows(self, n: int, page=None, timeout: float = 20_000) -> list[dict]:
        """หน้า /results ดึงใหม่ทุก 2 วินาที: รอจนมี n แถวและไม่มีแถวค้าง แล้วคืน dataset ของทุกแถว"""
        page = page or self.page
        expect(page.locator(ROW)).to_have_count(n, timeout=timeout)
        expect(page.locator(ACTIVE_ROWS)).to_have_count(0, timeout=timeout)
        return self.ui_rows(page)

    def ui_accept(self, files: list[Path], urgent: bool = False, page=None,
                  timeout: float | None = None, expected_total: int | None = None) -> tuple[list[dict], float]:
        """SUBMIT-UI (ต้องได้ 201 · ไม่มี submit-error) → /results → WAIT-FINAL → อ่านแถวบนหน้า
        คืน (แถวบนหน้า, วินาทีจากกด submit-send ถึง WAIT-FINAL จบ)"""
        page = page or self.page
        status, _ = self.ui_submit(files, urgent, page)
        assert status == 201, f"/api/submit จากหน้า /submit ได้ {status} ไม่ใช่ 201"
        page.wait_for_url(re.compile(r"/results"), timeout=15_000)
        expect(page.get_by_test_id("submit-error")).to_have_count(0)
        self.snap(page, "ได้ 201 → พาไป /results")
        total = expected_total if expected_total is not None else len(files)
        self.wait_final(total, timeout)
        elapsed = time.monotonic() - (self.t_click or time.monotonic())
        rows = self.ui_wait_rows(total, page)
        self.snap(page, f"{len(rows)} แถวได้สถานะสุดท้าย", highlight=page.locator(ROW))
        return rows, elapsed

    def ui_reject(self, files: list[Path], urgent: bool = False, page=None) -> tuple[int, dict, str]:
        """SUBMIT-UI ที่ควรถูกปฏิเสธ: รอ submit-error มองเห็นและมีข้อความ · คืน (รหัส, header, ข้อความ)"""
        page = page or self.page
        status, headers = self.ui_submit(files, urgent, page)
        err = page.get_by_test_id("submit-error")
        expect(err).to_be_visible(timeout=15_000)
        expect(err).to_have_text(re.compile(r"\S"))
        text = err.inner_text().strip()
        self.snap(page, f"UI ได้ HTTP {status} · submit-error", highlight=err)
        return status, headers, text

    def reject_ui_api(self, tc: str, files: list[Path], urgent: bool = False, user: str = "staff1",
                      api_too: bool = True, extra: dict | None = None) -> None:
        """SUBMIT-UI → submit-error → COUNT → (SUBMIT-API ชุดเดิม → ไม่ใช่ 2xx → COUNT) · COUNT ต้อง = 0
        หน้า self.page ต้องล็อกอินเป็น user อยู่แล้ว"""
        before = self.count()
        ui_status, _, err_text = self.ui_reject(files, urgent)
        after_ui = self.count()
        checks: list[tuple[str, bool, Any]] = [
            ("UI: submit-error มองเห็นและมีข้อความ", bool(err_text), err_text),
            ("UI: ยังอยู่หน้า /submit", "/submit" in self.page.url, self.page.url),
            ("UI: /api/submit ไม่ใช่ 2xx", not 200 <= ui_status < 300, ui_status),
            ("COUNT หลัง UI = 0", before == 0 and after_ui == 0, f"{before} → {after_ui}"),
        ]
        info: dict[str, Any] = {"ไฟล์": [f"{p.name} ({p.stat().st_size} B)" for p in files][:12] or "(ไม่มี)",
                                "urgent": urgent, "ผู้ส่ง": user}
        if api_too:
            r = self.submit_api(user, files, urgent)
            after_api = self.count()
            checks += [("API: ไม่ใช่ 2xx", not 200 <= r.status < 300, f"{r.status} {r.text[:160]}"),
                       ("COUNT หลัง API = 0", after_api == 0, after_api)]
            info["รหัส 422 (assert รอง · หัวข้อ 1.7)"] = f"UI {ui_status} · API {r.status}"
        info.update(extra or {})
        self.verdict(f"{tc} · ชุดถูกปฏิเสธทั้งชุด", checks, info)

    # --- telemetry (admin1 บนหน้าแยก cookie) · หน้า /telemetry รีเฟรชเองทุก 2 วินาที (meta refresh)
    def admin_page(self):
        if self._admin is None:
            self._admin = self.new_page()
            self.login("admin1", page=self._admin)
        return self._admin

    def telemetry(self, expect_pending: int | None = None, timeout: float = 15_000, label: str = "") -> int:
        p = self.admin_page()
        self.goto("/telemetry", page=p, label=label or "admin1 เปิด /telemetry")
        pend = p.get_by_test_id("telemetry-pending")
        if expect_pending is not None:
            try:
                expect(pend).to_have_text(str(expect_pending), timeout=timeout)
            except AssertionError:
                pass  # ค่าไม่ตรง: ให้ verdict ของเทสต์ตัดสินพร้อมค่าที่อ่านได้
        value = self._retry(lambda: pend.inner_text().strip())
        self.snap(p, f"telemetry-pending = {value}", highlight=pend)
        return int(value)

    def upstreams(self) -> list[dict]:
        p = self.admin_page()
        return self._retry(lambda: p.get_by_test_id("upstream-row").evaluate_all(
            "els => els.map(e => ({upstream: e.dataset.upstream || '', state: e.dataset.state || '',"
            " count: e.dataset.count}))"))

    @staticmethod
    def _retry(fn: Callable[[], Any], tries: int = 6) -> Any:
        for i in range(tries):
            try:
                return fn()
            except PWError:
                if i == tries - 1:
                    raise
                time.sleep(0.3)

    # --- FILL(P)
    def fill(self, p: int, user: str = "staff1", prefix: str = "F", reset: bool = True) -> None:
        """FILL(P): RESET → PAUSE → SUBMIT-API ชุดปกติ ≤ 30 ซ้ำจนค้าง P → admin1 อ่าน telemetry-pending ต้อง = P
        ไม่เท่า → BLOCKED พร้อมค่าที่อ่านได้"""
        if reset:
            self.reset()
            self.api.pause()
        self.submit_backlog(user, p, prefix)
        got = self.telemetry(expect_pending=p, label=f"FILL({p}) · admin1 อ่าน telemetry-pending")
        if got != p:
            pytest.skip(f"BLOCKED: FILL({p}) แล้ว telemetry-pending = {got}")

    def submit_backlog(self, user: str, n: int, prefix: str) -> None:
        """ส่งปกติ n รายการเป็นชุดละ ≤ 30 (ภาพ 60 × 80 เดียวกัน ชื่อ kA_f90_d100_<prefix>NNN.jpg)"""
        img = td_bytes("bulk/kA_f90_d100.jpg")
        done = 0
        while done < n:
            k = min(30, n - done)
            batch = [(f"kA_f90_d100_{prefix}{done + i + 1:03d}.jpg", img) for i in range(k)]
            self.submit_ok(user, batch)
            done += k

    # --- การ์ดหลักฐาน + assert
    def verdict(self, title: str, checks: list[tuple[str, bool, Any]], extra: dict | None = None, page=None) -> None:
        page = page or self.page
        data: list[tuple[str, Any]] = [(f"{'✔' if ok else '✘'} {label}", detail if isinstance(detail, str)
                                        else json.dumps(detail, ensure_ascii=False, default=str))
                                       for label, ok, detail in checks]
        data += list((extra or {}).items())
        ok_all = all(ok for _, ok, _ in checks)
        self.evidence_card(page, title, data, "PASS" if ok_all else "FAIL")
        _assert_checks(checks)


@pytest.fixture
def q(api, page, goto, login, new_page, snap, make_image, evidence_card, note) -> Q:
    return Q(api, page, goto, login, new_page, snap, make_image, evidence_card, note)


@pytest.fixture(scope="module", autouse=True)
def _queue_module_guard(base_url: str, test_key: str):
    """ตอนจบไฟล์: เปิด Dispatcher คืนเสมอ (กรณีสาย G6 คง PAUSE ไว้) และล้างสถานะข้ามเทสต์"""
    yield
    if _STATE.get("paused_held"):
        try:
            req = urllib.request.Request(f"{base_url}/api/test/dispatcher", data=b'{"paused": false}', method="POST",
                                         headers={"Content-Type": "application/json", "X-Test-Key": test_key})
            urllib.request.urlopen(req, timeout=15).close()
        except Exception:
            pass
    _STATE.clear()


def _all_attr(rows: list[dict], names: list[str], key: str, value: str) -> list[tuple[str, bool, Any]]:
    """rows = dataset ของ result-row · names = data-item ที่ต้องมี"""
    by = {r.get("item"): r for r in rows}
    missing = [n for n in names if n not in by]
    wrong = {n: by[n].get(key) for n in names if n in by and by[n].get(key) != value}
    return [(f"มีแถวครบ {len(names)} ไฟล์", not missing, missing or "ครบ"),
            (f"ทุกแถว data-{key} = {value}", not wrong, wrong or "ครบ")]


# ====================================================================== 2.2 G1 จำนวนรูปต่อชุด
def _g1_accept(q: Q, tc: str, n: int, timeout: float | None = None) -> tuple[list[dict], float]:
    q.reset()
    q.login("staff1")
    rels = bulk_range(1, n)
    rows, elapsed = q.ui_accept(q.files(rels), timeout=timeout)
    names = [base(r) for r in rels]
    count = q.count()
    q.verdict(f"{tc} · ชุด {n} รูป รับ", [
        (f"result-row = {n}", len(rows) == n, len(rows)),
        (f"COUNT = {n}", count == n, count),
    ] + _all_attr(rows, names, "status", "OK"), {"เวลาจาก submit-send ถึง WAIT-FINAL จบ (วินาที)": round(elapsed, 1)})
    return rows, elapsed


@pytest.mark.tc("TC-G1-1")
def test_g1_1_empty_batch_rejected(q: Q):
    q.reset()
    q.login("staff1")
    # (ก) UI: กด submit-send โดยไม่เลือกไฟล์ · (ข) API: ไม่มีส่วน files (มีแค่ urgent=false)
    q.reject_ui_api("TC-G1-1", [])


@pytest.mark.tc("TC-G1-2")
def test_g1_2_batch_1_accepted(q: Q):
    rows, _ = _g1_accept(q, "TC-G1-2", 1)
    assert rows[0].get("item") == "kA_f90_d100_01.jpg"


@pytest.mark.tc("TC-G1-3")
def test_g1_3_batch_29_accepted(q: Q):
    _g1_accept(q, "TC-G1-3", 29)


@pytest.mark.tc("TC-G1-4")
def test_g1_4_batch_30_accepted_within_60s(q: Q):
    # timeout ของ WAIT-FINAL ตั้งเกิน 60 เพื่อวัดเวลาจริงแล้วตัดสินด้วยเกณฑ์ ≤ 60 วินาที (NFR-07)
    _rows, elapsed = _g1_accept(q, "TC-G1-4", 30, timeout=180)
    q.note(f"เวลาจากกด submit-send จนทุกแถวได้สถานะสุดท้าย = {elapsed:.1f} วินาที (MOCK_DELAY_MS ตาม .env)")
    q.snap(q.page, f"30 แถวครบใน {elapsed:.1f} วินาที (เกณฑ์ ≤ 60)")
    assert elapsed <= 60.0, f"NFR-07: 30 รายการใช้ {elapsed:.1f} วินาที เกิน 60"


@pytest.mark.tc("TC-G1-5")
def test_g1_5_batch_31_rejected(q: Q):
    q.reset()
    q.login("staff1")
    q.reject_ui_api("TC-G1-5", q.files(bulk_range(1, 31)))


# ====================================================================== 2.2 G2 ขนาด/ชนิดไฟล์
def _accept_one(q: Q, tc: str, rel: str, nbytes: int | None = None) -> None:
    q.reset()
    q.login("staff1")
    f = q.sized(rel, nbytes) if nbytes is not None else q.make_image(rel)
    rows, _ = q.ui_accept([f])
    q.verdict(f"{tc} · {base(rel)} ({f.stat().st_size:,} ไบต์) รับ", [
        ("ไฟล์ที่ส่งมีขนาดตามแผน", nbytes is None or f.stat().st_size == nbytes, f.stat().st_size),
        ("result-row = 1", len(rows) == 1, len(rows)),
    ] + _all_attr(rows, [base(rel)], "status", "OK"))


@pytest.mark.tc("TC-G2-1")
def test_g2_1_size_5242879_accepted(q: Q):
    _accept_one(q, "TC-G2-1", "size/kA_f90_d100_a.png", 5_242_879)


@pytest.mark.tc("TC-G2-2")
def test_g2_2_size_5242880_accepted(q: Q):
    _accept_one(q, "TC-G2-2", "size/kA_f90_d100_b.png", 5_242_880)


@pytest.mark.tc("TC-G2-3")
def test_g2_3_size_5242881_rejected(q: Q):
    q.reset()
    q.login("staff1")
    q.reject_ui_api("TC-G2-3", [q.sized("size/kA_f90_d100_c.png", 5_242_881)])


@pytest.mark.tc("TC-G2-4")
def test_g2_4_mixed_with_gif_rejects_all(q: Q):
    q.reset()
    q.login("staff1")
    q.reject_ui_api("TC-G2-4", q.files([bulk(1), bulk(2), "type/anim.gif"]), api_too=False)


@pytest.mark.tc("TC-G2-5")
def test_g2_5_webp_rejected(q: Q):
    q.reset()
    q.login("staff1")
    q.reject_ui_api("TC-G2-5", q.files(["type/pic.webp"]), api_too=False)


@pytest.mark.tc("TC-G2-6")
def test_g2_6_text_named_jpg_rejected(q: Q):
    q.reset()
    q.login("staff1")
    f = q.make_image("type/fake.jpg")
    assert f.read_bytes() == b"hello", "type/fake.jpg ต้องมีเนื้อหา hello"
    q.reject_ui_api("TC-G2-6", [f])


def _reject_api_only(q: Q, tc: str, f: Path) -> None:
    q.reset()
    before = q.count()
    r = q.submit_api("staff1", [f])
    after = q.count()
    q.verdict(f"{tc} · SUBMIT-API {f.name}", [
        ("ไม่ใช่ 2xx", not 200 <= r.status < 300, f"{r.status} {r.text[:160]}"),
        ("COUNT = 0", before == 0 and after == 0, f"{before} → {after}"),
    ], {"ไฟล์": f"{f.name} ({f.stat().st_size} ไบต์ · หัวไฟล์ {f.read_bytes()[:6]!r})"})


@pytest.mark.tc("TC-G2-7")
def test_g2_7_zero_byte_rejected(q: Q):
    f = q.make_image("type/empty.png")
    assert f.stat().st_size == 0
    _reject_api_only(q, "TC-G2-7", f)


@pytest.mark.tc("TC-G2-8")
def test_g2_8_pdf_rejected(q: Q):
    q.reset()
    q.login("staff1")
    q.reject_ui_api("TC-G2-8", q.files(["type/doc.pdf"]), api_too=False)


@pytest.mark.tc("TC-G2-9")
def test_g2_9_valid_plus_oversize_rejects_all(q: Q):
    q.reset()
    q.login("staff1")
    good = q.make_image("kA_f90_d100.jpg")
    big = q.sized("size/kA_f90_d100_c.png", 5_242_881)
    q.reject_ui_api("TC-G2-9", [good, big], api_too=False)


@pytest.mark.tc("TC-G2-10")
def test_g2_10_gif_bytes_named_png_rejected(q: Q):
    data = render_image(60, 80, "GIF")
    assert data[:3] == b"GIF", "ไฟล์ต้องเป็นไบต์ GIF จริง"
    _reject_api_only(q, "TC-G2-10", q.make_image("type/gif_as.png", data=data))


# ====================================================================== 2.2 G3 ชุดด่วน
def _g3_accept(q: Q, tc: str, n: int, urgent: bool) -> None:
    q.reset()
    q.login("staff1")
    rels = bulk_range(1, n)
    rows, _ = q.ui_accept(q.files(rels), urgent=urgent)
    q.verdict(f"{tc} · ชุด{'ด่วน' if urgent else 'ปกติ'} {n} รูป รับ",
              [(f"result-row = {n}", len(rows) == n, len(rows))]
              + _all_attr(rows, [base(r) for r in rels], "urgent", "true" if urgent else "false"))


@pytest.mark.tc("TC-G3-1")
def test_g3_1_urgent_4_accepted(q: Q):
    _g3_accept(q, "TC-G3-1", 4, True)


@pytest.mark.tc("TC-G3-2")
def test_g3_2_urgent_5_accepted(q: Q):
    _g3_accept(q, "TC-G3-2", 5, True)


@pytest.mark.tc("TC-G3-3")
def test_g3_3_urgent_6_rejected(q: Q):
    q.reset()
    q.login("staff1")
    q.reject_ui_api("TC-G3-3", q.files(bulk_range(1, 6)), urgent=True)


@pytest.mark.tc("TC-G3-4")
def test_g3_4_normal_6_not_capped(q: Q):
    _g3_accept(q, "TC-G3-4", 6, False)


# ====================================================================== 2.2 Outbox
@pytest.mark.tc("TC-OUT-1")
def test_out_1_outbox_queued_in_order(q: Q):
    q.reset()
    q.api.pause()
    col = enq_col()  # ตรวจชื่อคอลัมน์ก่อน (คาด enqueue_no) · 0 หรือ 2 ชื่อ = BLOCKED
    rels = bulk_range(1, 3)
    names = [base(r) for r in rels]
    q.submit_ok("staff1", q.files(rels))
    api_rows = {r["filename"]: r for r in q.rows()}
    db_rows = db(f"SELECT filename, status, attempts, seq IS NULL, {col} FROM items ORDER BY {col}")
    enq = [int(r[4]) for r in db_rows]
    checks: list[tuple[str, bool, Any]] = [
        ("API: 3 แถว", len(api_rows) == 3, sorted(api_rows)),
        ("API: ทุกแถว status = QUEUED", all(api_rows.get(n, {}).get("status") == "QUEUED" for n in names),
         {n: api_rows.get(n, {}).get("status") for n in names}),
        ("API: seq ว่าง (null หรือ \"\")", all(api_rows.get(n, {}).get("seq") in (None, "") for n in names),
         {n: api_rows.get(n, {}).get("seq") for n in names}),
        ("API: attempts = 0", all(api_rows.get(n, {}).get("attempts") == 0 for n in names),
         {n: api_rows.get(n, {}).get("attempts") for n in names}),
        ("DB: 3 แถว QUEUED", len(db_rows) == 3 and all(r[1] == "QUEUED" for r in db_rows), db_rows),
        ("DB: seq IS NULL ทุกแถว", all(r[3] == "t" for r in db_rows), [r[3] for r in db_rows]),
        ("DB: attempts = 0", all(r[2] == "0" for r in db_rows), [r[2] for r in db_rows]),
        (f"DB: {col} ไม่ซ้ำและเพิ่มขึ้นเคร่งครัด", len(set(enq)) == 3 and enq == sorted(enq), enq),
        (f"DB: เรียงตาม {col} = _01 < _02 < _03", [r[0] for r in db_rows] == names, [r[0] for r in db_rows]),
    ]
    q.api.resume()
    final = {r["filename"]: r["status"] for r in q.wait_final(3)}
    checks.append(("หลัง RESUME ทุกแถว OK", final == {n: "OK" for n in names}, final))
    q.verdict("TC-OUT-1 · Outbox QUEUED เรียงตามลำดับรับ", checks, {"ENQ_COL": col})


@pytest.mark.tc("TC-OUT-2")
def test_out_2_rejected_batches_leave_nothing(q: Q):
    q.reset()
    sql = ("SELECT (SELECT count(*) FROM batches), (SELECT count(*) FROM items), "
           "(SELECT count(*) FROM item_blobs)")
    counts = [db(sql)[0]]
    sets = [
        ("ชุด 31 รูป (TC-G1-5)", q.files(bulk_range(1, 31)), False),
        ("ชุดผสมเกินขนาด (TC-G2-9)", [q.make_image("kA_f90_d100.jpg"), q.sized("size/kA_f90_d100_c.png", 5_242_881)],
         False),
        ("ชุดด่วน 6 (TC-G3-3)", q.files(bulk_range(1, 6)), True),
    ]
    checks: list[tuple[str, bool, Any]] = [("ก่อนส่ง batches/items/item_blobs = 0/0/0", counts[0] == ["0", "0", "0"],
                                            counts[0])]
    for label, files, urgent in sets:
        r = q.submit_api("staff1", files, urgent)
        c = db(sql)[0]
        counts.append(c)
        checks += [(f"{label}: ไม่ใช่ 2xx", not 200 <= r.status < 300, f"{r.status} {r.text[:120]}"),
                   (f"{label}: batches/items/item_blobs ยัง 0/0/0", c == ["0", "0", "0"], c)]
    q.verdict("TC-OUT-2 · ชุดที่ถูกปฏิเสธไม่เหลือข้อมูลในฐานข้อมูล", checks)


# ====================================================================== 2.3 G4 ลำดับ 4 : 1
def _g4_run(q: Q, batches: list[tuple[list[str], bool]]) -> list[dict]:
    """RESET → PAUSE → staff1 SUBMIT-UI ตามลำดับ → RESUME → WAIT-FINAL → /results อ่าน data-seq"""
    q.reset()
    q.api.pause()
    q.login("staff1")
    total = 0
    for rels, urgent in batches:
        status, _ = q.ui_submit(q.files(rels), urgent, label=f"{len(rels)} รูป {'ด่วน' if urgent else 'ปกติ'}")
        assert status == 201, f"ส่ง {len(rels)} รูป (urgent={urgent}) ได้ {status}"
        q.page.wait_for_url(re.compile(r"/results"), timeout=15_000)
        total += len(rels)
    q.api.resume()
    q.wait_final(total)
    q.goto("/results", label="staff1 เปิด /results อ่าน data-seq")
    rows = q.ui_wait_rows(total)
    q.snap(q.page, "data-seq ของทุกแถว", highlight=q.page.locator(ROW))
    return rows


def _seq_map(rows: list[dict]) -> dict[str, int | None]:
    return {r["item"]: _seq(r.get("seq")) for r in rows}


def _order(got: dict[str, int | None]) -> list[str]:
    return [f"{s}:{n.replace('kA_f90_d100_', '').replace('.jpg', '')}"
            for n, s in sorted(got.items(), key=lambda x: x[1] or 999)]


def _streak_violations(rows: list[dict]) -> list[str]:
    """ด่วนติดกันเกิน 4 ขณะยังมีรายการปกติรออยู่ (ปกติที่ seq มากกว่า = ยังไม่ถูกหยิบ ณ ตอนนั้น)"""
    order = sorted((r for r in rows if _seq(r.get("seq")) is not None), key=lambda r: _seq(r["seq"]))
    out, streak = [], 0
    for i, r in enumerate(order):
        if r.get("urgent") == "true":
            streak += 1
            if streak > 4 and any(o.get("urgent") != "true" for o in order[i:]):
                out.append(f"{r['item']} (seq {r['seq']}) เป็นด่วนลำดับที่ {streak} ติดกัน")
        else:
            streak = 0
    return out


def _expect_seq(order: list[str]) -> dict[str, int]:
    """['U01', 'U02', 'N01', …] → {'kA_f90_d100_U01.jpg': 1, …}"""
    return {f"kA_f90_d100_{t}.jpg": i + 1 for i, t in enumerate(order)}


def _g4_verdict(q: Q, tc: str, rows: list[dict], expected: dict[str, int], extra_checks=None) -> None:
    got = _seq_map(rows)
    wrong = {n: (got.get(n), e) for n, e in expected.items() if got.get(n) != e}
    q.verdict(tc, [
        (f"แถวครบ {len(expected)}", len(rows) == len(expected), len(rows)),
        ("data-seq ตรงตารางแผนทุกไฟล์ (ได้, คาด)", not wrong, wrong or f"ตรงทั้ง {len(expected)}"),
    ] + (extra_checks or []), {"ลำดับที่ได้": _order(got)})


@pytest.mark.tc("TC-G4-1")
def test_g4_1_ratio_4_to_1_v9(q: Q):
    rows = _g4_run(q, [(bulk_range(1, 10, bulk_n), False), (bulk_range(1, 5, bulk_u), True),
                       (bulk_range(6, 10, bulk_u), True)])
    order = (["U01", "U02", "U03", "U04", "N01", "U05", "U06", "U07", "U08", "N02", "U09", "U10"]
             + [f"N{i:02d}" for i in range(3, 11)])
    got = _seq_map(rows)
    n03 = got.get("kA_f90_d100_N03.jpg")
    late = {n: s for n, s in got.items() if "_U" in n and (s is None or n03 is None or s >= n03)}
    viol = _streak_violations(rows)
    _g4_verdict(q, "TC-G4-1 · ฉาก V9 ปกติ 10 → ด่วน 5 → ด่วน 5", rows, _expect_seq(order), [
        ("ไม่มีด่วนติดกันเกิน 4 ขณะมีปกติรอ", not viol, viol or "ไม่มี"),
        ("ด่วนทุกรายการ seq < seq(N03) = 13", not late and n03 == 13, late or f"N03 = {n03}"),
    ])


@pytest.mark.tc("TC-G4-2")
def test_g4_2_urgent_only_no_cap(q: Q):
    rows = _g4_run(q, [(bulk_range(1, 5, bulk_u), True), (bulk_range(6, 10, bulk_u), True)])
    _g4_verdict(q, "TC-G4-2 · ไม่มีปกติรอ ด่วนติดกันได้", rows, _expect_seq([f"U{i:02d}" for i in range(1, 11)]))


@pytest.mark.tc("TC-G4-3")
def test_g4_3_urgent_after_normal_picked_first(q: Q):
    rows = _g4_run(q, [(bulk_range(1, 3, bulk_n), False), (bulk_range(1, 5, bulk_u), True)])
    _g4_verdict(q, "TC-G4-3 · ด่วนส่งหลังปกติแต่ถูกหยิบก่อน", rows,
                _expect_seq(["U01", "U02", "U03", "U04", "N01", "U05", "N02", "N03"]))


@pytest.mark.tc("TC-G4-4")
def test_g4_4_normal_only_fifo(q: Q):
    rows = _g4_run(q, [(bulk_range(1, 5, bulk_n), False)])
    _g4_verdict(q, "TC-G4-4 · ปกติอย่างเดียว FIFO", rows, _expect_seq([f"N{i:02d}" for i in range(1, 6)]))


@pytest.mark.tc("TC-G4-5")
def test_g4_5_streak_3_then_4(q: Q):
    rows = _g4_run(q, [(bulk_range(1, 3, bulk_u), True), (bulk_range(1, 2, bulk_n), False),
                       (bulk_range(4, 5, bulk_u), True)])
    _g4_verdict(q, "TC-G4-5 · ด่วนติดกัน 3 → ด่วนต่อได้ · ติดกัน 4 → ต้องปกติ", rows,
                _expect_seq(["U01", "U02", "U03", "U04", "N01", "U05", "N02"]))


@pytest.mark.tc("TC-SEQ-1")
def test_seq_1_seq_global_once_per_item(q: Q):
    q.reset()
    s1 = q.files(bulk_range(1, 4) + [FAIL2])
    s2 = q.files(bulk_range(5, 9))
    q.submit_ok("staff1", s1)
    q.submit_ok("staff2", s2)
    seen_fail2: list[str] = []

    def done():
        rows = q.rows()
        for r in rows:
            if r["filename"] == FAIL2 and str(r.get("seq") or "") != "":
                seen_fail2.append(str(r["seq"]))
        return rows if len(rows) >= 10 and not any(r["status"] in ACTIVE for r in rows) else None

    rows = _poll(done, G5_TIMEOUT, 0.5, "WAIT-FINAL 10 แถว (poll ทุก 0.5 วินาที)")
    seqs = sorted(_seq(r.get("seq")) or 0 for r in rows)
    fail2_row = next((r for r in rows if r["filename"] == FAIL2), {})
    q.reset()
    q.submit_ok("staff1", q.files([bulk(1)]))
    after = q.wait_final(1)
    seq_after = str(after[0].get("seq")) if after else None
    q.login("staff1")
    q.goto("/results", label="หลัง RESET ส่ง 1 รายการ")
    row = q.page.locator(f'{ROW}[data-item="kA_f90_d100_01.jpg"]')
    expect(row).to_have_count(1)
    ui_seq = row.get_attribute("data-seq")
    q.snap(q.page, f"แถวใหม่ data-seq = {ui_seq}", highlight=row)
    q.verdict("TC-SEQ-1 · data-seq เริ่ม 1 เพิ่มทีละ 1 ทั้งระบบ และออกครั้งเดียว", [
        ("seq ของ 10 แถว = {1…10} (ข้ามหน่วย)", seqs == list(range(1, 11)), seqs),
        ("fail2 ได้ attempts 3 (ผ่านการลองซ้ำจริง)", fail2_row.get("attempts") == 3, fail2_row.get("attempts")),
        ("seq ของ fail2 ไม่เปลี่ยนระหว่างลองซ้ำ", len(set(seen_fail2)) == 1, sorted(set(seen_fail2))),
        ("หลัง RESET ส่ง 1 รายการได้ seq = 1 (API · UI)", seq_after == "1" and ui_seq == "1",
         f"API {seq_after} · UI {ui_seq}"),
    ], {"จำนวนครั้งที่อ่าน seq ของ fail2": len(seen_fail2)})


# ====================================================================== 2.3 G5 ลองซ้ำ
def _g5_scene(q: Q, rels: list[str]) -> list[dict]:
    q.reset()
    q.login("staff1")
    rows, _ = q.ui_accept(q.files(rels), timeout=G5_TIMEOUT)
    return rows


def _row_by(rows: list[dict], name: str) -> dict:
    return next((r for r in rows if r.get("item") == name), {})


@pytest.mark.tc("TC-G5-1")
def test_g5_1_fail2_ok_on_third(q: Q):
    rows = _g5_scene(q, [FAIL2])
    row = q.page.locator(f'{ROW}[data-item="{FAIL2}"]')
    expect(row).to_have_attribute("data-status", "OK")
    expect(row).to_have_attribute("data-attempts", "3")
    q.snap(q.page, "fail2 → OK · attempts 3", highlight=row)
    r = _row_by(rows, FAIL2)
    q.verdict("TC-G5-1 · ล้มเหลว 2 ครั้ง ครั้งที่ 3 สำเร็จ", [
        ("data-status = OK", r.get("status") == "OK", r.get("status")),
        ("data-attempts = 3", r.get("attempts") == "3", r.get("attempts")),
    ])


@pytest.mark.tc("TC-G5-2")
def test_g5_2_poison_error_after_3(q: Q):
    rows = _g5_scene(q, [POISON])
    row = q.page.locator(f'{ROW}[data-item="{POISON}"]')
    expect(row).to_have_attribute("data-status", "ERROR")
    expect(row).to_have_attribute("data-attempts", "3")
    q.snap(q.page, "poison → ERROR · attempts 3", highlight=row)
    r = _row_by(rows, POISON)
    ok = r.get("status") == "ERROR" and r.get("attempts") == "3"
    if ok:
        _STATE["g52"] = True
    q.verdict("TC-G5-2 · ล้มเหลว 3 ครั้ง → ERROR ไม่มีครั้งที่ 4", [
        ("data-status = ERROR", r.get("status") == "ERROR", r.get("status")),
        ("data-attempts = 3", r.get("attempts") == "3", r.get("attempts")),
    ])


@pytest.mark.tc("TC-G5-4")
def test_g5_4_resubmit_error_item(q: Q):
    # ต่อจาก TC-G5-2: ในระบบต้องมี poison 1 แถว ERROR · ถ้ารันแยก สร้างฉาก G5-2 ใหม่
    cur = q.rows()
    if not (_STATE.get("g52") and len(cur) == 1 and cur[0]["filename"] == POISON and cur[0]["status"] == "ERROR"):
        q.note("ไม่ได้รันต่อจาก TC-G5-2 จึงสร้างฉาก poison 1 แถว (ERROR) ใหม่")
        _g5_scene(q, [POISON])
        cur = q.rows()
    old_ids = {r["id"] for r in cur}
    q.login("staff1")
    rows_ui, _ = q.ui_accept(q.files([POISON]), timeout=G5_TIMEOUT, expected_total=2)
    api_rows = [r for r in q.rows() if r["filename"] == POISON]
    new = [r for r in api_rows if r["id"] not in old_ids]
    old = [r for r in api_rows if r["id"] in old_ids]
    ui_poison = q.page.locator(f'{ROW}[data-item="{POISON}"]')
    expect(ui_poison).to_have_count(2)
    top = q.page.locator(ROW).first
    q.snap(q.page, "poison 2 แถว (แถวใหม่อยู่บน)", highlight=ui_poison)
    q.verdict("TC-G5-4 · ส่งรายการ ERROR ใหม่ได้", [
        ("รับ (ไม่มี submit-error · ไป /results)", "/results" in q.page.url, q.page.url),
        ("มี 2 แถวชื่อ poison", len(api_rows) == 2, len(api_rows)),
        ("NEW-ROW 1 แถวพอดี", len(new) == 1, [r["id"] for r in new]),
        ("แถวใหม่ ERROR attempts 3", len(new) == 1 and new[0]["status"] == "ERROR" and new[0]["attempts"] == 3,
         [(r["status"], r["attempts"]) for r in new]),
        ("แถวเก่ายัง ERROR attempts 3", len(old) == 1 and old[0]["status"] == "ERROR" and old[0]["attempts"] == 3,
         [(r["status"], r["attempts"]) for r in old]),
        ("UI แถวบนสุด = แถวใหม่ (ERROR · 3)", top.get_attribute("data-status") == "ERROR"
         and top.get_attribute("data-attempts") == "3", f"{top.get_attribute('data-status')} · "
         f"{top.get_attribute('data-attempts')}"),
    ])


@pytest.mark.tc("TC-G5-3")
def test_g5_3_mixed_fail2_poison_normal_v10(q: Q):
    t0 = time.time()
    rels = [FAIL2, POISON] + bulk_range(1, 3)
    rows = _g5_scene(q, rels)
    f2, po = _row_by(rows, FAIL2), _row_by(rows, POISON)
    normal = [_row_by(rows, base(r)) for r in bulk_range(1, 3)]
    over = [r.get("item") for r in rows if (_seq(r.get("attempts")) or 0) > 3]
    ok = (f2.get("status"), f2.get("attempts"), po.get("status"), po.get("attempts")) == ("OK", "3", "ERROR", "3")
    if ok:
        _STATE["g53"] = {"t0": t0}
    q.verdict("TC-G5-3 · ชุดผสม fail2 · poison · ปกติ (ฉาก V10)", [
        ("fail2 → OK attempts 3", (f2.get("status"), f2.get("attempts")) == ("OK", "3"),
         (f2.get("status"), f2.get("attempts"))),
        ("poison → ERROR attempts 3", (po.get("status"), po.get("attempts")) == ("ERROR", "3"),
         (po.get("status"), po.get("attempts"))),
        ("ปกติ 3 แถว → OK attempts 1", all((r.get("status"), r.get("attempts")) == ("OK", "1") for r in normal),
         [(r.get("item"), r.get("status"), r.get("attempts")) for r in normal]),
        ("ทุกแถว data-attempts ≤ 3", not over, over or "ครบ"),
    ])


@pytest.mark.tc("TC-G5-5")
def test_g5_5_attempts_le_3_and_in_nginx_log(q: Q):
    # ต่อจาก TC-G5-3 · ถ้ารันแยก สร้างฉาก G5-3 ใหม่ (เริ่มจับเวลาล็อกก่อน RESET)
    names = {r["filename"] for r in q.rows()}
    if not _STATE.get("g53") or names != {FAIL2, POISON, "kA_f90_d100_01.jpg", "kA_f90_d100_02.jpg",
                                          "kA_f90_d100_03.jpg"}:
        q.note("ไม่ได้รันต่อจาก TC-G5-3 จึงสร้างฉาก V10 ใหม่")
        t0 = time.time()
        _g5_scene(q, [FAIL2, POISON] + bulk_range(1, 3))
        _STATE["g53"] = {"t0": t0}
    t0 = _STATE["g53"]["t0"]
    ids = {r["filename"]: r["id"] for r in q.rows() if r["filename"] in (FAIL2, POISON)}
    att: dict[str, list[list[str]]] = {}
    for name, iid in ids.items():
        att[name] = db("SELECT attempt_no, http_status, ok, coalesce(request_id, '') FROM attempts "
                       f"WHERE item_id = {_sql_str(iid)} ORDER BY attempt_no, id")
    by_id: dict[str, list[list[str]]] = {}
    for f in ai_records(t0):
        by_id.setdefault(f[0], []).append(f)
    log_check: dict[str, Any] = {}
    for name, rows in att.items():
        for a in rows:
            hits = by_id.get(a[3], [])
            log_check[f"{name}#{a[0]}"] = (len(hits), hits[0][5] if hits else None, a[1])
    log_bad = {k: v for k, v in log_check.items() if not (v[0] == 1 and v[1] == v[2])}
    po, f2 = att.get(POISON, []), att.get(FAIL2, [])
    q.verdict("TC-G5-5 · คำขอจริงต่อรายการ ≤ 3 และตรงกับล็อก NGINX", [
        ("poison: attempt_no = 1, 2, 3", [a[0] for a in po] == ["1", "2", "3"], [a[0] for a in po]),
        ("poison: http_status 500 ทั้งหมด", [a[1] for a in po] == ["500"] * 3, [a[1] for a in po]),
        ("fail2: attempt_no = 1, 2, 3", [a[0] for a in f2] == ["1", "2", "3"], [a[0] for a in f2]),
        ("fail2: http_status 500 · 500 · 200", [a[1] for a in f2] == ["500", "500", "200"], [a[1] for a in f2]),
        ("ไม่มี attempt_no = 4", all(a[0] != "4" for a in po + f2), [a[0] for a in po + f2]),
        ("ทุก request_id พบในล็อก 1 บรรทัด และ $status ตรง http_status", bool(log_check) and not log_bad,
         log_bad or log_check),
    ], {"ล็อก": str(NGINX_LOG), "บรรทัด /v1/chat/completions ตั้งแต่เริ่ม TC-G5-3": sum(len(v) for v in by_id.values())})


# ====================================================================== 2.4 G6 เพดาน 429
def _g6_api(q: Q, tc: str, p: int, n: int, expect_code: int, retry_after: str | None) -> None:
    """FILL(p) → SUBMIT-API ปกติ n (bulk_01…n) → ตรวจรหัส · Retry-After · telemetry-pending · COUNT"""
    q.fill(p)
    before = q.count()
    r = q.submit_api("staff1", q.files(bulk_range(1, n)))
    after = q.count()
    pend = q.telemetry(expect_pending=p + n if expect_code == 201 else p)
    checks: list[tuple[str, bool, Any]] = [(f"HTTP {expect_code}", r.status == expect_code, f"{r.status} {r.text[:160]}")]
    if expect_code == 201:
        checks.append((f"telemetry-pending = {p + n}", pend == p + n, pend))
    else:
        checks += [(f"Retry-After = {retry_after}", r.header("Retry-After") == retry_after, r.header("Retry-After")),
                   (f"telemetry-pending ยัง {p}", pend == p, pend),
                   (f"COUNT ยัง {p}", after == before == p, f"{before} → {after}")]
    q.verdict(f"{tc} · P {p} + n {n} = {p + n}", checks)


@pytest.mark.tc("TC-G6-1")
def test_g6_1_p_plus_n_199_accepted(q: Q):
    _g6_api(q, "TC-G6-1", 169, 30, 201, None)


@pytest.mark.tc("TC-G6-3")
def test_g6_3_p_plus_n_201_gets_429(q: Q):
    _g6_api(q, "TC-G6-3", 171, 30, 429, "60")


@pytest.mark.tc("TC-G6-5")
def test_g6_5_p_plus_n_208_retry_60(q: Q):
    _g6_api(q, "TC-G6-5", 178, 30, 429, "60")


@pytest.mark.tc("TC-G6-6")
def test_g6_6_p_plus_n_209_retry_120(q: Q):
    _g6_api(q, "TC-G6-6", 179, 30, 429, "120")


@pytest.mark.tc("TC-G6-10")
def test_g6_10_pending_counted_across_units(q: Q):
    q.reset()
    q.api.pause()
    q.submit_backlog("staff1", 100, "F")
    q.submit_backlog("staff2", 100, "G")
    pend_before = q.telemetry(expect_pending=200, label="staff1 100 + staff2 100")
    before = q.count()
    r = q.submit_api("staff1", q.files([bulk(1)]))
    after = q.count()
    pend = q.telemetry(expect_pending=200, label="หลัง staff1 ส่ง 1 รายการ")
    q.verdict("TC-G6-10 · P นับทั้งระบบ ไม่ใช่รายหน่วย", [
        ("สภาพก่อน telemetry-pending = 200", pend_before == 200, pend_before),
        ("HTTP 429", r.status == 429, f"{r.status} {r.text[:160]}"),
        ("Retry-After = 60", r.header("Retry-After") == "60", r.header("Retry-After")),
        ("telemetry-pending = 200", pend == 200, pend),
        ("ไม่มีแถวใหม่", after == before, f"{before} → {after}"),
    ])


def _ensure_p200(q: Q, tc: str) -> None:
    """สภาพเริ่มของสาย "ต่อจาก TC-G6-2": P = 200 และ Dispatcher หยุดอยู่"""
    if _STATE.get("g6_p200") and q.telemetry(label=f"{tc} · ตรวจสภาพเริ่ม P = 200") == 200:
        q.hold_pause()
        return
    q.note(f"{tc}: ไม่ได้รันต่อจากสาย TC-G6-2 จึงสร้าง P = 200 ใหม่ (FILL(170) + 30)")
    q.fill(170)
    q.submit_ok("staff1", q.files(bulk_range(1, 30)))
    q.hold_pause()
    got = q.telemetry(expect_pending=200)
    if got != 200:
        pytest.skip(f"BLOCKED: สร้าง P = 200 ไม่ได้ (telemetry-pending = {got})")
    _STATE["g6_p200"] = True


@pytest.mark.tc("TC-G6-2")
def test_g6_2_p_plus_n_200_accepted(q: Q):
    q.fill(170)
    r = q.submit_api("staff1", q.files(bulk_range(1, 30)))
    q.hold_pause()  # คง PAUSE ไว้ให้ G6-4 → G6-7 → G6-8 → G6-9 → G6-11
    pend = q.telemetry(expect_pending=200)
    if r.status == 201 and pend == 200:
        _STATE["g6_p200"] = True
    q.verdict("TC-G6-2 · P 170 + n 30 = 200", [
        ("HTTP 201", r.status == 201, f"{r.status} {r.text[:160]}"),
        ("telemetry-pending = 200", pend == 200, pend),
    ])


@pytest.mark.tc("TC-G6-4")
def test_g6_4_full_queue_ui_message(q: Q):
    _ensure_p200(q, "TC-G6-4")
    f = q.files([bulk(1)])
    before = q.count()
    q.login("staff1")
    ui_status, ui_headers, err_text = q.ui_reject(f)
    after_ui = q.count()
    r = q.submit_api("staff1", f)
    after_api = q.count()
    q.verdict("TC-G6-4 · P = 200 ส่ง 1 รายการ", [
        ("UI: submit-error มีข้อความ", bool(err_text), err_text),
        ("API: HTTP 429", r.status == 429, f"{r.status} {r.text[:160]}"),
        ("API: Retry-After = 60", r.header("Retry-After") == "60", r.header("Retry-After")),
        ("COUNT ไม่เพิ่ม (UI · API)", after_ui == before and after_api == before, f"{before} → {after_ui} → {after_api}"),
    ], {"UI: รหัส · Retry-After": f"{ui_status} · {ui_headers.get('retry-after')}"})


@pytest.mark.tc("TC-G6-7")
def test_g6_7_p_plus_n_230_retry_240(q: Q):
    _ensure_p200(q, "TC-G6-7")
    before = q.count()
    r = q.submit_api("staff1", q.files(bulk_range(1, 30)))
    after = q.count()
    q.verdict("TC-G6-7 · P 200 + n 30 = 230", [
        ("HTTP 429", r.status == 429, f"{r.status} {r.text[:160]}"),
        ("Retry-After = 240", r.header("Retry-After") == "240", r.header("Retry-After")),
        ("ไม่มีแถวใหม่", after == before, f"{before} → {after}"),
    ])


@pytest.mark.tc("TC-G6-8")
def test_g6_8_urgent_not_counted_nor_rejected(q: Q):
    _ensure_p200(q, "TC-G6-8")
    r = q.submit_api("staff1", q.files(bulk_range(1, 5, bulk_u)), urgent=True)
    pend = q.telemetry(expect_pending=200)
    urgent_rows = [x for x in q.rows() if x["urgent"]]
    q.verdict("TC-G6-8 · ชุดด่วนไม่ถูกนับและไม่ถูกปฏิเสธ", [
        ("HTTP 201", r.status == 201, f"{r.status} {r.text[:160]}"),
        ("telemetry-pending ยัง 200", pend == 200, pend),
        ("มีแถวด่วนใหม่ 5 แถว", len(urgent_rows) == 5, len(urgent_rows)),
    ])


@pytest.mark.tc("TC-G6-9")
def test_g6_9_empty_batch_when_full_is_g1(q: Q):
    _ensure_p200(q, "TC-G6-9")
    before = q.count()
    r = q.submit_api("staff1", [])
    after = q.count()
    q.verdict("TC-G6-9 · ชุดว่างขณะเต็มถูกปฏิเสธด้วย G1", [
        ("ไม่ใช่ 2xx", not 200 <= r.status < 300, f"{r.status} {r.text[:160]}"),
        ("รหัสไม่ใช่ 429", r.status != 429, r.status),
        ("COUNT ไม่เพิ่ม", after == before, f"{before} → {after}"),
    ])


@pytest.mark.tc("TC-G6-11")
def test_g6_11_resume_drains_then_accepts(q: Q):
    _ensure_p200(q, "TC-G6-11")
    q.api.resume()
    _STATE["paused_held"] = False
    _STATE.pop("g6_p200", None)
    p = q.admin_page()
    q.goto("/telemetry", page=p, label="admin1 /telemetry หลัง RESUME")
    pend = p.get_by_test_id("telemetry-pending")
    t0 = time.monotonic()
    expect(pend).to_have_text("0", timeout=600_000)  # หน้า /telemetry รีเฟรชเองทุก 2 วินาที
    drained = time.monotonic() - t0
    q.snap(p, f"telemetry-pending = 0 หลัง {drained:.0f} วินาที", highlight=pend)
    r = q.submit_api("staff1", q.files(bulk_range(1, 30)))
    q.verdict("TC-G6-11 · เปิด Dispatcher แล้ว P ลดถึง 0 และรับได้อีก", [
        ("telemetry-pending ลดถึง 0 (≤ 600 วินาที)", True, f"{drained:.0f} วินาที"),
        ("ชุดใหม่ 30 รูป HTTP 201", r.status == 201, f"{r.status} {r.text[:160]}"),
    ])


# ====================================================================== 2.4 Telemetry · NGINX
@pytest.mark.tc("TC-TEL-1")
def test_tel_1_pending_counts_normal_only(q: Q):
    q.reset()
    q.api.pause()
    q.login("staff1")
    status, _ = q.ui_submit(q.files(bulk_range(1, 7)), False, label="staff1 ปกติ 7")
    assert status == 201, f"staff1 ปกติ 7 ได้ {status}"
    q.page.wait_for_url(re.compile(r"/results"), timeout=15_000)
    p2 = q.new_page()
    q.login("staff2", page=p2)
    status, _ = q.ui_submit(q.files(bulk_range(1, 5)), False, page=p2, label="staff2 ปกติ 5")
    assert status == 201, f"staff2 ปกติ 5 ได้ {status}"
    p2.wait_for_url(re.compile(r"/results"), timeout=15_000)
    status, _ = q.ui_submit(q.files(bulk_range(1, 3, bulk_u)), True, label="staff1 ด่วน 3")
    assert status == 201, f"staff1 ด่วน 3 ได้ {status}"
    q.page.wait_for_url(re.compile(r"/results"), timeout=15_000)
    pend_paused = q.telemetry(expect_pending=12, label="ขณะหยุด (ด่วน 3 ไม่นับ)")
    q.api.resume()
    q.wait_final(15)
    pend_after = q.telemetry(expect_pending=0, label="หลัง WAIT-FINAL (รีโหลด)")
    q.verdict("TC-TEL-1 · telemetry-pending นับเฉพาะปกติ QUEUED + PROCESSING ทุกหน่วย", [
        ("ขณะหยุด telemetry-pending = 12", pend_paused == 12, pend_paused),
        ("หลังจบ telemetry-pending = 0", pend_after == 0, pend_after),
    ])


def _tel2_scene(q: Q) -> list[dict]:
    """RESET → staff1 SUBMIT-API ปกติ 30 → WAIT-FINAL · เก็บเวลาเริ่ม (ใช้กับ LB-1 · LOG-1 · MOCK-4)"""
    t0 = time.time()
    q.reset()
    q.submit_ok("staff1", q.files(bulk_range(1, 30)))
    rows = q.wait_final(30)
    _STATE["tel2"] = {"t0": t0, "t1": time.time()}
    return rows


def _ensure_tel2(q: Q, tc: str) -> dict:
    rows = q.rows()
    if "tel2" not in _STATE or len(rows) != 30 or any(r["status"] in ACTIVE for r in rows):
        q.note(f"{tc}: ไม่ได้รันต่อจาก TC-TEL-2 จึงสร้างฉาก 30 รายการใหม่")
        _tel2_scene(q)
    return _STATE["tel2"]


@pytest.mark.tc("TC-TEL-2")
def test_tel_2_upstream_rows_consistent(q: Q):
    _tel2_scene(q)
    q.login("staff1")
    q.goto("/results", label="staff1 อ่าน data-upstream ของ 30 แถว")
    rows = q.ui_wait_rows(30)
    row_ups = {u for r in rows for u in _split_up(r.get("upstream"))}
    q.telemetry(label="admin1 /telemetry หลัง 30 รายการ")
    ups = q.upstreams()
    q.snap(q.admin_page(), "upstream-row", highlight=q.admin_page().get_by_test_id("upstream-row"))
    tel_ups = {u["upstream"] for u in ups}
    total = sum(int(u["count"] or 0) for u in ups)
    q.verdict("TC-TEL-2 · upstream-row ครบและตัวเลขสอดคล้อง", [
        ("upstream-row 2 แถว", len(ups) == 2, ups),
        ("data-upstream ของ 2 แถวครอบทุกค่า data-upstream ของ 30 แถวผล", bool(row_ups) and row_ups <= tel_ups,
         {"แถวผล": sorted(row_ups), "telemetry": sorted(tel_ups)}),
        ("ผลรวม data-count = 30", total == 30, total),
        ("data-state = up ทั้งคู่", len(ups) == 2 and all(u["state"] == "up" for u in ups), [u["state"] for u in ups]),
        ("30 แถวผล OK (สำเร็จครั้งแรก)", all(r.get("status") == "OK" and r.get("attempts") == "1" for r in rows),
         sorted({(r.get("status"), r.get("attempts")) for r in rows})),
    ])


@pytest.mark.tc("TC-LB-1")
def test_lb_1_two_upstreams_share_load_v15(q: Q):
    st = _ensure_tel2(q, "TC-LB-1")
    q.telemetry(label="admin1 /telemetry อ่าน upstream-row")
    ups = q.upstreams()
    q.snap(q.admin_page(), "data-count ทั้ง 2 แถว", highlight=q.admin_page().get_by_test_id("upstream-row"))
    counts = [int(u["count"] or 0) for u in ups]
    recs = ai_records(st["t0"], st["t1"] + 1)
    addrs = {a for f in recs for a in _split_up(f[2]) if a != "-"}
    q.verdict("TC-LB-1 · กระจายงาน 2 upstream (ฉาก V15)", [
        ("upstream-row 2 แถว", len(ups) == 2, ups),
        ("data-count > 0 ทั้ง 2 แถว", len(counts) == 2 and all(c > 0 for c in counts), counts),
        ("ล็อกมี $upstream_addr ต่างกัน 2 ที่อยู่", len(addrs) == 2, sorted(addrs)),
    ], {"บรรทัด /v1/chat/completions หลัง RESET": len(recs), "ล็อก": str(NGINX_LOG)})


@pytest.mark.tc("TC-LOG-1")
def test_log_1_hw_format_and_ids_from_nginx(q: Q):
    st = _ensure_tel2(q, "TC-LOG-1")
    lines = log_records(st["t0"], st["t1"] + 1)
    bad = ["|".join(f)[:200] for f in lines if not (len(f) == 9 and f[8] == STUDENT_TAG)]
    by_id: dict[str, list[list[str]]] = {}
    for f in lines:
        by_id.setdefault(f[0], []).append(f)
    rows = q.rows()
    mism: dict[str, Any] = {}
    for r in rows:
        hits = by_id.get(r.get("requestId") or "", [])
        if len(hits) != 1 or (r.get("upstream") or "") != hits[0][2]:
            mism[r["filename"]] = {"requestId": r.get("requestId"), "upstream": r.get("upstream"),
                                   "พบในล็อก": len(hits), "ช่องที่ 3": hits[0][2] if hits else None}
    q.login("staff1")
    q.goto("/results", label="data-request-id · data-upstream ของแถวผล")
    q.ui_wait_rows(30)
    q.snap(q.page, "แถวผล 30 แถว", highlight=q.page.locator(ROW))
    q.verdict("TC-LOG-1 · ล็อก hw และ X-Request-Id / X-Upstream ไม่สร้างเอง", [
        ("มีบรรทัดล็อกหลัง RESET", len(lines) > 0, len(lines)),
        (f"ทุกบรรทัดมี 9 ช่อง · ช่องที่ 9 = {STUDENT_TAG}", not bad, bad[:3] or "ครบ"),
        ("แถวผล 30 แถว", len(rows) == 30, len(rows)),
        ("ทุก requestId พบในช่องที่ 1 ของล็อก 1 บรรทัด และ upstream = ช่องที่ 3", not mism, mism or "ครบ 30"),
    ], {"ตัวอย่างบรรทัด": ["|".join(f) for f in lines[:2]]})


@pytest.mark.tc("TC-MOCK-4")
def test_mock_4_mock_delay_applied(q: Q):
    st = _ensure_tel2(q, "TC-MOCK-4")
    recs = [f for f in ai_records(st["t0"], st["t1"] + 1) if len(f) >= 6 and f[5] == "200"]

    def urt(v: str) -> float | None:
        parts = [p for p in _split_up(v) if p != "-"]
        try:
            return float(parts[-1]) if parts else None
        except ValueError:
            return None

    times = [urt(f[3]) for f in recs]
    slow = [t for t in times if t is None or t < 0.200]
    q.verdict("TC-MOCK-4 · mock หน่วง MOCK_DELAY_MS", [
        ("บรรทัด $status = 200 ของ /v1/chat/completions = 30", len(recs) == 30, len(recs)),
        ("$upstream_response_time ≥ 0.200 วินาที ทุกบรรทัด", bool(times) and not slow, slow or "ครบ"),
    ], {"ค่าน้อยสุด": min((t for t in times if t is not None), default=None), "ล็อก": str(NGINX_LOG)})


_NODE_CALL_NGINX = r"""
const auth = process.env.SS_AUTH || '';
const headers = { 'Content-Type': 'application/json' };
if (auth) headers.Authorization = auth;
const body = JSON.stringify({ model: 'mock', max_tokens: 8,
  messages: [{ role: 'user', content: [{ type: 'text', text: 'kA_f90_d100.jpg' }] }] });
fetch('http://nginx:8080/v1/chat/completions', { method: 'POST', headers, body })
  .then(r => console.log(JSON.stringify({ status: r.status })))
  .catch(e => { console.log(JSON.stringify({ error: String(e) })); process.exit(3); });
"""


def _ai_api_key() -> str | None:
    """AI_API_KEY จาก $SS_APP_DIR/.env · ไม่มีไฟล์ → อ่านจาก env ของ container nginx"""
    env = APP_DIR / ".env"
    if env.is_file():
        for ln in env.read_text(encoding="utf-8", errors="replace").splitlines():
            m = re.match(r"\s*AI_API_KEY\s*=\s*(.*)\s*$", ln)
            if m:
                return m.group(1).strip().strip("'\"") or None
    r = compose("exec", "-T", "nginx", "printenv", "AI_API_KEY", timeout=30)
    return _out(r).strip() or None if r.returncode == 0 else None


def _in_net(auth: str | None) -> dict:
    """IN-NET: ยิง http://nginx:8080/v1/chat/completions จากในเครือข่าย compose (service web มี node)"""
    args = ["exec", "-T"] + (["-e", f"SS_AUTH={auth}"] if auth else []) + ["web", "node", "-e", _NODE_CALL_NGINX]
    r = compose(*args, timeout=60)
    lines = [ln for ln in _out(r).splitlines() if ln.strip().startswith("{")]
    if r.returncode != 0 or not lines:
        pytest.skip(f"BLOCKED: เรียก nginx จากในเครือข่าย compose ไม่ได้: {_err(r)}")
    return json.loads(lines[-1])


@pytest.mark.tc("TC-KEY-1")
def test_key_1_nginx_checks_api_key(q: Q):
    key = _ai_api_key()
    if not key:
        pytest.skip("BLOCKED: หา AI_API_KEY ไม่ได้ (ไม่มี $SS_APP_DIR/.env และอ่านจาก container nginx ไม่ได้)")
    a = _in_net(None)
    b = _in_net("Bearer wrong-key")
    c = _in_net(f"Bearer {key}")
    q.verdict("TC-KEY-1 · NGINX ตรวจ API key (IN-NET POST http://nginx:8080/v1/chat/completions)", [
        ("(ก) ไม่มี Authorization → 401", a.get("status") == 401, a),
        ("(ข) Bearer wrong-key → 401", b.get("status") == 401, b),
        ("(ค) Bearer <AI_API_KEY> → ไม่ใช่ 401 (ขาควบคุม)", c.get("status") not in (None, 401), c),
    ], {"คำสั่ง": "docker compose exec -T [-e SS_AUTH=…] web node -e fetch(...)",
        "AI_API_KEY": f"{key[:2]}…({len(key)} ตัวอักษร · ไม่แสดงเต็ม)"})


# ====================================================================== 2.5 หน้า /results
@pytest.mark.tc("TC-RES-1")
def test_res_1_result_row_attributes(q: Q):
    q.reset()
    q.api.pause()
    normal, urgent = bulk_range(1, 2), [bulk_u(1)]
    q.submit_ok("staff1", q.files(normal))
    q.submit_ok("staff1", q.files(urgent), urgent=True)
    q.login("staff1")
    q.goto("/results", label="ขณะหยุด Dispatcher")
    rows_loc = q.page.locator(ROW)
    expect(rows_loc).to_have_count(3)
    for rel in normal + urgent:
        r = q.page.locator(f'{ROW}[data-item="{base(rel)}"]')
        expect(r).to_have_attribute("data-seq", "")
        expect(r).to_have_attribute("data-attempts", "0")
    paused = q.ui_rows()
    q.snap(q.page, "ขณะหยุด: data-seq ว่าง · data-attempts 0", highlight=rows_loc)
    q.api.resume()
    q.wait_final(3)
    rows = q.ui_wait_rows(3)  # ตารางดึงใหม่เองทุก 2 วินาที
    q.page.reload()
    rows = q.ui_wait_rows(3)
    q.snap(q.page, "หลังจบ: attribute ครบ", highlight=rows_loc)
    exp_urgent = {base(r): "false" for r in normal} | {base(r): "true" for r in urgent}
    bad: dict[str, list[str]] = {}
    for r in rows:
        errs = []
        if r.get("item") not in exp_urgent:
            errs.append(f"data-item={r.get('item')}")
        if r.get("unit") != "U1":
            errs.append(f"data-unit={r.get('unit')}")
        if r.get("urgent") != exp_urgent.get(r.get("item")):
            errs.append(f"data-urgent={r.get('urgent')}")
        if r.get("status") not in FINAL:
            errs.append(f"data-status={r.get('status')}")
        if r.get("originalStatus") != r.get("status"):
            errs.append(f"data-original-status={r.get('originalStatus')}")
        if (_seq(r.get("seq")) or 0) < 1:
            errs.append(f"data-seq={r.get('seq')}")
        if _seq(r.get("attempts")) is None or not 0 <= _seq(r.get("attempts")) <= 3:
            errs.append(f"data-attempts={r.get('attempts')}")
        if not r.get("upstream"):
            errs.append("data-upstream ว่าง")
        if not r.get("requestId"):
            errs.append("data-request-id ว่าง")
        if errs:
            bad[r.get("item") or "?"] = errs
    q.verdict("TC-RES-1 · result-row มี attribute ครบ", [
        ("ขณะหยุด: data-seq = \"\" · data-attempts = \"0\" ทุกแถว",
         len(paused) == 3 and all(p.get("seq") == "" and p.get("attempts") == "0" for p in paused),
         [(p.get("item"), p.get("seq"), p.get("attempts")) for p in paused]),
        ("หลังจบ: 3 แถว", len(rows) == 3, len(rows)),
        ("หลังจบ: attribute ครบและถูกต้องทุกแถว", not bad, bad or "ครบ"),
    ], {"ตัวอย่างแถว": rows[:1]})


@pytest.mark.tc("TC-RES-3")
def test_res_3_results_update_without_reload(q: Q):
    q.reset()
    q.api.pause()
    q.login("staff1")
    q.goto("/results", label="เปิด /results ค้างไว้ (ยังไม่มีแถว)")
    q.page.evaluate("() => { window.__ssNoReload = 'res3'; }")
    q.submit_ok("staff1", q.files([bulk(1)]))
    row = q.page.locator(f'{ROW}[data-item="kA_f90_d100_01.jpg"]')
    expect(row).to_have_count(1, timeout=15_000)
    expect(row).to_have_attribute("data-status", "QUEUED")
    q.snap(q.page, "แถวปรากฏเอง · QUEUED", highlight=row)
    q.api.resume()
    t0 = time.monotonic()
    expect(row).to_have_attribute("data-status", "OK", timeout=15_000)
    waited = time.monotonic() - t0
    marker = q.page.evaluate("() => window.__ssNoReload || null")
    q.snap(q.page, f"เปลี่ยนเป็น OK เองใน {waited:.1f} วินาที", highlight=row)
    q.verdict("TC-RES-3 · /results อัปเดตสถานะเองโดยไม่รีโหลด", [
        ("แถวปรากฏและเป็น QUEUED โดยไม่รีโหลด", True, "ผ่าน expect"),
        ("QUEUED → OK ภายใน 15 วินาทีหลัง RESUME", waited <= 15, f"{waited:.1f} วินาที"),
        ("หน้าไม่ถูกรีโหลด (ตัวแปรใน window ยังอยู่)", marker == "res3", marker),
    ])


@pytest.mark.tc("TC-RES-2")
def test_res_2_300_rows_single_page_newest_on_top(q: Q):
    q.reset()
    for b in range(10):
        rels = bulk_range(1, 30, bulk_n) if b == 9 else bulk_range(1, 30)
        q.submit_ok("staff1" if b % 2 == 0 else "staff2", q.files(rels))
        if b in (4, 9):  # WAIT-FINAL ทุก 5 ชุดเพื่อไม่เกิน G6
            q.wait_final((b + 1) * 30, timeout=_final_timeout(150) + 60)
    q.login("reviewer1")
    q.goto("/results", label="reviewer1 เปิด /results")
    rows_loc = q.page.locator(ROW)
    expect(rows_loc).to_have_count(300, timeout=30_000)
    first = rows_loc.first.get_attribute("data-item")
    pager = q.page.get_by_role("link", name=re.compile(r"ถัดไป|next|หน้า\s*\d|page\s*\d", re.I)).count() + \
        q.page.get_by_role("button", name=re.compile(r"ถัดไป|next|หน้า\s*\d|page\s*\d", re.I)).count()
    q.snap(q.page, f"300 แถว · บนสุด {first}", highlight=rows_loc.first)
    rows_loc.last.scroll_into_view_if_needed()
    q.snap(q.page, "แถวล่างสุด", highlight=rows_loc.last)
    count = rows_loc.count()
    q.verdict("TC-RES-2 · 300 แถวในหน้าเดียว รายการใหม่อยู่บน", [
        ("result-row = 300", count == 300, count),
        ("ไม่มีปุ่ม/ลิงก์หน้าถัดไป", pager == 0, pager),
        ("แถวบนสุดเป็นไฟล์ของชุดล่าสุด (_N…)", bool(first) and first.startswith("kA_f90_d100_N"), first),
    ])


# ====================================================================== 2.4 Failover (ท้ายสุดของไฟล์)
def _mock1_addr() -> str:
    """ที่อยู่ของ mock-ai-1 = IP จาก docker inspect + พอร์ตใน nginx.conf (ต้อง resolve ก่อนหยุด)"""
    port = None
    if NGINX_TEMPLATE.is_file():
        m = re.search(r"server\s+mock-ai-1:(\d+)", NGINX_TEMPLATE.read_text(encoding="utf-8", errors="replace"))
        port = m.group(1) if m else None
    if not port:
        pytest.skip(f"BLOCKED: อ่านพอร์ต mock-ai-1 จาก {NGINX_TEMPLATE} ไม่ได้")
    r = compose("ps", "-q", "mock-ai-1", timeout=30)
    cid = _out(r).strip().splitlines()[0] if r.returncode == 0 and _out(r).strip() else ""
    if not cid:
        pytest.skip(f"BLOCKED: หา container ของ mock-ai-1 ไม่ได้: {_err(r)}")
    ri = subprocess.run(["docker", "inspect", "-f", "{{range .NetworkSettings.Networks}}{{.IPAddress}} {{end}}", cid],
                        capture_output=True, timeout=30)
    ips = (ri.stdout or b"").decode().split()
    if ri.returncode != 0 or not ips:
        pytest.skip("BLOCKED: docker inspect หา IP ของ mock-ai-1 ไม่ได้")
    return f"{ips[0]}:{port}"


@pytest.mark.tc("TC-FO-1")
def test_fo_1_failover_when_mock_ai_1_stopped_v16(q: Q):
    q.reset()
    addr = _mock1_addr()
    r = compose("stop", "mock-ai-1")
    if r.returncode != 0:
        pytest.skip(f"BLOCKED: docker compose stop mock-ai-1 ไม่สำเร็จ: {_err(r)}")
    try:
        q.page.wait_for_timeout(10_000)  # ตามแผน: รอ 10 วินาทีหลังหยุด
        q.login("staff1")
        rels = bulk_range(1, 20)
        rows, _ = q.ui_accept(q.files(rels), timeout=G5_TIMEOUT)
        st = {r.get("item"): r.get("status") for r in rows}
        q.telemetry(label="admin1 /telemetry หลังหยุด mock-ai-1")
        row1 = q.admin_page().locator(f'[data-testid="upstream-row"][data-upstream="{addr}"]')
        down_ok = True
        try:
            expect(row1).to_have_attribute("data-state", "down", timeout=35_000)
        except AssertionError:
            down_ok = False
        q.snap(q.admin_page(), f"แถว mock-ai-1 ({addr})", highlight=q.admin_page().get_by_test_id("upstream-row"))
        ups = q.upstreams()
        q.verdict("TC-FO-1 · Failover เมื่อหยุด mock-ai-1 (ฉาก V16)", [
            ("(หลัก) 20 แถวได้สถานะสุดท้ายครบ", len(rows) == 20 and all(s in FINAL for s in st.values()), len(rows)),
            ("(หลัก) ไม่มี ERROR", "ERROR" not in st.values(), [n for n, s in st.items() if s == "ERROR"]),
            (f"(รอง) upstream-row {addr} data-state = down", down_ok, ups),
        ], {"ที่อยู่ mock-ai-1": addr})
    finally:
        rs = compose("start", "mock-ai-1")  # teardown ตามแผน: เปิดคืนเสมอแม้ล้ม
        if rs.returncode != 0:
            q.note(f"start mock-ai-1 คืนไม่สำเร็จ: {_err(rs)}")
