# Test Plan · ShopSnap (โจทย์ข้อ 4 · แทร็ก B) · ระยะ D2

**ระบบ:** ShopSnap · **ป้ายเครื่อง (`STUDENT_TAG`):** `hw-75b-7fhuqx` · **โหมดที่ทดสอบ:** `AI_MODE=mock` (`MOCK_DELAY_MS=200`) · **เกณฑ์สีแดง G10 ของข้อนี้:** อัตราปกติ **< 75.0**
**เอกสารอ้างอิง:** [REQUIREMENTS.md](../docs/REQUIREMENTS.md) (FR-01…FR-24 · BR-G1…BR-G12 · BR-R1a/R1b/R2a/R2b/R3/R4) · [TEST-DATA.md](../docs/TEST-DATA.md) · [DESIGN.md](../docs/DESIGN.md) · [USER-STORIES.md](../docs/USER-STORIES.md) · โจทย์ `problems/04_shopsnap.md` (หัวข้อ 4 รูปแบบจำลอง · 5 กติกา R1–R4 · 9 Test Case ขั้นต่ำ) · โจทย์กลาง `README.md` (กติกากลาง G1–G12 · ระยะ D · ข้อกำหนดของเว็บเพื่อการตรวจ ส่วน 1–5 · รูปแบบล็อก NGINX · เกณฑ์ D1–D5)
**สถานะเอกสาร:** แผนก่อนรัน — เอกสารนี้ **ไม่มีผลการรัน** · ผลรายข้อจริงจะบันทึกใน `test/TEST-REPORT.md` (D4) และ `test/BUG-HUNT.md` (D5) หลังรันสคริปต์ใน `test/e2e/` · จำนวน Test Case ทั้งหมด **141 ข้อ** (นับด้วยสคริปต์จากตารางหัวข้อ 2)
**ฉบับ:** แก้ไขครั้งที่ 1 (2026-12-21) ตามผลตรวจไขว้ `test/PLAN-REVIEW.md` · รายการแก้ดูหัวข้อ 6 · ข้อที่ไม่แก้ตามข้อเสนอดูหัวข้อ 7

---

## 1. ขอบเขต กลยุทธ์ สภาพแวดล้อม และข้อมูล

### 1.1 ขอบเขต

| อยู่ในขอบเขต (ทดสอบในระยะ D) | นอกขอบเขต (เหตุผล) |
|---|---|
| กติกาสถานะ R1–R4 ที่ค่าขอบ 3 จุดทุกเส้น · ลำดับ G7 เมื่อหลายกติกาชนกัน · รูปแบบชื่อไฟล์ของ mock `k<A\|C\|F\|P>_f<conf_pct>_d<L>` · S อ่านจาก header ของไฟล์จริง | โหมด `AI_MODE=gpu` · Qwen3-VL จริง · เครื่องเช่า Vast.ai (ระยะ M/C) |
| กติกากลาง G1–G12 ทั้งหน้าเว็บและ API จริงของเว็บ (`/api/submit` · `/api/override` · `/api/results` · `/api/report` · `/api/report/csv` · `/api/telemetry` · `/api/auth/*` · `/api/health` · `/api/test/*`) | NFR-01/02/03 (p95 `ttft_ms` ≤ 2,000 ms · p5 `speed_tps` ≥ 15.0 · error < 1% บน GPU) → วัดจริงในระยะ C3 · แผนนี้ตรวจเฉพาะสูตรและไฟล์ (TC-SRV-1) |
| Dispatcher: ลำดับ 4 : 1 · ลองซ้ำ 3 ครั้ง · เพดาน 429 · Outbox แบบ atomic · เลข `data-seq` | NFR-04/05/09 (`acc_mean` ≥ 62.0 · ดีกว่า Baseline ≥ 3.0 · เทรน ≤ 60 นาที) → ระยะ M · แผนนี้ตรวจสูตร `acc_*` และไฟล์หลักฐาน (TC-QUAL-1/2) |
| NGINX ของโหมดจำลอง: ตรวจ API key · `least_conn` · Failover · ล็อกรูปแบบ `hw` · `X-Upstream`/`X-Request-Id` | กติกาข้อความ 1–500 ตัวอักษรของ G2 (Input ข้อนี้เป็นภาพ ตาม BR-G2) |
| รายงานรายวัน อัตราปกติ สีแดง CSV · วันตาม Asia/Bangkok (รวม TC ที่ผูกกับเวลา) | เส้นทาง G5 แบบ "เกิน 60 วินาที" (mock หน่วงได้เฉพาะ `MOCK_DELAY_MS` ทั้งระบบ ต้องตั้ง ≥ 60,000 ms และรีสตาร์ต ซึ่งทำให้ทุกรายการ ERROR · ครอบเส้นทางล้มเหลวด้วย HTTP 500 แทน) |
| สิทธิ์ 4 บัญชี × 5 หน้า + API · `build-stamp` · `/api/health` · API ทดสอบ | เส้นทาง FR-10 "แปลง JSON ไม่ได้ → `answer = null`" (mock ตอบ JSON ถูกเสมอ) — ครอบทางอ้อมด้วย `poison` (นับเป็นล้มเหลวของ G5 เหมือนกัน) · ระบุในความเสี่ยงข้อ 9 |
| โหมด `BUG_MODE=1` แบบไม่ดูเฉลย (D5) | ความปลอดภัยเชิงลึก (SQL injection ฯลฯ) · หลายเบราว์เซอร์ (ใช้ Chromium ตัวเดียว) · การอ่าน `docs/BUGS-SECRET.md` (ห้ามทุกกรณี) |

### 1.2 กลยุทธ์

| เรื่อง | แนวทาง |
|---|---|
| เทคนิคออกแบบ | Boundary Value Analysis 3 จุด (ต่ำกว่า · เท่ากับ · สูงกว่าเส้น) ทุกกติกาที่มีตัวเลข (R1 สองเส้น · R2 สองเส้น · R4 · G1 · G2 · G3 · G6 · G8 · G10) · Equivalence Partition สำหรับชนิดไฟล์ หมวดหมู่ และบทบาท · Decision table สำหรับ G7 · State transition `QUEUED → PROCESSING → สถานะสุดท้าย → แก้ผล` |
| Oracle (ผลที่ถูก) | ค่าขอบและผลคาดหวังทุกค่าคัดจาก REQUIREMENTS.md / โจทย์ (ตาราง 1.6) และตรงกับ TEST-DATA.md · **ไม่อ่านค่าจากโค้ดเว็บ** (กันการทดสอบที่ "ตามโค้ด") · สถานะคาดหวังคำนวณซ้ำด้วยฟังก์ชัน oracle ในสคริปต์ตามตารางตัดสินรวมของ REQUIREMENTS §2.2 · อัตราปกติคำนวณด้วยจำนวนเต็ม `tenths = floor((2000·ok + d) / (2·d))` (TEST-DATA §15.3) |
| ลำดับความสำคัญ | ตาม User Story: **Must** = กติกาที่โจทย์บังคับ ค่าขอบ 3 จุด และ Story ระดับ Must · **Should** = จุดเสริมนอก 3 จุด (เช่น f0 · f100 · d0 · ภาพแนวนอน · PNG) และ Story ระดับ Should (US-17 CSV · US-21 ส่งใหม่หลัง ERROR · US-25 Serving) · **Could** = US-26 และข้อที่โจทย์ไม่กำหนดตรง ๆ |
| ระดับการทดสอบ | **UI** = Playwright (Python sync API) ผ่านเบราว์เซอร์ อ่านค่าจาก `data-testid` / `data-*` · **API** = HTTP ตรง (`APIRequestContext`) หรือการตรวจที่ไม่มีหน้าเว็บ (ตาราง `overrides` `attempts` `items` ผ่าน `psql` · `nginx_access.log` · ฟังก์ชัน Python ใน `ai/`) · ข้อ UI ที่ต้องอ่านรหัส HTTP หรือ header จะยิง API ซ้ำในขั้นเดียวกัน |
| ความเป็นอิสระของ TC | ทุกกลุ่มเริ่มด้วย RESET ยกเว้นข้อที่เขียนว่า "ต่อจาก" · ชุด B-R1 ของ `test_rules.py` ส่งครั้งเดียวต่อรอบ (fixture ระดับ module) แล้วแต่ละ TC ตัดสินจากแถวของตัวเองเท่านั้น · รันแบบอนุกรม (ห้าม `pytest-xdist`) เพราะใช้ฐานข้อมูลและ Dispatcher ร่วมกัน · teardown: RESUME เสมอ และ `docker compose start mock-ai-1` หลัง TC-FO-1 แม้ล้ม |
| การรอผล | ไม่ใช้ `sleep` ตายตัวเป็นเกณฑ์ผ่าน · poll (WAIT-FINAL) · timeout 60 วินาทีต่อ 30 รายการ (NFR-07) · กลุ่ม G5 / Failover 180 วินาที |
| ล่าบั๊ก D5 | TC เขียนจากข้อกำหนดล้วน · ชุดเดียวกันรันกับ `BUG_MODE=1` (TC-BUG-1) และ `BUG_MODE=0` (TC-BUG-2) · ห้ามอ่าน `BUGS-SECRET.md` และส่วนของโค้ดที่อ่าน `BUG_MODE` (ดูความเสี่ยงข้อ 14) |

### 1.3 สภาพแวดล้อม

| รายการ | ค่า |
|---|---|
| URL เว็บ | ตัวแปร `SS_BASE_URL` ค่าเริ่มต้น `http://localhost:3430` (service `web` ตรง) · NGINX (`nginx:8080`) expose เฉพาะภายในเครือข่าย compose จึงเข้าถึงผ่าน IN-NET เท่านั้น |
| ระบบที่ทดสอบ | `/workspace/plans/shopsnap/app` · `docker compose` 5 service: `web` `db` `nginx` `mock-ai-0` `mock-ai-1` · ตัวแปร `SS_APP_DIR` (ค่าเริ่มต้นโฟลเดอร์นี้) · `SS_COMPOSE_FILE=$SS_APP_DIR/docker-compose.yml` |
| `.env` | `AI_MODE=mock` · `ENABLE_TEST_API=1` · `TEST_KEY=hw-test-key` · `BUG_MODE=0` (D5 ใช้ 1) · `MOCK_DELAY_MS=200` · `STUDENT_TAG=hw-75b-7fhuqx` · `AI_API_KEY` ตามไฟล์ `.env` (ใช้เฉพาะ TC-KEY-1 ขาควบคุม) |
| บัญชี | `staff1` (U1) · `staff2` (U2) · `reviewer1` (ทุกหน่วย) · `admin1` · รหัสผ่าน `Hw-test-pass` |
| API ทดสอบ | `POST /api/test/reset` · `POST /api/test/dispatcher` body `{"paused": true}` หรือ `{"paused": false}` · header `X-Test-Key: hw-test-key` |
| ล็อก NGINX | `$SS_APP_DIR/logs/nginx_access.log` (mount จาก `/var/log/nginx` ของ container `nginx`) |
| เครื่องมือ | Python ≥ 3.11 · `pytest` · `playwright` (Chromium headless · viewport 1280 × 800 · `record_video_dir`) · Pillow (สร้างภาพ) · `ffmpeg` (วิดีโอ → GIF) · `docker compose` (TC ที่ใช้ DB · ล็อก · หยุด/เปิด service · รีสตาร์ต `web`) |
| เขตเวลา | ผลคาดหวังเรื่องวันที่คิดด้วย `zoneinfo.ZoneInfo('Asia/Bangkok')` · กลุ่มรายงานห้ามเริ่มช่วง 23:55–00:05 เวลาไทย · **TC-RPT-13 และ TC-RPT-14 ผูกกับเวลา** ต้องรันช่วง 00:10–06:50 เวลาไทย (รายละเอียดหัวข้อ 5 ข้อ 1) ด้วย marker `tz_window` |
| ตำแหน่งสคริปต์ | `test/e2e/test_rules.py` · `test/e2e/test_queue.py` · `test/e2e/test_access.py` · `test/e2e/test_report.py` (4 ไฟล์เท่านั้น · ฟังก์ชันช่วยร่วม login · reset · wait · สร้างภาพ วางใน `conftest.py`) |

### 1.4 ขั้นตอนมาตรฐาน (คำย่อที่ใช้ในตาราง)

| คำย่อ | ความหมาย |
|---|---|
| RESET | `POST {BASE}/api/test/reset` + `X-Test-Key: hw-test-key` → ต้องได้ 200 (ล้างรายการ · `data-seq` กลับเริ่มที่ 1 · Dispatcher ทำงาน) |
| PAUSE / RESUME | `POST {BASE}/api/test/dispatcher` body `{"paused": true}` / `{"paused": false}` + `X-Test-Key` → 200 |
| LOGIN-UI(u) | `/login` → `login-username` = u · `login-password` = `Hw-test-pass` → `login-submit` → รอจน URL ไม่ใช่ `/login` |
| LOGIN-API(u) | `POST /api/auth/login` JSON `{"username": u, "password": "Hw-test-pass"}` → 200 + cookie session (ใช้กับคำขอ API ต่อจากนี้) |
| SUBMIT-UI(u, ไฟล์, ด่วน) | LOGIN-UI(u) → `/submit` → `submit-files` (`set_input_files` หลายไฟล์) → ติ๊ก `submit-urgent` ถ้าด่วน → `submit-send` → อ่าน `submit-error` |
| SUBMIT-API(u, ไฟล์, ด่วน) | `POST /api/submit` แบบ `multipart/form-data` ส่วน `files` ซ้ำได้หลายไฟล์ + ช่อง `urgent=true` หรือ `false` + cookie ของ u · อ่านรหัส HTTP และ header `Retry-After` (endpoint นี้อ่านจาก `web/app/api/submit/route.ts` จริง ดู 1.7) |
| WAIT-FINAL | poll `GET /api/results` ด้วย cookie `reviewer1` ทุก 1 วินาที จนไม่มีแถว `QUEUED` / `PROCESSING` · timeout 60 วินาทีต่อ 30 รายการ (G5/Failover 180 วินาที) |
| ROW(ไฟล์) | `[data-testid="result-row"][data-item="<ไฟล์>"]` บน `/results` (ชื่อไฟล์ในชุดเดียวกันไม่ซ้ำ) |
| NEW-ROW | แถวใหม่ของการส่งล่าสุด = `id` ใน `GET /api/results` หลังส่งที่ไม่อยู่ในชุด `id` ก่อนส่ง (ต้องมี 1 แถวพอดี) · ใน UI คือแถวบนสุด (FR-13 รายการใหม่อยู่บน) · ใช้กับไฟล์ชื่อซ้ำของ R4 |
| COUNT | จำนวนแถวจาก `GET /api/results` ด้วย `reviewer1` (ใช้ยืนยัน "ไม่มีรายการเกิดใหม่" ของชุดที่ถูกปฏิเสธ) |
| FILL(P) | RESET → PAUSE → SUBMIT-API ชุดปกติขนาด ≤ 30 ซ้ำจนจำนวนปกติค้าง = P → admin1 อ่าน `telemetry-pending` ต้อง = P ก่อนทำขั้นทดสอบ (ไม่เท่า → BLOCKED พร้อมค่าที่อ่านได้) |
| OVERRIDE-UI(ไฟล์, สถานะ, เหตุผล) | LOGIN-UI(`reviewer1`) → `/results` → ROW(ไฟล์) → `override-open` → `override-status` = สถานะ → `override-reason` = เหตุผล → `override-submit` |
| OVERRIDE-API(ไฟล์, สถานะ, เหตุผล) | `POST /api/override` JSON `{"itemId": <id จาก /api/results>, "status": …, "reason": …}` + cookie (endpoint จริง ดู 1.7) |
| REPORT(วันที่) | LOGIN-UI(`reviewer1`) → `/report` (วันนี้) หรือกรอก `report-date` แล้วกดดูรายงาน (`/report?date=YYYY-MM-DD`) → อ่าน `report-row[data-unit=…]` |
| DB(SQL) | `docker compose -f $SS_COMPOSE_FILE exec -T db psql -U shopsnap -d shopsnap -tAc "<SQL>"` · ใช้เฉพาะสิ่งที่ไม่มีหน้าเว็บแสดง (ตาราง `overrides` · `attempts` · `items` · `batches` · `item_blobs`) · ชื่อตาราง/คอลัมน์ยึด `app/web/db/schema.sql` ที่ติดตั้งจริง (ดู 1.7) · ชื่อคอลัมน์ลำดับเข้าคิวเก็บเป็นค่าคงที่ `ENQ_COL` ใน `conftest.py` ซึ่งอ่านจาก `information_schema.columns` ตอนเริ่มรัน (ไม่เขียนชื่อตายตัวใน SQL) |
| IN-NET(คำขอ) | ยิง HTTP จากภายในเครือข่าย compose: `docker compose exec -T web node -e "fetch('http://nginx:8080/v1/chat/completions', …).then(r => console.log(r.status))"` |
| NGINX-LOG | อ่าน `nginx_access.log` แยกช่องด้วยขีดตั้งตาม `log_format hw` (9 ช่อง ดู 1.6) · RESET ไม่ล้างไฟล์ล็อก จึงใช้เฉพาะบรรทัดที่ `$msec` ≥ เวลาเริ่ม TC และ `$uri` = `/v1/chat/completions` |

### 1.5 ข้อมูลทดสอบ

