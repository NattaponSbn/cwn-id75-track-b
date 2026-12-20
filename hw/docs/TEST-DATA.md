# Test Data Specification · Track B ข้อ 4 · ShopSnap

> **ค่าประจำข้อ:** `tag` = `hw-75b-7fhuqx` · ทุกกรณีรันได้ในโหมดจำลอง (`AI_MODE=mock`) ด้วยชื่อไฟล์ตามรูปแบบ `k<หมวด>_f<conf_pct>_d<L>` · `A` = Apparel · `C` = Accessories · `F` = Footwear · `P` = Personal Care · `gender` = Unisex · `colour` = Black
> **กติกาอ้างอิง:** ค่าขอบทั้งหมดตรงกับตาราง "ค่าขอบ" และหัวข้อ 9 ของ `problems/04_shopsnap.md` · ลำดับความรุนแรง G7: `INVALID` > `ALERT` > `WARN` > `OK`
> **สัญลักษณ์:** ภาพทดสอบเป็น **60 × 80** เว้นแต่ระบุขนาดอื่น · S = ด้านสั้นของไฟล์ที่อัปโหลดจริง · ผู้ส่งเป็น `staff1` (`U1`) เว้นแต่ระบุ · "ค่าตั้งต้น mock" = `kA_f90_d100`

---

## 1. R1 · ความมั่นใจของหมวดหมู่ (`conf_pct`)

ภาพ 60 × 80 · L = 100 · หมวด `A` (Apparel) · เงื่อนไขอื่นปกติ ดังนั้นสถานะมาจาก R1 อย่างเดียว

| รหัสทดสอบ | ไฟล์ | `conf_pct` | อยู่ตรงไหนของเส้น | สถานะที่คาดหวัง |
|---|---|---|---|---|
| TC-R1-1 | `kA_f49_d100.jpg` | 49 | ต่ำกว่าเส้น 50 | `ALERT` |
| TC-R1-2 | `kA_f50_d100.jpg` | 50 | เท่ากับเส้น 50 | `WARN` |
| TC-R1-3 | `kA_f51_d100.jpg` | 51 | สูงกว่าเส้น 50 | `WARN` |
| TC-R1-4 | `kA_f79_d100.jpg` | 79 | ต่ำกว่าเส้น 80 | `WARN` |
| TC-R1-5 | `kA_f80_d100.jpg` | 80 | เท่ากับเส้น 80 | `OK` |
| TC-R1-6 | `kA_f81_d100.jpg` | 81 | สูงกว่าเส้น 80 | `OK` |

ค่าสุดขอบเพิ่มเติม (ไม่บังคับ): `kA_f0_d100.jpg` → `ALERT` · `kA_f100_d100.jpg` → `OK`

## 2. R2 · ความยาวคำบรรยาย (L)

ภาพ 60 × 80 · `conf_pct` = 90 · หมวด `A`

| รหัสทดสอบ | ไฟล์ | L | อยู่ตรงไหนของเส้น | สถานะที่คาดหวัง |
|---|---|---|---|---|
| TC-R2-1 | `kA_f90_d19.jpg` | 19 | ต่ำกว่าเส้น 20 | `WARN` |
| TC-R2-2 | `kA_f90_d20.jpg` | 20 | เท่ากับเส้น 20 | `OK` |
| TC-R2-3 | `kA_f90_d21.jpg` | 21 | สูงกว่าเส้น 20 | `OK` |
| TC-R2-4 | `kA_f90_d199.jpg` | 199 | ต่ำกว่าเส้น 200 | `OK` |
| TC-R2-5 | `kA_f90_d200.jpg` | 200 | เท่ากับเส้น 200 | `OK` |
| TC-R2-6 | `kA_f90_d201.jpg` | 201 | สูงกว่าเส้น 200 | `WARN` |

ค่าสุดขอบเพิ่มเติม: `kA_f90_d0.jpg` (คำบรรยายว่าง L = 0) → `WARN`

## 3. R3 · หมวดที่ต้องตรวจฉลาก (ไม่มีค่าขอบ)

ภาพ 60 × 80 · `conf_pct` = 90 · L = 100

