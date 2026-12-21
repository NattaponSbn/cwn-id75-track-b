เขียน `test/CHARTERS.md` เสร็จแล้ว (`/workspace/plans/shopsnap/work/test/CHARTERS.md`) มี 7 Charter คือ CH-1 ถึง CH-7 ยังไม่ได้รันอะไรเลย

**ทำอะไร:** ใช้โครงเดียวกับ `refA/CHARTERS.md` แต่เขียนเนื้อหาของ B ใหม่ทั้งหมด ทุกใบมี Mission, พื้นที่/บทบาท, timebox 20–30 นาที, ความเสี่ยง, ผลที่คาดไว้ และ "สิ่งที่ผลควรเป็น" เป็นข้อ ๆ มีตารางครอบคลุมและแม่แบบสำหรับ EXPLORATION.md ท้ายไฟล์

| รหัส | หัวข้อ |
|---|---|
| CH-1 | ส่งชุดรูป: G1/G2/G3, atomic, magic bytes |
| CH-2 | R1–R4, G7, mock filename |
| CH-3 | G4 (ลำดับ 4:1) และ G6 (429, `Retry-After`) |
| CH-4 | retry G5, poison, หยุด/เปิด Dispatcher, API ทดสอบ |
| CH-5 | แก้ผล G8, ประวัติ, สิทธิ์ G12 |
| CH-6 | รายงาน, CSV, เส้นแดง 75.0 |
| CH-7 | `/telemetry`, LB, Failover, health, build-stamp |

**ตรวจอะไรจริง (อ่านเอกสารและโค้ดเท่านั้น):**
- อ่าน REQUIREMENTS, TEST-DATA, refA/CHARTERS.md และโค้ดจริง `submit/route.ts`, `override/route.ts`, `lib/rules.ts` (บางส่วน), หัวของ route results, report, csv, telemetry ไม่ได้อ่าน BUGS-SECRET
- endpoint ยึดโค้ดจริง ไม่ยึด TEST-DATA:
  - ส่งงาน: `POST /api/submit` (ฟิลด์ `files` และ `urgent`) ไม่ใช่ `/api/batches`
  - แก้ผล: `POST /api/override`
  - รายการ: `GET /api/results`
  - รายงาน: `/api/report` และ `/api/report/csv`
- สถานะ HTTP ที่ระบุในใบ (422 พร้อม code G1/G2/G3, 429, 409 กับรายการ ERROR) มาจากโค้ดที่อ่าน
- ค่าที่ไม่ใช้ค่า A:
  - เส้นแดง 75.0 ใน CH-6 เช่น 3 OK + 1 WARN + 1 ALERT = 60.0 ต้อง **แดง**
  - R4 ใช้ด้านสั้นของภาพ ตรวจ 49×80 และ 80×49
  - ชื่อไฟล์ `k*_f*_d*`
- คำนวณใหม่แล้ว เช่น 125/167 = 74.9, 1/16 = 6.3, `Retry-After` ที่ 208/209/230 = 60/120/240 ตรงกับ TEST-DATA

**ยังไม่ได้ตรวจ:**
- ยังไม่ได้รันเว็บที่ localhost:3430 ผลทั้งหมดเป็นผลที่คาดไว้ ไม่ใช่ผลรัน
- ค่า R1 (ปัดค่า conf ที่ 80 พอดี) และเงื่อนไขตัวหาร 0 ยังไม่ได้เทียบกับโค้ดส่วนที่ไม่ได้เปิดอ่าน (`rules.ts` อ่านเฉพาะบางส่วน, `report.ts` และ `dispatcher` ไม่ได้อ่าน)
- ข้อที่ทำไม่ได้ถ้าไม่มีสิทธิ์: ตั้ง `created_at` ใน DB (CH-6 ข้อ 14), ดู `nginx_access.log`, หยุด `mock-ai-1` (CH-7), ยิง NGINX ตรง (NGINX ไม่ expose ออกนอก compose) ใบเหล่านี้เขียนให้บันทึกว่า "ไม่ได้ตรวจ" ได้
- `test/e2e/make_fixtures.py` ที่ Charter อ้างถึง ผมยังไม่ได้ตรวจว่ามีอยู่ และไม่ได้สร้างให้