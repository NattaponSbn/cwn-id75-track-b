# TEST.md — ShopSnap (แทร็ก B) ผลทดสอบโหมดจำลอง

วันที่รัน: 2026-12-21 · macOS + OrbStack (Docker Compose v5.5) · project `ss-smoke` · tag `hw-75b-7fhuqx`

## ผลจริง
| ขั้น | คำสั่ง | ผล |
|---|---|---|
| V1 | `cp .env.example .env && docker compose up -d --build` | `GET /api/health` → 200 ภายในไม่กี่วินาทีหลัง build |
| V1–V16 | `python3 scripts/smoke_test.py --base http://127.0.0.1:3430` | **ALL PASSED** · 198 PASS · 0 FAIL (รวมเคสค่าขอบ TC-R1-1..6 · TC-R2-1..6 · TC-R3 · TC-R4 · TC-PRI · TC-MOCK) |
| V17 | `BUG_MODE=1 docker compose up -d --force-recreate web` + `--expect-bugmode` | ล้มเฉพาะ **R1 (conf 80) · R4 (S=50) · G6 (P+n=200)** → PASS |
| คืนสภาพ | `docker compose up -d --force-recreate web` + smoke_test.py | ALL PASSED |
| Parity | `python3 scripts/check_parity.py` | 23/23 จุด `rules.ts` = `hw.py` |
| Web unit | `cd web && npx vitest run` | 54/54 |
| Python unit | `pytest ai mock-ai` | ai 30/30 · mock-ai 27/27 |
| Train smoke (CPU, โมเดลจิ๋ว) | `python3 ai/train/train_lora.py --smoke --results /tmp/sm1` | สร้าง train-log.csv · val-log.csv · train-config.json · model-card.json · curves.png · adapter.tar.gz ครบ |

ตัวอย่างบรรทัด `logs/nginx_access.log` (2 upstream · ลงท้ายป้ายเครื่อง):
```
70a88d89108cc2434354fd9fcbb54f88|1797822881.217|192.168.165.4:8201|0.205|0.205|200|POST|/v1/chat/completions|hw-75b-7fhuqx
8518742d8f4d6caa068f401b872badeb|1797822881.221|192.168.165.3:8101|0.203|0.203|200|POST|/v1/chat/completions|hw-75b-7fhuqx
```

## ข้อบกพร่องที่พบจากการรันจริงและแก้แล้ว
1. `next build` ล้ม: `app/api/submit/route.ts` export ฟังก์ชันที่ไม่ใช่ HTTP handler → เอา export ออก
2. เทสต์ที่คัดลอกจากแทร็ก A ยังใช้เกณฑ์สีแดง 60.0 และ G6 แบบเดิม → แก้เป็น 75.0 และ G6 บั๊ก (`<200`)

## ข้อจำกัดที่ยังเหลือ
- ตรวจด้วย `smoke_test.py` ที่เขียนเอง ไม่ใช่ชุด Playwright ของผู้สอน
- **ยังไม่เคยรันกับ GPU และน้ำหนักจริง**: LoRA บน Qwen3-VL-2B · vLLM + logprobs · loadgen แบบ stream · failover ทดสอบด้วย stub/fake server เท่านั้น
- ยังไม่ได้ clone ใหม่จาก GitHub แล้วรัน · ยังไม่มีรอบตรวจไขว้โดย Codex
- hidden_eval (200 ภาพ) ยังไม่ได้รับ (แจกวัน T0) จึงยังไม่มีผล acc_mean จริง