| ชุดข้อมูล | รายละเอียด |
|---|---|
| ไฟล์ภาพ | สร้างตอนรันด้วย Pillow ตามสคริปต์ TEST-DATA §16 ลงโฟลเดอร์ชั่วคราว `test/e2e/fixtures/` (ไม่ commit) · ภาพปกติ **60 × 80** · หมวด `A` Apparel · `C` Accessories · `F` Footwear · `P` Personal Care · mock ตอบ `gender` = Unisex · `colour` = Black |
| ชุด **B-R1** (27 ไฟล์ · ชุดปกติเดียว ≤ 30 · `staff1`) | R1: `kA_f49_d100` `kA_f50_d100` `kA_f51_d100` `kA_f79_d100` `kA_f80_d100` `kA_f81_d100` `kA_f0_d100` `kA_f100_d100` · R2: `kA_f90_d19` `kA_f90_d20` `kA_f90_d21` `kA_f90_d199` `kA_f90_d200` `kA_f90_d201` `kA_f90_d0` · R3: `kP_f90_d100` `kA_f90_d100` `kC_f90_d100` `kF_f90_d100` · G7: `kP_f40_d100` `kP_f90_d19` `kA_f60_d201` `kA_f49_d19` · Mock: `shirt` `kA_f90_d100_a` · คำตอบ: `kP_f62_d14` (ทั้งหมด `.jpg` 60 × 80) + `kA_f90_d100.png` (PNG 60 × 80) · ชื่อไม่ซ้ำกันในชุด |
| ชุด R4 (ส่งทีละ 1 ไฟล์ต่อชุด) | ชื่อไฟล์เดียวกัน `kA_f90_d100.jpg` ต่างโฟลเดอร์: `s49/` 49 × 80 · `s50/` 50 × 80 · `s51/` 51 × 80 · `s49l/` 80 × 49 · `s50l/` 80 × 50 · `s49/kA_f90_d100.png` 49 × 80 · `prog49/kA_f90_d100.jpg` JPEG แบบ progressive (`progressive=True`) 49 × 80 · G7: `s49/kA_f40_d100.jpg` · `s49/kP_f40_d19.jpg` |
| ไฟล์ขนาดขอบ G2 | PNG 60 × 80 เติม chunk `prVt` ก่อน `IEND` จนได้ `size/kA_f90_d100_a.png` = 5,242,879 · `_b.png` = 5,242,880 · `_c.png` = 5,242,881 ไบต์ · สคริปต์ assert ด้วย `os.path.getsize` ก่อนส่ง |
| ไฟล์ผิดชนิด G2 | `type/anim.gif` · `type/pic.webp` · `type/fake.jpg` (เนื้อหา `hello`) · `type/empty.png` (0 ไบต์) · `type/doc.pdf` · `type/gif_as.png` (ไบต์ GIF จริง ตั้งชื่อ `.png`) |
| ชุดใหญ่ | `bulk/kA_f90_d100_01.jpg … _31.jpg` (G1 · G6 · RES-2) · `bulk/kA_f90_d100_N01 … N10.jpg` (ปกติ) · `bulk/kA_f90_d100_U01 … U10.jpg` (ด่วน) |
| G5 | `kA_f90_d100_fail2.jpg` · `kA_f90_d100_poison.jpg` (60 × 80) |
| องค์ประกอบรายงาน (G9–G11) | **OK** = `kA_f90_d100_<ป้าย>.jpg` · **WARN** = `kA_f79_d100_<ป้าย>.jpg` (R1) · **ALERT** = `kA_f40_d100_<ป้าย>.jpg` (R1) · **INVALID** = ภาพ 49 × 80 ชื่อ `kA_f90_d100_<ป้าย>.jpg` (R4) · **ERROR** = `kA_f90_d100_poison_<ป้าย>.jpg` (G5) · ส่งโดย `staff1` (U1) เว้นแต่ระบุ |
| เหตุผลแก้ผล (G8) | `123456789` (9) · `1234567890` (10) · `12345678901` (11) · `ตรวจแล้ว` (8) · `ตรวจแล้วน` (9) · `ตรวจแล้วนะ` (10) · `ตรวจแล้วถูกต้อง` (15) · `เหตุผลรอบสอง10` (14) — นับด้วย `len(s.strip())` ของ Python (= code point) ตรวจแล้วตรงตัวเลขในวงเล็บ |
| เหตุผลมีช่องว่างหัวท้าย (TC-G8-4) | สร้างในสคริปต์ `" " * 2 + "123456789" + " " * 2` (U+0020) · assert ก่อนกรอก `len(raw) == 13` · `len(raw.strip()) == 9` · ห้ามคัดลอกจากตารางที่ใช้สัญลักษณ์ ␣ |
| ขอบวันที่ (TC-RPT-12) | `kA_f90_d100_tz1.jpg` (OK) → ตั้ง `submitted_at = 2026-12-19T16:59:59Z` (= 2026-12-19 23:59:59 ไทย) · `kA_f40_d100_tz2.jpg` (ALERT) → `2026-12-19T17:00:00Z` (= 2026-12-20 00:00:00 ไทย) · `submitted_date` คำนวณในสคริปต์ด้วย `zoneinfo` ไม่ใช้ค่าจากเว็บ |
| ข้อมูลคุณภาพ (TC-QUAL-1) | ตัวอย่าง 4 ชิ้นของโจทย์ §6 (✓✓✓ · ✓✓✗ · ✓✗✓ · ✗✓✗) + ชิ้นที่ 5 `answer = null` |

### 1.6 แหล่งของค่าขอบ (อ่านจากเอกสารจริง ไม่เดา)

| กติกา | ค่าที่ใช้ใน TC | ที่มา |
|---|---|---|
| R1 | `conf_pct` 49 · 50 · 51 → ALERT · WARN · WARN · 79 · 80 · 81 → WARN · OK · OK · เสริม 0 → ALERT · 100 → OK | REQUIREMENTS BR-R1a/BR-R1b · โจทย์ §5 ตารางค่าขอบ · §9 · TEST-DATA §1 |
| R2 | L 19 · 20 · 21 → WARN · OK · OK · 199 · 200 · 201 → OK · OK · WARN · เสริม 0 → WARN | REQUIREMENTS BR-R2a/BR-R2b · โจทย์ §5 · §9 · TEST-DATA §2 |
| R3 | `kP` → WARN · `kA` `kC` `kF` → OK (ไม่มีค่าขอบ) | REQUIREMENTS BR-R3 · โจทย์ §5 · §9 |
| R4 | S 49 → INVALID · 50 → OK · 51 → OK · S = min(กว้าง, สูง) จากไฟล์จริง (80 × 49 → 49) | REQUIREMENTS BR-R4 · FR-05 · โจทย์ §4 · §5 · §9 · TEST-DATA §4 |
| G7 | `kP_f40_d100` → ALERT · `kA_f40_d100` 49 × 80 → INVALID · `kP_f90_d19` → WARN · ลำดับ INVALID > ALERT > WARN > OK | REQUIREMENTS BR-G7 · ตารางตัดสินรวม §2.2 · โจทย์ §5 |
| Mock | ชื่อไม่ตรงรูปแบบ = `kA_f90_d100` · มีข้อความต่อท้ายได้ (`_a`) · `poison` → 500 ทุกครั้ง · `fail2` → 500 สองครั้งแรก | โจทย์ §4 "รูปแบบจำลอง" · README ข้อกำหนดเว็บ ส่วน 3 · REQUIREMENTS FR-21 |
| คำตอบ | `answer` = `{category, gender, colour, conf_pct, desc_len}` · `conf_pct` = ⌊exp(Σ logprob) × 100⌋ · `desc_len` = code point หลังตัดช่องว่าง · ตัวอย่างโจทย์ `conf_pct` 62 · `desc_len` 14 | REQUIREMENTS FR-10 · โจทย์ §4 · TEST-DATA §15.1–15.2 |
| G1 | 0 · 1 · 29 · 30 · 31 รูป | REQUIREMENTS BR-G1 · README G1 |
| G2 | 5 × 1024 × 1024 = **5,242,880** ไบต์ (±1) · JPG/PNG รับ · `.gif` `.webp` ไฟล์ข้อความชื่อ `.jpg` ปฏิเสธทั้งชุด | REQUIREMENTS BR-G2 · README G2 |
| G3 | ชุดด่วน 4 · 5 รับ · 6 ปฏิเสธทั้งชุด | REQUIREMENTS BR-G3 · README G3 |
| G4 | ด่วนติดกัน 3 → ถัดไปด่วนได้ · 4 และมีปกติรอ → ถัดไปต้องปกติ · ไม่มีปกติรอ → ไม่จำกัด · ฉาก V9 | REQUIREMENTS BR-G4 · README G4 · V9 |
| G5 | รวมไม่เกิน 3 ครั้ง · `fail2` → ผลปกติ `data-attempts` 3 · `poison` → `ERROR` 3 | REQUIREMENTS BR-G5 · FR-09 · README ส่วน 3 · V10 |
| G6 | P + n = 199 · 200 รับ · 201 → 429 `Retry-After: 60` · 208 → 60 · 209 → 120 · 230 → 240 (สูตร max(60, ⌈(P + n − 200) ÷ 8⌉ × 60) คำนวณซ้ำด้วย Python แล้ว) · ชุดด่วนไม่นับ | REQUIREMENTS BR-G6 · FR-12 · README G6 · TEST-DATA §15.4 |
| G8 | เหตุผล 9 → ปฏิเสธ · 10 · 11 → รับ · code point หลังตัดช่องว่างหัวท้าย | REQUIREMENTS BR-G8 · FR-14 · README G8 + หมายเหตุใต้ตาราง G |
| G9 | ตัวหาร 0 → `NA` · 1 ÷ 16 = 6.25 → **6.3** · 3 ÷ 4 → 75.0 · ไม่นับ INVALID/ERROR · ใช้สถานะหลังแก้ · วันตาม Asia/Bangkok | REQUIREMENTS BR-G9 · README G9 |
| G10 | 125 ÷ 167 → **74.9 แดง** · 3 ÷ 4 → **75.0 ไม่แดง** · 127 ÷ 169 → **75.1 ไม่แดง** · `NA` ไม่แดง (167 และ 169 เป็นตัวหารเล็กที่สุดที่ให้ 74.9 / 75.1 — ค้นด้วยสคริปต์แล้ว) | REQUIREMENTS BR-G10 · โจทย์ §5 "เกณฑ์สีแดง (G10): < 75.0" · TEST-DATA §13.2 · §15.3 |
| G11 | หัวคอลัมน์ `date,unit,total,ok,warn,alert,invalid,error,ok_rate` | REQUIREMENTS BR-G11 · FR-17 · README G11 |
| G12 | สิทธิ์ 3 กลุ่ม · ไม่มีสิทธิ์ → `/login` หรือ 403 | REQUIREMENTS BR-G12 · FR-02 · README ส่วน 4 |
| ล็อก NGINX | `$request_id\|$msec\|$upstream_addr\|$upstream_response_time\|$request_time\|$status\|$request_method\|$uri\|hw-75b-7fhuqx` (9 ช่อง · ช่องสุดท้ายเป็นป้ายเครื่องของข้อนี้) | README "รูปแบบล็อก NGINX" · REQUIREMENTS FR-22 |
| คุณภาพ | ตัวอย่าง 4 ชิ้น → `acc_category` 75.0 · `acc_gender` 75.0 · `acc_colour` 50.0 · `acc_mean` 66.7 · เพิ่มชิ้น `null` (M = 5) → 60.0 · 60.0 · 40.0 · 53.3 | โจทย์ §6 (บรรทัด `answer` เป็น `null` นับว่าผิดทุกช่อง) |
| เทรน | แถว 1,000–8,999 (train) · 9,000–9,999 (val) · `SEED` = 3656741202 · `max_tokens` 160 · ช่วง `train` ≤ 60 นาที | REQUIREMENTS FR-23 · NFR-09 · ส่วนหัว · โจทย์ §2 · §3 |
| Serving | p95 `ttft_ms` ≤ 2,000 · p5 `speed_tps` ≥ 15.0 · error < 1% · `ttft_ms` = `t_first − t_start` · `speed_tps` = `completion_tokens ÷ (t_end − t_first)` | REQUIREMENTS NFR-01/02/03 · FR-24 · โจทย์ §8 |

### 1.7 ความต่างระหว่างเอกสารกับโค้ดจริง (แผนนี้ยึดโค้ดจริงเรื่องเส้นทางและชื่อ schema · ยึดเอกสารเรื่องผลคาดหวัง)

| เรื่อง | เอกสาร | โค้ดจริง (อ่านจาก `web/app/api/*/route.ts` · `web/db/schema.sql`) | ที่แผนนี้ใช้ |
|---|---|---|---|
| ส่งชุด | REQUIREMENTS FR-03 · DESIGN §3.1 · TEST-DATA TC-G12-7: `POST /api/batches` | `POST /api/submit` (multipart ส่วน `files` + `urgent`) · สำเร็จ 201 · ปฏิเสธ G1–G3 = 422 · G6 = 429 + `Retry-After` | `/api/submit` · assert หลักของการปฏิเสธ = `submit-error` + ไม่มีแถวใหม่ (ตามโจทย์) · รหัส 422 เป็น assert รอง |
| แก้ผล | DESIGN · TEST-DATA TC-G8-6: `POST /api/items/:id/override` | `POST /api/override` JSON `{itemId, status, reason}` | `/api/override` |
| ตารางประวัติการแก้ | TEST-DATA TC-G8-8: `item_overrides` | ตาราง `overrides` (`from_status` · `to_status` · `reason` · `user_id` · `created_at`) | `overrides` |
| วันของรายการ | REQUIREMENTS FR-16 · README G9 | คอลัมน์ `items.submitted_date` (ตั้งตอนบันทึกตามเวลาไทย) + `submitted_at` | TC-RPT-12 ตั้งทั้งสองคอลัมน์ · TC-RPT-13 ทดสอบฝั่งบันทึกด้วยการส่งจริง |
| ลำดับเข้าคิว (FIFO key) | REQUIREMENTS FR-06 · DESIGN §2 (ER) · §3 (ขั้น 8 · คำสั่งหยิบงาน): `items.enqueue_order` | `schema.sql` บรรทัด 26: `items.enqueue_no bigserial NOT NULL UNIQUE` (ดัชนี `items_status_urgent_enqueue_no_idx`) · ไม่มีคอลัมน์ `enqueue_order` | TC-OUT-1 อ่านชื่อจริงจาก `information_schema` เป็น `ENQ_COL` ก่อน (คาด `enqueue_no`) · ผลคาดหวังเรื่อง "เพิ่มขึ้นเสมอ" ยึด FR-06 |
| เลขลำดับที่หยิบ | DESIGN §3: `dispatch_seq` | `items.seq integer UNIQUE` | แผนอ่านเลขนี้จาก `data-seq` / `seq` ของ `/api/results` เท่านั้น · SQL ไม่อ้างคอลัมน์นี้ |

ความต่างเรื่องเส้นทางและชื่อ schema เป็นความไม่ตรงของเอกสาร (ระดับ Low) ให้บันทึกใน TEST-REPORT ส่วนข้อสังเกต ไม่ใช่ข้อบกพร่องของเว็บ

### 1.8 ลำดับการรันและการพึ่งพา

| ลำดับ | ไฟล์ | กลุ่ม | หมายเหตุ |
|---|---|---|---|
| 1 | `test_access.py` | TC-SYS-1 → TC-SYS-2 → TC-AUTH-1…3 → [PRE-G12 ครั้งเดียว] TC-G12-1…10 → TC-TAPI-1 → [PRE-G8 ครั้งเดียว] TC-G8-1 → G8-2 → G8-8 → HIS-1 → G8-3 → G8-4 → G8-5 → G8-9 → G8-6 → G8-7 | TC-SYS-1 ไม่ผ่าน = หยุดทั้งชุด (ระบบไม่พร้อม) · TC-TAPI-1 ต้องอยู่หลัง G12 เพราะขั้นสุดท้ายส่งเพิ่ม 1 รายการ (COUNT ของ G12 = 4) · TC-TAPI-2 รันท้ายสุดของรอบทั้งหมด (ต้องรีสตาร์ต `web`) |
| 2 | `test_rules.py` | ชุด B-R1 ครั้งเดียว → ชุด R4 ทีละไฟล์ → TC-RULE-1 → TC-ANS-2 | Dispatcher ทำงานปกติ |
| 3 | `test_queue.py` | G1-1…5 → G2-1…10 → G3-1…4 → OUT-1 → OUT-2 → G4-1…5 → SEQ-1 → G5-1 → G5-2 → G5-4 → G5-3 → G5-5 → G6-1 → G6-3 → G6-5 → G6-6 → G6-10 (แต่ละข้อ FILL/RESET ของตัวเอง) → G6-2 → G6-4 → G6-7 → G6-8 → G6-9 → G6-11 (สายต่อเนื่อง P = 200) → TEL-1 → TEL-2 → LB-1 → LOG-1 → MOCK-4 → KEY-1 → RES-1 → RES-3 → RES-2 → FO-1 (ท้ายสุด) | ห้ามรันตามลำดับแถวในตารางตรง ๆ เพราะมีข้อ "ต่อจาก" · FO-1 หยุด `mock-ai-1` ต้องอยู่ท้ายเพื่อไม่กระทบข้ออื่น · teardown เปิดคืนเสมอ |
| 4 | `test_report.py` | RPT-1 → RPT-2 … RPT-11 → CSV-1 (ต่อจาก RPT-11 ก่อน RESET ถัดไป) → RPT-12 → RPT-15 → CSV-2 → CSV-3 → QUAL-1 → QUAL-2 → SRV-1 | ไม่เริ่มช่วง 23:55–00:05 เวลาไทย |
| 4b | `test_report.py -m tz_window` | TC-RPT-13 · TC-RPT-14 | ตั้งเวลารันล่วงหน้าในช่วง 00:10–06:50 เวลาไทย (หัวข้อ 5 ข้อ 1) |
| 5 | ทั้ง 4 ไฟล์ | TC-BUG-1 (`BUG_MODE=1`) แล้ว TC-BUG-2 (`BUG_MODE=0`) | รันหลังรอบปกติผ่าน Exit Criteria ข้อ 1 และข้อ 4 แล้ว |

