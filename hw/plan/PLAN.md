# PLAN · shopsnap

**โจทย์:** สร้างระบบ ShopSnap (โจทย์ 4 · แทร็ก B · เลขผู้สอบ 75 · ป้ายเครื่อง hw-75b-7fhuqx · nonce 7fhuqxvpywzk · SEED 3656741202) ครบทั้งเว็บ Next.js + PostgreSQL Outbox + Dispatcher ในโปรเซส web + โหมดจำลอง (docker compose 5 service web/db/nginx/mock-ai-0/mock-ai-1 พอร์ต 3430 · NGINX least_conn + failover + log_format hw) ที่ผ่านชุดตรวจ V1–V17 และ BUG_MODE=1 ผิด 3 กติกา (R1 R4 G6) และชุด AI แทร็ก B: LoRA บน Qwen/Qwen3-VL-2B-Instruct (แถว 1,000–8,999 เทรน · 9,000–9,999 validation · labels.json + prompt.md ชุดเดียวใช้ทั้ง baseline/trained/serving · เทรน ≤60 นาที · logger ทุก step · adapter.tar.gz) · Serving vLLM 2 GPU (8001/8002 · --enable-lora · baseline = โมเดลฐานไม่ใส่ adapter) หลัง NGINX c1/c2/c3 · conf_pct คิดจาก logprobs ของ token หมวดหมู่ (โมเดลไม่พิมพ์ความมั่นใจ) · max_tokens 160 · eval_hidden 200 ภาพ · loadgen แบบ streaming (ttft_ms · speed_tps · completion_tokens · SLO p95 ttft ≤2000 ms · p5 speed ≥15 tps) · failover · summarize ตามนิยาม hw_checker (K7–K11) และ Live Training Dashboard + timelapse 20 วินาที (K15) · โค้ดทั้งหมดอยู่ใน app/ (= hw/app) · เอกสารอ้างอิงอยู่ที่ /workspace/plans/shopsnap/ref/ (docs · spec · lab2 · lab3 · lab7 · example_b)

วางแผนเมื่อ 20/12/2026 22:19 · MAX_AGENTS 6 · บัญชี cyolo1, yolo3, yolo4 · ตัวปรับเวลา k (ยังไม่มี calib.json → k=1)

> แผนนี้ยังไม่ได้รันจริง — KC-QUEST เลือกบัญชีจากโควตา แล้วจำลองเวลาตาม dependency

## 1) โควตาของแต่ละบัญชี

| บัญชี | แพลน | ใช้ไป 5 ชม. | ใช้ไปสัปดาห์ | headroom | รีเซ็ต/หมดอายุ (ชม.) | U | slot | ที่มา |
|---|---|---|---|---|---|---|---|---|
| cyolo1 | default | 20% | 0% | **80%** | 168.0 | 0.125 | 3 | สมมติ (--accounts) |
| yolo3 | default | 20% | 0% | **80%** | 168.0 | 0.125 | 3 | สมมติ (--accounts) |
| yolo4 | default | 20% | 0% | **80%** | 168.0 | 0.125 | 3 | สมมติ (--accounts) |

- ⚠ ทุกบัญชีเป็นค่าสมมติ (--accounts มี % ครบ) → ไม่ได้เรียก team.py check/quota

## 2) DAG + สกิล + บัญชี

![DAG](dag.png)

**สายวิกฤต:** B08 → B10 → B12 · ยาว 7.5M tok

## 3) ตารางแจกงาน (เหตุผล KC-QUEST ทุกบล็อก)

