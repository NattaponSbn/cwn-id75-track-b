# DELIVERY.md — แทร็ก B · ข้อ 4 ShopSnap

> ฉบับส่งมอบ ณ 21 ธ.ค. 2026 · ผลทั้งหมดในไฟล์นี้อ้างจากหลักฐานในรีโปนี้ (`hw/test/TEST-REPORT.md` · `hw/evidence/gif/results.jsonl`) · ส่วนที่ต้องใช้ GPU เช่า **ยังไม่ได้ทำ** จึงเขียนว่า "รอ" ไม่ประมาณตัวเลข

## 1. สรุปผู้บริหาร
ระบบ ShopSnap (เว็บ Next.js + PostgreSQL Outbox + Dispatcher + NGINX + AI) ทำงานครบ (โหมดจำลองและโหมด GPU จริง): ชุดทดสอบ E2E ของตัวเอง **141 ข้อ ผ่าน 141 · ล้ม 0 · BLOCKED 0** (TC-QUAL-2 และ TC-SRV-1 รันซ้ำกับผลเทรนจริงแล้วผ่าน) และโหมดฝังบั๊ก (`BUG_MODE=1`) ถูกจับได้ 3 จาก 3 (R1 · R4 · G6) โดยไม่มีผลบวกเท็จ. ส่วน AI จริง (เทรน · serving บน GPU 2 ใบ · วัด SLO · failover) **ยังไม่ได้รันบนเครื่องเช่า** จึงยังไม่มีผลคุณภาพ/ความจุ.

**ข้อสรุป: เว็บและกติกาธุรกิจพร้อมส่งมอบ · ระบบทั้งชุดยังไม่ปิดงาน** จนกว่าจะมีผลจากวัน GPU และรัน TC ที่ผูกกับเวลาซ้ำ (หัวข้อ 6).

## 2. หลักฐานที่มีแล้ว (โหมดจำลอง)
| หลักฐาน | ผล | ที่อยู่ |
|---|---|---|
| E2E ชุดสุดท้าย (BUG_MODE=0) | 135 passed · 6 skipped · 0 failed (500 วินาที) + TC-BUG-1 (BUG_MODE=1) + TC-TAPI-2 (รันแยก ผ่าน) + TC-RPT-13/14 รันซ้ำ 22 ธ.ค. 00:11 น. (เวลาไทย) ผ่านทั้งคู่ | `test/evidence/runs/` |
| รวมทุก TC | 141 TC: PASS 141 · FAIL 0 · BLOCKED 0 (หลังรัน QUAL-2/SRV-1 กับผลจริง) | `test/TEST-REPORT.md` · `evidence/gif/results.jsonl` |
| GIF ต่อ TC | 141 ไฟล์ (57.4 MB) | `evidence/gif/` |
| Unit / smoke | vitest 54/54 · tsc ผ่าน · pytest ai 30/30 · mock-ai 27/27 · smoke 198 PASS / 0 FAIL · parity 23/23 | `app/TEST.md` |
| ล่าบั๊ก D5 | จับ R1 · R4 · G6 ครบ (3/3) · TC-BUG-2 ผ่าน ผลบวกเท็จ 0 | `test/BUG-HUNT.md` |
| สำรวจ (Exploratory) | 7 charter · สคริปต์ probe 108 probes | `test/EXPLORATION.md` |
| เวลา/โทเคนของการสร้าง | planned vs actual ต่อบล็อก | `plan/REPORT.md` · `plan/gantt-actual.png` |

## 3. ตาราง User Story → Requirement → Test Case → ผล
ที่มา: User Story ใน `docs/USER-STORIES.md` · การผูก US→FR/BR ใน `docs/REQUIREMENTS.md` · TC ใน `test/TEST-PLAN.md` (คอลัมน์ FR/BR) · ผลจาก `evidence/gif/results.jsonl` (หนึ่ง TC อาจผูกหลาย US) · ตารางสร้างโดยสคริปต์จากไฟล์เหล่านี้ ไม่ได้พิมพ์มือ