### 1.9 การบันทึกผล หลักฐาน ระดับความรุนแรง และการจัดสาเหตุ

| เรื่อง | ข้อกำหนด |
|---|---|
| ผลรายข้อ | `PASS` · `FAIL` · `BLOCKED` (สภาพแวดล้อมไม่พร้อม เช่น ไม่มี `docker compose` · ไม่มีไฟล์ผลเทรน · อยู่นอกช่วงเวลาของ TC ที่ผูกกับเวลา) · บันทึกใน `test/TEST-REPORT.md` พร้อมค่าที่อ่านได้จริง |
| GIF | 1 ไฟล์ต่อ TC ที่ `evidence/gif/<รหัส TC>.gif` · 10 fps · กว้าง 960 px · ≤ 3 MB · ≤ 20 วินาที (เพดานโจทย์กลาง) · งบรวม GIF ของ TC ≤ 75 MB (เผื่อ 15 MB ให้ฉาก GPU 3 ไฟล์ในเพดานรวม 90 MB) → เฉลี่ย ≤ 0.53 MB ต่อ TC · ข้อ UI อัดจากเบราว์เซอร์จริงและไฮไลต์แถวที่ตรวจ · ข้อ API แสดง "การ์ดหลักฐาน" (คำขอ · รหัส · header · ค่าที่ assert) ในเบราว์เซอร์แล้วอัด |
| ระดับความรุนแรง | **Critical** = ระบบเปิด/ล็อกอินไม่ได้ · สถานะผิดที่ค่าขอบ R1–R4/G7 · ข้อมูลรั่วข้ามหน่วยหรือข้ามบทบาท · ชุดที่ถูกปฏิเสธมีแถวถูกบันทึก · **High** = G1–G6 · G8 · G9 · G10 ผิดที่ค่าขอบ · Failover ล้ม · **Medium** = G11 CSV · telemetry · build-stamp · ล็อก NGINX · **Low** = ข้อความ การแสดงผล หรือเอกสารไม่ตรงโค้ด |
| จัดสาเหตุ (D4b) | **เว็บผิด** = ผลจริงขัดกับ REQUIREMENTS/โจทย์ · **แผนผิด** = ผลคาดหวังในเอกสารนี้ขัดกับ REQUIREMENTS/โจทย์ (แก้แผนแล้วรันซ้ำ) · **สคริปต์ผิด** = selector · การรอ · ข้อมูลที่สร้างผิด (แก้สคริปต์แล้วรันซ้ำ) · ข้อที่ล้มต้องรันซ้ำ 2 ครั้งก่อนสรุป |

---

## 2. ตาราง Test Case (141 ข้อ)

สรุป (นับจากคอลัมน์ในตารางด้วยสคริปต์): Must **103** · Should **35** · Could **3** · UI **107** · API **34** · `test_rules.py` 38 · `test_queue.py` 53 · `test_access.py` 27 · `test_report.py` 21 · ทั้ง 4 ไฟล์ (BUG) 2

**Test Case ขั้นต่ำของโจทย์ §9 ครบ 22 ข้อ** (อยู่ในหัวข้อ 2.1): TC-R1-1…6 · TC-R2-1…6 · TC-R3-1…4 · TC-R4-1…3 · TC-PRI-1 · TC-PRI-2 · TC-MOCK-1 · เสริม TC-R4-4…6 ตาม TEST-DATA และ TC-R4-7 · ประเภท **API** = ตรวจผ่าน HTTP/ไฟล์/ฐานข้อมูล/ฟังก์ชันโดยไม่ผ่านหน้าจอ

### 2.1 กติกาสถานะ R1–R4 · G7 · Mock · คำตอบโมเดล (38 ข้อ · `test/e2e/test_rules.py`)

เงื่อนไขก่อนของ **PRE-R**: RESET → SUBMIT-UI(`staff1`, ชุด **B-R1**, ปกติ) ครั้งเดียว → WAIT-FINAL · ทุกข้อของ R1–R3/G7/Mock อ่าน ROW(ไฟล์) จาก `/results` ของ `staff1` · **PRE-R4**: ต่อจาก PRE-R (ไม่ RESET) · ส่งทีละ 1 ไฟล์ต่อชุดตามลำดับรหัส · อ่าน NEW-ROW

| รหัส | ชื่อ | FR/BR ที่ครอบ | บทบาท/เงื่อนไขก่อน | ขั้นตอน | ข้อมูล | ผลที่คาดหวัง | ความสำคัญ | ประเภท | ไฟล์สคริปต์ |
|---|---|---|---|---|---|---|---|---|---|
| TC-R1-1 | R1 `conf_pct` 49 ต่ำกว่าเส้น 50 | FR-10 · FR-11 · BR-R1b | PRE-R · `staff1` | เปิด `/results` → ROW(ไฟล์) → อ่าน `data-status` | `kA_f49_d100.jpg` (60 × 80) | `data-status="ALERT"` | Must | UI | `test_rules.py` |
| TC-R1-2 | R1 `conf_pct` 50 เท่ากับเส้น 50 | FR-10 · FR-11 · BR-R1b | PRE-R · `staff1` | เหมือน TC-R1-1 | `kA_f50_d100.jpg` | `data-status="WARN"` | Must | UI | `test_rules.py` |
| TC-R1-3 | R1 `conf_pct` 51 สูงกว่าเส้น 50 | FR-10 · FR-11 · BR-R1b | PRE-R · `staff1` | เหมือน TC-R1-1 | `kA_f51_d100.jpg` | `data-status="WARN"` | Must | UI | `test_rules.py` |
| TC-R1-4 | R1 `conf_pct` 79 ต่ำกว่าเส้น 80 | FR-10 · FR-11 · BR-R1a | PRE-R · `staff1` | เหมือน TC-R1-1 | `kA_f79_d100.jpg` | `data-status="WARN"` | Must | UI | `test_rules.py` |
| TC-R1-5 | R1 `conf_pct` 80 เท่ากับเส้น 80 | FR-10 · FR-11 · BR-R1a | PRE-R · `staff1` | เหมือน TC-R1-1 | `kA_f80_d100.jpg` | `data-status="OK"` | Must | UI | `test_rules.py` |
| TC-R1-6 | R1 `conf_pct` 81 สูงกว่าเส้น 80 | FR-10 · FR-11 · BR-R1a | PRE-R · `staff1` | เหมือน TC-R1-1 | `kA_f81_d100.jpg` | `data-status="OK"` | Must | UI | `test_rules.py` |
| TC-R1-7 | R1 สุดขอบล่าง `conf_pct` 0 | FR-10 · FR-11 · BR-R1b | PRE-R · `staff1` | เหมือน TC-R1-1 | `kA_f0_d100.jpg` | `data-status="ALERT"` | Should | UI | `test_rules.py` |
| TC-R1-8 | R1 สุดขอบบน `conf_pct` 100 | FR-10 · FR-11 · BR-R1a | PRE-R · `staff1` | เหมือน TC-R1-1 | `kA_f100_d100.jpg` | `data-status="OK"` | Should | UI | `test_rules.py` |
| TC-R2-1 | R2 L = 19 ต่ำกว่าเส้น 20 | FR-10 · FR-11 · BR-R2a | PRE-R · `staff1` | เหมือน TC-R1-1 | `kA_f90_d19.jpg` | `data-status="WARN"` | Must | UI | `test_rules.py` |
| TC-R2-2 | R2 L = 20 เท่ากับเส้น 20 | FR-10 · FR-11 · BR-R2a | PRE-R · `staff1` | เหมือน TC-R1-1 | `kA_f90_d20.jpg` | `data-status="OK"` | Must | UI | `test_rules.py` |
| TC-R2-3 | R2 L = 21 สูงกว่าเส้น 20 | FR-10 · FR-11 · BR-R2a | PRE-R · `staff1` | เหมือน TC-R1-1 | `kA_f90_d21.jpg` | `data-status="OK"` | Must | UI | `test_rules.py` |
| TC-R2-4 | R2 L = 199 ต่ำกว่าเส้น 200 | FR-10 · FR-11 · BR-R2b | PRE-R · `staff1` | เหมือน TC-R1-1 | `kA_f90_d199.jpg` | `data-status="OK"` | Must | UI | `test_rules.py` |
| TC-R2-5 | R2 L = 200 เท่ากับเส้น 200 | FR-10 · FR-11 · BR-R2b | PRE-R · `staff1` | เหมือน TC-R1-1 | `kA_f90_d200.jpg` | `data-status="OK"` | Must | UI | `test_rules.py` |
| TC-R2-6 | R2 L = 201 สูงกว่าเส้น 200 | FR-10 · FR-11 · BR-R2b | PRE-R · `staff1` | เหมือน TC-R1-1 | `kA_f90_d201.jpg` | `data-status="WARN"` | Must | UI | `test_rules.py` |
| TC-R2-7 | R2 คำบรรยายว่าง L = 0 | FR-10 · FR-11 · BR-R2a | PRE-R · `staff1` | เหมือน TC-R1-1 | `kA_f90_d0.jpg` | `data-status="WARN"` | Should | UI | `test_rules.py` |
| TC-R3-1 | R3 หมวด Personal Care | FR-11 · BR-R3 | PRE-R · `staff1` | เหมือน TC-R1-1 | `kP_f90_d100.jpg` | `data-status="WARN"` | Must | UI | `test_rules.py` |
| TC-R3-2 | R3 หมวด Apparel | FR-11 · BR-R3 | PRE-R · `staff1` | เหมือน TC-R1-1 | `kA_f90_d100.jpg` | `data-status="OK"` | Must | UI | `test_rules.py` |
| TC-R3-3 | R3 หมวด Accessories | FR-11 · BR-R3 | PRE-R · `staff1` | เหมือน TC-R1-1 | `kC_f90_d100.jpg` | `data-status="OK"` | Must | UI | `test_rules.py` |
| TC-R3-4 | R3 หมวด Footwear | FR-11 · BR-R3 | PRE-R · `staff1` | เหมือน TC-R1-1 | `kF_f90_d100.jpg` | `data-status="OK"` | Must | UI | `test_rules.py` |
| TC-R4-1 | R4 S = 49 ต่ำกว่าเส้น 50 (ชื่อไฟล์ไม่บอก S) | FR-05 · FR-11 · BR-R4 | PRE-R4 · `staff1` | SUBMIT-UI(`staff1`, 1 ไฟล์) → WAIT-FINAL → NEW-ROW | `s49/kA_f90_d100.jpg` (49 × 80) | `data-status="INVALID"` · `data-item="kA_f90_d100.jpg"` · API `imageShortSide` = 49 | Must | UI | `test_rules.py` |
| TC-R4-2 | R4 S = 50 เท่ากับเส้น | FR-05 · FR-11 · BR-R4 | PRE-R4 · `staff1` | เหมือน TC-R4-1 | `s50/kA_f90_d100.jpg` (50 × 80) | `data-status="OK"` · `imageShortSide` = 50 | Must | UI | `test_rules.py` |
| TC-R4-3 | R4 S = 51 สูงกว่าเส้น | FR-05 · FR-11 · BR-R4 | PRE-R4 · `staff1` | เหมือน TC-R4-1 | `s51/kA_f90_d100.jpg` (51 × 80) | `data-status="OK"` · `imageShortSide` = 51 | Must | UI | `test_rules.py` |
| TC-R4-4 | R4 ภาพแนวนอน S = min(80, 49) | FR-05 · BR-R4 | PRE-R4 · `staff1` | เหมือน TC-R4-1 | `s49l/kA_f90_d100.jpg` (80 × 49) | `data-status="INVALID"` · `imageShortSide` = 49 | Should | UI | `test_rules.py` |
| TC-R4-5 | R4 ภาพแนวนอน S = 50 | FR-05 · BR-R4 | PRE-R4 · `staff1` | เหมือน TC-R4-1 | `s50l/kA_f90_d100.jpg` (80 × 50) | `data-status="OK"` · `imageShortSide` = 50 | Should | UI | `test_rules.py` |
| TC-R4-6 | R4 ไฟล์ PNG S = 49 | FR-05 · BR-R4 | PRE-R4 · `staff1` | เหมือน TC-R4-1 | `s49/kA_f90_d100.png` (PNG 49 × 80) | `data-status="INVALID"` · `imageShortSide` = 49 | Should | UI | `test_rules.py` |
| TC-R4-7 | R4 JPEG แบบ progressive S = 49 | FR-05 · BR-R4 | PRE-R4 · `staff1` | เหมือน TC-R4-1 | `prog49/kA_f90_d100.jpg` (progressive 49 × 80) | `data-status="INVALID"` · `imageShortSide` = 49 | Should | UI | `test_rules.py` |
| TC-PRI-1 | G7 R1 ALERT + R3 WARN | FR-11 · BR-G7 · BR-R1b · BR-R3 | PRE-R · `staff1` | เหมือน TC-R1-1 | `kP_f40_d100.jpg` (60 × 80) | `data-status="ALERT"` | Must | UI | `test_rules.py` |
| TC-PRI-2 | G7 R1 ALERT + R4 INVALID | FR-05 · FR-11 · BR-G7 · BR-R4 | PRE-R4 · `staff1` | เหมือน TC-R4-1 | `s49/kA_f40_d100.jpg` (49 × 80) | `data-status="INVALID"` | Must | UI | `test_rules.py` |
| TC-PRI-3 | G7 R2 WARN + R3 WARN | FR-11 · BR-G7 · BR-R2a · BR-R3 | PRE-R · `staff1` | เหมือน TC-R1-1 | `kP_f90_d19.jpg` | `data-status="WARN"` | Must | UI | `test_rules.py` |
| TC-PRI-4 | G7 R1 WARN + R2 WARN | FR-11 · BR-G7 · BR-R2b | PRE-R · `staff1` | เหมือน TC-R1-1 | `kA_f60_d201.jpg` | `data-status="WARN"` | Should | UI | `test_rules.py` |
| TC-PRI-5 | G7 R1 ALERT + R2 WARN | FR-11 · BR-G7 · BR-R1b · BR-R2a | PRE-R · `staff1` | เหมือน TC-R1-1 | `kA_f49_d19.jpg` | `data-status="ALERT"` | Should | UI | `test_rules.py` |
| TC-PRI-6 | G7 เข้า R1 + R2 + R3 + R4 พร้อมกัน | FR-05 · FR-11 · BR-G7 · BR-R4 | PRE-R4 · `staff1` | เหมือน TC-R4-1 | `s49/kP_f40_d19.jpg` (49 × 80) | `data-status="INVALID"` | Should | UI | `test_rules.py` |
| TC-MOCK-1 | ชื่อไฟล์ไม่ตรงรูปแบบใช้ค่าตั้งต้น | FR-21 · FR-11 | PRE-R · `staff1` | เหมือน TC-R1-1 | `shirt.jpg` (60 × 80) | `data-status="OK"` (ค่าตั้งต้น `kA_f90_d100`) | Must | UI | `test_rules.py` |
| TC-MOCK-2 | ชื่อมีข้อความต่อท้าย | FR-21 | PRE-R · `staff1` | เหมือน TC-R1-1 | `kA_f90_d100_a.jpg` | `data-status="OK"` (อ่านเป็น `kA_f90_d100`) | Should | UI | `test_rules.py` |
| TC-MOCK-3 | ไฟล์ PNG ผลเท่ากับ JPG | FR-21 · FR-05 | PRE-R · `staff1` | เหมือน TC-R1-1 | `kA_f90_d100.png` (PNG 60 × 80) | `data-status="OK"` | Should | UI | `test_rules.py` |
| TC-ANS-1 | ช่อง `answer` ที่เว็บเก็บตรงกับ mock | FR-10 · FR-21 · BR-G7 · BR-R3 | PRE-R · `reviewer1` | `GET /api/results` → หาแถวตาม `filename` | `kP_f62_d14.jpg` + ทุกไฟล์ของ B-R1 | แถว `kP_f62_d14.jpg`: `category="Personal Care"` · `gender="Unisex"` · `colour="Black"` · `confPct=62` · `descLen=14` · `status="WARN"` (R1 + R2 + R3 ล้วน WARN) · ทุกแถวของ B-R1: `confPct` = ค่า f และ `descLen` = ค่า d ในชื่อ (`shirt.jpg` · `kA_f90_d100_a.jpg` = 90 / 100) | Must | API | `test_rules.py` |
| TC-ANS-2 | สูตร `conf_pct` และ `desc_len` ของฝั่ง Python (ใช้ทั้งวัดผลและ GPU) | FR-10 · BR-R1a · BR-R1b · BR-R2a | ไม่ต้องใช้เว็บ · มีซอร์ส `$SS_APP_DIR/ai/common/hw.py` | `python -I` import `conf_pct_from_logprobs` และ `answer_from_raw` จาก `ai/common/hw.py` → ป้อนเวกเตอร์ TEST-DATA §15.1–15.2 (โครง logprobs แบบ vLLM) | Σ = −0.0412 · ln(0.80) · ln(0.795) · ln(0.50) · ln(0.495) · 0.0 · −20.0 · `description` `"␣␣A blue shirt.␣"` · `""` · `"␣␣␣"` · `"เสื้อยืดสีขาว"` | `conf_pct` = 95 · **80** · 79 · **50** · 49 · 100 · 0 (ไม่ปัดลงจากความคลาดเคลื่อนทศนิยม) · `desc_len` = 13 · 0 · 0 · 13 | Should | API | `test_rules.py` |
| TC-RULE-1 | สถานะคำนวณซ้ำได้จากผลโมเดลและ S ที่เก็บไว้ | FR-11 · BR-G7 · BR-R1a · BR-R1b · BR-R2a · BR-R2b · BR-R3 · BR-R4 | ต่อจาก TC-PRI-6 (B-R1 + ชุด R4 ทั้งหมด) · `reviewer1` | `GET /api/results` → ทุกแถวที่ไม่ใช่ `ERROR` คำนวณ oracle(`confPct`, `descLen`, `category`, `imageShortSide`) ตามตารางตัดสินรวม REQUIREMENTS §2.2 | 36 แถว (27 + 9) | oracle = `originalStatus` = `status` ทุกแถว (ยังไม่มีการแก้ผล) · ไม่มีแถว `QUEUED`/`PROCESSING` ค้าง | Must | API | `test_rules.py` |

