# Software Requirements Specification · Track B ข้อ 4 · ShopSnap

> **ค่าประจำข้อ:** เลขผู้สอบ `75` · แทร็ก B · ข้อ 4 · `nonce` = `7fhuqxvpywzk` · `tag` / `STUDENT_TAG` = `hw-75b-7fhuqx` · `SEED` = `3656741202`
> **อ้างอิง:** [โจทย์กลาง](../../../Teaching_CWN2026/05_Final_Homework/README.md) · [โจทย์ข้อ 4](../../../Teaching_CWN2026/05_Final_Homework/problems/04_shopsnap.md) · [USER-STORIES.md](USER-STORIES.md)
> **หลักการ:** ค่าตัวเลขทุกค่าในเอกสารนี้ต้องตรงกับไฟล์โจทย์ · ค่าขอบเทียบด้วยจำนวนเต็ม (0.80 เทียบเป็น 80 · 75.0 เทียบเป็น 750 ในหน่วยหนึ่งส่วนสิบ)

---

## 1. Functional Requirements (FR)

| รหัส | เรื่อง | ข้อกำหนด |
|---|---|---|
| FR-01 | เข้า/ออกจากระบบ | `/login` รับ `login-username` · `login-password` · `login-submit` · รหัสผิดแสดง `login-error` และไม่สร้าง session · มี 4 บัญชีตามโจทย์ (`staff1` · `staff2` · `reviewer1` · `admin1`) รหัสผ่านเดียวกัน `Hw-test-pass` |
| FR-02 | สิทธิ์ (G12) | บังคับสิทธิ์ทั้งหน้าเว็บและ API: ผู้ส่งงานเห็นเฉพาะ unit ตัวเอง · ผู้ตรวจทานเห็นทุก unit แก้ผล ดูรายงาน · ผู้ดูแลระบบเข้าได้เฉพาะ `/telemetry` · ไม่มีสิทธิ์ → redirect `/login` (หน้าเว็บ) หรือ 403 (API) |
| FR-03 | ส่งชุดภาพ | `/submit` เลือกหลายไฟล์ด้วย `submit-files` · checkbox `submit-urgent` · ปุ่ม `submit-send` · ข้อความปฏิเสธที่ `submit-error` · ส่งผ่าน `POST /api/batches` (multipart) |
| FR-04 | ตรวจชุดแบบ atomic | ตรวจ G1 · G2 · G3 (และ G6 สำหรับชุดปกติ) ก่อนบันทึกใด ๆ · ผิดข้อใดปฏิเสธทั้งชุดและ **ไม่บันทึกรายการใดของชุดนั้น** (ไม่เหลือแถวในฐานข้อมูลและไม่เหลือไฟล์บนดิสก์) |
| FR-05 | อ่านขนาดภาพจริง | ตอนรับไฟล์ ให้อ่านความกว้าง × ความสูงจาก header ของไฟล์ JPG/PNG ที่อัปโหลดจริง (ทั้งโหมด `mock` และ `gpu`) แล้วเก็บ `short_side_px` = min(กว้าง, สูง) = S · **ห้ามอนุมานจากชื่อไฟล์** |
| FR-06 | Outbox | บันทึก 1 แถวต่อ 1 รายการ สถานะ `QUEUED` พร้อม `enqueue_order` เพิ่มขึ้นเสมอ ในธุรกรรมเดียวกับการตรวจ G6 |
| FR-07 | Dispatcher: ลำดับหยิบ | หยิบรายการตาม G4 (ด่วนก่อน · 4 : 1 · FIFO ในกลุ่มเดียวกัน) ด้วย `FOR UPDATE SKIP LOCKED` · ตั้ง `PROCESSING` และออกเลข `data-seq` (เริ่มที่ 1 เพิ่มทีละ 1 ทั้งระบบ) ตอนหยิบครั้งแรก |
| FR-08 | Dispatcher: เรียก NGINX | 1 HTTP คำขอต่อ 1 รายการ ไปที่ `${AI_BASE_URL}/v1/chat/completions` พร้อม `Authorization: Bearer <AI_API_KEY>` · เก็บ `X-Upstream` และ `X-Request-Id` ตามที่ได้รับ ไม่สร้างเอง |
| FR-09 | ลองซ้ำ (G5) | ส่งไม่สำเร็จ (HTTP ≠ 200 · timeout 60 วินาที · เชื่อมต่อไม่ได้ · แปลงคำตอบไม่ได้) → ลองใหม่ รวมไม่เกิน 3 ครั้ง · ครบ 3 ครั้งแล้วไม่สำเร็จ → `ERROR` · เก็บ `attempts` (0–3) |
| FR-10 | แปลงคำตอบโมเดล | `raw.text` เป็น JSON ช่อง `category` · `gender` · `colour` · `description` → `answer` = `{category, gender, colour, conf_pct, desc_len}` (ตัดช่องว่างหัวท้าย) · `conf_pct` = ⌊exp(Σ logprob ของ token ที่เป็นค่าของ `category`) × 100⌋ คิดจาก `logprobs` ของ vLLM **ไม่ให้โมเดลพิมพ์ตัวเลขความมั่นใจ** · `desc_len` = จำนวน Unicode code point ของ `description` หลังตัดช่องว่างหัวท้าย · แปลง JSON ไม่ได้ → `answer = null` → นับเป็นล้มเหลวของ G5 |
| FR-11 | เครื่องคิดสถานะ | ฟังก์ชันเดียว `classifyItemStatus(answer, S)` ใน `web/lib/rules.ts` คิด R1–R4 + G7 ใช้ทั้งโหมด `mock` และ `gpu` (ฝั่ง GPU ส่งกลับเฉพาะผลโมเดล) |
| FR-12 | เพดาน 429 (G6) | ชุดปกติ: P = จำนวนรายการปกติ `QUEUED` + `PROCESSING` ทั้งระบบ · รับเมื่อ P + n ≤ 200 · เกินตอบ HTTP 429 + `Retry-After` · ชุดด่วนไม่นับและไม่โดน |
| FR-13 | หน้าผล | `/results` แสดง `result-row` ทุกรายการที่มีสิทธิ์เห็นในหน้าเดียว ไม่แบ่งหน้า (รองรับ ≥ 300 แถว) รายการใหม่อยู่บน · แถวมี attribute `data-item` · `data-unit` · `data-urgent` · `data-status` · `data-original-status` · `data-seq` · `data-attempts` · `data-upstream` · `data-request-id` |
| FR-14 | แก้ผล (G8) | `override-open` (เห็นเฉพาะผู้ตรวจทาน) → กล่องโต้ตอบ `override-status` · `override-reason` · `override-submit` · `override-error` · เหตุผลหลังตัดช่องว่างหัวท้าย ≥ 10 ตัวอักษรจึงรับ |
| FR-15 | ประวัติการแก้ | แต่ละการแก้เก็บ `prev_status` · `new_status` · `reason` · ผู้แก้ · เวลา · `data-original-status` ของแถวคงสถานะที่ระบบติดไว้ครั้งแรก |
| FR-16 | รายงานรายวัน | `/report` ใช้ `report-date` (ค่าเริ่มต้นวันนี้ Asia/Bangkok) · `report-row` 1 แถวต่อ 1 unit พร้อม `data-unit` · `data-ok-rate` · `data-alert` · `data-total` · `data-n-ok` · `data-n-warn` · `data-n-alert` · `data-n-invalid` · `data-n-error` · ใช้สถานะหลังการแก้ผล |
| FR-17 | ส่งออก CSV (G11) | `report-export-csv` ดาวน์โหลดไฟล์ที่มีหัวคอลัมน์ `date,unit,total,ok,warn,alert,invalid,error,ok_rate` ตัวเลขตรงกับ `report-row` ของวันที่เลือก |
| FR-18 | Telemetry | `/telemetry` แสดง `telemetry-pending` (= P) และ `upstream-row` (1 แถวต่อ upstream: `data-upstream` · `data-state` `up`/`down` · `data-count`) |
| FR-19 | API ทดสอบ | เมื่อ `ENABLE_TEST_API=1` และมี `X-Test-Key: hw-test-key`: `POST /api/test/reset` และ `POST /api/test/dispatcher` `{"paused": bool}` · ไม่มี key → 401/403 · `ENABLE_TEST_API=0` → 404 |
| FR-20 | Health และ build stamp | `GET /api/health` → 200 `{"status":"ok"}` · ทุกหน้ามี `build-stamp` แสดง `STUDENT_TAG` · `AI_MODE` · commit สั้น · เวลา UTC ของเซิร์ฟเวอร์ |
| FR-21 | mock-ai | `mock-ai-0` · `mock-ai-1` ตอบตามชื่อไฟล์ `k<หมวด>_f<conf_pct>_d<L>` (ค่าตั้งต้น `kA_f90_d100`) ด้วย API contract เดียวกับ vLLM รวม `logprobs` · หน่วงเวลา `MOCK_DELAY_MS` · `poison` → 500 ทุกครั้ง · `fail2` → 500 สองครั้งแรกของรายการ |
| FR-22 | NGINX | ตรวจ API key (ไม่ถูก → 401) · `least_conn` · Passive Failover (`proxy_next_upstream error timeout non_idempotent`) · แนบ `X-Upstream` และ `X-Request-Id` · เขียนล็อกรูปแบบ `hw` ลง `hw/app/logs/nginx_access.log` |
| FR-23 | Pipeline โมเดล | เทรน LoRA ตามโจทย์ (แถว 1,000–8,999) · วัด validation (แถว 9,000–9,999) และชุดวัดผลลับ ทั้ง Baseline และโมเดลที่เทรน ด้วยสูตร `acc_*` ของโจทย์ · prompt เดียวกัน (`results/train/prompt.md`) ใช้ทั้ง Baseline · โมเดลที่เทรน · Serving benchmark |
| FR-24 | Serving benchmark | วัดความจุ 3 แบบและ Failover ตามโจทย์กลาง ได้ `ttft_ms` และ `speed_tps` ต่อคำขอที่สำเร็จ |

