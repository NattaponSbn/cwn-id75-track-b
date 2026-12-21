"""test_rules.py · ShopSnap (โจทย์ข้อ 4 · แทร็ก B) · กติกาสถานะ R1–R4 · ลำดับ G7 · Mock · คำตอบโมเดล + ล่าบั๊ก D5

ครอบ TC ใน test/TEST-PLAN.md ที่คอลัมน์ "ไฟล์สคริปต์" ชี้มาที่ไฟล์นี้ (1 ฟังก์ชัน/param ต่อ 1 รหัส · ไม่มีรหัสนอกแผน)
- หัวข้อ 2.1 (38 ข้อ): TC-R1-1…8 · TC-R2-1…7 · TC-R3-1…4 · TC-R4-1…7 · TC-PRI-1…6 · TC-MOCK-1…3 · TC-ANS-1…2 · TC-RULE-1
- หัวข้อ 2.9 (แผนชี้ทั้ง 4 ไฟล์ · สรุปไว้ที่ไฟล์นี้เพราะเรียงท้ายสุดตามชื่อเมื่อรัน `pytest test/e2e`): TC-BUG-1 · TC-BUG-2

ขั้นตอนตามแผน (หัวข้อ 1.4 · 1.8 ลำดับ 2 · หัวข้อ 2.1)
  PRE-R  : RESET → SUBMIT-UI(staff1, ชุด B-R1 27 ไฟล์ ปกติ ครั้งเดียว) → WAIT-FINAL (poll GET /api/results ด้วย reviewer1
           ทุก 1 วิ ≤ 60 วิ) → แต่ละ TC: staff1 เปิด /results → ROW(ไฟล์) → อ่าน data-status (ตัดสินจากแถวของตัวเองเท่านั้น)
  PRE-R4 : ต่อจาก PRE-R (ไม่ RESET) · SUBMIT-UI ทีละ 1 ไฟล์ต่อชุดตามลำดับรหัส → WAIT-FINAL → NEW-ROW (id ใหม่ 1 แถวพอดี)
           ชื่อไฟล์ที่อัปโหลดซ้ำกัน (kA_f90_d100.jpg) ต่างกันที่ขนาดพิกเซลจริง → แยกแถวด้วย id จาก /api/results
  ลำดับฟังก์ชันในไฟล์ = ลำดับรันในแผน: B-R1 (R1 R2 R3 PRI-1/3/4/5 MOCK ANS-1) → R4-1…7 → PRI-2 → PRI-6 → RULE-1 → ANS-2 → BUG
  ผลคาดหวังทุกข้อคัดจาก TEST-PLAN 2.1 (= REQUIREMENTS / โจทย์ 04 §5 §9 ของแทร็ก B) ไม่ได้อ่านจากโค้ดเว็บ
  TC-RULE-1 ใช้ oracle ของ conftest.expect_status (กติกา B: R1 conf ≥80 OK · 50–79 WARN · <50 ALERT · R2 L<20|>200 WARN
  · R3 Personal Care WARN · R4 S<50 INVALID · G7 INVALID > ALERT > WARN > OK)

testid/แอตทริบิวต์ที่ใช้ (ตรวจกับโค้ดจริง web/app/submit/page.tsx · web/components/ResultsTable.tsx แล้ว)
  /login : login-username · login-password · login-submit (ผ่าน conftest.login_ui)
  /submit: submit-files (input file multiple) · submit-urgent · submit-send · submit-error · ส่งสำเร็จ (201) หน้าไป /results
  /results: result-row + data-item · data-unit · data-urgent · data-status · data-original-status · data-seq · data-attempts
           · data-category · data-gender · data-colour · data-conf-pct · data-desc-len (ไม่มี data-id และไม่มีค่า S ในหน้า
           → S อ่านจาก imageShortSide ของ GET /api/results)
  API ทดสอบที่ใช้: POST /api/test/reset เท่านั้น (Dispatcher ทำงานปกติหลัง RESET) · การอ่านผลใช้ GET /api/results ของเว็บ

วิธีรัน (venv ที่มี playwright เช่น /tmp/e0venv/bin/python)
  รอบปกติ   : BASE_URL=http://localhost:3430 python -m pytest test/e2e/test_rules.py
  ล่าบั๊ก D5 : (เว็บเปิดด้วย BUG_MODE=1) BUG_MODE=1 EVIDENCE_DIR=test/evidence/bughunt RESULTS_RESET=1 python -m pytest test/e2e
             → TC-BUG-1 อ่าน EVIDENCE_DIR/results.jsonl ของรอบนี้ เทียบกับรอบปกติ (BASELINE_RESULTS ค่าเริ่ม
               test/evidence/gif/results.jsonl) แล้วเขียน EVIDENCE_DIR/bug-summary.json
  กลับปกติ  : (เว็บกลับ BUG_MODE=0) BUG_MODE=0 RESULTS_RESET=1 python -m pytest test/e2e
             → TC-BUG-2 อ่าน test/evidence/bughunt/bug-summary.json (หรือ env BUGHUNT_SUMMARY)
  TC-ANS-2 ใช้ซอร์ส $SS_APP_DIR/ai/common/hw.py (ค่าเริ่ม /workspace/plans/shopsnap/app) ผ่าน `python -I` แยกโปรเซส
"""
from __future__ import annotations

import json
import math
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import expect


def _load_conftest():
    """โมดูล conftest ตัวที่ pytest โหลดไว้แล้ว (ต้องเป็นตัวเดียวกัน เพราะ snap() ใช้ตัวแปร _CURRENT ของโมดูลนั้น)"""
    want = Path(__file__).resolve().parent / "conftest.py"
    for mod in list(sys.modules.values()):
        f = getattr(mod, "__file__", None)
        if f and Path(f).resolve() == want:
            return mod
    import conftest  # noqa: PLC0415  (สำรอง: import-mode=prepend)
    return conftest


cc = _load_conftest()

# เวลาเริ่มของรอบ (โมดูลถูก import ตอน collect ก่อนเทสต์ใดรัน) · ใช้แยกผลรอบนี้ออกจากรอบก่อนใน results.jsonl
_SESSION_T0 = datetime.now(timezone.utc).replace(microsecond=0)