### 2.2 การรับชุด G1 · G2 · G3 · Outbox (21 ข้อ · `test/e2e/test_queue.py`)

| รหัส | ชื่อ | FR/BR ที่ครอบ | บทบาท/เงื่อนไขก่อน | ขั้นตอน | ข้อมูล | ผลที่คาดหวัง | ความสำคัญ | ประเภท | ไฟล์สคริปต์ |
|---|---|---|---|---|---|---|---|---|---|
| TC-G1-1 | ชุดว่าง 0 รูป | FR-03 · FR-04 · BR-G1 | RESET · `staff1` | (ก) `/submit` กด `submit-send` โดยไม่เลือกไฟล์ (ข) SUBMIT-API ไม่มีส่วน `files` | — | (ก) `submit-error` มองเห็นและมีข้อความ (ข) ไม่ใช่ 2xx · COUNT = 0 ทั้งสองทาง | Must | UI | `test_queue.py` |
| TC-G1-2 | 1 รูป รับ | FR-03 · BR-G1 | RESET · `staff1` | SUBMIT-UI → WAIT-FINAL → `/results` | `bulk/kA_f90_d100_01.jpg` | ไม่มี `submit-error` · 1 `result-row` · `data-status="OK"` | Must | UI | `test_queue.py` |
| TC-G1-3 | 29 รูป ต่ำกว่าเส้น 30 | FR-03 · BR-G1 | RESET · `staff1` | SUBMIT-UI → WAIT-FINAL | `bulk/…_01` ถึง `_29` | รับ · COUNT = 29 · ทุกแถว `OK` | Must | UI | `test_queue.py` |
| TC-G1-4 | 30 รูป เท่ากับเส้น และจบใน 60 วินาที | FR-03 · BR-G1 | RESET · `staff1` · `MOCK_DELAY_MS=200` | SUBMIT-UI → จับเวลาจาก `submit-send` ถึง WAIT-FINAL จบ | `bulk/…_01` ถึง `_30` | รับ · 30 `result-row` · ทุกแถวได้สถานะสุดท้าย (`OK`) ภายใน **≤ 60 วินาที** (NFR-07) | Must | UI | `test_queue.py` |
| TC-G1-5 | 31 รูป สูงกว่าเส้น ปฏิเสธทั้งชุด | FR-04 · BR-G1 | RESET · `staff1` | SUBMIT-UI แล้ว SUBMIT-API ด้วยชุดเดียวกัน | `bulk/…_01` ถึง `_31` | `submit-error` มีข้อความ · API ไม่ใช่ 2xx · COUNT = 0 (ไม่บันทึกแม้ 30 รายการแรก) | Must | UI | `test_queue.py` |
| TC-G2-1 | ไฟล์ 5,242,879 ไบต์ ต่ำกว่าเส้น | FR-03 · BR-G2 | RESET · `staff1` | SUBMIT-UI → WAIT-FINAL | `size/kA_f90_d100_a.png` (5,242,879 ไบต์) | รับ · 1 แถว `OK` | Must | UI | `test_queue.py` |
| TC-G2-2 | ไฟล์ 5,242,880 ไบต์ เท่ากับเส้น (5 × 1024 × 1024) | FR-03 · BR-G2 | RESET · `staff1` | SUBMIT-UI → WAIT-FINAL | `size/kA_f90_d100_b.png` (5,242,880 ไบต์) | **รับ** · 1 แถว `OK` (ภาพ 5 MB ผ่าน NGINX ไม่ถูกตัด · NFR-11) | Must | UI | `test_queue.py` |
| TC-G2-3 | ไฟล์ 5,242,881 ไบต์ สูงกว่าเส้น | FR-04 · BR-G2 | RESET · `staff1` | SUBMIT-UI · SUBMIT-API | `size/kA_f90_d100_c.png` (5,242,881 ไบต์) | **ปฏิเสธ** · `submit-error` · API ไม่ใช่ 2xx · COUNT = 0 | Must | UI | `test_queue.py` |
| TC-G2-4 | ชุดผสม GIF ปฏิเสธทั้งชุด | FR-04 · BR-G2 | RESET · `staff1` | SUBMIT-UI 3 ไฟล์ | `bulk/…_01.jpg` · `bulk/…_02.jpg` · `type/anim.gif` | `submit-error` · COUNT = 0 (ไม่บันทึกอีก 2 ไฟล์) | Must | UI | `test_queue.py` |
| TC-G2-5 | ไฟล์ WebP | FR-04 · BR-G2 | RESET · `staff1` | SUBMIT-UI | `type/pic.webp` | `submit-error` · COUNT = 0 | Should | UI | `test_queue.py` |
| TC-G2-6 | ไฟล์ข้อความตั้งชื่อ `.jpg` | FR-04 · FR-05 · BR-G2 | RESET · `staff1` | SUBMIT-UI · SUBMIT-API | `type/fake.jpg` (เนื้อหา `hello`) | `submit-error` · API ไม่ใช่ 2xx · COUNT = 0 | Must | UI | `test_queue.py` |
| TC-G2-7 | ไฟล์ 0 ไบต์ | FR-04 · BR-G2 | RESET · `staff1` | SUBMIT-API | `type/empty.png` (0 ไบต์) | ไม่ใช่ 2xx · COUNT = 0 | Should | API | `test_queue.py` |
| TC-G2-8 | ไฟล์ PDF | FR-04 · BR-G2 | RESET · `staff1` | SUBMIT-UI | `type/doc.pdf` | `submit-error` · COUNT = 0 | Should | UI | `test_queue.py` |
| TC-G2-9 | ชุดผสม ไฟล์ถูก + ไฟล์เกินขนาด | FR-04 · BR-G2 | RESET · `staff1` | SUBMIT-UI 2 ไฟล์ | `kA_f90_d100.jpg` (60 × 80) + `size/kA_f90_d100_c.png` (5,242,881) | ปฏิเสธทั้งชุด · `submit-error` · COUNT = 0 แม้ไฟล์แรกถูกต้อง | Must | UI | `test_queue.py` |
| TC-G2-10 | ไบต์ GIF ตั้งชื่อ `.png` | FR-04 · FR-05 · BR-G2 | RESET · `staff1` | SUBMIT-API | `type/gif_as.png` | ไม่ใช่ 2xx · COUNT = 0 (ชนิดดูจากเนื้อไฟล์ ไม่ใช่นามสกุลอย่างเดียว) | Should | API | `test_queue.py` |
| TC-G3-1 | ชุดด่วน 4 รูป | FR-03 · BR-G3 | RESET · `staff1` | SUBMIT-UI ติ๊ก `submit-urgent` → WAIT-FINAL | `bulk/…_01` ถึง `_04` | รับ · 4 แถว `data-urgent="true"` | Must | UI | `test_queue.py` |
| TC-G3-2 | ชุดด่วน 5 รูป เท่ากับเส้น | FR-03 · BR-G3 | RESET · `staff1` | SUBMIT-UI ติ๊ก `submit-urgent` → WAIT-FINAL | `bulk/…_01` ถึง `_05` | **รับ** · 5 แถว `data-urgent="true"` | Must | UI | `test_queue.py` |
| TC-G3-3 | ชุดด่วน 6 รูป สูงกว่าเส้น | FR-04 · BR-G3 | RESET · `staff1` | SUBMIT-UI ติ๊ก `submit-urgent` · SUBMIT-API `urgent=true` | `bulk/…_01` ถึง `_06` | **ปฏิเสธทั้งชุด** · `submit-error` · API ไม่ใช่ 2xx · COUNT = 0 | Must | UI | `test_queue.py` |
| TC-G3-4 | ชุดปกติ 6 รูปไม่ติดเพดานด่วน | FR-03 · BR-G3 | RESET · `staff1` | SUBMIT-UI ไม่ติ๊ก → WAIT-FINAL | `bulk/…_01` ถึง `_06` | รับ · 6 แถว `data-urgent="false"` | Must | UI | `test_queue.py` |
| TC-OUT-1 | Outbox: บันทึกเป็น `QUEUED` เรียงตามลำดับรับ | FR-06 · FR-07 | RESET → PAUSE · `staff1` · ตรวจชื่อคอลัมน์ก่อน: DB(`SELECT column_name FROM information_schema.columns WHERE table_name = 'items' AND column_name IN ('enqueue_no', 'enqueue_order')`) ต้องได้ 1 ชื่อพอดี → เก็บเป็น `ENQ_COL` (ตาม `schema.sql` คาด `enqueue_no` · ได้ 0 หรือ 2 ชื่อ → `BLOCKED` จัดเป็นสคริปต์/สภาพแวดล้อม ไม่ใช่เว็บผิด) | SUBMIT-API 3 ไฟล์ → `GET /api/results` + DB(`SELECT filename, status, attempts, seq, <ENQ_COL> FROM items ORDER BY <ENQ_COL>`) → RESUME → WAIT-FINAL | `bulk/…_01` ถึง `_03` | ขณะหยุด: 3 แถว `status="QUEUED"` · API `seq` ว่าง (`null` หรือ `""`) และ DB `seq` IS NULL · `attempts=0` · ค่า `<ENQ_COL>` (คือ `enqueue_order` ของ FR-06) ไม่ซ้ำและเพิ่มขึ้นเคร่งครัดตามลำดับไฟล์ `_01 < _02 < _03` · หลังเปิด: ทุกแถว `OK` | Must | API | `test_queue.py` |
| TC-OUT-2 | ชุดที่ถูกปฏิเสธไม่เหลือข้อมูลใดในฐานข้อมูล | FR-04 · BR-G1 · BR-G2 · BR-G3 | RESET · `staff1` | DB นับ `batches` · `items` · `item_blobs` → ส่งชุดของ TC-G1-5 · TC-G2-9 · TC-G3-3 ผ่าน API → DB นับซ้ำ | ชุด 31 รูป · ชุดผสมเกินขนาด · ชุดด่วน 6 | จำนวนแถวทั้ง 3 ตารางเท่าเดิม (0) ทุกครั้ง | Must | API | `test_queue.py` |

### 2.3 Dispatcher G4 · ลำดับ `data-seq` · ลองซ้ำ G5 (11 ข้อ · `test/e2e/test_queue.py`)

เงื่อนไขก่อนของ G4: RESET → PAUSE → ส่งตามลำดับที่ระบุ (`staff1` ผ่าน API) → RESUME → WAIT-FINAL → LOGIN-UI(`staff1`) เปิด `/results` → อ่าน `data-seq` · `data-urgent` · `data-item` ทุกแถว เรียงตาม `data-seq` (U = ด่วน · N = ปกติ)

| รหัส | ชื่อ | FR/BR ที่ครอบ | บทบาท/เงื่อนไขก่อน | ขั้นตอน | ข้อมูล | ผลที่คาดหวัง | ความสำคัญ | ประเภท | ไฟล์สคริปต์ |
|---|---|---|---|---|---|---|---|---|---|
| TC-G4-1 | ฉาก V9: ปกติ 10 → ด่วน 5 → ด่วน 5 | FR-07 · BR-G4 | RESET → PAUSE · `staff1` | ส่งปกติ 10 → ด่วน 5 → ด่วน 5 → RESUME → WAIT-FINAL → อ่าน `/results` | `bulk/kA_f90_d100_N01…N10.jpg` · `_U01…U05` · `_U06…U10` | seq 1–4 = U01–U04 · 5 = N01 · 6–9 = U05–U08 · 10 = N02 · 11–12 = U09–U10 · 13–20 = N03–N10 ตามลำดับ · ไม่มี U ติดกันเกิน 4 ขณะมี N รอ · U ทุกรายการ seq < 13 (seq ของ N03) | Must | UI | `test_queue.py` |
| TC-G4-2 | ไม่มีปกติรอ ด่วนติดกันกี่รายการก็ได้ | FR-07 · BR-G4 | RESET → PAUSE · `staff1` | ส่งด่วน 5 → ด่วน 5 → RESUME → WAIT-FINAL | `_U01…U05` · `_U06…U10` | seq 1–10 = U01–U10 ตามลำดับส่ง | Must | UI | `test_queue.py` |
| TC-G4-3 | ด่วนส่งหลังปกติแต่ถูกหยิบก่อน | FR-07 · BR-G4 | RESET → PAUSE · `staff1` | ส่งปกติ 3 → ด่วน 5 → RESUME → WAIT-FINAL | `_N01…N03` · `_U01…U05` | seq 1–4 = U01–U04 · 5 = N01 · 6 = U05 · 7–8 = N02–N03 | Must | UI | `test_queue.py` |
| TC-G4-4 | ปกติอย่างเดียว FIFO | FR-07 · BR-G4 | RESET → PAUSE · `staff1` | ส่งปกติ 5 → RESUME → WAIT-FINAL | `_N01…N05` | seq 1–5 = N01–N05 ตามลำดับส่ง | Should | UI | `test_queue.py` |
| TC-G4-5 | ด่วนติดกัน 3 → ด่วนต่อได้ · ติดกัน 4 → ต้องปกติ | FR-07 · BR-G4 | RESET → PAUSE · `staff1` | ส่งด่วน 3 → ปกติ 2 → ด่วน 2 → RESUME → WAIT-FINAL | `_U01…U03` · `_N01…N02` · `_U04…U05` | seq 1–3 = U01–U03 · 4 = U04 (ติดกัน 3 แล้วยังเป็นด่วนได้) · 5 = N01 (ติดกัน 4 และมีปกติรอ) · 6 = U05 · 7 = N02 | Must | UI | `test_queue.py` |
| TC-SEQ-1 | `data-seq` เริ่ม 1 เพิ่มทีละ 1 ทั้งระบบ และออกครั้งเดียว | FR-07 · FR-19 | RESET · `staff1` · `staff2` | `staff1` ส่งปกติ 5 (รวม `_fail2`) + `staff2` ส่งปกติ 5 → poll `GET /api/results` ทุก 0.5 วินาที บันทึก seq ของแถว `fail2` ทุกครั้งที่ไม่ว่าง → WAIT-FINAL | `bulk/…_01…04` + `kA_f90_d100_fail2.jpg` · `bulk/…_05…09` | seq ทั้ง 10 แถว = เซต {1…10} ไม่ซ้ำไม่ขาด (ข้ามหน่วย) · seq ของ `fail2` ไม่เปลี่ยนระหว่างลองซ้ำ · RESET ซ้ำแล้วส่ง 1 รายการได้ seq = 1 | Should | API | `test_queue.py` |
| TC-G5-1 | ล้มเหลว 2 ครั้ง ครั้งที่ 3 สำเร็จ | FR-09 · FR-21 · BR-G5 | RESET · `staff1` | SUBMIT-UI → WAIT-FINAL (180 วินาที) → ROW | `kA_f90_d100_fail2.jpg` | `data-status="OK"` · `data-attempts="3"` | Must | UI | `test_queue.py` |
| TC-G5-2 | ล้มเหลว 3 ครั้ง → ERROR ไม่มีครั้งที่ 4 | FR-09 · FR-21 · BR-G5 | RESET · `staff1` | SUBMIT-UI → WAIT-FINAL (180 วินาที) → ROW | `kA_f90_d100_poison.jpg` | `data-status="ERROR"` · `data-attempts="3"` | Must | UI | `test_queue.py` |
| TC-G5-3 | ชุดผสม fail2 · poison · ปกติ (ฉาก V10) | FR-09 · BR-G5 | RESET · `staff1` | SUBMIT-UI 5 ไฟล์ → WAIT-FINAL | `kA_f90_d100_fail2.jpg` · `kA_f90_d100_poison.jpg` · `bulk/…_01…03` | fail2 → `OK` attempts 3 · poison → `ERROR` attempts 3 · ปกติ 3 แถว → `OK` attempts 1 · ทุกแถว `data-attempts` ≤ 3 | Must | UI | `test_queue.py` |
| TC-G5-4 | ส่งรายการ ERROR ใหม่ได้ | FR-03 · FR-09 · BR-G5 | ต่อจาก TC-G5-2 · `staff1` | SUBMIT-UI ไฟล์เดิมอีกครั้ง → WAIT-FINAL | `kA_f90_d100_poison.jpg` | รับ (ไม่มี `submit-error`) · มี 2 แถวชื่อนี้ · แถวใหม่ `ERROR` attempts 3 · แถวเก่ายังเป็น `ERROR` attempts 3 | Should | UI | `test_queue.py` |
| TC-G5-5 | จำนวนคำขอจริงต่อรายการ ≤ 3 | FR-08 · FR-09 · BR-G5 | ต่อจาก TC-G5-3 | DB(`SELECT attempt_no, http_status, ok, request_id FROM attempts WHERE item_id = …`) ของ poison และ fail2 → NGINX-LOG ค้น `request_id` | แถว poison · fail2 ของ TC-G5-3 | poison: 3 แถว `attempt_no` 1–3 · `http_status` 500 ทั้งหมด · fail2: 500 · 500 · 200 · ไม่มี `attempt_no` = 4 · ทุก `request_id` พบในล็อก NGINX 1 บรรทัดพร้อม `$status` ตรงกัน | Must | API | `test_queue.py` |

### 2.4 เพดาน G6 · Telemetry · NGINX (18 ข้อ · `test/e2e/test_queue.py`)

