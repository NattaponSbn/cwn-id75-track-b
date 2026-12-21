#!/usr/bin/env python3
"""เทรน LoRA ของ ShopSnap (โจทย์ 4 · แทร็ก B · tag hw-75b-7fhuqx) — phase `train` (spec M2).

โมเดลตั้งต้น Qwen/Qwen3-VL-2B-Instruct + LoRA (transformers + peft) · seed = SEED (3656741202) ทุกไลบรารี
วิธีตาม ref/lab2/train.py (loss เฉพาะ token คำตอบ · LoRA เฉพาะ Linear ของ language model · vision encoder แช่แข็ง)
และ ref/lab3/train.py (เลือก adapter ที่ดีที่สุดจาก validation).
Baseline = โมเดลเดียวกัน **ไม่ใส่ adapter** (ไม่มีไฟล์ของตัวเอง · serve ด้วย `serve_vllm.sh start ... --baseline`).

ข้อมูลเข้า (จาก ai/train/prepare_data.py)
  <data-dir>/train.jsonl · <data-dir>/val.jsonl · ภาพ <data-dir>/<image>   (ใช้เฉพาะแถว complete=true ในการเทรน)
  <results-dir>/train/labels.json → system prompt จาก ai.common.prompt.build_system_prompt (ชุดเดียวกับ baseline/serving)

ข้อความที่เทรน (ตรงกับ ai.common.prompt.build_messages ที่ vLLM ได้รับ)
  system = build_system_prompt(labels) · user = [ภาพ, USER_TEXT] · assistant = record["target"] + <|im_end|>
  ภาพ: prepare_image(bytes, image_size) = ขยายคงสัดส่วนให้ด้านยาว = image_size แล้วปัดแต่ละด้านเป็นพหุคูณ 32 (BICUBIC)
       ฝั่งวัดผล/serving ต้องส่งภาพที่ผ่าน model_image_bytes(bytes, image_size) (PNG ไม่สูญเสีย) เพื่อให้พิกเซลตรงกับตอนเทรน

CLI (cwd = app/)
  python3 ai/train/train_lora.py [--data-dir ~/hw/data] [--results-dir ~/hw/results] [--out-dir ~/hw/runs/train]
        [--epochs 2] [--batch-size 16] [--per-device-batch 8] [--lr 2e-4] [--lora-rank 16] [--lora-alpha 32]
        [--image-size 448] [--max-train-minutes 50] [--val-metric-limit 300] [--max-steps N]
  torchrun --nproc_per_node 2 ai/train/train_lora.py ...      # DDP 2 GPU (gpus=2 ใน train-config.json)
  python3 ai/train/train_lora.py --smoke                      # CPU · stub โมเดลจิ๋ว ไม่โหลดน้ำหนักจริง ไม่ใช้เครือข่าย
        (ค่าเริ่ม --data-dir ~/hw/smoke/data · --results-dir ~/hw/smoke/results · สร้างข้อมูลด้วย prepare_data --smoke ถ้ายังไม่มี)

เขียน (<results-dir>/train/)
  train-log.csv     tag,ts_utc,step,epoch,train_loss,lr,gpu_mem_mb      1 แถวต่อ optimizer step (flush ทันที)
  val-log.csv       tag,ts_utc,epoch,step,val_loss,val_metric           1 แถวต่อ epoch (+ แถว epoch 0 = ก่อนเทรน/ไม่มี adapter)
                    val_metric = acc_mean (%) ของ ai.common.hw.metrics บน validation subset (greedy · max_new_tokens=160)
  train-config.json tag seed method lora_rank base_model epochs batch_size learning_rate image_size gpus max_tokens
                    selected_checkpoint ... (เขียนตอนเริ่ม status=running แล้วเขียนทับตอนจบ)
  model-card.json   tag base_model train_seconds best_epoch files[{name,sha256,bytes}] (asset ของ Release = adapter.tar.gz)
  curves.png        loss (train ต่อ step + val ต่อ epoch) และ val_metric ต่อ epoch
  weights/adapter/  LoRA adapter ที่เลือก (adapter_config.json + adapter_model.safetensors) → serve_vllm.sh --adapter
  weights/adapter.tar.gz  (tar แบบ deterministic · ราก adapter/) → asset ใน Release hw-final
<out-dir>/checkpoints/epoch-N/ (adapter ทุก epoch + val_generations.jsonl) · <out-dir>/train.log

เวลา: หยุดเองก่อนเกิน --max-train-minutes (นับจากเริ่ม process) โดยกันเวลาไว้สำหรับ val รอบสุดท้ายและการแพ็ก
  → ให้ดาวน์โหลด base model ไว้ก่อนในช่วง setup (`huggingface-cli download Qwen/Qwen3-VL-2B-Instruct`) · ห้ามตั้ง HF_HUB_OFFLINE=1
Exit code: 0 สำเร็จ · 1 ข้อผิดพลาด
"""
from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
import math
import os
import platform
import random
import shutil
import subprocess
import sys
import tarfile
import time
from contextlib import contextmanager, nullcontext
from pathlib import Path
from typing import Any, Iterable, Sequence

APP_DIR = Path(__file__).resolve().parents[2]
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from ai.common.hw import BASE_MODEL, NONCE, SEED, TAG, metrics, order, parse_model_text, utc_ms  # noqa: E402
from ai.common.prompt import FIELDS, MAX_TOKENS, USER_TEXT, build_system_prompt  # noqa: E402

HW_HOME = Path(os.environ.get("HW_HOME", str(Path.home() / "hw")))
TRAIN_LOG_FIELDS = ("tag", "ts_utc", "step", "epoch", "train_loss", "lr", "gpu_mem_mb")
VAL_LOG_FIELDS = ("tag", "ts_utc", "epoch", "step", "val_loss", "val_metric")
LORA_TARGET_MODULES = ["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"]
LORA_DROPOUT = 0.05
PATCH_MULTIPLE = 32          # Qwen3-VL: patch 16 × spatial merge 2
VAL_METRIC_NAME = "acc_mean"
RELEASE_ASSET = "adapter.tar.gz"
SERVED_LORA_NAME = "shopsnap"           # ตรงกับ serve_vllm.sh --lora-modules shopsnap=DIR
SERVED_BASE_NAME = "Qwen3-VL-2B-Instruct"
ASSISTANT_HEADER = "<|im_start|>assistant\n"
IM_END = "<|im_end|>"


# ---------------------------------------------------------------------------
# ภาพ (ไม่ต้องใช้ torch · eval/loadgen import ใช้ได้)
# ---------------------------------------------------------------------------

def model_image_dims(width: int, height: int, image_size: int) -> tuple[int, int]:
    """(w,h) หลังขยาย: ด้านยาว = image_size คงสัดส่วน แล้วปัดแต่ละด้านเป็นพหุคูณ 32 (อย่างน้อย 32) · image_size<=0 = ไม่ย่อขยาย."""
    if image_size <= 0:
        return width, height
    scale = image_size / max(width, height)

    def snap(v: float) -> int:
        return max(PATCH_MULTIPLE, int(math.floor(v / PATCH_MULTIPLE + 0.5)) * PATCH_MULTIPLE)

    return snap(width * scale), snap(height * scale)


