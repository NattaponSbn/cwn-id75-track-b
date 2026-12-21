"""Prompt ชุดเดียวของแทร็ก B (ShopSnap · tag hw-75b-7fhuqx) ใช้ทั้ง Baseline · โมเดลที่เทรน · Serving benchmark.

ตาม ref/docs/DESIGN.md §2.2: system prompt + user (image_url data URL + USER_TEXT) · temperature=0 · max_tokens=160.
CLI: python -m ai.common.prompt --labels results/train/labels.json [--out results/train/prompt.md]
"""
from __future__ import annotations

import argparse
import base64
import json
import sys

FIELDS = ("category", "gender", "colour")
USER_TEXT = "Label this product image."
MAX_TOKENS = 160
TEMPERATURE = 0


def _values(labels: dict, key: str) -> list[str]:
    vals = labels.get(key)
    if not vals:
        raise ValueError(f"labels.json ไม่มีค่าของ '{key}'")
    return [str(v) for v in vals]


def build_system_prompt(labels: dict) -> str:
    """labels = {'category': [...], 'gender': [...], 'colour': [...]} (ลำดับตามที่ให้มา · ไม่เรียงใหม่)."""
    lists = {k: json.dumps(_values(labels, k), ensure_ascii=False) for k in FIELDS}
    return (
        "You label fashion product photos. Reply with ONE JSON object only, "
        "keys in this order: category, gender, colour, description. "
        f"category must be one of {lists['category']}; "
        f"gender one of {lists['gender']}; "
        f"colour one of {lists['colour']}; "
        "description is one English sentence about the product."
    )


def image_to_data_url(data: bytes, mime: str = "image/jpeg") -> str:
    return f"data:{mime};base64,{base64.b64encode(data).decode('ascii')}"


def build_messages(system_prompt: str, data_url: str) -> list[dict]:
    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": [
            {"type": "image_url", "image_url": {"url": data_url}},
            {"type": "text", "text": USER_TEXT},
        ]},
    ]


def build_body(model: str, system_prompt: str, data_url: str, stream: bool = False) -> dict:
    """body chat/completions ชุดเดียวกันทุกที่ (stream=True เพิ่ม stream_options.include_usage)."""
    body = {
        "model": model,
        "temperature": TEMPERATURE,
        "max_tokens": MAX_TOKENS,
        "stream": stream,
        "logprobs": True,
        "top_logprobs": 1,
        "messages": build_messages(system_prompt, data_url),
    }
    if stream:
        body["stream_options"] = {"include_usage": True}
    return body


def prompt_markdown(labels: dict) -> str:
    return (
        "# Prompt (Baseline · โมเดลที่เทรน · Serving benchmark ใช้ชุดเดียวกัน)\n\n"
        f"- temperature = {TEMPERATURE} · max_tokens = {MAX_TOKENS} · logprobs = true · top_logprobs = 1\n\n"
        "## system\n\n```text\n" + build_system_prompt(labels) + "\n```\n\n"
        "## user\n\n```json\n"
        + json.dumps([
            {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,<...>"}},
            {"type": "text", "text": USER_TEXT},
        ], indent=2)
        + "\n```\n"
    )


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--labels", required=True)
    ap.add_argument("--out", help="เขียน prompt.md (ไม่ระบุ = พิมพ์ system prompt)")
    a = ap.parse_args(argv)
    with open(a.labels, encoding="utf-8") as f:
        labels = json.load(f)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(prompt_markdown(labels))
    else:
        print(build_system_prompt(labels))
    return 0


if __name__ == "__main__":
    sys.exit(main())