| รหัสทดสอบ | ไฟล์ | `category` | สถานะที่คาดหวัง |
|---|---|---|---|
| TC-R3-1 | `kP_f90_d100.jpg` | Personal Care | `WARN` |
| TC-R3-2 | `kA_f90_d100.jpg` | Apparel | `OK` |
| TC-R3-3 | `kC_f90_d100.jpg` | Accessories | `OK` |
| TC-R3-4 | `kF_f90_d100.jpg` | Footwear | `OK` |

## 4. R4 · ภาพเล็กเกิน (S จากไฟล์จริง)

ไฟล์ชื่อเดียวกัน `kA_f90_d100.jpg` (ชื่อไฟล์ไม่มีข้อมูล S) แต่ขนาดภาพต่างกัน · โฟลเดอร์ fixture แยกตามขนาดเพื่อให้ชื่อไฟล์ซ้ำกันได้

| รหัสทดสอบ | ไฟล์ (โฟลเดอร์) | ขนาดภาพ (กว้าง × สูง) | S | สถานะที่คาดหวัง |
|---|---|---|---|---|
| TC-R4-1 | `s49/kA_f90_d100.jpg` | 49 × 80 | 49 | `INVALID` |
| TC-R4-2 | `s50/kA_f90_d100.jpg` | 50 × 80 | 50 | `OK` |
| TC-R4-3 | `s51/kA_f90_d100.jpg` | 51 × 80 | 51 | `OK` |
| TC-R4-4 (เสริม) | `s49l/kA_f90_d100.jpg` | 80 × 49 (แนวนอน) | 49 | `INVALID` (S = min ของ 2 ด้าน) |
| TC-R4-5 (เสริม) | `s50l/kA_f90_d100.jpg` | 80 × 50 | 50 | `OK` |
| TC-R4-6 (เสริม) | `s49/kA_f90_d100.png` | 49 × 80 (PNG) | 49 | `INVALID` (ใช้ได้ทั้ง JPG และ PNG) |

## 5. G7 · ลำดับความรุนแรงเมื่อชนกัน

| รหัสทดสอบ | ไฟล์ | เงื่อนไขที่เข้า | สถานะที่คาดหวัง |
|---|---|---|---|
| TC-PRI-1 | `kP_f40_d100.jpg` (60 × 80) | R1 `ALERT` + R3 `WARN` | `ALERT` |
| TC-PRI-2 | `s49/kA_f40_d100.jpg` (49 × 80) | R1 `ALERT` + R4 `INVALID` | `INVALID` |
| TC-PRI-3 | `kP_f90_d19.jpg` (60 × 80) | R2 `WARN` + R3 `WARN` | `WARN` |
| TC-PRI-4 | `kA_f60_d201.jpg` (60 × 80) | R1 `WARN` + R2 `WARN` | `WARN` |
| TC-PRI-5 | `kA_f49_d19.jpg` (60 × 80) | R1 `ALERT` + R2 `WARN` | `ALERT` |
| TC-PRI-6 | `s49/kP_f40_d19.jpg` (49 × 80) | R1 + R2 + R3 + R4 ทุกข้อ | `INVALID` |

## 6. ชื่อไฟล์ที่ไม่ตรงรูปแบบ

| รหัสทดสอบ | ไฟล์ | ผลของ mock | สถานะ |
|---|---|---|---|
| TC-MOCK-1 | `shirt.jpg` (60 × 80) | ใช้ค่าตั้งต้น `kA_f90_d100` | `OK` |
| TC-MOCK-2 | `kA_f90_d100_a.jpg` (มีข้อความต่อท้าย) | อ่านเป็น `kA_f90_d100` | `OK` |
| TC-MOCK-3 | `kA_f90_d100.png` (PNG 60 × 80) | เท่ากับ JPG | `OK` |

---

## 7. G1 · ขนาดชุด

ไฟล์ตัวเต็มของแต่ละชุดคือ `kA_f90_d100_01.jpg … _NN.jpg` (60 × 80)

