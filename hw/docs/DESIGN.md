# System Design Document · Track B ข้อ 4 · ShopSnap

> **ค่าประจำข้อ:** เลขผู้สอบ `75` · `nonce` = `7fhuqxvpywzk` · ป้ายเครื่อง `hw-75b-7fhuqx` · `SEED` = `3656741202`
> **โมเดล:** `Qwen/Qwen3-VL-2B-Instruct` + LoRA · vLLM 1 replica ต่อ GPU (GPU 0 = `127.0.0.1:8001` · GPU 1 = `127.0.0.1:8002`) · `max_tokens` = 160
> **อ้างอิง:** [REQUIREMENTS.md](REQUIREMENTS.md) · [TEST-DATA.md](TEST-DATA.md) · [โจทย์ข้อ 4](../../../Teaching_CWN2026/05_Final_Homework/problems/04_shopsnap.md)

## 0. หลักการออกแบบ 3 ข้อที่กำหนดความถูกต้อง

1. **กติกาคิดที่เว็บเท่านั้น** ฝั่งโมเดล (mock หรือ GPU) คืนเฉพาะผลโมเดลดิบ · `classifyItemStatus()` ใน `web/lib/rules.ts` เป็นโค้ดชุดเดียวทั้งโหมด `mock` และ `gpu`
2. **R4 ขึ้นกับ S ที่อ่านจากไฟล์จริง** ตอนรับอัปโหลด เว็บอ่านความกว้าง × ความสูงจาก header ของไฟล์ JPG/PNG ที่ผู้ใช้ส่งมา แล้วเก็บ `short_side_px = min(w, h)` ลงแถวของรายการ · ชื่อไฟล์แบบ mock (`kA_f90_d100`) **ไม่มี S** — ภาพ 49 × 80 / 50 × 80 / 51 × 80 ที่ชื่อเดียวกันจึงต้องได้สถานะต่างกันตามขนาดจริง
3. **R1 ขึ้นกับ `conf_pct` ที่คิดจาก logprobs** โมเดลไม่พิมพ์ตัวเลขความมั่นใจ · Dispatcher ขอ `logprobs: true, top_logprobs: 1` จาก vLLM แล้วคิด `conf_pct = ⌊exp(Σ logprob ของ token ที่ประกอบเป็นค่าของ category) × 100⌋` (จำนวนเต็ม 0–100) · mock จำลอง logprobs ที่ให้ผลเท่ากับตัวเลขในชื่อไฟล์เป๊ะ (หัวข้อ 2.5)

---

## 1. แผนภาพ Mermaid 4 ภาพ

### 1.1 Architecture Diagram

```mermaid
flowchart LR
    subgraph Local["เครื่องเรา (docker compose: web, db, nginx, mock-ai-0, mock-ai-1)"]
        B["Browser<br/>staff1 / staff2 / reviewer1 / admin1"]
        W["web: Next.js :3430<br/>Auth · Submit · rules.ts R1-R4+G7<br/>Results · Report · Telemetry · Test API"]
        D["Dispatcher worker<br/>(background loop ใน web process)<br/>G4 4:1 · G5 retry · logprobs parser"]
        PG[("db: PostgreSQL<br/>users · batches · items (Outbox)<br/>item_overrides · upstream_stats · system_state")]
        B -->|HTTP :3430| W
        W <-->|SQL tx| PG
        D <-->|"FOR UPDATE SKIP LOCKED"| PG
    end

    subgraph Mock["AI_MODE=mock (ใน compose เดียวกัน)"]
        MN["nginx :8080<br/>API key · least_conn · failover<br/>log_format hw"]
        M0["mock-ai-0 :8001"]
        M1["mock-ai-1 :8002"]
        MN -->|least_conn| M0
        MN -->|least_conn| M1
    end

    subgraph Gpu["AI_MODE=gpu: เครื่องที่เช่า 1 โหนด x 2 GPU"]
        GN["NGINX :8080 (พอร์ตเดียวที่เปิดออกอินเทอร์เน็ต)<br/>API key · least_conn · proxy_buffering off · Passive Failover"]
        V0["vLLM GPU 0<br/>127.0.0.1:8001<br/>Qwen3-VL-2B + LoRA"]
        V1["vLLM GPU 1<br/>127.0.0.1:8002<br/>Qwen3-VL-2B + LoRA"]
        GN -->|least_conn| V0
        GN -->|least_conn| V1
    end

    D -->|"POST /v1/chat/completions + Bearer (AI_BASE_URL=http://nginx:8080)"| MN
    D -->|"POST /v1/chat/completions + Bearer (AI_BASE_URL=http://rented-host:8080)"| GN
```

ฝั่งเครื่องที่เช่าเรียกกลับมาหาเครื่องเราไม่ได้ จึงเป็น Dispatcher ที่เรียก NGINX เสมอ · ไม่มี message broker · Dispatcher อยู่ใน service `web` (โจทย์กำหนดชื่อ service ได้ 5 ชื่อเท่านั้น จึงไม่แยก service เพิ่ม)

### 1.2 ER Diagram

