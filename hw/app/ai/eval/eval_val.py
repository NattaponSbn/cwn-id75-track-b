#!/usr/bin/env python3
"""Validation evaluation (phase eval · spec M3/M4a): own validation split only, never the hidden set. Track B.

  python3 ai/eval/eval_val.py --url http://127.0.0.1:8080/v1/chat/completions --model baseline
  python3 ai/eval/eval_val.py --url http://127.0.0.1:8080/v1/chat/completions --model trained
  python3 ai/eval/eval_val.py --report            # recompute acc_* from val_predictions.jsonl -> COMPARE.md

Inputs  (defaults under $HW_HOME=~/hw): data/val.jsonl (id,image,category,gender,colour,...) · data/<image> ·
        results/train/{split.json,labels.json}.  Validation ids = split.json["val"] (must match val.jsonl).
Output  results/train/val_predictions.jsonl  (schema of predictions.jsonl track B + `truth`; baseline and trained
        lines share one file, exactly one line per (model, id)) · results/train/COMPARE.md (--report).

* requests go through the same path as eval_hidden.py (hidden.one): ORDER, 4 in flight, no retry, timeout 60 s,
  stream + logprobs, ai.common.prompt.build_body, answer = hw.answer_from_raw(raw). Failure -> answer null + error
  (counted wrong). Re-running a model replaces its lines only with --force.
* --report only reads the file: metrics = hw.metrics(rows) so it is reproducible with
  `python -m ai.common.hw metrics --pred val_predictions.jsonl --model trained`.
* COMPARE.md: the block between the AUTO markers is regenerated; text outside it (analysis M4b/M4c) is kept.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
from collections import Counter
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[2]
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from ai.common.hw import FIELDS, TAG, answer_from_raw, metrics, order  # noqa: E402
from ai.common.prompt import build_system_prompt  # noqa: E402
from ai.eval import eval_hidden as hidden  # noqa: E402

HOME_HW = Path(os.environ.get("HW_HOME", str(Path.home() / "hw")))
URL = hidden.URL
CONCURRENCY = hidden.CONCURRENCY
TIMEOUT_S = hidden.TIMEOUT_S
MODELS = ("baseline", "trained")
AUTO_BEGIN = "<!-- AUTO:BEGIN (eval_val.py --report) -->"
AUTO_END = "<!-- AUTO:END -->"


def read_jsonl(path: Path) -> list[dict]:
    rows = []
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                rows.append(json.loads(line))
    return rows


def load_val(data_dir: Path, train_dir: Path) -> dict[str, dict]:
    """{id: {'path': Path|None, 'truth': {category,gender,colour}}} for the ids of split.json['val']."""
    ids = [str(r["id"]) for r in json.loads((train_dir / "split.json").read_text(encoding="utf-8"))["val"]]
    by_id = {str(r["id"]): r for r in read_jsonl(data_dir / "val.jsonl")}
    missing = [i for i in ids if i not in by_id]
    if missing:
        raise SystemExit(f"{len(missing)} val ids of split.json not in val.jsonl (e.g. {missing[:3]})")
    out = {}
    for i in ids:
        r = by_id[i]
        p = data_dir / str(r.get("image", ""))
        out[i] = {"path": p if p.is_file() else None, "truth": {f: r.get(f) for f in FIELDS}}
    return out


# ---------------------------------------------------------------- (1) run via NGINX
async def run_url(a) -> int:
    import aiohttp
    hidden.check_url(a.url)  # loopback only
    train_dir = Path(a.results).expanduser() / "train"
    data_dir = Path(a.data).expanduser()
    labels_path = Path(a.labels).expanduser() if a.labels else train_dir / "labels.json"
    if not labels_path.is_file():
        raise SystemExit(f"labels.json not found: {labels_path}")
    system_prompt = build_system_prompt(json.loads(labels_path.read_text(encoding="utf-8")))
    val = load_val(data_dir, train_dir)
    ids = order(list(val))
    served = a.served_model or hidden.SERVED[a.model]
    out = Path(a.out).expanduser() if a.out else train_dir / "val_predictions.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    existing = read_jsonl(out)
    if any(r.get("model") == a.model for r in existing) and not a.force:
        raise SystemExit(f"{out} already has '{a.model}' lines; one request per item (use --force to replace them)")
    keep = [r for r in existing if r.get("model") != a.model]
    headers = {"Accept": "text/event-stream"}
    if key := hidden.api_key():
        headers["Authorization"] = f"Bearer {key}"
    sem, lock = asyncio.Semaphore(CONCURRENCY), asyncio.Lock()
    done = bad = 0
    per_up: Counter = Counter()
    t0 = time.time()
    print(f"[eval_val] {len(ids)} items · model={a.model} served={served} url={a.url} "
          f"auth={'yes' if 'Authorization' in headers else 'no'}", flush=True)
    tmp = out.with_suffix(out.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        for r in keep:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
        async with aiohttp.ClientSession(
                timeout=aiohttp.ClientTimeout(total=TIMEOUT_S),
                connector=aiohttp.TCPConnector(limit=CONCURRENCY)) as session:
            async def work(i):
                nonlocal done, bad
                async with sem:
                    rec = await hidden.one(session, aiohttp, a.url, a.model, served, system_prompt,
                                           i, val[i]["path"], headers)
                rec["truth"] = val[i]["truth"]
                async with lock:
                    fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    fh.flush()
                    done += 1
                    bad += rec["error"] is not None
                    per_up[rec["x_upstream"] or "-"] += 1
                    if done % 50 == 0 or done == len(ids):
                        print(f"[eval_val] {a.model} {done}/{len(ids)} errors={bad} {time.time() - t0:.0f}s", flush=True)
            await asyncio.gather(*(work(i) for i in ids))
    os.replace(tmp, out)
    print(f"[eval_val] wrote {done} '{a.model}' lines ({bad} errors) -> {out} · per_upstream={dict(per_up)}", flush=True)
    return 0


# ---------------------------------------------------------------- (2) report
def last_per_id(rows: list[dict], model: str) -> dict[str, dict]:
    return {str(r["id"]): r for r in rows if r.get("model") == model}


def model_stats(rows: dict[str, dict]) -> dict:
    m = metrics(list(rows.values()))
    return {"n": len(rows), "errors": sum(1 for r in rows.values() if r.get("error")),
            "null_answers": sum(1 for r in rows.values() if r.get("answer") is None),
            "recompute_mismatch": sum(1 for r in rows.values()
                                      if r.get("raw") is not None and answer_from_raw(r["raw"]) != r.get("answer")),
            **m}


def fmt(v) -> str:
    return "-" if v is None else f"{v:.1f}"


def compare_block(pred_path: Path, stats: dict[str, dict]) -> str:
    L = [AUTO_BEGIN, "",
         f"## ตัวชี้วัดบน validation (tag `{TAG}`)", "",
         f"คำนวณจาก `{pred_path.name}` ด้วย `ai.common.hw.metrics` (ปัดครึ่งขึ้น 1 ตำแหน่ง · `answer = null` นับผิดทุกช่อง · "
         "เทียบไม่สนตัวพิมพ์เล็กใหญ่หลัง trim · `acc_mean` คิดจากค่าไม่ปัด) · "
         f"ตรวจซ้ำ: `python -m ai.common.hw metrics --pred {pred_path.name} --model <baseline|trained>`", "",
         "| โมเดล | n | error | acc_category | acc_gender | acc_colour | acc_mean |",
         "|---|---:|---:|---:|---:|---:|---:|"]
    for mname in MODELS:
        s = stats.get(mname)
        if s is None:
            L.append(f"| {mname} | 0 | - | - | - | - | - |")
        else:
            L.append(f"| {mname} | {s['n']} | {s['errors']} | {fmt(s['acc_category'])} | {fmt(s['acc_gender'])} "
                     f"| {fmt(s['acc_colour'])} | {fmt(s['acc_mean'])} |")
    b, t = stats.get("baseline"), stats.get("trained")
    if b and t and b["acc_mean"] is not None and t["acc_mean"] is not None:
        L += ["", "| ผลต่าง (trained − baseline) | | | "
              + " | ".join(f"{t[k] - b[k]:+.1f}" for k in ("acc_category", "acc_gender", "acc_colour", "acc_mean")) + " |"]
    bad = {k: s["recompute_mismatch"] for k, s in stats.items() if s["recompute_mismatch"]}
    if bad:
        L += ["", f"⚠ `answer` ไม่ตรงกับที่คำนวณจาก `raw`: {bad}"]
    L += ["", AUTO_END]
    return "\n".join(L)


MANUAL_TEMPLATE = """
## วิเคราะห์ (เขียนเอง — M4b · M4c)

