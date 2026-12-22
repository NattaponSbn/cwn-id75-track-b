# COMPARE · Baseline vs โมเดลที่เทรน (ShopSnap · แทร็ก B · hw-75b-7fhuqx)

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

- ชุดวัดผลลับ: `id` ที่โมเดลที่เทรนตอบผิด (3–10 รายการ) พร้อมสาเหตุ: _TODO_
- Overfitting: อ้าง `train_loss` / `val_loss` ≥ 2 epoch จาก `train-log.csv` และ `val-log.csv`: _TODO_
- สิ่งที่ควรทำต่อ: _TODO_