| รหัสทดสอบ | จำนวนรูปในชุด | ผลที่คาดหวัง |
|---|---|---|
| TC-G1-1 | 0 (กด `submit-send` โดยไม่เลือกไฟล์) | ปฏิเสธทั้งชุด · `submit-error` แสดงข้อความ · ไม่มีรายการเกิดใหม่ |
| TC-G1-2 | 1 | รับ · 1 `result-row` ได้ `OK` |
| TC-G1-3 | 29 | รับ · ได้ 29 รายการ |
| TC-G1-4 | **30** | **รับ** · 30 `result-row` สถานะสุดท้ายครบภายใน 60 วินาที |
| TC-G1-5 | **31** | **ปฏิเสธทั้งชุด** · จำนวน `result-row` ไม่เพิ่ม (ไม่บันทึกแม้ 30 รายการแรก) |

## 8. G2 · ขนาดและชนิดไฟล์

ไฟล์ขนาดพอดีสร้างเป็น PNG 60 × 80 แล้วเติม chunk ปลอดภัยให้ได้ไบต์ตามที่กำหนด (สคริปต์หัวข้อ 15) · `5 × 1024 × 1024` = **5,242,880** ไบต์

| รหัสทดสอบ | ไฟล์ | ขนาดไฟล์ (ไบต์) | ผลที่คาดหวัง |
|---|---|---|---|
| TC-G2-1 | `size/kA_f90_d100_a.png` | 5,242,879 | รับ · `OK` |
| TC-G2-2 | `size/kA_f90_d100_b.png` | **5,242,880** | **รับ** · `OK` |
| TC-G2-3 | `size/kA_f90_d100_c.png` | **5,242,881** | **ปฏิเสธทั้งชุด** |
| TC-G2-4 | ชุด 3 ไฟล์: 2 ไฟล์ถูกต้อง + `type/anim.gif` | gif | ปฏิเสธทั้งชุด (ไม่บันทึกอีก 2 ไฟล์) |
| TC-G2-5 | `type/pic.webp` | webp | ปฏิเสธ |
| TC-G2-6 | `type/fake.jpg` (ข้อความ `hello` ตั้งชื่อ `.jpg`) | magic bytes ไม่ใช่ JPEG/PNG | ปฏิเสธ |
| TC-G2-7 | `type/empty.png` (0 ไบต์) | 0 | ปฏิเสธ |
| TC-G2-8 | `type/doc.pdf` | pdf | ปฏิเสธ |
| TC-G2-9 | ชุด 2 ไฟล์: `kA_f90_d100.jpg` + `size/…c.png` (5,242,881) | ผสม | ปฏิเสธทั้งชุด · ไม่มีรายการเกิดใหม่แม้ไฟล์แรกถูกต้อง |

(ข้อความ 1–500 ตัวอักษรของ G2 ไม่ใช้ในข้อนี้ เพราะ Input เป็นภาพ)

## 9. G3 · ชุดด่วน

| รหัสทดสอบ | ชุด | ผลที่คาดหวัง |
|---|---|---|
| TC-G3-1 | ติ๊ก `submit-urgent` · 4 รูป | รับ · `data-urgent="true"` ทุกแถว |
| TC-G3-2 | ติ๊ก `submit-urgent` · **5 รูป** | **รับ** · `data-urgent="true"` ทั้ง 5 แถว |
| TC-G3-3 | ติ๊ก `submit-urgent` · **6 รูป** | **ปฏิเสธทั้งชุด** · ไม่มีรายการใด |
| TC-G3-4 | ไม่ติ๊ก · 6 รูป | รับ (เป็นชุดปกติ · `data-urgent="false"`) |

## 10. G4 · ลำดับ 4 : 1 (ใช้ API หยุด/เปิด Dispatcher)

ขั้นตอนมาตรฐาน: `POST /api/test/reset` → `POST /api/test/dispatcher {"paused": true}` → ส่งชุดตามที่ระบุ (`staff1`) → `{"paused": false}` → รอจนครบสถานะสุดท้าย → อ่าน `data-seq` / `data-urgent` ของทุกแถว · ไฟล์ทุกรูป `kA_f90_d100_<กลุ่ม><เลข>.jpg`

