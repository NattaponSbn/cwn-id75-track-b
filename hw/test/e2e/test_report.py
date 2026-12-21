"""test_report.py · ShopSnap (โจทย์ข้อ 4 · แทร็ก B) · รายงานรายวัน G9 · สีแดง G10 (< 75.0) · CSV G11 · คุณภาพ · Serving

ครอบ TC ทุกข้อในแผน test/TEST-PLAN.md หัวข้อ 2.8 ที่คอลัมน์ "ไฟล์สคริปต์" = test_report.py (21 ข้อ · 1 ฟังก์ชันต่อ 1 รหัส):
  TC-RPT-1…15 · TC-CSV-1…3 · TC-QUAL-1 · TC-QUAL-2 · TC-SRV-1
  (TC-BUG-1/2 ของหัวข้อ 2.9 คือ "รันทั้ง 4 ไฟล์ด้วย BUG_MODE=1/0" เป็นระดับรอบการรัน ไม่ใช่ฟังก์ชันในไฟล์นี้)
ลำดับฟังก์ชันในไฟล์ = ลำดับการรันตามแผนหัวข้อ 1.8 (ลำดับ 4):
  RPT-1 → RPT-2 … RPT-11 → CSV-1 (ต่อจาก RPT-11) → RPT-12 → RPT-15 → CSV-2 → CSV-3 → QUAL-1 → QUAL-2 → SRV-1
  ลำดับ 4b: TC-RPT-13 · TC-RPT-14 (marker tz_window) อยู่ท้ายไฟล์ · รันในช่วง 00:10–06:50 เวลาไทยเท่านั้น
    pytest test/e2e/test_report.py -m tz_window        (นอกช่วง → pytest.skip → conftest บันทึก BLOCKED พร้อมเวลาที่อ่านได้)
  รอบหลักไม่รวม 4b:  pytest test/e2e/test_report.py -m "not tz_window"
ห้ามรันขนาน (ห้าม pytest-xdist) เพราะใช้ฐานข้อมูลและ Dispatcher ร่วมกัน

วิธีรัน (ตัวอย่าง):  BASE_URL=http://localhost:3430 /tmp/e0venv/bin/python -m pytest test/e2e/test_report.py -v
ค่าตั้งเพิ่มเติมของไฟล์นี้ (ค่าเริ่มตามแผนหัวข้อ 1.3):
  SS_APP_DIR       repo ของระบบ (ค่าเริ่ม /workspace/plans/shopsnap/app) → ai/common/hw.py (QUAL-1) · ai/loadgen/summarize.py (SRV-1)
  SS_COMPOSE_FILE  docker-compose.yml ของระบบ (ค่าเริ่ม <SS_APP_DIR>/docker-compose.yml) · ใช้ psql เฉพาะ RPT-12 · RPT-13
  SS_COMPOSE       คำสั่ง compose (ค่าเริ่ม "docker compose") · ใช้ไม่ได้ → BLOCKED
  SS_TRAIN_DIR     โฟลเดอร์ผลเทรน (ค่าเริ่ม <SS_APP_DIR>/results/train) · ไม่มี → TC-QUAL-2 BLOCKED
  SS_SERVING_RAW   loadgen_raw.jsonl ของระยะ C (ค่าเริ่ม <SS_APP_DIR>/results/serving/loadgen_raw.jsonl) · ไม่มี → TC-SRV-1 ส่วน (ข) BLOCKED

ข้อตกลงในไฟล์นี้
- ผลคาดหวังคัดจากแผนหัวข้อ 2.8 และคำนวณซ้ำด้วย oracle ของ B ใน conftest (ok_rate · is_red เส้น 75.0 · expect_status R1–R4)
  ถ้าค่าในแผนไม่ตรง oracle จะล้มพร้อมข้อความ "แผนผิด" · ไม่อ่านค่าจากโค้ดของเว็บ
- selector ใช้ data-testid ตามโค้ดหน้าเว็บจริง (อ่านแล้ว: web/app/report/page.tsx · web/components/ResultsTable.tsx ·
  web/app/submit/page.tsx · login ผ่าน conftest):
    /report : report-date (input type=date ในฟอร์ม GET name=date + ปุ่ม "ดูรายงาน") · report-row (data-unit · data-ok-rate ·
              data-alert · data-total · data-n-ok · data-n-warn · data-n-alert · data-n-invalid · data-n-error) ·
              report-export-csv (ลิงก์ /api/report/csv?date=… ตอบเป็น attachment)
    /results: result-row[data-item][data-status] · override-open · override-status · override-reason · override-submit · override-error
    /submit : submit-files · submit-urgent · submit-send · submit-error (201 → หน้าไป /results)
- ข้อมูลทุกชุดส่งผ่านหน้า /submit จริง (SUBMIT-UI ชุดละ ≤ 30 · ชุดใหญ่ส่งหลายครั้งไม่รอระหว่างชุดเพราะรวม ≤ 200)
  · แก้ผลผ่านกล่องแก้ผลบน /results · อ่านรายงานจากหน้า /report · CSV จากปุ่ม report-export-csv (download จริง)
- API ทดสอบใช้เฉพาะ RESET / PAUSE / RESUME · WAIT-FINAL poll GET /api/results ด้วย cookie reviewer1 ทุก 1 วินาที
  (60 วินาทีต่อ 30 รายการ · ชุดที่มี ERROR (poison ลองซ้ำ 3 ครั้ง) ใช้ 180 วินาทีตามแผนหัวข้อ 1.2)
- ข้อ "ต่อจาก" ใช้ข้อมูลที่ข้อก่อนหน้าสร้างไว้ (_STATE["data"]) · ถ้ารันแยกหรือข้อก่อนหน้าไม่ได้สร้าง จะ RESET แล้วสร้างใหม่เองและจดใน note
- ท้ายทุกข้อแสดง "การ์ดหลักฐาน" (ค่าคาดหวัง/ค่าที่อ่านได้) แล้ว assert รวมทุกเงื่อนไขครั้งเดียว
"""
from __future__ import annotations

import csv
import io
import json
import math
import os
import re
import shutil
import subprocess
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction
from pathlib import Path
from typing import Any, Callable, Iterable
from zoneinfo import ZoneInfo

import pytest
from playwright.sync_api import expect

from conftest import expect_status_for, is_red, ok_rate, wait_until

# ---------------------------------------------------------------- ค่าตั้งของไฟล์นี้
APP_DIR = Path(os.environ.get("SS_APP_DIR") or "/workspace/plans/shopsnap/app")
COMPOSE_FILE = os.environ.get("SS_COMPOSE_FILE") or str(APP_DIR / "docker-compose.yml")
COMPOSE_BASE = (os.environ.get("SS_COMPOSE") or "docker compose").split()
TRAIN_DIR = Path(os.environ.get("SS_TRAIN_DIR") or APP_DIR / "results" / "train")
SERVING_RAW = Path(os.environ.get("SS_SERVING_RAW") or APP_DIR / "results" / "serving" / "loadgen_raw.jsonl")
DB_USER = DB_NAME = "shopsnap"           # psql -U shopsnap -d shopsnap (แผน 1.4 DB(SQL))

BKK = ZoneInfo("Asia/Bangkok")
SEED = 3656741202                       # แผน TC-QUAL-2 (สูตร SEED จาก nonce ของแทร็ก B)
CSV_HEADER = "date,unit,total,ok,warn,alert,invalid,error,ok_rate"   # แผน TC-CSV-1 · BR-G11
REASON = "1234567890"                   # แผน 1.5 เหตุผลแก้ผล 10 ตัว (G8 ผ่าน)
assert len(REASON.strip()) == 10

ACTIVE = {"QUEUED", "PROCESSING"}
ROW = '[data-testid="result-row"]'
REPORT_ROW = '[data-testid="report-row"]'
ATTRS = ["data-unit", "data-ok-rate", "data-alert", "data-total", "data-n-ok", "data-n-warn",
         "data-n-alert", "data-n-invalid", "data-n-error"]
CSV_ATTR = {"unit": "data-unit", "total": "data-total", "ok": "data-n-ok", "warn": "data-n-warn",
            "alert": "data-n-alert", "invalid": "data-n-invalid", "error": "data-n-error",
            "ok_rate": "data-ok-rate"}

# องค์ประกอบรายงาน (แผน 1.5): สถานะ → ชื่อไฟล์ตามแบบ TEST-DATA (s49/ = ภาพ 49 × 80 → R4 INVALID · poison → G5 ERROR)
KIND = {
    "OK": "kA_f90_d100_{t}.jpg",           # R1 conf 90 ≥ 80 · R2 L 100 · หมวด A
    "WARN": "kA_f79_d100_{t}.jpg",         # R1 conf 79 (50–79)
    "ALERT": "kA_f40_d100_{t}.jpg",        # R1 conf 40 < 50
    "INVALID": "s49/kA_f90_d100_{t}.jpg",  # R4 ด้านสั้น 49 < 50 พิกเซล (ภาพจริง 49 × 80)
    "ERROR": "kA_f90_d100_poison_{t}.jpg",  # mock ตอบ 500 ทุกครั้ง → ลองครบ 3 ครั้ง → ERROR
}
ORDER = ("OK", "WARN", "ALERT", "INVALID", "ERROR")

