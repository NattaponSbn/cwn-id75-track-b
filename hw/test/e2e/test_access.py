"""test_access.py · ระบบ ล็อกอิน บทบาท เขต 403 การแก้ผลพร้อมเหตุผลและประวัติ (FR-01 · FR-02 · FR-14 · FR-15 · FR-19 · FR-20 · G8 · G12)
ShopSnap · โจทย์ข้อ 4 · แทร็ก B · ระยะ D · AI_MODE=mock

ที่มาของ TC: test/TEST-PLAN.md (ฉบับแก้ไขครั้งที่ 1) หัวข้อ 2.6 (17 ข้อ) และ 2.7 (10 ข้อ) รวม 27 ข้อ
ตรงกับคอลัมน์ "ไฟล์สคริปต์ = test_access.py" ของแผน 1:1 (1 ฟังก์ชัน = 1 รหัส)
  TC-SYS-1 · TC-SYS-2 · TC-AUTH-1…3 · TC-G12-1…10 · TC-TAPI-1 · TC-TAPI-2
  · TC-G8-1…9 · TC-HIS-1
TC-BUG-1/2 (แผนชี้ "ทั้ง 4 ไฟล์") ไม่ใช่ฟังก์ชันในไฟล์นี้: คือการรันไฟล์นี้ (และอีก 3 ไฟล์) ซ้ำด้วย BUG_MODE=1 แล้ว 0
แล้วสรุปจาก results.jsonl · นับต่อไฟล์ของแผน (test_access.py 27) ไม่รวม BUG

ลำดับในไฟล์ = ลำดับรันของแผน 1.8 (pytest รันตามลำดับนิยาม):
  TC-SYS-1 → TC-SYS-2 → TC-AUTH-1…3 → [PRE-G12 ครั้งเดียว] TC-G12-1…10 → TC-TAPI-1
  → [PRE-G8 ครั้งเดียว] TC-G8-1 → G8-2 → G8-8 → HIS-1 → G8-3 → G8-4 → G8-5 → G8-9 → G8-6 → G8-7
  → TC-TAPI-2 (ต้องรันท้ายสุดของรอบทั้งหมด เพราะรีสตาร์ต web · ข้ามเป็น BLOCKED เว้นแต่ตั้ง SS_RUN_TAPI2=1)
  · TC-SYS-1 ไม่ผ่าน → ข้อที่เหลือในไฟล์นี้ถูกข้ามเป็น BLOCKED (ระบบไม่พร้อม)

หลักการ
- ทดสอบผ่านหน้าเว็บจริงเป็นหลัก · data-testid อ่านจากโค้ดจริงใน /workspace/plans/shopsnap/app/web:
  login-username · login-password · login-submit · login-error (app/login/page.tsx)
  · result-row (data-item · data-unit · data-status · data-original-status) · override-open · override-status
    · override-reason · override-submit · override-error (components/ResultsTable.tsx)
  · submit-files (app/submit/page.tsx) · report-row (app/report/page.tsx)
  · telemetry-pending · upstream-row (app/telemetry/page.tsx) · build-stamp (app/layout.tsx)
- API ทดสอบ (X-Test-Key) ใช้เฉพาะ POST /api/test/reset และ /api/test/dispatcher · การเตรียมรายการใช้ POST /api/submit
  ปกติด้วย cookie ของบัญชีนั้น (SUBMIT-API) · ข้อที่แผนกำหนดระดับ API ยิง /api/override · /api/results ฯลฯ ตรง
- เส้นทางยึดโค้ดจริง (แผน 1.7): /api/submit · /api/override {itemId,status,reason} · /api/results · ตาราง overrides
- รอด้วย expect (auto-wait) และ poll GET /api/results (WAIT-FINAL) ทุก 1 วินาที ไม่ใช้ sleep ยาว
- ประวัติการแก้ไม่มีหน้าเว็บ → ตรวจตาราง overrides ด้วย psql ผ่าน docker compose (แผน 1.4 DB(SQL))
  ถ้าเรียก DB ไม่ได้: ส่วนหน้าเว็บ/API ยังตรวจครบก่อน แล้วจบเป็น BLOCKED พร้อมเหตุผล
- "ถูกปฏิเสธ" (หน้าเว็บ G12) = URL สุดท้าย /login หรือ (HTTP 403 และไม่มี submit-files · result-row · report-row
  · telemetry-pending) · "ปฏิเสธ" (G8) = override-error มองเห็น + data-status เดิม + OVERRIDE-API ค่าเดียวกันไม่ใช่ 2xx
  + DB overrides ไม่มีแถวใหม่

ตัวแปรแวดล้อมเพิ่มเติม (นอกเหนือจาก conftest.py · ตั้ง BASE_URL หรือ SS_BASE_URL=http://localhost:3430)
  SS_APP_DIR       โฟลเดอร์ระบบที่ทดสอบ (ค่าเริ่ม /workspace/plans/shopsnap/app)
  SS_COMPOSE_FILE  docker-compose.yml (ค่าเริ่ม $SS_APP_DIR/docker-compose.yml)
  SS_COMPOSE       คำสั่ง compose (ค่าเริ่ม "docker compose")
  SS_RUN_TAPI2=1   อนุญาตให้ TC-TAPI-2 รีสตาร์ต web ด้วย ENABLE_TEST_API=0 ชั่วคราวแล้วคืนค่า
                   (รันท้ายรอบ: SS_RUN_TAPI2=1 pytest test/e2e/test_access.py -k tapi_2)
                   ถ้ารอบนั้นใช้ BUG_MODE=1 ต้อง export BUG_MODE ไว้ใน shell เดียวกันเพื่อให้ web กลับมาโหมดเดิม
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

import pytest
from playwright.sync_api import expect

from conftest import PASSWORD, expect_status_for, snap  # ตัวช่วยไม่ใช่ fixture ของ conftest.py (กติกา R1–R4 ของ B)

# ---------------------------------------------------------------- ค่าคงที่
STUDENT_TAG = "hw-75b-7fhuqx"
AI_MODE = "mock"
STAMP_DRIFT_S = 300            # TC-SYS-2: เวลาใน build-stamp ต่างนาฬิกา UTC ของเครื่องทดสอบ ≤ 300 วินาที
HIS_WINDOW_S = 120             # TC-HIS-1: created_at ห่างเวลากด override-submit ≤ 120 วินาที
UI_TIMEOUT = 15_000            # ms · รอค่าบนหน้า (ResultsTable poll /api/results ทุก 2 วินาที)
WAIT_FINAL_S = 60              # WAIT-FINAL ≤ 60 วินาทีต่อ ≤ 30 รายการ (แผน 1.4)

APP_DIR = Path(os.environ.get("SS_APP_DIR") or "/workspace/plans/shopsnap/app")
COMPOSE_FILE = Path(os.environ.get("SS_COMPOSE_FILE") or APP_DIR / "docker-compose.yml")
COMPOSE_BASE = (os.environ.get("SS_COMPOSE") or "docker compose").split()
RUN_TAPI2 = os.environ.get("SS_RUN_TAPI2") == "1"

FINAL = {"OK", "WARN", "ALERT", "INVALID", "ERROR"}
PENDING = {"QUEUED", "PROCESSING"}
ROW = '[data-testid="result-row"]'
DATA_TESTIDS = ("submit-files", "result-row", "report-row", "telemetry-pending")  # องค์ประกอบข้อมูลของหน้า
ISO_UTC_RE = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z")
# ร่องรอยข้อมูลรายการ/รายงาน/telemetry ใน body ของคำขอที่ต้องถูกปฏิเสธ (TC-G12-8)
LEAK_RE = re.compile(r"kA_f\d+_d\d+|\"rows\"|date,unit|ok_?rate|okRate|\"pending\"|upstream", re.I)

# PRE-G12 (แผน 2.6): staff1 ส่ง bulk/…_01…02 · staff2 ส่ง bulk/…_03…04 → 4 แถว (U1 2 · U2 2)
G12_FILES = {"staff1": ["bulk/kA_f90_d100_01.jpg", "bulk/kA_f90_d100_02.jpg"],
             "staff2": ["bulk/kA_f90_d100_03.jpg", "bulk/kA_f90_d100_04.jpg"]}
G12_UNIT = {"staff1": "U1", "staff2": "U2"}
G12_PROBE = "bulk/kA_f90_d100_01.jpg"     # ไฟล์ที่ admin1/reviewer1/ไม่ล็อกอิน พยายามส่ง (TC-G12-7 · 8 · 9)
TAPI1_FILE = "bulk/kA_f90_d100_05.jpg"    # TC-TAPI-1: ส่ง 1 ไฟล์ยืนยันว่า Dispatcher ยังทำงาน → OK

# PRE-G8 (แผน 2.7): staff1 ส่ง kA_f79_d100_g1…g6.jpg (60×80) → R1 conf_pct 79 → WARN ทั้ง 6
G8_FILES = [f"kA_f79_d100_g{i}.jpg" for i in range(1, 7)]
G1, G2, G3, G4, G5, G6 = G8_FILES

# เหตุผลแก้ผล (แผน 1.5) · ความยาว = len(s.strip()) ของ Python (code point)
R9, R10, R11 = "123456789", "1234567890", "12345678901"
TH8, TH9, TH10, TH15 = "ตรวจแล้ว", "ตรวจแล้วน", "ตรวจแล้วนะ", "ตรวจแล้วถูกต้อง"
TH_SECOND = "เหตุผลรอบสอง10"
TRIM9 = " " * 2 + "123456789" + " " * 2   # TC-G8-4: U+0020 หน้า 2 หลัง 2 · ยาว 13 · ตัดแล้ว 9

# ---------------------------------------------------------------- สถานะร่วมระหว่าง TC ของไฟล์นี้
_SYS: dict[str, Any] = {"ok": None}                       # ผลของ TC-SYS-1 (ประตูของทั้งไฟล์)
_PRE: dict[str, Any] = {"g12": False, "g8": None}         # PRE-G12 พร้อมหรือไม่ · PRE-G8 = {ไฟล์: itemId}
_G8: dict[str, Any] = {"g2_ok": False, "g2_click": None}  # ผลของ TC-G8-2 (ให้ TC-G8-8 และ TC-HIS-1 ใช้ต่อ)


@pytest.fixture(autouse=True)
def _gate_on_sys1(request: pytest.FixtureRequest):
    """แผน 1.8: TC-SYS-1 ไม่ผ่าน = หยุดทั้งชุด (ระบบไม่พร้อม) → ข้อถัดไปเป็น BLOCKED"""
    if request.node.name != "test_sys_1_health" and _SYS["ok"] is False:
        pytest.skip("BLOCKED: TC-SYS-1 (/api/health) ไม่ผ่าน ระบบไม่พร้อม")
    yield


# ---------------------------------------------------------------- ตัวช่วย: บัญชี · API · รอผล
def _login_cookie(api, user: str, password: str = PASSWORD) -> str:
    """LOGIN-API(u): POST /api/auth/login → cookie 'cc_session=…' (ใหม่ทุกครั้ง)"""
    cookie, r = api.login(user, password)
    assert cookie, f"LOGIN-API {user}: HTTP {r.status} {r.text[:200]}"
    return cookie


def _page_cookie(page) -> str | None:
    """cookie cc_session ของ context หน้าเว็บ (session เดียวกับที่ล็อกอินผ่าน UI)"""
    for c in page.context.cookies():
        if c["name"] == "cc_session" and c["value"]:
            return f"cc_session={c['value']}"
    return None


def _rows_of(resp) -> list[dict]:
    body = resp.json()
    rows = body.get("rows") if isinstance(body, dict) else body
    assert isinstance(rows, list), f"GET /api/results ไม่ได้รายการแถว: HTTP {resp.status} {resp.text[:200]}"
    return rows


def _rows(api) -> list[dict]:
    r = api.results("reviewer1")
    assert r.status == 200, f"GET /api/results (reviewer1) ได้ {r.status}: {r.text[:200]}"
    return _rows_of(r)


def _count(api) -> int:
    """COUNT: จำนวนแถวจาก GET /api/results ด้วย reviewer1"""
    return len(_rows(api))


def _by_file(api) -> dict[str, dict]:
    return {x.get("filename"): x for x in _rows(api)}


def _name(rel: str) -> str:
    return Path(rel).name


def _wait_final(api, names: list[str], timeout: float = WAIT_FINAL_S) -> dict[str, dict]:
    """WAIT-FINAL: poll GET /api/results (reviewer1) ทุก 1 วินาที จนไม่มีแถว QUEUED/PROCESSING และทุกไฟล์มีสถานะสุดท้าย"""
    deadline = time.monotonic() + timeout
    last: Any = None
    while time.monotonic() < deadline:
        rows = _rows(api)
        by = {x.get("filename"): x for x in rows}
        last = {n: by.get(n, {}).get("status") for n in names}
        if not any(x.get("status") in PENDING for x in rows) and all(s in FINAL for s in last.values()):
            return by
        time.sleep(1.0)
    raise AssertionError(f"WAIT-FINAL เกิน {timeout:.0f} วินาที · สถานะล่าสุด {last}")


def _submit_api(api, td_file, user: str, rels: list[str], urgent: bool = False) -> None:
    """SUBMIT-API ของขั้นเตรียมข้อมูล → ต้องได้ 201"""
    r = api.submit(_login_cookie(api, user), [td_file(rel) for rel in rels], urgent=urgent)
    assert r.status == 201, f"เตรียมข้อมูล: {user} ส่ง {rels} ได้ {r.status} (ต้อง 201): {r.text[:200]}"


def _pre_g12(api, td_file, note) -> dict[str, dict]:
    """PRE-G12 ครั้งเดียว: RESET · staff1 ส่ง _01…02 · staff2 ส่ง _03…04 → WAIT-FINAL
    ข้อถัดไปตรวจซ้ำว่าข้อมูลยังเป็น 4 แถวเดิม (ถ้าถูกข้อก่อนหน้ารบกวน เช่น ส่งงานได้ทั้งที่ควรถูกปฏิเสธ → เตรียมใหม่และบันทึก note)"""
    expected = {_name(rel): G12_UNIT[u] for u, rels in G12_FILES.items() for rel in rels}
    if _PRE["g12"]:
        by = _by_file(api)
        if {n: x.get("unit") for n, x in by.items()} == expected and all(x.get("status") in FINAL for x in by.values()):
            return by
        note(f"PRE-G12 ถูกรบกวน (พบ {sorted(by)}) → เตรียมใหม่")
    _PRE["g12"] = False
    api.reset()
    for user, rels in G12_FILES.items():
        _submit_api(api, td_file, user, rels)
    by = _wait_final(api, list(expected))
    got = {n: x.get("unit") for n, x in by.items()}
    assert got == expected, f"PRE-G12: แถวที่ได้ {got} ≠ {expected}"
    _PRE["g12"] = True
    return by


def _pre_g8(api, td_file) -> dict[str, str]:
    """PRE-G8 ครั้งเดียว: RESET · staff1 SUBMIT-API kA_f79_d100_g1…g6.jpg → WAIT-FINAL → ทั้ง 6 ต้อง WARN (R1)
    คืน {ไฟล์: itemId} · เงื่อนไขก่อนไม่ครบ → BLOCKED (ไม่ใช่ FAIL ของ G8)"""
    if _PRE["g8"]:
        return _PRE["g8"]
    for f in G8_FILES:
        assert expect_status_for(f) == "WARN", f"ข้อมูลทดสอบผิด: {f} ตามกติกา B ไม่ใช่ WARN"
    api.reset()
    _PRE["g12"] = False
    _submit_api(api, td_file, "staff1", G8_FILES)
    by = _wait_final(api, G8_FILES)
    bad = {f: by[f].get("status") for f in G8_FILES if by[f].get("status") != "WARN"}
    if bad:
        pytest.skip(f"BLOCKED: PRE-G8 ต้องได้ WARN ทั้ง 6 รายการ แต่ได้ {bad}")
    _PRE["g8"] = {f: by[f]["id"] for f in G8_FILES}
    return _PRE["g8"]


def _require_warn(api, filename: str, why: str) -> None:
    """เงื่อนไขก่อนของข้อ G8: รายการยังเป็น WARN (ถูกข้อก่อนหน้าเปลี่ยน → BLOCKED พร้อมเหตุผล)"""
    st = _by_file(api).get(filename, {}).get("status")
    if st != "WARN":
        pytest.skip(f"BLOCKED: {why}: {filename} เป็น {st} (ต้อง WARN ก่อนเริ่ม)")


def _api_status(api, filename: str) -> str | None:
    return _by_file(api).get(filename, {}).get("status")


def _is_2xx(status: int) -> bool:
    return 200 <= status < 300


# ---------------------------------------------------------------- ตัวช่วย: หน้าเว็บ
def _path(page) -> str:
    return urlparse(page.url).path


def _denied_info(page, resp) -> tuple[bool, str]:
    """นิยาม "ถูกปฏิเสธ" ของแผน 2.6: URL สุดท้าย /login หรือ (HTTP 403 และไม่มีองค์ประกอบข้อมูลของหน้า)"""
    status = resp.status if resp is not None else None
    counts = {t: page.get_by_test_id(t).count() for t in DATA_TESTIDS}
    shown = {t: n for t, n in counts.items() if n}
    if _path(page) == "/login":
        return True, "พากลับ /login"
    if status == 403 and not shown:
        return True, "HTTP 403 · ไม่มีองค์ประกอบข้อมูล"
    return False, f"HTTP {status} ที่ {_path(page)} · องค์ประกอบข้อมูลที่เห็น {shown or 'ไม่มี'}"


def _open_and_judge(goto, page, path: str, who: str) -> tuple[bool, str]:
    resp = goto(path, page=page, label=f"{who} เปิด {path}")
    ok, info = _denied_info(page, resp)
    snap(page, f"{who} {path}: {'ถูกปฏิเสธ' if ok else 'ไม่ถูกปฏิเสธ'} ({info})")
    return ok, info


def _row(page, filename: str):
    return page.locator(f'{ROW}[data-item="{filename}"]')


def _override_ui(page, filename: str, status: str, reason: str) -> datetime:
    """OVERRIDE-UI จากหน้า /results ที่เปิดอยู่: ROW → override-open → override-status → override-reason → override-submit
    คืนเวลา (UTC) ที่กด override-submit"""
    row = _row(page, filename)
    expect(row).to_have_count(1, timeout=UI_TIMEOUT)
    btn = row.get_by_test_id("override-open")
    expect(btn).to_be_visible(timeout=UI_TIMEOUT)
    snap(page, f"แถว {filename} · กด override-open", highlight=row)
    btn.click()
    page.get_by_test_id("override-status").select_option(status)
    page.get_by_test_id("override-reason").fill(reason)
    expect(page.get_by_test_id("override-reason")).to_have_value(reason)
    snap(page, f"{status} · เหตุผล {len(reason.strip())} ตัว (ดิบ {len(reason)})",
         highlight=page.get_by_test_id("override-reason"))
    clicked = datetime.now(timezone.utc)
    page.get_by_test_id("override-submit").click()
    return clicked


def _reload_row(page, filename: str):
    page.reload(wait_until="domcontentloaded")
    row = _row(page, filename)
    expect(row).to_have_count(1, timeout=UI_TIMEOUT)
    snap(page, f"reload /results · แถว {filename}", highlight=row)
    return row


def _expect_accepted(page, filename: str, to_status: str, original: str = "WARN"):
    """รับ: กล่องปิด (override-submit หายไป) · ไม่มี override-error · reload แล้ว data-status ใหม่ · data-original-status เดิม"""
    expect(page.get_by_test_id("override-error")).to_have_count(0, timeout=UI_TIMEOUT)
    expect(page.get_by_test_id("override-submit")).to_be_hidden(timeout=UI_TIMEOUT)
    snap(page, "บันทึกการแก้ผลแล้ว (กล่องปิด)")
    row = _reload_row(page, filename)
    expect(row).to_have_attribute("data-status", to_status, timeout=UI_TIMEOUT)
    expect(row).to_have_attribute("data-original-status", original)
    snap(page, f"{filename}: data-status={to_status} · data-original-status={original}", highlight=row)
    return row


def _expect_rejected(page, api, note, item_id: str, filename: str, status: str, reason: str) -> None:
    """ปฏิเสธ (แผน 2.7): override-error มองเห็น + data-status เดิม (WARN) + OVERRIDE-API ค่าเดียวกันไม่ใช่ 2xx
    + DB overrides ของรายการนี้ไม่มีแถวใหม่ (ส่วน DB ตรวจไม่ได้ → BLOCKED หลังส่วนอื่นผ่าน)"""
    try:
        before = _ov_count(item_id)
    except DbUnavailable:
        before = None
    err = page.get_by_test_id("override-error")
    expect(err).to_be_visible(timeout=UI_TIMEOUT)
    snap(page, f"ปฏิเสธ: {err.inner_text()[:60]}", highlight=err)
    row = _reload_row(page, filename)
    expect(row).to_have_attribute("data-status", "WARN")
    r = api.override(_page_cookie(page) or _login_cookie(api, "reviewer1"), item_id, status, reason)
    note(f"OVERRIDE-API (reviewer1 · {len(reason.strip())} ตัว) → {r.status} {r.text[:80]}")
    assert not _is_2xx(r.status), f"POST /api/override เหตุผล {len(reason.strip())} ตัวได้ {r.status} (ต้องไม่ใช่ 2xx)"
    if r.status != 422:
        note(f"รหัสปฏิเสธ {r.status} (โค้ดจริงใช้ 422) · ข้อสังเกตระดับ Low")
    assert _api_status(api, filename) == "WARN", f"{filename} สถานะเปลี่ยนหลังคำขอที่ต้องถูกปฏิเสธ"

    def db_part():
        b = before if before is not None else 0
        n = _ov_count(item_id)
        note(f"overrides ของ {filename}: ก่อน {before} · หลัง {n}")
        assert n == b, f"overrides ของ {filename} เพิ่มจาก {b} เป็น {n} (ต้องไม่มีแถวใหม่)"
    _db_checks(note, db_part)


def _card(evidence_card, page, title: str, data: list[tuple[str, Any]], checks: list[tuple[str, bool]]) -> None:
    """การ์ดหลักฐาน (ข้อระดับ API) แล้ว assert ทุกข้อ · การ์ดแสดง PASS/FAIL ตามผลจริง"""
    ok = all(c for _, c in checks)
    rows = list(data) + [("ผลตรวจ", "\n".join(f"{'✔' if c else '✘'} {label}" for label, c in checks))]
    evidence_card(page, title, rows, "PASS" if ok else "FAIL")
    bad = [label for label, c in checks if not c]
    assert not bad, f"{title}: ไม่ผ่าน → {bad}"


# ---------------------------------------------------------------- ตัวช่วย: DB(SQL) ผ่าน psql
class DbUnavailable(RuntimeError):
    pass


def _db(sql: str) -> list[list[str]]:
    """DB(SQL) แผน 1.4: docker compose -f $SS_COMPOSE_FILE exec -T db psql -U shopsnap -d shopsnap -tAc "<SQL>" """
    if not shutil.which(COMPOSE_BASE[0]):
        raise DbUnavailable(f"ไม่มีคำสั่ง {COMPOSE_BASE[0]}")
    if not COMPOSE_FILE.is_file():
        raise DbUnavailable(f"ไม่พบ {COMPOSE_FILE} (ตั้ง SS_COMPOSE_FILE)")
    cmd = [*COMPOSE_BASE, "-f", str(COMPOSE_FILE), "exec", "-T", "db",
           "psql", "-U", "shopsnap", "-d", "shopsnap", "-v", "ON_ERROR_STOP=1", "-tAc", sql]
    try:
        r = subprocess.run(cmd, cwd=str(COMPOSE_FILE.parent), capture_output=True, timeout=60)
    except subprocess.TimeoutExpired:
        raise DbUnavailable("psql เกิน 60 วินาที") from None
    if r.returncode != 0:
        msg = ((r.stderr or b"") + (r.stdout or b"")).decode("utf-8", "replace").strip()[-300:]
        raise DbUnavailable(f"เรียก psql ใน service db ไม่ได้: {msg}")
    return [line.split("|") for line in r.stdout.decode("utf-8", "replace").splitlines() if line.strip()]


_UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.I)


def _ov_count(item_id: str | None = None) -> int:
    """จำนวนแถว overrides (ทั้งตาราง หรือเฉพาะรายการ)"""
    if item_id is None:
        return int(_db("SELECT count(*) FROM overrides")[0][0])
    assert _UUID_RE.match(item_id), item_id
    return int(_db(f"SELECT count(*) FROM overrides WHERE item_id = '{item_id}'")[0][0])


def _ov_history(filename: str) -> list[dict]:
    """ประวัติของรายการ (เรียง created_at, id) · reason อยู่คอลัมน์ท้ายกันตัวคั่น |"""
    assert re.fullmatch(r"[A-Za-z0-9_.-]+", filename), filename
    rows = _db("SELECT o.from_status, o.to_status, u.username, extract(epoch FROM o.created_at), o.reason "
               "FROM overrides o JOIN users u ON u.id = o.user_id "
               f"WHERE o.item_id = (SELECT id FROM items WHERE filename = '{filename}') "
               "ORDER BY o.created_at, o.id")
    return [{"from": r[0], "to": r[1], "user": r[2], "epoch": float(r[3]) if r[3] else None,
             "reason": "|".join(r[4:])} for r in rows]


def _db_checks(note, fn: Callable[[], None]) -> None:
    """ตรวจส่วน DB · เรียก DB ไม่ได้ → BLOCKED (ส่วนหน้าเว็บ/API ที่อยู่ก่อนหน้าผ่านแล้ว)"""
    try:
        fn()
    except DbUnavailable as e:
        note(f"ส่วนหน้าเว็บ/API ผ่าน · ส่วน DB ตรวจไม่ได้: {e}")
        pytest.skip(f"BLOCKED (ส่วน DB overrides): {e}")


# ---------------------------------------------------------------- ตัวช่วย: compose (TC-TAPI-2)
def _compose(*args: str, files: list[Path] | None = None, timeout: float = 300) -> subprocess.CompletedProcess:
    cmd = [*COMPOSE_BASE]
    for f in files or [COMPOSE_FILE]:
        cmd += ["-f", str(f)]
    return subprocess.run([*cmd, *args], cwd=str(COMPOSE_FILE.parent), capture_output=True, timeout=timeout)


def _wait_health(base_url: str, timeout: float = 180) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(f"{base_url}/api/health", timeout=5) as r:
                if r.status == 200:
                    return True
        except (urllib.error.URLError, OSError, ConnectionError):
            pass
        time.sleep(2)
    return False


# ================================================================ TC-SYS-1
@pytest.mark.tc("TC-SYS-1")
def test_sys_1_health(api, page, evidence_card):
    """GET /api/health → 200 · body {"status":"ok"} (ด่านแรก ไม่ผ่าน = หยุดทั้งชุด)"""
    _SYS["ok"] = False
    try:
        r = api.health()
        status, text = r.status, r.text
        try:
            body = r.json()
        except Exception:
            body = None
    except (urllib.error.URLError, OSError) as e:
        status, text, body = None, f"เชื่อมต่อไม่ได้: {e}", None
    checks = [("HTTP 200", status == 200),
              ('body {"status":"ok"}', isinstance(body, dict) and body.get("status") == "ok")]
    _SYS["ok"] = all(c for _, c in checks)
    _card(evidence_card, page, "TC-SYS-1 · GET /api/health",
          [("คำขอ", "GET /api/health (ไม่ล็อกอิน)"), ("HTTP", status), ("body", text[:300])], checks)


# ================================================================ TC-SYS-2
@pytest.mark.tc("TC-SYS-2")
def test_sys_2_build_stamp(new_page, login, goto, snap, note):
    """build-stamp 1 จุดทุกหน้า: hw-75b-7fhuqx · mock · commit สั้นไม่ว่าง · เวลา UTC ISO ต่างนาฬิกาเครื่อง ≤ 300 วินาที"""
    plan = [(None, ["/login"]), ("staff1", ["/submit", "/results"]), ("reviewer1", ["/report"]),
            ("admin1", ["/telemetry"])]
    problems: list[str] = []
    for user, paths in plan:
        pg = new_page()
        if user:
            login(user, page=pg)
        for path in paths:
            resp = goto(path, page=pg, label=f"{user or 'ไม่ล็อกอิน'} เปิด {path}")
            where = f"{path} ({user or 'ไม่ล็อกอิน'})"
            assert _path(pg) == path, f"{where}: ไปอยู่ที่ {pg.url} (HTTP {resp.status if resp else '?'})"
            stamps = pg.get_by_test_id("build-stamp")
            expect(stamps.first).to_be_visible(timeout=UI_TIMEOUT)
            n = stamps.count()
            text = stamps.first.inner_text().strip()
            now = datetime.now(timezone.utc)
            snap(pg, f"{path}: build-stamp ({n} จุด)", highlight=stamps)
            note(f"{where}: [{n}] {text}")
            if n != 1:
                problems.append(f"{where}: build-stamp {n} จุด (ต้อง 1)")
            tokens = [t.strip() for t in text.split("·") if t.strip()]
            if STUDENT_TAG not in tokens:
                problems.append(f"{where}: ไม่มี {STUDENT_TAG} ใน '{text}'")
            if AI_MODE not in tokens:
                problems.append(f"{where}: ไม่มีโหมด {AI_MODE} ใน '{text}'")
            m = ISO_UTC_RE.search(text)
            if not m:
                problems.append(f"{where}: ไม่มีเวลา UTC แบบ ISO (ลงท้าย Z) ใน '{text}'")
            else:
                ts = datetime.fromisoformat(m.group(0).replace("Z", "+00:00"))
                drift = abs((now - ts).total_seconds())
                if drift > STAMP_DRIFT_S:
                    problems.append(f"{where}: เวลา {m.group(0)} ห่างนาฬิกา UTC เครื่องทดสอบ {drift:.0f} วินาที (> {STAMP_DRIFT_S})")
            rest = [t for t in tokens if t not in (STUDENT_TAG, AI_MODE) and not ISO_UTC_RE.search(t)]
            commit = rest[0] if rest else ""
            if not commit:
                problems.append(f"{where}: รหัส commit ว่าง")
            elif not re.fullmatch(r"[0-9a-f]{7,12}", commit):
                note(f"{where}: รหัส commit = '{commit}' (ไม่ใช่ hex สั้น · ไม่ว่างจึงผ่านตามแผน)")
    assert not problems, " ; ".join(problems)


# ================================================================ TC-AUTH-1…3
@pytest.mark.tc("TC-AUTH-1")
def test_auth_1_login_all_accounts(new_page, login, snap, note):
    """LOGIN-UI 4 บัญชี (context ใหม่ทุกบัญชี) → ออกจาก /login · มี cookie session · ไม่มี login-error"""
    for user in ("staff1", "staff2", "reviewer1", "admin1"):
        pg = new_page()
        login(user, page=pg)
        assert _path(pg) != "/login", f"{user}: ยังอยู่ที่ /login"
        expect(pg.get_by_test_id("login-error")).to_have_count(0)
        assert _page_cookie(pg), f"{user}: ไม่มี cookie cc_session หลังล็อกอิน"
        note(f"{user} → {_path(pg)}")
        snap(pg, f"{user} ล็อกอินแล้ว → {_path(pg)}")


@pytest.mark.tc("TC-AUTH-2")
def test_auth_2_bad_credentials(new_page, login, goto, snap, note):
    """staff1/wrong-pass และ nobody/Hw-test-pass: login-error · ยังอยู่ /login · ไม่มี cookie · /results → /login"""
    for user, password in (("staff1", "wrong-pass"), ("nobody", PASSWORD)):
        pg = new_page()
        login(user, page=pg, password=password, expect_ok=False)
        err = pg.get_by_test_id("login-error")
        expect(err).to_be_visible()
        assert _path(pg) == "/login", f"{user}/{password}: ไปที่ {pg.url} (ต้องอยู่ /login)"
        assert _page_cookie(pg) is None, f"{user}/{password}: ได้ cookie cc_session"
        snap(pg, f"{user}: login-error '{err.inner_text()[:40]}'", highlight=err)
        goto("/results", page=pg, label=f"{user} (ไม่ผ่าน) เปิด /results")
        expect(pg).to_have_url(re.compile(r"/login(?:[?#].*)?$"))
        note(f"{user}/{password}: login-error · /results → {_path(pg)}")


@pytest.mark.tc("TC-AUTH-3")
def test_auth_3_logout_blocks_protected(page, base_url, api, login, goto, snap, note):
    """staff1 ล็อกอิน → ออกจากระบบ (ปุ่มใน NavBar ถ้ามี · ไม่มีใช้ POST /api/auth/logout) → /results → /login"""
    login("staff1")
    old = _page_cookie(page)
    assert old, "staff1: ไม่มี cookie cc_session หลังล็อกอิน"
    btn = page.get_by_role("button", name=re.compile(r"ออกจากระบบ|log ?out|sign ?out", re.I))
    if btn.count() > 0:
        snap(page, "กดปุ่มออกจากระบบ", highlight=btn.first)
        btn.first.click()
        page.wait_for_load_state("domcontentloaded")
        how = "ปุ่มใน NavBar"
    else:
        r = page.request.post(f"{base_url}/api/auth/logout")  # ใช้ cookie ของหน้า · Set-Cookie หมดอายุมีผลกับ context
        how = f"POST /api/auth/logout → {r.status}"
        assert r.ok, f"POST /api/auth/logout ได้ {r.status}"
    note(f"ออกจากระบบด้วย {how} (NavBar ไม่มีปุ่มออกจากระบบ)" if btn.count() == 0 else f"ออกจากระบบด้วย {how}")
    goto("/results", label="หลังออกจากระบบ เปิด /results")
    expect(page).to_have_url(re.compile(r"/login(?:[?#].*)?$"))
    snap(page, f"หลังออกจากระบบ /results → {_path(page)}")
    # ข้อมูลประกอบ (ไม่ใช่เกณฑ์ของแผน): cookie เดิมใช้ต่อได้หรือไม่
    r_old = api.results(old)
    note(f"GET /api/results ด้วย cookie เดิมหลังออกจากระบบ → {r_old.status}")


# ================================================================ TC-G12-1…10 (PRE-G12 ครั้งเดียว)
@pytest.mark.tc("TC-G12-1")
def test_g12_1_staff2_sees_only_u2(api, td_file, page, login, goto, snap, note):
    """staff2: UI 2 แถว data-unit=U2 ทั้งหมด · GET /api/results และ ?unit=U1 ไม่มีแถว unit=U1"""
    _pre_g12(api, td_file, note)
    login("staff2")
    goto("/results")
    # รอรอบ polling ของ ResultsTable 1 ครั้ง เพื่อให้ตรวจทั้งข้อมูล SSR และข้อมูลจาก /api/results ฝั่งหน้า
    with page.expect_response(lambda r: "/api/results" in r.url, timeout=10_000):
        pass
    rows = page.locator(ROW)
    expect(rows).to_have_count(2, timeout=UI_TIMEOUT)
    expect(page.locator(f'{ROW}[data-unit="U2"]')).to_have_count(2)
    expect(page.locator(f'{ROW}:not([data-unit="U2"])')).to_have_count(0)
    snap(page, "staff2 /results: 2 แถว U2 เท่านั้น", highlight=rows)
    cookie = _page_cookie(page)
    for params in ({}, {"unit": "U1"}):
        r = api.results(cookie, **params)
        label = "GET /api/results" + ("?unit=U1" if params else "")
        assert r.status == 200, f"staff2 {label} ได้ {r.status}"
        units = [x.get("unit") for x in _rows_of(r)]
        note(f"staff2 {label} → {units}")
        assert "U1" not in units, f"staff2 {label} เห็นแถว U1: {units}"


@pytest.mark.tc("TC-G12-2")
def test_g12_2_reviewer_sees_all_and_can_override(api, td_file, page, login, goto, snap, note):
    """reviewer1: 4 แถว (U1 2 · U2 2) · ทุกแถวมี override-open"""
    _pre_g12(api, td_file, note)
    login("reviewer1")
    goto("/results")
    rows = page.locator(ROW)
    expect(rows).to_have_count(4, timeout=UI_TIMEOUT)
    expect(page.locator(f'{ROW}[data-unit="U1"]')).to_have_count(2)
    expect(page.locator(f'{ROW}[data-unit="U2"]')).to_have_count(2)
    for i in range(4):
        expect(rows.nth(i).get_by_test_id("override-open")).to_have_count(1)
    snap(page, "reviewer1 /results: 4 แถว · override-open ทุกแถว", highlight=page.get_by_test_id("override-open"))


@pytest.mark.tc("TC-G12-3")
def test_g12_3_admin_denied_pages(api, td_file, page, login, goto, note):
    """admin1 เปิด /submit /results /report → ถูกปฏิเสธทั้ง 3 · ไม่เห็น result-row"""
    _pre_g12(api, td_file, note)
    login("admin1")
    bad = []
    for path in ("/submit", "/results", "/report"):
        ok, info = _open_and_judge(goto, page, path, "admin1")
        note(f"admin1 {path}: {info}")
        n_rows = page.locator(ROW).count()
        if not ok:
            bad.append(f"{path}: {info}")
        if n_rows:
            bad.append(f"{path}: เห็น result-row {n_rows} แถว")
    assert not bad, f"admin1 ไม่ถูกปฏิเสธตามนิยาม: {bad}"


@pytest.mark.tc("TC-G12-4")
def test_g12_4_staff_denied_telemetry_report(api, td_file, page, login, goto, note):
    """staff1 เปิด /telemetry /report → ถูกปฏิเสธทั้ง 2"""
    _pre_g12(api, td_file, note)
    login("staff1")
    bad = []
    for path in ("/telemetry", "/report"):
        ok, info = _open_and_judge(goto, page, path, "staff1")
        note(f"staff1 {path}: {info}")
        if not ok:
            bad.append(f"{path}: {info}")
    assert not bad, f"staff1 ไม่ถูกปฏิเสธตามนิยาม: {bad}"


@pytest.mark.tc("TC-G12-5")
def test_g12_5_admin_opens_telemetry(api, td_file, page, login, goto, snap, note):
    """admin1 เปิด /telemetry → เห็น telemetry-pending และ upstream-row ≥ 1 แถว"""
    _pre_g12(api, td_file, note)
    login("admin1")
    goto("/telemetry")
    assert _path(page) == "/telemetry", f"admin1 /telemetry ไปที่ {page.url}"
    pending = page.get_by_test_id("telemetry-pending")
    expect(pending).to_be_visible(timeout=UI_TIMEOUT)
    ups = page.get_by_test_id("upstream-row")
    expect(ups.first).to_be_visible(timeout=UI_TIMEOUT)
    n = ups.count()
    note(f"telemetry-pending = {pending.inner_text().strip()} · upstream-row {n} แถว")
    snap(page, f"admin1 /telemetry: pending {pending.inner_text().strip()} · upstream-row {n}", highlight=ups)
    assert n >= 1


@pytest.mark.tc("TC-G12-6")
def test_g12_6_anonymous_redirected(page, goto, note):
    """ไม่มี cookie: /submit /results /report /telemetry → URL สุดท้าย /login ทุกหน้า"""
    page.context.clear_cookies()
    bad = []
    for path in ("/submit", "/results", "/report", "/telemetry"):
        resp = goto(path, label=f"ไม่ล็อกอิน เปิด {path}")
        note(f"{path} → {_path(page)} (HTTP {resp.status if resp else '?'})")
        if _path(page) != "/login":
            bad.append(f"{path} → {page.url} (HTTP {resp.status if resp else '?'})")
    assert not bad, f"ไม่ล็อกอินแต่ไม่ถูกพากลับ /login: {bad}"


@pytest.mark.tc("TC-G12-7")
def test_g12_7_admin_cannot_submit_or_override_api(api, td_file, page, evidence_card, note):
    """LOGIN-API(admin1) → SUBMIT-API 1 ไฟล์ · OVERRIDE-API(แถวแรก, OK, 1234567890) → 403 ทั้งสอง · COUNT ยัง 4 · overrides 0"""
    by = _pre_g12(api, td_file, note)
    first = _rows(api)[0]
    cookie = _login_cookie(api, "admin1")
    r_sub = api.submit(cookie, [td_file(G12_PROBE)])
    r_ov = api.override(cookie, first["id"], "OK", R10)
    n = _count(api)
    data = [("PRE-G12", f"{len(by)} แถว"),
            ("POST /api/submit (admin1 · kA_f90_d100_01.jpg)", f"{r_sub.status} {r_sub.text[:100]}"),
            (f"POST /api/override (admin1 · {first['filename']} → OK · {R10})", f"{r_ov.status} {r_ov.text[:100]}"),
            ("COUNT หลังคำขอ", n)]
    checks = [("submit → 403", r_sub.status == 403), ("override → 403", r_ov.status == 403), ("COUNT ยัง 4", n == 4)]
    try:
        n_ov = _ov_count()
        data.append(("DB SELECT count(*) FROM overrides", n_ov))
        checks.append(("DB overrides = 0 แถว", n_ov == 0))
        db_err = None
    except DbUnavailable as e:
        db_err = str(e)
        data.append(("DB overrides", f"ตรวจไม่ได้: {e}"))
    _card(evidence_card, page, "TC-G12-7 · admin1 ส่งงาน/แก้ผลผ่าน API ไม่ได้", data, checks)
    if db_err:
        note(f"ส่วน API ผ่าน · ส่วน DB ตรวจไม่ได้: {db_err}")
        pytest.skip(f"BLOCKED (ส่วน DB overrides): {db_err}")


@pytest.mark.tc("TC-G12-8")
def test_g12_8_api_permission_matrix(api, td_file, page, evidence_card, note):
    """เมทริกซ์สิทธิ์ API: ล็อกอินแต่ไม่มีสิทธิ์ → 403 · ไม่ล็อกอิน → 401/403 · ไม่มีข้อมูลรายการรั่วใน body"""
    _pre_g12(api, td_file, note)
    item_id = _rows(api)[0]["id"]
    staff1, admin1 = _login_cookie(api, "staff1"), _login_cookie(api, "admin1")
    calls: list[tuple[str, str, Any, set[int]]] = [
        ("staff1", "GET /api/report", lambda: api.get("/api/report", cookie=staff1), {403}),
        ("staff1", "GET /api/report/csv", lambda: api.get("/api/report/csv", cookie=staff1), {403}),
        ("staff1", "GET /api/telemetry", lambda: api.get("/api/telemetry", cookie=staff1), {403}),
        ("admin1", "GET /api/results", lambda: api.get("/api/results", cookie=admin1), {403}),
        ("ไม่มี cookie", "GET /api/results", lambda: api.get("/api/results"), {401, 403}),
        ("ไม่มี cookie", "POST /api/submit", lambda: api.submit(None, [td_file(G12_PROBE)]), {401, 403}),
        ("ไม่มี cookie", "POST /api/override",
         lambda: api.override(None, item_id, "OK", R10), {401, 403}),
    ]
    data, checks = [], []
    for who, label, fn, allowed in calls:
        r = fn()
        leak = bool(LEAK_RE.search(r.text))
        data.append((f"{who} · {label}", f"{r.status} {r.text[:100]}"))
        checks += [(f"{who} {label} → {'/'.join(map(str, sorted(allowed)))}", r.status in allowed),
                   (f"{who} {label} ไม่มีข้อมูลรั่ว", not leak)]
    n = _count(api)
    data.append(("COUNT หลังคำขอทั้งหมด", n))
    checks.append(("COUNT ยัง 4 (POST /api/submit ไม่ล็อกอินไม่สร้างแถว)", n == 4))
    _card(evidence_card, page, "TC-G12-8 · เมทริกซ์สิทธิ์ของ API", data, checks)


@pytest.mark.tc("TC-G12-9")
def test_g12_9_reviewer_is_not_submitter(api, td_file, page, login, goto, snap, note):
    """reviewer1: /submit ถูกปฏิเสธ · SUBMIT-API 1 ไฟล์ → 403 · COUNT ยัง 4"""
    _pre_g12(api, td_file, note)
    login("reviewer1")
    ok, info = _open_and_judge(goto, page, "/submit", "reviewer1")
    note(f"reviewer1 /submit: {info}")
    r = api.submit(_page_cookie(page) or _login_cookie(api, "reviewer1"), [td_file(G12_PROBE)])
    n = _count(api)
    note(f"SUBMIT-API (reviewer1) → {r.status} {r.text[:80]} · COUNT {n}")
    assert ok, f"reviewer1 /submit ไม่ถูกปฏิเสธ: {info}"
    assert r.status == 403, f"reviewer1 POST /api/submit ได้ {r.status} (ต้อง 403)"
    assert n == 4, f"COUNT = {n} (ต้องยัง 4)"


@pytest.mark.tc("TC-G12-10")
def test_g12_10_staff1_sees_only_u1_no_override(api, td_file, page, login, goto, snap, note):
    """staff1 /results: 2 แถว data-unit=U1 ทั้งหมด · ไม่มี override-open"""
    _pre_g12(api, td_file, note)
    login("staff1")
    goto("/results")
    rows = page.locator(ROW)
    expect(rows).to_have_count(2, timeout=UI_TIMEOUT)
    expect(page.locator(f'{ROW}[data-unit="U1"]')).to_have_count(2)
    expect(page.locator(f'{ROW}:not([data-unit="U1"])')).to_have_count(0)
    expect(page.get_by_test_id("override-open")).to_have_count(0)
    snap(page, "staff1 /results: 2 แถว U1 · ไม่มี override-open", highlight=rows)


# ================================================================ TC-TAPI-1 (หลัง G12)
@pytest.mark.tc("TC-TAPI-1")
def test_tapi_1_test_api_requires_key(api, td_file, page, evidence_card, note):
    """reset ไม่มี header / key ผิด · dispatcher {"paused": true} ไม่มี header → 401/403 · COUNT ยัง 4
    · Dispatcher ยังทำงาน (staff1 ส่ง 1 ไฟล์แล้วได้ OK)"""
    _pre_g12(api, td_file, note)
    n0 = _count(api)
    r_a = api.post("/api/test/reset", json_body={})
    r_b = api.post("/api/test/reset", json_body={}, headers={"X-Test-Key": "wrong"})
    r_c = api.post("/api/test/dispatcher", json_body={"paused": True})
    n1 = _count(api)
    _PRE["g12"] = False  # ขั้นท้ายเพิ่ม 1 รายการ → ข้อมูล PRE-G12 ไม่เป็น 4 แถวอีกต่อไป
    f = _name(TAPI1_FILE)
    expected = expect_status_for(TAPI1_FILE)
    r_s = api.submit(_login_cookie(api, "staff1"), [td_file(TAPI1_FILE)])
    try:
        final = _wait_final(api, [f])[f].get("status") if r_s.status == 201 else None
    except AssertionError as e:
        final = f"ไม่ถึงสถานะสุดท้าย ({e})"[:200]
    denied = {401, 403}
    _card(evidence_card, page, "TC-TAPI-1 · API ทดสอบต้องมี X-Test-Key", [
        ("COUNT ก่อน", n0),
        ("(ก) POST /api/test/reset ไม่มี header", f"{r_a.status} {r_a.text[:80]}"),
        ("(ข) POST /api/test/reset X-Test-Key: wrong", f"{r_b.status} {r_b.text[:80]}"),
        ('POST /api/test/dispatcher {"paused": true} ไม่มี header', f"{r_c.status} {r_c.text[:80]}"),
        ("COUNT หลัง 3 คำขอ", n1),
        (f"staff1 ส่ง {f}", f"{r_s.status} → สถานะสุดท้าย {final} (คาด {expected})"),
    ], [("COUNT ก่อน = 4 (PRE-G12)", n0 == 4),
        ("(ก) → 401/403", r_a.status in denied), ("(ข) → 401/403", r_b.status in denied),
        ("dispatcher ไม่มี header → 401/403", r_c.status in denied), ("COUNT ยัง 4", n1 == 4),
        ("ส่ง 1 ไฟล์ได้ 201", r_s.status == 201), (f"Dispatcher ยังทำงาน → {expected}", final == expected == "OK")])


# ================================================================ TC-G8-* · TC-HIS-1 (PRE-G8 ครั้งเดียว)
@pytest.mark.tc("TC-G8-1")
def test_g8_1_reason_9_rejected(api, td_file, page, login, goto, note):
    """OVERRIDE-UI(_g1, OK, '123456789' 9 ตัว) → ปฏิเสธ · data-status=WARN"""
    ids = _pre_g8(api, td_file)
    assert len(R9.strip()) == 9
    _require_warn(api, G1, "TC-G8-1")
    login("reviewer1")
    goto("/results")
    _override_ui(page, G1, "OK", R9)
    _expect_rejected(page, api, note, ids[G1], G1, "OK", R9)


@pytest.mark.tc("TC-G8-2")
def test_g8_2_reason_10_accepted(api, td_file, page, login, goto, note):
    """ต่อจาก TC-G8-1: OVERRIDE-UI(_g1, OK, '1234567890' 10 ตัว) → รับ · data-status=OK · data-original-status=WARN"""
    _G8.update(g2_ok=False, g2_click=None)
    _pre_g8(api, td_file)
    assert len(R10.strip()) == 10
    _require_warn(api, G1, "ต่อจาก TC-G8-1")
    login("reviewer1")
    goto("/results")
    clicked = _override_ui(page, G1, "OK", R10)
    _G8["g2_click"] = clicked
    note(f"กด override-submit เวลา {clicked.isoformat(timespec='seconds')}")
    _expect_accepted(page, G1, "OK")
    _G8["g2_ok"] = True


@pytest.mark.tc("TC-G8-8")
def test_g8_8_second_override_keeps_history(api, td_file, page, login, goto, note):
    """ต่อจาก TC-G8-2: OVERRIDE-UI(_g1, ALERT, 'เหตุผลรอบสอง10' 14 ตัว) → data-status=ALERT · data-original-status=WARN
    · overrides 2 แถว: WARN→OK แล้ว OK→ALERT"""
    _pre_g8(api, td_file)
    assert len(TH_SECOND.strip()) == 14
    st = _api_status(api, G1)
    if not _G8["g2_ok"] or st != "OK":
        pytest.skip(f"BLOCKED: ต่อจาก TC-G8-2 ไม่ได้ (TC-G8-2 รับ = {_G8['g2_ok']} · {G1} เป็น {st} ต้อง OK)")
    login("reviewer1")
    goto("/results")
    _override_ui(page, G1, "ALERT", TH_SECOND)
    _expect_accepted(page, G1, "ALERT", original="WARN")

    def db_part():
        hist = _ov_history(G1)
        note(f"overrides ของ {G1}: {[(h['from'], h['to'], h['reason']) for h in hist]}")
        got = [(h["from"], h["to"]) for h in hist]
        assert got == [("WARN", "OK"), ("OK", "ALERT")], f"ประวัติ {got} (ต้อง WARN→OK แล้ว OK→ALERT)"
    _db_checks(note, db_part)


@pytest.mark.tc("TC-HIS-1")
def test_his_1_history_fields(api, td_file, page, evidence_card, note):
    """ต่อจาก TC-G8-2: แถวแรกของ overrides ของ _g1 = WARN · OK · 1234567890 · reviewer1 · created_at ห่างเวลากด ≤ 120 วินาที"""
    _pre_g8(api, td_file)
    clicked: datetime | None = _G8["g2_click"]
    if not _G8["g2_ok"] or clicked is None:
        pytest.skip("BLOCKED: ต่อจาก TC-G8-2 ไม่ได้ (TC-G8-2 ไม่ได้บันทึกการแก้สำเร็จในรอบนี้)")
    sql = ("SELECT o.from_status, o.to_status, o.reason, u.username, o.created_at FROM overrides o "
           "JOIN users u ON u.id = o.user_id WHERE o.item_id = (SELECT id FROM items WHERE filename = "
           f"'{G1}') ORDER BY o.id LIMIT 1")
    try:
        # คอลัมน์เดียวกับแผน · reason ไว้ท้ายกันตัวคั่น | · created_at อ่านเป็น epoch เพื่อเทียบเวลาไม่ขึ้นกับเขตเวลา
        rows = _db("SELECT o.from_status, o.to_status, u.username, extract(epoch FROM o.created_at), o.created_at, "
                   "o.reason FROM overrides o JOIN users u ON u.id = o.user_id WHERE o.item_id = "
                   f"(SELECT id FROM items WHERE filename = '{G1}') ORDER BY o.id LIMIT 1")
    except DbUnavailable as e:
        note(f"DB ตรวจไม่ได้: {e}")
        pytest.skip(f"BLOCKED (DB overrides): {e}")
    assert rows, f"ไม่มีแถว overrides ของ {G1}"
    r = rows[0]
    frm, to, user, epoch, created, reason = r[0], r[1], r[2], float(r[3]), r[4], "|".join(r[5:])
    delta = abs(epoch - clicked.timestamp())
    _card(evidence_card, page, "TC-HIS-1 · ประวัติการแก้ (แถวแรกของ _g1)", [
        ("SQL (แผน)", sql), ("from_status", frm), ("to_status", to), ("reason", reason), ("username", user),
        ("created_at", created), ("เวลากด override-submit (TC-G8-2)", clicked.isoformat(timespec="seconds")),
        ("ห่างกัน (วินาที)", round(delta, 1)),
    ], [("from_status = WARN", frm == "WARN"), ("to_status = OK", to == "OK"), (f"reason = {R10}", reason == R10),
        ("username = reviewer1", user == "reviewer1"), (f"created_at ห่างเวลากด ≤ {HIS_WINDOW_S} วินาที", delta <= HIS_WINDOW_S)])


@pytest.mark.tc("TC-G8-3")
def test_g8_3_reason_11_accepted(api, td_file, page, login, goto, note):
    """OVERRIDE-UI(_g2, OK, '12345678901' 11 ตัว) → รับ · data-status=OK · data-original-status=WARN"""
    _pre_g8(api, td_file)
    assert len(R11.strip()) == 11
    _require_warn(api, G2, "TC-G8-3")
    login("reviewer1")
    goto("/results")
    _override_ui(page, G2, "OK", R11)
    _expect_accepted(page, G2, "OK")


@pytest.mark.tc("TC-G8-4")
def test_g8_4_trimmed_spaces_not_counted(api, td_file, page, login, goto, note):
    """OVERRIDE-UI(_g3, OK, ช่องว่าง 2 + '123456789' + ช่องว่าง 2) ยาว 13 ตัดแล้ว 9 → ปฏิเสธ · data-status=WARN"""
    ids = _pre_g8(api, td_file)
    assert len(TRIM9) == 13 and len(TRIM9.strip()) == 9 and TRIM9[:2] == TRIM9[-2:] == "  ", "ข้อมูล TC-G8-4 ผิดรูป"
    _require_warn(api, G3, "TC-G8-4")
    login("reviewer1")
    goto("/results")
    _override_ui(page, G3, "OK", TRIM9)
    _expect_rejected(page, api, note, ids[G3], G3, "OK", TRIM9)


@pytest.mark.tc("TC-G8-5")
def test_g8_5_thai_8_then_15(api, td_file, page, login, goto, note):
    """_g4: 'ตรวจแล้ว' (8) → ปฏิเสธ แล้ว 'ตรวจแล้วถูกต้อง' (15) → รับ data-status=OK"""
    ids = _pre_g8(api, td_file)
    assert len(TH8.strip()) == 8 and len(TH15.strip()) == 15
    _require_warn(api, G4, "TC-G8-5")
    login("reviewer1")
    goto("/results")
    _override_ui(page, G4, "OK", TH8)
    _expect_rejected(page, api, note, ids[G4], G4, "OK", TH8)
    _override_ui(page, G4, "OK", TH15)
    _expect_accepted(page, G4, "OK")


@pytest.mark.tc("TC-G8-9")
def test_g8_9_thai_9_then_10(api, td_file, page, login, goto, note):
    """_g5: 'ตรวจแล้วน' (9) → ปฏิเสธ แล้ว 'ตรวจแล้วนะ' (10) → รับ"""
    ids = _pre_g8(api, td_file)
    assert len(TH9.strip()) == 9 and len(TH10.strip()) == 10
    _require_warn(api, G5, "TC-G8-9")
    login("reviewer1")
    goto("/results")
    _override_ui(page, G5, "OK", TH9)
    _expect_rejected(page, api, note, ids[G5], G5, "OK", TH9)
    _override_ui(page, G5, "OK", TH10)
    _expect_accepted(page, G5, "OK")


@pytest.mark.tc("TC-G8-6")
def test_g8_6_staff_cannot_override(api, td_file, page, login, goto, snap, note):
    """staff1: /results ไม่มี override-open · LOGIN-API(staff1) OVERRIDE-API(_g6, OK, 1234567890) → 403
    · _g6 ยัง WARN · DB overrides ของ _g6 = 0"""
    ids = _pre_g8(api, td_file)
    _require_warn(api, G6, "TC-G8-6")
    login("staff1")
    goto("/results")
    row = _row(page, G6)
    expect(row).to_have_count(1, timeout=UI_TIMEOUT)
    expect(page.get_by_test_id("override-open")).to_have_count(0)
    snap(page, "staff1 /results: ไม่มี override-open", highlight=row)
    r = api.override(_login_cookie(api, "staff1"), ids[G6], "OK", R10)
    note(f"OVERRIDE-API (staff1) → {r.status} {r.text[:80]}")
    assert r.status == 403, f"staff1 POST /api/override ได้ {r.status} (ต้อง 403)"
    row = _reload_row(page, G6)
    expect(row).to_have_attribute("data-status", "WARN")
    assert _api_status(api, G6) == "WARN", f"{G6} ไม่ใช่ WARN หลังคำขอของ staff1"

    def db_part():
        n = _ov_count(ids[G6])
        note(f"overrides ของ {G6}: {n} แถว")
        assert n == 0, f"overrides ของ {G6} มี {n} แถว (ต้อง 0)"
    _db_checks(note, db_part)


@pytest.mark.tc("TC-G8-7")
def test_g8_7_admin_cannot_override(api, td_file, page, evidence_card, note):
    """LOGIN-API(admin1) OVERRIDE-API(_g6, OK, 1234567890) → 403 · _g6 ยัง WARN"""
    ids = _pre_g8(api, td_file)
    _require_warn(api, G6, "TC-G8-7")
    r = api.override(_login_cookie(api, "admin1"), ids[G6], "OK", R10)
    st = _api_status(api, G6)
    _card(evidence_card, page, "TC-G8-7 · admin1 แก้ผลไม่ได้", [
        ("คำขอ", f'POST /api/override {{"itemId": "{ids[G6]}", "status": "OK", "reason": "{R10}"}} (cookie admin1)'),
        ("HTTP", f"{r.status} {r.text[:100]}"), (f"สถานะ {G6} หลังคำขอ (reviewer1 /api/results)", st),
    ], [("→ 403", r.status == 403), (f"{G6} ยัง WARN", st == "WARN")])


# ================================================================ TC-TAPI-2 (ท้ายสุดของรอบทั้งหมด)
@pytest.mark.tc("TC-TAPI-2")
def test_tapi_2_disabled_test_api_404(api, base_url, page, evidence_card, note, tmp_path):
    """รีสตาร์ต web ด้วย ENABLE_TEST_API=0 (ไฟล์ override ชั่วคราว ไม่แก้ .env) → reset และ dispatcher พร้อม key ถูก → 404
    → คืนค่า ENABLE_TEST_API=1 (recreate ด้วย compose เดิม) → reset ได้ 200"""
    if not RUN_TAPI2:
        pytest.skip("BLOCKED: TC-TAPI-2 ต้องรีสตาร์ต web ท้ายรอบ · รันด้วย SS_RUN_TAPI2=1 pytest test/e2e/test_access.py -k tapi_2")
    if not shutil.which(COMPOSE_BASE[0]) or not COMPOSE_FILE.is_file():
        pytest.skip(f"BLOCKED: ไม่มีคำสั่ง {COMPOSE_BASE[0]} หรือไม่พบ {COMPOSE_FILE}")
    override = tmp_path / "tapi2.override.yml"
    override.write_text('services:\n  web:\n    environment:\n      ENABLE_TEST_API: "0"\n', encoding="utf-8")
    key = {"X-Test-Key": api.test_key}
    data: list[tuple[str, Any]] = [("BUG_MODE ของ shell", os.environ.get("BUG_MODE", "(ไม่ตั้ง → 0)"))]
    r_reset = r_disp = r_back = None
    try:
        p = _compose("up", "-d", "--force-recreate", "--no-deps", "web", files=[COMPOSE_FILE, override])
        data.append(("compose up (ENABLE_TEST_API=0)", f"rc={p.returncode} {p.stderr.decode('utf-8', 'replace')[-200:]}"))
        assert p.returncode == 0, f"รีสตาร์ต web ด้วย ENABLE_TEST_API=0 ไม่ได้: {p.stderr[-300:]!r}"
        assert _wait_health(base_url), "web ไม่กลับมาตอบ /api/health ภายใน 180 วินาที (ENABLE_TEST_API=0)"
        r_reset = api.post("/api/test/reset", json_body={}, headers=key)
        r_disp = api.post("/api/test/dispatcher", json_body={"paused": True}, headers=key)
    finally:
        p2 = _compose("up", "-d", "--force-recreate", "--no-deps", "web")
        data.append(("compose up (คืนค่า .env เดิม)", f"rc={p2.returncode} {p2.stderr.decode('utf-8', 'replace')[-200:]}"))
        if p2.returncode == 0 and _wait_health(base_url):
            r_back = api.post("/api/test/reset", json_body={}, headers=key)
    _PRE.update(g12=False, g8=None)
    data += [("POST /api/test/reset (key ถูก · ปิด API)", f"{r_reset.status} {r_reset.text[:80]}" if r_reset else "-"),
             ('POST /api/test/dispatcher {"paused": true} (key ถูก · ปิด API)',
              f"{r_disp.status} {r_disp.text[:80]}" if r_disp else "-"),
             ("POST /api/test/reset หลังคืนค่า", f"{r_back.status} {r_back.text[:80]}" if r_back else "web ไม่กลับมา")]
    _card(evidence_card, page, "TC-TAPI-2 · ปิด API ทดสอบแล้วได้ 404", data, [
        ("reset → 404", bool(r_reset) and r_reset.status == 404),
        ("dispatcher → 404", bool(r_disp) and r_disp.status == 404),
        ("หลังคืนค่า reset → 200", bool(r_back) and r_back.status == 200)])