---

## 2. Business Rules (BR) — G1–G12 และ R1–R4 (ครบ 16 ข้อ)

### 2.1 กติกากลาง G1–G12

คอลัมน์ "ค่าขอบ" ให้ 3 จุด = ต่ำกว่าเส้น · เท่ากับเส้น · สูงกว่าเส้น (หรือ 3 กรณีสำคัญของกติกา) ตรงกับโจทย์กลางและไฟล์โจทย์ข้อ 4

| รหัส | กติกา | ค่าขอบ 3 จุด | ผลที่คาดหวัง |
|---|---|---|---|
| BR-G1 | ขนาดชุด 1–30 รูป | 29 รูป · 30 รูป · 31 รูป และ 0 รูป | 29 → รับ · **30 → รับ** · **31 → ปฏิเสธทั้งชุด** · **0 → ปฏิเสธ** (1 รูป → รับ) |
| BR-G2 | ภาพ JPG/PNG ≤ 5 MB = 5 × 1024 × 1024 = 5,242,880 ไบต์ · มีรายการใดผิด ปฏิเสธทั้งชุด · (ข้อความ 1–500 ตัวอักษรไม่ใช้ในข้อนี้ เพราะ Input เป็นภาพ) | 5,242,879 · 5,242,880 · 5,242,881 ไบต์ | 5,242,879 → รับ · **5,242,880 → รับ** · **5,242,881 → ปฏิเสธทั้งชุด** · ไฟล์ผิดชนิด (เช่น `.gif` `.webp` ไฟล์ข้อความที่ตั้งชื่อ `.jpg`) → ปฏิเสธทั้งชุด |
| BR-G3 | ชุดด่วนไม่เกิน 5 รายการ | ชุดด่วน 4 · 5 · 6 รูป | 4 → รับ · **5 → รับ** · **6 → ปฏิเสธทั้งชุด** |
| BR-G4 | ลำดับ 4 : 1 · ด่วนก่อนปกติ · ในกลุ่มเดียวกันเรียงตามเวลาที่รับ · วัดจาก `data-seq` | ด่วนติดกัน 3 · 4 · ไม่มีปกติรอ | **ด่วนติดกัน 3 → รายการถัดไปเป็นด่วนได้** · **ด่วนติดกัน 4 และมีปกติรอ → ถัดไปต้องเป็นปกติ** · **ไม่มีปกติรอ → ด่วนติดกันกี่รายการก็ได้** |
| BR-G5 | ลองซ้ำรวมไม่เกิน 3 ครั้ง (HTTP ≠ 200 หรือเกิน 60 วินาที) | ล้มเหลว 2 ครั้ง · 3 ครั้ง · ครั้งที่ 4 | **ล้มเหลว 2 ครั้งแล้วครั้งที่ 3 สำเร็จ → ได้ผลปกติ** · **ล้มเหลว 3 ครั้ง → `ERROR`** · **ไม่มีครั้งที่ 4 (`data-attempts` ≤ 3)** |
| BR-G6 | P + n ≤ 200 รับ · เกิน → HTTP 429 + `Retry-After` = max(60, ⌈(P + n − 200) ÷ 8⌉ × 60) วินาที · ชุดด่วนไม่นับ | P + n = 199 · 200 · 201 | 199 → รับ · **200 → รับ** · **201 → 429 `Retry-After: 60`** (ตัวอย่างเพิ่ม: P + n = 208 → 60 · 209 → 120) |
| BR-G7 | ลำดับสถานะ `INVALID` > `ALERT` > `WARN` > `OK` | ไม่มีเส้นตัวเลข: 3 กรณีชน | `kP_f40_d100` (R1+R3) → `ALERT` · `kA_f40_d100` ภาพ 49 × 80 → `INVALID` · `kP_f90_d19` (R2+R3) → `WARN` |
| BR-G8 | แก้ผลได้เฉพาะผู้ตรวจทาน · เหตุผล ≥ 10 ตัวอักษรหลังตัดช่องว่างหัวท้าย · เก็บสถานะเดิม ผู้แก้ เวลา | เหตุผล 9 · 10 · 11 ตัวอักษร | 9 → ปฏิเสธ (`override-error`) · **10 → รับ** · **11 → รับ** |
| BR-G9 | อัตราปกติรายวัน = `OK ÷ (OK + WARN + ALERT) × 100` ปัดครึ่งขึ้นเหลือ 1 ตำแหน่ง · ใช้สถานะหลังแก้ · ไม่นับ `INVALID` `ERROR` · ตัวหาร 0 → `NA` · วันตาม Asia/Bangkok | ตัวหาร 0 · ครึ่งพอดี · 75.0 | ตัวหาร 0 → **`NA`** · 1 ÷ 16 = 6.25 → **6.3** (ปัดครึ่งขึ้น) · 3 ÷ 4 → **75.0** |
| BR-G10 | อัตราปกติ **ต่ำกว่า** 75.0 → แดง (`data-alert="red"`) | 74.9 · 75.0 · 75.1 | **74.9 → แดง** · **75.0 → ไม่แดง** · **75.1 → ไม่แดง** · `NA` → ไม่แดง |
| BR-G11 | CSV คอลัมน์ `date,unit,total,ok,warn,alert,invalid,error,ok_rate` | ไม่มีเส้นตัวเลข: 3 กรณีของไฟล์ | หัวคอลัมน์ถูกลำดับ · 1 แถวต่อ unit · `ok_rate` ตรง `data-ok-rate` (รวมค่า `NA`) |
| BR-G12 | สิทธิ์: ผู้ส่งงาน = ส่งและดูหน่วยตัวเอง · ผู้ตรวจทาน = ดูทุกหน่วย แก้ผล ดูรายงาน · ผู้ดูแลระบบ = `/telemetry` อย่างเดียว | ไม่มีเส้นตัวเลข: ตรวจเมทริกซ์ 4 บัญชี × 5 หน้า | `staff2` ไม่เห็น `U1` · `admin1` ส่ง/แก้ไม่ได้ · `staff1` เปิด `/telemetry` ไม่ได้ |