STAFF = "staff1"                 # PRE-R / PRE-R4 ส่งด้วย staff1 (หน่วย U1)
STAFF_UNIT = "U1"
ROW_TIMEOUT_MS = 15_000          # รอแถว/ค่าใน /results (ตารางรีเฟรชทุก 2 วิ)
WAIT_FINAL_S = 60                # WAIT-FINAL: ≤ 60 วินาทีต่อ ≤ 30 รายการ (แผน 1.4)
POLL_S = 1.0                     # WAIT-FINAL poll ทุก 1 วินาที (แผน 1.4)
FINAL = {"OK", "WARN", "ALERT", "INVALID", "ERROR"}
PENDING = {"QUEUED", "PROCESSING"}
FINAL_RE = re.compile(r"^(OK|WARN|ALERT|INVALID|ERROR)$")
SS_APP_DIR = Path(os.environ.get("SS_APP_DIR") or "/workspace/plans/shopsnap/app")

# ---------------------------------------------------------------- ชุด B-R1 (TEST-PLAN 2.1 · 1.5) · (รหัส, ไฟล์, data-status ที่คาด)
R1 = [
    ("TC-R1-1", "kA_f49_d100.jpg", "ALERT"),   # conf 49 < 50
    ("TC-R1-2", "kA_f50_d100.jpg", "WARN"),    # conf 50 = เส้น 50
    ("TC-R1-3", "kA_f51_d100.jpg", "WARN"),    # conf 51
    ("TC-R1-4", "kA_f79_d100.jpg", "WARN"),    # conf 79 < 80
    ("TC-R1-5", "kA_f80_d100.jpg", "OK"),      # conf 80 = เส้น 80
    ("TC-R1-6", "kA_f81_d100.jpg", "OK"),      # conf 81
    ("TC-R1-7", "kA_f0_d100.jpg", "ALERT"),    # สุดขอบล่าง 0
    ("TC-R1-8", "kA_f100_d100.jpg", "OK"),     # สุดขอบบน 100
]
R2 = [
    ("TC-R2-1", "kA_f90_d19.jpg", "WARN"),     # L 19 < 20
    ("TC-R2-2", "kA_f90_d20.jpg", "OK"),       # L 20 = เส้น
    ("TC-R2-3", "kA_f90_d21.jpg", "OK"),       # L 21
    ("TC-R2-4", "kA_f90_d199.jpg", "OK"),      # L 199
    ("TC-R2-5", "kA_f90_d200.jpg", "OK"),      # L 200 = เส้น
    ("TC-R2-6", "kA_f90_d201.jpg", "WARN"),    # L 201 > 200
    ("TC-R2-7", "kA_f90_d0.jpg", "WARN"),      # คำบรรยายว่าง
]
R3 = [
    ("TC-R3-1", "kP_f90_d100.jpg", "WARN"),    # Personal Care
    ("TC-R3-2", "kA_f90_d100.jpg", "OK"),      # Apparel
    ("TC-R3-3", "kC_f90_d100.jpg", "OK"),      # Accessories
    ("TC-R3-4", "kF_f90_d100.jpg", "OK"),      # Footwear
]
PRI_BR = [  # G7 ที่ไม่เกี่ยว R4 (อยู่ในชุด B-R1)
    ("TC-PRI-1", "kP_f40_d100.jpg", "ALERT"),  # R1 ALERT + R3 WARN
    ("TC-PRI-3", "kP_f90_d19.jpg", "WARN"),    # R2 WARN + R3 WARN
    ("TC-PRI-4", "kA_f60_d201.jpg", "WARN"),   # R1 WARN + R2 WARN
    ("TC-PRI-5", "kA_f49_d19.jpg", "ALERT"),   # R1 ALERT + R2 WARN
]
MOCK = [
    ("TC-MOCK-1", "shirt.jpg", "OK"),          # ไม่ตรงรูปแบบ → ค่าตั้งต้น kA_f90_d100
    ("TC-MOCK-2", "kA_f90_d100_a.jpg", "OK"),  # มีข้อความต่อท้าย → อ่านเป็น kA_f90_d100
    ("TC-MOCK-3", "kA_f90_d100.png", "OK"),    # PNG 60 × 80 ผลเท่ากับ JPG
]
ANS1_FILE = "kP_f62_d14.jpg"
ANS1_EXPECT = {"category": "Personal Care", "gender": "Unisex", "colour": "Black",
               "confPct": 62, "descLen": 14, "status": "WARN"}       # R1 + R2 + R3 ล้วน WARN
# ค่า (f, d) ที่ mock ต้องตอบของไฟล์ที่ชื่อไม่บอกตรง ๆ (แผน TC-ANS-1)
ANS1_DEFAULT_FD = {"shirt.jpg": (90, 100), "kA_f90_d100_a.jpg": (90, 100)}

BR1_FILES = [f for _, f, _ in R1 + R2 + R3 + PRI_BR + MOCK] + [ANS1_FILE]
assert len(BR1_FILES) == 27 and len(set(BR1_FILES)) == 27, "ชุด B-R1 ต้องมี 27 ไฟล์ไม่ซ้ำกัน (≤ 30 ตาม G1)"

# ---------------------------------------------------------------- ชุด R4 (ส่งทีละไฟล์) · (รหัส, ไฟล์ตาม TEST-DATA, S ที่คาด, data-status ที่คาด)
R4 = [
    ("TC-R4-1", "s49/kA_f90_d100.jpg", 49, "INVALID"),     # 49 × 80
    ("TC-R4-2", "s50/kA_f90_d100.jpg", 50, "OK"),          # 50 × 80
    ("TC-R4-3", "s51/kA_f90_d100.jpg", 51, "OK"),          # 51 × 80
    ("TC-R4-4", "s49l/kA_f90_d100.jpg", 49, "INVALID"),    # 80 × 49 (แนวนอน)
    ("TC-R4-5", "s50l/kA_f90_d100.jpg", 50, "OK"),         # 80 × 50 (แนวนอน)
    ("TC-R4-6", "s49/kA_f90_d100.png", 49, "INVALID"),     # PNG 49 × 80
    ("TC-R4-7", "prog49/kA_f90_d100.jpg", 49, "INVALID"),  # JPEG progressive 49 × 80
]
PRI_R4 = [
    ("TC-PRI-2", "s49/kA_f40_d100.jpg", 49, "INVALID"),    # R1 ALERT + R4 INVALID
    ("TC-PRI-6", "s49/kP_f40_d19.jpg", 49, "INVALID"),     # R1 + R2 + R3 + R4 พร้อมกัน
]
R4_ALL = [c[0] for c in R4 + PRI_R4]
RULE1_ROWS = len(BR1_FILES) + len(R4_ALL)                   # 27 + 9 = 36

