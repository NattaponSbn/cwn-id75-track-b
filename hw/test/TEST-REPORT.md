# TEST-REPORT · ShopSnap (โจทย์ข้อ 4 · แทร็ก B) · ระยะ D4

**โหมด:** `AI_MODE=mock` · `BUG_MODE=0` (ยกเว้น TC-BUG-1) · เว็บ: `docker compose -p ss-smoke` บนเครื่องผู้ทำ · `http://localhost:3430` · Chromium (Playwright python, headless) · วันที่รัน 21 ธ.ค. 2026

**ที่มาของผล:** `evidence/gif/results.jsonl` (hook ใน `test/e2e/conftest.py` เขียน 1 บรรทัดต่อ TC ไม่ได้พิมพ์มือ) · ล็อกรอบรัน `test/evidence/runs/` · GIF ต่อ TC ใน `evidence/gif/TC-*.gif`

## 1. สรุปผล

| รายการ | ค่า |
|---|---|
| Test Case ทั้งหมดในแผน | 141 |
| PASS | 139 |
| FAIL | 0 |
| BLOCKED | 2 (ดูหัวข้อ 4) |
| Must ผ่าน | 102/102 ที่รันได้ (BLOCKED 1) |
| Should ผ่าน | 34/35 |
| Could ผ่าน | 3/3 |
| รอบรันครบชุดสุดท้าย (BUG_MODE=0, 4 ไฟล์ + TC-BUG-2) | 135 passed · 6 skipped · 0 failed ใน 500 วินาที (ผลรวมในตารางนี้ประกอบจากรอบนี้ + TC-BUG-1 จากรอบ BUG_MODE=1 + TC-TAPI-2 ที่ต้องรันแยกเพราะรีสตาร์ต web) |
| GIF | 141 ไฟล์ · รวม 58.4 MB · ใหญ่สุด 1.19 MB (เพดาน 3 MB ต่อไฟล์ · 75 MB รวมตามแผน) |

## 2. เทียบ Exit Criteria (TEST-PLAN หัวข้อ 4)

| # | เกณฑ์ | ผลจริง | ผล |
|---|---|---|---|
| 1 | Must ผ่าน 100% ของข้อที่รันได้ | 102/102 | ✔ |
| 2 | Should ≥ 90% | 34/35 | ✔ |
| 3 | Could ≥ 60% | 3/3 | ✔ |
| 4 | ขั้นต่ำโจทย์ §9 22/22 PASS | 22/22 (R1-1…6 · R2-1…6 · R3-1…4 · R4-1…3 · PRI-1…2 · MOCK-1) | ✔ · (แผนมี R1-7/8 · R2-7 · R4-4…7 · PRI-3…6 · MOCK-2…4 เพิ่มเติมอีก ผ่านหมดเช่นกัน) |
| 5 | ค่าขอบกติกากลาง G1 G2 G3 G6 G8 G10 100% | G1 5/5 · G2 10/10 · G3 4/4 · G6 11/11 · G8 9/9 · เส้นแดง 75.0 (G10) อยู่ในกลุ่ม TC-RPT 15/15 (RPT-13/14 รันซ้ำช่วง 00:10–06:50 น. วันที่ 22 ธ.ค. 2026 แล้ว PASS) · นับทุก TC ของกลุ่ม ไม่ใช่เฉพาะ 18 ข้อตัวหนา | ✔ |
| 6 | ทุก TC มีผลและ GIF ≤ เพดาน (รวม ≤ 75 MB) | 141/141 มีผล · 141/141 มี GIF · รวม 58.4 MB · ใหญ่สุด 1.19 MB | ✔ |
| 7 | BLOCKED ≤ 5 และเป็นเหตุสภาพแวดล้อม | 2 (TC-QUAL-2 · TC-SRV-1 (ข) รอผล GPU) · TC-TAPI-2 รันแยกแล้ว PASS · TC-RPT-13/14 รันซ้ำ 22 ธ.ค. 00:11 น. (เวลาไทย) แล้ว PASS | ✔ (BLOCKED ที่เหลือเป็นเหตุ GPU เท่านั้น) |
| 8 | Defect เปิดค้าง Critical 0 · High 0 · Medium ≤ 2 | 0 / 0 / 0 (พบ 3 ข้อระหว่างรัน แก้และรันซ้ำผ่านแล้ว ดูหัวข้อ 3) | ✔ |
| 9 | FR 24/24 · BR 18/18 มี TC ที่ PASS ≥ 1 (FR-23/24 นับ BLOCKED ได้ แต่ TC-QUAL-1 ต้อง PASS) | FR 23/24 · BR 18/18 · **FR-24** มี TC เดียวคือ TC-SRV-1 ที่ส่วน (ก) ผ่านแต่ภาพรวม BLOCKED (ดูหัวข้อ 5) · TC-QUAL-1 PASS | ✔ ตามเงื่อนไขของแผน แต่ FR-24 ยังไม่มีหลักฐานผ่าน → ปิดหลังวัน GPU |
| 10 | จับบั๊ก D5 ≥ 2 จาก 3 · ผลบวกเท็จ 0 | จับได้ 3/3 (R1 · R4 · G6) · TC-BUG-2 PASS ผลบวกเท็จ 0 ดู `BUG-HUNT.md` | ✔ |
| 11 | ความนิ่ง: TC ที่ผลไม่คงที่ ≤ 2% | รันครบชุด 4 ครั้ง (`e2e-b1/b2/b3/normB`): ผลที่เปลี่ยนระหว่างรอบมาจากการแก้เว็บ/สคริปต์เท่านั้น ไม่พบ TC ที่ผลสลับเองโดยไม่แก้อะไร · แต่หลังแก้สุดท้ายมีรอบที่ผ่านครบเพียง 2 รอบติด (b3, normB) ไม่ครบ 3 รอบตามวิธีวัดของแผน | ✔ บางส่วน |
| 12 | 30 รายการ ≤ 60 วิ · ทั้งชุดหลัก ≤ 60 นาที | TC-G1-4: 2.3 วินาที · ทั้งชุด ~8 นาที 20 วินาที | ✔ |