| รหัสทดสอบ | ชุดที่ส่งตามลำดับ (ขณะหยุด) | ลำดับ `data-seq` ที่คาดหวัง (U = ด่วน · N = ปกติ) |
|---|---|---|
| TC-G4-1 (V9) | ปกติ 10 (N1–N10) → ด่วน 5 (U1–U5) → ด่วน 5 (U6–U10) | `seq 1–4` = U1–U4 · `5` = N1 · `6–9` = U5–U8 · `10` = N2 · `11–12` = U9–U10 · `13..` = N3–N10 ตามลำดับ · **ไม่มี U ติดกันเกิน 4** · U ทั้ง 10 มี seq < seq ของ N3 (= 13) |
| TC-G4-2 | ด่วน 10 อย่างเดียว (ส่งเป็น 2 ชุด ชุดละ 5) | `seq 1–10` เป็น U ทั้งหมดตามลำดับส่ง (ไม่มีปกติรอ ติดกันกี่รายการก็ได้) |
| TC-G4-3 | ปกติ 3 → ด่วน 5 | `seq 1–4` = U1–U4 · `5` = N1 · `6` = U5 · `7–8` = N2–N3 |
| TC-G4-4 | ปกติ 5 (N1–N5) เท่านั้น | `seq` = 1–5 ตามลำดับส่ง (FIFO) |
| TC-G4-5 | ด่วน 3 (U1–U3) → ปกติ 2 → ด่วน 2 (U4–U5) | `seq 1–3` = U1–U3 · `4` = U4 (ด่วนติดกัน 3 → ถัดไปเป็นด่วนได้) · `5` = N1 (ด่วนติดกัน 4 และมีปกติรอ) · `6` = U5 · `7` = N2 |

หมายเหตุ TC-G4-3: ด่วน 5 ถูกส่งหลังปกติ แต่ด่วนยังถูกหยิบก่อน · TC-G4-5: การหยิบเกิดหลังเปิด Dispatcher ทุกรายการจึงเป็นไปตามกฎ ไม่ขึ้นกับเวลาที่ส่ง

## 11. G5 · ลองซ้ำ 3 ครั้ง

| รหัสทดสอบ | ชุด | ผลที่คาดหวัง |
|---|---|---|
| TC-G5-1 | `kA_f90_d100_fail2.jpg` 1 รูป | สถานะ `OK` · `data-attempts="3"` (ล้มเหลว 2 ครั้ง ครั้งที่ 3 สำเร็จ) |
| TC-G5-2 | `kA_f90_d100_poison.jpg` 1 รูป | สถานะ `ERROR` · `data-attempts="3"` (ไม่มีครั้งที่ 4) |
| TC-G5-3 | ชุด 5 รูป: `…_fail2` · `…_poison` · ปกติ 3 รูป | fail2 → `OK` attempts 3 · poison → `ERROR` attempts 3 · ปกติ 3 รูป → `OK` attempts 1 |
| TC-G5-4 | ส่ง `kA_f90_d100_poison.jpg` อีกครั้งหลัง `ERROR` | รับเป็นรายการใหม่ (ร้านส่งใหม่ได้) · ผลยัง `ERROR` |
| TC-G5-5 | ทุกกรณีข้างต้น | `data-attempts` ไม่เกิน 3 เสมอ · ล็อก NGINX ของรายการ poison มีไม่เกิน 3 คำขอ (นับต่อรายการ ไม่รวม retry ภายในของ NGINX) |

## 12. G6 · เพดาน 429

ขั้นตอนมาตรฐาน: reset → หยุด Dispatcher → ส่งชุดปกติตามตารางเพื่อให้ P ค้าง → อ่าน `telemetry-pending` (= P) → ส่งชุดทดสอบ · ชุดปกติส่งจาก `staff1` และ/หรือ `staff2` (ระบบนับรวมทั้งหมด)