| รหัส | ชื่อ | FR/BR ที่ครอบ | บทบาท/เงื่อนไขก่อน | ขั้นตอน | ข้อมูล | ผลที่คาดหวัง | ความสำคัญ | ประเภท | ไฟล์สคริปต์ |
|---|---|---|---|---|---|---|---|---|---|
| TC-G6-1 | P + n = 199 รับ | FR-12 · FR-06 · BR-G6 | FILL(169) (30 × 5 + 19) · `staff1` | SUBMIT-API ปกติ 30 | `bulk/…_01…30` | 201 · `telemetry-pending` = 199 | Must | API | `test_queue.py` |
| TC-G6-2 | P + n = 200 รับ | FR-12 · BR-G6 | FILL(170) (30 × 5 + 20) · `staff1` | SUBMIT-API ปกติ 30 → admin1 อ่าน `telemetry-pending` | `bulk/…_01…30` | **รับ** (201) · `telemetry-pending` = **200** | Must | API | `test_queue.py` |
| TC-G6-3 | P + n = 201 → 429 | FR-12 · FR-04 · BR-G6 | FILL(171) (30 × 5 + 21) · `staff1` | SUBMIT-API ปกติ 30 → อ่านรหัสและ header → COUNT | `bulk/…_01…30` | **429** · `Retry-After: 60` · `telemetry-pending` ยัง 171 · COUNT ยัง 171 | Must | API | `test_queue.py` |
| TC-G6-4 | P = 200 ส่ง 1 รายการ (UI แสดงข้อความ) | FR-12 · FR-03 · BR-G6 | ต่อจาก TC-G6-2 (P = 200) · `staff1` | SUBMIT-UI 1 ไฟล์ → อ่าน `submit-error` · SUBMIT-API 1 ไฟล์ | `bulk/…_01` | UI: `submit-error` มีข้อความ · API: 429 · `Retry-After: 60` · COUNT ไม่เพิ่ม | Must | UI | `test_queue.py` |
| TC-G6-5 | P + n = 208 → Retry-After 60 | FR-12 · BR-G6 | FILL(178) · `staff1` | SUBMIT-API ปกติ 30 | `bulk/…_01…30` | 429 · `Retry-After: 60` (⌈8 ÷ 8⌉ = 1) | Should | API | `test_queue.py` |
| TC-G6-6 | P + n = 209 → Retry-After 120 | FR-12 · BR-G6 | FILL(179) · `staff1` | SUBMIT-API ปกติ 30 | `bulk/…_01…30` | 429 · `Retry-After: 120` (⌈9 ÷ 8⌉ = 2) | Must | API | `test_queue.py` |
| TC-G6-7 | P + n = 230 → Retry-After 240 | FR-12 · BR-G6 | ต่อจาก TC-G6-4 (P = 200) · `staff1` | SUBMIT-API ปกติ 30 | `bulk/…_01…30` | 429 · `Retry-After: 240` (⌈30 ÷ 8⌉ = 4) | Should | API | `test_queue.py` |
| TC-G6-8 | ชุดด่วนไม่ถูกนับและไม่ถูกปฏิเสธ | FR-12 · BR-G6 · BR-G3 | ต่อจาก TC-G6-7 (P = 200) · `staff1` | SUBMIT-API ด่วน 5 → admin1 อ่าน `telemetry-pending` | `bulk/…_U01…U05` | **รับ** (201) · `telemetry-pending` ยัง 200 | Must | API | `test_queue.py` |
| TC-G6-9 | ชุดว่างขณะเต็มถูกปฏิเสธด้วย G1 | FR-04 · BR-G1 · BR-G6 | ต่อจาก TC-G6-8 (P = 200) · `staff1` | SUBMIT-API ไม่มีไฟล์ | — | ปฏิเสธ (ไม่ใช่ 2xx) · รหัสไม่ใช่ 429 · COUNT ไม่เพิ่ม | Could | API | `test_queue.py` |
| TC-G6-10 | P นับทั้งระบบ ไม่ใช่รายหน่วย | FR-12 · BR-G6 · BR-G12 | RESET → PAUSE · `staff1` ค้าง 100 (30 × 3 + 10) · `staff2` ค้าง 100 | `staff1` SUBMIT-API ปกติ 1 | `bulk/…_01` | 429 · `Retry-After: 60` · `telemetry-pending` = 200 | Must | API | `test_queue.py` |
| TC-G6-11 | เปิด Dispatcher แล้ว P ลดถึง 0 และรับได้อีก | FR-12 · FR-18 · BR-G6 | ต่อจาก TC-G6-9 · `staff1` | RESUME → poll `telemetry-pending` จน 0 (timeout 600 วินาที) → SUBMIT-API ปกติ 30 | `bulk/…_01…30` | `telemetry-pending` ลดถึง 0 · ชุดใหม่ 201 | Should | API | `test_queue.py` |
| TC-TEL-1 | `telemetry-pending` นับเฉพาะปกติ QUEUED + PROCESSING ทุกหน่วย | FR-18 · FR-12 · BR-G6 | RESET → PAUSE · `staff1` · `staff2` · `admin1` | `staff1` ปกติ 7 · `staff2` ปกติ 5 · `staff1` ด่วน 3 → admin1 เปิด `/telemetry` → RESUME → WAIT-FINAL → รีโหลด | `bulk/…_01…07` · `_01…05` · `_U01…U03` | ขณะหยุด `telemetry-pending` = **12** (ด่วน 3 ไม่นับ) · หลังจบ = 0 | Must | UI | `test_queue.py` |
| TC-TEL-2 | `upstream-row` ครบและตัวเลขสอดคล้อง | FR-18 · FR-08 | RESET · `staff1` · `admin1` | SUBMIT-API ปกติ 30 → WAIT-FINAL → admin1 `/telemetry` | `bulk/…_01…30` | `upstream-row` 2 แถว · `data-upstream` ทั้งสองแถวครอบทุกค่า `data-upstream` ของ 30 แถวผล · ผลรวม `data-count` = 30 (ทุกรายการสำเร็จครั้งแรก) · `data-state="up"` ทั้งคู่ | Must | UI | `test_queue.py` |
| TC-LB-1 | กระจายงาน 2 upstream (ฉาก V15) | FR-22 · FR-18 | ต่อจาก TC-TEL-2 | อ่าน `upstream-row` · NGINX-LOG ช่อง `$upstream_addr` ของคำขอ `/v1/chat/completions` หลัง RESET | — | `data-count` > 0 ทั้ง 2 แถว · ล็อกมี `$upstream_addr` ต่างกัน 2 ที่อยู่ | Must | UI | `test_queue.py` |
| TC-FO-1 | Failover เมื่อหยุด `mock-ai-1` (ฉาก V16) | FR-22 · FR-09 · FR-18 · BR-G5 | RESET · `staff1` · `admin1` · ท้ายสุดของไฟล์ | `docker compose stop mock-ai-1` → รอ 10 วินาที → SUBMIT-UI ปกติ 20 → WAIT-FINAL (180 วินาที) → admin1 `/telemetry` (รอได้ถึง 35 วินาที) → teardown `docker compose start mock-ai-1` | `bulk/…_01…20` | 20 แถวได้สถานะสุดท้ายที่ไม่ใช่ `ERROR` ครบ (เงื่อนไขหลัก) · `upstream-row` ของ `mock-ai-1` (ที่อยู่ resolve จาก `docker inspect` + พอร์ตใน `nginx.conf`) `data-state="down"` (เงื่อนไขรอง) | Must | UI | `test_queue.py` |
| TC-KEY-1 | NGINX ตรวจ API key | FR-22 | stack ทำงาน | IN-NET: `POST http://nginx:8080/v1/chat/completions` (ก) ไม่มี `Authorization` (ข) `Bearer wrong-key` (ค) `Bearer <AI_API_KEY จาก .env>` | body JSON ขั้นต่ำ | (ก) 401 · (ข) 401 · (ค) ไม่ใช่ 401 (ขาควบคุม) | Must | API | `test_queue.py` |
| TC-LOG-1 | ล็อก `hw` และ `X-Request-Id`/`X-Upstream` ไม่สร้างเอง | FR-08 · FR-22 · FR-13 | ต่อจาก TC-TEL-2 | NGINX-LOG ทุกบรรทัดหลัง RESET · เทียบกับ `GET /api/results` | 30 แถวของ TC-TEL-2 | ทุกบรรทัดมี 9 ช่อง · ช่องที่ 9 = `hw-75b-7fhuqx` · ทุก `requestId` ของแถวผลพบในช่องที่ 1 ของล็อก 1 บรรทัด และ `upstream` ของแถว = ช่องที่ 3 ของบรรทัดนั้น | Must | API | `test_queue.py` |
| TC-MOCK-4 | mock หน่วง `MOCK_DELAY_MS` | FR-21 | ต่อจาก TC-TEL-2 · `MOCK_DELAY_MS=200` | NGINX-LOG บรรทัด `$status` = 200 ของ `/v1/chat/completions` | 30 บรรทัด | `$upstream_response_time` ≥ 0.200 วินาที ทุกบรรทัด | Could | API | `test_queue.py` |

### 2.5 หน้า `/results` (3 ข้อ · `test/e2e/test_queue.py`)

| รหัส | ชื่อ | FR/BR ที่ครอบ | บทบาท/เงื่อนไขก่อน | ขั้นตอน | ข้อมูล | ผลที่คาดหวัง | ความสำคัญ | ประเภท | ไฟล์สคริปต์ |
|---|---|---|---|---|---|---|---|---|---|
| TC-RES-1 | `result-row` มี attribute ครบตามข้อกำหนด | FR-13 · FR-08 | RESET → PAUSE · `staff1` | SUBMIT-API ปกติ 2 + ด่วน 1 → `/results` (ขณะหยุด) → RESUME → WAIT-FINAL → `/results` | `bulk/…_01…02` · `_U01` | ขณะหยุด: `data-seq=""` · `data-attempts="0"` · หลังจบ: ทุกแถวมี `data-item` (= ชื่อไฟล์) · `data-unit="U1"` · `data-urgent` `true`/`false` ตรงชุด · `data-status` · `data-original-status` (= `data-status` ก่อนแก้) · `data-seq` จำนวนเต็ม ≥ 1 · `data-attempts` 0–3 · `data-upstream` · `data-request-id` ไม่ว่าง | Must | UI | `test_queue.py` |
| TC-RES-2 | 300 แถวในหน้าเดียว ไม่แบ่งหน้า รายการใหม่อยู่บน | FR-13 | RESET · `staff1` · `staff2` · `reviewer1` | ส่งปกติ 30 × 10 ชุด (สลับ `staff1`/`staff2` · WAIT-FINAL ทุก 5 ชุดเพื่อไม่เกิน G6) → reviewer1 เปิด `/results` | `bulk/…_01…30` (ชุดสุดท้ายใช้ชื่อ `_N01…`) | `result-row` = **300** ในหน้าเดียว (ไม่มีปุ่ม/ลิงก์หน้าถัดไป) · แถวบนสุดเป็นไฟล์ของชุดที่ส่งล่าสุด | Must | UI | `test_queue.py` |
| TC-RES-3 | หน้า `/results` อัปเดตสถานะเองโดยไม่ต้องรีโหลด | FR-13 | RESET → PAUSE · `staff1` | เปิด `/results` ค้างไว้ → SUBMIT-API 1 ไฟล์ → RESUME → รอโดยไม่รีโหลด ≤ 15 วินาที | `bulk/…_01` | แถวปรากฏและ `data-status` เปลี่ยนจาก `QUEUED` เป็น `OK` โดยไม่รีโหลด (US-26) | Could | UI | `test_queue.py` |

### 2.6 ระบบ ล็อกอิน API ทดสอบ สิทธิ์ G12 (17 ข้อ · `test/e2e/test_access.py`)

ข้อมูลของ G12 (**PRE-G12** ทำครั้งเดียวสำหรับ TC-G12-1…10 และ TC-TAPI-1): RESET · `staff1` ส่ง `bulk/…_01…02` · `staff2` ส่ง `bulk/…_03…04` → WAIT-FINAL · "ถูกปฏิเสธ" = URL สุดท้ายเป็น `/login` **หรือ** รหัส HTTP ของหน้า = 403 และไม่มีองค์ประกอบข้อมูลของหน้านั้น (`submit-files` · `result-row` · `report-row` · `telemetry-pending`)

| รหัส | ชื่อ | FR/BR ที่ครอบ | บทบาท/เงื่อนไขก่อน | ขั้นตอน | ข้อมูล | ผลที่คาดหวัง | ความสำคัญ | ประเภท | ไฟล์สคริปต์ |
|---|---|---|---|---|---|---|---|---|---|
| TC-SYS-1 | `/api/health` | FR-20 | stack เปิดแล้ว | `GET /api/health` | — | 200 · body `{"status":"ok"}` (ด่านแรก ไม่ผ่าน = หยุดทั้งชุด) | Must | API | `test_access.py` |
| TC-SYS-2 | `build-stamp` ทุกหน้า | FR-20 | ไม่ล็อกอิน (`/login`) · `staff1` (`/submit` `/results`) · `reviewer1` (`/report`) · `admin1` (`/telemetry`) | เปิด 5 หน้า → อ่านข้อความ `build-stamp` | — | ทุกหน้ามี `build-stamp` 1 จุด · มี `hw-75b-7fhuqx` · `mock` · รหัส commit แบบสั้น (ไม่ว่าง) · เวลา UTC แบบ ISO ต่างจากนาฬิกา UTC ของเครื่องทดสอบ ≤ 300 วินาที | Must | UI | `test_access.py` |
| TC-AUTH-1 | ล็อกอินได้ครบ 4 บัญชี | FR-01 | ไม่ล็อกอิน | LOGIN-UI แต่ละบัญชี (context ใหม่ทุกบัญชี) | `staff1` · `staff2` · `reviewer1` · `admin1` / `Hw-test-pass` | ออกจาก `/login` ได้ · มี cookie session · ไม่มี `login-error` | Must | UI | `test_access.py` |
| TC-AUTH-2 | รหัสผิด/ผู้ใช้ไม่มีอยู่เข้าไม่ได้ | FR-01 · NFR-10 | ไม่ล็อกอิน | LOGIN-UI ด้วยรหัสผิด และชื่อผู้ใช้ที่ไม่มี → เปิด `/results` | `staff1` / `wrong-pass` · `nobody` / `Hw-test-pass` | `login-error` มองเห็น · ยังอยู่ `/login` · ไม่มี cookie session · `/results` → `/login` | Must | UI | `test_access.py` |
| TC-AUTH-3 | ออกจากระบบแล้วเข้าหน้าป้องกันไม่ได้ | FR-01 · FR-02 | `staff1` ล็อกอินแล้ว | ออกจากระบบ (ปุ่มใน NavBar หรือ `POST /api/auth/logout`) → เปิด `/results` | — | `/results` → `/login` | Should | UI | `test_access.py` |
| TC-TAPI-1 | API ทดสอบต้องมี key | FR-19 | PRE-G12 (มี 4 แถว) | `POST /api/test/reset` (ก) ไม่มี header (ข) `X-Test-Key: wrong` · `POST /api/test/dispatcher {"paused": true}` ไม่มี header → COUNT | — | ทุกคำขอได้ 401 หรือ 403 · COUNT ยัง 4 · Dispatcher ยังทำงาน (ส่ง 1 ไฟล์แล้วได้ `OK`) | Must | API | `test_access.py` |
| TC-TAPI-2 | ปิด API ทดสอบแล้วได้ 404 | FR-19 | ท้ายรอบ · รีสตาร์ต `web` ด้วย `ENABLE_TEST_API=0` (override ผ่าน `docker compose run`/ไฟล์ env ชั่วคราว ไม่แก้ `.env` ถาวร) | `POST /api/test/reset` และ `/api/test/dispatcher` พร้อม key ถูก → คืนค่า `ENABLE_TEST_API=1` | — | 404 ทั้งสอง · หลังคืนค่า reset ได้ 200 | Should | API | `test_access.py` |
| TC-G12-1 | `staff2` เห็นเฉพาะ U2 | FR-02 · FR-13 · BR-G12 | PRE-G12 · `staff2` | `/results` · `GET /api/results` · `GET /api/results?unit=U1` | — | UI 2 แถว `data-unit="U2"` ทั้งหมด · API ทั้งสองแบบไม่มีแถว `unit="U1"` | Must | UI | `test_access.py` |
| TC-G12-2 | `reviewer1` เห็นทุกหน่วยและแก้ผลได้ | FR-02 · FR-13 · FR-14 · BR-G12 | PRE-G12 · `reviewer1` | `/results` | — | 4 แถว (U1 2 · U2 2) · ทุกแถวมี `override-open` | Must | UI | `test_access.py` |
| TC-G12-3 | `admin1` เข้า `/submit` `/results` `/report` ไม่ได้ | FR-02 · BR-G12 | PRE-G12 · `admin1` | เปิด 3 หน้า บันทึกรหัส HTTP และ URL สุดท้าย | — | ทั้ง 3 หน้า "ถูกปฏิเสธ" (นิยามด้านบน) · ไม่เห็น `result-row` ใด | Must | UI | `test_access.py` |
| TC-G12-4 | `staff1` เข้า `/telemetry` `/report` ไม่ได้ | FR-02 · BR-G12 | PRE-G12 · `staff1` | เปิด 2 หน้า | — | ทั้ง 2 หน้า "ถูกปฏิเสธ" | Must | UI | `test_access.py` |
| TC-G12-5 | `admin1` เปิด `/telemetry` ได้ | FR-02 · FR-18 · BR-G12 | PRE-G12 · `admin1` | เปิด `/telemetry` | — | เห็น `telemetry-pending` และ `upstream-row` ≥ 1 แถว | Must | UI | `test_access.py` |
| TC-G12-6 | ไม่ล็อกอินถูกพากลับ `/login` | FR-02 · BR-G12 | ไม่มี cookie | เปิด `/submit` `/results` `/report` `/telemetry` | — | ทุกหน้า URL สุดท้าย `/login` | Must | UI | `test_access.py` |
| TC-G12-7 | `admin1` ส่งงานและแก้ผลผ่าน API ไม่ได้ | FR-02 · FR-14 · BR-G12 · BR-G8 | PRE-G12 · LOGIN-API(`admin1`) | SUBMIT-API 1 ไฟล์ · OVERRIDE-API(แถวแรก, `OK`, `1234567890`) | `bulk/…_01` | ทั้งสอง 403 · COUNT ยัง 4 · DB `overrides` = 0 แถว | Must | API | `test_access.py` |
| TC-G12-8 | เมทริกซ์สิทธิ์ของ API | FR-02 · BR-G12 | PRE-G12 | `staff1`: `GET /api/report` · `/api/report/csv` · `/api/telemetry` · `admin1`: `GET /api/results` · ไม่มี cookie: `GET /api/results` · `POST /api/submit` · `POST /api/override` | — | ผู้ล็อกอินแต่ไม่มีสิทธิ์ → 403 · ไม่ล็อกอิน → 401 หรือ 403 · ไม่มี body ข้อมูลรายการรั่ว | Must | API | `test_access.py` |
| TC-G12-9 | `reviewer1` ไม่ใช่ผู้ส่งงาน | FR-02 · BR-G12 | PRE-G12 · `reviewer1` | เปิด `/submit` · SUBMIT-API 1 ไฟล์ | `bulk/…_01` | `/submit` "ถูกปฏิเสธ" · API 403 · COUNT ยัง 4 | Should | UI | `test_access.py` |
| TC-G12-10 | `staff1` เห็นเฉพาะ U1 และไม่มีปุ่มแก้ผล | FR-02 · FR-13 · FR-14 · BR-G12 | PRE-G12 · `staff1` | `/results` | — | 2 แถว `data-unit="U1"` ทั้งหมด · ไม่มี `override-open` | Must | UI | `test_access.py` |