# สถานะร่วมของโมดูล: id ของแถวใหม่จากชุด R4 ที่ส่งในรอบนี้ (TC-RULE-1 ต้องรันต่อจาก TC-PRI-6)
STATE: dict[str, Any] = {"r4_ids": {}}


def _params(cases):
    return [pytest.param(*c, id=c[0], marks=pytest.mark.tc(c[0])) for c in cases]


# ---------------------------------------------------------------- ตัวช่วยทั่วไป
def _rows(api, cookie: str) -> list[dict]:
    r = api.get("/api/results", cookie=cookie, timeout=15)
    assert r.status == 200, f"GET /api/results ตอบ {r.status}: {r.text[:200]}"
    return r.json().get("rows", [])


def _wait_final(api, rv_cookie: str, done, timeout: float = WAIT_FINAL_S) -> tuple[list[dict], str | None]:
    """WAIT-FINAL: poll GET /api/results (reviewer1) ทุก 1 วินาที จน done(rows) เป็นจริงและไม่มีแถว QUEUED/PROCESSING
    คืน (rows ล่าสุด, ข้อความเมื่อหมดเวลา) · ไม่ raise เพื่อให้แต่ละ TC ตัดสินจากแถวของตัวเอง"""
    deadline = time.monotonic() + timeout
    rows: list[dict] = []
    last = ""
    while True:
        r = api.get("/api/results", cookie=rv_cookie, timeout=15)
        if r.status == 200:
            rows = r.json().get("rows", [])
            pending = [x["filename"] for x in rows if x.get("status") in PENDING]
            ok, why = done(rows)
            if ok and not pending:
                return rows, None
            last = f"{why} · ค้าง QUEUED/PROCESSING {len(pending)} แถว"
        else:
            last = f"/api/results ตอบ {r.status}"
        if time.monotonic() >= deadline:
            return rows, f"WAIT-FINAL เกิน {timeout:.0f} วินาที: {last}"
        time.sleep(POLL_S)


def _cookie_header(ctx_cookies: list[dict]) -> str:
    for c in ctx_cookies:
        if c.get("name") == "cc_session" and c.get("value"):
            return f"cc_session={c['value']}"
    raise AssertionError("ไม่พบ cookie cc_session หลังล็อกอินผ่าน UI")


def _submit_ui(page, paths: list[Path], label: str) -> None:
    """SUBMIT-UI ส่วนหลังล็อกอิน: /submit → submit-files → ไม่ติ๊ก submit-urgent → submit-send → ต้องไป /results (201)
    ไม่สำเร็จ = AssertionError พร้อมข้อความใน submit-error"""
    cc._goto(page, cc.BASE_URL, "/submit", f"SUBMIT-UI · {label}")
    files = page.get_by_test_id("submit-files")
    files.set_input_files([str(p) for p in paths])
    urgent = page.get_by_test_id("submit-urgent")
    if urgent.is_checked():
        urgent.uncheck()
    expect(urgent).not_to_be_checked()
    n_sel = files.evaluate("el => el.files.length")
    assert n_sel == len(paths), f"เลือกไฟล์ได้ {n_sel} จาก {len(paths)}"
    cc.snap(page, f"เลือก {n_sel} ไฟล์ · ปกติ · {label}", highlight=files)
    page.get_by_test_id("submit-send").click()
    try:
        page.wait_for_url("**/results", timeout=30_000)
    except Exception:
        err = page.get_by_test_id("submit-error")
        text = err.inner_text() if err.is_visible() else "(ไม่มีข้อความ)"
        cc.snap(page, f"ส่งไม่สำเร็จ · {label}", highlight=err)
        raise AssertionError(f"SUBMIT-UI ไม่สำเร็จ ({label}) · submit-error: {text}")
    cc.snap(page, f"ส่งสำเร็จ → /results · {label}")


def _ui_row(page, api, staff_cookie: str, item_id: str, filename: str):
    """ROW(ไฟล์) ที่ตรงกับ id: /results เรียงใหม่อยู่บน (enqueue_no DESC) เหมือน GET /api/results ของ staff1
    → หาลำดับของ id ในแถวชื่อเดียวกันแล้วใช้ .nth() (ไฟล์ชื่อซ้ำของชุด R4 แยกกันได้ · ชื่อไม่ซ้ำ = แถวเดียว)"""
    same = [r for r in _rows(api, staff_cookie) if r.get("filename") == filename]
    ids = [r.get("id") for r in same]
    assert item_id in ids, f"staff1 มองไม่เห็นแถว id={item_id} ({filename}) ใน GET /api/results"
    loc = page.locator(f'[data-testid="result-row"][data-item="{filename}"]')
    expect(loc).to_have_count(len(same), timeout=ROW_TIMEOUT_MS)
    return loc.nth(ids.index(item_id))


def _check_ui_status(page, snap, note, row, filename: str, expected: str) -> str:
    """รอให้ data-status เป็นสถานะสุดท้าย (auto-wait · ตารางรีเฟรชทุก 2 วิ) แล้วเทียบกับที่คาด"""
    expect(row).to_have_attribute("data-item", filename)
    expect(row).to_have_attribute("data-unit", STAFF_UNIT)
    try:
        expect(row).to_have_attribute("data-status", FINAL_RE, timeout=ROW_TIMEOUT_MS)
    except AssertionError:
        pass  # ค้างไม่จบ: อ่านค่าปัจจุบันไปรายงานด้านล่าง
    actual = row.get_attribute("data-status") or ""
    note(f"{filename}: data-status={actual!r} (คาด {expected})")
    snap(page, f"{filename} → data-status={actual} (คาด {expected})", highlight=row)
    assert actual == expected, f"{filename}: data-status={actual!r} คาด {expected!r}"
    return actual