| บล็อก | สกิล | ชื่อ | ขนาด · c | รอ | rank | บัญชี (บทบาท) | เริ่ม–จบ (นาที) | เหตุผล KC-QUEST |
|---|---|---|---|---|---|---|---|---|
| **B08** | 🧠 yolo | AI เทรน: เตรียมข้อมูลแถว 1,000–8,999 / 9,000–9,999 · labels.json + prompt.md · LoRA Qwen3-VL-2B ≤60 นาที · logger ทุก step · วัด validation | L · 3 | – | 7.5 | yolo3 (ทำ) | 0.0–25.0 | ทำ: yolo3 31.0 (U=0.125 F=0.01 S=0.722 S=1.0 L=0.0) · 3.00M ≈ 5ชม. 7.8% / สัปดาห์ 0.98% · อันดับ 2 yolo4 31.0 |
| B01 | ⚙️ cyolo | โครง docker-compose 5 service · .env.example · Next.js scaffold พอร์ต 3430 | S · 0.6 | – | 6.6 | cyolo1 (ทำ) | 0.0–7.5 | ทำ: cyolo1 26.0 (U=0.125 F=0.002 S=0.784 S=0.616 L=0.0) · 0.60M ≈ 5ชม. 1.56% / สัปดาห์ 0.2% |
| B09 | ⚙️ cyolo | GPU Serving: vLLM 2 replica (8001/8002 · --enable-lora · baseline = ชื่อโมเดลฐาน) · nginx c1/c2/c3 · cluster.sh | M · 1.5 | – | 6 | cyolo1 (ทำ) | 0.0–18.8 | ทำ: cyolo1 21.3 (U=0.125 F=0.005 S=0.745 S=0.56 L=0.333) · 1.50M ≈ 5ชม. 3.9% / สัปดาห์ 0.49% |
| B02 | 🖼️ image | โลโก้ ShopSnap (PNG) | S · 0.6 | – | 5.1 | cyolo1 (ทำ) | 0.0–7.5 | ทำ: cyolo1 16.5 (U=0.125 F=0.002 S=0.73 S=0.476 L=0.667) · 0.60M ≈ 5ชม. 1.56% / สัปดาห์ 0.2% |
| B03 | ⚙️ cyolo | PostgreSQL schema (Outbox) · migrate/seed · session auth + RBAC (G12) | M · 1.5 | B01 | 6 | cyolo1 (ทำ) | 7.5–26.2 | ทำ: cyolo1 20.5 (U=0.125 F=0.005 S=0.691 S=0.56 L=0.333) · 1.50M ≈ 5ชม. 3.9% / สัปดาห์ 0.49% |
| B05 | ⚙️ cyolo | mock-ai-0/1 (OpenAI chat API · ชื่อไฟล์ kA_f90_d100 · logprobs · poison/fail2) + NGINX โหมดจำลอง least_conn/failover/log hw | M · 1.5 | B01 | 3 | cyolo1 (ทำ) | 7.5–26.2 | ทำ: cyolo1 12.4 (U=0.125 F=0.005 S=0.652 S=0.28 L=0.667) · 1.50M ≈ 5ชม. 3.9% / สัปดาห์ 0.49% |
| B04 | 🔍 review | rules.ts: R1–R4 · G7 · G1–G3 · G6 · G8–G10 + อ่านขนาดภาพจริง (JPEG/PNG) + BUG_MODE=1 (3 บั๊ก) + unit tests | M · 1.5 | B01 | 6 | yolo4 (ทำ), cyolo1 (ตรวจ) | 18.8–36.9 | ทำ: yolo4 28.5 (U=0.125 F=0.005 S=0.761 S=0.8 L=0.0) · 1.50M ≈ 5ชม. 3.9% / สัปดาห์ 0.49% · อันดับ 2 yolo3 24.0 <br> ตรวจ: cyolo1 16.4 (U=0.125 F=0.001 S=0.64 S=0.56 L=0.667) · 0.45M ≈ 5ชม. 1.17% / สัปดาห์ 0.15% |
| **B10** | 🔍 review | Benchmark: eval_hidden (ORDER · พร้อมกัน 4 · 200 ภาพ) · loadgen streaming c1/c2/c3 · failover 90 วินาที · summarize ตามนิยาม hw_checker | L · 3 | B08, B09 | 4.5 | yolo3 (ทำ), cyolo1 (ตรวจ) | 26.2–62.5 | ทำ: yolo3 23.9 (U=0.125 F=0.01 S=0.644 S=0.6 L=0.0) · 3.00M ≈ 5ชม. 7.8% / สัปดาห์ 0.98% · อันดับ 2 yolo4 21.1 <br> ตรวจ: cyolo1 13.4 (U=0.125 F=0.003 S=0.578 S=0.42 L=0.667) · 0.90M ≈ 5ชม. 2.34% / สัปดาห์ 0.29% |
| B11 | ⚙️ cyolo | Live Training Dashboard 1280×720 4 ช่อง + จับภาพทุก 20 วินาที (timelapse) + ส่งขึ้นเครื่องเช่า | M · 1.5 | B08 | 3 | cyolo1 (ทำ) | 26.2–45.0 | ทำ: cyolo1 15.0 (U=0.125 F=0.005 S=0.601 S=0.28 L=0.333) · 1.50M ≈ 5ชม. 3.9% / สัปดาห์ 0.49% |
| B06 | 🧠 yolo | POST /api/batches (G1 G2 G3 G6 atomic + 429) · Dispatcher Outbox (G4 4:1 · G5 ลองซ้ำ 3 · conf_pct จาก logprobs) · Test API | L · 3 | B03, B04 | 4.5 | yolo4 (ทำ) | 36.9–61.9 | ทำ: yolo4 24.4 (U=0.125 F=0.01 S=0.683 S=0.6 L=0.0) · 3.00M ≈ 5ชม. 7.8% / สัปดาห์ 0.98% · อันดับ 2 yolo3 19.4 |
| B07 | 🧠 yolo | หน้าเว็บทั้งหมด + data-testid · results/override (G8) · report/CSV (G9–G11) · telemetry · build-stamp · RBAC (G12) | L · 3 | B02, B03, B04 | 4.5 | yolo4 (ทำ) | 36.9–61.9 | ทำ: yolo4 19.9 (U=0.125 F=0.01 S=0.605 S=0.6 L=0.333) · 3.00M ≈ 5ชม. 7.8% / สัปดาห์ 0.98% · อันดับ 2 yolo3 19.4 |
| **B12** | 🔍 review | รวมระบบ + Smoke test V1–V17 โหมดจำลอง + ตรวจไขว้ (Codex) ก่อนส่ง | M · 1.5 | B05, B06, B07, B10, B11 | 1.5 | yolo3 (ทำ), cyolo1 (ตรวจ) | 62.5–80.6 | ทำ: yolo3 17.2 (U=0.125 F=0.005 S=0.605 S=0.2 L=0.0) · 1.50M ≈ 5ชม. 3.9% / สัปดาห์ 0.49% · อันดับ 2 yolo4 16.6 <br> ตรวจ: cyolo1 15.6 (U=0.125 F=0.002 S=0.566 S=0.14 L=0.0) · 0.45M ≈ 5ชม. 1.17% / สัปดาห์ 0.15% |

