# วิธีรันชุดทดสอบ (test/e2e) · แทร็ก B

ต้องมี Python 3.11+, `pytest`, `playwright` (`playwright install chromium`), `pillow`

```bash
# 1) เปิดเว็บ (โหมดจำลอง) แล้วรอ /api/health = 200
cd hw/app && cp .env.example .env && docker compose -p ss-smoke up -d --build
curl -s localhost:3430/api/health

# 2) รันชุดทดสอบ (ผลและ GIF เขียนที่ EVIDENCE_DIR) · ชื่อ env ของแทร็ก B คือ SS_*
cd ../test/e2e
export BASE_URL=http://localhost:3430 EVIDENCE_DIR=$PWD/../../evidence/gif \
  SS_COMPOSE_FILE=$PWD/../../app/docker-compose.yml SS_COMPOSE="docker compose -p ss-smoke" \
  SS_NGINX_LOG=$PWD/../../app/logs/nginx_access.log SS_APP_DIR=$PWD/../../app
python -m pytest -q -k "not bug" --tb=line         # ~8 นาที

# 3) TC-TAPI-2 ต้องรีสตาร์ต web ท้ายรอบ รันแยก
SS_RUN_TAPI2=1 python -m pytest -q -k tapi_2 test_access.py

# 4) D5: BUG_MODE=1 ต้องรัน 4 ไฟล์ใน session เดียว (test_rules.py ท้ายสุด)
BUG_MODE=1 docker compose -p ss-smoke up -d web
BUG_MODE=1 python -m pytest -q test_access.py test_queue.py test_report.py test_rules.py
cp $EVIDENCE_DIR/bug-summary.json ../evidence/bughunt/      # TC-BUG-2 ต้องอ่านไฟล์นี้
docker compose -p ss-smoke up -d web                         # คืนโหมดปกติ แล้วรัน 4 ไฟล์อีกครั้งด้วย BUG_MODE=0

# 5) TC-RPT-13/14 ต้องรันช่วง 00:10–06:50 น. (เวลาไทย)
python -m pytest -q -k "rpt_13 or rpt_14"
# 6) TC-QUAL-2 / TC-SRV-1(ข) ต้องมีผลเทรน/ผล loadgen: ตั้ง SS_TRAIN_DIR / SS_SERVING_RAW
python -m pytest -q -k "qual or srv_1"
```

`explore_probe.py` (ใน `test/`) คือสคริปต์สำรวจของ D1: `BASE_URL=http://localhost:3430 python explore_probe.py` (ทำ reset ฐานข้อมูลของเว็บที่ชี้ไป จึงห้ามรันกับเว็บที่มีข้อมูลสำคัญ)