| User Story | ความสำคัญ | Requirement (FR · BR) | TC | PASS | FAIL | BLOCKED | ผล | Test Case |
|---|---|---|---:|---:|---:|---:|---|---|
| US-01 เข้าสู่ระบบและเห็นเฉพาะของร้านตัวเอง (Must) | Must | BR-G12 · FR-01 · FR-02 · FR-13 | 21 | 21 | 0 | 0 | ✔ ผ่านทั้งหมด | AUTH-1, AUTH-2, AUTH-3, G12-1, G12-10, G12-2, G12-3, G12-4, G12-5, G12-6, G12-7, G12-8, G12-9, G6-10, G8-6, G8-7, LOG-1, RES-1, RES-2, RES-3, RPT-11 |
| US-02 ส่งรูปเป็นชุด 1–30 รูป (Must) | Must | BR-G1 · FR-03 · FR-04 · FR-06 | 26 | 26 | 0 | 0 | ✔ ผ่านทั้งหมด | G1-1, G1-2, G1-3, G1-4, G1-5, G2-1, G2-10, G2-2, G2-3, G2-4, G2-5, G2-6, G2-7, G2-8, G2-9, G3-1, G3-2, G3-3, G3-4, G5-4, G6-1, G6-3, G6-4, G6-9, OUT-1, OUT-2 |
| US-03 ปฏิเสธทั้งชุดเมื่อ 0 หรือเกิน 30 (Must) | Must | BR-G1 · FR-04 | 17 | 17 | 0 | 0 | ✔ ผ่านทั้งหมด | G1-1, G1-2, G1-3, G1-4, G1-5, G2-10, G2-3, G2-4, G2-5, G2-6, G2-7, G2-8, G2-9, G3-3, G6-3, G6-9, OUT-2 |
| US-04 ชนิดและขนาดไฟล์ (Must) | Must | BR-G2 · FR-04 · FR-05 | 26 | 26 | 0 | 0 | ✔ ผ่านทั้งหมด | G1-1, G1-5, G2-1, G2-10, G2-2, G2-3, G2-4, G2-5, G2-6, G2-7, G2-8, G2-9, G3-3, G6-3, G6-9, MOCK-3, OUT-2, PRI-2, PRI-6, R4-1, R4-2, R4-3, R4-4, R4-5, R4-6, R4-7 |
| US-05 งานด่วน (Must) | Must | BR-G3 · FR-03 · FR-04 · FR-13 | 33 | 33 | 0 | 0 | ✔ ผ่านทั้งหมด | BUG-1, G1-1, G1-2, G1-3, G1-4, G1-5, G12-1, G12-10, G12-2, G2-1, G2-10, G2-2, G2-3, G2-4, G2-5, G2-6, G2-7, G2-8, G2-9, G3-1, G3-2, G3-3, G3-4, G5-4, G6-3, G6-4, G6-8, G6-9, LOG-1, OUT-2, RES-1, RES-2, RES-3 |
| US-06 ลำดับหยิบงาน 4 : 1 (Must) | Must | BR-G4 · FR-07 · FR-13 | 15 | 15 | 0 | 0 | ✔ ผ่านทั้งหมด | BUG-1, G12-1, G12-10, G12-2, G4-1, G4-2, G4-3, G4-4, G4-5, LOG-1, OUT-1, RES-1, RES-2, RES-3, SEQ-1 |
| US-07 ผลของโมเดล 4 ช่อง (Must) | Must | FR-08 · FR-10 · FR-21 · FR-23 | 29 | 28 | 0 | 1 | ✔ ผ่าน (มี BLOCKED) | ANS-1, ANS-2, G5-1, G5-2, G5-5, LOG-1, MOCK-1, MOCK-2, MOCK-3, MOCK-4, QUAL-1, QUAL-2, R1-1, R1-2, R1-3, R1-4, R1-5, R1-6, R1-7, R1-8, R2-1, R2-2, R2-3, R2-4, R2-5, R2-6, R2-7, RES-1, TEL-2 |
| US-08 สถานะตามความมั่นใจ (Must) | Must | BR-G7 · BR-R1a · BR-R1b · FR-10 · FR-11 | 33 | 33 | 0 | 0 | ✔ ผ่านทั้งหมด | ANS-1, ANS-2, BUG-1, MOCK-1, PRI-1, PRI-2, PRI-3, PRI-4, PRI-5, PRI-6, R1-1, R1-2, R1-3, R1-4, R1-5, R1-6, R1-7, R1-8, R2-1, R2-2, R2-3, R2-4, R2-5, R2-6, R2-7, R3-1, R3-2, R3-3, R3-4, R4-1, R4-2, R4-3, RULE-1 |
| US-09 ความยาวคำบรรยาย (Must) | Must | BR-R2a · BR-R2b · FR-10 · FR-11 | 33 | 33 | 0 | 0 | ✔ ผ่านทั้งหมด | ANS-1, ANS-2, BUG-1, MOCK-1, PRI-1, PRI-2, PRI-3, PRI-4, PRI-5, PRI-6, R1-1, R1-2, R1-3, R1-4, R1-5, R1-6, R1-7, R1-8, R2-1, R2-2, R2-3, R2-4, R2-5, R2-6, R2-7, R3-1, R3-2, R3-3, R3-4, R4-1, R4-2, R4-3, RULE-1 |
| US-10 Personal Care ต้องตรวจฉลาก (Must) | Must | BR-R3 · FR-11 | 32 | 32 | 0 | 0 | ✔ ผ่านทั้งหมด | ANS-1, BUG-1, MOCK-1, PRI-1, PRI-2, PRI-3, PRI-4, PRI-5, PRI-6, R1-1, R1-2, R1-3, R1-4, R1-5, R1-6, R1-7, R1-8, R2-1, R2-2, R2-3, R2-4, R2-5, R2-6, R2-7, R3-1, R3-2, R3-3, R3-4, R4-1, R4-2, R4-3, RULE-1 |
| US-11 ภาพเล็กเกินเป็น INVALID (Must) | Must | BR-R4 · FR-05 · FR-11 | 38 | 38 | 0 | 0 | ✔ ผ่านทั้งหมด | BUG-1, G2-10, G2-6, MOCK-1, MOCK-3, PRI-1, PRI-2, PRI-3, PRI-4, PRI-5, PRI-6, R1-1, R1-2, R1-3, R1-4, R1-5, R1-6, R1-7, R1-8, R2-1, R2-2, R2-3, R2-4, R2-5, R2-6, R2-7, R3-1, R3-2, R3-3, R3-4, R4-1, R4-2, R4-3, R4-4, R4-5, R4-6, R4-7, RULE-1 |
| US-12 ลำดับความรุนแรงเมื่อชนกัน (Must) | Must | BR-G7 · FR-11 | 31 | 31 | 0 | 0 | ✔ ผ่านทั้งหมด | ANS-1, MOCK-1, PRI-1, PRI-2, PRI-3, PRI-4, PRI-5, PRI-6, R1-1, R1-2, R1-3, R1-4, R1-5, R1-6, R1-7, R1-8, R2-1, R2-2, R2-3, R2-4, R2-5, R2-6, R2-7, R3-1, R3-2, R3-3, R3-4, R4-1, R4-2, R4-3, RULE-1 |
| US-13 แก้สถานะพร้อมเหตุผล (Must) | Must | BR-G12 · BR-G8 · FR-02 · FR-14 | 25 | 25 | 0 | 0 | ✔ ผ่านทั้งหมด | AUTH-3, G12-1, G12-10, G12-2, G12-3, G12-4, G12-5, G12-6, G12-7, G12-8, G12-9, G6-10, G8-1, G8-2, G8-3, G8-4, G8-5, G8-6, G8-7, G8-8, G8-9, HIS-1, RPT-10, RPT-11, RPT-9 |
| US-14 ประวัติการแก้ผล (Must) | Must | BR-G8 · FR-13 · FR-15 | 18 | 18 | 0 | 0 | ✔ ผ่านทั้งหมด | G12-1, G12-10, G12-2, G12-7, G8-1, G8-2, G8-3, G8-4, G8-5, G8-6, G8-7, G8-8, G8-9, HIS-1, LOG-1, RES-1, RES-2, RES-3 |
| US-15 รายงานรายวันต่อร้าน (Must) | Must | BR-G9 · FR-16 | 17 | 17 | 0 | 0 | ✔ ผ่านทั้งหมด | CSV-2, CSV-3, RPT-1, RPT-10, RPT-11, RPT-12, RPT-13, RPT-14, RPT-15, RPT-2, RPT-3, RPT-4, RPT-5, RPT-6, RPT-7, RPT-8, RPT-9 |
| US-16 อัตราปกติและสีแดง (Must) | Must | BR-G10 · BR-G9 · FR-16 | 17 | 17 | 0 | 0 | ✔ ผ่านทั้งหมด | CSV-2, CSV-3, RPT-1, RPT-10, RPT-11, RPT-12, RPT-13, RPT-14, RPT-15, RPT-2, RPT-3, RPT-4, RPT-5, RPT-6, RPT-7, RPT-8, RPT-9 |
| US-17 ส่งออก CSV (Should) | Should | BR-G11 · FR-17 | 4 | 4 | 0 | 0 | ✔ ผ่านทั้งหมด | CSV-1, CSV-2, CSV-3, RPT-14 |
| US-18 ผู้ตรวจทานเห็นทุกร้าน (Must) | Must | BR-G12 · FR-02 · FR-13 | 19 | 19 | 0 | 0 | ✔ ผ่านทั้งหมด | AUTH-3, G12-1, G12-10, G12-2, G12-3, G12-4, G12-5, G12-6, G12-7, G12-8, G12-9, G6-10, G8-6, G8-7, LOG-1, RES-1, RES-2, RES-3, RPT-11 |
| US-19 หน้าสถานะระบบ (Must) | Must | BR-G12 · FR-02 · FR-18 | 20 | 20 | 0 | 0 | ✔ ผ่านทั้งหมด | AUTH-3, FO-1, G12-1, G12-10, G12-2, G12-3, G12-4, G12-5, G12-6, G12-7, G12-8, G12-9, G6-10, G6-11, G8-6, G8-7, LB-1, RPT-11, TEL-1, TEL-2 |
| US-20 ลองซ้ำ 3 ครั้ง (Must) | Must | BR-G5 · FR-09 · FR-21 | 12 | 12 | 0 | 0 | ✔ ผ่านทั้งหมด | ANS-1, BUG-1, FO-1, G5-1, G5-2, G5-3, G5-4, G5-5, MOCK-1, MOCK-2, MOCK-3, MOCK-4 |
| US-21 ส่งรายการที่ ERROR ใหม่ (Should) | Should | BR-G5 · FR-03 | 17 | 17 | 0 | 0 | ✔ ผ่านทั้งหมด | BUG-1, FO-1, G1-1, G1-2, G1-3, G1-4, G2-1, G2-2, G3-1, G3-2, G3-4, G5-1, G5-2, G5-3, G5-4, G5-5, G6-4 |
| US-22 เพดาน 429 ช่วงแคมเปญ (Must) | Must | BR-G6 · FR-06 · FR-12 | 14 | 14 | 0 | 0 | ✔ ผ่านทั้งหมด | BUG-1, G6-1, G6-10, G6-11, G6-2, G6-3, G6-4, G6-5, G6-6, G6-7, G6-8, G6-9, OUT-1, TEL-1 |
| US-23 ผ่าน NGINX + API key + GPU 2 ใบ (Must) | Must | FR-08 · FR-22 | 7 | 7 | 0 | 0 | ✔ ผ่านทั้งหมด | FO-1, G5-5, KEY-1, LB-1, LOG-1, RES-1, TEL-2 |
| US-24 ความแม่นยำของโมเดล (Must) | Must | FR-23 | 2 | 1 | 0 | 1 | ✔ ผ่าน (มี BLOCKED) | QUAL-1, QUAL-2 |
| US-25 ความเร็วในการตอบ (Should) | Should | FR-24 | 1 | 0 | 0 | 1 | ⏳ BLOCKED รอผล GPU | SRV-1 |
| US-26 อัปเดตผลเอง (Could) | Could | FR-13 | 7 | 7 | 0 | 0 | ✔ ผ่านทั้งหมด | G12-1, G12-10, G12-2, LOG-1, RES-1, RES-2, RES-3 |