**ข้อสรุปตาม Exit Criteria:** ผ่านตามตัวเลขทุกข้อ ยกเว้นที่ยังค้าง: TC-QUAL-2 (รอผลเทรน) · TC-SRV-1 (ข) (รอผล loadgen) ให้ถือเป็น *ยังไม่ปิดงานทดสอบ* จนรันซ้ำและอัปเดตไฟล์นี้

## 3. ข้อบกพร่องที่พบ (แยกเว็บผิด / แผนผิด / สคริปต์ผิด)

พบจากการรันชุดทดสอบ B ครั้งแรก (ผ่าน 110 · ล้ม 10 · BLOCKED 19) และรอบที่สอง (ผ่าน 132 · ล้ม 2 · BLOCKED 5) ทั้งหมดแก้แล้วและรันซ้ำผ่าน

| รหัส | TC ที่จับได้ | ประเภท | ความรุนแรง | สิ่งที่ผิด | การแก้ | สถานะ |
|---|---|---|---|---|---|---|
| DEF-1 | TC-G12-3 | **เว็บผิด** | Medium | `/results` ของ `admin1` ตอบ HTTP 200 พร้อมข้อความ "403" ในหน้า (ไม่ใช่ 403 จริง) | `web/app/results/page.tsx` เรียก `forbidden()` | แก้แล้ว · TC-G12-3 PASS |
| DEF-2 | TC-RPT-12 · TC-CSV-2 (ผ่านแบบหลอก ดู SCR-2) | **เว็บผิด** | High | ช่องวันที่ `report-date` ใช้ `value={date}` ไม่มี handler ทำให้ React รีเซ็ตกลับเป็นวันนี้ → เลือกวันย้อนหลังด้วยหน้าเว็บไม่ได้ | `web/app/report/page.tsx` ใช้ `defaultValue` | แก้แล้ว |
| DEF-3 | TC-FO-1 | **เว็บผิด** | Medium | `/telemetry` นับทุก hop ของ `$upstream_addr` แบบ failover (`…:8201, …:8101`) ว่าสำเร็จ → upstream ที่ดับยังขึ้น `up` (NGINX failover เองถูกต้อง) | `web/app/telemetry/page.tsx` นับเฉพาะ hop สุดท้ายเป็น ok | แก้แล้ว · TC-FO-1 PASS |
| SCR-1 | TC-G8-1…9 · TC-G12-3/4/9 (10 ข้อล้มรอบแรก) | **สคริปต์ผิด** | Medium | `test_access.py` เรียก `snap()` โดยไม่ import (NameError) | เพิ่ม `snap` ใน `from conftest import …` | แก้แล้ว |
| SCR-2 | TC-RPT-12 · TC-CSV-2 | **สคริปต์ผิด** | High (ซ่อนบั๊ก) | `pick_date()` ถ้าช่องวันที่ใช้ไม่ได้จะ fallback ไปเปิด URL `?date=` ตรง แล้วจดแค่ข้อสังเกต → TC ผ่านทั้งที่ UI ใช้ไม่ได้ (DEF-2) | เอา fallback ออก ต้องกรอกติดและส่งฟอร์มได้จริง ไม่เช่นนั้นล้ม | แก้แล้ว |
| ENV-1 | 19 ข้อ BLOCKED รอบแรก | **สคริปต์ผิด** (ชื่อ env) | Low | ผมตั้ง env ชื่อ `CC_*` (ของแทร็ก A) แต่ B ใช้ `SS_COMPOSE_FILE` `SS_COMPOSE` `SS_NGINX_LOG` `SS_APP_DIR` | ตั้งให้ถูกชื่อ (ระบุใน `RUN.md`) | แก้แล้ว |

ไม่พบข้อบกพร่องประเภท **แผนผิด** ที่ทำให้ TC ล้ม · ผลตรวจไขว้ของ Codex (2 ข้อ: ชื่อคอลัมน์ `enqueue_order` และรหัส `TC-MOCK-1…3`) แก้ในแผนก่อนรันแล้ว ดู `PLAN-REVIEW.md`

## 4. TC ที่ BLOCKED

| TC | เหตุ | ทำอย่างไรต่อ |
|---|---|---|
| TC-QUAL-2 | ไม่พบโฟลเดอร์ผลเทรน <repo>/hw/test/e2e/../../app/results/train จากระยะ M (ตั้ง SS_TRAIN_DIR) | รันซ้ำหลังมี `hw/results/train/` จากวัน GPU |
| TC-SRV-1 | บางส่วน: (ก) ผ่าน · (ข) ไม่มีไฟล์ <repo>/hw/test/e2e/../../app/results/serving/loadgen_raw.jsonl จากระยะ C (ตั้ง SS_SERVING_RAW) | แผน TC-SR | ส่วน (ข) รันซ้ำหลังมี `hw/results/serving/loadgen_raw.jsonl` |

## 5. Traceability ที่ผ่านจริง (FR / BR → TC)