### 2.2 กติกาเฉพาะโจทย์ R1–R4 (ตรงกับตาราง "ค่าขอบ" ในไฟล์โจทย์ข้อ 4 ทุกค่า)

ภาพทดสอบขนาด 60 × 80 เว้นแถวของ R4 · `L` = `desc_len` · `S` = ด้านสั้นของภาพที่อัปโหลด

| รหัส | เรื่อง | เงื่อนไข → สถานะ | เส้น | ต่ำกว่าเส้น | เท่ากับเส้น | สูงกว่าเส้น |
|---|---|---|---|---|---|---|
| BR-R1a | ความมั่นใจของหมวดหมู่ (`conf_pct` ได้จาก logprobs ของ token ในค่า `category`) | `conf_pct` ≥ 80 → `OK` · 50–79 → `WARN` · < 50 → `ALERT` | `conf_pct` = 80 | `kA_f79_d100` → `WARN` | `kA_f80_d100` → `OK` | `kA_f81_d100` → `OK` |
| BR-R1b | (เส้นล่างของ R1) | เช่นเดียวกับแถวบน | `conf_pct` = 50 | `kA_f49_d100` → `ALERT` | `kA_f50_d100` → `WARN` | `kA_f51_d100` → `WARN` |
| BR-R2a | ความยาวคำบรรยาย L (หลังตัดช่องว่างหัวท้าย) | L < 20 หรือ L > 200 → อย่างน้อย `WARN` | L = 20 | `kA_f90_d19` → `WARN` | `kA_f90_d20` → `OK` | `kA_f90_d21` → `OK` |
| BR-R2b | (เส้นบนของ R2) | เช่นเดียวกับแถวบน | L = 200 | `kA_f90_d199` → `OK` | `kA_f90_d200` → `OK` | `kA_f90_d201` → `WARN` |
| BR-R3 | หมวดที่ต้องตรวจฉลาก | `category` = `Personal Care` → อย่างน้อย `WARN` | ไม่มีค่าขอบ (3 หมวด) | `kC_f90_d100` → `OK` | `kP_f90_d100` → `WARN` | `kA_f90_d100` → `OK` · `kF_f90_d100` → `OK` |
| BR-R4 | ภาพเล็กเกิน (S จากไฟล์จริง) | S < 50 → `INVALID` | S = 50 | ภาพ 49 × 80 → `INVALID` | ภาพ 50 × 80 → `OK` | ภาพ 51 × 80 → `OK` |