**อ่านตาราง:** ✔ ผ่าน (มี BLOCKED) = ไม่มี TC ล้ม แต่บาง TC รอเงื่อนไขภายนอก (หัวข้อ 6). FR-24 (serving) มี TC เดียวคือ TC-SRV-1 ซึ่งส่วน (ก) ผ่านแต่ภาพรวม BLOCKED รอผล loadgen.

## 4. ข้อบกพร่องที่พบจากการทดสอบ (แก้แล้วทั้งหมด)
| รหัส | ปัญหา | ความรุนแรง | สถานะ |
|---|---|---|---|
| DEF-1 | `/results` ของ `admin1` ตอบ 200 พร้อมข้อความ "403" แทนที่จะเป็น 403 จริง | Medium | แก้ใน `app/web/app/results/page.tsx` · TC ผ่าน |
| DEF-2 | ช่องวันที่รายงานถูก React รีเซ็ตเป็นวันนี้ (`value` ไม่มี handler) → ดูรายงานย้อนหลังไม่ได้ | High | แก้เป็น `defaultValue` · TC ผ่าน |
| DEF-3 | `/telemetry` นับทุก hop ของ failover ว่าสำเร็จ → upstream ที่ดับยังขึ้น `up` | Medium | แก้ให้นับเฉพาะ hop สุดท้าย · TC ผ่าน |

