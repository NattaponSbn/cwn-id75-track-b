เขียน [test/PLAN-REVIEW.md](/workspace/plans/shopsnap/work/test/PLAN-REVIEW.md) ใหม่ โดยคงผู้ตรวจและข้อค้นพบเดิม พร้อมเพิ่มผลการแก้และสรุปท้ายไฟล์

ตรวจเทียบกับ TEST-PLAN จริง: F-1 ไม่ทำตามข้อเสนอเดิมเพราะ schema ใช้ `enqueue_no`; F-2 ระบุตำแหน่ง TC-MOCK-4 ที่มีอยู่แล้วในหัวข้อ 2.4

ยังไม่ได้รันเว็บหรือสคริปต์ทดสอบ การตรวจ `git diff --check` ทำไม่ได้เพราะโฟลเดอร์นี้ไม่ใช่ Git repository.