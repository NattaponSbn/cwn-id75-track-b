แบบทดสอบจบการศึกษา Teaching CWN

ชื่อ-นามสกุล: ณัฐพล สมบัตินันท์
รหัสพนักงาน: 33839
เลขผู้สอบ: 75
repository นี้: แทร็ก B ข้อ 4 ShopSnap

แทร็ก A: ข้อ 10 CoolerCheck
github.com/NattaponSbn/cwn-id75-track-a

แทร็ก B: ข้อ 4 ShopSnap
github.com/NattaponSbn/cwn-id75-track-b

---

# ShopSnap — แทร็ก B (ข้อ 4)

ระบบรับภาพเป็นชุด → AI (Qwen3-VL-2B-Instruct + LoRA) → จัดสถานะตามกติกา → ผู้ตรวจแก้ผล → รายงานรายวัน · ทำตามโจทย์กลางและไฟล์โจทย์ข้อ 4

## เปิดโหมดจำลอง (ไม่ต้องใช้ GPU) 3 คำสั่ง
```bash
cd hw/app
cp .env.example .env
docker compose up -d --build        # เว็บที่ http://127.0.0.1:3430 · health: /api/health
```
ทดสอบ: `python3 scripts/smoke_test.py --base http://127.0.0.1:3430` · โหมดบั๊กตั้งใจ: `BUG_MODE=1 docker compose up -d --force-recreate web` แล้ว `smoke_test.py --expect-bugmode`

## เอกสารใน `hw/`
| ไฟล์ | เนื้อหา |
|---|---|
| [`hw/docs/`](hw/docs) | User Story (26 เรื่อง) · Requirement · Design · Test Data · Bugs |
| [`hw/plan/`](hw/plan) | blocks.json · PLAN.md · DAG · Gantt |
| [`hw/agent-team/`](hw/agent-team) | บันทึกการรันทีม agent (board · state · ledger) |
| [`hw/app/`](hw/app) | โค้ดระบบ (web · nginx · mock-ai · dashboard · ai/) และ [`TEST.md`](hw/app/TEST.md) |
| [`hw/PROMPTS.md`](hw/PROMPTS.md) | พรอมต์ที่ใช้จริง |
| [`hw/DELIVERY.md`](hw/DELIVERY.md) | รายงานส่งมอบ |