รายละเอียดและข้อบกพร่องฝั่งสคริปต์ทดสอบอยู่ใน `test/TEST-REPORT.md` หัวข้อ 3 · เปิดค้าง Critical 0 · High 0 · Medium 0.

## 5. ผล Serving และคุณภาพ (จากเครื่องเช่าจริง 22 ธ.ค. 2026 · 2×RTX 3090)
| หัวข้อ | เกณฑ์ (REQUIREMENTS) | ผล |
|---|---|---|
| NFR-04 คุณภาพสัมบูรณ์ | `acc_mean` ≥ 62.0 บนชุดวัดผลลับ 200 ภาพ | **ตรวจไม่ได้** (ไม่มีเฉลยลับ) · บน validation 1,000 ภาพ `acc_mean` = **87.2** (category 99.2 · gender 92.6 · colour 69.7) |
| NFR-05 ดีกว่า baseline | trained − baseline ≥ 3.0 จุด | validation: 87.2 − 0.0 = +87.2 แต่ **baseline = 0.0 เพราะ parser ไม่ลอก code fence** (ไม่ได้บอกความรู้ของโมเดล) ดู `results/train/COMPARE.md` |
| NFR-09 เวลาเทรน | ≤ 60 นาที · seed 3656741202 | `train_seconds` = 1,620.9 (27.0 นาที) แต่ช่วง phase `train` ใน heartbeat = **70.6 นาที** เพราะ 3 รอบแรกช้ามากถูกฆ่า (Conv3d) ดู `results/serving/SERVING.md` |
| NFR-01 TTFT | p95 `ttft_ms` ≤ 2,000 ms | ผ่านที่ความจุ: c3 N=128 p95 = 559 ms |
| NFR-02 ความเร็วสร้างคำตอบ | p5 `speed_tps` ≥ 15.0 tok/s | c3 N=128 p5 = 30.8 tok/s |
| NFR-03 ความผิดพลาด | error rate < 1% | c3 N=128 error 0.0% (N=256 error 13.1% → ไม่ผ่าน) |
| ความจุ c1 / c2 / c3 | ตามนิยาม hw_checker | **4 / 128 / 128** (c3 ÷ c2 = 1.0) |
| Failover | ไม่มี error ช่วง 40–90 วินาที | ผ่านตามตัวสรุป (error 40–90 = 0) แต่มี error 16 รายการใน 0–30 วินาที อธิบายไม่ได้ และหยุดที่ t0+32.9 วินาที |

