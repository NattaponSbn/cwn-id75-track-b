# ShopSnap — DATA-CARD

- **tag:** `hw-75b-7fhuqx` · nonce `7fhuqxvpywzk` · SEED `3656741202` · สร้างเมื่อ 2026-12-22T09:39:50.144Z
- **Dataset:** [ashraq/fashion-product-images-small](https://huggingface.co/datasets/ashraq/fashion-product-images-small) split `train` · revision `3859c76db2f6f3d3b9a3863345e3ccdbff75879d` · โหลดเฉพาะ slice `train[1000:10000]`
- **สัญญาอนุญาต (License):** ไม่พบ license tag ใน metadata — ตรวจด้วยตาที่ https://huggingface.co/datasets/ashraq/fashion-product-images-small แล้วรันซ้ำด้วย --license
- **ชุดเทรน:** แถว 1,000–8,999 = **8,000** ชิ้น · **Validation:** แถว 9,000–9,999 = **1,000** ชิ้น · รวม **9,000** ชิ้น
- **ห้ามใช้:** แถว 0–999 และแถว ≥ 10,000 (ไม่ถูกโหลด/อ่านเลย) · checkpoint เลือกจาก validation เท่านั้น
- **id:** เลขแถวของ split `train` 8 หลัก (เช่น `00001000`) · `split.json` เก็บ sha256 ของไฟล์ภาพ (bytes เดิมของ dataset)
- **ขนาดภาพ:** 60×80 px = 8993 · 53×80 px = 3 · 60×60 px = 2 · 60×75 px = 1 · 54×80 px = 1 (กว้าง×สูง) · ชนิด image/jpeg = 9000
- **เฉลย:** `masterCategory`→`category` · `gender` · `baseColour`→`colour` · `productDisplayName`→`description` (ข้อความเป้าหมายตอนเทรน)
- **labels.json** (ค่าที่พบในชุดเทรนเท่านั้น): category 6 ค่า · gender 5 ค่า · colour 44 ค่า
- **ช่องว่าง (null) อย่างน้อย 1 ช่อง:** train 0 · val 0
- **ภาพซ้ำ (sha256) ระหว่าง train กับ val:** 9
- **ตรวจซ้ำกับชุดวัดผลลับ (K6):** ผ่าน · เทียบ sha256 กับ 200 รายการใน `manifest.csv` ไม่พบภาพซ้ำ

## การกระจายของเฉลย

### หมวดหมู่ (category ← masterCategory)

| `category` | train | val | รวม |
|---|---:|---:|---:|
| `Apparel` | 3884 | 514 | 4398 |
| `Accessories` | 2048 | 241 | 2289 |
| `Footwear` | 1666 | 198 | 1864 |
| `Personal Care` | 381 | 44 | 425 |
| `Free Items` | 19 | 2 | 21 |
| `Sporting Goods` | 2 | 1 | 3 |
| **รวม** | **8000** | **1000** | **9000** |

### เพศ (gender)

| `gender` | train | val | รวม |
|---|---:|---:|---:|
| `Men` | 3960 | 514 | 4474 |
| `Women` | 3359 | 402 | 3761 |
| `Unisex` | 399 | 41 | 440 |
| `Boys` | 161 | 28 | 189 |
| `Girls` | 121 | 15 | 136 |
| **รวม** | **8000** | **1000** | **9000** |

### สี (colour ← baseColour)

| `colour` | train | val | รวม |
|---|---:|---:|---:|
| `Black` | 1744 | 231 | 1975 |
| `White` | 1001 | 118 | 1119 |
| `Blue` | 907 | 100 | 1007 |
| `Brown` | 601 | 85 | 686 |
| `Grey` | 501 | 48 | 549 |
| `Red` | 440 | 58 | 498 |
| `Green` | 391 | 51 | 442 |
| `Pink` | 352 | 41 | 393 |
| `Navy Blue` | 300 | 46 | 346 |
| `Purple` | 294 | 43 | 337 |
| `Silver` | 200 | 13 | 213 |
| `Beige` | 142 | 20 | 162 |
| `Yellow` | 143 | 10 | 153 |
| `Orange` | 104 | 19 | 123 |
| `Maroon` | 110 | 6 | 116 |
| `Gold` | 104 | 9 | 113 |
| `Olive` | 79 | 10 | 89 |
| `Multi` | 72 | 12 | 84 |
| `Cream` | 75 | 8 | 83 |
| `Steel` | 39 | 10 | 49 |
| `Charcoal` | 45 | 1 | 46 |
| `Off White` | 41 | 5 | 46 |
| `Lavender` | 35 | 1 | 36 |
| `Peach` | 30 | 6 | 36 |
| `Skin` | 28 | 7 | 35 |
| `Grey Melange` | 28 | 4 | 32 |
| `Khaki` | 27 | 4 | 31 |
| `Tan` | 17 | 6 | 23 |
| `Teal` | 19 | 4 | 23 |
| `Magenta` | 19 | 3 | 22 |
| `Bronze` | 18 | 0 | 18 |
| `Rust` | 13 | 4 | 17 |
| `Copper` | 12 | 4 | 16 |
| `Metallic` | 11 | 3 | 14 |
| `Mustard` | 11 | 0 | 11 |
| `Turquoise Blue` | 8 | 2 | 10 |
| `Mauve` | 6 | 2 | 8 |
| `Burgundy` | 7 | 0 | 7 |
| `Coffee Brown` | 6 | 1 | 7 |
| `Sea Green` | 5 | 2 | 7 |
| `Mushroom Brown` | 6 | 0 | 6 |
| `Rose` | 4 | 2 | 6 |
| `Nude` | 3 | 0 | 3 |
| `Taupe` | 2 | 1 | 3 |
| **รวม** | **8000** | **1000** | **9000** |

## System prompt (จาก labels.json · ใช้ชุดเดียวกับ `prompt.md`)

```text
You label fashion product photos. Reply with ONE JSON object only, keys in this order: category, gender, colour, description. category must be one of ["Accessories", "Apparel", "Footwear", "Free Items", "Personal Care", "Sporting Goods"]; gender one of ["Boys", "Girls", "Men", "Unisex", "Women"]; colour one of ["Beige", "Black", "Blue", "Bronze", "Brown", "Burgundy", "Charcoal", "Coffee Brown", "Copper", "Cream", "Gold", "Green", "Grey", "Grey Melange", "Khaki", "Lavender", "Magenta", "Maroon", "Mauve", "Metallic", "Multi", "Mushroom Brown", "Mustard", "Navy Blue", "Nude", "Off White", "Olive", "Orange", "Peach", "Pink", "Purple", "Red", "Rose", "Rust", "Sea Green", "Silver", "Skin", "Steel", "Tan", "Taupe", "Teal", "Turquoise Blue", "White", "Yellow"]; description is one English sentence about the product.
```