### 2.7 การแก้ผล G8 และประวัติ (10 ข้อ · `test/e2e/test_access.py`)

ข้อมูลของ G8 (**PRE-G8** ทำครั้งเดียวสำหรับทั้งกลุ่ม ตามลำดับในหัวข้อ 1.8): RESET · `staff1` SUBMIT-API `kA_f79_d100_g1.jpg … _g6.jpg` (6 ไฟล์ ได้ `WARN` จาก R1) → WAIT-FINAL · "ปฏิเสธ" = `override-error` มองเห็น + `data-status` เดิม + DB `overrides` ไม่มีแถวใหม่ + OVERRIDE-API ค่าเดียวกันได้ไม่ใช่ 2xx

| รหัส | ชื่อ | FR/BR ที่ครอบ | บทบาท/เงื่อนไขก่อน | ขั้นตอน | ข้อมูล | ผลที่คาดหวัง | ความสำคัญ | ประเภท | ไฟล์สคริปต์ |
|---|---|---|---|---|---|---|---|---|---|
| TC-G8-1 | เหตุผล 9 ตัวอักษร ต่ำกว่าเส้น | FR-14 · BR-G8 | PRE-G8 · `reviewer1` | OVERRIDE-UI(`_g1`, `OK`, เหตุผล) | `123456789` (9) | ปฏิเสธ · `data-status="WARN"` | Must | UI | `test_access.py` |
| TC-G8-2 | เหตุผล 10 ตัวอักษร เท่ากับเส้น | FR-14 · FR-15 · BR-G8 | ต่อจาก TC-G8-1 · `reviewer1` | OVERRIDE-UI(`_g1`, `OK`, เหตุผล) | `1234567890` (10) | **รับ** · `data-status="OK"` · `data-original-status="WARN"` | Must | UI | `test_access.py` |
| TC-G8-3 | เหตุผล 11 ตัวอักษร สูงกว่าเส้น | FR-14 · BR-G8 | PRE-G8 · `reviewer1` | OVERRIDE-UI(`_g2`, `OK`, เหตุผล) | `12345678901` (11) | รับ · `data-status="OK"` · `data-original-status="WARN"` | Must | UI | `test_access.py` |
| TC-G8-4 | ช่องว่างหัวท้ายไม่นับ | FR-14 · BR-G8 | PRE-G8 · `reviewer1` | OVERRIDE-UI(`_g3`, `OK`, เหตุผล) | ช่องว่าง 2 + `123456789` + ช่องว่าง 2 (ยาว 13 · ตัดแล้ว 9) | ปฏิเสธ · `data-status="WARN"` | Must | UI | `test_access.py` |
| TC-G8-5 | ภาษาไทยนับ code point (8 / 15) | FR-14 · BR-G8 | PRE-G8 · `reviewer1` | OVERRIDE-UI(`_g4`, `OK`, 8 ตัว) → OVERRIDE-UI(`_g4`, `OK`, 15 ตัว) | `ตรวจแล้ว` (8) · `ตรวจแล้วถูกต้อง` (15) | 8 → ปฏิเสธ · 15 → รับ `data-status="OK"` | Should | UI | `test_access.py` |
| TC-G8-6 | ผู้ส่งงานแก้ผลไม่ได้ | FR-14 · FR-02 · BR-G8 · BR-G12 | PRE-G8 · `staff1` | `/results` หา `override-open` · LOGIN-API(`staff1`) OVERRIDE-API(`_g6`, `OK`, `1234567890`) | — | ไม่มี `override-open` · API 403 · `_g6` ยัง `WARN` · DB `overrides` ของ `_g6` = 0 | Must | UI | `test_access.py` |
| TC-G8-7 | ผู้ดูแลระบบแก้ผลไม่ได้ | FR-14 · FR-02 · BR-G8 · BR-G12 | PRE-G8 · `admin1` | LOGIN-API(`admin1`) OVERRIDE-API(`_g6`, `OK`, `1234567890`) | — | 403 · `_g6` ยัง `WARN` | Must | API | `test_access.py` |
| TC-G8-8 | แก้ซ้ำเก็บประวัติครบและสถานะแรกคงเดิม | FR-15 · FR-14 · BR-G8 | ต่อจาก TC-G8-2 · `reviewer1` | OVERRIDE-UI(`_g1`, `ALERT`, เหตุผล) → DB(`SELECT from_status, to_status FROM overrides WHERE item_id = … ORDER BY created_at, id`) | `เหตุผลรอบสอง10` (14) | `data-status="ALERT"` · `data-original-status="WARN"` · `overrides` 2 แถว: `WARN→OK` แล้ว `OK→ALERT` | Must | UI | `test_access.py` |
| TC-G8-9 | ภาษาไทยที่เส้นพอดี (9 / 10) | FR-14 · BR-G8 | PRE-G8 · `reviewer1` | OVERRIDE-UI(`_g5`, `OK`, 9 ตัว) → OVERRIDE-UI(`_g5`, `OK`, 10 ตัว) | `ตรวจแล้วน` (9) · `ตรวจแล้วนะ` (10) | 9 → ปฏิเสธ · 10 → รับ | Should | UI | `test_access.py` |
| TC-HIS-1 | ประวัติเก็บสถานะเดิม ผู้แก้ เวลา เหตุผล | FR-15 · BR-G8 | ต่อจาก TC-G8-2 | DB(`SELECT o.from_status, o.to_status, o.reason, u.username, o.created_at FROM overrides o JOIN users u ON u.id = o.user_id WHERE o.item_id = (SELECT id FROM items WHERE filename = 'kA_f79_d100_g1.jpg') ORDER BY o.id LIMIT 1`) | — | `WARN` · `OK` · `1234567890` · `reviewer1` · `created_at` ห่างจากเวลากด `override-submit` ≤ 120 วินาที | Must | API | `test_access.py` |

### 2.8 รายงานรายวัน G9 · G10 · G11 · คุณภาพ · Serving (21 ข้อ · `test/e2e/test_report.py`)

ทุกข้อ RESET ก่อน (ยกเว้น "ต่อจาก") · `staff1` ส่งชุดตาม "องค์ประกอบรายงาน" (หัวข้อ 1.5) แล้ว WAIT-FINAL · อ่าน `report-row[data-unit="U1"]` ของวันนี้ (Asia/Bangkok) ด้วย `reviewer1` · ชุดใหญ่ส่งเป็นชุดละ ≤ 30

| รหัส | ชื่อ | FR/BR ที่ครอบ | บทบาท/เงื่อนไขก่อน | ขั้นตอน | ข้อมูล | ผลที่คาดหวัง | ความสำคัญ | ประเภท | ไฟล์สคริปต์ |
|---|---|---|---|---|---|---|---|---|---|
| TC-RPT-1 | ไม่มีรายการ ตัวหาร 0 | FR-16 · BR-G9 · BR-G10 | RESET · `reviewer1` | REPORT(วันนี้) | — | U1: `data-total="0"` · `data-ok-rate="NA"` · `data-alert="none"` | Must | UI | `test_report.py` |
| TC-RPT-2 | มีแต่ INVALID และ ERROR | FR-16 · BR-G9 | RESET · `staff1` · `reviewer1` | ส่ง → WAIT-FINAL → REPORT | INVALID 3 · ERROR 2 | `data-total="5"` · `data-n-invalid="3"` · `data-n-error="2"` · `data-ok-rate="NA"` · `data-alert="none"` | Must | UI | `test_report.py` |
| TC-RPT-3 | 3 ÷ 4 = 75.0 เท่ากับเส้น ไม่แดง | FR-16 · BR-G9 · BR-G10 | RESET · `staff1` · `reviewer1` | ส่ง → WAIT-FINAL → REPORT | OK 3 · WARN 1 | `data-ok-rate="75.0"` · `data-alert="none"` · `data-total="4"` | Must | UI | `test_report.py` |
| TC-RPT-4 | INVALID/ERROR ไม่เข้าตัวตั้งและตัวหาร | FR-16 · BR-G9 | RESET · `staff1` · `reviewer1` | ส่ง → WAIT-FINAL → REPORT | OK 3 · WARN 1 · INVALID 5 · ERROR 2 | `data-total="11"` · `n-ok` 3 · `n-warn` 1 · `n-invalid` 5 · `n-error` 2 · `data-ok-rate="75.0"` · `data-alert="none"` | Must | UI | `test_report.py` |
| TC-RPT-5 | 125 ÷ 167 = 74.9 ต่ำกว่าเส้น แดง | FR-16 · BR-G9 · BR-G10 | RESET · `staff1` · `reviewer1` | ส่ง 6 ชุด (30 × 5 + 17) → WAIT-FINAL → REPORT | OK 125 · WARN 30 · ALERT 12 (ตัวหาร 167) | `data-ok-rate="74.9"` (74.850…% ปัดครึ่งขึ้น) · `data-alert="red"` · `data-total="167"` | Must | UI | `test_report.py` |
| TC-RPT-6 | 127 ÷ 169 = 75.1 สูงกว่าเส้น ไม่แดง | FR-16 · BR-G9 · BR-G10 | RESET · `staff1` · `reviewer1` | ส่ง 6 ชุด (30 × 5 + 19) → WAIT-FINAL → REPORT | OK 127 · WARN 30 · ALERT 12 (ตัวหาร 169) | `data-ok-rate="75.1"` (75.147…%) · `data-alert="none"` | Must | UI | `test_report.py` |
| TC-RPT-7 | ปัดครึ่งขึ้น 6.25 → 6.3 | FR-16 · BR-G9 · BR-G10 | RESET · `staff1` · `reviewer1` | ส่ง → WAIT-FINAL → REPORT | OK 1 · WARN 15 (ตัวหาร 16) | `data-ok-rate="6.3"` (ไม่ใช่ 6.2) · `data-alert="red"` | Must | UI | `test_report.py` |
| TC-RPT-8 | ALERT นับในตัวหาร | FR-16 · BR-G9 · BR-G10 | RESET · `staff1` · `reviewer1` | ส่ง → WAIT-FINAL → REPORT | OK 3 · WARN 1 · ALERT 1 | `data-ok-rate="60.0"` · `data-alert="red"` · `n-alert` 1 | Must | UI | `test_report.py` |
| TC-RPT-9 | ใช้สถานะหลังแก้ (WARN → OK) | FR-16 · FR-14 · BR-G9 | ข้อมูลเดียวกับ TC-RPT-3 (RESET ใหม่) · `reviewer1` | OVERRIDE-UI(แถว WARN, `OK`, `1234567890`) → REPORT | OK 3 · WARN 1 | `data-ok-rate="100.0"` · `data-alert="none"` · `n-ok` 4 · `n-warn` 0 | Must | UI | `test_report.py` |
| TC-RPT-10 | แก้ OK → INVALID แล้วออกจากตัวหาร | FR-16 · FR-14 · BR-G9 · BR-G10 | ข้อมูลเดียวกับ TC-RPT-3 (RESET ใหม่) · `reviewer1` | OVERRIDE-UI(แถว OK 1 แถว, `INVALID`, `1234567890`) → REPORT | OK 3 · WARN 1 | `data-ok-rate="66.7"` (2 ÷ 3) · `data-alert="red"` · `n-invalid` 1 · `data-total="4"` | Must | UI | `test_report.py` |
| TC-RPT-11 | 1 แถวต่อหน่วย แยก U1 · U2 | FR-16 · BR-G9 · BR-G10 · BR-G12 | RESET · `staff1` · `staff2` · `reviewer1` | `staff1` ส่ง OK 4 · `staff2` ส่ง OK 2 + WARN 2 → WAIT-FINAL → REPORT | — | `report-row` 1 แถวต่อหน่วย · U1 `100.0` `none` total 4 · U2 `50.0` `red` total 4 | Must | UI | `test_report.py` |
| TC-RPT-12 | ขอบวันที่ 23:59:59 / 00:00:00 เวลาไทย (ฝั่งรายงาน) | FR-16 · BR-G9 | RESET · `staff1` · `reviewer1` · ใช้ DB | ส่ง 2 ไฟล์ → WAIT-FINAL → DB `UPDATE items SET submitted_at = …, submitted_date = …` ตามข้อมูล (แก้ 1 แถวต่อคำสั่ง ยืนยันด้วย SELECT) → REPORT(2026-12-19) · REPORT(2026-12-20) | `kA_f90_d100_tz1.jpg` → `2026-12-19T16:59:59Z` · `kA_f40_d100_tz2.jpg` → `2026-12-19T17:00:00Z` | 2026-12-19: U1 total 1 · `n-ok` 1 · `100.0` · `none` · 2026-12-20: U1 total 1 · `n-alert` 1 · `0.0` · `red` | Should | UI | `test_report.py` |
| TC-RPT-13 | ส่งจริงช่วงวันที่ UTC ≠ วันที่ไทย (ฝั่งบันทึก) **ผูกกับเวลา** | FR-16 · BR-G9 | marker `tz_window` · ต้องรัน 00:10–06:50 เวลาไทย (นอกช่วง → BLOCKED พร้อมเวลาที่อ่านได้) · RESET · `staff1` · `reviewer1` | ส่ง 1 ไฟล์ → WAIT-FINAL → `/report` (ค่าเริ่มต้น) · REPORT(วันที่ UTC ปัจจุบัน) · DB `submitted_date` | `kA_f90_d100_tz.jpg` | นับในวันที่ไทย (= วันที่ UTC + 1): `/report` ค่าเริ่มต้น U1 total 1 · REPORT(วันที่ UTC) U1 total 0 · `submitted_date` = วันที่ไทย | Must | UI | `test_report.py` |
| TC-RPT-14 | ค่าเริ่มต้นของ `report-date` เป็นวันนี้ตามเวลาไทย **ผูกกับเวลา** | FR-16 · FR-17 · BR-G9 | marker `tz_window` (00:10–06:50 เวลาไทย) · `reviewer1` | เปิด `/report` ไม่ใส่วันที่ → อ่านค่า `report-date` → กด `report-export-csv` | — | `report-date` = วันที่ไทย (≠ วันที่ UTC ณ เวลารัน) · คอลัมน์ `date` ใน CSV = วันที่เดียวกัน | Should | UI | `test_report.py` |
| TC-RPT-15 | `total` นับเฉพาะรายการที่ได้สถานะสุดท้าย | FR-16 · BR-G9 | RESET → PAUSE · `staff1` · `reviewer1` | ส่ง OK 3 → REPORT (ขณะหยุด) → RESUME → WAIT-FINAL → REPORT | OK 3 | ขณะหยุด U1 `data-total="0"` · `NA` · หลังจบ `data-total="3"` · `100.0` | Should | UI | `test_report.py` |
| TC-CSV-1 | CSV หัวคอลัมน์และค่าตรง `report-row` | FR-17 · BR-G11 | ต่อจาก TC-RPT-11 · `reviewer1` | `/report` → กด `report-export-csv` (รับ download) → แยกบรรทัด | — | บรรทัดแรก `date,unit,total,ok,warn,alert,invalid,error,ok_rate` ตรงตัว · 1 แถวต่อหน่วย · `<วันนี้>,U1,4,4,0,0,0,0,100.0` · `<วันนี้>,U2,4,2,2,0,0,0,50.0` · ทุกค่าเท่ากับ attribute ของ `report-row` | Should | UI | `test_report.py` |
| TC-CSV-2 | CSV ของวันที่ไม่มีข้อมูลได้ `NA` | FR-17 · BR-G11 · BR-G9 | RESET · `reviewer1` | กรอก `report-date` = 2026-11-30 → ดูรายงาน → `report-export-csv` | 2026-11-30 | แถวข้อมูลของ CSV = `report-row` ของวันนั้นทุกค่า · ทุกแถว `ok_rate` = `NA` · total 0 · คอลัมน์ `date` = `2026-11-30` | Should | UI | `test_report.py` |
| TC-CSV-3 | CSV รวม INVALID/ERROR และเปลี่ยนตามการแก้ผล | FR-17 · FR-16 · BR-G11 · BR-G9 | ข้อมูลเดียวกับ TC-RPT-4 · `reviewer1` | `report-export-csv` → OVERRIDE-UI(แถว WARN, `OK`, `1234567890`) → `report-export-csv` อีกครั้ง | OK 3 · WARN 1 · INVALID 5 · ERROR 2 | ครั้งแรก `<วันนี้>,U1,11,3,1,0,5,2,75.0` · ครั้งที่สอง `<วันนี้>,U1,11,4,0,0,5,2,100.0` · ทั้งสองครั้งตรงกับ `report-row` ขณะนั้น | Should | UI | `test_report.py` |
| TC-QUAL-1 | สูตร `acc_*` ตามโจทย์ §6 | FR-23 | ไม่ต้องใช้เว็บ · มี `$SS_APP_DIR/ai/common/hw.py` | `python -I` เรียก `metrics(preds, truth)` ด้วยตัวอย่าง 4 ชิ้น แล้วเพิ่มชิ้นที่ 5 `answer = null` | ตาราง ✓/✗ โจทย์ §6 | 4 ชิ้น: `acc_category` 75.0 · `acc_gender` 75.0 · `acc_colour` 50.0 · `acc_mean` 66.7 · 5 ชิ้น: 60.0 · 60.0 · 40.0 · 53.3 | Must | API | `test_report.py` |
| TC-QUAL-2 | หลักฐานการเทรนสอดคล้องข้อกำหนด | FR-23 · NFR-09 | มีโฟลเดอร์ `results/train/` จากระยะ M (ไม่มี → BLOCKED) | อ่าน `prompt.md` · `labels.json` · `train-config.json` · `train-log.csv` | — | มี `prompt.md` ไม่ว่าง · `labels.json` มีรายการ `category` `gender` `colour` · `train-config.json` seed = **3656741202** · ช่วงแถว train 1,000–8,999 · val 9,000–9,999 · `max_tokens` 160 · ช่วงเวลาใน `train-log.csv` ≤ 60 นาที | Must | API | `test_report.py` |
| TC-SRV-1 | สูตร Serving benchmark และ SLO | FR-24 · NFR-01 · NFR-02 · NFR-03 | มีซอร์ส `ai/loadgen/summarize.py` · ไฟล์ `results/serving/loadgen_raw.jsonl` จากระยะ C (ไม่มี → ส่วน (ข) BLOCKED) | (ก) ป้อนข้อมูลสังเคราะห์ 200 คำขอ: สำเร็จ 199 ทุกตัว `t_first − t_start` = 1.000 วินาที · `completion_tokens` 160 · `t_end − t_first` = 8.000 วินาที · ล้มเหลว 1 (ข) ถ้ามีไฟล์จริงคำนวณ SLO | ข้อมูลสังเคราะห์ (ค่าเท่ากันทุกตัว จึงไม่ขึ้นกับวิธีคิดเปอร์เซ็นไทล์) | (ก) `ttft_ms` = 1,000 · `speed_tps` = 20.0 · error rate = 0.5% (ข) p95 `ttft_ms` ≤ 2,000 · p5 `speed_tps` ≥ 15.0 · error < 1% | Should | API | `test_report.py` |