| รหัสทดสอบ | P ก่อนส่ง | n | P + n | ผลที่คาดหวัง |
|---|---|---|---|---|
| TC-G6-1 | 169 (ส่ง 30×5 + 19) | 30 | 199 | รับ |
| TC-G6-2 | 170 (ส่ง 30×5 + 20) | 30 | **200** | **รับ** · `telemetry-pending` = 200 |
| TC-G6-3 | 171 (ส่ง 30×5 + 21) | 30 | **201** | **429** · `Retry-After: 60` · P ยังเป็น 171 |
| TC-G6-4 | 200 | 1 | 201 | 429 · `Retry-After: 60` |
| TC-G6-5 | 178 | 30 | 208 | 429 · `Retry-After: 60` (⌈8 ÷ 8⌉ = 1) |
| TC-G6-6 | 179 | 30 | 209 | 429 · `Retry-After: 120` (⌈9 ÷ 8⌉ = 2) |
| TC-G6-7 | 200 | 30 | 230 | 429 · `Retry-After: 240` (⌈30 ÷ 8⌉ = 4) |
| TC-G6-8 | 200 (ปกติ) | ด่วน 5 | — (ไม่นับ) | **รับ** · P ยังเป็น 200 · `telemetry-pending` = 200 |
| TC-G6-9 | 200 | 0 (ชุดว่าง) | — | ปฏิเสธด้วย G1 (ไม่ใช่ 429) |
| TC-G6-10 | `staff1` ค้าง 100 + `staff2` ค้าง 100 | `staff1` ส่ง 1 | 201 | 429 (P นับทั้งระบบ ไม่ใช่รายหน่วย) |

เมื่อเปิด Dispatcher ต้องได้ P ลดลงจนถึง 0 และส่งชุดปกติได้อีก

## 13. G8 · การแก้ผล · G9–G11 · รายงาน · G12 · สิทธิ์

### 13.1 G8 (ผู้ตรวจทาน `reviewer1` แก้รายการ `kA_f79_d100.jpg` ที่ได้ `WARN` → เป็น `OK`)

| รหัสทดสอบ | ผู้แก้ | `override-reason` | ผลที่คาดหวัง |
|---|---|---|---|
| TC-G8-1 | `reviewer1` | `123456789` (9 ตัวอักษร) | ปฏิเสธ · `override-error` · `data-status` เดิม |
| TC-G8-2 | `reviewer1` | `1234567890` (**10**) | รับ · `data-status="OK"` · `data-original-status="WARN"` |
| TC-G8-3 | `reviewer1` | `12345678901` (**11**) | รับ |
| TC-G8-4 | `reviewer1` | `␣␣123456789␣␣` (9 หลังตัดช่องว่างหัวท้าย) | ปฏิเสธ |
| TC-G8-5 | `reviewer1` | ภาษาไทย: `ตรวจแล้วถูกต้อง` (15 code point) และ `ตรวจแล้ว` (8 code point) | 15 → รับ · 8 → ปฏิเสธ |
| TC-G8-6 | `staff1` | ใด ๆ | ไม่มี `override-open` · เรียก `POST /api/items/:id/override` ได้ 403 |
| TC-G8-7 | `admin1` | ใด ๆ | ส่งงาน/แก้ผลไม่ได้ (403 หรือถูกพากลับ `/login`) |
| TC-G8-8 | `reviewer1` แก้ซ้ำ (OK → ALERT) | `เหตุผลรอบสอง10` | ตาราง `item_overrides` มี 2 แถว (`WARN→OK`, `OK→ALERT`) · `data-original-status` ยัง `WARN` |

### 13.2 G9 · G10 · G11 รายงานรายวัน

ทุกกรณี reset ก่อน · `staff1` ส่งชุดแล้วรอสถานะสุดท้าย · ใช้ `report-row[data-unit="U1"]` ของวันนี้ · รายการแต่ละสถานะสร้างจากไฟล์: OK = `kA_f90_d100` · WARN = `kA_f79_d100` · ALERT = `kA_f40_d100` · INVALID = `s49/kA_f90_d100` · ERROR = `…_poison`

