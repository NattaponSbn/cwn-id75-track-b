# DELIVERY.md — แทร็ก B · ข้อ 4 ShopSnap  (ฉบับร่าง)

> สถานะ: **ร่าง ยังไม่ส่งมอบ** ส่วนที่ต้องใช้ GPU จริงยังไม่ได้ทำ ตัวเลขที่ยังไม่มีเขียนว่า "รอ" ไม่ประมาณ

## 1. สรุปผู้บริหาร
ระบบ ShopSnap (เว็บ Next.js + PostgreSQL Outbox + Dispatcher + NGINX + AI) ทำงานครบในโหมดจำลอง: ผ่านชุดตรวจของตัวเองทุกข้อ รวมโหมดบั๊กที่ตั้งใจ (ผิดเฉพาะ R1 · R4 · G6) ส่วน AI จริง (เทรน · serving บน GPU 2 ใบ · วัด SLO · failover) **ยังไม่ได้รันบนเครื่องเช่า**

## 2. ผลที่มีหลักฐานแล้ว (โหมดจำลอง)
- vitest 54/54 · pytest ai 30/30 · mock-ai 27/27 · smoke_test 198 PASS / 0 FAIL · parity 23/23
- รายละเอียดคำสั่งและผลจริง: [`hw/app/TEST.md`](app/TEST.md)
- ข้อบกพร่องที่พบจากการรันจริงและแก้แล้วอยู่ใน `TEST.md`

## 3. ตาราง User Story → Requirement → Test Case → ผล
ความสัมพันธ์ User Story → Requirement อยู่ใน [`docs/REQUIREMENTS.md`](docs/REQUIREMENTS.md) · Test Case ครอบโดย `app/scripts/smoke_test.py` (V1–V17) · ตารางผลรายเรื่อง: **รอ** (จะเติมหลังทำชุด test charter D1–D5)

## 4. ผล Serving และคุณภาพ (ต้องใช้ GPU)
| หัวข้อ | เกณฑ์ | ผล |
|---|---|---|
| คุณภาพบนชุดวัดผลลับ | acc_mean ≥ 62.0 และ ≥ baseline + 3.0 | รอ |
| SLO | p95 ttft ≤ 2000 ms · p5 speed ≥ 15.0 tps · error < 1% | รอ |
| ความจุ c1 / c2 / c3 | — | รอ |
| Failover 90 วินาที | error ตามช่วง [0,30) [30,40) [40,90) | รอ |

## 5. สิ่งที่ยังไม่ผ่านหรือยังไม่ได้ทำ
- การเทรนและวัดผลบน GPU จริง · ประกอบ `results/` (train · quality · serving) · หลักฐาน `evidence-live`
- รอบตรวจไขว้ด้วย Codex ของบล็อกรวมระบบ (B12) · ชุด Playwright ของผู้สอนยังไม่ได้ลองกับระบบนี้
- ไฟล์ release: adapter.tar.gz

## 6. ข้อสรุปตาม Exit Criteria
**ยังสรุปไม่ได้** จนกว่าจะมีผลจากเครื่อง GPU (หัวข้อ 4) · ฉบับนี้จะถูกแก้เป็นฉบับสุดท้ายหลังจบการเช่าเครื่อง
