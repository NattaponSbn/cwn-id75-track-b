"""ShopSnap mock upstream (mock-ai-0 / mock-ai-1) · contract = DESIGN §2.1–§2.5.

OpenAI Chat Completions แบบเดียวกับ vLLM:
  POST /v1/chat/completions  + Authorization: Bearer <AI_API_KEY>  (ไม่มี/ผิด → 401)
  GET  /v1/models            + Bearer เช่นกัน
  GET  /health               (ไม่ต้องใช้ key · ใช้ตรวจ container)

ผลมาจากชื่อไฟล์ใน header `X-Item-Filename` (encodeURIComponent) ตัดไดเรกทอรีและนามสกุลแล้ว:
  (1) มี `poison` → 500 ทุกครั้ง
  (2) มี `fail2` และ attempt ∈ {1,2} → 500 · attempt จาก `X-Item-Attempt` (สำรอง `X-Attempt`;
      ถ้าไม่มีทั้งคู่ นับเองต่อ `X-Item-Id` ภายในเซิร์ฟเวอร์นี้)
  (3) ตรง ^k([ACFP])_f(\\d{1,3})_d(\\d{1,4}) และ f ≤ 100 → ใช้ค่านั้น
  (4) นอกนั้น kA_f90_d100
ไม่มี header ชื่อไฟล์ → สำรองอ่านจาก text ของ user message รูปแบบ `filename: <ชื่อ>`.

logprobs: token แรกของค่า category มี logprob = ln((f + 0.5)/100) (f < 100) หรือ 0.0 (f = 100) ·
token อื่นทั้งหมด 0.0 → ⌊exp(Σ)×100⌋ = f พอดี · description ยาว L ตัวอักษรพอดี (trim แล้วไม่หด).
ไม่อ่านพิกเซลภาพ · ไม่คิดสถานะ (สถานะคิดที่เว็บ) · หน่วง MOCK_DELAY_MS ต่อคำขอ.
"""
import asyncio
import json
import math
import os
import re
import socket
import time
import uuid
from collections import defaultdict
from typing import Optional
from urllib.parse import unquote

from fastapi import FastAPI, Header, Request
from fastapi.responses import JSONResponse

NAME_RE = re.compile(r"^k([ACFP])_f(\d{1,3})_d(\d{1,4})")
TEXT_NAME_RE = re.compile(r"filename\s*[:=]\s*(\S+)", re.IGNORECASE)
CATEGORIES = {"A": "Apparel", "C": "Accessories", "F": "Footwear", "P": "Personal Care"}
DEFAULT_SPEC = ("A", 90, 100)  # kA_f90_d100
GENDER = "Unisex"
COLOUR = "Black"
DESC_BASE = "A black unisex product shown on a plain background for the ShopSnap catalogue "
DEFAULT_MODEL = "shopsnap-vlm"
PROMPT_TOKENS = 280  # ค่าคงที่จำลอง (ไม่ได้นับจริง)

app = FastAPI(title="ShopSnap mock-ai")

# attempt counter per X-Item-Id — ใช้เฉพาะเมื่อ web ไม่ส่ง header attempt
_seen_attempts: "defaultdict[str, int]" = defaultdict(int)


def server_id() -> str:
    return os.environ.get("SERVER_ID") or socket.gethostname()


def api_key() -> str:
    return os.environ.get("AI_API_KEY", "")


def model_name() -> str:
    return os.environ.get("AI_MODEL") or DEFAULT_MODEL


def delay_seconds() -> float:
    try:
        return max(0.0, float(os.environ.get("MOCK_DELAY_MS", "200")) / 1000.0)
    except ValueError:
        return 0.2


def authorized(authorization: Optional[str]) -> bool:
    key = api_key()
    return bool(key) and authorization == f"Bearer {key}"


def stem(filename: Optional[str]) -> str:
    """decode URI → ตัดไดเรกทอรี → ตัดนามสกุลสุดท้าย"""
    name = unquote(filename or "").replace("\\", "/").rsplit("/", 1)[-1]
    if "." in name[1:]:
        name = name.rsplit(".", 1)[0]
    return name


def parse_spec(name: str) -> tuple:
    """คืน (category, conf_pct, L) จากชื่อไฟล์ (stem) · ไม่ตรง/เกินช่วง → kA_f90_d100"""
    m = NAME_RE.match(name)
    if m:
        f, d = int(m.group(2)), int(m.group(3))
        if 0 <= f <= 100:
            return CATEGORIES[m.group(1)], f, d
    k, f, d = DEFAULT_SPEC
    return CATEGORIES[k], f, d


def parse_attempt(value: Optional[str]) -> Optional[int]:
    try:
        return int(value) if value not in (None, "") else None
    except ValueError:
        return None