| รหัสทดสอบ | ข้อมูล U1 | `data-ok-rate` | `data-alert` | หมายเหตุ |
|---|---|---|---|---|
| TC-RPT-1 | ไม่มีรายการเลย (reset แล้ว) | `NA` | `none` | `data-total="0"` · ตัวหาร 0 (G9) |
| TC-RPT-2 | INVALID 3 + ERROR 2 เท่านั้น | `NA` | `none` | `data-total="5"` · ไม่นับทั้งสองสถานะ |
| TC-RPT-3 | OK 3 + WARN 1 | `75.0` | `none` | **เท่ากับเส้น 75.0 → ไม่แดง** |
| TC-RPT-4 | OK 3 + WARN 1 + INVALID 5 + ERROR 2 | `75.0` | `none` | `total=11` · INVALID/ERROR ไม่เข้าตัวตั้งและตัวหาร · `n-invalid=5` `n-error=2` |
| TC-RPT-5 | OK 125 + WARN 30 + ALERT 12 (ตัวหาร 167) | `74.9` | `red` | **ต่ำกว่าเส้น 0.1 → แดง** (125 ÷ 167 = 74.850…% ปัดครึ่งขึ้น = 74.9) ส่ง 6 ชุด (ชุดละ ≤ 30) รอให้จบก่อนชุดถัดไปเพื่อไม่เกินเพดาน G6 |
| TC-RPT-6 | OK 127 + WARN 30 + ALERT 12 (ตัวหาร 169) | `75.1` | `none` | **สูงกว่าเส้น 0.1 → ไม่แดง** (127 ÷ 169 = 75.147…%) |
| TC-RPT-7 | OK 1 + WARN 15 (ตัวหาร 16) | `6.3` | `red` | ปัดครึ่งขึ้น: 1 ÷ 16 = 6.25 → **6.3** (ไม่ใช่ 6.2) |
| TC-RPT-8 | OK 3 + WARN 1 + ALERT 1 | `60.0` | `red` | ALERT นับในตัวหาร |
| TC-RPT-9 | ต่อจาก TC-RPT-3: `reviewer1` แก้ WARN 1 รายการ → OK | `100.0` | `none` | รายงานเปลี่ยนตามการแก้ผล (ใช้สถานะหลังแก้) |
| TC-RPT-10 | ต่อจาก TC-RPT-3: `reviewer1` แก้ OK 1 รายการ → INVALID | `66.7` (2 ÷ 3) | `red` | INVALID ออกจากตัวหาร |
| TC-RPT-11 | `staff1` ส่ง 4 รายการ (OK 4) และ `staff2` ส่ง 4 (OK 2 + WARN 2) | U1 `100.0` · U2 `50.0` | U1 `none` · U2 `red` | 2 `report-row` ต่อ 1 วัน แยกหน่วย |
| TC-RPT-12 | ส่งงานก่อน 00:00 Asia/Bangkok (17:00–23:59 UTC ของวันก่อนหน้า) | นับในวันที่ตามเวลาไทย | — | ตรวจด้วยการตั้งค่า `created_at` โดยตรงใน DB (เช่น `2026-12-19T17:30:00Z` = 20 ธ.ค. 00:30 เวลาไทย) |
| TC-CSV-1 | ใช้ข้อมูลของ TC-RPT-11 แล้วกด `report-export-csv` | — | — | บรรทัดแรก `date,unit,total,ok,warn,alert,invalid,error,ok_rate` · แถวละ 1 unit · เช่น `2026-12-20,U1,4,4,0,0,0,0,100.0` และ `2026-12-20,U2,4,2,2,0,0,0,50.0` (ค่า `total`/`ok_rate` ตรง `report-row`) · วันไม่มีข้อมูลได้ `ok_rate` = `NA` |

### 13.3 G12 · สิทธิ์ (4 บัญชี × 5 หน้า)

