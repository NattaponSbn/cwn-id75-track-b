#!/usr/bin/env python3
"""จับภาพ Live Training Dashboard ทุก 20 วินาที (timelapse) แล้ว scp ขึ้นเครื่องเช่าทันที

  python3 dashboard/capture.py --phase train --remote root@HOST --port 12345
  python3 dashboard/capture.py --once --phase train --out /tmp/frames --no-upload \
      --url "file://$PWD/dashboard/index.html?demo=1"

- ตารางเวลาไม่ไหล: t_k = start + interval*k (จับช้าไปรอบหนึ่งไม่ทำให้รอบถัดไปเลื่อน)
- viewport 1280x720 · JPEG quality 70 · ชื่อ {phase}_{NNNN}.jpg ต่อจากไฟล์ล่าสุดของ phase
- อัปโหลดไป ~/evidence/evidence/live/timelapse/frames/ ล้มเหลวลองใหม่ 2 ครั้ง แล้วบันทึก capture.log
"""
import argparse
import re
import signal
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
REMOTE_DIR = "~/evidence/evidence/live/timelapse/frames/"
MAX_BYTES = 150 * 1024
QUALITY = 70
UPLOAD_RETRIES = 2

_stop = False


def utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Logger:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path

    def __call__(self, msg: str):
        line = f"{utc()} {msg}"
        print(line, flush=True)
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(line + "\n")


def next_index(out: Path, phase: str) -> int:
    pat = re.compile(rf"^{re.escape(phase)}_(\d{{4,}})\.jpg$")
    best = 0
    for p in out.glob(f"{phase}_*.jpg"):
        m = pat.match(p.name)
        if m:
            best = max(best, int(m.group(1)))
    return best + 1


def ssh_opts(port):
    o = ["-o", "BatchMode=yes", "-o", "ConnectTimeout=10",
         "-o", "StrictHostKeyChecking=accept-new"]
    return o, (["-p", str(port)] if port else []), (["-P", str(port)] if port else [])


def ensure_remote_dir(remote, port, log):
    o, p, _ = ssh_opts(port)
    r = subprocess.run(["ssh", *o, *p, remote, f"mkdir -p {REMOTE_DIR}"],
                       capture_output=True, text=True, timeout=30)
    if r.returncode != 0:
        log(f"WARN mkdir remote failed rc={r.returncode}: {r.stderr.strip()[:200]}")


def upload(path: Path, remote, port, log) -> bool:
    o, _, P = ssh_opts(port)
    for attempt in range(1 + UPLOAD_RETRIES):
        try:
            r = subprocess.run(["scp", "-q", *o, *P, str(path), f"{remote}:{REMOTE_DIR}"],
                               capture_output=True, text=True, timeout=40)
            if r.returncode == 0:
                return True
            err = r.stderr.strip()[:200]
        except subprocess.TimeoutExpired:
            err = "timeout"
        log(f"ERROR upload {path.name} attempt {attempt + 1}/{1 + UPLOAD_RETRIES}: {err}")
        time.sleep(1)
    log(f"FAIL upload {path.name} giving up")
    return False


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--phase", choices=["train", "eval"], required=True)
    ap.add_argument("--interval", type=float, default=20)
    ap.add_argument("--url", default="http://127.0.0.1:8765")
    ap.add_argument("--out", default=str(HERE / "runtime" / "frames"))
    ap.add_argument("--remote", help="user@host ของเครื่องเช่า")
    ap.add_argument("--port", type=int, help="พอร์ต ssh ของเครื่องเช่า")
    ap.add_argument("--once", action="store_true", help="จับ 1 ภาพแล้วจบ")
    ap.add_argument("--no-upload", action="store_true")
    ap.add_argument("--max-frames", type=int, default=0, help="0 = ไม่จำกัด (train 180 ภาพ/60 นาที)")
    ap.add_argument("--log", default=str(HERE / "runtime" / "capture.log"))
    a = ap.parse_args(argv)

    if not a.no_upload and not a.remote:
        ap.error("ต้องใส่ --remote user@host หรือใช้ --no-upload")

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    log = Logger(Path(a.log))

    from playwright.sync_api import sync_playwright

    def on_sig(*_):
        global _stop
        _stop = True
    signal.signal(signal.SIGINT, on_sig)
    signal.signal(signal.SIGTERM, on_sig)

    if not a.no_upload:
        ensure_remote_dir(a.remote, a.port, log)

    idx = next_index(out, a.phase)
    count = 0
    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=["--no-sandbox"])
        ctx = browser.new_context(viewport={"width": 1280, "height": 720}, device_scale_factor=1)
        page = ctx.new_page()
        page.goto(a.url, wait_until="load")
        page.wait_for_timeout(1500)
        log(f"start phase={a.phase} url={a.url} first_index={idx} interval={a.interval}")

        start = time.time()
        k = 0
        while not _stop:
            target = start + a.interval * k
            while not _stop:
                d = target - time.time()
                if d <= 0:
                    break
                time.sleep(min(d, 0.5))
            if _stop:
                break
            late = time.time() - target
            if late > a.interval:  # ตกรอบ: ข้ามรอบที่เลยไปแล้ว ไม่ยิงรัว
                k += int(late // a.interval)
                log(f"WARN behind schedule {late:.1f}s, skipping to k={k}")
            k += 1
            path = out / f"{a.phase}_{idx:04d}.jpg"
            try:
                page.screenshot(path=str(path), type="jpeg", quality=QUALITY,
                                clip={"x": 0, "y": 0, "width": 1280, "height": 720})
            except Exception as e:  # noqa: BLE001
                log(f"ERROR screenshot {path.name}: {e}")
                if a.once:
                    return 1
                try:
                    page.reload(wait_until="load")
                except Exception:  # noqa: BLE001
                    pass
                continue
            size = path.stat().st_size
            msg = f"captured {path.name} {size} bytes"
            if size > MAX_BYTES:
                msg += f" WARN exceeds {MAX_BYTES} bytes (150 KB)"
            log(msg)
            ok = True
            if not a.no_upload:
                ok = upload(path, a.remote, a.port, log)
                if ok:
                    log(f"uploaded {path.name}")
            idx += 1
            count += 1
            if a.once or (a.max_frames and count >= a.max_frames):
                browser.close()
                return 0 if ok else 2
        browser.close()
    log(f"stopped after {count} frames")
    return 0


if __name__ == "__main__":
    sys.exit(main())