| ข้อกำหนด | TC ที่ผูก | PASS | BLOCKED | ผล |
|---|---|---|---|---|
| FR-01 | 3 | 3 | 0 | ✔ |
| FR-02 | 4 | 4 | 0 | ✔ |
| FR-03 | 8 | 8 | 0 | ✔ |
| FR-04 | 7 | 7 | 0 | ✔ |
| FR-05 | 6 | 6 | 0 | ✔ |
| FR-06 | 2 | 2 | 0 | ✔ |
| FR-07 | 3 | 3 | 0 | ✔ |
| FR-08 | 4 | 4 | 0 | ✔ |
| FR-09 | 2 | 2 | 0 | ✔ |
| FR-10 | 4 | 4 | 0 | ✔ |
| FR-11 | 7 | 7 | 0 | ✔ |
| FR-12 | 4 | 4 | 0 | ✔ |
| FR-13 | 5 | 5 | 0 | ✔ |
| FR-14 | 6 | 6 | 0 | ✔ |
| FR-15 | 3 | 3 | 0 | ✔ |
| FR-16 | 2 | 2 | 0 | ✔ |
| FR-17 | 2 | 2 | 0 | ✔ |
| FR-18 | 6 | 6 | 0 | ✔ |
| FR-19 | 3 | 3 | 0 | ✔ |
| FR-20 | 2 | 2 | 0 | ✔ |
| FR-21 | 5 | 5 | 0 | ✔ |
| FR-22 | 4 | 4 | 0 | ✔ |
| FR-23 | 2 | 1 | 1 | ✔ |
| FR-24 | 1 | 0 | 1 | ✘ |
| BR-G1 | 7 | 7 | 0 | ✔ |
| BR-G2 | 5 | 5 | 0 | ✔ |
| BR-G3 | 7 | 7 | 0 | ✔ |
| BR-G4 | 6 | 6 | 0 | ✔ |
| BR-G5 | 7 | 7 | 0 | ✔ |
| BR-G6 | 6 | 6 | 0 | ✔ |
| BR-G7 | 6 | 6 | 0 | ✔ |
| BR-G8 | 6 | 6 | 0 | ✔ |
| BR-G9 | 6 | 6 | 0 | ✔ |
| BR-G10 | 8 | 8 | 0 | ✔ |
| BR-G11 | 3 | 3 | 0 | ✔ |
| BR-G12 | 8 | 8 | 0 | ✔ |
| BR-R1a | 7 | 7 | 0 | ✔ |
| BR-R1b | 9 | 9 | 0 | ✔ |
| BR-R2a | 9 | 9 | 0 | ✔ |
| BR-R2b | 6 | 6 | 0 | ✔ |
| BR-R3 | 9 | 9 | 0 | ✔ |
| BR-R4 | 8 | 8 | 0 | ✔ |

ข้อกำหนดที่ไม่มี TC ผ่านเลย: ['FR-24'] (อ่านได้ FR 24 ข้อ · BR 18 ข้อ จากตารางของแผน)

## 6. ผลรายข้อของทุก Test Case