### 2.9 โหมดฝังบั๊ก `BUG_MODE` (D5) (2 ข้อ · ทั้ง 4 ไฟล์)

| รหัส | ชื่อ | FR/BR ที่ครอบ | บทบาท/เงื่อนไขก่อน | ขั้นตอน | ข้อมูล | ผลที่คาดหวัง | ความสำคัญ | ประเภท | ไฟล์สคริปต์ |
|---|---|---|---|---|---|---|---|---|---|
| TC-BUG-1 | รันชุดทดสอบกับ `BUG_MODE=1` แบบไม่ดูเฉลย | BR-R1a · BR-R1b · BR-R2a · BR-R2b · BR-R3 · BR-R4 · BR-G3 · BR-G4 · BR-G5 · BR-G6 | รอบปกติผ่าน Exit Criteria ข้อ 1 · 4 แล้ว · `BUG_MODE=1 docker compose up -d --force-recreate web` · ไม่เปิด `BUGS-SECRET.md` | `pytest test/e2e` ทั้งชุด → เก็บผลดิบ `test/evidence/bughunt/` → จัดกลุ่ม TC ที่ล้มตามกติกา (R1–R4 · G3–G6) | ทุกข้อมูลของหัวข้อ 2.1–2.8 | มีกติกาที่ "ล้มใหม่" เทียบกับรอบ `BUG_MODE=0` อย่างน้อย **2 จาก 3** กติกาที่ฝัง (เป้า 3/3) · ทุกกติกาที่จับได้ระบุรหัส TC ที่ล้ม | Must | API | `test_rules.py` · `test_queue.py` · `test_access.py` · `test_report.py` |
| TC-BUG-2 | คืน `BUG_MODE=0` แล้วไม่มีผลบวกเท็จ | ทุก FR/BR ของชุด | ต่อจาก TC-BUG-1 · `BUG_MODE=0` · recreate `web` | รันชุดเดียวกันซ้ำ | เหมือน TC-BUG-1 | TC ที่ล้มใน TC-BUG-1 กลับมา PASS ทั้งหมด · ผลบวกเท็จ (ล้มทั้งสองโหมด) = 0 | Must | API | `test_rules.py` · `test_queue.py` · `test_access.py` · `test_report.py` |

---

## 3. Traceability (FR / BR → Test Case)

ครบทุกรหัสใน [REQUIREMENTS.md](../docs/REQUIREMENTS.md): **FR-01…FR-24 (24 ข้อ)** · **BR-G1…BR-G12 + BR-R1a · BR-R1b · BR-R2a · BR-R2b · BR-R3 · BR-R4 (18 รหัส = 16 กติกา)** · ทุกแถวมี TC ≥ 1 ข้อ

### 3.1 Functional Requirements

| รหัส | เรื่อง | Test Case | จำนวน |
|---|---|---|---|
| FR-01 | เข้า/ออกจากระบบ | TC-AUTH-1 · TC-AUTH-2 · TC-AUTH-3 | 3 |
| FR-02 | สิทธิ์ (G12) | TC-G12-1…10 · TC-G8-6 · TC-G8-7 · TC-AUTH-3 | 13 |
| FR-03 | ส่งชุดภาพ | TC-G1-1…4 · TC-G2-1 · TC-G2-2 · TC-G3-1 · TC-G3-2 · TC-G3-4 · TC-G5-4 · TC-G6-4 | 11 |
| FR-04 | ตรวจชุดแบบ atomic | TC-G1-1 · TC-G1-5 · TC-G2-3…10 · TC-G3-3 · TC-G6-3 · TC-G6-9 · TC-OUT-2 | 14 |
| FR-05 | อ่านขนาดภาพจริง | TC-R4-1…7 · TC-PRI-2 · TC-PRI-6 · TC-MOCK-3 · TC-G2-6 · TC-G2-10 | 12 |
| FR-06 | Outbox | TC-OUT-1 · TC-G6-1 | 2 |
| FR-07 | Dispatcher: ลำดับหยิบ · `data-seq` | TC-G4-1…5 · TC-SEQ-1 · TC-OUT-1 | 7 |
| FR-08 | Dispatcher: เรียก NGINX · `X-Upstream` · `X-Request-Id` | TC-LOG-1 · TC-G5-5 · TC-TEL-2 · TC-RES-1 | 4 |
| FR-09 | ลองซ้ำ (G5) | TC-G5-1…5 · TC-FO-1 | 6 |
| FR-10 | แปลงคำตอบโมเดล | TC-ANS-1 · TC-ANS-2 · TC-R1-1…8 · TC-R2-1…7 | 17 |
| FR-11 | เครื่องคิดสถานะ | TC-RULE-1 · TC-R1-1…8 · TC-R2-1…7 · TC-R3-1…4 · TC-R4-1…3 · TC-PRI-1…6 · TC-MOCK-1 | 30 |
| FR-12 | เพดาน 429 (G6) | TC-G6-1…8 · TC-G6-10 · TC-G6-11 · TC-TEL-1 | 11 |
| FR-13 | หน้าผล | TC-RES-1…3 · TC-G12-1 · TC-G12-2 · TC-G12-10 · TC-LOG-1 | 7 |
| FR-14 | แก้ผล (G8) | TC-G8-1…9 · TC-G12-2 · TC-G12-7 · TC-G12-10 · TC-RPT-9 · TC-RPT-10 | 14 |
| FR-15 | ประวัติการแก้ | TC-HIS-1 · TC-G8-2 · TC-G8-8 | 3 |
| FR-16 | รายงานรายวัน | TC-RPT-1…15 · TC-CSV-3 | 16 |
| FR-17 | ส่งออก CSV (G11) | TC-CSV-1…3 · TC-RPT-14 | 4 |
| FR-18 | Telemetry | TC-TEL-1 · TC-TEL-2 · TC-LB-1 · TC-FO-1 · TC-G12-5 · TC-G6-11 | 6 |
| FR-19 | API ทดสอบ | TC-TAPI-1 · TC-TAPI-2 · TC-SEQ-1 (RESET ตั้ง seq ใหม่) | 3 |
| FR-20 | Health และ build stamp | TC-SYS-1 · TC-SYS-2 | 2 |
| FR-21 | mock-ai | TC-MOCK-1…3 (หัวข้อ 2.1) · TC-MOCK-4 (หัวข้อ 2.4 · mock หน่วง `MOCK_DELAY_MS`) · TC-ANS-1 · TC-G5-1 · TC-G5-2 | 7 |
| FR-22 | NGINX | TC-KEY-1 · TC-LB-1 · TC-FO-1 · TC-LOG-1 | 4 |
| FR-23 | Pipeline โมเดล | TC-QUAL-1 · TC-QUAL-2 | 2 |
| FR-24 | Serving benchmark | TC-SRV-1 | 1 |

### 3.2 Business Rules

| รหัส | กติกา | Test Case (ค่าขอบ 3 จุดอยู่ในข้อที่เป็นตัวหนา) | จำนวน |
|---|---|---|---|
| BR-G1 | ขนาดชุด 1–30 | **TC-G1-3 · TC-G1-4 · TC-G1-5** · TC-G1-1 · TC-G1-2 · TC-G6-9 · TC-OUT-2 | 7 |
| BR-G2 | ภาพ JPG/PNG ≤ 5,242,880 ไบต์ | **TC-G2-1 · TC-G2-2 · TC-G2-3** · TC-G2-4…10 · TC-OUT-2 | 11 |
| BR-G3 | ชุดด่วน ≤ 5 | **TC-G3-1 · TC-G3-2 · TC-G3-3** · TC-G3-4 · TC-G6-8 · TC-OUT-2 · TC-BUG-1 | 7 |
| BR-G4 | ลำดับ 4 : 1 | **TC-G4-5 (ติดกัน 3 และ 4) · TC-G4-2 (ไม่มีปกติรอ)** · TC-G4-1 · TC-G4-3 · TC-G4-4 · TC-BUG-1 | 6 |
| BR-G5 | ลองซ้ำ ≤ 3 | **TC-G5-1 · TC-G5-2 · TC-G5-5** · TC-G5-3 · TC-G5-4 · TC-FO-1 · TC-BUG-1 | 7 |
| BR-G6 | P + n ≤ 200 · 429 · Retry-After | **TC-G6-1 · TC-G6-2 · TC-G6-3** · TC-G6-4…11 · TC-TEL-1 · TC-BUG-1 | 13 |
| BR-G7 | INVALID > ALERT > WARN > OK | **TC-PRI-1 · TC-PRI-2 · TC-PRI-3** · TC-PRI-4…6 · TC-ANS-1 · TC-RULE-1 | 8 |
| BR-G8 | แก้ผลเฉพาะผู้ตรวจทาน · เหตุผล ≥ 10 | **TC-G8-1 · TC-G8-2 · TC-G8-3** · TC-G8-4…9 · TC-HIS-1 · TC-G12-7 | 11 |
| BR-G9 | อัตราปกติรายวัน | **TC-RPT-1 (ตัวหาร 0) · TC-RPT-7 (ครึ่งพอดี) · TC-RPT-3 (75.0)** · TC-RPT-2 · 4 · 5 · 6 · 8…15 · TC-CSV-2 · TC-CSV-3 | 17 |
| BR-G10 | ต่ำกว่า 75.0 → แดง | **TC-RPT-5 (74.9) · TC-RPT-3 (75.0) · TC-RPT-6 (75.1)** · TC-RPT-1 (NA) · TC-RPT-7 · TC-RPT-8 · TC-RPT-10 · TC-RPT-11 | 8 |
| BR-G11 | CSV | **TC-CSV-1 · TC-CSV-2 · TC-CSV-3** | 3 |
| BR-G12 | สิทธิ์ 3 กลุ่ม | **TC-G12-1 · TC-G12-3 · TC-G12-4** · TC-G12-2 · 5…10 · TC-G8-6 · TC-G8-7 · TC-G6-10 · TC-RPT-11 | 14 |
| BR-R1a | R1 เส้น `conf_pct` = 80 | **TC-R1-4 · TC-R1-5 · TC-R1-6** · TC-R1-8 · TC-ANS-2 · TC-RULE-1 · TC-BUG-1 | 7 |
| BR-R1b | R1 เส้น `conf_pct` = 50 | **TC-R1-1 · TC-R1-2 · TC-R1-3** · TC-R1-7 · TC-PRI-1 · TC-PRI-5 · TC-ANS-2 · TC-RULE-1 · TC-BUG-1 | 9 |
| BR-R2a | R2 เส้น L = 20 | **TC-R2-1 · TC-R2-2 · TC-R2-3** · TC-R2-7 · TC-PRI-3 · TC-PRI-5 · TC-ANS-2 · TC-RULE-1 · TC-BUG-1 | 9 |
| BR-R2b | R2 เส้น L = 200 | **TC-R2-4 · TC-R2-5 · TC-R2-6** · TC-PRI-4 · TC-RULE-1 · TC-BUG-1 | 6 |
| BR-R3 | Personal Care | **TC-R3-1 · TC-R3-2 · TC-R3-3 · TC-R3-4** · TC-PRI-1 · TC-PRI-3 · TC-ANS-1 · TC-RULE-1 · TC-BUG-1 | 9 |
| BR-R4 | S < 50 → INVALID | **TC-R4-1 · TC-R4-2 · TC-R4-3** · TC-R4-4…7 · TC-PRI-2 · TC-PRI-6 · TC-RULE-1 · TC-BUG-1 | 11 |

### 3.3 NFR ที่ตรวจได้ในระยะ D (ทางอ้อม)

| NFR | Test Case | หมายเหตุ |
|---|---|---|
| NFR-06 เปิดระบบ ≤ 600 วินาที | TC-SYS-1 (ด่านแรก) | ตรวจเต็มโดย K14 ของผู้สอน · แผนนี้ใช้เป็นเงื่อนไขก่อนเริ่ม |
| NFR-07 ชุด 30 รายการ ≤ 60 วินาที | TC-G1-4 | `MOCK_DELAY_MS=200` |
| NFR-08 Failover | TC-FO-1 | ฉาก V16 |
| NFR-10 ความปลอดภัย | TC-KEY-1 · TC-AUTH-2 · TC-G12-8 | ไม่ตรวจ hash รหัสผ่าน (นอกขอบเขต) |
| NFR-11 ความถูกต้องของข้อมูล | TC-RULE-1 · TC-G2-2 | คำนวณซ้ำจากค่าที่เก็บ · ภาพ 5 MB ผ่าน NGINX |
| NFR-01/02/03 · NFR-04/05/09 | TC-SRV-1 · TC-QUAL-1 · TC-QUAL-2 | เฉพาะสูตรและไฟล์ · ค่าจริงวัดในระยะ M/C |

---

## 4. Exit Criteria (เงื่อนไขตัวเลข)