# ---------------------------------------------------------------- PRE-R: ชุด B-R1 ครั้งเดียวต่อโมดูล
def _new_context(browser):
    ctx = browser.new_context(base_url=cc.BASE_URL, viewport=cc.VIEWPORT, locale="th-TH",
                              timezone_id="Asia/Bangkok", accept_downloads=True)
    ctx.set_default_timeout(15_000)
    return ctx


@pytest.fixture(scope="module")
def br1(browser, tmp_path_factory):
    """PRE-R: RESET → SUBMIT-UI(staff1, ชุด B-R1 27 ไฟล์ ไม่ติ๊กด่วน) → WAIT-FINAL
    คืน {'cookies', 'staff_cookie', 'rv_cookie', 'rows' (ไฟล์ → แถว API), 'wait_error', 'frames'}
    ล้มตรงนี้ (ระบบไม่พร้อม · RESET · ล็อกอิน · ส่งไม่ผ่าน) = ทุก TC ที่ใช้ชุดนี้เป็น BLOCKED (setup error)"""
    api = cc.Api(cc.BASE_URL, cc.TEST_KEY)
    health = api.health()
    assert health.status == 200, f"/api/health ตอบ {health.status} (ระบบไม่พร้อม)"
    api.reset()
    STATE["r4_ids"].clear()

    fdir = tmp_path_factory.mktemp("br1_files")
    paths = [cc.write_image(fdir, name) for name in BR1_FILES]   # .jpg = JPEG 60×80 · .png = PNG 60×80
    for p in paths:
        assert cc.read_short_side(p.read_bytes()) == 60, f"{p.name}: ไฟล์ทดสอบอ่านด้านสั้นได้ไม่ใช่ 60 px"

    shared = cc.Recorder("B-R1", tmp_path_factory.mktemp("br1_frames"))
    prev, cc._CURRENT = cc._CURRENT, shared
    ctx = _new_context(browser)
    try:
        page = ctx.new_page()
        cc.login_ui(page, cc.BASE_URL, STAFF)
        _submit_ui(page, paths, f"ชุด B-R1 {len(paths)} ไฟล์")
        staff_cookie = _cookie_header(ctx.cookies())
        rv_cookie = api.session("reviewer1")

        def done(rows):
            have = {r["filename"] for r in rows}
            missing = [f for f in BR1_FILES if f not in have]
            return not missing, f"ยังไม่มีแถว {len(missing)} ไฟล์"

        rows, wait_error = _wait_final(api, rv_cookie, done)
        by_file = {r["filename"]: r for r in rows if r.get("filename") in BR1_FILES}
        page.reload(wait_until="domcontentloaded")
        expect(page.get_by_test_id("result-row").first).to_be_visible(timeout=ROW_TIMEOUT_MS)
        cc.snap(page, "หลัง WAIT-FINAL" + (f" · {wait_error}" if wait_error else f" · ครบ {len(by_file)} แถว"))
        cookies = ctx.cookies()
    finally:
        cc._CURRENT = prev
        ctx.close()
    return {"cookies": cookies, "staff_cookie": staff_cookie, "rv_cookie": rv_cookie, "rows": by_file,
            "all_rows": rows, "wait_error": wait_error, "frames": list(shared.frames[-3:])}


def _check_br1(page, goto, snap, note, api, br1, rec, filename: str, expected: str):
    """staff1 เปิด /results (cookie จากขั้นส่ง) → ROW(ไฟล์) ของชุด B-R1 → data-status"""
    rec.frames.extend(br1["frames"])                # หน้า GIF: หลักฐานขั้นส่งชุด B-R1
    if br1["wait_error"]:
        note(br1["wait_error"])
    item = br1["rows"].get(filename)
    assert item is not None, f"ไม่มีแถวของ {filename} หลังส่งชุด B-R1 ({br1['wait_error'] or 'ไม่ทราบสาเหตุ'})"
    page.context.add_cookies(br1["cookies"])
    goto("/results", label=f"staff1 เปิด /results · ROW({filename})")
    row = _ui_row(page, api, br1["staff_cookie"], item["id"], filename)
    _check_ui_status(page, snap, note, row, filename, expected)
    return row


# ---------------------------------------------------------------- 2.1 R1 · R2 · R3 · G7 (ไม่มี R4) · Mock (ชุด B-R1 · UI)
@pytest.mark.parametrize("tc,filename,expected", _params(R1))
def test_r1_conf_pct(page, goto, snap, note, api, br1, _gif_recorder, tc, filename, expected):
    """R1 conf_pct: < 50 ALERT · 50–79 WARN · ≥ 80 OK · ค่าขอบ 49/50/51 · 79/80/81 · 0 · 100"""
    _check_br1(page, goto, snap, note, api, br1, _gif_recorder, filename, expected)


@pytest.mark.parametrize("tc,filename,expected", _params(R2))
def test_r2_desc_len(page, goto, snap, note, api, br1, _gif_recorder, tc, filename, expected):
    """R2 ความยาวคำบรรยาย L < 20 หรือ > 200 → WARN · ค่าขอบ 19/20/21 · 199/200/201 · 0"""
    _check_br1(page, goto, snap, note, api, br1, _gif_recorder, filename, expected)


@pytest.mark.parametrize("tc,filename,expected", _params(R3))
def test_r3_category(page, goto, snap, note, api, br1, _gif_recorder, tc, filename, expected):
    """R3 หมวด Personal Care → WARN · Apparel / Accessories / Footwear → OK"""
    _check_br1(page, goto, snap, note, api, br1, _gif_recorder, filename, expected)


@pytest.mark.parametrize("tc,filename,expected", _params(PRI_BR))
def test_g7_priority(page, goto, snap, note, api, br1, _gif_recorder, tc, filename, expected):
    """G7 หลายกติกาชนกัน (R1 · R2 · R3) → เอาสถานะที่แย่สุด INVALID > ALERT > WARN > OK"""
    _check_br1(page, goto, snap, note, api, br1, _gif_recorder, filename, expected)