```mermaid
erDiagram
    USERS ||--o{ SESSIONS : has
    USERS ||--o{ BATCHES : submits
    USERS ||--o{ ITEM_OVERRIDES : performs
    BATCHES ||--|{ ITEMS : contains
    ITEMS ||--o{ ITEM_OVERRIDES : has_history

    USERS {
        uuid id PK
        text username UK
        text password_hash
        text role "staff or reviewer or admin"
        text unit "U1 or U2 or NULL"
    }
    SESSIONS {
        text token PK
        uuid user_id FK
        timestamptz expires_at
    }
    BATCHES {
        uuid id PK
        uuid submitted_by FK
        text unit "U1 or U2"
        boolean urgent
        integer item_count "1..30 (urgent 1..5)"
        timestamptz created_at
    }
    ITEMS {
        uuid id PK
        uuid batch_id FK
        text unit "U1 or U2"
        boolean urgent
        bigint enqueue_order UK "bigserial, FIFO key"
        text file_name "data-item"
        text file_path
        text mime "image/jpeg or image/png"
        integer size_bytes
        integer width_px
        integer height_px
        integer short_side_px "S = min(w,h) read from real file"
        text status "QUEUED PROCESSING OK WARN ALERT INVALID ERROR"
        text original_status "set once at first final status"
        bigint dispatch_seq "data-seq, NULL until first pick"
        integer attempts "0..3"
        text category
        text gender
        text colour
        integer conf_pct "0..100 from logprobs"
        text description
        integer desc_len "0..2000"
        jsonb raw "text, logprobs, completion_tokens"
        text x_upstream
        text request_id
        text error_message
        timestamptz created_at "submission time, report day in Asia/Bangkok"
        timestamptz completed_at
    }
    ITEM_OVERRIDES {
        uuid id PK
        uuid item_id FK
        text prev_status
        text new_status
        text reason "trimmed length >= 10"
        uuid overridden_by FK
        timestamptz created_at
    }
    UPSTREAM_STATS {
        text upstream PK "same value as X-Upstream"
        integer response_count "data-count since reset"
        timestamptz last_response_at
        boolean last_ok
        timestamptz updated_at
    }
    SYSTEM_STATE {
        text key PK "dispatcher_paused, urgent_streak, last_dispatch_seq"
        text value
    }
```

ดัชนีสำคัญ: `items(status, urgent, enqueue_order)` สำหรับหยิบงานและนับ P · `items(unit, created_at)` สำหรับรายงาน · `items(request_id)`

### 1.3 Sequence Diagram

```mermaid
sequenceDiagram
    actor U as staff1 (ร้านค้า A)
    actor R as reviewer1
    participant W as web :3430
    participant DB as PostgreSQL (Outbox)
    participant D as Dispatcher
    participant N as NGINX :8080 (least_conn)
    participant G as upstream (mock-ai / vLLM GPU)

    U->>W: 1 POST /api/batches (ไฟล์ + urgent)
    W->>W: 2 ตรวจ G1, G2 (magic bytes + ขนาด), G3 และอ่าน S จาก header ไฟล์
    W->>DB: 3 BEGIN, advisory lock, นับ P (เฉพาะชุดปกติ)
    alt P + n > 200 (ชุดปกติ)
        W-->>U: 429 + Retry-After (ไม่บันทึกอะไร)
    else ผ่านทุกข้อ
        W->>DB: 4 INSERT batch + items = QUEUED, COMMIT
        W-->>U: 201 รับแล้ว
    end
    loop ทุก 100 ms เมื่อไม่ paused
        D->>DB: 5 pick ตาม G4 (SKIP LOCKED) ตั้ง PROCESSING + dispatch_seq
        loop attempt 1..3
            D->>N: 6 POST /v1/chat/completions + Bearer + ภาพ base64
            N->>G: 7 least_conn (ล้ม: next upstream)
            G-->>N: ผลโมเดล + logprobs
            N-->>D: 8 200 + X-Upstream + X-Request-Id
        end
        D->>D: 9 conf_pct จาก logprobs, desc_len, classifyItemStatus(answer, S)
        D->>DB: 10 บันทึกผล + status + original_status (หรือ ERROR เมื่อครบ 3 ครั้ง)
    end
    U->>W: 11 เปิด /results (อ่านจากฐานข้อมูล)
    R->>W: 12 POST /api/items/:id/override (status + reason)
    W->>DB: 13 ตรวจ G8, INSERT item_overrides, UPDATE status
    R->>W: 14 /report?date=... (+ export CSV)
```

(ใน loop ชั้นใน ครั้งที่สำเร็จจะออกจาก loop ทันที ล้มเหลวครบ 3 ครั้งจึงได้ `ERROR`)

### 1.4 State Diagram

```mermaid
stateDiagram-v2
    [*] --> QUEUED : รับชุดผ่าน G1-G3 G6 บันทึกลง Outbox
    QUEUED --> PROCESSING : Dispatcher หยิบ ตาม G4 (ออก data-seq, attempts = 1)
    PROCESSING --> PROCESSING : ล้มเหลว และ attempts < 3 (attempts + 1, ส่งซ้ำ)
    PROCESSING --> ERROR : ล้มเหลวครั้งที่ 3 (G5, ไม่มีครั้งที่ 4)
    PROCESSING --> OK : สำเร็จ และ G7 ได้ OK
    PROCESSING --> WARN : สำเร็จ และ G7 ได้ WARN
    PROCESSING --> ALERT : สำเร็จ และ G7 ได้ ALERT
    PROCESSING --> INVALID : สำเร็จ และ S < 50 (R4)
    OK --> WARN : reviewer แก้ (G8)
    OK --> ALERT : reviewer แก้ (G8)
    OK --> INVALID : reviewer แก้ (G8)
    WARN --> OK : reviewer แก้ (G8)
    WARN --> ALERT : reviewer แก้ (G8)
    WARN --> INVALID : reviewer แก้ (G8)
    ALERT --> OK : reviewer แก้ (G8)
    ALERT --> WARN : reviewer แก้ (G8)
    ALERT --> INVALID : reviewer แก้ (G8)
    INVALID --> OK : reviewer แก้ (G8)
    INVALID --> WARN : reviewer แก้ (G8)
    INVALID --> ALERT : reviewer แก้ (G8)
    ERROR --> [*] : ร้านส่งรูปนั้นใหม่เป็นรายการใหม่
    OK --> [*]
    WARN --> [*]
    ALERT --> [*]
    INVALID --> [*]
```