| # | เกณฑ์ | ค่าที่ต้องได้ | วิธีวัด |
|---|---|---|---|
| 1 | Test Case ความสำคัญ **Must** ผ่าน | **100%** ของข้อ Must ที่รันได้ (103 ข้อ ไม่นับ `BLOCKED`) | นับ `PASS` ÷ (Must − `BLOCKED`) ใน TEST-REPORT |
| 2 | Test Case ความสำคัญ **Should** ผ่าน | **≥ 90%** (≥ 32 จาก 35) | นับ `PASS` ÷ Should ที่รันได้ |
| 3 | Test Case ความสำคัญ **Could** ผ่าน | **≥ 60%** (≥ 2 จาก 3) | นับ `PASS` ÷ Could ที่รันได้ |
| 4 | Test Case ขั้นต่ำโจทย์ §9 | **22/22 PASS** ที่ `BUG_MODE=0` (TC-R1-1…6 · TC-R2-1…6 · TC-R3-1…4 · TC-R4-1…3 · TC-PRI-1 · TC-PRI-2 · TC-MOCK-1) | ผลรายข้อ |
| 5 | ค่าขอบ 3 จุดของกติกากลาง | **100% PASS** ของข้อตัวหนาในตาราง 3.2 ของ BR-G1 · G2 · G3 · G6 · G8 · G10 (18 ข้อ) | ผลรายข้อ |
| 6 | รันครบและมีหลักฐาน | **141/141** TC มีผล (`PASS`/`FAIL`/`BLOCKED`) และมี GIF ≤ 3 MB · ≤ 20 วินาที · รวม ≤ 75 MB | เทียบรหัสในหัวข้อ 2 กับ TEST-REPORT และ `evidence/gif/` |
| 7 | TC ที่ `BLOCKED` | **≤ 5 ข้อ** และต้องเป็นเหตุสภาพแวดล้อมเท่านั้น (ข้อที่ยอมได้: TC-QUAL-2 · TC-SRV-1 (ข) · TC-TAPI-2) · TC-RPT-13/14 ต้องตั้งเวลารันในช่วงที่กำหนด จึงไม่ควรเป็นเหตุ `BLOCKED` | นับ `BLOCKED` พร้อมเหตุผล |
| 8 | Defect ที่เปิดค้าง | Critical **0** · High **0** · Medium **≤ 2** (มีทางเลี่ยงเขียนไว้) | ตารางข้อบกพร่องใน TEST-REPORT |
| 9 | Traceability ที่ผ่านจริง | FR **24/24** · BR **18/18** มี TC ที่ `PASS` ≥ 1 ข้อ (FR-23 · FR-24 นับ `BLOCKED` ได้เมื่อไม่มีไฟล์จากระยะ M/C แต่ TC-QUAL-1 ต้อง PASS) | ตารางหัวข้อ 3 + ผลรายข้อ |
| 10 | จับบั๊กที่ฝัง (D5) | `BUG_MODE=1` จับได้ **≥ 2 จาก 3** กติกา (เป้า 3/3) · `BUG_MODE=0` ผลบวกเท็จ **0** ข้อ | TC-BUG-1 · TC-BUG-2 · `test/evidence/bughunt/` |
| 11 | ความนิ่งของชุดทดสอบ | TC ที่ผลไม่คงที่ (รันซ้ำ 3 รอบได้ทั้งผ่านและไม่ผ่าน) **≤ 2%** (≤ 2 ข้อ) | รันซ้ำข้อที่ล้ม 2 รอบ |
| 12 | เวลา | ชุด 30 รายการได้สถานะสุดท้าย **≤ 60 วินาที** (TC-G1-4) · รันทั้งชุดหลัก (ไม่รวม `tz_window` และ BUG) **≤ 60 นาที** | TC-G1-4 · เวลารวมของ pytest |

ส่งมอบได้เมื่อผ่านครบทุกข้อในตารางนี้ · ข้อใดไม่ผ่านต้องระบุใน TEST-REPORT ว่าไม่ผ่านเกณฑ์ข้อใดและเพราะอะไร

---

## 5. ข้อสมมติ / ความเสี่ยง

| # | ประเภท | รายละเอียด | ผลกระทบ | การรับมือ |
|---|---|---|---|---|
| 1 | ความเสี่ยง (เวลา) | **TC ที่ผูกกับเวลา (G9 เขตเวลา):** TC-RPT-13 และ TC-RPT-14 ต้องรันในช่วง **00:10–06:50 เวลาไทย (Asia/Bangkok) = 17:10–23:50 UTC ของวันก่อนหน้า** ซึ่งเป็นช่วงเดียวที่วันที่ไทย ≠ วันที่ UTC (เว้น 10 นาทีหัวท้ายกันเที่ยงคืน) · ช่วงที่ใกล้ที่สุดนับจากเวลาเขียนแผน (2026-12-21 21:03 เวลาไทย) คือ **2026-12-22 00:10–06:50 เวลาไทย = 2026-12-21T17:10Z–23:50Z** · TC อื่นในกลุ่มรายงาน (TC-RPT-1…12, 15 · TC-CSV-*) **ห้ามเริ่มช่วง 23:55–00:05 เวลาไทย** · TC-SYS-2 เทียบเวลา UTC ยอมคลาด ≤ 300 วินาที | ถ้ารันนอกช่วง ฝั่งบันทึกวันที่จะไม่ถูกทดสอบ (วันที่ไทย = UTC) และผลจะไม่มีความหมาย · ถ้ารันคร่อมเที่ยงคืน ข้อมูลแยก 2 วัน ล้มเท็จ | สคริปต์อ่านนาฬิกาก่อนเริ่ม: นอกช่วง → `BLOCKED` พร้อมเวลาที่อ่านได้ · ตั้ง `cron`/`at` ให้รัน `pytest -m tz_window` อัตโนมัติพร้อมเก็บผลดิบและ GIF · stack ต้องเปิดค้างไว้ถึงเวลารัน · ห้ามสรุปว่า G9 ฝั่งบันทึกผ่านถ้า TC-RPT-13 ยังไม่ได้รัน |
| 2 | ความเสี่ยง | ตอนเขียนแผน (2026-12-21 14:03Z) `curl http://localhost:3430/api/health` จากเครื่องผู้เขียนได้รหัส 000 (เชื่อมต่อไม่ได้) | ทุก TC ล้มด้วยเหตุสภาพแวดล้อม | ตั้ง `SS_BASE_URL` ให้ตรงเครื่องที่รัน · TC-SYS-1 เป็นด่านแรก ถ้าล้มให้หยุดและแก้ URL (จัดเป็นสคริปต์ผิด ไม่ใช่เว็บผิด) |
| 3 | ข้อสมมติ | เส้นทาง API ในเอกสาร (`/api/batches` · `/api/items/:id/override` · ตาราง `item_overrides`) ต่างจากโค้ดจริง (`/api/submit` · `/api/override` · `overrides`) และชื่อคอลัมน์ลำดับเข้าคิว (เอกสาร `enqueue_order` · `schema.sql` `enqueue_no`) — แผนนี้ยึดโค้ดจริง (หัวข้อ 1.7) | ถ้าโค้ดเปลี่ยนเส้นทางหรือ schema ภายหลัง สคริปต์ API/SQL ล้ม | เก็บเส้นทางเป็นค่าคงที่ใน `conftest.py` จุดเดียว · ชื่อคอลัมน์ลำดับเข้าคิวอ่านจาก `information_schema` ตอนรัน (`ENQ_COL`) · บันทึกความไม่ตรงของเอกสารเป็น Low |
| 4 | ข้อสมมติ | การปฏิเสธ G1–G3 โค้ดตอบ 422 แต่โจทย์บังคับเพียง `submit-error` + ไม่บันทึก | รหัสอื่นที่ยังปฏิเสธถูกต้องอาจถูกนับว่าไม่ผ่าน | assert หลัก = ไม่ใช่ 2xx + `submit-error` + COUNT/DB ไม่เพิ่ม · รหัส 422 เป็น assert รอง (ต่างแล้วบันทึก Low) |
| 5 | ความเสี่ยง | นิยาม "ถูกปฏิเสธ" ของหน้าเว็บ = `/login` หรือ HTTP 403 · จากการอ่านโค้ด หน้า `/results` ของ `admin1` อาจ render ข้อความ "403" ด้วยรหัส HTTP 200 (ยังไม่ได้รันยืนยัน) | TC-G12-3 อาจล้มเพราะรหัสสถานะ ไม่ใช่เพราะข้อมูลรั่ว | ยึดข้อกำหนดโจทย์ (README ส่วน 4) เป็น oracle · ถ้าล้มแต่ไม่มี `result-row` ให้จัดเป็นเว็บผิดระดับ Medium (ไม่ใช่ Critical เพราะไม่รั่ว) |
| 6 | ข้อสมมติ | สิทธิ์ของ `reviewer1` ต่อ `/telemetry` และ `/submit` โจทย์ไม่ได้ระบุตรง ๆ · แผนนี้ไม่ assert `reviewer1` → `/telemetry` และตั้ง TC-G12-9 (`/submit`) เป็น Should | การตีความต่างกันอาจทำให้ล้มโดยไม่ใช่บั๊กชัดเจน | ถ้า TC-G12-9 ล้มให้จัดเป็นความไม่ตรง REQUIREMENTS FR-02/BR-G12 และส่งให้ผู้เขียน REQUIREMENTS ตัดสิน |
| 7 | ความเสี่ยง | G6 ต้องหยุด Dispatcher ก่อนสร้าง P · ถ้ามีรายการ `PROCESSING` ค้างจากข้อก่อนหน้า P จะคลาด | `telemetry-pending` และ 429 คลาด 1–4 | FILL ทำ RESET → PAUSE ทันที แล้วตรวจ `telemetry-pending` = P ก่อนขั้นทดสอบ (ไม่เท่า → BLOCKED) |
| 8 | ความเสี่ยง | `data-state="down"` ของ TC-FO-1 ขึ้นกับนิยาม 30 วินาทีของโจทย์ | ผลไม่คงที่ (flaky) | รอได้ถึง 35 วินาที · ตัดสิน 20/20 ไม่ใช่ `ERROR` เป็นเงื่อนไขหลัก (V16) · `down` เป็นเงื่อนไขรอง · teardown เปิด `mock-ai-1` คืนเสมอ |
| 9 | ข้อจำกัด | FR-10 เส้นทาง "JSON แปลงไม่ได้ → `answer = null`" และ G5 เส้นทาง "เกิน 60 วินาที" ทดสอบตรงไม่ได้ในโหมดจำลอง | บั๊กในสองเส้นทางนี้จะไม่ถูกจับ | ครอบเส้นทางล้มเหลวด้วย `poison`/`fail2` (HTTP 500) · บันทึกเป็นช่องว่างของการทดสอบใน TEST-REPORT |
| 10 | ความเสี่ยง | TC-RPT-5/6 (167 · 169 รายการ) และ TC-RES-2 (300 รายการ) ใช้เวลานาน | เกินเกณฑ์ 60 นาที | ส่งเป็นชุด ≤ 30 ไม่รอระหว่างชุดเมื่อรวมไม่เกิน 200 · marker `slow` ให้รันแยกได้ |
| 11 | ความเสี่ยง | GIF 141 ไฟล์อาจเกินงบ 75 MB | หักคะแนนรูปแบบไฟล์ | เฉลี่ย ≤ 0.53 MB · ตัดคลิปเหลือช่วงที่ assert · ลดจานสี · ตรวจขนาดรวมก่อนส่ง |
| 12 | ข้อสมมติ | ผลของ mock มาจากชื่อไฟล์เท่านั้น (ไม่อ่านพิกเซล) · `fail2` นับครั้งต่อรายการ | ถ้า mock ไม่ทำตาม ผล G5 ผิดจากเหตุ mock ไม่ใช่เว็บ | ใช้ TC-G5-5 (ตาราง `attempts` + ล็อก NGINX) แยกว่าเว็บส่งกี่ครั้งและ mock ตอบอะไร ก่อนสรุปสาเหตุ |
| 13 | ข้อสมมติ | TC-RPT-12 แก้ `submitted_at`/`submitted_date` ในฐานข้อมูลโดยตรง จึงทดสอบเฉพาะฝั่งรายงาน | บั๊กฝั่งบันทึกวันที่ไม่ถูกจับโดยข้อนี้ | ฝั่งบันทึกครอบด้วย TC-RPT-13 (ข้อ 1) |
| 14 | ความเสี่ยง (D5) | ระหว่างเตรียมแผน ผู้เขียนเปิด `scripts/smoke_test.py` (อยู่ในรายการไฟล์ที่อ่านได้) แล้วเห็นคอมเมนต์ที่บอกว่าบั๊กของ `BUG_MODE` กระทบ TC ใด โดยไม่ตั้งใจ · ไม่ได้อ่าน `BUGS-SECRET.md` และไม่ได้อ่านส่วนของ `rules.ts` ที่อ่าน `BUG_MODE` | ความเป็น "ไม่ดูเฉลย" ของ D5 ลดลงสำหรับผู้เขียนแผน | แผนนี้ไม่ได้เพิ่ม/ลด TC เพราะข้อมูลนั้น (TC ของ R1–R4/G3–G6 ทุกข้อมาจากโจทย์ §9 และ TEST-DATA ซึ่งมีมาก่อน) · ให้ D5 รันและสรุปโดย agent ที่ไม่ได้เปิดไฟล์นั้น · เปิดเผยใน BUG-HUNT.md |
| 15 | ข้อสมมติ | ชุดทดสอบใช้ฐานข้อมูลเดียวกับ stack ที่รัน และ RESET ล้างทุกรายการ | ข้อมูลอื่นในฐานหาย | รันกับ stack ทดสอบเท่านั้น |
| 16 | ข้อจำกัด | TC-QUAL-2 · TC-SRV-1 (ข) ต้องใช้ไฟล์จากระยะ M/C ที่อาจยังไม่มีในเครื่องทดสอบ · TC-TAPI-2 ต้องรีสตาร์ต `web` ด้วยค่า env ชั่วคราว | อาจ `BLOCKED` | นับใน Exit Criteria ข้อ 7 และ 9 · ตรวจซ้ำเมื่อได้ไฟล์ · TC-TAPI-2 รันท้ายรอบแล้วคืนค่าเสมอ |

---

## 6. ประวัติการแก้ตาม PLAN-REVIEW

ที่มา: `test/PLAN-REVIEW.md` (ผู้ตรวจ Codex บัญชี cyolo1) · ข้อค้นพบ 2 ข้อ (สูง 0 · กลาง 1 · ต่ำ 1) · รหัส F-n เรียงตามแถวในตารางของ PLAN-REVIEW

| F-n | ระดับ | TC/ส่วน | ข้อค้นพบโดยย่อ | แก้อย่างไร | สถานะ |
|---|---|---|---|---|---|
| F-1 | กลาง | TC-OUT-1 | SQL อ้าง `enqueue_no` แต่ FR-06 และ DESIGN ใช้ `enqueue_order` | ตรวจ `app/web/db/schema.sql` ที่ติดตั้งจริงแล้วพบว่าบรรทัด 26 คือ `enqueue_no` (ไม่มี `enqueue_order`) จึง**ไม่เปลี่ยนชื่อตามข้อเสนอ** (เหตุผลดูหัวข้อ 7) แต่แก้ต้นเหตุที่ผู้ตรวจห่วงคือ SQL จะล้มถ้า schema ไม่ตรงชื่อที่เขียนไว้: (1) TC-OUT-1 เพิ่มขั้นอ่านชื่อคอลัมน์จาก `information_schema` เป็น `ENQ_COL` แล้วใช้ใน SELECT/ORDER BY · ไม่พบชื่อใดเลย → `BLOCKED` ไม่ใช่ FAIL ของเว็บ (2) ผลคาดหวังเขียนว่า `<ENQ_COL>` คือ `enqueue_order` ของ FR-06 และต้องไม่ซ้ำและเพิ่มขึ้นเคร่งครัด · เพิ่มการตรวจ DB `seq` IS NULL (3) เพิ่ม 2 แถวในหัวข้อ 1.7 (`enqueue_order` ↔ `enqueue_no` · `dispatch_seq` ↔ `seq`) (4) ขั้นมาตรฐาน DB(SQL) ในหัวข้อ 1.4 ระบุให้ยึด `schema.sql` (5) ความเสี่ยงข้อ 3 เพิ่มเรื่องชื่อคอลัมน์ | แก้ (แบบต่างจากข้อเสนอ) |
| F-2 | ต่ำ | Traceability 3.1 FR-21 | อ้าง `TC-MOCK-1…4` แต่ผู้ตรวจพบในตารางแค่ TC-MOCK-1…3 | TC-MOCK-4 (mock หน่วง `MOCK_DELAY_MS`) มีอยู่จริงในตารางหัวข้อ 2.4 จึงไม่ลบหรือเพิ่ม TC · แก้เพียงข้อความในแถว FR-21 ให้ระบุหัวข้อที่อยู่ของแต่ละรหัส (`TC-MOCK-1…3` หัวข้อ 2.1 · `TC-MOCK-4` หัวข้อ 2.4) เพื่อกันการอ่านพลาดซ้ำ · จำนวนในแถว (7) คงเดิม | แก้ความชัดเจน (ข้อเสนอเดิมไม่ทำ ดูหัวข้อ 7) |

การแก้เพิ่มเติมที่พบระหว่างไล่ schema (ไม่อยู่ใน PLAN-REVIEW): TC-HIS-1 เดิมเขียน `WHERE item_id = <_g1>` ซึ่งเป็นตัวแทนค่า uuid ที่ต้องแทนเอง และ `item_id` ไม่ระบุตาราง · แก้เป็น `WHERE o.item_id = (SELECT id FROM items WHERE filename = 'kA_f79_d100_g1.jpg')` (คอลัมน์ทุกตัวที่ SQL ในแผนอ้าง ได้แก่ `overrides.{id,item_id,from_status,to_status,reason,user_id,created_at}` · `attempts.{item_id,attempt_no,http_status,ok,request_id}` · `items.{filename,status,attempts,seq,submitted_at,submitted_date}` · `users.{id,username}` · ตาราง `batches` · `item_blobs` ตรงกับ `schema.sql` ทั้งหมด)

ผลต่อจำนวน: ไม่เพิ่มหรือลด TC · ยังคง 141 ข้อ (Must 103 · Should 35 · Could 3 · UI 107 · API 34) · Exit Criteria ไม่เปลี่ยน

## 7. ข้อที่ไม่แก้

| F-n | ข้อเสนอที่ไม่ทำ | เหตุผล |
|---|---|---|
| F-1 | เปลี่ยน `enqueue_no` เป็น `enqueue_order` ทั้งใน SELECT · ORDER BY · ผลคาดหวัง | schema ที่ติดตั้งจริง (`app/web/db/schema.sql:26`) ใช้ `enqueue_no` และไม่มี `enqueue_order` · ถ้าเปลี่ยนตามข้อเสนอ SQL จะล้มกับเว็บจริง · แผนยึดโค้ดจริงเรื่องชื่อ (หัวข้อ 1.7) และบันทึกความไม่ตรงของเอกสารเป็น Low แทน |
| F-2 | แก้ช่วงเป็น `TC-MOCK-1…3` หรือเพิ่ม TC-MOCK-4 ใหม่ | TC-MOCK-4 มีอยู่แล้วในหัวข้อ 2.4 · การตัดออกจะทำให้ Traceability ของ FR-21 ขาดข้อ `MOCK_DELAY_MS` · การเพิ่มใหม่จะซ้ำรหัส |