# สถานะข้อมูลในฐานข้อมูลที่ข้อถัดไปพึ่ง ("ต่อจาก")
_STATE: dict[str, Any] = {"data": None}


# ---------------------------------------------------------------- oracle และตัวช่วยข้อมูล
def oracle_status(rel: str) -> str:
    """สถานะคาดหวังของไฟล์ตามกติกา B: poison → ERROR (G5) · อื่น ๆ ตาม R1–R4/G7 ของ conftest"""
    return "ERROR" if "poison" in Path(rel).name else expect_status_for(rel)


def comp(tag: str, ok: int = 0, warn: int = 0, alert: int = 0, invalid: int = 0, error: int = 0) -> list[str]:
    """ชื่อไฟล์ (relative ตาม TEST-DATA) ตามองค์ประกอบรายงาน · comp('r3', ok=3, warn=1)
    → ['kA_f90_d100_r3o001.jpg', …, 'kA_f79_d100_r3w001.jpg'] · ตรวจซ้ำด้วย oracle ว่าได้สถานะตามที่ขอจริง"""
    want = {"OK": ok, "WARN": warn, "ALERT": alert, "INVALID": invalid, "ERROR": error}
    out: list[str] = []
    for st in ORDER:
        out += [KIND[st].format(t=f"{tag}{st[0].lower()}{i:03d}") for i in range(1, want[st] + 1)]
    got = Counter(oracle_status(x) for x in out)
    assert {k: got.get(k, 0) for k in ORDER} == want, f"สร้างข้อมูลผิด: oracle ได้ {dict(got)} คาด {want}"
    names = [Path(x).name for x in out]
    assert len(set(names)) == len(names), "ชื่อไฟล์ในชุดซ้ำกัน"
    return out


def base(rel: str) -> str:
    """ชื่อไฟล์ที่อัปโหลดจริง (= data-item ของ result-row)"""
    return Path(rel).name


def plan_rate(ok: int, warn: int, alert: int, rate: str, alert_attr: str) -> tuple[str, str]:
    """คืน (data-ok-rate, data-alert) คาดหวัง · ตรวจว่าค่าที่แผนเขียนตรงกับ oracle G9/G10 ของ B (เส้น 75.0)"""
    r = ok_rate(ok, warn, alert)
    got = ("NA" if r is None else f"{r:.1f}", "red" if is_red(r) else "none")
    assert got == (rate, alert_attr), (f"แผนผิด: แผนเขียน ({rate}, {alert_attr}) แต่ oracle G9/G10 ของ B ได้ {got}"
                                       f" สำหรับ OK {ok} · WARN {warn} · ALERT {alert}")
    return got


def bkk_today() -> str:
    return datetime.now(BKK).date().isoformat()


def thai_date_of(ts_utc: str) -> str:
    """วันที่ไทยของเวลา UTC คำนวณด้วย zoneinfo ในสคริปต์ (แผน 1.5 ขอบวันที่ · ไม่ใช้ค่าจากเว็บ)"""
    return datetime.fromisoformat(ts_utc.replace("Z", "+00:00")).astimezone(BKK).date().isoformat()


def csv_lines(body: bytes) -> list[str]:
    """แยกบรรทัด CSV (ตัด \\r ท้ายบรรทัด · ไม่ตัด BOM เพื่อให้ตรวจหัวคอลัมน์ "ตรงตัว" ได้จริง)"""
    return [ln.rstrip("\r") for ln in body.decode("utf-8", "replace").split("\n") if ln.strip()]


def csv_row(d: str, unit: str, total: int, ok: int, warn: int, alert: int, invalid: int, error: int, rate: str) -> str:
    return ",".join(map(str, [d, unit, total, ok, warn, alert, invalid, error, rate]))


def in_tz_window(now: datetime | None = None) -> bool:
    """แผนหัวข้อ 5 ข้อ 1: 00:10–06:50 เวลาไทย (= 17:10–23:50Z ของวันก่อนหน้า) วันที่ไทย ≠ วันที่ UTC"""
    now = now or datetime.now(BKK)
    m = now.hour * 60 + now.minute
    return 10 <= m <= 6 * 60 + 50


def require_tz_window() -> None:
    now = datetime.now(BKK)
    if not in_tz_window(now):
        pytest.skip(f"BLOCKED: TC ผูกกับเวลา ต้องรันช่วง 00:10–06:50 เวลาไทย · เวลาที่อ่านได้ "
                    f"{now.isoformat(timespec='seconds')} ({datetime.now(timezone.utc).isoformat(timespec='seconds')})")