def prepare_image(src: bytes | str | os.PathLike, image_size: int):
    """bytes หรือ path ของภาพ → PIL RGB ที่ขนาดตาม model_image_dims (BICUBIC) — ใช้ทั้งตอนเทรนและก่อนส่ง vLLM."""
    from PIL import Image
    if isinstance(src, (bytes, bytearray)):
        im = Image.open(io.BytesIO(src))
    else:
        im = Image.open(src)
    im = im.convert("RGB")
    w, h = model_image_dims(im.width, im.height, image_size)
    if (w, h) != (im.width, im.height):
        im = im.resize((w, h), Image.BICUBIC)
    return im


def model_image_bytes(data: bytes, image_size: int) -> tuple[bytes, str]:
    """ภาพที่ฝั่ง client ส่งให้ vLLM (baseline · trained · serving): (PNG bytes, 'image/png') พิกเซลเท่ากับตอนเทรน."""
    buf = io.BytesIO()
    prepare_image(data, image_size).save(buf, format="PNG", optimize=False)
    return buf.getvalue(), "image/png"


# ---------------------------------------------------------------------------
# ข้อมูล
# ---------------------------------------------------------------------------

def load_rows(data_dir: Path, split: str) -> list[dict]:
    path = data_dir / f"{split}.jsonl"
    if not path.is_file():
        raise FileNotFoundError(f"ไม่พบ {path} (รัน ai/train/prepare_data.py ก่อน)")
    rows = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                r = json.loads(line)
                r["image_path"] = str(data_dir / r["image"])
                rows.append(r)
    return rows


def load_labels(results_dir: Path) -> dict:
    path = results_dir / "train" / "labels.json"
    if not path.is_file():
        raise FileNotFoundError(f"ไม่พบ {path} (รัน ai/train/prepare_data.py ก่อน)")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def answer_target(row: dict) -> str:
    return row["target"]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def file_entry(path: Path, name: str | None = None) -> dict:
    return {"name": name or path.name, "sha256": sha256_file(path), "bytes": path.stat().st_size}