กฎของ state: `data-original-status` ถูกตั้งครั้งเดียวตอนเข้าสถานะสุดท้ายครั้งแรก และไม่เปลี่ยนเมื่อมีการแก้ · การแก้ผลเลือกได้เฉพาะ `OK`/`WARN`/`ALERT`/`INVALID` · รายการ `QUEUED`/`PROCESSING` แก้ไม่ได้ (HTTP 409)

---

## 2. API Contract ระหว่าง Dispatcher ↔ NGINX

ใช้ OpenAI Chat Completions API แบบเดียวกับ vLLM ทั้งโหมด `gpu` และ `mock` · Dispatcher อ่านที่อยู่และกุญแจจาก `.env`: `AI_BASE_URL` · `AI_API_KEY` · `AI_MODEL`

### 2.1 Endpoint ที่ NGINX เปิดที่พอร์ต 8080

| Method · Path | การยืนยันตัวตน | หน้าที่ |
|---|---|---|
| `POST /v1/chat/completions` | `Authorization: Bearer <AI_API_KEY>` (ไม่มีหรือผิด → 401) | ส่งภาพ 1 รูป รับ JSON 1 ก้อนและ `logprobs` |
| `GET /v1/models` | เช่นเดียวกัน | ตรวจความพร้อมของ upstream |

### 2.2 Request

Headers

| Header | ค่า |
|---|---|
| `Content-Type` | `application/json` |
| `Authorization` | `Bearer <AI_API_KEY>` |
| `X-Item-Id` | uuid ของรายการ (mock ใช้นับครั้งสำหรับ `fail2` · vLLM ละเว้น) |
| `X-Item-Filename` | ชื่อไฟล์เดิมที่ผ่าน `encodeURIComponent` (mock ใช้ตัดสินผล · vLLM ละเว้น) |
| `X-Item-Attempt` | `1` · `2` · `3` |

Body (prompt และพารามิเตอร์ชุดเดียวกับ `results/train/prompt.md` ทั้ง Baseline · โมเดลที่เทรน · Serving benchmark)

```json
{
  "model": "<AI_MODEL>",
  "temperature": 0,
  "max_tokens": 160,
  "stream": false,
  "logprobs": true,
  "top_logprobs": 1,
  "messages": [
    {"role": "system", "content": "You label fashion product photos. Reply with ONE JSON object only, keys in this order: category, gender, colour, description. category must be one of <labels.json category>; gender one of <labels.json gender>; colour one of <labels.json colour>; description is one English sentence about the product."},
    {"role": "user", "content": [
      {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,<...>"}},
      {"type": "text", "text": "Label this product image."}
    ]}
  ]
}
```

ลำดับช่องคงที่ `category → gender → colour → description` ตามโจทย์ · ภาพที่เป็น PNG ใช้ `data:image/png;base64,` · การวัด Serving ฝั่ง `loadgen` ใช้ `stream: true` (ไม่ใช่ Dispatcher) เพื่อวัด `ttft_ms`

### 2.3 Response

Headers ที่ NGINX ใส่ทุกคำตอบ (`always`): `X-Request-Id` (= `$request_id` 32 ตัวฐาน 16) · `X-Upstream` (= `$upstream_addr`) · Dispatcher บันทึกตามที่ได้รับ **ไม่สร้างเอง** (กรณี failover ค่ามีหลายที่อยู่คั่นจุลภาค ให้เก็บทั้งสตริง)

Body เมื่อ HTTP 200

```json
{
  "id": "chatcmpl-...",
  "model": "<AI_MODEL>",
  "choices": [{
    "index": 0,
    "message": {"role": "assistant",
      "content": "{\"category\": \"Apparel\", \"gender\": \"Men\", \"colour\": \"Navy Blue\", \"description\": \"A navy blue cotton shirt with a classic collar.\"}"},
    "logprobs": {"content": [
      {"token": "{\"", "logprob": -0.0001},
      {"token": "category", "logprob": -0.0002},
      {"token": "\": \"", "logprob": -0.0001},
      {"token": "App", "logprob": -0.0310},
      {"token": "arel", "logprob": -0.0102},
      {"token": "\", \"", "logprob": -0.0001}
    ]}
  }],
  "usage": {"prompt_tokens": 280, "completion_tokens": 38, "total_tokens": 318}
}
```

| สถานการณ์ | ผล | การนับของ Dispatcher |
|---|---|---|
| HTTP 200 และแปลงคำตอบผ่าน | สำเร็จ | จบ |
| HTTP ≠ 200 (401 · 429 · 500 · 502 · 503 …) | ล้มเหลว | ลองใหม่ถ้า attempt < 3 |
| ไม่มีคำตอบภายใน 60 วินาที (`AbortController`) | ล้มเหลว | ลองใหม่ถ้า attempt < 3 |
| เชื่อมต่อไม่ได้ / reset | ล้มเหลว | ลองใหม่ถ้า attempt < 3 |
| HTTP 200 แต่ `content` ไม่ใช่ JSON ตาม schema หรือไม่มี `logprobs` | `answer = null` → ล้มเหลว | ลองใหม่ถ้า attempt < 3 · ครบ 3 → `ERROR` |

### 2.4 การแปลงคำตอบ