@pytest.mark.parametrize("tc,filename,expected", _params(MOCK))
def test_mock_filename(page, goto, snap, note, api, br1, _gif_recorder, tc, filename, expected):
    """Mock: ชื่อ k<A|P|C|F>_f<conf>_d<len>[ข้อความต่อท้าย] · ไม่ตรงรูปแบบ = kA_f90_d100 · PNG เท่ากับ JPG"""
    row = _check_br1(page, goto, snap, note, api, br1, _gif_recorder, filename, expected)
    # ค่าเสริมจากแถวเดียวกัน (บันทึกเป็นหลักฐาน ไม่ใช่ผลคาดหวังของแผน)
    note(f"{filename}: data-category={row.get_attribute('data-category')!r} · "
         f"data-conf-pct={row.get_attribute('data-conf-pct')!r} · data-desc-len={row.get_attribute('data-desc-len')!r}")


# ---------------------------------------------------------------- TC-ANS-1 (API) ช่อง answer ที่เว็บเก็บ
@pytest.mark.tc("TC-ANS-1")
def test_ans_1_answer_fields(page, evidence_card, note, api, br1, _gif_recorder):
    """GET /api/results (reviewer1) → แถว kP_f62_d14.jpg ช่อง answer ครบ + ทุกแถว B-R1 confPct = f และ descLen = d"""
    _gif_recorder.frames.extend(br1["frames"])
    rows = {r["id"]: r for r in _rows(api, br1["rv_cookie"])}
    mism: list[str] = []
    seen: dict[str, Any] = {}
    target = br1["rows"].get(ANS1_FILE)
    assert target is not None, f"ไม่มีแถว {ANS1_FILE} ในชุด B-R1"
    t = rows.get(target["id"], {})
    got = {k: t.get(k) for k in ANS1_EXPECT}
    for k, v in ANS1_EXPECT.items():
        if got[k] != v:
            mism.append(f"{ANS1_FILE}.{k}={got[k]!r} คาด {v!r}")
    for fname in BR1_FILES:
        item = br1["rows"].get(fname)
        if item is None:
            mism.append(f"{fname}: ไม่มีแถว")
            continue
        r = rows.get(item["id"], {})
        _, f, d = cc.parse_mock_name(fname)
        f, d = ANS1_DEFAULT_FD.get(fname, (f, d))
        seen[fname] = f"{r.get('confPct')}/{r.get('descLen')} (คาด {f}/{d})"
        if r.get("confPct") != f or r.get("descLen") != d:
            mism.append(f"{fname}: confPct/descLen = {r.get('confPct')!r}/{r.get('descLen')!r} คาด {f}/{d}")
    note(f"{ANS1_FILE}: {got}")
    if mism:
        note("ไม่ตรง: " + " ; ".join(mism))
    evidence_card(page, "TC-ANS-1 · GET /api/results (reviewer1) · ช่อง answer",
                  [("แถว " + ANS1_FILE, got), ("คาด", ANS1_EXPECT), ("confPct/descLen ทุกแถว B-R1", seen),
                   ("ไม่ตรง", mism or "-")], "FAIL" if mism else "PASS")
    assert not mism, "; ".join(mism)


# ---------------------------------------------------------------- PRE-R4: ชุด R4 + G7 ที่มี R4 (ส่งทีละไฟล์ · UI)
def _r4_bytes(rel: str) -> bytes:
    """ไบต์ของไฟล์ชุด R4 · prog49/ = JPEG แบบ progressive 49 × 80 (conftest ไม่มีโฟลเดอร์นี้) · อื่น ๆ ใช้ conftest.td_bytes"""
    if not rel.startswith("prog49/"):
        return cc.td_bytes(rel)
    w, h = 49, 80
    if cc.HAVE_PIL:
        import io  # noqa: PLC0415
        from PIL import Image  # noqa: PLC0415
        im = Image.new("RGB", (w, h))
        px = im.load()
        for x in range(w):
            for y in range(h):
                px[x, y] = ((x * 5) % 256, (y * 3) % 256, ((x + y) * 2) % 256)   # ลายเดียวกับ TEST-DATA §16
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=90, progressive=True)
        return buf.getvalue()
    pytest.skip("ไม่มี Pillow จึงสร้าง JPEG แบบ progressive จริงไม่ได้ (TC-R4-7)")


def _run_r4(page, login, snap, note, api, br1, make_image, tc: str, rel: str, short: int, expected: str,
            check_short: bool):
    filename = Path(rel).name
    data = _r4_bytes(rel)
    s = cc.read_short_side(data)
    assert s == short, f"สคริปต์สร้างไฟล์ผิด: {rel} อ่านด้านสั้นได้ {s} px คาด {short}"
    if rel.startswith("prog49/"):
        assert b"\xff\xc2" in data, "สคริปต์สร้างไฟล์ผิด: prog49 ไม่มี SOF2 (ไม่ใช่ progressive)"
    path = make_image(rel, data=data)
    note(f"ไฟล์ {rel} · {len(data)} ไบต์ · ด้านสั้นจาก header = {s} px · อัปโหลดชื่อ {filename}")

    rv = br1["rv_cookie"]
    before = {r["id"] for r in _rows(api, rv)}
    login(STAFF)
    _submit_ui(page, [path], f"{tc} · {rel}")

    def done(rows):
        new = [r for r in rows if r["id"] not in before]
        return len(new) >= 1, f"ยังไม่มีแถวใหม่ ({len(new)})"

    rows, wait_error = _wait_final(api, rv, done)
    if wait_error:
        note(wait_error)
    new = [r for r in rows if r["id"] not in before]
    assert len(new) == 1, f"NEW-ROW ต้องมี 1 แถวพอดี ได้ {len(new)}: {[r.get('filename') for r in new]}"
    item = new[0]
    STATE["r4_ids"][tc] = item["id"]
    note(f"NEW-ROW id={item['id']} · API status={item.get('status')!r} · imageShortSide={item.get('imageShortSide')!r}")

    page.reload(wait_until="domcontentloaded")
    row = _ui_row(page, api, br1["staff_cookie"], item["id"], filename)
    _check_ui_status(page, snap, note, row, filename, expected)
    if check_short:
        assert item.get("imageShortSide") == short, \
            f"API imageShortSide={item.get('imageShortSide')!r} คาด {short} ({rel})"


