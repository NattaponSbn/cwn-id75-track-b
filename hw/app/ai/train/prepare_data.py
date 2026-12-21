#!/usr/bin/env python3
"""เตรียมข้อมูลเทรน/validation ของ ShopSnap (โจทย์ 4 · แทร็ก B · tag hw-75b-7fhuqx) — phase `setup` (spec M1).

Dataset: ashraq/fashion-product-images-small split `train` (เลขแถวเริ่ม 0)
  - train = แถว 1,000–8,999 (8,000 ชิ้น) · val = แถว 9,000–9,999 (1,000 ชิ้น)
  - โหลดด้วย split slice `train[1000:10000]` จึงไม่แตะแถวอื่นเลย (แถว 0–999 และ ≥ 10,000 ห้ามใช้)
  - เฉลย: masterCategory→category · gender · baseColour→colour · productDisplayName→description (ข้อความเป้าหมาย)

CLI (cwd = app/):
  python3 ai/train/prepare_data.py [--hidden-manifest ~/hidden_eval/manifest.csv]
        [--data-dir ~/hw/data] [--results-dir ~/hw/results] [--revision <sha>] [--license <ข้อความ>]
  python3 ai/train/prepare_data.py --smoke     # ข้อมูลสังเคราะห์ 16+4 ภาพ ไม่โหลด dataset · ไม่ใช้เครือข่าย
                                               # (ค่าเริ่ม --data-dir ~/hw/smoke/data · --results-dir ~/hw/smoke/results)

เขียน
  <data-dir>/train/images/<id>.jpg · <data-dir>/val/images/<id>.jpg   (bytes เดิมของ dataset ไม่ encode ใหม่)
  <data-dir>/train.jsonl · <data-dir>/val.jsonl                       (1 บรรทัดต่อ 1 ชิ้น · ดู RECORD_FIELDS)
  <results-dir>/train/split.json   {"train":[{"id","sha256"}],"val":[...]}  (sha256 ของไฟล์ภาพ)
  <results-dir>/train/labels.json  {"category":[...],"gender":[...],"colour":[...]}  (ค่าที่พบในแถว train เท่านั้น · ตัด null · เรียงตามตัวอักษร)
  <results-dir>/train/prompt.md    (จาก ai.common.prompt.prompt_markdown(labels) — prompt ชุดเดียวทั้ง baseline/trained/serving)
  <results-dir>/train/DATA-CARD.md (จำนวน · การกระจาย category/gender/colour ของ train และ val · สัญญาอนุญาต · ขนาดภาพ)

Exit code: 0 สำเร็จ · 2 sha256 ของภาพ train/val ซ้ำกับ hidden manifest (K6 · ไม่เขียนไฟล์ใด ๆ) · 1 ข้อผิดพลาดอื่น
ภาพใน hidden_eval/ ถูกอ่านเฉพาะเพื่อคำนวณ sha256 ในเครื่อง (ไม่ส่งออกนอกเครื่อง · ไม่คัดลอก)
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
import sys
from collections import Counter
from pathlib import Path
from typing import Iterable, Mapping

APP_DIR = Path(__file__).resolve().parents[2]
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from ai.common.hw import NONCE, SEED, TAG, utc_ms  # noqa: E402
from ai.common.prompt import FIELDS, build_system_prompt, prompt_markdown  # noqa: E402

DATASET = "ashraq/fashion-product-images-small"
DATASET_URL = f"https://huggingface.co/datasets/{DATASET}"
TRAIN_ROWS = range(1000, 9000)   # 8,000 ชิ้น
VAL_ROWS = range(9000, 10000)    # 1,000 ชิ้น
SPLITS = {"train": TRAIN_ROWS, "val": VAL_ROWS}
FIRST_ROW, END_ROW = TRAIN_ROWS.start, VAL_ROWS.stop
HF_SLICE = f"train[{FIRST_ROW}:{END_ROW}]"
SOURCE_COLS = {"category": "masterCategory", "gender": "gender", "colour": "baseColour"}
DESC_COL = "productDisplayName"
RECORD_FIELDS = ("id", "row", "split", "product_id", "image", "mime", "sha256", "width", "height",
                 "category", "gender", "colour", "description", "target", "complete")
SMOKE_TRAIN, SMOKE_VAL = 16, 4
HW_HOME = Path(os.environ.get("HW_HOME", str(Path.home() / "hw")))


class HiddenOverlap(Exception):
    """sha256 ของภาพ train/val ตรงกับรายการใน hidden manifest (K6)."""


# ---------------------------------------------------------------- helpers
def row_id(row: int) -> str:
    """id = เลขแถวของ split `train` 8 หลัก (เช่น 1000 → '00001000')."""
    return f"{int(row):08d}"


def split_of(row: int) -> str | None:
    for name, rng in SPLITS.items():
        if row in rng:
            return name
    return None


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _clean(v) -> str | None:
    if v is None:
        return None
    s = str(v).strip()
    return s or None


def sniff_mime(data: bytes) -> tuple[str, str]:
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg", ".jpg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png", ".png"
    raise ValueError("ภาพไม่ใช่ JPG/PNG")


def image_bytes(img) -> bytes:
    """รับค่าคอลัมน์ image: dict {'bytes','path'} (decode=False) · bytes · หรือ PIL.Image (encode JPG เป็นทางสุดท้าย)."""
    if isinstance(img, (bytes, bytearray)):
        return bytes(img)
    if isinstance(img, Mapping):
        if img.get("bytes"):
            return bytes(img["bytes"])
        if img.get("path"):
            return Path(img["path"]).read_bytes()
        raise ValueError("image ไม่มี bytes/path")
    if hasattr(img, "save"):  # PIL.Image
        buf = io.BytesIO()
        img.convert("RGB").save(buf, format="JPEG", quality=95)
        return buf.getvalue()
    raise TypeError(f"ไม่รู้จักชนิดภาพ {type(img).__name__}")


def image_size(data: bytes) -> tuple[int | None, int | None]:
    try:
        from PIL import Image
        with Image.open(io.BytesIO(data)) as im:
            return im.size
    except Exception:
        return None, None


def target_text(category, gender, colour, description) -> str:
    """ข้อความเป้าหมายตอนเทรน: JSON 1 ก้อน ช่องเรียง category, gender, colour, description (ตรงกับ system prompt)."""
    return json.dumps({"category": category, "gender": gender, "colour": colour,
                       "description": description}, ensure_ascii=False)


def make_record(row: int, ex: Mapping) -> tuple[dict, bytes]:
    split = split_of(row)
    if split is None:
        raise ValueError(f"แถว {row} อยู่นอกช่วงที่อนุญาต {FIRST_ROW}–{END_ROW - 1}")
    data = image_bytes(ex["image"])
    mime, ext = sniff_mime(data)
    w, h = image_size(data)
    lab = {k: _clean(ex.get(col)) for k, col in SOURCE_COLS.items()}
    desc = _clean(ex.get(DESC_COL))
    rid = row_id(row)
    rec = {
        "id": rid, "row": int(row), "split": split, "product_id": _clean(ex.get("id")),
        "image": f"{split}/images/{rid}{ext}", "mime": mime, "sha256": sha256_bytes(data),
        "width": w, "height": h, **lab, "description": desc,
        "target": target_text(lab["category"], lab["gender"], lab["colour"], desc),
        "complete": all(lab.values()) and bool(desc),
    }
    return rec, data


def build_records(rows: Iterable[tuple[int, Mapping]]) -> dict[str, list[tuple[dict, bytes]]]:
    """rows = (เลขแถวจริงของ split train, ตัวอย่าง) → {'train':[...],'val':[...]} · ตรวจจำนวน/ช่วง/ไม่ซ้อนกัน."""
    out: dict[str, list[tuple[dict, bytes]]] = {k: [] for k in SPLITS}
    seen: set[int] = set()
    for row, ex in rows:
        if row in seen:
            raise ValueError(f"แถว {row} ซ้ำ")
        seen.add(row)
        rec, data = make_record(row, ex)
        out[rec["split"]].append((rec, data))
    for name, rng in SPLITS.items():
        got = sorted(r["row"] for r, _ in out[name])
        if got != list(rng):
            raise ValueError(f"{name}: ได้ {len(got)} แถว ต้องเป็นแถว {rng.start}–{rng.stop - 1} ครบ {len(rng)} แถว")
    return out


def rows_from_slice(ds, offset: int = FIRST_ROW) -> Iterable[tuple[int, Mapping]]:
    """ds = split slice `train[1000:10000]` (index 0 ของ slice = แถว 1000 ของ split เต็ม)."""
    n = len(ds)
    if n != END_ROW - FIRST_ROW:
        raise ValueError(f"slice มี {n} แถว ต้องเป็น {END_ROW - FIRST_ROW}")
    for i in range(n):
        yield offset + i, ds[i]


def collect_labels(train_recs: Iterable[Mapping]) -> dict[str, list[str]]:
    """labels.json: ค่าที่พบในแถว train เท่านั้น (ตัด null) เรียงตามตัวอักษร."""
    vals = {k: set() for k in FIELDS}
    for r in train_recs:
        for k in FIELDS:
            if r.get(k):
                vals[k].add(r[k])
    labels = {k: sorted(v, key=lambda s: (s.lower(), s)) for k, v in vals.items()}
    for k, v in labels.items():
        if not v:
            raise ValueError(f"ชุดเทรนไม่มีค่าของ {k}")
    return labels


# ---------------------------------------------------------------- hidden manifest (K6)
def hidden_hashes(manifest: Path) -> dict[str, str]:
    """{sha256: id} จาก manifest.csv (คอลัมน์ id, sha256) · ถ้าไม่มีคอลัมน์ sha256 ให้คำนวณจากไฟล์ใน hidden_eval/."""
    with open(manifest, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise ValueError(f"{manifest} ว่าง")
    out: dict[str, str] = {}
    if "sha256" in rows[0]:
        for r in rows:
            h = (r.get("sha256") or "").strip().lower()
            if h:
                out[h] = str(r.get("id", "")).strip()
    if not out:  # สำรอง: hash ไฟล์จริงในโฟลเดอร์เดียวกับ manifest (อ่านในเครื่องเท่านั้น)
        for p in sorted(manifest.parent.iterdir()):
            if p.is_file() and p.name != manifest.name and p.suffix.lower() in (".jpg", ".jpeg", ".png"):
                out[sha256_bytes(p.read_bytes())] = p.stem
    if not out:
        raise ValueError(f"{manifest}: ไม่พบ sha256 ของชุดวัดผลลับ")
    return out


def check_hidden(recs: dict[str, list[tuple[dict, bytes]]], hidden: Mapping[str, str]) -> list[dict]:
    return [{"split": name, "id": r["id"], "sha256": r["sha256"], "hidden_id": hidden[r["sha256"]]}
            for name, items in recs.items() for r, _ in items if r["sha256"] in hidden]


# ---------------------------------------------------------------- DATA-CARD
def _md_table(title: str, field: str, train: list[dict], val: list[dict]) -> str:
    ct, cv = Counter(r.get(field) for r in train), Counter(r.get(field) for r in val)
    keys = sorted(set(ct) | set(cv), key=lambda k: (k is None, -(ct[k] + cv[k]), str(k)))
    lines = [f"### {title}", "", f"| `{field}` | train | val | รวม |", "|---|---:|---:|---:|"]
    for k in keys:
        name = "_(null)_" if k is None else f"`{k}`"
        flag = "" if k is None or k in ct else " ⚠ ไม่อยู่ใน labels.json"
        lines.append(f"| {name}{flag} | {ct[k]} | {cv[k]} | {ct[k] + cv[k]} |")
    lines.append(f"| **รวม** | **{len(train)}** | **{len(val)}** | **{len(train) + len(val)}** |")
    return "\n".join(lines)


def data_card(train: list[dict], val: list[dict], labels: dict, meta: dict) -> str:
    sizes = Counter(f"{r['width']}×{r['height']}" for r in train + val)
    mimes = Counter(r["mime"] for r in train + val)
    tr_hash, va_hash = {r["sha256"] for r in train}, {r["sha256"] for r in val}
    incomplete = {n: sum(not r["complete"] for r in rs) for n, rs in (("train", train), ("val", val))}
    head = "# ShopSnap — DATA-CARD" + (" (SMOKE · ข้อมูลสังเคราะห์ ไม่ใช่ผลจริง)" if meta["smoke"] else "")
    parts = [
        head, "",
        f"- **tag:** `{TAG}` · nonce `{NONCE}` · SEED `{SEED}` · สร้างเมื่อ {meta['created']}",
        f"- **Dataset:** [{DATASET}]({DATASET_URL}) split `train` · revision `{meta['revision']}`"
        f" · โหลดเฉพาะ slice `{HF_SLICE}`",
        f"- **สัญญาอนุญาต (License):** {meta['license']}",
        f"- **ชุดเทรน:** แถว {TRAIN_ROWS.start:,}–{TRAIN_ROWS.stop - 1:,} = **{len(train):,}** ชิ้น"
        f" · **Validation:** แถว {VAL_ROWS.start:,}–{VAL_ROWS.stop - 1:,} = **{len(val):,}** ชิ้น"
        f" · รวม **{len(train) + len(val):,}** ชิ้น",
        "- **ห้ามใช้:** แถว 0–999 และแถว ≥ 10,000 (ไม่ถูกโหลด/อ่านเลย) · checkpoint เลือกจาก validation เท่านั้น",
        "- **id:** เลขแถวของ split `train` 8 หลัก (เช่น `00001000`) · `split.json` เก็บ sha256 ของไฟล์ภาพ (bytes เดิมของ dataset)",
        "- **ขนาดภาพ:** " + " · ".join(f"{k} px = {v}" for k, v in sizes.most_common())
        + " (กว้าง×สูง) · ชนิด " + " · ".join(f"{k} = {v}" for k, v in mimes.most_common()),
        "- **เฉลย:** `masterCategory`→`category` · `gender` · `baseColour`→`colour` ·"
        " `productDisplayName`→`description` (ข้อความเป้าหมายตอนเทรน)",
        f"- **labels.json** (ค่าที่พบในชุดเทรนเท่านั้น): category {len(labels['category'])} ค่า ·"
        f" gender {len(labels['gender'])} ค่า · colour {len(labels['colour'])} ค่า",
        f"- **ช่องว่าง (null) อย่างน้อย 1 ช่อง:** train {incomplete['train']} · val {incomplete['val']}",
        f"- **ภาพซ้ำ (sha256) ระหว่าง train กับ val:** {len(tr_hash & va_hash)}",
        f"- **ตรวจซ้ำกับชุดวัดผลลับ (K6):** {meta['hidden_check']}",
        "", "## การกระจายของเฉลย", "",
        _md_table("หมวดหมู่ (category ← masterCategory)", "category", train, val), "",
        _md_table("เพศ (gender)", "gender", train, val), "",
        _md_table("สี (colour ← baseColour)", "colour", train, val), "",
        "## System prompt (จาก labels.json · ใช้ชุดเดียวกับ `prompt.md`)", "",
        "```text", build_system_prompt(labels), "```", "",
    ]
    return "\n".join(parts)


# ---------------------------------------------------------------- writers
def _write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def write_outputs(recs: dict[str, list[tuple[dict, bytes]]], data_dir: Path, results_dir: Path, meta: dict) -> dict:
    train_dir = results_dir / "train"
    train_dir.mkdir(parents=True, exist_ok=True)
    for name, items in recs.items():
        (data_dir / name / "images").mkdir(parents=True, exist_ok=True)
        with open(data_dir / f"{name}.jsonl", "w", encoding="utf-8") as fh:
            for rec, data in items:
                p = data_dir / rec["image"]
                if not (p.is_file() and sha256_bytes(p.read_bytes()) == rec["sha256"]):
                    p.write_bytes(data)
                fh.write(json.dumps({k: rec[k] for k in RECORD_FIELDS}, ensure_ascii=False) + "\n")
    train = [r for r, _ in recs["train"]]
    val = [r for r, _ in recs["val"]]
    labels = collect_labels(train)
    _write_json(train_dir / "labels.json", labels)
    _write_json(train_dir / "split.json", {
        "train": [{"id": r["id"], "sha256": r["sha256"]} for r in train],
        "val": [{"id": r["id"], "sha256": r["sha256"]} for r in val],
    })
    (train_dir / "prompt.md").write_text(prompt_markdown(labels), encoding="utf-8")
    (train_dir / "DATA-CARD.md").write_text(data_card(train, val, labels, meta), encoding="utf-8")
    return labels


# ---------------------------------------------------------------- sources
def dataset_meta(revision: str | None) -> tuple[str, str | None]:
    """(revision sha, license tag) จาก Hub · ออฟไลน์ = (revision ที่ให้มา หรือ 'unknown', None)."""
    try:
        from huggingface_hub import HfApi
        info = HfApi().dataset_info(DATASET, revision=revision)
        card = getattr(info, "card_data", None) or getattr(info, "cardData", None) or {}
        lic = card.get("license") if hasattr(card, "get") else getattr(card, "license", None)
        if isinstance(lic, list):
            lic = ", ".join(map(str, lic))
        return info.sha or revision or "unknown", (str(lic) if lic else None)
    except Exception as exc:  # noqa: BLE001
        print(f"[prepare_data] อ่านข้อมูล Dataset จาก Hub ไม่ได้ ({type(exc).__name__}) ใช้ค่าที่ระบุแทน", flush=True)
        return revision or "unknown", None


def load_hf_rows(revision: str | None) -> Iterable[tuple[int, Mapping]]:
    from datasets import Image, load_dataset
    ds = load_dataset(DATASET, split=HF_SLICE, revision=revision)
    ds = ds.cast_column("image", Image(decode=False))  # เก็บ bytes เดิม → sha256 ตรงกับไฟล์ต้นฉบับ
    return rows_from_slice(ds)


def smoke_rows(n_train: int = SMOKE_TRAIN, n_val: int = SMOKE_VAL) -> list[tuple[int, dict]]:
    """ข้อมูลสังเคราะห์: ภาพ JPG 60×80 สีพื้น + เฉลยวนจากชุดเล็ก (ไม่ใช้เครือข่าย)."""
    from PIL import Image, ImageDraw
    cats, genders = ["Apparel", "Accessories", "Footwear"], ["Men", "Women", "Unisex"]
    colours = {"Black": (20, 20, 20), "White": (240, 240, 240), "Navy Blue": (20, 30, 90), "Red": (200, 30, 30)}
    names = list(colours)
    rows = []
    rng_rows = list(TRAIN_ROWS[:n_train]) + list(VAL_ROWS[:n_val])
    for i, row in enumerate(rng_rows):
        c, g, col = cats[i % 3], genders[(i // 3) % 3], names[i % 4]
        im = Image.new("RGB", (60, 80), (250, 250, 250))
        ImageDraw.Draw(im).rectangle([8 + i % 5, 10, 50, 70 - i % 7], fill=colours[col])
        buf = io.BytesIO()
        im.save(buf, format="JPEG", quality=90)
        rows.append((row, {"id": 50000 + row, "image": {"bytes": buf.getvalue(), "path": None},
                           "masterCategory": c, "gender": g, "baseColour": col,
                           DESC_COL: f"Smoke {g} {col} {c} Item {i}"}))
    return rows


def smoke_build(rows: list[tuple[int, dict]]) -> dict[str, list[tuple[dict, bytes]]]:
    out: dict[str, list[tuple[dict, bytes]]] = {k: [] for k in SPLITS}
    for row, ex in rows:
        rec, data = make_record(row, ex)
        out[rec["split"]].append((rec, data))
    return out


# ---------------------------------------------------------------- main
def run(a) -> int:
    smoke = bool(a.smoke)
    base = HW_HOME / "smoke" if smoke else HW_HOME
    data_dir = Path(a.data_dir).expanduser() if a.data_dir else base / "data"
    results_dir = Path(a.results_dir).expanduser() if a.results_dir else base / "results"

    if smoke:
        recs = smoke_build(smoke_rows())
        revision, lic = "smoke (synthetic · ไม่ได้โหลด dataset)", None
    else:
        revision, lic = dataset_meta(a.revision)
        print(f"[prepare_data] load {DATASET} {HF_SLICE} revision={revision}", flush=True)
        recs = build_records(load_hf_rows(a.revision))
    license_txt = a.license or (f"`{lic}` (license tag บนหน้า Dataset · {DATASET_URL})" if lic else
                                f"ไม่พบ license tag ใน metadata — ตรวจด้วยตาที่ {DATASET_URL} แล้วรันซ้ำด้วย --license")

    hidden_note = "ไม่ได้ตรวจ (ไม่ได้ระบุ --hidden-manifest)"
    if a.hidden_manifest:
        manifest = Path(a.hidden_manifest).expanduser()
        hidden = hidden_hashes(manifest)
        overlap = check_hidden(recs, hidden)
        if overlap:
            for o in overlap[:20]:
                print(f"[prepare_data] K6 ซ้ำ: {o['split']} id={o['id']} = hidden id={o['hidden_id']} sha256={o['sha256']}",
                      file=sys.stderr)
            raise HiddenOverlap(f"{len(overlap)} ภาพใน train/val มี sha256 ตรงกับชุดวัดผลลับ")
        hidden_note = f"ผ่าน · เทียบ sha256 กับ {len(hidden)} รายการใน `{manifest.name}` ไม่พบภาพซ้ำ"

    meta = {"smoke": smoke, "created": utc_ms(), "revision": revision, "license": license_txt,
            "hidden_check": hidden_note}
    labels = write_outputs(recs, data_dir, results_dir, meta)
    n_tr, n_va = len(recs["train"]), len(recs["val"])
    print(f"[prepare_data] train={n_tr} val={n_va} · labels category={len(labels['category'])} "
          f"gender={len(labels['gender'])} colour={len(labels['colour'])}", flush=True)
    print(f"[prepare_data] data -> {data_dir} · results -> {results_dir / 'train'} "
          "(split.json labels.json prompt.md DATA-CARD.md)", flush=True)
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data-dir", help="ที่เก็บภาพ + train.jsonl/val.jsonl (ค่าเริ่ม ~/hw/data · smoke: ~/hw/smoke/data)")
    ap.add_argument("--results-dir", help="ราก results (ค่าเริ่ม ~/hw/results · smoke: ~/hw/smoke/results)")
    ap.add_argument("--hidden-manifest", help="hidden_eval/manifest.csv (id,sha256) · ภาพซ้ำ → exit 2")
    ap.add_argument("--revision", help="revision (commit sha) ของ Dataset บน Hub")
    ap.add_argument("--license", help="ข้อความสัญญาอนุญาตที่ตรวจจากหน้า Dataset (แทนค่าที่อ่านจาก metadata)")
    ap.add_argument("--smoke", action="store_true", help=f"ข้อมูลสังเคราะห์ {SMOKE_TRAIN}+{SMOKE_VAL} ภาพ ไม่โหลด dataset")
    a = ap.parse_args(argv)
    try:
        return run(a)
    except HiddenOverlap as exc:
        print(f"[prepare_data] ปฏิเสธ (K6): {exc} — ไม่เขียนไฟล์ใด ๆ", file=sys.stderr)
        return 2
    except Exception as exc:  # noqa: BLE001
        print(f"[prepare_data] ERROR {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