1. `JSON.parse(choices[0].message.content)` ต้องเป็น object ที่มี `category` · `gender` · `colour` · `description` เป็น string ทั้งหมด (ตัดช่องว่างหัวท้าย) ไม่เช่นนั้น `answer = null`
2. **`conf_pct` จาก logprobs** (R1): ต่อสตริง `token` ทั้งหมดจาก `logprobs.content` พร้อมเก็บ offset `[start, end)` ของแต่ละ token → หาค่าของ `"category"` ด้วย regex `/"category"\s*:\s*"([^"]*)"/` ได้ช่วง `[vs, ve)` → เลือก token ที่ช่วงของมันทับ `[vs, ve)` → `conf = exp(Σ logprob)` → `conf_pct = clamp(⌊conf × 100 + 1e-9⌋, 0, 100)` · เก็บ token ที่เลือกใน `raw.logprobs` (`[{token, logprob}]`) และข้อความเต็มใน `raw.text`
3. **`desc_len`** = `Array.from(description.trim()).length` (Unicode code point หลังตัดช่องว่างหัวท้าย)
4. **S** ไม่มาจากโมเดล: อ่านจาก `items.short_side_px` ที่บันทึกตอนอัปโหลด (หัวข้อ 3.1)
5. เรียก `classifyItemStatus({category, conf_pct, desc_len}, S)` ได้ `OK`/`WARN`/`ALERT`/`INVALID`

### 2.5 รูปแบบจำลอง (`AI_MODE=mock`) ของ `mock-ai-0` / `mock-ai-1`

- ตรวจ `X-Item-Filename` (ตัดนามสกุลและส่วนไดเรกทอรี) ตามลำดับ: (1) มีคำว่า `poison` → HTTP 500 ทุกครั้ง · (2) มีคำว่า `fail2` และ `X-Item-Attempt` เป็น 1 หรือ 2 → HTTP 500 (นับต่อ `X-Item-Id`) · (3) ตรงรูปแบบ `^k([ACFP])_f(\d{1,3})_d(\d{1,4})` (ตัวพิมพ์ตามนี้ · `f` ≤ 100) → ใช้ค่านั้น · (4) นอกนั้นใช้ `kA_f90_d100`
- หมวด: `A` = `Apparel` · `C` = `Accessories` · `F` = `Footwear` · `P` = `Personal Care` · `gender` = `Unisex` · `colour` = `Black`
- `description` ยาวพอดี L ตัวอักษร (L = 0 → สตริงว่าง; L ≥ 1 → ตัวแรกเป็นตัวอักษร ตัวสุดท้ายเป็น `.` จึงไม่ถูก trim ลดความยาว)
- logprobs ของ token ของค่า `category`: token แรกมี `logprob = ln((conf + 0.5) ÷ 100)` เมื่อ conf < 100 หรือ `0.0` เมื่อ conf = 100 · token ที่เหลือ `0.0` → ตัวแปลงในข้อ 2.4 ได้ `conf_pct` = ตัวเลขในชื่อไฟล์เป๊ะ (ไม่โดนความคลาดเคลื่อนของ floating point) · การเข้ารหัสแบบนี้เป็นการออกแบบของทีม (ไฟล์โจทย์ข้อ 4 ระบุแค่รูปแบบชื่อไฟล์)
- หน่วงเวลา `MOCK_DELAY_MS` มิลลิวินาทีต่อรายการ · ไม่ตรวจภาพ (ไม่อ่านพิกเซล)

### 2.6 การตั้งค่า NGINX

```nginx
log_format hw '$request_id|$msec|$upstream_addr|$upstream_response_time|$request_time|$status|$request_method|$uri|hw-75b-7fhuqx';
access_log /var/log/nginx/nginx_access.log hw;       # mount เป็น hw/app/logs/nginx_access.log (โหมด GPU: /root/hw/results/serving/nginx_access.log)
error_log  /var/log/nginx/nginx_error.log warn;
add_header X-Request-Id $request_id always;
add_header X-Upstream   $upstream_addr always;
client_max_body_size 32m;                            # ภาพ 5 MB เป็น base64 ใหญ่กว่า 1 MB ค่าเริ่มต้น

upstream ai {
    least_conn;
    server mock-ai-0:8001 max_fails=1 fail_timeout=30s;   # GPU: 127.0.0.1:8001
    server mock-ai-1:8002 max_fails=1 fail_timeout=30s;   # GPU: 127.0.0.1:8002
}
server {
    listen 8080;
    location / {
        if ($http_authorization != "Bearer <AI_API_KEY>") { return 401; }   # ค่าจริงมาจากไฟล์ include ที่ไม่ commit
        proxy_pass http://ai;
        proxy_buffering off;
        proxy_next_upstream error timeout non_idempotent;
        proxy_connect_timeout 2s;
        proxy_read_timeout 70s;       # มากกว่า timeout 60 วินาทีของ Dispatcher ให้ Dispatcher เป็นผู้ตัดสิน G5
    }
}
```

ไฟล์ `nginx*.conf` ที่ commit ใช้ `<AI_API_KEY>` แทนค่าจริง

---

## 3. การออกแบบ Outbox และ Dispatcher (G3 · G4 · G5 · G6)

ตาราง `items` ทำหน้าที่เป็น Outbox: การรับงานและการเขียนแถวเป็นธุรกรรมเดียว ไม่มีโบรกเกอร์ภายนอก

### 3.1 การรับชุด (G1 · G2 · G3 · G6) — `POST /api/batches`

ลำดับขั้น (ล้มขั้นใดตอบกลับทันที ไม่เขียนฐานข้อมูลและลบไฟล์ชั่วคราว):