@pytest.mark.parametrize("tc,rel,short,expected", _params(R4))
def test_r4_short_side(page, login, snap, note, api, br1, make_image, tc, rel, short, expected):
    """R4 ด้านสั้นของภาพจริง S < 50 px → INVALID · ค่าขอบ 49/50/51 · แนวนอน · PNG · JPEG progressive
    + API imageShortSide = S ที่อ่านจากไฟล์ (ชื่อไฟล์ไม่บอก S)"""
    _run_r4(page, login, snap, note, api, br1, make_image, tc, rel, short, expected, check_short=True)


@pytest.mark.parametrize("tc,rel,short,expected", _params(PRI_R4))
def test_g7_priority_r4(page, login, snap, note, api, br1, make_image, tc, rel, short, expected):
    """G7 เมื่อ R4 ชนกติกาอื่น → INVALID มาก่อน ALERT/WARN"""
    _run_r4(page, login, snap, note, api, br1, make_image, tc, rel, short, expected, check_short=False)


# ---------------------------------------------------------------- TC-RULE-1 (API) สถานะคำนวณซ้ำได้ทุกแถว
def _oracle(row: dict) -> str | None:
    """ตารางตัดสินรวม REQUIREMENTS §2.2 (กติกา B) จากค่าที่เว็บเก็บไว้ · คำนวณไม่ได้ = None"""
    s = row.get("imageShortSide")
    if not isinstance(s, (int, float)) or isinstance(s, bool) or not math.isfinite(s):
        return None
    if s < cc.MIN_SHORT_SIDE:
        return "INVALID"
    conf, dlen, cat = row.get("confPct"), row.get("descLen"), row.get("category")
    if conf is None or dlen is None or cat is None:
        return None
    kind = cc.LABEL_CHECK_KIND if str(cat).strip().lower() == "personal care" else "A"
    return cc.expect_status(int(conf), int(dlen), kind, int(s), int(s))


@pytest.mark.tc("TC-RULE-1")
def test_rule_1_recompute(page, evidence_card, note, api, br1, _gif_recorder):
    """ต่อจาก TC-PRI-6: ทุกแถวที่ไม่ใช่ ERROR → oracle(confPct, descLen, category, imageShortSide) = originalStatus = status
    · ไม่มีแถว QUEUED/PROCESSING ค้าง · 36 แถว (27 + 9)"""
    missing = [tc for tc in R4_ALL if tc not in STATE["r4_ids"]]
    if missing:
        pytest.skip(f"ต้องรันต่อจากชุด R4 ทั้งหมด (ยังไม่ได้ส่ง {missing}) · รันทั้งไฟล์ตามลำดับ")
    rows = _rows(api, br1["rv_cookie"])
    pending = [r["filename"] for r in rows if r.get("status") in PENDING]
    mism, table = [], []
    n_error = 0
    for r in rows:
        if r.get("status") == "ERROR":
            n_error += 1
            continue
        o = _oracle(r)
        table.append(f"{r['filename']} S={r.get('imageShortSide')} conf={r.get('confPct')} L={r.get('descLen')} "
                     f"cat={r.get('category')} → oracle={o} orig={r.get('originalStatus')} status={r.get('status')}")
        if o is None or not (o == r.get("originalStatus") == r.get("status")):
            mism.append(table[-1])
    note(f"แถวทั้งหมด {len(rows)} (คาด {RULE1_ROWS}) · ERROR {n_error} · ค้าง {len(pending)} · ไม่ตรง {len(mism)}")
    if mism:
        note("ไม่ตรง: " + " ; ".join(mism[:10]))
    ok = not mism and not pending and len(rows) == RULE1_ROWS
    evidence_card(page, "TC-RULE-1 · GET /api/results (reviewer1) · oracle = originalStatus = status",
                  [("จำนวนแถว", f"{len(rows)} (คาด {RULE1_ROWS})"), ("QUEUED/PROCESSING ค้าง", pending or "-"),
                   ("ERROR (ไม่คำนวณ)", n_error), ("ไม่ตรง", mism or "-"), ("ทุกแถว", "\n".join(table))],
                  "PASS" if ok else "FAIL")
    assert not pending, f"มีแถวค้าง QUEUED/PROCESSING: {pending}"
    assert not mism, f"oracle/originalStatus/status ไม่ตรง {len(mism)} แถว: {mism[:5]}"
    assert len(rows) == RULE1_ROWS, f"จำนวนแถว {len(rows)} คาด {RULE1_ROWS} (27 + 9)"


# ---------------------------------------------------------------- TC-ANS-2 (ไม่ใช้เว็บ) สูตร conf_pct / desc_len ของ ai/common/hw.py
_ANS2_RUNNER = r"""
import importlib.util, json, sys
spec = importlib.util.spec_from_file_location("hw_under_test", sys.argv[1])
hw = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = hw
spec.loader.exec_module(hw)
vec = json.load(sys.stdin)
out = {"conf": [], "desc": []}
for lps in vec["conf"]:
    out["conf"].append(hw.conf_pct_from_logprobs(lps))
for raw in vec["desc"]:
    a = hw.answer_from_raw(raw)
    out["desc"].append(None if a is None else a.get("desc_len"))
print(json.dumps(out))
"""
OTHER_LP = -3.0      # logprob ของ token นอกค่า category (ถ้าถูกนับรวม ผลจะผิดชัดเจน)


def _vllm_logprobs(cat_lps: list[float], category: str = "Apparel", description: str = "x") -> list[dict]:
    """logprobs เต็มของคำตอบแบบ vLLM ([{token, logprob}]) · ค่า category แบ่งเป็น len(cat_lps) token"""
    n = len(cat_lps)
    cut = [round(i * len(category) / n) for i in range(n + 1)]
    pieces = [category[cut[i]:cut[i + 1]] for i in range(n)]
    tail = json.dumps({"gender": "Unisex", "colour": "Black", "description": description}, ensure_ascii=False)
    toks = [{"token": '{"', "logprob": OTHER_LP}, {"token": "category", "logprob": OTHER_LP},
            {"token": '": "', "logprob": OTHER_LP}]
    toks += [{"token": p, "logprob": lp} for p, lp in zip(pieces, cat_lps)]
    toks += [{"token": '", ' + tail[1:], "logprob": OTHER_LP}]
    return toks