def make_tar_gz(src_dir: Path, dst: Path, arcroot: str = "adapter") -> None:
    """tar.gz แบบ deterministic (เรียงชื่อ · mtime 0 · uid/gid 0) → sha256 เดิมถ้าไฟล์เดิม."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_suffix(dst.suffix + ".tmp")
    with open(tmp, "wb") as raw, gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as gz, \
            tarfile.open(fileobj=gz, mode="w", format=tarfile.PAX_FORMAT) as tar:
        def add(path: Path, arcname: str) -> None:
            ti = tarfile.TarInfo(arcname)
            ti.mtime, ti.uid, ti.gid, ti.uname, ti.gname = 0, 0, 0, "", ""
            if path.is_dir():
                ti.type, ti.mode = tarfile.DIRTYPE, 0o755
                tar.addfile(ti)
            else:
                ti.mode, ti.size = 0o644, path.stat().st_size
                with open(path, "rb") as fh:
                    tar.addfile(ti, fh)
        add(src_dir, arcroot)
        for p in sorted(src_dir.rglob("*")):
            add(p, f"{arcroot}/{p.relative_to(src_dir).as_posix()}")
    os.replace(tmp, dst)


# ---------------------------------------------------------------------------
# distributed (torchrun) · ทำงานได้ทั้ง 1 process และหลาย process (nccl บน GPU · gloo บน CPU)
# ---------------------------------------------------------------------------

class Dist:
    def __init__(self, device_pref: str):
        import torch
        self.torch = torch
        self.world = int(os.environ.get("WORLD_SIZE", "1"))
        self.rank = int(os.environ.get("RANK", "0"))
        self.local_rank = int(os.environ.get("LOCAL_RANK", "0"))
        use_cuda = device_pref == "cuda" or (device_pref == "auto" and torch.cuda.is_available())
        if use_cuda and not torch.cuda.is_available():
            raise RuntimeError("--device cuda แต่ torch.cuda.is_available() เป็น False")
        if use_cuda:
            torch.cuda.set_device(self.local_rank)
            self.device = torch.device("cuda", self.local_rank)
        else:
            self.device = torch.device("cpu")
        self.cuda = use_cuda
        if self.world > 1:
            import torch.distributed as td
            td.init_process_group(backend="nccl" if use_cuda else "gloo")
        self.is_main = self.rank == 0

    def barrier(self) -> None:
        if self.world > 1:
            self.torch.distributed.barrier()

    def sum(self, values: Sequence[float]) -> list[float]:
        if self.world == 1:
            return [float(v) for v in values]
        t = self.torch.tensor([float(v) for v in values], dtype=self.torch.float64,
                              device=self.device if self.cuda else "cpu")
        self.torch.distributed.all_reduce(t)
        return t.tolist()

    def any(self, flag: bool) -> bool:
        return self.sum([1.0 if flag else 0.0])[0] > 0

    def gather(self, items: list) -> list:
        if self.world == 1:
            return list(items)
        out: list = [None] * self.world
        self.torch.distributed.all_gather_object(out, items)
        return [x for part in out for x in part]

    def close(self) -> None:
        if self.world > 1:
            import torch.distributed as td
            if td.is_initialized():
                td.destroy_process_group()


def seed_everything(seed: int) -> None:
    import numpy as np
    import torch
    random.seed(seed)
    np.random.seed(seed % (2 ** 32))
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)
    try:
        from transformers import set_seed
        set_seed(seed)
    except Exception:  # noqa: BLE001 — stub/smoke ไม่มี transformers ก็ได้
        pass


# ---------------------------------------------------------------------------
# Backend จริง: Qwen3-VL + peft LoRA
# ---------------------------------------------------------------------------

class HFCollator:
    """แถวข้อมูล → tensors (CPU) · ใช้ได้ใน DataLoader worker (fork)."""

    def __init__(self, processor, system_prompt: str, image_size: int):
        self.processor = processor
        self.tok = processor.tokenizer
        self.image_size = image_size
        messages = [
            {"role": "system", "content": [{"type": "text", "text": system_prompt}]},
            {"role": "user", "content": [{"type": "image"}, {"type": "text", "text": USER_TEXT}]},
        ]
        self.prompt_text = processor.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        pos = self.prompt_text.rfind(ASSISTANT_HEADER)
        if pos < 0:
            raise RuntimeError("chat template ไม่มี '<|im_start|>assistant\\n' — ไม่ใช่ template ของ Qwen?")
        self.header_ids = self.tok.encode(ASSISTANT_HEADER, add_special_tokens=False)
        suffix = self.prompt_text[pos + len(ASSISTANT_HEADER):]  # เช่น <think></think> ถ้า template ใส่ให้
        self.n_suffix = len(self.tok.encode(suffix, add_special_tokens=False)) if suffix else 0
        self.pad_id = self.tok.pad_token_id if self.tok.pad_token_id is not None else self.tok.eos_token_id

    def _encode(self, texts: list[str], rows: list[dict], side: str):
        self.tok.padding_side = side
        images = [prepare_image(r["image_path"], self.image_size) for r in rows]
        return self.processor(text=texts, images=images, padding=True, return_tensors="pt")

    def _answer_start(self, ids: list[int]) -> int:
        h = self.header_ids
        for i in range(len(ids) - len(h), -1, -1):
            if ids[i:i + len(h)] == h:
                return i + len(h) + self.n_suffix
        raise RuntimeError("หา assistant header ใน input_ids ไม่เจอ")

    def train_batch(self, rows: list[dict]) -> dict:
        texts = [self.prompt_text + answer_target(r) + IM_END for r in rows]
        b = self._encode(texts, rows, "right")
        labels = b["input_ids"].clone()
        for k in range(labels.shape[0]):
            start = self._answer_start(b["input_ids"][k].tolist())
            labels[k, :start] = -100
        labels[b["attention_mask"] == 0] = -100
        b["labels"] = labels
        return dict(b)

    def gen_batch(self, rows: list[dict]) -> dict:
        return dict(self._encode([self.prompt_text] * len(rows), rows, "left"))


class HFBackend:
    name = "hf-qwen3vl-peft"

    def __init__(self, a, dist: Dist, system_prompt: str):
        import torch
        from peft import LoraConfig, get_peft_model
        from transformers import AutoProcessor
        try:
            from transformers import Qwen3VLForConditionalGeneration as ModelCls
        except ImportError:  # transformers รุ่นที่ไม่มีคลาสนี้
            from transformers import AutoModelForImageTextToText as ModelCls
        self.torch, self.dist, self.a = torch, dist, a
        self.processor = AutoProcessor.from_pretrained(a.model)
        self.collator = HFCollator(self.processor, system_prompt, a.image_size)
        if dist.cuda and torch.cuda.is_bf16_supported():
            dtype = torch.bfloat16
        else:
            dtype = torch.float32
        self.dtype = dtype
        kw = {"attn_implementation": a.attn}
        try:
            model = ModelCls.from_pretrained(a.model, dtype=dtype, **kw)
        except TypeError:  # transformers ก่อน 4.56 ใช้ torch_dtype
            model = ModelCls.from_pretrained(a.model, torch_dtype=dtype, **kw)
        model.to(dist.device)
        model.config.use_cache = False
        if a.gradient_checkpointing:
            model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
            model.enable_input_require_grads()
        self.n_total = sum(p.numel() for p in model.parameters())
        self.lora_cfg = LoraConfig(r=a.lora_rank, lora_alpha=a.lora_alpha, lora_dropout=LORA_DROPOUT, bias="none",
                                   target_modules=list(LORA_TARGET_MODULES), task_type="CAUSAL_LM")
        self.model = get_peft_model(model, self.lora_cfg)
        bad = [n for n, p in self.model.named_parameters() if p.requires_grad and ("visual" in n or "lm_head" in n)]
        if bad:
            raise RuntimeError(f"LoRA ไปโดน vision/lm_head: {bad[:3]}")
        self.n_trainable = sum(p.numel() for p in self.model.parameters() if p.requires_grad)
        self.module = self.model
        if dist.world > 1:
            from torch.nn.parallel import DistributedDataParallel as DDP
            self.module = DDP(self.model, device_ids=[dist.local_rank] if dist.cuda else None,
                              find_unused_parameters=False)

    # ---- interface ----
    def trainable_parameters(self):
        return [p for p in self.model.parameters() if p.requires_grad]

    def train_batch(self, rows):
        return self.collator.train_batch(rows)

    def to_dev(self, batch: dict) -> dict:
        return {k: (v.to(self.dist.device, non_blocking=True) if self.torch.is_tensor(v) else v)
                for k, v in batch.items()}

    def loss(self, batch: dict, module=None):
        b = self.to_dev(batch)
        ntok = int((b["labels"][:, 1:] != -100).sum())
        out = (module or self.module)(**b)
        return out.loss, ntok

    def eval_loss(self, batch: dict):
        return self.loss(batch, module=self.model)

    def adapter_disabled(self):
        return self.model.disable_adapter()

    def generate(self, rows: list[dict]) -> list[str]:
        torch = self.torch
        b = self.to_dev(self.collator.gen_batch(rows))
        with torch.no_grad():
            out = self.model.generate(**b, max_new_tokens=MAX_TOKENS, do_sample=False, temperature=None,
                                      top_p=None, top_k=None, use_cache=True,
                                      pad_token_id=self.collator.pad_id)
        new = out[:, b["input_ids"].shape[1]:]
        return [t.strip() for t in self.processor.tokenizer.batch_decode(new, skip_special_tokens=True)]

    def train_mode(self, on: bool) -> None:
        self.model.train(on)

    def save_adapter(self, path: Path) -> None:
        shutil.rmtree(path, ignore_errors=True)
        self.model.save_pretrained(str(path))
        cfg_path = path / "adapter_config.json"
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        cfg["base_model_name_or_path"] = BASE_MODEL  # ไม่ผูกกับ path ของเครื่องที่เช่า
        cfg_path.write_text(json.dumps(cfg, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    def info(self) -> dict:
        return {"backend": self.name, "dtype": str(self.dtype).replace("torch.", ""),
                "attn_implementation": self.a.attn, "gradient_checkpointing": bool(self.a.gradient_checkpointing),
                "lora_target_modules": list(LORA_TARGET_MODULES), "lora_scope": "language model only (vision frozen)",
                "params_total": self.n_total, "params_trainable": self.n_trainable}


# ---------------------------------------------------------------------------
# Backend stub (--smoke): โมเดลจิ๋วแบบ byte-level ด้วย torch ล้วน ไม่โหลดน้ำหนัก ไม่ใช้เครือข่าย
# ---------------------------------------------------------------------------

def _stub_classes():
    import torch
    import torch.nn as nn
    import torch.nn.functional as F

    PAD, BOS, EOS, IMG, VOCAB = 256, 257, 258, 259, 260

    class LoRALinear(nn.Module):
        def __init__(self, base: nn.Linear, r: int, alpha: int, dropout: float):
            super().__init__()
            self.base = base
            for p in self.base.parameters():
                p.requires_grad_(False)
            self.lora_A = nn.Linear(base.in_features, r, bias=False)
            self.lora_B = nn.Linear(r, base.out_features, bias=False)
            nn.init.kaiming_uniform_(self.lora_A.weight, a=math.sqrt(5))
            nn.init.zeros_(self.lora_B.weight)
            self.scale = alpha / r
            self.drop = nn.Dropout(dropout)

        def forward(self, x):
            return self.base(x) + self.lora_B(self.lora_A(self.drop(x))) * self.scale

    class Block(nn.Module):
        def __init__(self, d: int, heads: int):
            super().__init__()
            self.h = heads
            self.ln1, self.ln2 = nn.LayerNorm(d), nn.LayerNorm(d)
            self.q_proj, self.k_proj, self.v_proj, self.o_proj = (nn.Linear(d, d) for _ in range(4))
            self.gate_proj, self.up_proj = nn.Linear(d, 2 * d), nn.Linear(d, 2 * d)
            self.down_proj = nn.Linear(2 * d, d)

        def forward(self, x):
            B, T, D = x.shape
            y = self.ln1(x)
            q, k, v = (m(y).view(B, T, self.h, D // self.h).transpose(1, 2)
                       for m in (self.q_proj, self.k_proj, self.v_proj))
            att = F.scaled_dot_product_attention(q, k, v, is_causal=True)
            x = x + self.o_proj(att.transpose(1, 2).reshape(B, T, D))
            y = self.ln2(x)
            return x + self.down_proj(F.silu(self.gate_proj(y)) * self.up_proj(y))

    class TinyVLM(nn.Module):
        IMG_TOKENS, IMG_PIX = 4, 8

        def __init__(self, d: int = 64, layers: int = 2, heads: int = 4, max_len: int = 512):
            super().__init__()
            self.tok = nn.Embedding(VOCAB, d)
            self.pos = nn.Embedding(max_len, d)
            self.img = nn.Linear(3 * self.IMG_PIX * self.IMG_PIX, self.IMG_TOKENS * d)
            self.layers = nn.ModuleList(Block(d, heads) for _ in range(layers))
            self.norm = nn.LayerNorm(d)
            self.lm_head = nn.Linear(d, VOCAB)
            self.d, self.max_len = d, max_len

        def forward(self, input_ids, pixels, labels=None):
            B, T = input_ids.shape
            img = self.img(pixels).view(B, self.IMG_TOKENS, self.d)
            x = torch.cat([img, self.tok(input_ids[:, self.IMG_TOKENS:])], dim=1)
            x = x + self.pos(torch.arange(T, device=input_ids.device))[None]
            for blk in self.layers:
                x = blk(x)
            logits = self.lm_head(self.norm(x))
            loss = None
            if labels is not None:
                loss = F.cross_entropy(logits[:, :-1].reshape(-1, VOCAB).float(), labels[:, 1:].reshape(-1),
                                       ignore_index=-100)
            return logits, loss

    def apply_lora(model: nn.Module, r: int, alpha: int) -> list[str]:
        for p in model.parameters():
            p.requires_grad_(False)
        names = []
        for mname, mod in list(model.named_modules()):
            for cname, child in list(mod.named_children()):
                if cname in LORA_TARGET_MODULES and isinstance(child, nn.Linear):
                    setattr(mod, cname, LoRALinear(child, r, alpha, LORA_DROPOUT))
                    names.append(f"{mname}.{cname}" if mname else cname)
        return names

    return {"PAD": PAD, "BOS": BOS, "EOS": EOS, "IMG": IMG, "TinyVLM": TinyVLM, "apply_lora": apply_lora}


class StubBackend:
    name = "stub-tiny-vlm"

    def __init__(self, a, dist: Dist, system_prompt: str):
        import torch
        self.torch, self.dist, self.a = torch, dist, a
        self.c = _stub_classes()
        self.system_hash = hashlib.sha256(system_prompt.encode()).hexdigest()[:8]
        self.model = self.c["TinyVLM"]()
        self.n_total = sum(p.numel() for p in self.model.parameters())
        self.lora_modules = self.c["apply_lora"](self.model, a.lora_rank, a.lora_alpha)
        self.model.to(dist.device)
        self.n_trainable = sum(p.numel() for p in self.model.parameters() if p.requires_grad)
        self.module = self.model
        if dist.world > 1:
            from torch.nn.parallel import DistributedDataParallel as DDP
            self.module = DDP(self.model, device_ids=[dist.local_rank] if dist.cuda else None)

    def _prefix(self) -> list[int]:
        c = self.c
        text = f"[sys {self.system_hash}] user: {USER_TEXT}\nassistant: "
        return [c["IMG"]] * self.c["TinyVLM"].IMG_TOKENS + [c["BOS"]] + list(text.encode("utf-8"))

    def _pixels(self, rows):
        import numpy as np
        n = self.c["TinyVLM"].IMG_PIX
        arrs = [np.asarray(prepare_image(r["image_path"], self.a.image_size).resize((n, n)), dtype=np.float32)
                .reshape(-1) / 255.0 for r in rows]
        return self.torch.tensor(np.stack(arrs))

    def trainable_parameters(self):
        return [p for p in self.model.parameters() if p.requires_grad]

    def train_batch(self, rows):
        torch, c = self.torch, self.c
        pre = self._prefix()
        seqs = [pre + list(answer_target(r).encode("utf-8")) + [c["EOS"]] for r in rows]
        T = min(max(len(s) for s in seqs), self.model.max_len)
        ids = torch.full((len(rows), T), c["PAD"], dtype=torch.long)
        lab = torch.full((len(rows), T), -100, dtype=torch.long)
        for k, s in enumerate(seqs):
            s = s[:T]
            ids[k, :len(s)] = torch.tensor(s)
            lab[k, len(pre):len(s)] = torch.tensor(s[len(pre):])
        return {"input_ids": ids, "pixels": self._pixels(rows), "labels": lab}

    def loss(self, batch: dict, module=None):
        b = {k: v.to(self.dist.device) for k, v in batch.items()}
        ntok = int((b["labels"][:, 1:] != -100).sum())
        _, loss = (module or self.module)(b["input_ids"], b["pixels"], b["labels"])
        return loss, ntok

    def eval_loss(self, batch: dict):
        return self.loss(batch, module=self.model)

    @contextmanager
    def adapter_disabled(self):
        """baseline = ปิด LoRA ชั่วคราว (scale 0) เหมือน peft disable_adapter."""
        saved = {m: m.scale for m in self.model.modules() if hasattr(m, "lora_A")}
        for m in saved:
            m.scale = 0.0
        try:
            yield
        finally:
            for m, s in saved.items():
                m.scale = s

    def generate(self, rows: list[dict]) -> list[str]:
        torch, c = self.torch, self.c
        # greedy แบบ batch (prefix ยาวเท่ากันทุกแถว จึงไม่ต้อง pad) · ไม่มี KV cache (โมเดลจิ๋ว)
        pix = self._pixels(rows).to(self.dist.device)
        seq = torch.tensor([self._prefix()] * len(rows), device=self.dist.device)
        n0 = seq.shape[1]
        done = torch.zeros(len(rows), dtype=torch.bool, device=seq.device)
        with torch.no_grad():
            for _ in range(min(MAX_TOKENS, self.model.max_len - n0)):
                logits, _ = self.model(seq, pix)
                nxt = logits[:, -1].argmax(-1)
                nxt = torch.where(done, torch.full_like(nxt, c["EOS"]), nxt)
                done |= nxt == c["EOS"]
                seq = torch.cat([seq, nxt[:, None]], dim=1)
                if bool(done.all()):
                    break
        outs = []
        for row in seq[:, n0:].tolist():
            gen = row[:row.index(c["EOS"])] if c["EOS"] in row else row
            outs.append(bytes(t for t in gen if t < 256).decode("utf-8", errors="replace").strip())
        return outs

    def train_mode(self, on: bool) -> None:
        self.model.train(on)

    def save_adapter(self, path: Path) -> None:
        shutil.rmtree(path, ignore_errors=True)
        path.mkdir(parents=True)
        sd = {f"base_model.model.{k}": v.detach().cpu().contiguous()
              for k, v in self.model.state_dict().items() if ".lora_" in k}
        try:
            from safetensors.torch import save_file
            save_file(sd, str(path / "adapter_model.safetensors"))
        except ImportError:
            self.torch.save(sd, path / "adapter_model.bin")
        cfg = {"peft_type": "LORA", "task_type": "CAUSAL_LM", "r": self.a.lora_rank, "lora_alpha": self.a.lora_alpha,
               "lora_dropout": LORA_DROPOUT, "target_modules": list(LORA_TARGET_MODULES), "bias": "none",
               "base_model_name_or_path": "stub-tiny-vlm (smoke · ไม่ใช่น้ำหนักจริง)", "stub": True}
        (path / "adapter_config.json").write_text(json.dumps(cfg, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    def info(self) -> dict:
        return {"backend": self.name, "dtype": "float32", "lora_target_modules": list(LORA_TARGET_MODULES),
                "lora_wrapped": len(self.lora_modules), "params_total": self.n_total,
                "params_trainable": self.n_trainable}


# ---------------------------------------------------------------------------
# บันทึกผล
# ---------------------------------------------------------------------------

class CsvLog:
    def __init__(self, path: Path, fields: Sequence[str]):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.f = open(path, "w", encoding="utf-8", newline="")
        self.w = csv.DictWriter(self.f, fieldnames=list(fields), lineterminator="\n")
        self.w.writeheader()
        self.f.flush()

    def row(self, **kw) -> None:
        self.w.writerow(kw)
        self.f.flush()
        os.fsync(self.f.fileno())

    def close(self) -> None:
        self.f.close()


def _fmt(v: Any, spec: str) -> str:
    return "" if v is None else format(v, spec)


def write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def plot_curves(train_hist: list[dict], val_hist: list[dict], out: Path, title: str) -> None:
    """2 แผง แกน x เดียวกัน (optimizer step): บน loss · ล่าง val_metric (acc_mean %) — ไม่ใช้แกน y คู่."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    surface, ink, ink2, grid = "#fcfcfb", "#0b0b0b", "#52514e", "#e4e3df"
    blue_light, blue, orange = "#86b6ef", "#2a78d6", "#eb6834"
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(9, 6.4), sharex=True, gridspec_kw={"height_ratios": [3, 2]},
                                   facecolor=surface)
    for ax in (ax1, ax2):
        ax.set_facecolor(surface)
        ax.grid(color=grid, lw=0.8)
        ax.tick_params(colors=ink2, labelsize=9)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        for s in ("left", "bottom"):
            ax.spines[s].set_color(grid)
    xs = [t["step"] for t in train_hist]
    ys = [t["train_loss"] for t in train_hist]
    if xs:
        w = max(1, min(20, len(ys) // 10 or 1))
        smooth = [sum(ys[max(0, i - w + 1):i + 1]) / len(ys[max(0, i - w + 1):i + 1]) for i in range(len(ys))]
        if w > 1:
            ax1.plot(xs, ys, color=blue_light, lw=1, label="Train loss (per optimizer step)")
            ax1.plot(xs, smooth, color=blue, lw=2, label=f"Train loss (moving avg {w})")
        else:
            ax1.plot(xs, ys, color=blue, lw=2, label="Train loss (per optimizer step)")
    vl = [v for v in val_hist if v.get("val_loss") is not None]
    if vl:
        ax1.plot([v["step"] for v in vl], [v["val_loss"] for v in vl], "o-", color=orange, lw=2, ms=8,
                 mec=surface, mew=2, label="Validation loss")
        last = vl[-1]
        ax1.annotate(f"{last['val_loss']:.3f}", (last["step"], last["val_loss"]), textcoords="offset points",
                     xytext=(0, 10), ha="center", color=ink, fontsize=9)
    ax1.set_ylabel("Cross-entropy (answer tokens)", color=ink2)
    ax1.set_ylim(bottom=0)
    ax1.set_title(title, color=ink, fontsize=11, loc="left")
    if xs or vl:
        ax1.legend(frameon=False, fontsize=9, labelcolor=ink)
    vm = [v for v in val_hist if v.get("val_metric") is not None]
    if vm:
        ax2.plot([v["step"] for v in vm], [v["val_metric"] for v in vm], "o-", color=blue, lw=2, ms=8,
                 mec=surface, mew=2)
        sel = [v for v in vm if v.get("checkpoint")]
        best = max(sel, key=lambda v: v["val_metric"]) if sel else None
        for v in vm:
            ax2.annotate(f"{v['val_metric']:.1f}", (v["step"], v["val_metric"]), textcoords="offset points",
                         xytext=(0, 10), ha="center", color=ink if v is best else ink2, fontsize=9,
                         fontweight="bold" if v is best else "normal")
    ax2.set_ylim(0, 105)
    ax2.set_ylabel("Validation acc_mean (%)", color=ink2)
    ax2.set_xlabel("Optimizer step (step 0 = before training, no adapter)", color=ink2)
    fig.tight_layout()
    fig.savefig(out, dpi=130, facecolor=surface)
    plt.close(fig)


# ---------------------------------------------------------------------------
# วัด validation
# ---------------------------------------------------------------------------

def chunks(seq: Sequence, n: int) -> Iterable[list]:
    for i in range(0, len(seq), n):
        yield list(seq[i:i + n])


def evaluate(backend, dist: Dist, loss_rows: list[dict], metric_rows: list[dict], bs: int,
             adapter: bool = True) -> tuple[float | None, float | None, list[dict]]:
    """(val_loss token-weighted, val_metric acc_mean %, generations) · แบ่งแถวตาม rank แล้วรวมผล."""
    torch = backend.torch
    backend.train_mode(False)
    tot = cnt = 0.0
    gens_local = []
    with (nullcontext() if adapter else backend.adapter_disabled()), torch.no_grad():
        for rows in chunks(loss_rows[dist.rank::dist.world], bs):
            loss, k = backend.eval_loss(backend.train_batch(rows))
            tot += float(loss) * k
            cnt += k
        for rows in chunks(metric_rows[dist.rank::dist.world], bs):
            texts = backend.generate(rows)
            gens_local += [{"id": r["id"], "text": t} for r, t in zip(rows, texts)]
    tot, cnt = dist.sum([tot, cnt])
    val_loss = tot / cnt if cnt else None
    gens = dist.gather(gens_local)
    backend.train_mode(True)
    val_metric = None
    if metric_rows:
        by_id = {g["id"]: g["text"] for g in gens}
        preds, truth = [], []
        for r in metric_rows:
            p = parse_model_text(by_id.get(r["id"]))
            preds.append({f: p[f] for f in FIELDS} if p else None)
            truth.append({f: r.get(f) for f in FIELDS})
        val_metric = metrics(preds, truth)[VAL_METRIC_NAME]
        for g in gens:
            g["parsed"] = parse_model_text(g["text"]) is not None
    return val_loss, val_metric, gens


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def lr_lambda(warmup: int, total: int):
    def f(step: int) -> float:
        if step < warmup:
            return (step + 1) / max(1, warmup)
        prog = (step - warmup) / max(1, total - warmup)
        return 0.5 * (1.0 + math.cos(math.pi * min(1.0, prog)))
    return f


def ensure_smoke_data(a, dist: Dist) -> None:
    if dist.is_main and not ((a.data_dir / "train.jsonl").is_file() and (a.results_dir / "train" / "labels.json").is_file()):
        cmd = [sys.executable, str(Path(__file__).with_name("prepare_data.py")), "--smoke",
               "--data-dir", str(a.data_dir), "--results-dir", str(a.results_dir)]
        print(f"[train_lora] สร้างข้อมูล smoke: {' '.join(cmd)}", flush=True)
        subprocess.run(cmd, check=True)
    dist.barrier()


def versions() -> dict:
    out = {"python": platform.python_version()}
    for m in ("torch", "transformers", "peft"):
        try:
            out[m] = __import__(m).__version__
        except Exception:  # noqa: BLE001
            out[m] = None
    return out


def gpu_names(dist: Dist) -> list[str]:
    if not dist.cuda:
        return []
    import torch
    return dist.gather([torch.cuda.get_device_name(dist.device)])


def run(a) -> int:
    t_proc = time.time()
    dist = Dist(a.device)
    import torch
    if not dist.cuda and a.cpu_threads > 0:
        torch.set_num_threads(a.cpu_threads)  # กัน thread oversubscription ของโมเดลจิ๋วบน CPU
    seed_everything(SEED)
    smoke = bool(a.smoke)
    out_dir: Path = a.out_dir
    res_train = a.results_dir / "train"
    weights_dir = res_train / "weights"
    logf = out_dir / "train.log"

    def log(msg: str) -> None:
        if dist.is_main:
            line = f"[{utc_ms()}] {msg}"
            print(line, flush=True)
            with open(logf, "a", encoding="utf-8") as fh:
                fh.write(line + "\n")

    if dist.is_main:
        out_dir.mkdir(parents=True, exist_ok=True)
        res_train.mkdir(parents=True, exist_ok=True)
    if smoke:
        ensure_smoke_data(a, dist)
    dist.barrier()

    labels = load_labels(a.results_dir)
    system_prompt = build_system_prompt(labels)
    prompt_sha = hashlib.sha256(system_prompt.encode("utf-8")).hexdigest()
    train_all = load_rows(a.data_dir, "train")
    val_all = load_rows(a.data_dir, "val")
    train_rows = [r for r in train_all if r.get("complete")]
    if a.limit_train:
        train_rows = train_rows[:a.limit_train]
    val_loss_rows = [r for r in val_all if r.get("complete")]
    if a.val_loss_limit:
        keep = set(order([r["id"] for r in val_loss_rows])[:a.val_loss_limit])
        val_loss_rows = [r for r in val_loss_rows if r["id"] in keep]
    val_metric_rows = []
    if a.val_metric_limit != 0:
        ids = order([r["id"] for r in val_all])
        keep = set(ids if a.val_metric_limit < 0 else ids[:a.val_metric_limit])
        val_metric_rows = [r for r in val_all if r["id"] in keep]

    world = dist.world
    if a.batch_size % (a.per_device_batch * world):
        raise ValueError(f"--batch-size {a.batch_size} ต้องหารด้วย per-device-batch × world ({a.per_device_batch}×{world}) ลงตัว")
    accum = a.batch_size // (a.per_device_batch * world)
    steps_per_epoch = len(train_rows) // a.batch_size
    if steps_per_epoch < 1:
        raise ValueError(f"ข้อมูลเทรน {len(train_rows)} แถว น้อยกว่า batch_size {a.batch_size}")
    total_steps = steps_per_epoch * a.epochs
    if a.max_steps and a.max_steps > 0:
        total_steps = min(total_steps, a.max_steps)
    warmup = a.warmup_steps if a.warmup_steps >= 0 else max(1, math.ceil(0.03 * total_steps))

    backend_name = a.backend if a.backend != "auto" else ("stub" if smoke else "hf")
    log(f"tag={TAG} seed={SEED} backend={backend_name} world={world} device={dist.device} "
        f"train={len(train_rows)}/{len(train_all)} val_loss={len(val_loss_rows)} val_metric={len(val_metric_rows)} "
        f"steps/epoch={steps_per_epoch} total_steps={total_steps} accum={accum}")
    backend = (StubBackend if backend_name == "stub" else HFBackend)(a, dist, system_prompt)
    binfo = backend.info()
    log(f"params total={binfo['params_total']:,} trainable={binfo['params_trainable']:,}")

    params = backend.trainable_parameters()
    opt = torch.optim.AdamW(params, lr=a.lr, weight_decay=a.weight_decay)
    sched = torch.optim.lr_scheduler.LambdaLR(opt, lr_lambda(warmup, total_steps))

    gpus = world if dist.cuda else 0
    config = {
        "tag": TAG, "nonce": NONCE, "seed": SEED, "method": "lora", "base_model": BASE_MODEL,
        "model_path": str(a.model), "lora_rank": a.lora_rank, "lora_alpha": a.lora_alpha,
        "lora_dropout": LORA_DROPOUT, "epochs": a.epochs, "batch_size": a.batch_size,
        "per_device_batch_size": a.per_device_batch, "gradient_accumulation_steps": accum,
        "learning_rate": a.lr, "weight_decay": a.weight_decay, "lr_scheduler": "cosine",
        "warmup_steps": warmup, "image_size": a.image_size,
        "image_preprocess": "resize long side to image_size keep aspect, each side rounded to multiple of 32, "
                            "BICUBIC, RGB (ai/train/train_lora.py model_image_bytes → PNG for serving)",
        "gpus": gpus, "world_size": world, "device": dist.device.type, "gpu_names": gpu_names(dist),
        "max_tokens": MAX_TOKENS, "temperature": 0,
        "train_rows": len(train_rows), "val_rows": len(val_all), "val_loss_rows": len(val_loss_rows),
        "val_metric_rows": len(val_metric_rows), "steps_per_epoch": steps_per_epoch, "total_steps": total_steps,
        "val_metric": f"{VAL_METRIC_NAME} (%) = ai.common.hw.metrics on validation subset "
                      f"(order(ids)[:{a.val_metric_limit}] · greedy · max_new_tokens={MAX_TOKENS})",
        "selection": "highest val_metric, tie → lowest val_loss (validation only)",
        "prompt_sha256": prompt_sha, "baseline": {"model": BASE_MODEL, "adapter": None,
                                                  "served_model_name": SERVED_BASE_NAME},
        "served_model_name": SERVED_LORA_NAME,
        "max_train_minutes": a.max_train_minutes, "smoke": smoke, **binfo,
        "versions": versions(), "started_utc": utc_ms(), "status": "running", "selected_checkpoint": None,
    }
    if dist.is_main:
        write_json(res_train / "train-config.json", config)
        tlog = CsvLog(res_train / "train-log.csv", TRAIN_LOG_FIELDS)
        vlog = CsvLog(res_train / "val-log.csv", VAL_LOG_FIELDS)
    train_hist: list[dict] = []
    val_hist: list[dict] = []
    ckpt_dir = out_dir / "checkpoints"
    budget_s = a.max_train_minutes * 60.0
    eval_cost = [a.eval_estimate_sec]

    def do_eval(epoch: float, step: int, adapter: bool = True, name: str | None = None) -> dict:
        t = time.time()
        vloss, vmetric, gens = evaluate(backend, dist, val_loss_rows, val_metric_rows, a.eval_batch_size, adapter)
        eval_cost[0] = time.time() - t
        rec = {"epoch": round(epoch, 4), "step": step, "val_loss": vloss, "val_metric": vmetric, "checkpoint": name}
        if name:
            if dist.is_main:
                backend.save_adapter(ckpt_dir / name)
            dist.barrier()
        if dist.is_main:
            vlog.row(tag=TAG, ts_utc=utc_ms(), epoch=f"{epoch:.4f}", step=step,
                     val_loss=_fmt(vloss, ".6f"), val_metric=_fmt(vmetric, ".1f"))
            gdir = ckpt_dir / (name or "epoch-0-baseline")
            gdir.mkdir(parents=True, exist_ok=True)
            with open(gdir / "val_generations.jsonl", "w", encoding="utf-8") as fh:
                for g in gens:
                    fh.write(json.dumps(g, ensure_ascii=False) + "\n")
            val_hist.append(rec)
            vl = "-" if vloss is None else f"{vloss:.4f}"
            log(f"VAL epoch {rec['epoch']} step {step}: val_loss={vl} {VAL_METRIC_NAME}={vmetric} "
                f"({eval_cost[0]:.0f}s){' [no adapter]' if not adapter else ''}")
        return rec

    if a.val_before:
        do_eval(0.0, 0, adapter=False)

    t_train0 = time.time()
    step, stop_reason = 0, "completed"
    step_times: list[float] = []
    backend.train_mode(True)
    if dist.cuda:
        torch.cuda.reset_peak_memory_stats(dist.device)
    per_rank = a.per_device_batch * accum
    last_eval_step = None
    epoch_i = 0
    while step < total_steps:
        idx = list(range(len(train_rows)))
        random.Random(SEED + epoch_i).shuffle(idx)
        micro = []  # micro-batch ของ rank นี้ เรียงตาม step
        for s in range(steps_per_epoch):
            g = idx[s * a.batch_size:(s + 1) * a.batch_size]
            mine = g[dist.rank * per_rank:(dist.rank + 1) * per_rank]
            for m in range(accum):
                micro.append([train_rows[i] for i in mine[m * a.per_device_batch:(m + 1) * a.per_device_batch]])
        n_steps_epoch = min(steps_per_epoch, total_steps - step)
        micro = micro[:n_steps_epoch * accum]
        loader = torch.utils.data.DataLoader(micro, batch_size=None, shuffle=False, num_workers=a.num_workers,
                                             collate_fn=backend.train_batch,
                                             pin_memory=dist.cuda, prefetch_factor=2 if a.num_workers else None)
        it = iter(loader)
        stopped = False
        for _ in range(n_steps_epoch):
            # งบเวลา: เวลาที่ใช้ + 1 step + val รอบสุดท้าย + เวลาแพ็ก ต้องไม่เกิน max_train_minutes
            elapsed = time.time() - t_proc
            avg_step = sum(step_times[-20:]) / len(step_times[-20:]) if step_times else 0.0
            over = elapsed + avg_step + eval_cost[0] + a.finalize_reserve_sec > budget_s
            if dist.any(over):
                stop_reason, stopped = "time_budget", True
                break
            ts = time.time()
            loss_sum = tok_sum = 0.0
            for m in range(accum):
                batch = next(it)
                sync = m == accum - 1 or world == 1
                ctx = backend.module.no_sync() if (not sync and hasattr(backend.module, "no_sync")) else nullcontext()
                with ctx:
                    loss, k = backend.loss(batch)
                    (loss / accum).backward()
                loss_sum += float(loss.detach()) * k
                tok_sum += k
            loss_sum, tok_sum = dist.sum([loss_sum, tok_sum])
            torch.nn.utils.clip_grad_norm_(params, a.max_grad_norm)
            lr_now = opt.param_groups[0]["lr"]
            opt.step()
            sched.step()
            opt.zero_grad(set_to_none=True)
            step += 1
            step_times.append(time.time() - ts)
            train_loss = loss_sum / tok_sum if tok_sum else float("nan")
            mem = 0.0
            if dist.cuda:
                mem = torch.cuda.max_memory_allocated(dist.device) / 2 ** 20
                torch.cuda.reset_peak_memory_stats(dist.device)
            if dist.is_main:
                ep = step / steps_per_epoch
                tlog.row(tag=TAG, ts_utc=utc_ms(), step=step, epoch=f"{ep:.4f}", train_loss=f"{train_loss:.6f}",
                         lr=f"{lr_now:.6e}", gpu_mem_mb=f"{mem:.1f}")
                train_hist.append({"step": step, "epoch": ep, "train_loss": train_loss, "lr": lr_now})
                if step % a.log_every == 0 or step == 1:
                    rec = [t["train_loss"] for t in train_hist[-a.log_every:]]
                    log(f"step {step}/{total_steps} epoch {ep:.3f} loss {sum(rec) / len(rec):.4f} lr {lr_now:.2e} "
                        f"mem {mem:.0f}MB elapsed {(time.time() - t_proc) / 60:.1f}min")
        del it, loader
        if stopped:
            break
        epoch_i += 1
        if step % steps_per_epoch == 0 or step >= total_steps:
            do_eval(step / steps_per_epoch, step, name=f"epoch-{epoch_i}" if step % steps_per_epoch == 0
                    else f"step-{step}")
            last_eval_step = step
    if step > 0 and last_eval_step != step:
        do_eval(step / steps_per_epoch, step, name=f"step-{step}")
    train_seconds = time.time() - t_train0
    if step == 0:
        raise RuntimeError("ไม่ได้เทรนเลยสัก step (งบเวลาไม่พอ?)")

    # ---- เลือก checkpoint จาก validation เท่านั้น แล้วแพ็ก ----
    rc = 0
    if dist.is_main:
        cands = [v for v in val_hist if v["checkpoint"]]
        if any(v["val_metric"] is not None for v in cands):
            best = max(cands, key=lambda v: (v["val_metric"] if v["val_metric"] is not None else -1.0,
                                             -(v["val_loss"] if v["val_loss"] is not None else math.inf)))
        else:
            best = min(cands, key=lambda v: v["val_loss"] if v["val_loss"] is not None else math.inf)
        adapter_dir = weights_dir / "adapter"
        shutil.rmtree(adapter_dir, ignore_errors=True)
        weights_dir.mkdir(parents=True, exist_ok=True)
        shutil.copytree(ckpt_dir / best["checkpoint"], adapter_dir,
                        ignore=shutil.ignore_patterns("val_generations.jsonl"))
        tar_path = weights_dir / RELEASE_ASSET
        make_tar_gz(adapter_dir, tar_path)
        tar_entry = file_entry(tar_path)
        adapter_files = [file_entry(p, p.relative_to(adapter_dir).as_posix())
                         for p in sorted(adapter_dir.rglob("*")) if p.is_file()]
        base0 = next((v for v in val_hist if v["checkpoint"] is None), None)
        tlog.close()
        vlog.close()
        plot_curves(train_hist, val_hist, res_train / "curves.png",
                    f"{TAG} · Qwen3-VL-2B-Instruct + LoRA (r={a.lora_rank})" + (" · SMOKE stub" if smoke else ""))
        final_loss = train_hist[-1]["train_loss"] if train_hist else None
        config.update({
            "status": "ok", "stop_reason": stop_reason, "steps_done": step,
            "epochs_done": round(step / steps_per_epoch, 4), "train_seconds": round(train_seconds, 1),
            "elapsed_seconds": round(time.time() - t_proc, 1), "selected_checkpoint": best["checkpoint"],
            "best_epoch": best["epoch"], "best_val_metric": best["val_metric"], "best_val_loss": best["val_loss"],
            "final_train_loss": final_loss, "finished_utc": utc_ms(),
        })
        write_json(res_train / "train-config.json", config)
        card = {
            "tag": TAG, "nonce": NONCE, "seed": SEED, "base_model": BASE_MODEL, "method": "lora",
            "train_seconds": round(train_seconds, 1), "best_epoch": best["epoch"],
            "selected_checkpoint": best["checkpoint"], "files": [tar_entry],
            "adapter_files": adapter_files, "created_utc": utc_ms(), "smoke": smoke, "backend": binfo["backend"],
            "lora": {"r": a.lora_rank, "alpha": a.lora_alpha, "dropout": LORA_DROPOUT,
                     "target_modules": list(LORA_TARGET_MODULES), "scope": "language model only"},
            "image_size": a.image_size, "max_tokens": MAX_TOKENS, "prompt_sha256": prompt_sha,
            "val_metric_name": VAL_METRIC_NAME, "best_val_metric": best["val_metric"],
            "best_val_loss": best["val_loss"],
            "baseline_val_metric": base0["val_metric"] if base0 else None,
            "baseline": {"model": BASE_MODEL, "adapter": None, "served_model_name": SERVED_BASE_NAME},
            "serve": {"served_model_name": SERVED_LORA_NAME,
                      "command": "ai/serve/serve_vllm.sh start both --adapter ~/hw/results/train/weights/adapter"},
            "evaluations": val_hist, "stop_reason": stop_reason,
        }
        write_json(res_train / "model-card.json", card)
        log("DONE " + json.dumps({"selected": best["checkpoint"], "best_val_metric": best["val_metric"],
                                  "best_val_loss": best["val_loss"], "train_seconds": round(train_seconds, 1),
                                  "stop_reason": stop_reason, RELEASE_ASSET: tar_entry["sha256"]}))
    dist.barrier()
    dist.close()
    return rc


def parse_args(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--smoke", action="store_true", help="CPU · stub โมเดลจิ๋ว · ข้อมูล smoke ของ prepare_data")
    ap.add_argument("--backend", choices=["auto", "hf", "stub"], default="auto",
                    help="auto = stub เมื่อ --smoke ไม่เช่นนั้น hf")
    ap.add_argument("--data-dir", type=Path, help="ค่าเริ่ม ~/hw/data (smoke: ~/hw/smoke/data)")
    ap.add_argument("--results-dir", type=Path, help="ค่าเริ่ม ~/hw/results (smoke: ~/hw/smoke/results)")
    ap.add_argument("--out-dir", type=Path, help="checkpoints + train.log (ค่าเริ่ม ~/hw/runs/train · smoke: ~/hw/smoke/runs/train)")
    ap.add_argument("--model", default=BASE_MODEL, help="HF id หรือ path ของโมเดลตั้งต้น (ค่าที่บันทึกเป็น base_model คือ "
                                                       f"{BASE_MODEL} เสมอ)")
    ap.add_argument("--device", choices=["auto", "cuda", "cpu"], default="auto")
    ap.add_argument("--epochs", type=int)
    ap.add_argument("--batch-size", type=int, help="global batch (per-device × gpus × grad-accum)")
    ap.add_argument("--per-device-batch", type=int)
    ap.add_argument("--lr", type=float)
    ap.add_argument("--weight-decay", type=float, default=0.0)
    ap.add_argument("--warmup-steps", type=int, default=-1, help="-1 = 3%% ของ step ทั้งหมด")
    ap.add_argument("--max-grad-norm", type=float, default=1.0)
    ap.add_argument("--lora-rank", type=int)
    ap.add_argument("--lora-alpha", type=int, help="ค่าเริ่ม = 2 × rank")
    ap.add_argument("--image-size", type=int, help="ด้านยาวหลังขยาย (px) · 0 = ใช้ขนาดเดิม")
    ap.add_argument("--attn", default="sdpa", help="attn_implementation (sdpa · flash_attention_2 · eager)")
    ap.add_argument("--no-gradient-checkpointing", dest="gradient_checkpointing", action="store_false")
    ap.add_argument("--max-train-minutes", type=float, help="งบเวลาทั้ง process (ค่าเริ่ม 50 · ช่วง train ≤ 60)")
    ap.add_argument("--finalize-reserve-sec", type=float, default=90.0)
    ap.add_argument("--eval-estimate-sec", type=float, default=180.0, help="ประมาณเวลา val ก่อนวัดจริงครั้งแรก")
    ap.add_argument("--val-metric-limit", type=int, help="จำนวนภาพ val ที่ generate เพื่อคิด acc_mean · -1 = ทั้งหมด · 0 = ไม่คิด")
    ap.add_argument("--val-loss-limit", type=int, default=0, help="0 = ทุกแถว complete ของ val")
    ap.add_argument("--no-val-before", dest="val_before", action="store_false",
                    help="ไม่วัด epoch 0 (โมเดลไม่ใส่ adapter) ก่อนเทรน")
    ap.add_argument("--eval-batch-size", type=int)
    ap.add_argument("--max-steps", type=int, default=0, help="จำกัดจำนวน optimizer step (ซ้อม)")
    ap.add_argument("--limit-train", type=int, default=0, help="ใช้แถวเทรนแค่ N แถวแรก (ซ้อม)")
    ap.add_argument("--num-workers", type=int)
    ap.add_argument("--log-every", type=int, default=10)
    ap.add_argument("--cpu-threads", type=int, help="torch threads เมื่อรันบน CPU (ค่าเริ่ม smoke 2 · ปกติ 0 = ไม่ตั้ง)")
    a = ap.parse_args(argv)

    smoke = a.smoke
    base = HW_HOME / "smoke" if smoke else HW_HOME
    a.data_dir = (a.data_dir or base / "data").expanduser()
    a.results_dir = (a.results_dir or base / "results").expanduser()
    a.out_dir = (a.out_dir or base / "runs" / "train").expanduser()
    defaults = ({"epochs": 3, "batch_size": 4, "per_device_batch": 2, "lr": 2e-2, "lora_rank": 8,
                 "image_size": 64, "max_train_minutes": 10.0, "val_metric_limit": -1, "eval_batch_size": 4,
                 "num_workers": 0, "cpu_threads": 2}
                if smoke else
                {"epochs": 2, "batch_size": 16, "per_device_batch": 8, "lr": 2e-4, "lora_rank": 16,
                 "image_size": 448, "max_train_minutes": 50.0, "val_metric_limit": 300, "eval_batch_size": 16,
                 "num_workers": 4, "cpu_threads": 0})
    for k, v in defaults.items():
        if getattr(a, k) is None:
            setattr(a, k, v)
    if a.lora_alpha is None:
        a.lora_alpha = 2 * a.lora_rank
    if smoke and a.device == "auto":
        a.device = "cpu"
    if a.max_train_minutes > 60:
        ap.error("--max-train-minutes ต้องไม่เกิน 60 (ช่วง train ≤ 60 นาที)")
    return a


def main(argv=None) -> int:
    a = parse_args(argv)
    try:
        return run(a)
    except Exception as exc:  # noqa: BLE001
        print(f"[train_lora] ผิดพลาด: {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
        if os.environ.get("TRAIN_LORA_TRACEBACK", "1") == "1":
            import traceback
            traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