| ขั้น | ตรวจ | ผิด → |
|---|---|---|
| 1 | session และ role = `staff` (G12) · `unit` ของ batch = unit ของผู้ใช้ | 401 / 403 |
| 2 | **G1**: 1 ≤ จำนวนไฟล์ ≤ 30 | 422 ทั้งชุด |
| 3 | **G2**: ทุกไฟล์ขนาดไบต์ ≤ 5,242,880 · magic bytes เป็น JPEG (`FF D8 FF`) หรือ PNG (`89 50 4E 47 0D 0A 1A 0A`) · นามสกุล `.jpg` `.jpeg` `.png` (ไม่สนตัวพิมพ์) · อ่านความกว้าง/สูงได้ | 422 ทั้งชุด |
| 4 | **G3**: ถ้า `urgent = true` ต้อง ≤ 5 รูป | 422 ทั้งชุด |
| 5 | อ่าน `width_px` · `height_px` จาก header ของไฟล์จริง → `short_side_px = min(w, h)` (JPEG: อ่าน SOF marker · PNG: IHDR; ไม่ใช้ชื่อไฟล์ ไม่ย่อภาพ ไม่ใช้ EXIF orientation เพราะ min ของ 2 ด้านไม่เปลี่ยนเมื่อหมุน 90°) | 422 ทั้งชุด |
| 6 | `BEGIN` · `pg_advisory_xact_lock(42002)` (ให้การนับ P และการ INSERT ของคำขอพร้อมกันเรียงทีละคำขอ) | — |
| 7 | **G6** (เฉพาะ `urgent = false`): `P = count(*) where urgent = false and status in ('QUEUED','PROCESSING')` (ทั้งระบบ ทั้ง `U1` และ `U2`) · ถ้า `P + n > 200` → `ROLLBACK` ตอบ **429** พร้อม `Retry-After: max(60, ceil((P + n − 200) / 8) × 60)` (คำนวณด้วยจำนวนเต็ม `max(60, ((P + n − 200 + 7) div 8) × 60)`) · ชุดด่วนข้ามขั้นนี้ ไม่นับใน P | 429 |
| 8 | INSERT `batches` + INSERT `items` ตามลำดับไฟล์ในชุด สถานะ `QUEUED` · `attempts = 0` · `dispatch_seq = NULL` (`enqueue_order` เป็น bigserial จึงเรียงตามเวลารับและลำดับในชุด) → `COMMIT` → 201 | — |

ไฟล์ภาพเก็บใน volume ของ `web` (`/data/uploads/<item-uuid>`) · ตอบ 201 พร้อม id ของรายการ

**G3 ที่ Outbox:** คอลัมน์ `urgent` ถูกตั้งตอน INSERT จากกล่องติ๊ก ทุกรายการของชุดด่วนมี `urgent = true` (ขึ้น `data-urgent="true"`) · การนับ "ชุดด่วน ≤ 5" ทำที่ขั้น 4 ก่อนเปิดธุรกรรม

### 3.2 ลำดับการหยิบ 4 : 1 (G4)

Dispatcher เป็น loop ใน process ของ `web` แบ่งเป็น 2 ส่วน: **Pick** (ทำทีละรายการ ในธุรกรรมสั้น) และ **Invoke** (HTTP พร้อมกันได้ `DISPATCH_CONCURRENCY = 4` เพื่อให้ชุด 30 รายการจบภายใน 60 วินาทีด้วย `MOCK_DELAY_MS = 200` — เวลาโดยประมาณ 30 ÷ 4 × 0.2 ≈ 1.5 วินาที)

Pick:

```sql
BEGIN;
SELECT pg_advisory_xact_lock(42001);                      -- ทุก worker และ API หยุด/เปิด Dispatcher ใช้ lock เดียวกัน
-- ถ้า system_state.dispatcher_paused = 'true' → COMMIT แล้วออก ไม่หยิบ
-- streak = system_state.urgent_streak (เริ่ม 0)
-- มีปกติรอ = EXISTS (items where status='QUEUED' and not urgent)
-- ถ้า มีปกติรอ AND streak >= 4  → เลือกกลุ่ม 'ปกติ'
-- ไม่เช่นนั้น เลือก 'ด่วน' ถ้ามีรอ ไม่มีก็ 'ปกติ'
SELECT * FROM items
 WHERE status = 'QUEUED' AND urgent = :pick_urgent
 ORDER BY enqueue_order ASC
 LIMIT 1 FOR UPDATE SKIP LOCKED;
-- เลือกแล้ว: seq = ++system_state.last_dispatch_seq (เริ่ม 0 → รายการแรกได้ 1)
UPDATE items SET status='PROCESSING', dispatch_seq=:seq, attempts=1 WHERE id=:id;
-- urgent: urgent_streak += 1 · ปกติ: urgent_streak = 0
COMMIT;
```

- ตัวนับ streak นับการหยิบด่วนติดกันทุกครั้ง (ไม่ว่ามีปกติรอตอนนั้นหรือไม่) · เมื่อ streak ≥ 4 และมีปกติรอ → ต้องหยิบปกติ 1 รายการแล้วรีเซ็ตเป็น 0 · ถ้าไม่มีปกติรอ หยิบด่วนต่อได้ไม่จำกัด (streak ยังนับต่อ)
- กฎนี้เข้มกว่าการนับเฉพาะตอนมีปกติรอเล็กน้อย (เมื่อปกติเข้ามาหลังด่วนติดกัน ≥ 4 แล้ว ต้องหยิบปกติเป็นรายการถัดไปทันที) จึงไม่มีทางเกิดด่วนติดกันเกิน 4 ขณะมีปกติรอ
- `data-seq` = `dispatch_seq` ออกตอนหยิบครั้งแรกเท่านั้น (ครั้งลองซ้ำคงเลขเดิม) เพิ่มทีละ 1 ทั้งระบบ · `POST /api/test/reset` ตั้ง `last_dispatch_seq = 0` และ `urgent_streak = 0`
- `FIFO ในกลุ่มเดียวกัน`: `ORDER BY enqueue_order`