# TEST-DATA §15.1 (Σ logprob ของ token ในค่า category → conf_pct) · §15.2 (description → desc_len)
ANS2_CONF = [
    ("-0.0310 + -0.0102 = -0.0412", [-0.0310, -0.0102], 95),
    ("ln(0.80)", [math.log(0.80)], 80),
    ("ln(0.795)", [math.log(0.795)], 79),
    ("ln(0.50)", [math.log(0.50)], 50),
    ("ln(0.495)", [math.log(0.495)], 49),
    ("0.0", [0.0], 100),
    ("-20.0", [-20.0], 0),
]
ANS2_DESC = [
    ("'  A blue shirt. '", "  A blue shirt. ", 13),
    ("''", "", 0),
    ("'   '", "   ", 0),
    ("'เสื้อยืดสีขาว'", "เสื้อยืดสีขาว", 13),
]


@pytest.mark.tc("TC-ANS-2")
def test_ans_2_python_formula(page, evidence_card, note):
    """python -I โหลด ai/common/hw.py → conf_pct_from_logprobs / answer_from_raw ด้วยเวกเตอร์ TEST-DATA §15.1–15.2"""
    hw = SS_APP_DIR / "ai" / "common" / "hw.py"
    if not hw.is_file():
        pytest.skip(f"ไม่มีซอร์ส {hw} (ตั้ง SS_APP_DIR)")
    assert len("เสื้อยืดสีขาว".strip()) == 13 and len("  A blue shirt. ".strip()) == 13   # ข้อมูลทดสอบถูกต้อง
    vec = {
        "conf": [_vllm_logprobs(lps) for _, lps, _ in ANS2_CONF],
        "desc": [{"text": json.dumps({"category": "Apparel", "gender": "Unisex", "colour": "Black",
                                      "description": d}, ensure_ascii=False),
                  "logprobs": _vllm_logprobs([0.0], description=d), "completion_tokens": 20}
                 for _, d, _ in ANS2_DESC],
    }
    p = subprocess.run([sys.executable, "-I", "-c", _ANS2_RUNNER, str(hw)], input=json.dumps(vec, ensure_ascii=False),
                       capture_output=True, text=True, timeout=60, cwd=str(Path(hw).anchor))
    assert p.returncode == 0, f"python -I โหลด hw.py ไม่ได้ (rc={p.returncode}): {p.stderr[-800:]}"
    out = json.loads(p.stdout.strip().splitlines()[-1])
    rows, mism = [], []
    for (label, _, want), got in zip(ANS2_CONF, out["conf"]):
        rows.append((f"conf_pct · Σ = {label}", f"{got} (คาด {want})"))
        if got != want:
            mism.append(f"conf_pct[{label}]={got!r} คาด {want}")
    for (label, _, want), got in zip(ANS2_DESC, out["desc"]):
        rows.append((f"desc_len · {label}", f"{got} (คาด {want})"))
        if got != want:
            mism.append(f"desc_len[{label}]={got!r} คาด {want}")
    note(f"conf_pct={out['conf']} · desc_len={out['desc']}")
    evidence_card(page, f"TC-ANS-2 · python -I {hw}", rows + [("ไม่ตรง", mism or "-")], "FAIL" if mism else "PASS")
    assert not mism, "; ".join(mism)


# ---------------------------------------------------------------- 2.9 ล่าบั๊ก D5 (TC-BUG-1 · TC-BUG-2) · สรุปจาก results.jsonl
GROUP_PREFIX = [("TC-R1-", "R1"), ("TC-R2-", "R2"), ("TC-R3-", "R3"), ("TC-R4-", "R4"), ("TC-PRI-", "G7"),
                ("TC-G3-", "G3"), ("TC-G4-", "G4"), ("TC-G5-", "G5"), ("TC-G6-", "G6")]
COUNTED = ["R1", "R2", "R3", "R4", "G3", "G4", "G5", "G6"]   # กติกาตามคอลัมน์ FR/BR ของ TC-BUG-1 (G7 แสดงประกอบ)
BUGHUNT_SUMMARY = Path(os.environ.get("BUGHUNT_SUMMARY")
                       or Path(__file__).resolve().parent.parent / "evidence" / "bughunt" / "bug-summary.json")
BASELINE_RESULTS = Path(os.environ.get("BASELINE_RESULTS")
                        or Path(__file__).resolve().parent.parent / "evidence" / "gif" / "results.jsonl")


def _group(tc: str) -> str | None:
    for prefix, g in GROUP_PREFIX:
        if tc.startswith(prefix):
            return g
    return None


def _read_results(path: Path, after: datetime | None = None, before: datetime | None = None) -> dict[str, dict]:
    """ผลราย TC ของกลุ่มกติกาจาก results.jsonl (กรองตามเวลา) · TC ซ้ำใช้แถวล่าสุด"""
    out: dict[str, dict] = {}
    if not path.exists():
        return out
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            row = json.loads(line)
            ts = datetime.fromisoformat(row["ts"].replace("Z", "+00:00"))
        except Exception:
            continue
        if (after and ts < after) or (before and ts >= before) or not _group(row.get("tc", "")):
            continue
        out[row["tc"]] = row
    return out


def _pending_later(request) -> list[str]:
    items = request.session.items
    idx = items.index(request.node)
    return [t for t in (cc.resolve_tc(it) for it in items[idx + 1:]) if _group(t)]


def _by_group(results: dict[str, dict]) -> dict[str, dict[str, list[str]]]:
    groups: dict[str, dict[str, list[str]]] = {}
    for tc, row in sorted(results.items()):
        g = groups.setdefault(_group(tc), {"PASS": [], "FAIL": [], "BLOCKED": []})
        g.setdefault(row.get("outcome", "BLOCKED"), []).append(tc)
    return groups