(BR-R3 ไม่มีเส้นตัวเลข: ตามโจทย์ใช้ 3 กรณี `kP_f90_d100` → `WARN` · `kC_f90_d100` และ `kF_f90_d100` → `OK`; คอลัมน์ "ต่ำกว่า/เท่ากับ/สูงกว่า" ของแถวนี้จึงเป็นเพียงการจัดกลุ่มกรณี ไม่ใช่ค่าตัวเลข)

**ตารางตัดสินรวม (G7 ซ้อน R1–R4)** — สถานะสุดท้ายของรายการที่ประมวลผลสำเร็จ:

```
status = INVALID                       ถ้า S < 50
       = ALERT                         ถ้า conf_pct < 50
       = WARN                          ถ้า 50 ≤ conf_pct ≤ 79  หรือ  L < 20  หรือ  L > 200  หรือ  category = "Personal Care"
       = OK                            นอกจากนี้
```

รายการที่ประมวลผลไม่สำเร็จครบ 3 ครั้ง → `ERROR` (ไม่เข้า G7 เพราะไม่มีผลโมเดล)

---

## 3. Non-Functional Requirements (NFR) — 11 ข้อ

| รหัส | ด้าน | ข้อกำหนด (ตัวเลข) | วิธีวัด | ที่มา |
|---|---|---|---|---|
| NFR-01 | ประสิทธิภาพ: เวลารอโทเคนแรก | **p95 ของ `ttft_ms` ≤ 2,000 ms** (คำขอที่สำเร็จ) | `loadgen_raw.jsonl` (`t_first − t_start`) | โจทย์ข้อ 4 หัวข้อ 8 · L84 |
| NFR-02 | ประสิทธิภาพ: ความเร็วสร้างคำตอบ | **p5 ของ `speed_tps` ≥ 15.0 token/วินาที** | `loadgen_raw.jsonl` (`completion_tokens ÷ (t_end − t_first)`) | โจทย์ข้อ 4 หัวข้อ 8 · L84 |
| NFR-03 | ความน่าเชื่อถือ: อัตราผิดพลาด | **error rate < 1%** ของคำขอทั้งหมดในช่วงที่วัด | `loadgen_raw.jsonl` | โจทย์ข้อ 4 หัวข้อ 8 · L84 |
| NFR-04 | คุณภาพโมเดล: เกณฑ์สัมบูรณ์ | **`acc_mean` ของโมเดลที่เทรน ≥ 62.0** บนชุดวัดผลลับ 200 ภาพ | `predictions.jsonl` เทียบเฉลย (สูตรหัวข้อ 6 ของโจทย์) | โจทย์ข้อ 4 หัวข้อ 7 (C2c) · L76 |
| NFR-05 | คุณภาพโมเดล: ดีกว่า Baseline | **`acc_mean`(trained) − `acc_mean`(baseline) ≥ 3.0** จุดเปอร์เซ็นต์ | เทียบ `predictions.jsonl` กับ `baseline_predictions.jsonl` | โจทย์ข้อ 4 หัวข้อ 7 (C2b) · L78 |
| NFR-06 | การเปิดระบบ | หลังคำสั่งที่ 3 `GET /api/health` ตอบ 200 `{"status":"ok"}` ภายใน **600 วินาที** โดยไม่แก้ไฟล์ใด | `docker compose up -d --build` แล้ว poll | README ข้อกำหนดเว็บ ส่วน 1 |
| NFR-07 | เวลาประมวลผลชุด | ชุด 30 รายการได้สถานะสุดท้ายครบภายใน **60 วินาที** (โหมดจำลอง `MOCK_DELAY_MS=200`) | Playwright | README ข้อกำหนดเว็บ ส่วน 1 |
| NFR-08 | ความทนทาน (Failover) | ปิด `mock-ai-1` รอ 10 วินาที แล้วส่ง 20 รายการ → ได้สถานะสุดท้ายที่ไม่ใช่ `ERROR` ครบ 20 · หน่วงรอต่อครั้ง ≤ **60 วินาที** (G5) | Playwright (V16) | L94 · G5 |
| NFR-09 | เวลาเทรน | ช่วง `train` ≤ **60 นาที** · seed = `3656741202` · ใช้ข้อมูลเฉพาะแถว 1,000–8,999 (train) และ 9,000–9,999 (val) | `train-log.csv` · `train-config.json` | โจทย์ข้อ 4 หัวข้อ 2–3 |
| NFR-10 | ความปลอดภัย | ทุกคำขอไป NGINX ตรวจ Bearer API key (ไม่ถูก → 401) · ไฟล์ config ที่ commit ห้ามมี API key จริง · รูปชุดวัดผลลับไม่ออกนอกเครื่องที่เช่า · รหัสผ่านเก็บเป็น hash · `upstream` ในล็อกเป็น `127.0.0.1` เท่านั้น (โหมด GPU) | ตรวจ config / ล็อก | L94 · README |
| NFR-11 | ความถูกต้องของข้อมูล | ผลของกติกา R1–R4 / G7 ต้องคำนวณซ้ำได้ตรงจาก `raw` ของโมเดลและ S ที่เก็บไว้ · ภาพ ≤ 5 MB เมื่อเข้ารหัส base64 ผ่าน NGINX ต้องไม่ถูกตัด (`client_max_body_size 32m`) | unit test ของ `rules.ts` | README G · รูปแบบล็อก NGINX |

