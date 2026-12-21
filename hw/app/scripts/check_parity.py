#!/usr/bin/env python3
"""Compare the 18 R1–R4/G7 boundary cases in the web and AI rules."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ai" / "common"))
from hw import status as ai_status  # noqa: E402


# These cases exercise the total-count edges (R1/R4), per-class minimum edges
# (R2/R3), and precedence when those rules overlap (G7).
CASES = [
    (0, 0, 0), (9, 0, 0), (10, 0, 0), (19, 0, 0), (20, 0, 0),
    (44, 0, 0), (45, 0, 0), (46, 0, 0),
    (9, 1, 0), (8, 1, 1), (7, 2, 2), (6, 3, 3),
    (18, 1, 1), (17, 2, 1), (16, 2, 2), (15, 3, 2),
    (14, 15, 16), (15, 15, 15),
]


def main() -> int:
    payload = json.dumps([{"cola": c, "fanta": f, "sprite": s} for c, f, s in CASES])
    js = (
        "import { computeStatus } from './web/lib/rules.ts'; "
        "const cases=JSON.parse(process.env.PARITY_CASES!); "
        "console.log(JSON.stringify(cases.map(c => computeStatus(c))));"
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
    print("# | cola fanta sprite | web | ai | result")
    print("--|-------------------|-----|----|-------")
    for i, (counts, web) in enumerate(zip(CASES, web_results), 1):
        ai = ai_status(*counts)
        ok = web == ai
        mismatches += not ok
        print(f"{i:02} | {counts[0]:4} {counts[1]:5} {counts[2]:6} | {web:7} | {ai:7} | {'PASS' if ok else 'FAIL'}")
    if len(web_results) != len(CASES):
        print(f"FAIL: expected {len(CASES)} web results, got {len(web_results)}")
        return 1
    print(f"Parity: {len(CASES) - mismatches}/{len(CASES)} passed")
    return 1 if mismatches else 0


if __name__ == "__main__":
    raise SystemExit(main())