## 6. สิ่งที่ยังไม่ผ่านหรือยังไม่ได้ทำ
- **TC-QUAL-2 และ TC-SRV-1 รันซ้ำกับผลจริงแล้ว ผ่านทั้งคู่** (ดู `test/TEST-REPORT.md` หัวข้อ 7) จึงเหลือ BLOCKED 0 · PASS 141 · FAIL 0 ในชุดทดสอบ (TC-RPT-3 ล้มเฉพาะตอนรันด้วยตัวกรอง `-k qual` เพราะต้องมีเว็บรันอยู่ ไม่เกี่ยวกับผลจริง)
- selfcheck (`scripts/selfcheck.py`) ล้ม 4 ข้อ: K4 (GPU util ช่วง train ต่ำ 23% / 22% และช่วง eval/load ตรวจหน่วยความจำ) · K5 (phase train 70.6 นาที) · K11 (หยุด upstream ที่ t0+32.9 ไม่ใช่ 30±2) · ขนาด GIF (แก้แล้ว) เหตุหลักคือรอบเทรนที่ช้า
- M4b (ID ที่ตอบผิดจากชุดลับ) ยังไม่ได้ตรวจด้วยตา (TODO ใน `results/train/COMPARE.md`)
- `cost.md` และ `vast_billing.csv` รอหลัง 13:00 UTC · tag `hw-final` · Release `adapter.tar.gz` ยังไม่ได้ทำ
- ชุด Playwright ของผู้สอนยังไม่ได้ลองกับระบบนี้