---

## 4. ตารางเชื่อมโยง User Story → Requirement (Traceability Matrix)

ทุกเรื่อง **Must** มี Requirement ≥ 1 ข้อ (ตรวจแล้ว 21 เรื่อง)

| User Story | ความสำคัญ | FR | BR | NFR |
|---|---|---|---|---|
| US-01 | Must | FR-01 · FR-02 · FR-13 | BR-G12 | NFR-10 |
| US-02 | Must | FR-03 · FR-04 · FR-06 | BR-G1 | NFR-07 |
| US-03 | Must | FR-04 | BR-G1 | — |
| US-04 | Must | FR-04 · FR-05 | BR-G2 | NFR-11 |
| US-05 | Must | FR-03 · FR-04 · FR-13 | BR-G3 | — |
| US-06 | Must | FR-07 · FR-13 | BR-G4 | — |
| US-07 | Must | FR-08 · FR-10 · FR-21 · FR-23 | — | NFR-04 · NFR-05 |
| US-08 | Must | FR-10 · FR-11 | BR-R1a · BR-R1b · BR-G7 | NFR-11 |
| US-09 | Must | FR-10 · FR-11 | BR-R2a · BR-R2b | NFR-11 |
| US-10 | Must | FR-11 | BR-R3 | NFR-11 |
| US-11 | Must | FR-05 · FR-11 | BR-R4 | NFR-11 |
| US-12 | Must | FR-11 | BR-G7 | NFR-11 |
| US-13 | Must | FR-14 · FR-02 | BR-G8 · BR-G12 | — |
| US-14 | Must | FR-15 · FR-13 | BR-G8 | — |
| US-15 | Must | FR-16 | BR-G9 | — |
| US-16 | Must | FR-16 | BR-G9 · BR-G10 | — |
| US-17 | Should | FR-17 | BR-G11 | — |
| US-18 | Must | FR-13 · FR-02 | BR-G12 | — |
| US-19 | Must | FR-18 · FR-02 | BR-G12 | NFR-08 |
| US-20 | Must | FR-09 · FR-21 | BR-G5 | NFR-08 |
| US-21 | Should | FR-03 | BR-G5 | — |
| US-22 | Must | FR-12 · FR-06 | BR-G6 | — |
| US-23 | Must | FR-08 · FR-22 | — | NFR-08 · NFR-10 |
| US-24 | Must | FR-23 | — | NFR-04 · NFR-05 · NFR-09 |
| US-25 | Should | FR-24 | — | NFR-01 · NFR-02 · NFR-03 |
| US-26 | Could | FR-13 | — | NFR-07 |

### 4.1 ตรวจกลับ: Requirement ที่ไม่มี Story รองรับ

FR-19 (API ทดสอบ) · FR-20 (health / build stamp) เป็นข้อกำหนดของเว็บเพื่อการตรวจในโจทย์กลาง (README) ไม่ได้มาจากบทสัมภาษณ์ · NFR-06 เป็นข้อกำหนดของ README เช่นกัน