ตัวอย่าง (V9): หยุด Dispatcher → ส่งปกติ 10 + ด่วน 5 + ด่วน 5 → เปิด → ลำดับหยิบ = ด่วน×4 · ปกติ · ด่วน×4 · ปกติ · ด่วน×2 · ปกติ×… → `data-seq` ของด่วนทั้ง 10 รายการคือ 1–4, 6–9, 11–12 และปกติรายการที่ 1, 2, 3 ได้ 5, 10, 13

### 3.3 ลองซ้ำ 3 ครั้ง (G5)

Worker ที่หยิบรายการจะวน attempt ในที่เดียว (ไม่คืนเข้าคิว จึงไม่ปนกับ G4):

```
attempts = 1 ตอนหยิบ
ส่งคำขอ (timeout 60 s)
  สำเร็จ (200 + แปลงผ่าน) → คิดสถานะ บันทึกผล → จบ
  ล้มเหลว:
     บันทึก attempts และ error_message ลงแถว
     ถ้า attempts < 3: attempts += 1, รอ 300 ms, ส่งอีกครั้ง
     ถ้า attempts = 3: status = 'ERROR', original_status = 'ERROR', completed_at = now() → จบ (ไม่มีครั้งที่ 4)
```

- `data-attempts` = จำนวนครั้งที่ส่งจริง: ปกติ 1 · `fail2` 3 (สำเร็จครั้งที่ 3) · `poison` 3 และ `ERROR`
- ล้มเหลวของรายการหนึ่งไม่กระทบรายการอื่นในชุด (แต่ละรายการแยก worker/attempt)
- Worker ล้มกลางทาง: แถว `PROCESSING` ที่ไม่มีความเคลื่อนไหวเกิน 200 วินาที (> 3 × 60 + เผื่อ) ถูกเก็บกลับมาลองต่อด้วย attempts เดิม (ไม่เกิน 3)
- ผู้ใช้ส่งรูปที่ `ERROR` ใหม่ผ่าน `/submit` ได้เป็นรายการใหม่

### 3.4 เพดาน 429 (G6) ที่ Dispatcher

G6 ทำที่ขั้นรับ (3.1 ขั้น 7) เท่านั้น · P นับสถานะ `QUEUED` + `PROCESSING` ของรายการปกติจึงลดลงเองเมื่อ Dispatcher ทำงานเสร็จ · เมื่อ Dispatcher ถูกหยุด P จึงค้างเพื่อทดสอบ (V11) · ชุดด่วนที่ยังรับได้แม้ P = 200 · `telemetry-pending` = P เดียวกัน

| P + n | ผล | `Retry-After` |
|---|---|---|
| 199 · 200 | รับ | — |
| 201 – 208 | 429 | 60 |
| 209 – 216 | 429 | 120 |
| 230 | 429 | 240 |

### 3.5 สถานะ `up` / `down` ของ upstream (`/telemetry`)

ตาราง `upstream_stats` สร้างแถวของแต่ละ upstream จาก `X-Upstream` ที่ตอบกลับ (และแถวตั้งต้นจากการ resolve ชื่อ `mock-ai-0:8001` · `mock-ai-1:8002` ตอนเว็บเริ่ม) · `data-state="down"` เมื่อ (ก) คำขอล่าสุดที่ส่งไป upstream นี้ล้มเหลว หรือ (ข) upstream นี้ไม่มีคำตอบใน 30 วินาทีล่าสุดขณะที่ upstream อื่นมี · นอกนั้น `up` · `data-count` = จำนวนคำตอบที่ได้จาก upstream นี้ตั้งแต่ reset (รวมคำตอบ HTTP error)

### 3.6 การคำนวณรายงาน (G9–G11)

- วันของรายการ = วันที่ของ `created_at` ตามเขตเวลา Asia/Bangkok
- `total` = จำนวนรายการที่ได้สถานะสุดท้ายแล้ว (`OK + WARN + ALERT + INVALID + ERROR`) ใช้ `status` หลังการแก้ผล
- อัตราปกติเป็นจำนวนเต็มหน่วยหนึ่งส่วนสิบ: `d = ok + warn + alert` · ถ้า `d = 0` → `NA` · ไม่เช่นนั้น `tenths = floor((2000 × ok + d) / (2 × d))` (ปัดครึ่งขึ้น) · แสดง `tenths / 10` ทศนิยม 1 ตำแหน่ง (`750` → `75.0`)
- `data-alert = red` เมื่อ `tenths < 750` · `NA` → `none`
- CSV: `date,unit,total,ok,warn,alert,invalid,error,ok_rate` 1 แถวต่อ unit (`U1`, `U2`) ของวันที่เลือก · `ok_rate` เป็นข้อความเดียวกับ `data-ok-rate`

### 3.7 การแก้ผล (G8)

`POST /api/items/:id/override` `{status, reason}`: ต้อง role `reviewer` (อื่น → 403) · รายการต้องอยู่ในสถานะสุดท้าย (มิฉะนั้น 409) · `status ∈ {OK, WARN, ALERT, INVALID}` · `Array.from(reason.trim()).length >= 10` (ผิด → 422 แสดง `override-error`) · ธุรกรรมเดียว: INSERT `item_overrides(prev_status = status เดิม, new_status, reason, overridden_by, created_at)` แล้ว UPDATE `items.status` · `original_status` ไม่แตะ

---

## 4. ข้อกำหนดของเว็บเพื่อการตรวจ (ครบ 5 ส่วนตาม README)

### ส่วนที่ 1 · การเปิดระบบ

```bash
cd hw/app
cp .env.example .env
docker compose up -d --build
```