def _precheck(request, bug_mode: str) -> dict[str, dict]:
    env = os.environ.get("BUG_MODE")
    if env != bug_mode:
        pytest.skip(f"ต้องรันด้วย env BUG_MODE={bug_mode} (ตรงกับเว็บที่เปิดอยู่) · ตอนนี้ BUG_MODE={env!r}")
    later = _pending_later(request)
    if later:
        pytest.skip(f"ยังมี TC กลุ่มกติกาที่จะรันหลังจากนี้ {len(later)} ข้อ (เช่น {later[:3]}) · รันทั้งชุดให้ไฟล์นี้อยู่ท้าย")
    results = _read_results(cc.EVIDENCE_DIR / "results.jsonl", after=_SESSION_T0)
    if not results:
        pytest.skip(f"ไม่มีผล TC กลุ่ม R1–R4 · G7 · G3–G6 ของรอบนี้ใน {cc.EVIDENCE_DIR / 'results.jsonl'}")
    if all(r.get("outcome") == "BLOCKED" for r in results.values()):
        pytest.skip(f"TC กลุ่มกติกาของรอบนี้ BLOCKED ทั้งหมด {len(results)} ข้อ (ระบบไม่พร้อม)")
    return results


@pytest.mark.tc("TC-BUG-1")
def test_bug_1_bug_mode_caught(request, page, evidence_card, note):
    """BUG_MODE=1 แบบไม่ดูเฉลย: กติกาที่ "ล้มใหม่" เทียบกับรอบ BUG_MODE=0 ต้อง ≥ 2 จาก 3 กติกาที่ฝัง
    ล้มใหม่ = FAIL ในรอบนี้ และไม่ได้ FAIL ในรอบปกติ (BASELINE_RESULTS แถวก่อนเริ่มรอบนี้)
    ผลดิบเขียน EVIDENCE_DIR/bug-summary.json (ใช้เขียน test/BUG-HUNT.md และเป็นอินพุตของ TC-BUG-2)"""
    results = _precheck(request, "1")
    baseline = _read_results(BASELINE_RESULTS, before=_SESSION_T0)
    failed = sorted(tc for tc, r in results.items() if r.get("outcome") == "FAIL")
    pre_failed = sorted(tc for tc in failed if baseline.get(tc, {}).get("outcome") == "FAIL")
    new_failed = [tc for tc in failed if tc not in pre_failed]
    groups = _by_group(results)
    caught = [g for g in COUNTED if any(_group(tc) == g for tc in new_failed)]
    summary = {
        "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"), "base_url": cc.BASE_URL, "bug_mode": 1,
        "baseline": str(BASELINE_RESULTS) if baseline else None, "groups": groups,
        "caught_rules": caught, "caught_g7": any(_group(tc) == "G7" for tc in new_failed),
        "failed_tcs": failed, "new_failed_tcs": new_failed, "failed_in_baseline_too": pre_failed,
        "blocked_tcs": sorted(tc for tc, r in results.items() if r.get("outcome") == "BLOCKED"),
        "not_run_groups": [g for g in COUNTED if g not in groups],
    }
    out = cc.EVIDENCE_DIR / "bug-summary.json"
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    note(f"กติกาที่ล้มใหม่ {len(caught)}: {caught} · TC ล้มใหม่ {new_failed} · ล้มทั้งสองรอบ {pre_failed} · บันทึก {out}")
    if not baseline:
        note(f"ไม่มีผลรอบปกติใน {BASELINE_RESULTS} → นับทุก FAIL เป็นล้มใหม่")
    if summary["not_run_groups"]:
        note(f"กลุ่มที่ไม่มีผลในรอบนี้: {summary['not_run_groups']}")
    evidence_card(page, "TC-BUG-1 · BUG_MODE=1 · TC ที่ล้มใหม่แยกตามกติกา",
                  [("กติกาที่ล้มใหม่ (R1–R4 · G3–G6)", caught), ("G7", summary["caught_g7"]),
                   ("ล้มทั้งสองรอบ", pre_failed or "-")]
                  + [(g, {k: v for k, v in groups[g].items() if v}) for g in sorted(groups)]
                  + [("ไฟล์ผลดิบ", str(out))], "PASS" if len(caught) >= 2 else "FAIL")
    assert len(caught) >= 2, f"กติกาที่ล้มใหม่ {len(caught)} ({caught}) ต้อง ≥ 2 จาก 3"


@pytest.mark.tc("TC-BUG-2")
def test_bug_2_back_to_normal(request, page, evidence_card, note):
    """คืน BUG_MODE=0: TC ที่ล้มใน TC-BUG-1 ต้องกลับมา PASS ทั้งหมด · ผลบวกเท็จ (ล้มทั้งสองโหมด) = 0"""
    if not BUGHUNT_SUMMARY.exists():
        pytest.skip(f"ยังไม่มีผล TC-BUG-1 ({BUGHUNT_SUMMARY}) · ต้องรันรอบ BUG_MODE=1 ก่อน")
    results = _precheck(request, "0")
    prior = json.loads(BUGHUNT_SUMMARY.read_text(encoding="utf-8"))
    prior_failed = prior.get("failed_tcs", [])
    not_rerun = sorted(tc for tc in prior_failed if tc not in results)
    false_pos = sorted(tc for tc in prior_failed if tc in results and results[tc].get("outcome") != "PASS")
    other_bad = sorted(tc for tc, r in results.items() if r.get("outcome") != "PASS" and tc not in prior_failed)
    note(f"ล้มในรอบล่าบั๊ก {len(prior_failed)} · ยังไม่ PASS (ผลบวกเท็จ) {false_pos} · ไม่ได้รันซ้ำ {not_rerun}"
         f" · ข้ออื่นที่ไม่ PASS {other_bad}")
    ok = not false_pos and not not_rerun
    evidence_card(page, "TC-BUG-2 · BUG_MODE=0 · TC ที่ล้มใน TC-BUG-1 รันซ้ำ",
                  [("ล้มในรอบล่าบั๊ก", prior_failed or "-"), ("ผลบวกเท็จ (ยังไม่ PASS)", false_pos or "-"),
                   ("ไม่ได้รันซ้ำ", not_rerun or "-"), ("ข้ออื่นที่ไม่ PASS (ไม่ใช่เกณฑ์)", other_bad or "-")],
                  "PASS" if ok else "FAIL")
    assert not false_pos, f"ผลบวกเท็จ (ล้มทั้งสองโหมด): {false_pos}"
    assert not not_rerun, f"TC ที่ล้มในรอบล่าบั๊กไม่ได้รันซ้ำ: {not_rerun}"