def filename_from_body(body: dict) -> Optional[str]:
    """สำรอง: หา `filename: <ชื่อ>` ใน text ของ user message"""
    for msg in body.get("messages") or []:
        if not isinstance(msg, dict) or msg.get("role") != "user":
            continue
        content = msg.get("content")
        parts = [content] if isinstance(content, str) else content if isinstance(content, list) else []
        for part in parts:
            text = part if isinstance(part, str) else part.get("text") if isinstance(part, dict) else None
            if isinstance(text, str):
                m = TEXT_NAME_RE.search(text)
                if m:
                    return m.group(1)
    return None


def make_description(length: int) -> str:
    """ยาว length ตัวอักษรพอดี · ตัวแรกเป็นตัวอักษร ตัวท้ายเป็น '.' (length=1 → 'A')"""
    if length <= 0:
        return ""
    if length == 1:
        return "A"
    reps = length // len(DESC_BASE) + 1
    body = (DESC_BASE * reps)[: length - 1]
    return body + "."


def chunk(s: str, size: int = 4) -> list:
    return [s[i : i + size] for i in range(0, len(s), size)] or []


def build_completion(category: str, conf_pct: int, length: int) -> tuple:
    """คืน (content, logprobs.content) · ต่อ token ทั้งหมด == content พอดี"""
    description = make_description(length)
    obj = {"category": category, "gender": GENDER, "colour": COLOUR, "description": description}
    content = json.dumps(obj, ensure_ascii=False)  # separators ", " / ": " → ตรง regex ของเว็บ

    prefix = '{"category": "'
    assert content.startswith(prefix + category + '"')
    rest = content[len(prefix) + len(category) :]

    first_lp = 0.0 if conf_pct >= 100 else math.log((conf_pct + 0.5) / 100.0)
    tokens = [{"token": '{"', "logprob": 0.0}, {"token": "category", "logprob": 0.0}, {"token": '": "', "logprob": 0.0}]
    for i, t in enumerate(chunk(category, 4)):
        tokens.append({"token": t, "logprob": first_lp if i == 0 else 0.0})
    for t in chunk(rest, 4):
        tokens.append({"token": t, "logprob": 0.0})
    for t in tokens:
        t["top_logprobs"] = [{"token": t["token"], "logprob": t["logprob"]}]
    assert "".join(t["token"] for t in tokens) == content
    return content, tokens


def error(status: int, msg: str, kind: str = "mock_error") -> JSONResponse:
    return JSONResponse(
        status_code=status,
        content={"error": {"message": msg, "type": kind, "code": status}, "server": server_id()},
    )


@app.get("/health")
async def health():
    return {"status": "ok", "server": server_id()}


@app.get("/v1/models")
async def models(authorization: Optional[str] = Header(default=None)):
    if not authorized(authorization):
        return error(401, "unauthorized", "authentication_error")
    return {
        "object": "list",
        "data": [{"id": model_name(), "object": "model", "created": 0, "owned_by": "shopsnap-mock"}],
        "server": server_id(),
    }


@app.post("/v1/chat/completions")
async def chat_completions(
    request: Request,
    authorization: Optional[str] = Header(default=None),
    x_item_id: Optional[str] = Header(default=None),
    x_item_filename: Optional[str] = Header(default=None),
    x_item_attempt: Optional[str] = Header(default=None),
    x_attempt: Optional[str] = Header(default=None),
):
    if not authorized(authorization):
        return error(401, "unauthorized", "authentication_error")

    try:
        body = await request.json()
    except Exception:
        body = None
    if not isinstance(body, dict):
        return error(400, "body must be a JSON object", "invalid_request_error")

    await asyncio.sleep(delay_seconds())

    name = stem(x_item_filename if x_item_filename else filename_from_body(body))

    attempt = parse_attempt(x_item_attempt)
    if attempt is None:
        attempt = parse_attempt(x_attempt)
    if attempt is None:
        key = x_item_id or name
        _seen_attempts[key] += 1
        attempt = _seen_attempts[key]

    if "poison" in name:
        return error(500, "mock poison")
    if "fail2" in name and attempt in (1, 2):
        return error(500, "mock fail2")

    category, conf_pct, length = parse_spec(name)
    content, lp_tokens = build_completion(category, conf_pct, length)
    completion_tokens = len(lp_tokens)
    return {
        "id": f"chatcmpl-{uuid.uuid4().hex}",
        "object": "chat.completion",
        "created": int(time.time()),
        "model": body.get("model") or model_name(),
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": content},
                "logprobs": {"content": lp_tokens},
                "finish_reason": "stop",
            }
        ],
        "usage": {
            "prompt_tokens": PROMPT_TOKENS,
            "completion_tokens": completion_tokens,
            "total_tokens": PROMPT_TOKENS + completion_tokens,
        },
        "server": server_id(),
    }
