# COMPARE · Baseline vs โมเดลที่เทรน (ShopSnap · แทร็ก B · hw-75b-7fhuqx)

> หมายเหตุความโปร่งใส: ส่วน AUTO ด้านล่างสร้างบนเครื่องเช่าโดย `eval_val.py --report` (sha256 ขึ้นต้น `3249ab06…` อยู่ใน heartbeat) ส่วน "วิเคราะห์" เขียนเพิ่มบนเครื่องเราหลังลบเครื่อง จึงทำให้ hash ของไฟล์นี้ไม่ตรง heartbeat สำเนาต้นฉบับที่ตรง hash เก็บไว้ที่ `COMPARE.auto.md`

<!-- AUTO:BEGIN (eval_val.py --report) -->

## ตัวชี้วัดบน validation (tag `hw-75b-7fhuqx`)

คำนวณจาก `val_predictions.jsonl` ด้วย `ai.common.hw.metrics` (ปัดครึ่งขึ้น 1 ตำแหน่ง · `answer = null` นับผิดทุกช่อง · เทียบไม่สนตัวพิมพ์เล็กใหญ่หลัง trim · `acc_mean` คิดจากค่าไม่ปัด) · ตรวจซ้ำ: `python -m ai.common.hw metrics --pred val_predictions.jsonl --model <baseline|trained>`

| โมเดล | n | error | acc_category | acc_gender | acc_colour | acc_mean |
|---|---:|---:|---:|---:|---:|---:|
| baseline | 1000 | 1000 | 0.0 | 0.0 | 0.0 | 0.0 |
| trained | 1000 | 1 | 99.2 | 92.6 | 69.7 | 87.2 |

| ผลต่าง (trained − baseline) | | | +99.2 | +92.6 | +69.7 | +87.2 |

<!-- AUTO:END -->

## วิเคราะห์ (เขียนเอง — M4b · M4c)

### Baseline = 0.0 เพราะ parser เข้มงวดโดยตั้งใจ
โมเดลตั้งต้น (ไม่ใส่ adapter) ตอบเป็น JSON ที่ห่อด้วย code fence ```json ... ``` ทุกคำตอบ (ดู `quality/baseline_predictions.jsonl`) ส่วน parser ของโปรเจกต์ (`ai.common.hw.parse_model_text`, ตรงกับ `parseAnswer` ของเว็บ) **ไม่ลอก code fence** จึงนับเป็นตอบไม่สำเร็จ (`answer = null` ผิดทุกช่อง): validation 1,000/1,000 และชุดลับ 200/200. ตัวเลข 0.0 จึงสะท้อน "รูปแบบคำตอบที่ระบบใช้ไม่ได้" ไม่ใช่ความรู้ของโมเดลเกี่ยวกับสินค้า (ในข้อความ baseline ที่ดูตัวอย่าง เช่น id 63dc77cb ตอบ category/gender/colour ที่มีเหตุผล) ผมไม่ได้วัด baseline ด้วย parser ที่ลอก fence จึงบอกไม่ได้ว่าจะได้กี่ %.

### M4b · ชุดวัดผลลับ: id ที่โมเดลที่เทรนตอบผิด
**ยังไม่ได้ตรวจด้วยตา** ชุดลับไม่มีเฉลย และผมไม่ส่งภาพชุดลับให้บริการภายนอก จึงไม่สามารถยืนยันได้ว่ารายการไหนผิดจริง. รายการผู้สมัคร = 10 รายการที่ความมั่นใจ (`conf_pct`) ต่ำสุดของ `predictions.jsonl`:

| id | category | gender | colour | conf_pct |
|---|---|---|---|---:|
| 29f2c58f | Apparel | Women | Orange | 55 |
| 76e53459 | Accessories | Unisex | White | 83 |
| 25106fae | Accessories | Men | Black | 84 |
| ef7a0d7e | Sporting Goods | Unisex | White | 85 |
| 3ff3531b | Accessories | Men | Red | 89 |
| 2bff1463 | Sporting Goods | Unisex | Orange | 92 |
| 1733f053 | Accessories | Unisex | Black | 93 |
| 6feafef3 | Accessories | Men | Black | 93 |
| c370e30c | Accessories | Unisex | Red | 93 |
| e141bbef | Accessories | Unisex | Black | 93 |

_TODO (ผู้ส่งงานตรวจภาพเอง): ระบุรายการที่ผิดจริง ≥ 80% ของรายการที่เลือกพร้อมสาเหตุ_

### M4c · Overfitting (จาก `train-log.csv` และ `val-log.csv`)
- train_loss เฉลี่ยของ epoch 1 = 0.563 (50 step สุดท้าย 0.459) และ epoch 2 = 0.370 (50 step สุดท้าย 0.355)
- val_loss epoch 1 = 0.4514 → epoch 2 = 0.4152 (ลดลงต่อ) · val acc_mean (80 ภาพแรกตามลำดับ) 89.2 → 87.5
- ช่องว่างระหว่าง train_loss (0.355) กับ val_loss (0.415) แคบและ val_loss ยังลดลง จึง **ไม่พบสัญญาณ overfitting ชัดเจน** ในแค่ 2 epoch
- ข้อควรระวัง: ตัว checkpoint ถูกเลือกด้วย val_metric จากภาพเพียง 80 ภาพ (ลดจาก 300 เพื่อให้ทันเวลา) ทำให้เลือก epoch 1 (89.2) ทั้งที่ val_loss ของ epoch 2 ต่ำกว่า ความต่างของ acc_mean (1.7 จุด จาก 80 ภาพ) อยู่ในระดับสุ่มได้ ผล validation เต็ม 1,000 ภาพของ adapter ที่เลือก: acc_mean 87.2 (colour 69.7 ต่ำสุด)

### สิ่งที่ควรทำต่อ
สีเป็นจุดอ่อนที่สุด (69.7%) ควรทดลอง resolution สูงขึ้นหรือเทรนหลาย epoch, วัด baseline ด้วย parser ที่ลอก code fence เพื่อดูช่องว่างจริง, และใช้ validation ทั้งชุดตอนเลือก checkpoint
