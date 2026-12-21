# agent-team/ — แทร็ก B

- `board.md` · `state.json` · `ledger.jsonl` (ระดับบนสุด) = สำเนาของรอบ **`shopsnap-blocks/`** ซึ่งใช้รหัส node **B01–B12 ตรงกับ `plan/blocks.json`** ทุกตัว
- **ข้อเท็จจริงที่ต้องรู้:** รอบ `shopsnap-blocks` เป็นการ **ตรวจรับบล็อกแบบอ่านอย่างเดียว** (รันหลังสร้างระบบเสร็จ 21 ธ.ค. ~23:00) ไม่ใช่รอบที่สร้างโค้ด. โค้ดของแทร็ก B ถูกสร้างโดยรอบ `shopsnap-web` และ `shopsnap-ai` ซึ่งแตกงานเป็นไฟล์ละ node (รหัส R*/M*/N*/H*/T*/S*/E*/L*/D*/X*) จึงไม่ใช่รหัสบล็อก — ตารางแปลง node→บล็อกอยู่ใน `plan/REPORT.md`; tokens/เวลาของการสร้างอยู่ในสองรอบนั้น ส่วนรอบ `shopsnap-blocks` ใช้เวลา/โทเคนเฉพาะการตรวจรับ (ไม่แก้ไฟล์ใด ยกเว้นแคช pytest/`__pycache__`)
- ผลตรวจรับ (ความเห็นของ agent อ่านเต็มใน `shopsnap-blocks/out/B*.md`): B10 = PASS · B06 = FAIL · ที่เหลือ PARTIAL. สาเหตุหลักที่เปิดเผย: (1) `blocks.json` ยังอ้าง endpoint `POST /api/batches` แต่โจทย์/โค้ดจริงใช้ `/api/submit` (เอกสารแผนล้าหลังโค้ด) (2) ผู้ตรวจห้ามรัน docker จึงยืนยัน smoke/429/V7–V11 ไม่ได้ (ผลจริงอยู่ใน `hw/test/TEST-REPORT.md`) (3) ผู้ตรวจรันใน container ซึ่งไม่ใช่ git tree และไม่เห็น `TEST.md`/`plan/blocks.json` ในตำแหน่งที่คาด
- `shopsnap-test` = รอบสร้างชุดทดสอบ (`hw/test`) ไม่ใช่บล็อกสร้างระบบ