- หลังคำสั่งที่ 3 จบ `GET http://127.0.0.1:3430/api/health` ต้องตอบ 200 `{"status":"ok"}` ภายใน **600 วินาที** โดยไม่แก้ไฟล์ใด (ใช้ `healthcheck` ของ `db` และ `depends_on: condition: service_healthy` · migration และ seed บัญชีตอน `web` เริ่ม)
- `.env.example` (โหมดจำลอง): `AI_MODE=mock` · `ENABLE_TEST_API=1` · `TEST_KEY=hw-test-key` · `BUG_MODE=0` · `MOCK_DELAY_MS=200` · `STUDENT_TAG=hw-75b-7fhuqx` · เพิ่มเติมที่ทีมใช้เอง: `AI_BASE_URL=http://nginx:8080` · `AI_API_KEY=<ค่าสำหรับโหมดจำลอง>` · `AI_MODEL=shopsnap-vlm` · `DATABASE_URL` · `DISPATCH_CONCURRENCY=4`
- service ใน `docker-compose.yml`: **`web` · `db` · `nginx` · `mock-ai-0` · `mock-ai-1`** (ไม่มี service อื่น · Dispatcher ทำงานใน `web`)
- NGINX โหมดจำลอง: `least_conn` + Failover + รูปแบบล็อก `hw` (หัวข้อ 2.6) เขียน `hw/app/logs/nginx_access.log` (bind mount ออกนอก container)
- ชุดขนาด 30 รายการต้องได้สถานะสุดท้ายครบภายใน 60 วินาที

### ส่วนที่ 2 · บัญชีทดสอบ (รหัสผ่านทุกบัญชี `Hw-test-pass` · ใช้ได้เฉพาะโหมดจำลอง)

| ชื่อผู้ใช้ | บทบาท | หน่วยงาน | หน้าที่เข้าได้ |
|---|---|---|---|
| `staff1` | ผู้ส่งงาน (ร้านค้า A) | `U1` | `/submit` · `/results` (เฉพาะ `U1`) |
| `staff2` | ผู้ส่งงาน (ร้านค้า B) | `U2` | `/submit` · `/results` (เฉพาะ `U2`) |
| `reviewer1` | ผู้ตรวจทาน | ทุกหน่วยงาน | `/results` (ทุกหน่วย + แก้ผล) · `/report` |
| `admin1` | ผู้ดูแลระบบ | — | `/telemetry` อย่างเดียว |

เมทริกซ์สิทธิ์ (✓ เข้าได้ · ✗ ถูกพากลับ `/login` หรือ 403):

| บัญชี | `/submit` | `/results` | override | `/report` | `/telemetry` |
|---|---|---|---|---|---|
| `staff1` · `staff2` | ✓ | ✓ (หน่วยตัวเอง) | ✗ | ✗ | ✗ |
| `reviewer1` | ✗ | ✓ (ทุกหน่วย) | ✓ | ✓ | ✗ |
| `admin1` | ✗ | ✗ | ✗ | ✗ | ✓ |

(สิทธิ์ของ `reviewer1` กับ `/telemetry` โจทย์ไม่ได้ระบุ — ออกแบบให้ปิดตาม G12 ที่ให้เฉพาะผู้ดูแลระบบ)

### ส่วนที่ 3 · ตัวประมวลผลจำลองและ API สำหรับทดสอบ

- `mock-ai-0` · `mock-ai-1` ใช้ API contract เดียวกับฝั่ง GPU (หัวข้อ 2) · ผลมาจากชื่อไฟล์ `k<หมวด>_f<conf_pct>_d<L>` (มีข้อความต่อท้ายได้ เช่น `kA_f90_d100_a.jpg`) · ใช้เวลา `MOCK_DELAY_MS` ต่อรายการ
- ชื่อไฟล์มีคำว่า `poison` → HTTP 500 ทุกครั้ง · มีคำว่า `fail2` → 500 ใน 2 ครั้งแรก ครั้งที่ 3 ตอบปกติ
- API ทดสอบ (เปิดเมื่อ `ENABLE_TEST_API=1` · ต้องมี header `X-Test-Key: hw-test-key`):

| API | ผล |
|---|---|
| `POST /api/test/reset` | ล้างรายการ ผล รายงาน และสถิติ upstream · คงบัญชี · ตั้ง Dispatcher เป็นทำงาน · `data-seq` กลับเป็น 0 · `urgent_streak = 0` |
| `POST /api/test/dispatcher` `{"paused": true}` หรือ `{"paused": false}` | หยุดหรือเปิด Dispatcher (ใช้ทดสอบ G4 และ G6) |

### ส่วนที่ 4 · หน้าเว็บและ `data-testid`

| หน้า | เส้นทาง | `data-testid` |
|---|---|---|
| เข้าสู่ระบบ | `/login` | `login-username` · `login-password` · `login-submit` · `login-error` |
| ส่งงาน | `/submit` | `submit-files` (input type=file เลือกหลายไฟล์) · `submit-urgent` (checkbox) · `submit-send` · `submit-error` |
| ผล | `/results` | `result-row` (1 แถวต่อ 1 รายการ) · ในแถวมีปุ่ม `override-open` (เห็นเฉพาะผู้มีสิทธิ์) |
| แก้ผล | กล่องโต้ตอบ | `override-status` (select) · `override-reason` · `override-submit` · `override-error` |
| รายงานรายวัน | `/report` | `report-date` (input type=date) · `report-row` (1 แถวต่อ 1 หน่วยงาน) · `report-export-csv` |
| สถานะระบบ | `/telemetry` | `telemetry-pending` (จำนวนรายการปกติ `QUEUED` + `PROCESSING`) · `upstream-row` (1 แถวต่อ 1 upstream) |
| ทุกหน้า | — | `build-stamp` ท้ายหน้า แสดง `STUDENT_TAG` · `AI_MODE` · รหัส commit สั้น · เวลา UTC ของเซิร์ฟเวอร์ (โหมด GPU แสดง instance id ของ Vast.ai ด้วย) |