# ---------------------------------------------------------------- docker compose · psql (เฉพาะ RPT-12 · RPT-13)
def compose(*args: str, timeout: float = 120) -> subprocess.CompletedProcess:
    if not shutil.which(COMPOSE_BASE[0]):
        pytest.skip(f"BLOCKED: ไม่มีคำสั่ง {COMPOSE_BASE[0]} บนเครื่องที่รันเทสต์ (ใช้สั่ง DB)")
    if not Path(COMPOSE_FILE).is_file():
        pytest.skip(f"BLOCKED: ไม่พบ {COMPOSE_FILE} (ตั้ง SS_COMPOSE_FILE)")
    cmd = [*COMPOSE_BASE, "-f", COMPOSE_FILE, *args]
    try:
        return subprocess.run(cmd, cwd=str(Path(COMPOSE_FILE).parent), capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        pytest.skip(f"BLOCKED: {' '.join(cmd[:6])} … เกิน {timeout} วินาที")


_TAG_LINE = re.compile(r"^(UPDATE|INSERT|DELETE|SELECT) \d+$")


def db(sql: str) -> list[list[str]]:
    """DB(SQL) ตามแผน 1.4: docker compose exec -T db psql -U shopsnap -d shopsnap -tAc <SQL> → แถว (คั่นด้วย |)"""
    r = compose("exec", "-T", "db", "psql", "-U", DB_USER, "-d", DB_NAME, "-v", "ON_ERROR_STOP=1", "-qtAc", sql)
    if r.returncode != 0:
        err = ((r.stderr or b"") + (r.stdout or b"")).decode("utf-8", "replace").strip()[-300:]
        pytest.skip(f"BLOCKED: เรียก psql ใน service db ไม่ได้: {err}")
    lines = (r.stdout or b"").decode("utf-8", "replace").splitlines()
    return [ln.split("|") for ln in lines if ln.strip() and not _TAG_LINE.match(ln.strip())]


def sql_str(s: str) -> str:
    return "'" + s.replace("'", "''") + "'"


# ---------------------------------------------------------------- โค้ด Python ของระบบ (QUAL-1 · SRV-1) แบบ python -I
def run_isolated(module: Path, body: str, payload: Any, timeout: float = 120) -> Any:
    """โหลด module จากไฟล์ใน process ใหม่ `python -I` (ไม่เอา cwd/โฟลเดอร์สคริปต์เข้า sys.path) · body อ่าน `data`
    ใช้ `mod` แล้ว print JSON 1 บรรทัดสุดท้าย"""
    if not module.is_file():
        pytest.skip(f"BLOCKED: ไม่พบ {module} (ตั้ง SS_APP_DIR)")
    prog = ("import importlib.util, json, sys\n"
            "spec = importlib.util.spec_from_file_location('ss_under_test', sys.argv[1])\n"
            "mod = importlib.util.module_from_spec(spec)\n"
            "sys.modules['ss_under_test'] = mod\n"
            "spec.loader.exec_module(mod)\n"
            "data = json.loads(sys.stdin.read())\n" + body)
    p = subprocess.run([sys.executable, "-I", "-c", prog, str(module)], input=json.dumps(payload),
                       capture_output=True, text=True, timeout=timeout)
    assert p.returncode == 0, f"python -I {module.name} ล้ม (exit {p.returncode}): {p.stderr.strip()[-600:]}"
    last = [ln for ln in p.stdout.splitlines() if ln.strip()][-1:]
    assert last, f"python -I {module.name} ไม่พิมพ์ผล · stderr: {p.stderr.strip()[-300:]}"
    return json.loads(last[0])


# ---------------------------------------------------------------- ตัวช่วยหลักของไฟล์
class R:
    def __init__(self, api, page, new_page, goto, login, snap, make_image, evidence_card, note, base_url):
        self.api, self.page, self.new_page, self.goto, self.login = api, page, new_page, goto, login
        self.snap, self.make_image, self.evidence_card, self.note = snap, make_image, evidence_card, note
        self.base_url = base_url
        self._staff_pages: dict[str, Any] = {}
        self._rev_ready = False
        self.observations: list[str] = []

    def observe(self, text: str) -> None:
        """ข้อสังเกตที่ไม่ใช่เกณฑ์ผ่านของ TC นี้ (แสดงในการ์ดหลักฐาน + note ใน results.jsonl)"""
        self.observations.append(text)
        self.note(text)

    # --- RESET (API ทดสอบ)
    def reset(self) -> None:
        self.api.reset()
        _STATE["data"] = None

    # --- WAIT-FINAL (reviewer1 เห็นทุกหน่วย)
    def rows(self) -> list[dict]:
        r = self.api.results("reviewer1")
        assert r.status == 200, f"GET /api/results (reviewer1) ได้ {r.status}: {r.text[:200]}"
        body = r.json()
        return body["rows"] if isinstance(body, dict) else body

    def wait_final(self, total: int, has_error: bool = False) -> list[dict]:
        """รอจนมีอย่างน้อย total แถวและไม่มีแถว QUEUED/PROCESSING"""
        timeout = 60.0 * max(1, math.ceil(total / 30))
        if has_error:
            timeout = max(timeout, 180.0)

        def done():
            rows = self.rows()
            return rows if len(rows) >= total and not any(x["status"] in ACTIVE for x in rows) else None
        return wait_until(done, timeout=timeout, interval=1.0, message=f"WAIT-FINAL {total} แถว")

    # --- SUBMIT-UI (staff ล็อกอินผ่าน /login บนหน้าแยก cookie)
    def staff_page(self, user: str):
        if user not in self._staff_pages:
            p = self.new_page()
            self.login(user, page=p)
            self._staff_pages[user] = p
        return self._staff_pages[user]

    def submit_ui(self, user: str, rels: list[str]) -> None:
        assert 1 <= len(rels) <= 30, "SUBMIT-UI ใช้กับชุดเดียว ≤ 30 รูป (G1)"
        p = self.staff_page(user)
        self.goto("/submit", page=p, label=f"{user} เปิด /submit")
        inp = p.get_by_test_id("submit-files")
        inp.set_input_files([str(self.make_image(x)) for x in rels])
        box = p.get_by_test_id("submit-urgent")
        box.set_checked(False)
        expect(box).not_to_be_checked()
        self.snap(p, f"{user} เลือก {len(rels)} ไฟล์ (ชุดปกติ)", highlight=inp)
        with p.expect_response(lambda r: "/api/submit" in r.url and r.request.method == "POST",
                               timeout=120_000) as info:
            p.get_by_test_id("submit-send").click()
        status = info.value.status
        if status != 201:
            err = p.get_by_test_id("submit-error")
            try:
                expect(err).to_be_visible(timeout=5000)
                msg = err.inner_text()
            except AssertionError:
                msg = "(submit-error ไม่แสดง)"
            self.snap(p, f"{user} ส่งไม่สำเร็จ HTTP {status}", highlight=err)
            raise AssertionError(f"SUBMIT-UI {user} {len(rels)} รูป ได้ HTTP {status} ไม่ใช่ 201 · submit-error: {msg}")
        p.wait_for_url(re.compile(r"/results"), timeout=15_000)
        self.snap(p, f"{user} ส่ง {len(rels)} รูป ได้ 201 → /results")

    def seed(self, user: str, rels: list[str], already: int = 0) -> list[dict]:
        """ส่งตามองค์ประกอบผ่านหน้า /submit ชุดละ ≤ 30 (ไม่รอระหว่างชุด · รวม ≤ 200 จึงไม่ชน G6) แล้ว WAIT-FINAL
        already = จำนวนแถวที่มีอยู่ก่อนส่ง · สถานะรายแถวที่ไม่ตรง oracle จดเป็นข้อสังเกต (การตัดสินกติกาเป็นหน้าที่ test_rules.py)"""
        assert already + len(rels) <= 200, "ชุดข้อมูลรวมเกิน 200 รายการค้าง (G6)"
        for i in range(0, len(rels), 30):
            self.submit_ui(user, rels[i:i + 30])
        if len(rels) > 30:
            self.note(f"{user} ส่ง {len(rels)} รูปผ่านหน้า /submit ชุดละ ≤ 30 ({math.ceil(len(rels) / 30)} ชุด)")
        rows = self.wait_final(already + len(rels), has_error=any("poison" in x for x in rels))
        by_item = {x["filename"]: x["status"] for x in rows}
        bad = {base(x): (by_item.get(base(x)), oracle_status(x)) for x in rels if by_item.get(base(x)) != oracle_status(x)}
        if bad:
            self.observe(f"สถานะรายแถวไม่ตรง oracle R1–R4/G5 {len(bad)} แถว (ได้, คาด): "
                         + json.dumps(dict(list(bad.items())[:6]), ensure_ascii=False))
        return rows

    # --- reviewer1 (หน้า page หลักของเทสต์)
    def reviewer(self):
        if not self._rev_ready:
            self.login("reviewer1", page=self.page)
            self._rev_ready = True
        return self.page

    # --- REPORT(วันที่)
    def open_report(self, d: str | None = None, label: str = "", highlight_unit: str | None = "U1") -> dict[str, Any]:
        """REPORT(วันที่) ตามแผน 1.4: reviewer1 เปิด /report (วันนี้) หรือกรอก report-date แล้วกด "ดูรายงาน"
        → คืน {unit: {data-*: ค่า}} + '__rows__' (ทุก report-row ตามลำดับบนหน้า)"""
        p = self.reviewer()
        self.goto("/report", page=p, label=label or "reviewer1 เปิด /report")
        if d is not None:
            self.pick_date(d)
        return self.read_report(label or f"report-row ({d or 'วันนี้'})", highlight_unit)

    def pick_date(self, d: str) -> None:
        """กรอก report-date แล้วกดปุ่ม "ดูรายงาน" (ฟอร์ม GET → /report?date=d)
        ต้องกรอกติดและส่งฟอร์มแล้ว URL มี date=d จริง ไม่เช่นนั้นล้ม (ไม่ fallback ไปเปิด URL ตรง เพราะจะซ่อนข้อบกพร่องของช่องวันที่)"""
        p = self.page
        inp = p.get_by_test_id("report-date")
        expect(inp).to_be_visible()
        inp.fill(d)
        filled = inp.input_value()
        self.snap(p, f"กรอก report-date = {d}", highlight=inp)
        assert filled == d, f"report-date: กรอก {d} แล้วค่าในช่องเป็น {filled!r} (ช่องวันที่เปลี่ยนค่าไม่ได้)"
        p.get_by_role("button", name="ดูรายงาน").click()
        p.wait_for_url(re.compile(rf"[?&]date={re.escape(d)}(&|$)"), timeout=15_000)
        expect(p.get_by_test_id("report-date")).to_have_value(d)

    def read_report(self, label: str = "", highlight_unit: str | None = "U1") -> dict[str, Any]:
        p = self.page
        rows = p.locator(REPORT_ROW)
        expect(rows.first).to_be_visible()
        data = rows.evaluate_all(
            "(els, names) => els.map(e => Object.fromEntries(names.map(n => [n, e.getAttribute(n)])))", ATTRS)
        hl = p.locator(f'{REPORT_ROW}[data-unit="{highlight_unit}"]') if highlight_unit else rows
        self.snap(p, label or "อ่าน report-row", highlight=hl)
        out: dict[str, Any] = {"__rows__": data}
        for row in data:
            out.setdefault(str(row.get("data-unit")), row)
        return out

    def report_date_value(self) -> str:
        return self.page.get_by_test_id("report-date").input_value()

    # --- OVERRIDE-UI(ไฟล์, สถานะ, เหตุผล) บน /results
    def override(self, filename: str, from_status: str, to_status: str, reason: str = REASON) -> int:
        p = self.reviewer()
        self.goto("/results", page=p, label="reviewer1 เปิด /results เพื่อแก้ผล")
        row = p.locator(f'{ROW}[data-item="{filename}"]')
        expect(row).to_have_count(1)
        expect(row).to_have_attribute("data-status", from_status)
        row.get_by_test_id("override-open").click()
        sel = p.get_by_test_id("override-status")
        expect(sel).to_be_visible()
        sel.select_option(to_status)
        p.get_by_test_id("override-reason").fill(reason)
        self.snap(p, f"แก้ {filename}: {from_status} → {to_status} · เหตุผล {len(reason.strip())} ตัว", highlight=sel)
        with p.expect_response(lambda r: "/api/override" in r.url and r.request.method == "POST") as info:
            p.get_by_test_id("override-submit").click()
        status = info.value.status
        if not 200 <= status < 300:
            err = p.get_by_test_id("override-error")
            msg = err.inner_text() if err.count() else ""
            self.snap(p, f"แก้ผลไม่สำเร็จ HTTP {status}", highlight=err)
            raise AssertionError(f"OVERRIDE-UI {filename} → {to_status} ได้ HTTP {status} · override-error: {msg}")
        expect(p.get_by_test_id("override-submit")).to_be_hidden()
        expect(row).to_have_attribute("data-status", to_status)
        self.snap(p, f"{filename} data-status = {to_status}", highlight=row)
        return status

    # --- CSV จากปุ่ม report-export-csv (download จริง)
    def csv_download(self) -> tuple[bytes, str, str]:
        """กด report-export-csv บนหน้า /report ที่เปิดอยู่ → (ไบต์ของไฟล์, ชื่อไฟล์, href ของปุ่ม)"""
        p = self.page
        btn = p.get_by_test_id("report-export-csv")
        expect(btn).to_be_visible()
        href = btn.get_attribute("href") or ""
        self.snap(p, "กด report-export-csv", highlight=btn)
        with p.expect_download() as info:
            btn.click()
        dl = info.value
        return Path(dl.path()).read_bytes(), dl.suggested_filename, href

    # --- การ์ดหลักฐาน + assert
    def verdict(self, title: str, checks: list[tuple[str, bool, Any]], extra: dict | None = None) -> None:
        data: list[tuple[str, Any]] = [(f"{'✔' if ok else '✘'} {label}",
                                        detail if isinstance(detail, str)
                                        else json.dumps(detail, ensure_ascii=False, default=str))
                                       for label, ok, detail in checks]
        data += list((extra or {}).items())
        if self.observations:
            data.append(("ข้อสังเกต (ไม่ใช่เกณฑ์ผ่าน)", " ⏎ ".join(self.observations)))
        ok_all = all(ok for _, ok, _ in checks)
        self.evidence_card(self.page, title, data, "PASS" if ok_all else "FAIL")
        failed = [f"{label} (ได้ {detail!r})" for label, ok, detail in checks if not ok]
        assert not failed, " · ".join(failed)


def expect_row(rep: dict[str, Any], unit: str, prefix: str = "", **exp: Any) -> list[tuple[str, bool, Any]]:
    """เทียบ data-* ของ report-row[data-unit=unit] · คีย์: ok_rate · alert · total · n_ok · n_warn · n_alert · n_invalid · n_error"""
    row = rep.get(unit)
    tag = f"{prefix}{unit}"
    if row is None:
        return [(f"{tag}: มี report-row[data-unit=\"{unit}\"]", False,
                 [x.get("data-unit") for x in rep.get("__rows__", [])])]
    checks = []
    for k, v in exp.items():
        attr = "data-" + k.replace("_", "-")
        got = row.get(attr)
        checks.append((f"{tag} {attr} = \"{v}\"", got == str(v), got))
    return checks


def one_row_per_unit(rep: dict[str, Any], prefix: str = "") -> tuple[str, bool, Any]:
    units = [x.get("data-unit") for x in rep.get("__rows__", [])]
    c = Counter(units)
    return (f"{prefix}report-row 1 แถวต่อหน่วย (U1 · U2)", c.get("U1") == 1 and c.get("U2") == 1
            and all(n == 1 for n in c.values()), units)


def csv_vs_report(lines: list[str], rep: dict[str, Any], d: str, prefix: str = "") -> list[tuple[str, bool, Any]]:
    """แถวข้อมูลของ CSV ตรงกับ report-row ของหน่วยเดียวกันทุกคอลัมน์ · คอลัมน์ date = d · จำนวนแถวเท่ากับ report-row"""
    checks: list[tuple[str, bool, Any]] = []
    recs = list(csv.DictReader(io.StringIO("\n".join(lines)))) if lines else []
    n_rep = len(rep.get("__rows__", []))
    checks.append((f"{prefix}CSV แถวข้อมูล {n_rep} แถว = จำนวน report-row", len(recs) == n_rep, len(recs)))
    units = [x.get("unit") for x in recs]
    checks.append((f"{prefix}CSV 1 แถวต่อหน่วย", len(units) == len(set(units)), units))
    dates = sorted({x.get("date") for x in recs})
    checks.append((f"{prefix}CSV คอลัมน์ date = {d} ทุกแถว", dates == [d], dates))
    for rec in recs:
        unit = rec.get("unit", "")
        row = rep.get(unit)
        if row is None:
            checks.append((f"{prefix}CSV แถว {unit} มี report-row หน่วยเดียวกัน", False, rec))
            continue
        diff = {c: (rec.get(c), row.get(a)) for c, a in CSV_ATTR.items() if rec.get(c) != row.get(a)}
        checks.append((f"{prefix}CSV {unit} ทุกคอลัมน์ = report-row", not diff, diff or "ตรงทุกคอลัมน์"))
    return checks


@pytest.fixture
def r(api, page, new_page, goto, login, snap, make_image, evidence_card, note, base_url) -> R:
    return R(api, page, new_page, goto, login, snap, make_image, evidence_card, note, base_url)


@pytest.fixture(autouse=True)
def _avoid_midnight(request: pytest.FixtureRequest):
    """แผน 1.3 / ความเสี่ยงข้อ 1: กลุ่มรายงานห้ามเริ่มช่วง 23:55–00:05 เวลาไทย → BLOCKED พร้อมเวลา (ไม่ sleep รอ)
    ไม่ใช้กับ TC-QUAL · TC-SRV และ tz_window"""
    name = request.node.name
    if name.startswith(("test_qual", "test_srv")) or request.node.get_closest_marker("tz_window"):
        yield
        return
    now = datetime.now(BKK)
    m = now.hour * 60 + now.minute
    if m >= 23 * 60 + 55 or m < 5:
        pytest.skip(f"BLOCKED: กลุ่มรายงานห้ามเริ่มช่วง 23:55–00:05 เวลาไทย · เวลาที่อ่านได้ {now.isoformat(timespec='seconds')}")
    yield


# ---------------------------------------------------------------- ชุดข้อมูล (แผนหัวข้อ 2.8 คอลัมน์ "ข้อมูล")
RPT2 = comp("r2", invalid=3, error=2)
RPT3 = comp("r3", ok=3, warn=1)
RPT4 = comp("r4", ok=3, warn=1, invalid=5, error=2)
RPT5 = comp("r5", ok=125, warn=30, alert=12)      # ตัวหาร 167 · ส่ง 30 × 5 + 17
RPT6 = comp("r6", ok=127, warn=30, alert=12)      # ตัวหาร 169 · ส่ง 30 × 5 + 19
RPT7 = comp("r7", ok=1, warn=15)
RPT8 = comp("r8", ok=3, warn=1, alert=1)
RPT11_U1 = comp("u1", ok=4)
RPT11_U2 = comp("u2", ok=2, warn=2)
RPT15 = comp("rf", ok=3)
assert (len(RPT5), len(RPT6)) == (167, 169)


def build(r: R, key: str, *sets: tuple[str, list[str]]) -> None:
    """RESET → ส่งแต่ละชุด (ผู้ใช้, ไฟล์) ผ่าน /submit → WAIT-FINAL · จำว่าในฐานเป็นข้อมูลชุด key"""
    r.reset()
    total = 0
    for user, rels in sets:
        r.seed(user, rels, already=total)
        total += len(rels)
    _STATE["data"] = key


def build_rpt3(r: R) -> None:
    build(r, "RPT-3", ("staff1", RPT3))


def build_rpt4(r: R) -> None:
    build(r, "RPT-4", ("staff1", RPT4))


def build_rpt11(r: R) -> None:
    build(r, "RPT-11", ("staff1", RPT11_U1), ("staff2", RPT11_U2))


def need(r: R, key: str, builder: Callable[[R], None]) -> None:
    """ข้อ "ต่อจาก"/"ข้อมูลเดียวกับ": ถ้าฐานไม่ใช่ชุด key → RESET และสร้างใหม่เองแล้วจดใน note"""
    if _STATE.get("data") != key:
        r.note(f"ไม่มีข้อมูลชุด {key} จากข้อก่อนหน้า (สถานะ {_STATE.get('data')!r}) → RESET และสร้างใหม่")
        builder(r)


# ====================================================================== TC-RPT-1
@pytest.mark.tc("TC-RPT-1")
def test_rpt_1_no_items_denominator_zero(r: R):
    rate, alert = plan_rate(0, 0, 0, "NA", "none")
    r.reset()
    rep = r.open_report(label="REPORT(วันนี้) หลัง RESET")
    checks = expect_row(rep, "U1", total=0, ok_rate=rate, alert=alert)
    r.verdict("TC-RPT-1 · ไม่มีรายการ ตัวหาร 0 → NA ไม่แดง", checks, {"U1": rep.get("U1"), "วันนี้ (ไทย)": bkk_today()})


# ====================================================================== TC-RPT-2
@pytest.mark.tc("TC-RPT-2")
def test_rpt_2_only_invalid_and_error(r: R):
    rate, alert = plan_rate(0, 0, 0, "NA", "none")
    build(r, "RPT-2", ("staff1", RPT2))
    rep = r.open_report(label="REPORT(วันนี้) INVALID 3 · ERROR 2")
    checks = expect_row(rep, "U1", total=5, n_invalid=3, n_error=2, ok_rate=rate, alert=alert)
    r.verdict("TC-RPT-2 · มีแต่ INVALID และ ERROR → NA", checks, {"ข้อมูล": [base(x) for x in RPT2], "U1": rep.get("U1")})


# ====================================================================== TC-RPT-3
@pytest.mark.tc("TC-RPT-3")
def test_rpt_3_rate_75_0_equal_line_not_red(r: R):
    rate, alert = plan_rate(3, 1, 0, "75.0", "none")
    build_rpt3(r)
    rep = r.open_report(label="REPORT(วันนี้) OK 3 · WARN 1")
    checks = expect_row(rep, "U1", ok_rate=rate, alert=alert, total=4)
    r.verdict("TC-RPT-3 · 3 ÷ 4 = 75.0 เท่ากับเส้น → ไม่แดง", checks, {"ข้อมูล": [base(x) for x in RPT3], "U1": rep.get("U1")})


# ====================================================================== TC-RPT-4
@pytest.mark.tc("TC-RPT-4")
def test_rpt_4_invalid_error_out_of_rate(r: R):
    rate, alert = plan_rate(3, 1, 0, "75.0", "none")
    build_rpt4(r)
    rep = r.open_report(label="REPORT(วันนี้) OK 3 · WARN 1 · INVALID 5 · ERROR 2")
    checks = expect_row(rep, "U1", total=11, n_ok=3, n_warn=1, n_invalid=5, n_error=2, ok_rate=rate, alert=alert)
    r.verdict("TC-RPT-4 · INVALID/ERROR ไม่เข้าตัวตั้งและตัวหาร (แต่นับใน total)", checks, {"U1": rep.get("U1")})


# ====================================================================== TC-RPT-5 · RPT-6 (ชุดใหญ่)
@pytest.mark.tc("TC-RPT-5")
@pytest.mark.slow
def test_rpt_5_rate_74_9_red(r: R):
    rate, alert = plan_rate(125, 30, 12, "74.9", "red")
    build(r, "RPT-5", ("staff1", RPT5))
    rep = r.open_report(label="REPORT(วันนี้) 125 ÷ 167")
    checks = expect_row(rep, "U1", ok_rate=rate, alert=alert, total=167, n_ok=125, n_warn=30, n_alert=12)
    r.verdict("TC-RPT-5 · 125 ÷ 167 = 74.850…% → 74.9 ต่ำกว่าเส้น → แดง", checks,
              {"ข้อมูล": "OK 125 · WARN 30 · ALERT 12 (ส่ง 30·30·30·30·30·17)", "U1": rep.get("U1")})


@pytest.mark.tc("TC-RPT-6")
@pytest.mark.slow
def test_rpt_6_rate_75_1_not_red(r: R):
    rate, alert = plan_rate(127, 30, 12, "75.1", "none")
    build(r, "RPT-6", ("staff1", RPT6))
    rep = r.open_report(label="REPORT(วันนี้) 127 ÷ 169")
    checks = expect_row(rep, "U1", ok_rate=rate, alert=alert, total=169, n_ok=127, n_warn=30, n_alert=12)
    r.verdict("TC-RPT-6 · 127 ÷ 169 = 75.147…% → 75.1 สูงกว่าเส้น → ไม่แดง", checks,
              {"ข้อมูล": "OK 127 · WARN 30 · ALERT 12 (ส่ง 30·30·30·30·30·19)", "U1": rep.get("U1")})


# ====================================================================== TC-RPT-7
@pytest.mark.tc("TC-RPT-7")
def test_rpt_7_round_half_up_6_25(r: R):
    rate, alert = plan_rate(1, 15, 0, "6.3", "red")
    build(r, "RPT-7", ("staff1", RPT7))
    rep = r.open_report(label="REPORT(วันนี้) 1 ÷ 16")
    checks = expect_row(rep, "U1", ok_rate=rate, alert=alert, total=16)
    r.verdict("TC-RPT-7 · ปัดครึ่งขึ้น 6.25 → 6.3 (ไม่ใช่ 6.2)", checks, {"U1": rep.get("U1")})


# ====================================================================== TC-RPT-8
@pytest.mark.tc("TC-RPT-8")
def test_rpt_8_alert_in_denominator(r: R):
    rate, alert = plan_rate(3, 1, 1, "60.0", "red")
    build(r, "RPT-8", ("staff1", RPT8))
    rep = r.open_report(label="REPORT(วันนี้) OK 3 · WARN 1 · ALERT 1")
    checks = expect_row(rep, "U1", ok_rate=rate, alert=alert, n_alert=1, total=5)
    r.verdict("TC-RPT-8 · ALERT นับในตัวหาร 3 ÷ 5 = 60.0 → แดง (เส้น B = 75.0)", checks, {"U1": rep.get("U1")})


# ====================================================================== TC-RPT-9 · RPT-10 (ข้อมูลเดียวกับ RPT-3 · RESET ใหม่)
@pytest.mark.tc("TC-RPT-9")
def test_rpt_9_rate_uses_overridden_status(r: R):
    rate, alert = plan_rate(4, 0, 0, "100.0", "none")
    build_rpt3(r)
    warn_file = base(comp("r3", ok=3, warn=1)[3])
    assert oracle_status(RPT3[3]) == "WARN"
    _STATE["data"] = "RPT-3+แก้ผล"
    r.override(warn_file, "WARN", "OK")
    rep = r.open_report(label="REPORT(วันนี้) หลังแก้ WARN → OK")
    checks = expect_row(rep, "U1", ok_rate=rate, alert=alert, n_ok=4, n_warn=0)
    r.verdict("TC-RPT-9 · ใช้สถานะหลังแก้ (WARN → OK) → 100.0", checks,
              {"แถวที่แก้": warn_file, "เหตุผล": REASON, "U1": rep.get("U1")})


@pytest.mark.tc("TC-RPT-10")
def test_rpt_10_override_ok_to_invalid_leaves_denominator(r: R):
    rate, alert = plan_rate(2, 1, 0, "66.7", "red")
    build_rpt3(r)
    ok_file = base(RPT3[0])
    assert oracle_status(RPT3[0]) == "OK"
    _STATE["data"] = "RPT-3+แก้ผล"
    r.override(ok_file, "OK", "INVALID")
    rep = r.open_report(label="REPORT(วันนี้) หลังแก้ OK → INVALID")
    checks = expect_row(rep, "U1", ok_rate=rate, alert=alert, n_invalid=1, total=4)
    r.verdict("TC-RPT-10 · แก้ OK → INVALID แล้วออกจากตัวหาร 2 ÷ 3 = 66.7 → แดง", checks,
              {"แถวที่แก้": ok_file, "U1": rep.get("U1")})


# ====================================================================== TC-RPT-11
@pytest.mark.tc("TC-RPT-11")
def test_rpt_11_one_row_per_unit(r: R):
    r1, a1 = plan_rate(4, 0, 0, "100.0", "none")
    r2, a2 = plan_rate(2, 2, 0, "50.0", "red")
    build_rpt11(r)
    rep = r.open_report(label="REPORT(วันนี้) U1 · U2", highlight_unit=None)
    checks = [one_row_per_unit(rep)]
    checks += expect_row(rep, "U1", ok_rate=r1, alert=a1, total=4)
    checks += expect_row(rep, "U2", ok_rate=r2, alert=a2, total=4)
    r.verdict("TC-RPT-11 · 1 แถวต่อหน่วย แยก U1 · U2", checks, {"U1": rep.get("U1"), "U2": rep.get("U2")})


# ====================================================================== TC-CSV-1 (ต่อจาก RPT-11)
@pytest.mark.tc("TC-CSV-1")
def test_csv_1_header_and_rows_match_report(r: R):
    need(r, "RPT-11", build_rpt11)
    rep = r.open_report(label="REPORT(วันนี้) ก่อนส่งออก CSV", highlight_unit=None)
    today = bkk_today()
    body, fname, href = r.csv_download()
    lines = csv_lines(body)
    exp_u1 = csv_row(today, "U1", 4, 4, 0, 0, 0, 0, plan_rate(4, 0, 0, "100.0", "none")[0])
    exp_u2 = csv_row(today, "U2", 4, 2, 2, 0, 0, 0, plan_rate(2, 2, 0, "50.0", "red")[0])
    data_lines = lines[1:]
    checks = [("บรรทัดแรก = หัวคอลัมน์ตรงตัว", lines[:1] == [CSV_HEADER], lines[:1]),
              (f"มีแถว {exp_u1}", exp_u1 in data_lines, data_lines),
              (f"มีแถว {exp_u2}", exp_u2 in data_lines, data_lines)]
    checks += csv_vs_report(lines, rep, today)
    r.verdict("TC-CSV-1 · CSV หัวคอลัมน์และค่าตรง report-row", checks,
              {"ไฟล์": fname, "href": href, "เนื้อหา": body.decode("utf-8", "replace")})


# ====================================================================== TC-RPT-12 (ขอบวันที่ฝั่งรายงาน · DB)
@pytest.mark.tc("TC-RPT-12")
def test_rpt_12_day_boundary_bangkok(r: R):
    plan = {"kA_f90_d100_tz1.jpg": "2026-12-19T16:59:59Z", "kA_f40_d100_tz2.jpg": "2026-12-19T17:00:00Z"}
    thai = {f: thai_date_of(ts) for f, ts in plan.items()}
    assert thai == {"kA_f90_d100_tz1.jpg": "2026-12-19", "kA_f40_d100_tz2.jpg": "2026-12-20"}, thai
    assert [oracle_status(f) for f in plan] == ["OK", "ALERT"]
    r1, a1 = plan_rate(1, 0, 0, "100.0", "none")
    r2, a2 = plan_rate(0, 0, 1, "0.0", "red")
    build(r, "RPT-12", ("staff1", list(plan)))
    # DB: แก้ 1 แถวต่อคำสั่ง (RETURNING ยืนยันว่าโดน 1 แถว) แล้ว SELECT ยืนยัน
    checks: list[tuple[str, bool, Any]] = []
    for f, ts in plan.items():
        upd = db(f"UPDATE items SET submitted_at = {sql_str(ts)}::timestamptz, submitted_date = {sql_str(thai[f])}::date"
                 f" WHERE filename = {sql_str(f)} RETURNING id")
        checks.append((f"DB UPDATE {f} โดน 1 แถว", len(upd) == 1, len(upd)))
    sel = db("SELECT filename, to_char(submitted_at AT TIME ZONE 'UTC', 'YYYY-MM-DD\"T\"HH24:MI:SS\"Z\"'),"
             " submitted_date::text FROM items ORDER BY filename")
    got_db = {row[0]: (row[1], row[2]) for row in sel if len(row) >= 3}
    checks.append(("DB มี 2 แถวพอดี", len(sel) == 2, sel))
    for f, ts in plan.items():
        checks.append((f"DB {f} = ({ts}, {thai[f]})", got_db.get(f) == (ts, thai[f]), got_db.get(f)))
    rep19 = r.open_report("2026-12-19", label="REPORT(2026-12-19)")
    rep20 = r.open_report("2026-12-20", label="REPORT(2026-12-20)")
    checks += expect_row(rep19, "U1", "2026-12-19 ", total=1, n_ok=1, ok_rate=r1, alert=a1)
    checks += expect_row(rep20, "U1", "2026-12-20 ", total=1, n_alert=1, ok_rate=r2, alert=a2)
    r.verdict("TC-RPT-12 · ขอบวันที่ 23:59:59 / 00:00:00 เวลาไทย (ฝั่งรายงาน)", checks,
              {"ตั้งเวลา (UTC → วันที่ไทย)": {f: f"{plan[f]} → {thai[f]}" for f in plan},
               "2026-12-19 U1": rep19.get("U1"), "2026-12-20 U1": rep20.get("U1")})


# ====================================================================== TC-RPT-15
@pytest.mark.tc("TC-RPT-15")
def test_rpt_15_total_counts_final_status_only(r: R):
    r_before, a_before = plan_rate(0, 0, 0, "NA", "none")
    r_after, a_after = plan_rate(3, 0, 0, "100.0", "none")
    r.reset()
    r.api.pause()
    r.submit_ui("staff1", RPT15)
    paused = [x["status"] for x in r.rows()]
    rep0 = r.open_report(label="REPORT(วันนี้) ขณะ PAUSE")
    r.api.resume()
    r.wait_final(3)
    _STATE["data"] = "RPT-15"
    rep1 = r.open_report(label="REPORT(วันนี้) หลัง RESUME + WAIT-FINAL")
    checks = [("ขณะหยุด มี 3 แถวและยังไม่ได้สถานะสุดท้าย (QUEUED/PROCESSING)",
               len(paused) == 3 and all(s in ACTIVE for s in paused), paused)]
    checks += expect_row(rep0, "U1", "ขณะหยุด ", total=0, ok_rate=r_before, alert=a_before)
    checks += expect_row(rep1, "U1", "หลังจบ ", total=3, n_ok=3, ok_rate=r_after, alert=a_after)
    r.verdict("TC-RPT-15 · total นับเฉพาะรายการที่ได้สถานะสุดท้าย", checks,
              {"ขณะหยุด U1": rep0.get("U1"), "หลังจบ U1": rep1.get("U1")})


# ====================================================================== TC-CSV-2
@pytest.mark.tc("TC-CSV-2")
def test_csv_2_empty_date_is_na(r: R):
    d = "2026-11-30"
    r.reset()
    rep = r.open_report(d, label=f"REPORT({d})", highlight_unit=None)
    body, fname, href = r.csv_download()
    lines = csv_lines(body)
    recs = list(csv.DictReader(io.StringIO("\n".join(lines)))) if lines else []
    checks = [("บรรทัดแรก = หัวคอลัมน์ตรงตัว", lines[:1] == [CSV_HEADER], lines[:1]),
              ("มีแถวข้อมูล", len(recs) > 0, len(recs)),
              ("ทุกแถว ok_rate = NA", bool(recs) and all(x.get("ok_rate") == "NA" for x in recs),
               [x.get("ok_rate") for x in recs]),
              ("ทุกแถว total = 0", bool(recs) and all(x.get("total") == "0" for x in recs), [x.get("total") for x in recs])]
    checks += csv_vs_report(lines, rep, d)
    r.verdict(f"TC-CSV-2 · CSV ของวันที่ไม่มีข้อมูล ({d}) ได้ NA", checks,
              {"ไฟล์": fname, "href": href, "เนื้อหา": body.decode("utf-8", "replace")})


# ====================================================================== TC-CSV-3 (ข้อมูลเดียวกับ RPT-4)
@pytest.mark.tc("TC-CSV-3")
def test_csv_3_csv_follows_override(r: R):
    need(r, "RPT-4", build_rpt4)
    rate1 = plan_rate(3, 1, 0, "75.0", "none")[0]
    rate2 = plan_rate(4, 0, 0, "100.0", "none")[0]
    warn_file = base(RPT4[3])
    assert oracle_status(RPT4[3]) == "WARN"
    rep1 = r.open_report(label="REPORT(วันนี้) ก่อนแก้")
    today = bkk_today()
    body1, _, _ = r.csv_download()
    _STATE["data"] = "RPT-4+แก้ผล"
    r.override(warn_file, "WARN", "OK")
    rep2 = r.open_report(label="REPORT(วันนี้) หลังแก้ WARN → OK")
    body2, fname, _ = r.csv_download()
    l1, l2 = csv_lines(body1), csv_lines(body2)
    exp1 = csv_row(today, "U1", 11, 3, 1, 0, 5, 2, rate1)
    exp2 = csv_row(today, "U1", 11, 4, 0, 0, 5, 2, rate2)
    u1_1 = [ln for ln in l1[1:] if ln.split(",")[1:2] == ["U1"]]
    u1_2 = [ln for ln in l2[1:] if ln.split(",")[1:2] == ["U1"]]
    checks = [("ครั้งแรก: หัวคอลัมน์ตรงตัว", l1[:1] == [CSV_HEADER], l1[:1]),
              (f"ครั้งแรก: แถว U1 = {exp1}", u1_1 == [exp1], u1_1),
              ("ครั้งที่สอง: หัวคอลัมน์ตรงตัว", l2[:1] == [CSV_HEADER], l2[:1]),
              (f"ครั้งที่สอง: แถว U1 = {exp2}", u1_2 == [exp2], u1_2)]
    checks += csv_vs_report(l1, rep1, today, "ครั้งแรก: ")
    checks += csv_vs_report(l2, rep2, today, "ครั้งที่สอง: ")
    r.verdict("TC-CSV-3 · CSV รวม INVALID/ERROR และเปลี่ยนตามการแก้ผล", checks,
              {"แถวที่แก้": warn_file, "CSV ครั้งแรก": body1.decode("utf-8", "replace"),
               "CSV ครั้งที่สอง": body2.decode("utf-8", "replace"), "ไฟล์": fname})


# ====================================================================== TC-QUAL-1
def round1(x: Fraction) -> float:
    """ปัดครึ่งขึ้นทศนิยม 1 ตำแหน่ง (oracle ของสคริปต์ · คิดแบบแม่นตรง)"""
    return float(Decimal(x.numerator) / Decimal(x.denominator)).__class__(
        (Decimal(x.numerator) / Decimal(x.denominator)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def acc_oracle(marks: list[tuple[bool, bool, bool] | None]) -> dict[str, float]:
    """โจทย์ §6: acc_* = ตรง ÷ M × 100 ปัด 1 ตำแหน่ง · acc_mean คิดจากค่าไม่ปัด · แถว None (answer = null) ผิดทุกช่อง"""
    m = len(marks)
    hits = [sum(1 for x in marks if x is not None and x[i]) for i in range(3)]
    acc = [Fraction(h * 100, m) for h in hits]
    return {"acc_category": round1(acc[0]), "acc_gender": round1(acc[1]), "acc_colour": round1(acc[2]),
            "acc_mean": round1(sum(acc, Fraction(0)) / 3)}


@pytest.mark.tc("TC-QUAL-1")
def test_qual_1_acc_formula(r: R):
    # ตาราง ✓/✗ ของโจทย์ §6 (ชิ้น 1–4) + ชิ้นที่ 5 answer = null · เฉลยใช้ชื่อคอลัมน์ของ Dataset (masterCategory · baseColour)
    truth = [{"masterCategory": "Apparel", "gender": "Men", "baseColour": "Black"},
             {"masterCategory": "Footwear", "gender": "Women", "baseColour": "White"},
             {"masterCategory": "Accessories", "gender": "Unisex", "baseColour": "Brown"},
             {"masterCategory": "Personal Care", "gender": "Women", "baseColour": "Pink"},
             {"masterCategory": "Apparel", "gender": "Men", "baseColour": "Navy Blue"}]
    marks: list[tuple[bool, bool, bool] | None] = [(True, True, True), (True, True, False), (True, False, True),
                                                  (False, True, False), None]
    wrong = {"category": "Free Items", "gender": "Boys", "colour": "Green"}
    preds = []
    for t, mk in zip(truth, marks):
        if mk is None:
            preds.append({"answer": None})
            continue
        right = {"category": t["masterCategory"], "gender": t["gender"], "colour": t["baseColour"]}
        ans = {f: (right[f] if ok else wrong[f]) for f, ok in zip(("category", "gender", "colour"), mk)}
        preds.append({"answer": {**ans, "conf_pct": 90, "desc_len": 30}})
    exp4, exp5 = acc_oracle(marks[:4]), acc_oracle(marks)
    plan4 = {"acc_category": 75.0, "acc_gender": 75.0, "acc_colour": 50.0, "acc_mean": 66.7}
    plan5 = {"acc_category": 60.0, "acc_gender": 60.0, "acc_colour": 40.0, "acc_mean": 53.3}
    assert (exp4, exp5) == (plan4, plan5), f"แผนผิด: oracle §6 ได้ {exp4} / {exp5}"
    hw = APP_DIR / "ai" / "common" / "hw.py"
    got = run_isolated(hw, "print(json.dumps({'m4': mod.metrics(data['p'][:4], data['t'][:4]),"
                           " 'm5': mod.metrics(data['p'], data['t'])}))", {"p": preds, "t": truth})
    checks = []
    for tag, exp, m in (("4 ชิ้น", exp4, got.get("m4") or {}), ("5 ชิ้น (+null)", exp5, got.get("m5") or {})):
        for k, v in exp.items():
            checks.append((f"{tag}: {k} = {v}", m.get(k) == v, m.get(k)))
    r.verdict("TC-QUAL-1 · สูตร acc_* ตามโจทย์ §6", checks,
              {"ฟังก์ชัน": f"python -I · {hw} metrics(preds, truth)", "ผล": got})


# ====================================================================== TC-QUAL-2
def _train_file(name: str) -> Path:
    if not TRAIN_DIR.is_dir():
        pytest.skip(f"BLOCKED: ไม่พบโฟลเดอร์ผลเทรน {TRAIN_DIR} จากระยะ M (ตั้ง SS_TRAIN_DIR)")
    p = TRAIN_DIR / name
    if not p.is_file():
        pytest.skip(f"BLOCKED: ไม่พบ {p}")
    return p


def _find_key(obj: Any, names: Iterable[str]) -> Any:
    """หาค่าของคีย์แรกที่ตรงชื่อ (ค้นแบบลึก) · ไม่พบ = None"""
    names = list(names)
    if isinstance(obj, dict):
        for n in names:
            if n in obj:
                return obj[n]
        for v in obj.values():
            hit = _find_key(v, names)
            if hit is not None:
                return hit
    elif isinstance(obj, list):
        for v in obj:
            hit = _find_key(v, names)
            if hit is not None:
                return hit
    return None


def _as_range(v: Any) -> tuple[int, int] | None:
    """[1000, 8999] · {"start":1000,"end":8999} · "1000-8999" · "train[1000:9000]" → (ต้น, ปลายรวม)"""
    try:
        if isinstance(v, (list, tuple)) and len(v) == 2:
            return int(v[0]), int(v[1])
        if isinstance(v, dict):
            a = v.get("start", v.get("from", v.get("first")))
            b = v.get("end", v.get("to", v.get("last")))
            return (int(a), int(b)) if a is not None and b is not None else None
        if isinstance(v, str):
            m = re.search(r"\[(\d[\d,_]*):(\d[\d,_]*)\]", v)
            if m:
                return int(re.sub(r"[,_]", "", m.group(1))), int(re.sub(r"[,_]", "", m.group(2))) - 1
            nums = [int(re.sub(r"[,_]", "", x)) for x in re.findall(r"\d[\d,_]*", v)]
            return (nums[0], nums[1]) if len(nums) == 2 else None
    except (TypeError, ValueError):
        return None
    return None


@pytest.mark.tc("TC-QUAL-2")
def test_qual_2_training_evidence(r: R):
    prompt = _train_file("prompt.md").read_text(encoding="utf-8")
    labels = json.loads(_train_file("labels.json").read_text(encoding="utf-8"))
    cfg = json.loads(_train_file("train-config.json").read_text(encoding="utf-8"))
    log_path = _train_file("train-log.csv")
    checks: list[tuple[str, bool, Any]] = [("prompt.md ไม่ว่าง", bool(prompt.strip()), f"{len(prompt.strip())} ตัวอักษร")]
    for f in ("category", "gender", "colour"):
        v = labels.get(f) if isinstance(labels, dict) else None
        checks.append((f"labels.json มีรายการ {f} (ไม่ว่าง)", isinstance(v, list) and len(v) > 0
                       and all(isinstance(x, str) for x in v), (v[:5] if isinstance(v, list) else v)))
    checks.append((f"train-config.json seed = {SEED}", cfg.get("seed") == SEED, cfg.get("seed")))
    mt = _find_key(cfg, ["max_tokens"])
    checks.append(("train-config.json max_tokens = 160", mt == 160, mt))
    # ช่วงแถว: train 1,000–8,999 · val 9,000–9,999 · ใช้ split.json (id = เลขแถว) ถ้ามี · ไม่มี → คีย์ใน train-config.json
    split_p = TRAIN_DIR / "split.json"
    if split_p.is_file():
        split = json.loads(split_p.read_text(encoding="utf-8"))
        for part, lo, hi in (("train", 1000, 8999), ("val", 9000, 9999)):
            ids = []
            for e in split.get(part) or []:
                try:
                    ids.append(int(e.get("id") if isinstance(e, dict) else e))
                except (TypeError, ValueError):
                    ids.append(-1)
            ok = bool(ids) and min(ids) == lo and max(ids) == hi and len(set(ids)) == hi - lo + 1 == len(ids)
            checks.append((f"split.json {part} = แถว {lo:,}–{hi:,} ครบ {hi - lo + 1:,} ไม่ซ้ำ", ok,
                           f"{len(ids)} รายการ · min {min(ids, default=None)} · max {max(ids, default=None)}"))
    else:
        for part, keys, want in (("train", ["train_rows", "train_range", "train_split"], (1000, 8999)),
                                 ("val", ["val_rows", "val_range", "val_split"], (9000, 9999))):
            v = _find_key(cfg, keys)
            checks.append((f"train-config.json ช่วงแถว {part} = {want[0]:,}–{want[1]:,}", _as_range(v) == want, v))
    # ช่วงเวลาใน train-log.csv ≤ 60 นาที
    with open(log_path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    ts: list[datetime] = []
    bad = 0
    for x in rows:
        try:
            ts.append(datetime.fromisoformat(str(x.get("ts_utc", "")).strip().replace("Z", "+00:00")))
        except ValueError:
            bad += 1
    span = (max(ts) - min(ts)).total_seconds() if ts else None
    checks += [("train-log.csv มีข้อมูลและ ts_utc อ่านได้ทุกบรรทัด", bool(rows) and bad == 0, f"{len(rows)} บรรทัด · อ่านไม่ได้ {bad}"),
               ("train-log.csv ช่วงเวลาแรกถึงสุดท้าย ≤ 3,600 วินาที", span is not None and span <= 3600, span)]
    r.verdict("TC-QUAL-2 · หลักฐานการเทรนสอดคล้องข้อกำหนด", checks, {"TRAIN_DIR": str(TRAIN_DIR)})


# ====================================================================== TC-SRV-1
def _ms(v: Any) -> float | None:
    """เวลา → มิลลิวินาที (ISO 8601 หรือตัวเลข epoch วินาที/มิลลิวินาที) · oracle ของสคริปต์"""
    if v is None or v == "" or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v) * 1000.0 if abs(v) < 1e11 else float(v)
    return datetime.fromisoformat(str(v).strip().replace("Z", "+00:00")).timestamp() * 1000.0


def _nearest_rank(xs: list[float], q: float) -> float | None:
    xs = sorted(xs)
    return xs[max(0, math.ceil(round(q * len(xs), 9)) - 1)] if xs else None


def serving_oracle(rows: list[dict]) -> dict[str, Any]:
    """README "การวัด Serving" แทร็ก B: นับคำขอที่ t_start ∈ [เริ่มขั้น + 10 วิ, + 70 วิ) · error = HTTP ≠ 200 · timeout 60 วิ ·
    สตรีมขาด · completion_tokens < 2 · ttft_ms = t_first − t_start · speed_tps = (completion_tokens − 1) ÷ max(t_end − t_first, 0.001)
    · p95/p5 แบบ nearest-rank บนคำขอที่สำเร็จ"""
    counted, ok = [], []
    for x in rows:
        ls, t0 = _ms(x.get("level_start")), _ms(x.get("t_start"))
        if ls is None or t0 is None or not (ls + 10_000 <= t0 < ls + 70_000):
            continue
        counted.append(x)
        tf, te = _ms(x.get("t_first")), _ms(x.get("t_end"))
        try:
            ct = int(x.get("completion_tokens"))
        except (TypeError, ValueError):
            ct = -1
        if (x.get("status") == 200 and x.get("error") in (None, "") and not x.get("stream_broken")
                and tf is not None and te is not None and ct >= 2 and te - t0 <= 60_000):
            ok.append((tf - t0, (ct - 1) / max((te - tf) / 1000.0, 0.001)))
    n, e = len(counted), len(counted) - len(ok)
    p95 = _nearest_rank([a for a, _ in ok], 0.95)
    p5 = _nearest_rank([b for _, b in ok], 0.05)
    err = 100.0 * e / n if n else 100.0
    return {"requests": n, "errors": e, "error_rate_pct": err, "ttft_p95_ms": p95, "speed_p5_tps": p5,
            "pass": bool(n) and p95 is not None and p5 is not None and p95 <= 2000 and p5 >= 15.0 and err < 1}


@pytest.mark.tc("TC-SRV-1")
def test_srv_1_serving_formula_and_slo(r: R):
    summarize = APP_DIR / "ai" / "loadgen" / "summarize.py"
    # (ก) ข้อมูลสังเคราะห์ 200 คำขอในช่วงวัด (เวลาเป็น epoch มิลลิวินาทีจำนวนเต็ม → ไม่มีเศษทศนิยมลอย)
    ls = 1_800_000_000_000
    rows: list[dict] = []
    for i in range(200):
        t0 = ls + 10_000 + i * 250
        base_row = {"config": "c1", "n": 1, "run": 1, "level_start": ls, "t_start": t0}
        if i == 100:  # ล้มเหลว 1 คำขอ
            rows.append({**base_row, "status": 500, "t_first": None, "t_end": t0 + 300, "completion_tokens": 0,
                         "error": "HTTP 500", "stream_broken": False})
        else:
            rows.append({**base_row, "status": 200, "t_first": t0 + 1000, "t_end": t0 + 1000 + 8000,
                         "completion_tokens": 160, "error": None, "stream_broken": False})
    exp = serving_oracle(rows)
    # ค่ามือตาม README แทร็ก B: ttft 1,000 ms · speed (160 − 1) ÷ 8 = 19.875 · error 1 ÷ 200 = 0.5%
    assert (exp["ttft_p95_ms"], exp["speed_p5_tps"], exp["error_rate_pct"]) == (1000.0, 19.875, 0.5), exp
    r.observe("แผน TC-SRV-1 (ก) เขียน speed_tps = 20.0 จากสูตร completion_tokens ÷ (t_end − t_first) (REQUIREMENTS NFR-02)"
              " แต่โจทย์กลาง README 'การวัด Serving' แทร็ก B กำหนด (completion_tokens − 1) ÷ max(t_end − t_first, 0.001)"
              " → สคริปต์ยึด README: 159 ÷ 8 = 19.875 (แผน/REQUIREMENTS ควรแก้)")
    got = run_isolated(summarize, "ok = [x for x in data['rows'] if mod.is_success(x)]\n"
                                  "print(json.dumps({'level': mod.level_stats(data['rows']),"
                                  " 'ttft_ms': mod.ttft_ms(ok[0]), 'speed_tps': mod.speed_tps(ok[0]),"
                                  " 'n_success': len(ok)}))", {"rows": rows})
    lv = got.get("level") or {}

    def near(a: Any, b: float) -> bool:
        return isinstance(a, (int, float)) and abs(float(a) - b) <= 1e-6 * max(1.0, abs(b))

    checks = [("(ก) ttft_ms ต่อคำขอ = 1,000", near(got.get("ttft_ms"), 1000.0), got.get("ttft_ms")),
              ("(ก) speed_tps ต่อคำขอ = (160 − 1) ÷ 8 = 19.875", near(got.get("speed_tps"), 19.875), got.get("speed_tps")),
              ("(ก) คำขอสำเร็จ 199", got.get("n_success") == 199, got.get("n_success")),
              ("(ก) requests 200 · errors 1", (lv.get("requests"), lv.get("errors")) == (200, 1),
               (lv.get("requests"), lv.get("errors"))),
              ("(ก) error_rate_pct = 0.5", near(lv.get("error_rate_pct"), 0.5), lv.get("error_rate_pct")),
              ("(ก) p95 ttft_ms = 1,000", near(lv.get("ttft_p95_ms"), 1000.0), lv.get("ttft_p95_ms")),
              ("(ก) p5 speed_tps = 19.875", near(lv.get("speed_p5_tps"), 19.875), lv.get("speed_p5_tps")),
              ("(ก) ผ่าน SLO (≤ 2,000 ms · ≥ 15.0 · < 1%)", lv.get("pass") is True, lv.get("pass"))]
    # (ข) ไฟล์จริงจากระยะ C: คำนวณ SLO ซ้ำด้วย oracle แล้วเทียบกับ summarize.py
    blocked = ""
    extra: dict[str, Any] = {"(ก) summarize.level_stats": lv}
    if not SERVING_RAW.is_file():
        blocked = f"(ข) ไม่มีไฟล์ {SERVING_RAW} จากระยะ C (ตั้ง SS_SERVING_RAW)"
    else:
        real = [json.loads(ln) for ln in SERVING_RAW.read_text(encoding="utf-8").splitlines() if ln.strip()]
        summ = run_isolated(summarize, "print(json.dumps({c: mod.config_summary(data['rows'], c) for c in ('c1','c2','c3')}))",
                            {"rows": real}, timeout=600)
        for cfg_name in ("c1", "c2", "c3"):
            groups: dict[int, list[dict]] = {}
            for x in real:
                if x.get("config") == cfg_name and int(x.get("run") or 1) == 1:
                    groups.setdefault(int(x["n"]), []).append(x)
            if not groups:
                continue
            levels = {n: serving_oracle(g) for n, g in sorted(groups.items())}
            cap = max((n for n, s in levels.items() if s["pass"]), default=0)
            got_cap = (summ.get(cfg_name) or {}).get("capacity")
            checks.append((f"(ข) {cfg_name}: มีขั้นที่ผ่าน SLO (p95 ttft ≤ 2,000 · p5 speed ≥ 15.0 · error < 1%)", cap > 0,
                           {n: {k: s[k] for k in ('ttft_p95_ms', 'speed_p5_tps', 'error_rate_pct', 'pass')}
                            for n, s in levels.items()}))
            checks.append((f"(ข) {cfg_name}: ความจุจาก summarize.py = oracle ({cap})", got_cap == cap, got_cap))
        extra["(ข) ไฟล์"] = str(SERVING_RAW)
    r.verdict("TC-SRV-1 · สูตร Serving benchmark และ SLO", checks, extra)
    if blocked:
        r.note(blocked)
        pytest.skip("BLOCKED บางส่วน: (ก) ผ่าน · " + blocked)


# ====================================================================== TC-RPT-13 (ลำดับ 4b · tz_window)
@pytest.mark.tc("TC-RPT-13")
@pytest.mark.tz_window
def test_rpt_13_real_submit_records_thai_date(r: R):
    require_tz_window()
    fname = "kA_f90_d100_tz.jpg"
    assert oracle_status(fname) == "OK"
    r.reset()
    t0 = datetime.now(timezone.utc)
    d_th, d_utc = t0.astimezone(BKK).date().isoformat(), t0.date().isoformat()
    if d_th == d_utc:
        pytest.skip(f"BLOCKED: t0 = {t0.isoformat()} วันที่ไทย = วันที่ UTC ({d_th}) · ไม่อยู่ในช่วงที่ทดสอบได้")
    r.submit_ui("staff1", [fname])
    t1 = datetime.now(timezone.utc)
    if t1.astimezone(BKK).date().isoformat() != d_th:
        pytest.skip(f"BLOCKED: ส่งคร่อมเที่ยงคืนไทย (t0 {t0.isoformat()} · t1 {t1.isoformat()})")
    r.wait_final(1)
    _STATE["data"] = "RPT-13"
    rep_default = r.open_report(label="REPORT ค่าเริ่มต้น (ไม่ใส่วันที่)")
    default_date = r.report_date_value()
    rep_utc = r.open_report(d_utc, label=f"REPORT({d_utc} = วันที่ UTC)")
    sel = db(f"SELECT submitted_date::text FROM items WHERE filename = {sql_str(fname)}")
    checks: list[tuple[str, bool, Any]] = [("report-date ค่าเริ่มต้น = วันที่ไทย", default_date == d_th, default_date)]
    checks += expect_row(rep_default, "U1", "/report ค่าเริ่มต้น ", total=1)
    checks += expect_row(rep_utc, "U1", f"{d_utc} (UTC) ", total=0)
    checks.append((f"DB submitted_date = {d_th} (วันที่ไทย ไม่ใช่ {d_utc})", sel == [[d_th]], sel))
    r.verdict("TC-RPT-13 · ส่งจริงช่วงวันที่ UTC ≠ วันที่ไทย → นับในวันที่ไทย", checks,
              {"t0": t0.isoformat(), "t1": t1.isoformat(), "วันที่ไทย": d_th, "วันที่ UTC": d_utc})


# ====================================================================== TC-RPT-14 (ลำดับ 4b · tz_window)
@pytest.mark.tc("TC-RPT-14")
@pytest.mark.tz_window
def test_rpt_14_report_date_default_is_thai_today(r: R):
    require_tz_window()
    now = datetime.now(timezone.utc)
    d_th, d_utc = now.astimezone(BKK).date().isoformat(), now.date().isoformat()
    if d_th == d_utc:
        pytest.skip(f"BLOCKED: {now.isoformat()} วันที่ไทย = วันที่ UTC ({d_th})")
    rep = r.open_report(label="reviewer1 เปิด /report ไม่ใส่วันที่", highlight_unit=None)
    got = r.report_date_value()
    r.snap(r.page, f"report-date = {got}", highlight=r.page.get_by_test_id("report-date"))
    body, fname, href = r.csv_download()
    recs = list(csv.DictReader(io.StringIO("\n".join(csv_lines(body)))))
    dates = sorted({x.get("date") for x in recs})
    checks = [(f"report-date = วันที่ไทย {d_th}", got == d_th, got),
              (f"report-date ≠ วันที่ UTC {d_utc}", got != d_utc, got),
              (f"CSV คอลัมน์ date = {d_th} ทุกแถว", dates == [d_th], dates),
              ("CSV มีแถวข้อมูล", len(recs) == len(rep.get("__rows__", [])) and len(recs) > 0, len(recs))]
    r.verdict("TC-RPT-14 · ค่าเริ่มต้นของ report-date เป็นวันนี้ตามเวลาไทย", checks,
              {"เวลา UTC ตอนรัน": now.isoformat(timespec="seconds"), "ไฟล์": fname, "href": href})