| TC | ชื่อ | FR/BR | ความสำคัญ | ผล | วินาที | GIF |
|---|---|---|---|---|---|---|
| TC-R1-1 | R1 `conf_pct` 49 ต่ำกว่าเส้น 50 | FR-10 · FR-11 · BR-R1b | Must | **PASS** | 5.4 | `TC-R1-1.gif` (714 KB) |
| TC-R1-2 | R1 `conf_pct` 50 เท่ากับเส้น 50 | FR-10 · FR-11 · BR-R1b | Must | **PASS** | 1.0 | `TC-R1-2.gif` (713 KB) |
| TC-R1-3 | R1 `conf_pct` 51 สูงกว่าเส้น 50 | FR-10 · FR-11 · BR-R1b | Must | **PASS** | 1.0 | `TC-R1-3.gif` (713 KB) |
| TC-R1-4 | R1 `conf_pct` 79 ต่ำกว่าเส้น 80 | FR-10 · FR-11 · BR-R1a | Must | **PASS** | 0.9 | `TC-R1-4.gif` (713 KB) |
| TC-R1-5 | R1 `conf_pct` 80 เท่ากับเส้น 80 | FR-10 · FR-11 · BR-R1a | Must | **PASS** | 1.0 | `TC-R1-5.gif` (713 KB) |
| TC-R1-6 | R1 `conf_pct` 81 สูงกว่าเส้น 80 | FR-10 · FR-11 · BR-R1a | Must | **PASS** | 1.0 | `TC-R1-6.gif` (712 KB) |
| TC-R1-7 | R1 สุดขอบล่าง `conf_pct` 0 | FR-10 · FR-11 · BR-R1b | Should | **PASS** | 1.0 | `TC-R1-7.gif` (713 KB) |
| TC-R1-8 | R1 สุดขอบบน `conf_pct` 100 | FR-10 · FR-11 · BR-R1a | Should | **PASS** | 1.0 | `TC-R1-8.gif` (713 KB) |
| TC-R2-1 | R2 L = 19 ต่ำกว่าเส้น 20 | FR-10 · FR-11 · BR-R2a | Must | **PASS** | 1.0 | `TC-R2-1.gif` (713 KB) |
| TC-R2-2 | R2 L = 20 เท่ากับเส้น 20 | FR-10 · FR-11 · BR-R2a | Must | **PASS** | 1.0 | `TC-R2-2.gif` (714 KB) |
| TC-R2-3 | R2 L = 21 สูงกว่าเส้น 20 | FR-10 · FR-11 · BR-R2a | Must | **PASS** | 1.0 | `TC-R2-3.gif` (712 KB) |
| TC-R2-4 | R2 L = 199 ต่ำกว่าเส้น 200 | FR-10 · FR-11 · BR-R2b | Must | **PASS** | 1.0 | `TC-R2-4.gif` (714 KB) |
| TC-R2-5 | R2 L = 200 เท่ากับเส้น 200 | FR-10 · FR-11 · BR-R2b | Must | **PASS** | 1.0 | `TC-R2-5.gif` (713 KB) |
| TC-R2-6 | R2 L = 201 สูงกว่าเส้น 200 | FR-10 · FR-11 · BR-R2b | Must | **PASS** | 1.0 | `TC-R2-6.gif` (710 KB) |
| TC-R2-7 | R2 คำบรรยายว่าง L = 0 | FR-10 · FR-11 · BR-R2a | Should | **PASS** | 1.0 | `TC-R2-7.gif` (702 KB) |
| TC-R3-1 | R3 หมวด Personal Care | FR-11 · BR-R3 | Must | **PASS** | 1.0 | `TC-R3-1.gif` (686 KB) |
| TC-R3-2 | R3 หมวด Apparel | FR-11 · BR-R3 | Must | **PASS** | 1.0 | `TC-R3-2.gif` (671 KB) |
| TC-R3-3 | R3 หมวด Accessories | FR-11 · BR-R3 | Must | **PASS** | 1.0 | `TC-R3-3.gif` (655 KB) |
| TC-R3-4 | R3 หมวด Footwear | FR-11 · BR-R3 | Must | **PASS** | 1.0 | `TC-R3-4.gif` (637 KB) |
| TC-R4-1 | R4 S = 49 ต่ำกว่าเส้น 50 (ชื่อไฟล์ไม่บอก S) | FR-05 · FR-11 · BR-R4 | Must | **PASS** | 3.6 | `TC-R4-1.gif` (372 KB) |
| TC-R4-2 | R4 S = 50 เท่ากับเส้น | FR-05 · FR-11 · BR-R4 | Must | **PASS** | 3.5 | `TC-R4-2.gif` (373 KB) |
| TC-R4-3 | R4 S = 51 สูงกว่าเส้น | FR-05 · FR-11 · BR-R4 | Must | **PASS** | 3.6 | `TC-R4-3.gif` (371 KB) |
| TC-R4-4 | R4 ภาพแนวนอน S = min(80, 49) | FR-05 · BR-R4 | Should | **PASS** | 3.6 | `TC-R4-4.gif` (370 KB) |
| TC-R4-5 | R4 ภาพแนวนอน S = 50 | FR-05 · BR-R4 | Should | **PASS** | 3.6 | `TC-R4-5.gif` (365 KB) |
| TC-R4-6 | R4 ไฟล์ PNG S = 49 | FR-05 · BR-R4 | Should | **PASS** | 3.6 | `TC-R4-6.gif` (370 KB) |
| TC-R4-7 | R4 JPEG แบบ progressive S = 49 | FR-05 · BR-R4 | Should | **PASS** | 3.6 | `TC-R4-7.gif` (373 KB) |
| TC-PRI-1 | G7 R1 ALERT + R3 WARN | FR-11 · BR-G7 · BR-R1b · BR-R3 | Must | **PASS** | 1.0 | `TC-PRI-1.gif` (620 KB) |
| TC-PRI-2 | G7 R1 ALERT + R4 INVALID | FR-05 · FR-11 · BR-G7 · BR-R4 | Must | **PASS** | 3.5 | `TC-PRI-2.gif` (374 KB) |
| TC-PRI-3 | G7 R2 WARN + R3 WARN | FR-11 · BR-G7 · BR-R2a · BR-R3 | Must | **PASS** | 1.0 | `TC-PRI-3.gif` (605 KB) |
| TC-PRI-4 | G7 R1 WARN + R2 WARN | FR-11 · BR-G7 · BR-R2b | Should | **PASS** | 1.0 | `TC-PRI-4.gif` (586 KB) |
| TC-PRI-5 | G7 R1 ALERT + R2 WARN | FR-11 · BR-G7 · BR-R1b · BR-R2a | Should | **PASS** | 0.9 | `TC-PRI-5.gif` (352 KB) |
| TC-PRI-6 | G7 เข้า R1 + R2 + R3 + R4 พร้อมกัน | FR-05 · FR-11 · BR-G7 · BR-R4 | Should | **PASS** | 3.6 | `TC-PRI-6.gif` (375 KB) |
| TC-MOCK-1 | ชื่อไฟล์ไม่ตรงรูปแบบใช้ค่าตั้งต้น | FR-21 · FR-11 | Must | **PASS** | 0.9 | `TC-MOCK-1.gif` (342 KB) |
| TC-MOCK-2 | ชื่อมีข้อความต่อท้าย | FR-21 | Should | **PASS** | 0.9 | `TC-MOCK-2.gif` (341 KB) |
| TC-MOCK-3 | ไฟล์ PNG ผลเท่ากับ JPG | FR-21 · FR-05 | Should | **PASS** | 0.9 | `TC-MOCK-3.gif` (342 KB) |
| TC-ANS-1 | ช่อง `answer` ที่เว็บเก็บตรงกับ mock | FR-10 · FR-21 · BR-G7 · BR-R3 | Must | **PASS** | 0.3 | `TC-ANS-1.gif` (291 KB) |
| TC-ANS-2 | สูตร `conf_pct` และ `desc_len` ของฝั่ง Python (ใช้ทั้งวัดผลและ GPU) | FR-10 · BR-R1a · BR-R1b · BR-R2a | Should | **PASS** | 0.2 | `TC-ANS-2.gif` (108 KB) |
| TC-RULE-1 | สถานะคำนวณซ้ำได้จากผลโมเดลและ S ที่เก็บไว้ | FR-11 · BR-G7 · BR-R1a · BR-R1b · BR-R2a | Must | **PASS** | 0.2 | `TC-RULE-1.gif` (185 KB) |
| TC-G1-1 | ชุดว่าง 0 รูป | FR-03 · FR-04 · BR-G1 | Must | **PASS** | 2.7 | `TC-G1-1.gif` (298 KB) |
| TC-G1-2 | 1 รูป รับ | FR-03 · BR-G1 | Must | **PASS** | 5.0 | `TC-G1-2.gif` (318 KB) |
| TC-G1-3 | 29 รูป ต่ำกว่าเส้น 30 | FR-03 · BR-G1 | Must | **PASS** | 4.8 | `TC-G1-3.gif` (337 KB) |
| TC-G1-4 | 30 รูป เท่ากับเส้น และจบใน 60 วินาที | FR-03 · BR-G1 | Must | **PASS** | 4.8 | `TC-G1-4.gif` (364 KB) |
| TC-G1-5 | 31 รูป สูงกว่าเส้น ปฏิเสธทั้งชุด | FR-04 · BR-G1 | Must | **PASS** | 2.8 | `TC-G1-5.gif` (328 KB) |
| TC-G2-1 | ไฟล์ 5,242,879 ไบต์ ต่ำกว่าเส้น | FR-03 · BR-G2 | Must | **PASS** | 5.1 | `TC-G2-1.gif` (317 KB) |
| TC-G2-2 | ไฟล์ 5,242,880 ไบต์ เท่ากับเส้น (5 × 1024 × 1024) | FR-03 · BR-G2 | Must | **PASS** | 5.0 | `TC-G2-2.gif` (318 KB) |
| TC-G2-3 | ไฟล์ 5,242,881 ไบต์ สูงกว่าเส้น | FR-04 · BR-G2 | Must | **PASS** | 2.7 | `TC-G2-3.gif` (305 KB) |
| TC-G2-4 | ชุดผสม GIF ปฏิเสธทั้งชุด | FR-04 · BR-G2 | Must | **PASS** | 2.6 | `TC-G2-4.gif` (288 KB) |
| TC-G2-5 | ไฟล์ WebP | FR-04 · BR-G2 | Should | **PASS** | 2.6 | `TC-G2-5.gif` (282 KB) |
| TC-G2-6 | ไฟล์ข้อความตั้งชื่อ `.jpg` | FR-04 · FR-05 · BR-G2 | Must | **PASS** | 2.7 | `TC-G2-6.gif` (306 KB) |
| TC-G2-7 | ไฟล์ 0 ไบต์ | FR-04 · BR-G2 | Should | **PASS** | 0.3 | `TC-G2-7.gif` (55 KB) |
| TC-G2-8 | ไฟล์ PDF | FR-04 · BR-G2 | Should | **PASS** | 2.5 | `TC-G2-8.gif` (281 KB) |
| TC-G2-9 | ชุดผสม ไฟล์ถูก + ไฟล์เกินขนาด | FR-04 · BR-G2 | Must | **PASS** | 2.5 | `TC-G2-9.gif` (286 KB) |
| TC-G2-10 | ไบต์ GIF ตั้งชื่อ `.png` | FR-04 · FR-05 · BR-G2 | Should | **PASS** | 0.4 | `TC-G2-10.gif` (57 KB) |
| TC-G3-1 | ชุดด่วน 4 รูป | FR-03 · BR-G3 | Must | **PASS** | 5.0 | `TC-G3-1.gif` (324 KB) |
| TC-G3-2 | ชุดด่วน 5 รูป เท่ากับเส้น | FR-03 · BR-G3 | Must | **PASS** | 5.0 | `TC-G3-2.gif` (326 KB) |
| TC-G3-3 | ชุดด่วน 6 รูป สูงกว่าเส้น | FR-04 · BR-G3 | Must | **PASS** | 2.7 | `TC-G3-3.gif` (312 KB) |
| TC-G3-4 | ชุดปกติ 6 รูปไม่ติดเพดานด่วน | FR-03 · BR-G3 | Must | **PASS** | 5.0 | `TC-G3-4.gif` (326 KB) |
| TC-OUT-1 | Outbox: บันทึกเป็น `QUEUED` เรียงตามลำดับรับ | FR-06 · FR-07 | Must | **PASS** | 1.7 | `TC-OUT-1.gif` (141 KB) |
| TC-OUT-2 | ชุดที่ถูกปฏิเสธไม่เหลือข้อมูลใดในฐานข้อมูล | FR-04 · BR-G1 · BR-G2 · BR-G3 | Must | **PASS** | 0.6 | `TC-OUT-2.gif` (115 KB) |
| TC-G4-1 | ฉาก V9: ปกติ 10 → ด่วน 5 → ด่วน 5 | FR-07 · BR-G4 | Must | **PASS** | 6.9 | `TC-G4-1.gif` (521 KB) |
| TC-G4-2 | ไม่มีปกติรอ ด่วนติดกันกี่รายการก็ได้ | FR-07 · BR-G4 | Must | **PASS** | 5.2 | `TC-G4-2.gif` (430 KB) |
| TC-G4-3 | ด่วนส่งหลังปกติแต่ถูกหยิบก่อน | FR-07 · BR-G4 | Must | **PASS** | 5.1 | `TC-G4-3.gif` (427 KB) |
| TC-G4-4 | ปกติอย่างเดียว FIFO | FR-07 · BR-G4 | Should | **PASS** | 4.3 | `TC-G4-4.gif` (355 KB) |
| TC-G4-5 | ด่วนติดกัน 3 → ด่วนต่อได้ · ติดกัน 4 → ต้องปกติ | FR-07 · BR-G4 | Must | **PASS** | 5.9 | `TC-G4-5.gif` (499 KB) |
| TC-SEQ-1 | `data-seq` เริ่ม 1 เพิ่มทีละ 1 ทั้งระบบ และออกครั้งเดียว | FR-07 · FR-19 | Should | **PASS** | 4.7 | `TC-SEQ-1.gif` (276 KB) |
| TC-G5-1 | ล้มเหลว 2 ครั้ง ครั้งที่ 3 สำเร็จ | FR-09 · FR-21 · BR-G5 | Must | **PASS** | 5.0 | `TC-G5-1.gif` (353 KB) |
| TC-G5-2 | ล้มเหลว 3 ครั้ง → ERROR ไม่มีครั้งที่ 4 | FR-09 · FR-21 · BR-G5 | Must | **PASS** | 5.1 | `TC-G5-2.gif` (354 KB) |
| TC-G5-3 | ชุดผสม fail2 · poison · ปกติ (ฉาก V10) | FR-09 · BR-G5 | Must | **PASS** | 5.0 | `TC-G5-3.gif` (346 KB) |
| TC-G5-4 | ส่งรายการ ERROR ใหม่ได้ | FR-03 · FR-09 · BR-G5 | Should | **PASS** | 5.0 | `TC-G5-4.gif` (401 KB) |
| TC-G5-5 | จำนวนคำขอจริงต่อรายการ ≤ 3 | FR-08 · FR-09 · BR-G5 | Must | **PASS** | 0.4 | `TC-G5-5.gif` (121 KB) |
| TC-G6-1 | P + n = 199 รับ | FR-12 · FR-06 · BR-G6 | Must | **PASS** | 3.3 | `TC-G6-1.gif` (241 KB) |
| TC-G6-2 | P + n = 200 รับ | FR-12 · BR-G6 | Must | **PASS** | 3.1 | `TC-G6-2.gif` (242 KB) |
| TC-G6-3 | P + n = 201 → 429 | FR-12 · FR-04 · BR-G6 | Must | **PASS** | 3.3 | `TC-G6-3.gif` (248 KB) |
| TC-G6-4 | P = 200 ส่ง 1 รายการ (UI แสดงข้อความ) | FR-12 · FR-03 · BR-G6 | Must | **PASS** | 4.8 | `TC-G6-4.gif` (434 KB) |
| TC-G6-5 | P + n = 208 → Retry-After 60 | FR-12 · BR-G6 | Should | **PASS** | 3.3 | `TC-G6-5.gif` (249 KB) |
| TC-G6-6 | P + n = 209 → Retry-After 120 | FR-12 · BR-G6 | Must | **PASS** | 3.3 | `TC-G6-6.gif` (249 KB) |
| TC-G6-7 | P + n = 230 → Retry-After 240 | FR-12 · BR-G6 | Should | **PASS** | 2.5 | `TC-G6-7.gif` (204 KB) |
| TC-G6-8 | ชุดด่วนไม่ถูกนับและไม่ถูกปฏิเสธ | FR-12 · BR-G6 · BR-G3 | Must | **PASS** | 3.2 | `TC-G6-8.gif` (250 KB) |
| TC-G6-9 | ชุดว่างขณะเต็มถูกปฏิเสธด้วย G1 | FR-04 · BR-G1 · BR-G6 | Could | **PASS** | 2.5 | `TC-G6-9.gif` (206 KB) |
| TC-G6-10 | P นับทั้งระบบ ไม่ใช่รายหน่วย | FR-12 · BR-G6 · BR-G12 | Must | **PASS** | 3.4 | `TC-G6-10.gif` (257 KB) |
| TC-G6-11 | เปิด Dispatcher แล้ว P ลดถึง 0 และรับได้อีก | FR-12 · FR-18 · BR-G6 | Should | **PASS** | 15.1 | `TC-G6-11.gif` (254 KB) |
| TC-TEL-1 | `telemetry-pending` นับเฉพาะปกติ QUEUED + PROCESSING ทุกหน่วย | FR-18 · FR-12 · BR-G6 | Must | **PASS** | 9.5 | `TC-TEL-1.gif` (715 KB) |
| TC-TEL-2 | `upstream-row` ครบและตัวเลขสอดคล้อง | FR-18 · FR-08 | Must | **PASS** | 6.8 | `TC-TEL-2.gif` (430 KB) |
| TC-LB-1 | กระจายงาน 2 upstream (ฉาก V15) | FR-22 · FR-18 | Must | **PASS** | 2.5 | `TC-LB-1.gif` (255 KB) |
| TC-FO-1 | Failover เมื่อหยุด `mock-ai-1` (ฉาก V16) | FR-22 · FR-09 · FR-18 · BR-G5 | Must | **PASS** | 29.9 | `TC-FO-1.gif` (527 KB) |
| TC-KEY-1 | NGINX ตรวจ API key | FR-22 | Must | **PASS** | 0.9 | `TC-KEY-1.gif` (83 KB) |
| TC-LOG-1 | ล็อก `hw` และ `X-Request-Id`/`X-Upstream` ไม่สร้างเอง | FR-08 · FR-22 · FR-13 | Must | **PASS** | 2.4 | `TC-LOG-1.gif` (327 KB) |
| TC-MOCK-4 | mock หน่วง `MOCK_DELAY_MS` | FR-21 | Could | **PASS** | 0.3 | `TC-MOCK-4.gif` (69 KB) |
| TC-RES-1 | `result-row` มี attribute ครบตามข้อกำหนด | FR-13 · FR-08 | Must | **PASS** | 4.0 | `TC-RES-1.gif` (344 KB) |
| TC-RES-2 | 300 แถวในหน้าเดียว ไม่แบ่งหน้า รายการใหม่อยู่บน | FR-13 | Must | **PASS** | 21.6 | `TC-RES-2.gif` (412 KB) |
| TC-RES-3 | หน้า `/results` อัปเดตสถานะเองโดยไม่ต้องรีโหลด | FR-13 | Could | **PASS** | 6.2 | `TC-RES-3.gif` (293 KB) |
| TC-SYS-1 | `/api/health` | FR-20 | Must | **PASS** | 0.3 | `TC-SYS-1.gif` (50 KB) |
| TC-SYS-2 | `build-stamp` ทุกหน้า | FR-20 | Must | **PASS** | 8.5 | `TC-SYS-2.gif` (1223 KB) |
| TC-AUTH-1 | ล็อกอินได้ครบ 4 บัญชี | FR-01 | Must | **PASS** | 6.3 | `TC-AUTH-1.gif` (702 KB) |
| TC-AUTH-2 | รหัสผิด/ผู้ใช้ไม่มีอยู่เข้าไม่ได้ | FR-01 · NFR-10 | Must | **PASS** | 3.6 | `TC-AUTH-2.gif` (441 KB) |
| TC-AUTH-3 | ออกจากระบบแล้วเข้าหน้าป้องกันไม่ได้ | FR-01 · FR-02 | Should | **PASS** | 2.2 | `TC-AUTH-3.gif` (215 KB) |
| TC-TAPI-1 | API ทดสอบต้องมี key | FR-19 | Must | **PASS** | 1.4 | `TC-TAPI-1.gif` (97 KB) |
| TC-TAPI-2 | ปิด API ทดสอบแล้วได้ 404 | FR-19 | Should | **PASS** | 6.9 | `TC-TAPI-2.gif` (111 KB) |
| TC-G12-1 | `staff2` เห็นเฉพาะ U2 | FR-02 · FR-13 · BR-G12 | Must | **PASS** | 5.1 | `TC-G12-1.gif` (268 KB) |
| TC-G12-2 | `reviewer1` เห็นทุกหน่วยและแก้ผลได้ | FR-02 · FR-13 · FR-14 · BR-G12 | Must | **PASS** | 2.3 | `TC-G12-2.gif` (326 KB) |
| TC-G12-3 | `admin1` เข้า `/submit` `/results` `/report` ไม่ได้ | FR-02 · BR-G12 | Must | **PASS** | 3.5 | `TC-G12-3.gif` (215 KB) |
| TC-G12-4 | `staff1` เข้า `/telemetry` `/report` ไม่ได้ | FR-02 · BR-G12 | Must | **PASS** | 2.9 | `TC-G12-4.gif` (195 KB) |
| TC-G12-5 | `admin1` เปิด `/telemetry` ได้ | FR-02 · FR-18 · BR-G12 | Must | **PASS** | 2.3 | `TC-G12-5.gif` (157 KB) |
| TC-G12-6 | ไม่ล็อกอินถูกพากลับ `/login` | FR-02 · BR-G12 | Must | **PASS** | 2.5 | `TC-G12-6.gif` (178 KB) |
| TC-G12-7 | `admin1` ส่งงานและแก้ผลผ่าน API ไม่ได้ | FR-02 · FR-14 · BR-G12 · BR-G8 | Must | **PASS** | 0.4 | `TC-G12-7.gif` (83 KB) |
| TC-G12-8 | เมทริกซ์สิทธิ์ของ API | FR-02 · BR-G12 | Must | **PASS** | 0.4 | `TC-G12-8.gif` (141 KB) |
| TC-G12-9 | `reviewer1` ไม่ใช่ผู้ส่งงาน | FR-02 · BR-G12 | Should | **PASS** | 2.3 | `TC-G12-9.gif` (190 KB) |
| TC-G12-10 | `staff1` เห็นเฉพาะ U1 และไม่มีปุ่มแก้ผล | FR-02 · FR-13 · FR-14 · BR-G12 | Must | **PASS** | 2.3 | `TC-G12-10.gif` (267 KB) |
| TC-G8-1 | เหตุผล 9 ตัวอักษร ต่ำกว่าเส้น | FR-14 · BR-G8 | Must | **PASS** | 4.3 | `TC-G8-1.gif` (642 KB) |
| TC-G8-2 | เหตุผล 10 ตัวอักษร เท่ากับเส้น | FR-14 · FR-15 · BR-G8 | Must | **PASS** | 2.8 | `TC-G8-2.gif` (726 KB) |
| TC-G8-3 | เหตุผล 11 ตัวอักษร สูงกว่าเส้น | FR-14 · BR-G8 | Must | **PASS** | 2.9 | `TC-G8-3.gif` (725 KB) |
| TC-G8-4 | ช่องว่างหัวท้ายไม่นับ | FR-14 · BR-G8 | Must | **PASS** | 3.0 | `TC-G8-4.gif` (623 KB) |
| TC-G8-5 | ภาษาไทยนับ code point (8 / 15) | FR-14 · BR-G8 | Should | **PASS** | 3.5 | `TC-G8-5.gif` (1051 KB) |
| TC-G8-6 | ผู้ส่งงานแก้ผลไม่ได้ | FR-14 · FR-02 · BR-G8 · BR-G12 | Must | **PASS** | 2.7 | `TC-G8-6.gif` (369 KB) |
| TC-G8-7 | ผู้ดูแลระบบแก้ผลไม่ได้ | FR-14 · FR-02 · BR-G8 · BR-G12 | Must | **PASS** | 0.3 | `TC-G8-7.gif` (68 KB) |
| TC-G8-8 | แก้ซ้ำเก็บประวัติครบและสถานะแรกคงเดิม | FR-15 · FR-14 · BR-G8 | Must | **PASS** | 3.0 | `TC-G8-8.gif` (725 KB) |
| TC-G8-9 | ภาษาไทยที่เส้นพอดี (9 / 10) | FR-14 · BR-G8 | Should | **PASS** | 3.6 | `TC-G8-9.gif` (1047 KB) |
| TC-HIS-1 | ประวัติเก็บสถานะเดิม ผู้แก้ เวลา เหตุผล | FR-15 · BR-G8 | Must | **PASS** | 0.3 | `TC-HIS-1.gif` (96 KB) |
| TC-RPT-1 | ไม่มีรายการ ตัวหาร 0 | FR-16 · BR-G9 · BR-G10 | Must | **PASS** | 2.3 | `TC-RPT-1.gif` (253 KB) |
| TC-RPT-2 | มีแต่ INVALID และ ERROR | FR-16 · BR-G9 | Must | **PASS** | 5.8 | `TC-RPT-2.gif` (569 KB) |
| TC-RPT-3 | 3 ÷ 4 = 75.0 เท่ากับเส้น ไม่แดง | FR-16 · BR-G9 · BR-G10 | Must | **PASS** | 5.7 | `TC-RPT-3.gif` (560 KB) |
| TC-RPT-4 | INVALID/ERROR ไม่เข้าตัวตั้งและตัวหาร | FR-16 · BR-G9 | Must | **PASS** | 5.8 | `TC-RPT-4.gif` (572 KB) |
| TC-RPT-5 | 125 ÷ 167 = 74.9 ต่ำกว่าเส้น แดง | FR-16 · BR-G9 · BR-G10 | Must | **PASS** | 15.2 | `TC-RPT-5.gif` (1102 KB) |
| TC-RPT-6 | 127 ÷ 169 = 75.1 สูงกว่าเส้น ไม่แดง | FR-16 · BR-G9 · BR-G10 | Must | **PASS** | 15.2 | `TC-RPT-6.gif` (1103 KB) |
| TC-RPT-7 | ปัดครึ่งขึ้น 6.25 → 6.3 | FR-16 · BR-G9 · BR-G10 | Must | **PASS** | 5.8 | `TC-RPT-7.gif` (550 KB) |
| TC-RPT-8 | ALERT นับในตัวหาร | FR-16 · BR-G9 · BR-G10 | Must | **PASS** | 5.8 | `TC-RPT-8.gif` (557 KB) |
| TC-RPT-9 | ใช้สถานะหลังแก้ (WARN → OK) | FR-16 · FR-14 · BR-G9 | Must | **PASS** | 6.7 | `TC-RPT-9.gif` (752 KB) |
| TC-RPT-10 | แก้ OK → INVALID แล้วออกจากตัวหาร | FR-16 · FR-14 · BR-G9 · BR-G10 | Must | **PASS** | 6.8 | `TC-RPT-10.gif` (755 KB) |
| TC-RPT-11 | 1 แถวต่อหน่วย แยก U1 · U2 | FR-16 · BR-G9 · BR-G10 · BR-G12 | Must | **PASS** | 9.3 | `TC-RPT-11.gif` (856 KB) |
| TC-RPT-12 | ขอบวันที่ 23:59:59 / 00:00:00 เวลาไทย (ฝั่งรายงาน) | FR-16 · BR-G9 | Should | **PASS** | 7.2 | `TC-RPT-12.gif` (769 KB) |
| TC-RPT-13 | ส่งจริงช่วงวันที่ UTC ≠ วันที่ไทย (ฝั่งบันทึก) **ผูกกับเวลา** | FR-16 · BR-G9 | Must | **PASS** | 9.3 | `TC-RPT-13.gif` (658 KB) |
| TC-RPT-14 | ค่าเริ่มต้นของ `report-date` เป็นวันนี้ตามเวลาไทย **ผูกกับเวลา** | FR-16 · FR-17 · BR-G9 | Should | **PASS** | 3.0 | `TC-RPT-14.gif` (350 KB) |
| TC-RPT-15 | `total` นับเฉพาะรายการที่ได้สถานะสุดท้าย | FR-16 · BR-G9 | Should | **PASS** | 6.5 | `TC-RPT-15.gif` (648 KB) |
| TC-CSV-1 | CSV หัวคอลัมน์และค่าตรง `report-row` | FR-17 · BR-G11 | Should | **PASS** | 2.5 | `TC-CSV-1.gif` (361 KB) |
| TC-CSV-2 | CSV ของวันที่ไม่มีข้อมูลได้ `NA` | FR-17 · BR-G11 · BR-G9 | Should | **PASS** | 2.7 | `TC-CSV-2.gif` (371 KB) |
| TC-CSV-3 | CSV รวม INVALID/ERROR และเปลี่ยนตามการแก้ผล | FR-17 · FR-16 · BR-G11 · BR-G9 | Should | **PASS** | 8.8 | `TC-CSV-3.gif` (1071 KB) |
| TC-QUAL-1 | สูตร `acc_*` ตามโจทย์ §6 | FR-23 | Must | **PASS** | 0.2 | `TC-QUAL-1.gif` (108 KB) |
| TC-QUAL-2 | หลักฐานการเทรนสอดคล้องข้อกำหนด | FR-23 · NFR-09 | Must | **BLOCKED** | 0.1 | `TC-QUAL-2.gif` (13 KB) |
| TC-SRV-1 | สูตร Serving benchmark และ SLO | FR-24 · NFR-01 · NFR-02 · NFR-03 | Should | **BLOCKED** | 0.2 | `TC-SRV-1.gif` (130 KB) |
| TC-BUG-1 | รันชุดทดสอบกับ `BUG_MODE=1` แบบไม่ดูเฉลย | BR-R1a · BR-R1b · BR-R2a · BR-R2b · BR-R | Must | **PASS** | 0.1 | `TC-BUG-1.gif` (75 KB) |
| TC-BUG-2 | คืน `BUG_MODE=0` แล้วไม่มีผลบวกเท็จ | ทุก FR/BR ของชุด | Must | **PASS** | 0.2 | `TC-BUG-2.gif` (68 KB) |


