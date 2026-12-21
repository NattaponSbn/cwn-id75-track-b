#!/usr/bin/env python3
"""Compare ShopSnap R1–R4/G7 status boundaries in AI and web rules."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ai.common.hw import status_of  # noqa: E402


def _facts(conf: int = 90, desc_len: int = 100, category: str = "Apparel", short_side: int = 60) -> dict:
    return {
        "answer": {"conf_pct": conf, "desc_len": desc_len, "category": category},
        "short_side": short_side,
    }


# Spec 04_shopsnap.md §5: each numeric boundary has below/at/above cases;
# the final cases cover R3 and G7 precedence. Keep these human-readable.
CASES = [
    ("R1 conf 80 - 1", _facts(conf=79), "WARN"),
    ("R1 conf 80", _facts(conf=80), "OK"),
    ("R1 conf 80 + 1", _facts(conf=81), "OK"),
    ("R1 conf 50 - 1", _facts(conf=49), "ALERT"),
    ("R1 conf 50", _facts(conf=50), "WARN"),
    ("R1 conf 50 + 1", _facts(conf=51), "WARN"),
    ("R2 desc 20 - 1", _facts(desc_len=19), "WARN"),
    ("R2 desc 20", _facts(desc_len=20), "OK"),
    ("R2 desc 20 + 1", _facts(desc_len=21), "OK"),
    ("R2 desc 200 - 1", _facts(desc_len=199), "OK"),
    ("R2 desc 200", _facts(desc_len=200), "OK"),
    ("R2 desc 200 + 1", _facts(desc_len=201), "WARN"),
    ("R3 Personal Care", _facts(category="Personal Care"), "WARN"),
    ("R3 category case/space trim", _facts(category=" personal care "), "WARN"),
    ("R3 ordinary category", _facts(category="Accessories"), "OK"),
    ("R4 short side 50 - 1", _facts(short_side=49), "INVALID"),
    ("R4 short side 50", _facts(short_side=50), "OK"),
    ("R4 short side 50 + 1", _facts(short_side=51), "OK"),
    ("G7 R1 ALERT + R3", _facts(conf=40, category="Personal Care"), "ALERT"),
    ("G7 R4 INVALID + R1 ALERT", _facts(conf=40, short_side=49), "INVALID"),
    ("R4 unknown size", _facts(short_side=None), "INVALID"),
    ("R4 non-finite size", _facts(short_side="NaN"), "INVALID"),
    ("G5 missing answer", {"answer": None, "short_side": 60}, "ERROR"),
]


def main() -> int:
    payload = json.dumps([facts for _, facts, _ in CASES], allow_nan=True)
    js = (
        "import { classifyItemStatus } from './web/lib/rules.ts'; "
        "const cases=JSON.parse(process.env.PARITY_CASES!); "
        "console.log(JSON.stringify(cases.map(c => c.answer === null ? 'ERROR' : "
        "classifyItemStatus({conf_pct:c.answer.conf_pct,desc_len:c.answer.desc_len," 
        "category:c.answer.category,shortSide:c.short_side}))));"
    )
    env = os.environ.copy()
    env["BUG_MODE"] = "0"
    env["PARITY_CASES"] = payload
    result = subprocess.run(
        ["npx", "tsx", "-e", js], cwd=ROOT, env=env,
        text=True, capture_output=True,
    )
    if result.returncode:
        print("Could not run web rules via npx tsx:", file=sys.stderr)
        print(result.stderr, file=sys.stderr)
        return 2
    try:
        web_results = json.loads(result.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError) as exc:
        print(f"Could not parse web rule output: {exc}\n{result.stdout}", file=sys.stderr)
        return 2

    mismatches = 0
    print("# | case                         | web     | ai      | result")
    print("--|------------------------------|---------|---------|-------")
    for i, ((label, facts, expected), web) in enumerate(zip(CASES, web_results), 1):
        answer = facts["answer"]
        ai = status_of(answer, facts["short_side"])
        ok = web == ai == expected
        mismatches += not ok
        print(f"{i:02} | {label:28.28} | {web:7} | {ai:7} | {'PASS' if ok else 'FAIL'}")
        if not ok:
            print(f"   expected={expected}")
    if len(web_results) != len(CASES):
        print(f"FAIL: expected {len(CASES)} web results, got {len(web_results)}")
        return 1
    passed = len(CASES) - mismatches
    print(f"Parity: {passed}/{len(CASES)} passed")
    return 1 if mismatches else 0


if __name__ == "__main__":
    raise SystemExit(main())