- ชุดวัดผลลับ: `id` ที่โมเดลที่เทรนตอบผิด (3–10 รายการ) พร้อมสาเหตุ: _TODO_
- Overfitting: อ้าง `train_loss` / `val_loss` ≥ 2 epoch จาก `train-log.csv` และ `val-log.csv`: _TODO_
- สิ่งที่ควรทำต่อ: _TODO_
"""


def report(a) -> int:
    train_dir = Path(a.results).expanduser() / "train"
    path = Path(a.out).expanduser() if a.out else train_dir / "val_predictions.jsonl"
    rows = read_jsonl(path)
    if not rows:
        raise SystemExit(f"no rows in {path}")
    stats = {}
    for mname in MODELS:
        last = last_per_id(rows, mname)
        if last:
            stats[mname] = model_stats(last)
            s = stats[mname]
            print(f"{mname}: n={s['n']} errors={s['errors']} acc_category={s['acc_category']} acc_gender={s['acc_gender']} "
                  f"acc_colour={s['acc_colour']} acc_mean={s['acc_mean']}")
        else:
            print(f"{mname}: (no rows)")
    cmp_path = Path(a.compare).expanduser() if a.compare else train_dir / "COMPARE.md"
    block = compare_block(path, stats)
    if cmp_path.is_file() and AUTO_BEGIN in (old := cmp_path.read_text(encoding="utf-8")) and AUTO_END in old:
        head, rest = old.split(AUTO_BEGIN, 1)
        tail = rest.split(AUTO_END, 1)[1]
        text = head + block + tail
    elif cmp_path.is_file() and cmp_path.stat().st_size > 0:
        text = cmp_path.read_text(encoding="utf-8").rstrip("\n") + "\n\n" + block + "\n"
    else:
        text = f"# COMPARE · Baseline vs โมเดลที่เทรน (ShopSnap · แทร็ก B · {TAG})\n\n{block}\n{MANUAL_TEMPLATE}"
    cmp_path.parent.mkdir(parents=True, exist_ok=True)
    cmp_path.write_text(text, encoding="utf-8")
    print(f"[eval_val] -> {cmp_path}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--report", action="store_true", help="recompute acc_* from val_predictions.jsonl, write COMPARE.md")
    ap.add_argument("--url", default=None, help=f"NGINX chat/completions url (loopback), e.g. {URL}")
    ap.add_argument("--model", choices=MODELS)
    ap.add_argument("--served-model", default=None, help="'model' sent to vLLM (default baseline=$SERVED_BASE|Qwen3-VL-2B-Instruct, trained=shopsnap)")
    ap.add_argument("--results", default=str(HOME_HW / "results"))
    ap.add_argument("--data", default=str(HOME_HW / "data"))
    ap.add_argument("--labels", default=None, help="default <results>/train/labels.json")
    ap.add_argument("--out", default=None, help="val_predictions.jsonl (default <results>/train/...)")
    ap.add_argument("--compare", default=None, help="COMPARE.md path (default <results>/train/COMPARE.md)")
    ap.add_argument("--force", action="store_true", help="replace existing lines of --model")
    a = ap.parse_args(argv)
    if a.url:
        if not a.model:
            ap.error("--url needs --model baseline|trained")
        rc = asyncio.run(run_url(a))
        return rc or (report(a) if a.report else 0)
    if a.report:
        return report(a)
    ap.error("choose --url ... --model ..., or --report")


if __name__ == "__main__":
    sys.exit(main())