## 7. ผลรัน TC-QUAL / TC-SRV กับผลจริงจากเครื่องเช่า (22 ธ.ค. 2026)

รันด้วย `SS_TRAIN_DIR=hw/results/train` และ `SS_SERVING_RAW=` (คลาย `loadgen_raw.jsonl.gz` ที่คัดลอกกลับ):

| TC | ผล | หมายเหตุ |
|---|---|---|
| TC-QUAL-1 | **PASS** | สูตร acc_* |
| TC-QUAL-2 | **PASS** (เดิม BLOCKED) | หลักฐานการเทรนสอดคล้องข้อกำหนดกับ `results/train/` จริง (หมายเหตุ: ตัวทดสอบนี้ไม่ได้ตรวจช่วง phase `train` 70.6 นาทีของ heartbeat ซึ่งเป็นเช็ก K5 ของ selfcheck และล้ม) |
| TC-SRV-1 | **PASS** (เดิม BLOCKED ส่วน ข) | สูตร serving benchmark และ SLO กับ `loadgen_raw.jsonl` จริง |

ผลรวมที่ปรับ: PASS 141 · FAIL 0 · BLOCKED 0 (ตัวเลขนี้นับจากการรันซ้ำเฉพาะ 2 ข้อนี้ ไม่ได้รันชุดเต็มใหม่ทั้งหมดหลังวัน GPU) · ข้อบกพร่องที่พบจากผลจริงอยู่ใน `results/serving/SERVING.md` และ DELIVERY หัวข้อ 6