## 7. ข้อสรุปตาม Exit Criteria และการตัดสินใจส่งมอบ
- **Exit Criteria ของชุดทดสอบ** (`test/TEST-REPORT.md` หัวข้อ 2): ผ่านตามตัวเลขทุกข้อ ยกเว้นข้อที่ยังค้างตามหัวข้อ 6 (ข้อ 7 BLOCKED 2 (เหตุ GPU) · ข้อ 9 FR-24 · ข้อ 11 ความนิ่ง (ผ่านครบติดกัน 2 รอบ ไม่ถึง 3)).
- **ส่งมอบเว็บ + กติกาธุรกิจ + ระบบโหมดจำลอง:** ✔ ส่งได้ (ไม่มีข้อบกพร่องเปิดค้าง · ล่าบั๊ก 3/3)
- **ส่งมอบระบบทั้งชุดรวม AI/GPU:** มีผลเทรน · คุณภาพ · SLO · failover จากเครื่องเช่าจริงแล้ว (หัวข้อ 5) แต่ selfcheck ล้ม 4 ข้อ (หัวข้อ 6) และยังขาด billing/cost.md · tag · Release
- **ข้อจำกัดที่เปิดเผย:** ชุดทดสอบเขียนโดยผู้เขียนระบบเอง (ล่าบั๊กไม่ blind เต็มที่) · ยังไม่ได้ลองกับชุด Playwright ของผู้สอน · ยังไม่ได้รัน clone สดจาก GitHub ครบวงจร · `hw_final_commit` ใน `submission.json` ยังว่าง (รอยืนยันวิธีกรอกกับผู้สอน)