| องค์ประกอบ | แอตทริบิวต์ที่ต้องมี |
|---|---|
| `result-row` | `data-item` (ชื่อไฟล์) · `data-unit` · `data-urgent` (`true`/`false`) · `data-status` · `data-original-status` · `data-seq` (เลขลำดับที่ Dispatcher หยิบครั้งแรก เริ่ม 1 เพิ่มทีละ 1 ทั้งระบบ · ว่างเมื่อยังไม่ถูกหยิบ) · `data-attempts` (0–3) · `data-upstream` · `data-request-id` |
| `report-row` | `data-unit` · `data-ok-rate` (เช่น `90.0` หรือ `NA`) · `data-alert` (`red`/`none`) · `data-total` · `data-n-ok` · `data-n-warn` · `data-n-alert` · `data-n-invalid` · `data-n-error` |
| `upstream-row` | `data-upstream` (ค่าเดียวกับ `X-Upstream`) · `data-state` (`up`/`down` ตามหัวข้อ 3.5) · `data-count` (คำตอบจาก upstream นี้ตั้งแต่ reset) |

- `/results` แสดงทุกรายการที่ผู้ใช้เห็นได้ในหน้าเดียว **ไม่แบ่งหน้า** (≥ 300 แถว) รายการใหม่อยู่บน (`ORDER BY enqueue_order DESC`)
- `/report` เปิดมาเป็นวันนี้ตาม Asia/Bangkok · `total` = รายการที่ได้สถานะสุดท้ายแล้ว (`OK+WARN+ALERT+INVALID+ERROR`)
- คำขอที่ถูกปฏิเสธแสดงข้อความใน `submit-error` หรือ `override-error` และ **ไม่บันทึกรายการใดในชุดนั้น** · G6 ตอบ HTTP 429 พร้อม `Retry-After` ที่ API ส่งชุด (`POST /api/batches`) · ข้อผิดพลาด G1–G3 และ G2 ตอบ 422
- ผู้ใช้ที่ไม่มีสิทธิ์เข้าหน้าใดถูกพากลับ `/login` หรือได้ 403

### ส่วนที่ 5 · สิ่งที่ชุดทดสอบของผู้สอนตรวจ (หมวด V · 22 คะแนน · K14) และการออกแบบที่รองรับ

| รหัส | ทดสอบอะไร | กติกา | การออกแบบที่รองรับ |
|---|---|---|---|
| V1 | เปิดระบบ · `/api/health` · ล็อกอิน 4 บัญชี · รหัสผิดเข้าไม่ได้ · รายการปกติได้ `OK` | — | ส่วน 1–2 · ค่าตั้งต้น mock `kA_f90_d100` → `OK` |
| V2–V5 | ค่าขอบ 3 จุดของ R1 · R2 · R3 · R4 (ข้อละ 2) | R1–R4 | `classifyItemStatus` ใน `rules.ts` · S จาก header ไฟล์ (2 ข้อ 3.1) |
| V6 | ลำดับสถานะเมื่อชนกัน | G7 | ตารางตัดสินรวมใน REQUIREMENTS 2.2 |
| V7 | ชุด 30 และ 31 · ไฟล์พอดี 5 MB และเกิน | G1 · G2 | 3.1 ขั้น 2–3 |
| V8 | ชุดด่วน 5 รับ · 6 ปฏิเสธ · `data-urgent` | G3 | 3.1 ขั้น 4 |
| V9 | หยุด Dispatcher → ปกติ 10 · ด่วน 5 + 5 → เปิด → ตรวจ `data-seq` | G4 | 3.2 |
| V10 | `fail2` · `poison` · รายการอื่นในชุดได้ผลครบ | G5 | 3.3 |
| V11 | หยุด Dispatcher → ค้าง 200 รับ · ที่ 201 ได้ 429 + `Retry-After: 60` · ชุดด่วนยังรับ | G6 | 3.1 ขั้น 7 · 3.4 |
| V12 | สิทธิ์แก้ผล · เหตุผล 9/10/11 · สถานะเดิมยังอยู่ | G8 | 3.7 |
| V13 | อัตราปกติ · สีแดง 3 จุด · ไม่นับ `INVALID` · เปลี่ยนตามการแก้ผล · CSV | G9–G11 | 3.6 |
| V14 | `staff2` ไม่เห็น `U1` · `admin1` ส่ง/แก้ไม่ได้ · `staff1` เปิด `/telemetry` ไม่ได้ | G12 | เมทริกซ์สิทธิ์ ส่วน 2 |
| V15 | ส่ง 30 รายการ → `upstream-row` 2 แถว `data-count` > 0 ทั้งคู่ · `nginx_access.log` มี upstream 2 ที่อยู่ | — | `least_conn` + 3.5 |
| V16 | `docker compose stop mock-ai-1` → รอ 10 วินาที → ส่ง 20 รายการ → ไม่มี `ERROR` | — | Passive Failover (`proxy_next_upstream error timeout non_idempotent`) |
| V17 | เปิด `BUG_MODE=1` แล้วชุดทดสอบไม่ผ่านอย่างน้อย 3 กติกาใน R1–R4 · G3–G6 | — | [BUGS-SECRET.md](BUGS-SECRET.md) |

### 4.1 `BUG_MODE`

`BUG_MODE=0` (ค่าเริ่มต้น) ทุกกติกาถูกต้อง · `BUG_MODE=1` เปิดการเบี่ยงเบนที่ค่าขอบ 3 กติกา (ระบุใน BUGS-SECRET.md) โดยแก้ที่ `rules.ts` และจุดตรวจ G6 เท่านั้น · ไม่มีผลกับ `/api/health`