| รหัสทดสอบ | บัญชี | การกระทำ | ผลที่คาดหวัง |
|---|---|---|---|
| TC-G12-1 | `staff1` ส่ง 2 รายการ · `staff2` ส่ง 2 รายการ | `staff2` เปิด `/results` | เห็นเฉพาะ `data-unit="U2"` 2 แถว · `GET /api/items?unit=U1` ไม่คืนรายการของ U1 |
| TC-G12-2 | `reviewer1` | เปิด `/results` | เห็น 4 แถว (U1 + U2) · มี `override-open` |
| TC-G12-3 | `admin1` | เปิด `/submit` · `/results` · `/report` | ถูกพากลับ `/login` หรือ 403 |
| TC-G12-4 | `staff1` | เปิด `/telemetry` · `/report` | ถูกพากลับ `/login` หรือ 403 |
| TC-G12-5 | `admin1` | เปิด `/telemetry` | เห็น `telemetry-pending` และ `upstream-row` |
| TC-G12-6 | ไม่ล็อกอิน | เปิดทุกหน้า | พากลับ `/login` |
| TC-G12-7 | `admin1` | `POST /api/batches` | 403 · ไม่เกิดรายการ |

## 14. NFR / Failover / โครงสร้างที่ต้องมีข้อมูลทดสอบ

| รหัสทดสอบ | สถานการณ์ | ผลที่คาดหวัง |
|---|---|---|
| TC-LB-1 (V15) | ส่ง 30 รายการปกติ | `upstream-row` 2 แถว · `data-count` > 0 ทั้งคู่ · `nginx_access.log` มี `$upstream_addr` 2 ที่อยู่ |
| TC-FO-1 (V16) | `docker compose stop mock-ai-1` → รอ 10 วินาที → ส่ง 20 รายการ | ได้สถานะสุดท้ายที่ไม่ใช่ `ERROR` ครบ 20 · `upstream-row` ของ `mock-ai-1` ได้ `data-state="down"` |
| TC-KEY-1 | `curl` ไป NGINX โดยไม่มี Bearer / key ผิด | 401 |
| TC-HEALTH-1 | `docker compose up -d --build` ในโฟลเดอร์ clone ใหม่ | `/api/health` → 200 `{"status":"ok"}` ภายใน 600 วินาที |
| TC-TIME-1 | ส่งชุด 30 รายการ `MOCK_DELAY_MS=200` | ได้สถานะสุดท้ายครบภายใน 60 วินาที |

## 15. Unit-level vectors (ตรวจ `rules.ts` และตัวแปลง logprobs โดยไม่ต้องมี UI)

### 15.1 `conf_pct` จาก logprobs (R1)

| Σ logprob ของ token ในค่า `category` | `conf` = exp(Σ) | `conf_pct` ที่คาดหวัง |
|---|---|---|
| `-0.0310 + -0.0102 = -0.0412` | 0.9596… | 95 |
| `ln(0.80)` = `-0.2231435513` | 0.80 (พอดี) | **80** (ต้องไม่ปัดลงเป็น 79 จากความคลาดเคลื่อนทศนิยม) |
| `ln(0.795)` | 0.795 | 79 |
| `ln(0.50)` | 0.50 (พอดี) | **50** |
| `ln(0.495)` | 0.495 | 49 |
| `0.0` | 1.0 | 100 |
| `-20.0` | ≈ 0 | 0 |

### 15.2 `desc_len` (หลังตัดช่องว่างหัวท้าย · นับ Unicode code point)

| `description` | `desc_len` |
|---|---|
| `"␣␣A blue shirt.␣"` | 13 |
| `""` | 0 |
| `"␣␣␣"` | 0 |
| `"เสื้อยืดสีขาว"` (สระ/วรรณยุกต์นับตัวละ 1) | 13 |

### 15.3 อัตราปกติ (G9) แบบจำนวนเต็ม `tenths = floor((2000·ok + d) / (2·d))`

| ok | d | tenths | แสดง | แดง (< 750) |
|---|---|---|---|---|
| 3 | 4 | 750 | 75.0 | ไม่ |
| 125 | 167 | 749 | 74.9 | แดง |
| 127 | 169 | 751 | 75.1 | ไม่ |
| 1 | 16 | 63 | 6.3 | แดง |
| 0 | 0 | — | NA | ไม่ |

### 15.4 `Retry-After` (G6): `max(60, ceil((P + n − 200) / 8) × 60)`

| P + n | 201 | 208 | 209 | 216 | 217 | 230 |
|---|---|---|---|---|---|---|
| `Retry-After` | 60 | 60 | 120 | 120 | 180 | 240 |

---

