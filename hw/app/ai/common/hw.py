"""ค่ากลางและตรรกะร่วมของฝั่ง AI (ShopSnap · โจทย์ 4 · แทร็ก B · Qwen/Qwen3-VL-2B-Instruct + LoRA บน vLLM).

- TAG / NONCE / SEED / order(ids) ตาม spec/README.md 'ค่าที่ได้จาก nonce'
- utc_ms() เวลา UTC ISO 8601 ละเอียดมิลลิวินาที (เช่น 2026-12-20T08:15:30.123Z)
- parse_model_text / conf_pct_from_logprobs / answer_from_raw ตาม 04_shopsnap.md §4 และกติกากลาง (conf จาก logprobs)
  ตรรกะเดียวกับ web/lib/dispatcher.ts (parseAnswer · confFromLogprobs)
- status_of(answer, short_side) R1–R4 + G7 ตรงกับ web/lib/rules.ts classifyItemStatus (BUG_MODE=0) · answer=None → ERROR
- metrics(preds, truth) ตาม 04_shopsnap.md §6 (acc_category · acc_gender · acc_colour · acc_mean)

raw ของ 1 คำขอ = {"text": str, "logprobs": [{"token": str, "logprob": float}, ...], "completion_tokens": int}
  * logprobs ที่ commit ลงไฟล์ผล = เฉพาะ token ที่ประกอบเป็นค่าของช่อง category (spec README schema แทร็ก B)
    ใช้ build_raw(text, full_logprobs, completion_tokens) ตัดจาก logprobs เต็มของ stream ให้
  * answer_from_raw รับได้ทั้ง logprobs เต็ม (token ต่อกันมี "category": "...") และแบบตัดแล้ว

CLI:
  python -m ai.common.hw order   --manifest hidden_eval/manifest.csv [--head 10]
  python -m ai.common.hw metrics --pred results/train/val_predictions.jsonl [--model trained]
  python -m ai.common.hw check   --pred results/quality/predictions.jsonl    # answer คำนวณซ้ำจาก raw ได้ตรง (K9)
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import re
import sys
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction
from typing import Any, Iterable, Mapping, Sequence

TAG = "hw-75b-7fhuqx"
NONCE = "7fhuqxvpywzk"
SEED = int(hashlib.sha256(NONCE.encode()).hexdigest()[:8], 16)  # = 3656741202

BASE_MODEL = "Qwen/Qwen3-VL-2B-Instruct"
FIELDS = ("category", "gender", "colour")  # ช่องที่วัดคุณภาพ · category = ช่องคำตอบหลัก
TEXT_FIELDS = ("category", "gender", "colour", "description")  # ลำดับช่องใน raw.text
TRUTH_ALIASES = {"category": ("category", "masterCategory"), "gender": ("gender",), "colour": ("colour", "baseColour")}

# ---- R1–R4 + G7 (ค่าเดียวกับ web/lib/rules.ts) ----
STATUS_RANK = {"OK": 0, "WARN": 1, "ALERT": 2, "INVALID": 3}  # G7: INVALID > ALERT > WARN > OK
CONF_OK_MIN = 80
CONF_WARN_MIN = 50
DESC_LEN_MIN = 20
DESC_LEN_MAX = 200
DESC_LEN_STORE_MAX = 2000  # ช่วงค่าของ desc_len ใน schema (0–2000) · ไม่ใช่กติกา
LABEL_CHECK_CATEGORY = "Personal Care"
MIN_SHORT_SIDE_PX = 50

# เหมือน CATEGORY_VALUE_RE ใน web/lib/dispatcher.ts
CATEGORY_VALUE_RE = re.compile(r'"category"\s*:\s*"([^"]*)"')


def order(ids: Iterable) -> list:
    """ORDER = sorted(IDS, key=sha256(f'{NONCE}:{i}'))."""
    return sorted(ids, key=lambda i: hashlib.sha256(f"{NONCE}:{i}".encode()).hexdigest())


def utc_ms(dt: datetime | None = None) -> str:
    """เวลา UTC รูปแบบ '2026-12-20T08:15:30.123Z'."""
    dt = (dt or datetime.now(timezone.utc)).astimezone(timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%S.") + f"{dt.microsecond // 1000:03d}Z"


# ---------------------------------------------------------------------------
# คำตอบของโมเดล → answer
# ---------------------------------------------------------------------------

def parse_model_text(text: Any) -> dict | None:
    """raw.text → {'category','gender','colour','description'} (ตัดช่องว่างหัวท้ายแล้ว) · None เมื่อไม่ใช่ JSON 1 ก้อน
    ที่มีทั้ง 4 ช่องเป็น string (ตรงกับ parseAnswer ของเว็บ: ไม่ลอก code fence ไม่เดาข้อความรอบ ๆ)."""
    if not isinstance(text, str):
        return None
    try:
        obj = json.loads(text.strip())
    except (ValueError, RecursionError):
        return None
    if not isinstance(obj, dict):
        return None
    out = {}
    for k in TEXT_FIELDS:
        v = obj.get(k)
        if not isinstance(v, str):
            return None
        out[k] = v.strip()
    return out


def _tokens(logprobs: Any) -> list[dict] | None:
    """ตรวจรูปแบบ [{token:str, logprob:finite number}] · None เมื่อว่างหรือผิดรูป."""
    if not isinstance(logprobs, (list, tuple)) or not logprobs:
        return None
    out = []
    for t in logprobs:
        if not isinstance(t, Mapping):
            return None
        tok, lp = t.get("token"), t.get("logprob")
        if not isinstance(tok, str) or isinstance(lp, bool) or not isinstance(lp, (int, float)) or not math.isfinite(lp):
            return None
        out.append({"token": tok, "logprob": float(lp)})
    return out


def category_logprobs(logprobs: Any) -> list[dict] | None:
    """จาก logprobs เต็มของคำตอบ: ต่อ token ด้วย offset สะสม หา [vs,ve) ของค่า category ด้วย CATEGORY_VALUE_RE
    แล้วคืนทุก token ที่ช่วง [start,end) ทับ [vs,ve) · None เมื่อหาไม่ได้หรือค่าเป็นสตริงว่าง."""
    toks = _tokens(logprobs)
    if toks is None:
        return None
    joined, spans = "", []
    for t in toks:
        start = len(joined)
        joined += t["token"]
        spans.append((start, len(joined), t))
    m = CATEGORY_VALUE_RE.search(joined)
    if not m:
        return None
    vs, ve = m.start(1), m.end(1)
    if ve <= vs:
        return None
    used = [t for (s, e, t) in spans if s < ve and e > vs]
    return used or None


def _pct(logprobs: Sequence[Mapping]) -> int:
    """⌊exp(Σ logprob) × 100⌋ clamp 0–100 (+1e-9 กัน exp(0)*100 = 99.999… เหมือนเว็บ)."""
    pct = math.floor(math.exp(sum(t["logprob"] for t in logprobs)) * 100 + 1e-9)
    return min(100, max(0, pct))


def _norm_value_piece(s: str) -> str:
    return s.strip().strip('",:').strip()


def conf_pct_from_logprobs(logprobs: Any, text: str | None = None) -> int | None:
    """conf_pct = ⌊exp(ผลรวม logprob ของ token ที่ประกอบเป็นค่าของช่อง category) × 100⌋ (0–100).

    - logprobs เต็ม (ต่อกันแล้วมี '"category": "..."'): เลือก token ที่ทับช่วงค่าด้วย offset สะสม (category_logprobs)
    - logprobs ที่ตัดเหลือเฉพาะค่า category แล้ว (แบบที่เก็บใน raw): รวมทุก token · ถ้าให้ text มา จะตรวจว่า
      ข้อความของ token ที่ต่อกันมีค่า category ใน text อยู่ครบ ไม่ครบ → None
    คืน None เมื่อคำนวณไม่ได้ (ไม่มี logprobs / หา category ไม่เจอ) → ผู้เรียกถือเป็นคำตอบเสีย (ERROR ตาม G5).
    """
    toks = _tokens(logprobs)
    if toks is None:
        return None
    used = category_logprobs(toks)
    if used is not None:
        return _pct(used)
    joined = "".join(t["token"] for t in toks)
    if CATEGORY_VALUE_RE.search(joined):  # มีช่อง category แต่ค่าว่าง
        return None
    if text is not None:
        parsed = parse_model_text(text)
        m = CATEGORY_VALUE_RE.search(text) if isinstance(text, str) else None
        value = m.group(1) if m else (parsed or {}).get("category")
        if not value or _norm_value_piece(value) not in joined:
            return None
    return _pct(toks)


def answer_from_raw(raw: Any) -> dict | None:
    """raw={text, logprobs, completion_tokens} → {category, gender, colour, conf_pct, desc_len} · None เมื่อ
    text แปลงเป็น JSON ตามรูปแบบไม่ได้ หรือคำนวณ conf_pct จาก logprobs ไม่ได้."""
    if not isinstance(raw, Mapping):
        return None
    text = raw.get("text")
    parsed = parse_model_text(text)
    if parsed is None:
        return None
    conf = conf_pct_from_logprobs(raw.get("logprobs"), text)
    if conf is None:
        return None
    return {
        "category": parsed["category"],
        "gender": parsed["gender"],
        "colour": parsed["colour"],
        "conf_pct": conf,
        "desc_len": min(DESC_LEN_STORE_MAX, len(parsed["description"])),  # Python str = Unicode code point
    }


def build_raw(text: str, logprobs: Any, completion_tokens: int | None) -> dict:
    """raw สำหรับบันทึกลงไฟล์ผล: logprobs เหลือเฉพาะ token ของค่า category (ว่าง [] ถ้าหาไม่เจอ)."""
    used = category_logprobs(logprobs) or []
    ct = completion_tokens if isinstance(completion_tokens, int) and not isinstance(completion_tokens, bool) else None
    return {"text": text if isinstance(text, str) else "", "logprobs": used, "completion_tokens": ct}


def collect_stream(chunks: Iterable[Mapping]) -> tuple[str, list[dict], int | None]:
    """รวม chunk ของ chat/completions แบบ stream (dict ที่ json.loads แล้ว ไม่รวม '[DONE]')
    → (text, logprobs เต็ม [{token,logprob}], usage.completion_tokens หรือ None)."""
    text, lps, ct = [], [], None
    for ch in chunks:
        usage = ch.get("usage") if isinstance(ch, Mapping) else None
        if isinstance(usage, Mapping) and isinstance(usage.get("completion_tokens"), int):
            ct = usage["completion_tokens"]
        for c in (ch.get("choices") or []) if isinstance(ch, Mapping) else []:
            delta = c.get("delta") or {}
            if isinstance(delta.get("content"), str):
                text.append(delta["content"])
            content = (c.get("logprobs") or {}).get("content") or []
            for t in content:
                if isinstance(t, Mapping) and "token" in t and "logprob" in t:
                    lps.append({"token": t["token"], "logprob": t["logprob"]})
    return "".join(text), lps, ct


def ttft_ms(t_start: float, t_first: float) -> float:
    """t_* เป็นวินาที (time.perf_counter / time.time) → มิลลิวินาที."""
    return (t_first - t_start) * 1000.0


def speed_tps(completion_tokens: int, t_first: float, t_end: float) -> float:
    """(completion_tokens − 1) ÷ max(t_end − t_first, 0.001) · t_* เป็นวินาที."""
    return (completion_tokens - 1) / max(t_end - t_first, 0.001)


# ---------------------------------------------------------------------------
# สถานะ R1–R4 + G7
# ---------------------------------------------------------------------------

def _worse(a: str, b: str) -> str:
    return a if STATUS_RANK[a] >= STATUS_RANK[b] else b


def status_of(answer: Mapping | None, short_side: Any) -> str:
    """OK/WARN/ALERT/INVALID/ERROR — ตรงกับ classifyItemStatus ใน web/lib/rules.ts (BUG_MODE=0).
    answer=None → ERROR (G5) · short_side ไม่ทราบ/ไม่ใช่ตัวเลข → INVALID (fail closed เหมือนเว็บ)."""
    if answer is None:
        return "ERROR"
    try:
        s_side = float(short_side)
    except (TypeError, ValueError):
        return "INVALID"
    if isinstance(short_side, bool) or not math.isfinite(s_side) or s_side < MIN_SHORT_SIDE_PX:  # R4
        return "INVALID"
    conf = answer.get("conf_pct")
    desc_len = answer.get("desc_len")
    conf = conf if isinstance(conf, (int, float)) and not isinstance(conf, bool) else float("nan")
    desc_len = desc_len if isinstance(desc_len, (int, float)) and not isinstance(desc_len, bool) else float("nan")
    # R1 (NaN → ALERT เหมือนการเทียบใน JS)
    s = "OK" if conf >= CONF_OK_MIN else "WARN" if conf >= CONF_WARN_MIN else "ALERT"
    # R2 (NaN ไม่เข้าเงื่อนไข เหมือน JS)
    if desc_len < DESC_LEN_MIN or desc_len > DESC_LEN_MAX:
        s = _worse(s, "WARN")
    # R3
    if str(answer.get("category") or "").strip().lower() == LABEL_CHECK_CATEGORY.lower():
        s = _worse(s, "WARN")
    return s


# ---------------------------------------------------------------------------
# ตัวชี้วัด (04_shopsnap.md §6)
# ---------------------------------------------------------------------------

def round1(x: Fraction | Decimal | int | float | None) -> float | None:
    """ปัดครึ่งขึ้นทศนิยม 1 ตำแหน่ง (คิดแบบแม่นตรงด้วย Fraction/Decimal)."""
    if x is None:
        return None
    if isinstance(x, Fraction):
        d = Decimal(x.numerator) / Decimal(x.denominator)
    else:
        d = Decimal(str(x)) if isinstance(x, float) else Decimal(x)
    return float(d.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def _norm(v: Any) -> str | None:
    return v.strip().casefold() if isinstance(v, str) else None


def _truth_value(truth: Mapping, field: str) -> Any:
    for k in TRUTH_ALIASES[field]:
        if k in truth:
            return truth[k]
    return None


def _answer_of(p: Any) -> Mapping | None:
    """รับได้ทั้งแถว predictions ({'answer': ...}) และ answer ตรง ๆ (dict หรือ None)."""
    if isinstance(p, Mapping) and "answer" in p:
        p = p["answer"]
    return p if isinstance(p, Mapping) else None


def _pairs(preds: Any, truth: Any) -> list[tuple[Mapping | None, Mapping]]:
    if truth is None:  # แถวที่มีทั้ง answer และ truth (เช่น val_predictions.jsonl)
        return [(_answer_of(r), r["truth"]) for r in preds]
    if isinstance(truth, Mapping):  # {id: truth} · ชุดที่วัด = ทุก id ใน truth (ไม่มีคำทำนาย = ผิดทุกช่อง)
        if isinstance(preds, Mapping):
            by_id = dict(preds)
        else:
            by_id = {str(r["id"]): r for r in preds}
        return [(_answer_of(by_id.get(i, by_id.get(str(i)))), t) for i, t in truth.items()]
    preds, truth = list(preds), list(truth)
    if len(preds) != len(truth):
        raise ValueError(f"preds ({len(preds)}) กับ truth ({len(truth)}) จำนวนไม่เท่ากัน")
    return [(_answer_of(p), t) for p, t in zip(preds, truth)]


def metrics(preds: Any, truth: Any = None) -> dict:
    """{'acc_category','acc_gender','acc_colour','acc_mean'} (ปัดครึ่งขึ้น 1 ตำแหน่ง · acc_mean คิดจากค่าไม่ปัด).

    รูปแบบที่รับ:
      metrics(rows)                       rows มี 'answer' และ 'truth'
      metrics(preds_list, truth_list)     เรียงคู่กัน · สมาชิก preds เป็นแถว ({'answer':..}) หรือ answer ตรง ๆ
      metrics(preds, {id: truth})         preds เป็น {id: answer/แถว} หรือ list ของแถวที่มี 'id'
    truth ใช้ช่อง category/gender/colour (หรือ masterCategory/baseColour) · answer=None นับผิดทุกช่อง ·
    เทียบไม่สนตัวพิมพ์เล็กใหญ่หลัง trim · M = 0 → ทุกค่าเป็น None.
    """
    pairs = _pairs(preds, truth)
    m = len(pairs)
    if m == 0:
        return {"acc_category": None, "acc_gender": None, "acc_colour": None, "acc_mean": None}
    hits = {f: 0 for f in FIELDS}
    for ans, t in pairs:
        if ans is None:
            continue
        for f in FIELDS:
            a, b = _norm(ans.get(f)), _norm(_truth_value(t, f))
            if a is not None and b is not None and a == b:
                hits[f] += 1
    acc = {f: Fraction(hits[f] * 100, m) for f in FIELDS}
    out = {f"acc_{f}": round1(acc[f]) for f in FIELDS}
    out["acc_mean"] = round1(sum(acc.values(), Fraction(0)) / 3)
    return out


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _read_jsonl(path: str) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def _cli(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m ai.common.hw", description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_o = sub.add_parser("order", help="พิมพ์ ORDER ของ id ใน manifest.csv")
    p_o.add_argument("--manifest", required=True)
    p_o.add_argument("--head", type=int, default=0)
    p_m = sub.add_parser("metrics", help="ตัวชี้วัดจาก jsonl ที่มี answer+truth")
    p_m.add_argument("--pred", required=True)
    p_m.add_argument("--model", default=None, help="กรองเฉพาะ model นี้ (baseline/trained)")
    p_c = sub.add_parser("check", help="ตรวจ answer == answer_from_raw(raw) และ tag ทุกบรรทัด")
    p_c.add_argument("--pred", required=True)
    a = ap.parse_args(argv)

    if a.cmd == "order":
        with open(a.manifest, newline="", encoding="utf-8") as f:
            ids = [r["id"] for r in csv.DictReader(f)]
        ids = order(ids)
        for i in ids[: a.head] if a.head else ids:
            print(i)
        return 0
    rows = _read_jsonl(a.pred)
    if a.cmd == "metrics":
        if a.model:
            rows = [r for r in rows if r.get("model") == a.model]
        out = {"tag": TAG, "n": len(rows), **metrics(rows)}
        print(json.dumps(out, ensure_ascii=False))
        return 0
    bad = 0
    for n, r in enumerate(rows, 1):
        exp = answer_from_raw(r.get("raw")) if r.get("raw") is not None else None
        if r.get("tag") != TAG or exp != r.get("answer"):
            bad += 1
            print(f"line {n} id={r.get('id')}: answer={r.get('answer')} recomputed={exp} tag={r.get('tag')}",
                  file=sys.stderr)
    print(json.dumps({"tag": TAG, "n": len(rows), "mismatch": bad}))
    return 1 if bad else 0


__all__ = [
    "TAG", "NONCE", "SEED", "BASE_MODEL", "FIELDS", "TEXT_FIELDS", "STATUS_RANK",
    "CONF_OK_MIN", "CONF_WARN_MIN", "DESC_LEN_MIN", "DESC_LEN_MAX", "DESC_LEN_STORE_MAX",
    "LABEL_CHECK_CATEGORY", "MIN_SHORT_SIDE_PX", "CATEGORY_VALUE_RE",
    "order", "utc_ms", "parse_model_text", "category_logprobs", "conf_pct_from_logprobs",
    "answer_from_raw", "build_raw", "collect_stream", "ttft_ms", "speed_tps",
    "status_of", "round1", "metrics",
]

if __name__ == "__main__":
    sys.exit(_cli())