## 4) Gantt แผน

![Gantt](gantt-plan.png)

## 5) รอบแจกงาน

| นาทีที่ | บล็อกที่เริ่ม |
|---|---|
| 0 | B01→cyolo1, B09→cyolo1, B02→cyolo1, B08→yolo3 |
| 7.5 | B03→cyolo1, B05→cyolo1 |
| 18.8 | B04→yolo4+cyolo1 |
| 26.2 | B11→cyolo1, B10→yolo3+cyolo1 |
| 36.9 | B06→yolo4, B07→yolo4 |
| 62.5 | B12→yolo3+cyolo1 |

## 6) สรุป

- บล็อก 12 · แจกได้ 12 · agent พร้อมกันสูงสุด 5/6
- เวลาประมาณ 80.6 นาที (แท่ง Gantt) · ไฟล์ผลของทีม: `/workspace/plans/shopsnap/app/`

ต่อไป: `dagplan.py export shopsnap` → `dagplan.py run shopsnap` → `dagplan.py report shopsnap`

## 7) บล็อกที่เสี่ยงที่สุด

**B08 (AI เทรน LoRA บน Qwen3-VL-2B)** เสี่ยงที่สุด เพราะ (1) อยู่บนสายวิกฤต B08 → B10 → B12 (2) ต้องเทรนให้ไม่เกิน 60 นาที พร้อม step logger และได้ `adapter.tar.gz` ที่ vLLM โหลดผ่าน `--enable-lora` ได้ ซึ่งเครื่องเรามี GPU ไม่ได้ทดสอบจริงก่อนเช่า (`--smoke` ของ B08 ก็ต้องใช้ GPU) (3) ผลตัดสินเป้า `acc_mean` ≥ 62.0 และ +3.0 จาก Baseline ซึ่งปรับแก้ไม่ได้ถ้าเช่าเครื่องแล้ว
ตัวรองคือ **B10** (loadgen แบบ streaming วัด `ttft_ms`/`speed_tps` และ `conf_pct` จาก logprobs ซึ่งต้องตรงกับ schema ที่ผู้ตรวจคำนวณซ้ำ) และ **B06** (Dispatcher G3–G6)

## 8) What-if: บัญชี Claude หนึ่งบัญชีโควตาหมด

จำลองด้วย `--accounts yolo3:80,cyolo1:80` (ตัดบัญชี yolo4 ออก) ผล: ยังแจกครบ 12 บล็อก ≈ 80.0 นาที (เทียบ 80.6 นาที) สายวิกฤตเดิม
ข้อจำกัด: ตัวจำลองไม่นับการแย่งใช้บัญชีเดียวกันพร้อมกัน บล็อก yolo หลายตัวตกที่ yolo3 ซ้อนช่วงเวลากัน จริงน่าจะช้ากว่า 80 นาที แนวทาง: ล็อกอินบัญชีสำรอง (yolo5) ก่อนเริ่ม หรือให้ B06/B07 รอ yolo3 ว่าง
แผนนี้เป็นค่าสมมติ (ยังไม่มีบัญชีล็อกอิน) ต้องอ่านโควตาจริงด้วย `team.py check` ก่อนรันจริง