## 16. วิธีสร้างไฟล์ภาพทดสอบแบบกำหนดผลได้ (`hw/test/e2e/make_fixtures.py`)

สคริปต์ Python (Pillow) สร้างภาพจากสูตรคงที่ จึงได้ไฟล์เหมือนกันทุกครั้ง · ขนาดพอดี 5,242,880 ไบต์ทำโดยแทรก chunk ปลอดภัย `prVt` ก่อน `IEND` ของ PNG

```python
import io, struct, zlib, pathlib
from PIL import Image

OUT = pathlib.Path("hw/test/e2e/fixtures")

def img_bytes(w, h, fmt, seed=0):
    im = Image.new("RGB", (w, h)); px = im.load()
    for x in range(w):
        for y in range(h):
            px[x, y] = ((x * 5 + seed) % 256, (y * 3 + seed) % 256, ((x + y) * 2) % 256)
    b = io.BytesIO()
    im.save(b, fmt, **({"quality": 90} if fmt == "JPEG" else {}))
    return b.getvalue()

def save(rel, w, h, fmt=None):
    p = OUT / rel; p.parent.mkdir(parents=True, exist_ok=True)
    fmt = fmt or ("PNG" if rel.endswith(".png") else "JPEG")
    p.write_bytes(img_bytes(w, h, fmt)); return p

def pad_png_to(path, total):
    data = path.read_bytes(); at = data.rfind(b"IEND") - 4
    need = total - len(data) - 12; assert need >= 0
    body = b"\0" * need
    chunk = struct.pack(">I", need) + b"prVt" + body + struct.pack(">I", zlib.crc32(b"prVt" + body) & 0xFFFFFFFF)
    path.write_bytes(data[:at] + chunk + data[at:])
    assert path.stat().st_size == total

# R1 / R2 / R3 (60 x 80)
for c in (49, 50, 51, 79, 80, 81, 0, 100, 40, 60): save(f"s60/kA_f{c}_d100.jpg", 60, 80)
for d in (0, 19, 20, 21, 199, 200, 201): save(f"s60/kA_f90_d{d}.jpg", 60, 80)
for k in "PCFA": save(f"s60/k{k}_f90_d100.jpg", 60, 80)
for name in ("kP_f40_d100", "kP_f90_d19", "kA_f60_d201", "kA_f49_d19", "shirt", "kA_f90_d100_a"): save(f"s60/{name}.jpg", 60, 80)
save("s60/kA_f90_d100.png", 60, 80)
# R4: เฉพาะขนาดต่างกัน ชื่อไฟล์เหมือนกัน
for folder, (w, h) in {"s49": (49, 80), "s50": (50, 80), "s51": (51, 80), "s49l": (80, 49), "s50l": (80, 50)}.items():
    for name in ("kA_f90_d100", "kA_f40_d100", "kP_f40_d19"): save(f"{folder}/{name}.jpg", w, h)
save("s49/kA_f90_d100.png", 49, 80)
# G2 ขนาดพอดี
for suf, size in (("a", 5242879), ("b", 5242880), ("c", 5242881)):
    pad_png_to(save(f"size/kA_f90_d100_{suf}.png", 60, 80), size)
# G2 ชนิดผิด
(OUT / "type").mkdir(parents=True, exist_ok=True)
Image.new("RGB", (60, 80)).save(OUT / "type/anim.gif"); Image.new("RGB", (60, 80)).save(OUT / "type/pic.webp")
(OUT / "type/fake.jpg").write_bytes(b"hello"); (OUT / "type/empty.png").write_bytes(b"")
(OUT / "type/doc.pdf").write_bytes(b"%PDF-1.4\n%%EOF\n")
# ชุดใหญ่ (G1/G4/G6): kA_f90_d100_<NN>.jpg และกลุ่ม N/U
for i in range(1, 32): save(f"bulk/kA_f90_d100_{i:02d}.jpg", 60, 80)
for g in "NU":
    for i in range(1, 11): save(f"bulk/kA_f90_d100_{g}{i:02d}.jpg", 60, 80)
for kind in ("fail2", "poison"): save(f"s60/kA_f90_d100_{kind}.jpg", 60, 80)
```
