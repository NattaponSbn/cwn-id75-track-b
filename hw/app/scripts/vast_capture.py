#!/usr/bin/env python3
"""จับภาพ/อัดวิดีโอหน้า Vast.ai ด้วย Playwright (sync API) โดยเบลอข้อมูลส่วนตัวก่อนจับทุกภาพ

โหมดย่อย
  snapshot   ภาพล่าสุดของหน้า Instances สำหรับช่องซ้ายบนของ Live Training Dashboard
             python3 scripts/vast_capture.py snapshot --storage-state ~/secure/vast_state.json \\
                 --out dashboard/runtime/vast.jpg --interval 30
  backcheck  วิดีโอย้อนตรวจหลังลบเครื่อง (ขั้นที่ 7 ข้อ 4): หน้า Billing -> หน้า Instances ที่ว่าง
             python3 scripts/vast_capture.py backcheck --storage-state ~/secure/vast_state.json \\
                 --out vast_backcheck.mp4 --nonce <nonce 12 ตัว>
  --selftest ทดสอบในเครื่องด้วยหน้า HTML ปลอม (file://) ไม่ใช้อินเทอร์เน็ต/GPU/Vast.ai
             python3 scripts/vast_capture.py --selftest [--keep]

ความเป็นส่วนตัว / ความปลอดภัย
- เบลอ (CSS filter blur) อีเมล ยอดเงินคงเหลือ และข้อความที่ดูเป็น API key ด้วยรายการค่าคงที่
  BLUR_SELECTORS + TEXT_PATTERNS + LABEL_PATTERNS + SCOPED_PATTERNS ที่ฉีดเป็น init script 2 ชั้น:
  (1) stylesheet <style data-vc-style> ของ BLUR_SELECTORS (มีผลตั้งแต่ paint แรก)
  (2) สแกนข้อความด้วย regex ทุกครั้งที่ DOM เปลี่ยน (MutationObserver) แล้วติด inline filter
  แล้วตรวจซ้ำด้วย computed style ก่อน/หลังจับทุกภาพ
  ถ้ายังพบข้อความอ่อนไหวที่ไม่ถูกเบลอ จะไม่เขียนภาพ (snapshot) หรือทิ้งวิดีโอ (backcheck)
- storage state ถูกส่งให้ Playwright เป็น path เท่านั้น สคริปต์ไม่อ่าน ไม่พิมพ์ ไม่บันทึกค่าในไฟล์นั้น
  ปฏิเสธ path ที่อยู่ในโฟลเดอร์แอป และปฏิเสธการรันบนเครื่องเช่า (พบ ~/hw/PHASE)
- ทุกคำขอเครือข่ายของเบราว์เซอร์ถูกกรอง: อนุญาตเฉพาะ https/wss ไปยัง vast.ai และ *.vast.ai
  (และ file:/data:/blob: ในเครื่อง) ที่เหลือถูก abort แล้วรายงานเฉพาะชื่อ host
- ไฟล์ผลลัพธ์เขียนแบบ atomic (ไฟล์ชั่วคราวในโฟลเดอร์เดียวกัน + os.replace)

ต้องใช้: pip install playwright ; ใช้ chromium ของ Playwright ; backcheck ต้องมี ffmpeg/ffprobe
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

APP = Path(__file__).resolve().parent.parent

# ---------------------------------------------------------------- ค่าคงที่
INSTANCES_URL = "https://cloud.vast.ai/instances/"
BILLING_URL = "https://cloud.vast.ai/billing/"
DEFAULT_TAG = "hw-75b-7fhuqx"            # แทร็ก B · examinee 75b
DEFAULT_SNAPSHOT_OUT = "dashboard/runtime/vast.jpg"
DEFAULT_BACKCHECK_OUT = "vast_backcheck.mp4"
VIEWPORT = {"width": 1280, "height": 720}
JPEG_QUALITY = 70
MP4_MAX_BYTES = 10 * 1024 * 1024
MP4_MAX_SECONDS = 60
CRF_LADDER = (28, 32, 36, 40, 45)
NONCE_RE = re.compile(r"^[a-z0-9]{12}$")
TAG_RE = re.compile(r"^hw-[0-9]+[ab]-[a-z0-9]{6}$")

ALLOWED_HOST_SUFFIX = "vast.ai"            # อนุญาต vast.ai และ *.vast.ai เท่านั้น
ALLOWED_REMOTE_SCHEMES = ("https", "wss")
LOCAL_SCHEMES = ("file", "data", "blob", "about")
LOGIN_PATH_HINTS = ("login", "signin", "sign-in", "sign_in", "/auth")

BLUR_FILTER = "blur(10px)"
RESCAN_MS = 500

# CSS selector ที่เบลอทั้ง element (ทดสอบความถูกต้องของ selector ใน --selftest)
BLUR_SELECTORS = (
    "input[type='email']",
    "input[type='password']",
    "a[href^='mailto:']",
    "[class*='email' i]", "[id*='email' i]", "[name*='email' i]", "[data-testid*='email' i]",
    "[class*='balance' i]", "[id*='balance' i]", "[data-testid*='balance' i]",
    "[class*='credit' i]", "[id*='credit' i]", "[data-testid*='credit' i]",
    "[class*='apikey' i]", "[class*='api-key' i]", "[class*='api_key' i]",
    "[id*='apikey' i]", "[id*='api-key' i]", "[id*='api_key' i]",
    "[name*='apikey' i]", "[name*='api_key' i]", "[name*='api-key' i]",
    "[data-testid*='apikey' i]", "[data-testid*='api-key' i]", "[data-testid*='api_key' i]",
)

# regex (ไวยากรณ์ที่ใช้ได้ทั้ง Python re และ JavaScript RegExp; flags: "i" = ไม่สนตัวพิมพ์)
# TEXT_PATTERNS: ข้อความ/ค่าใน input ที่ตรง -> เบลอ element ที่ถือข้อความนั้น
TEXT_PATTERNS = (
    {"kind": "email", "source": r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,}", "flags": ""},
    {"kind": "api_key", "source": r"\b(?:sk|pk|rk|api|key|token|secret|bearer)[-_ ][A-Za-z0-9_\-]{16,}", "flags": "i"},
    {"kind": "api_key", "source": r"\b[a-fA-F0-9]{32,}\b", "flags": ""},
    {"kind": "api_key",
     "source": r"(?=[A-Za-z0-9_\-]*?[0-9])(?=[A-Za-z0-9_\-]*?[A-Za-z])[A-Za-z0-9_\-]{44,}", "flags": ""},
    {"kind": "balance",
     "source": r"\b(?:account\s+)?(?:balance|credits?)\b\s*:?\s*-?\s*[$฿€£]\s*-?[\d,]*\d(?:\.\d+)?",
     "flags": "i"},
)
# LABEL_PATTERNS: ข้อความที่เป็นป้ายยอดเงินล้วน ๆ (ค่าอยู่ใน element ข้างเคียง) -> เบลอ element แม่
LABEL_PATTERNS = (
    {"kind": "balance_label",
     "source": r"^\s*(?:account\s+|credit\s+|available\s+|remaining\s+|current\s+)?(?:balance|credits?)\s*:?\s*$",
     "flags": "i"},
)
# SCOPED_PATTERNS: จำนวนเงินที่อยู่ในแถบหัว/เมนู (ยอดคงเหลือมักแสดงตรงนั้น) -> เบลอ
# ค่าเช่า $/hr ในตาราง instance และยอดของ instance ในตาราง Billing ไม่อยู่ใน scope จึงยังอ่านได้
SCOPED_PATTERNS = (
    {"kind": "balance_header", "source": r"-?[$฿€£]\s*-?[\d,]*\d(?:\.\d+)?", "flags": ""},
)
SCOPE_SELECTORS = (
    "header", "nav", "[role='banner']", "[role='navigation']",
    "[class*='navbar' i]", "[class*='topbar' i]", "[class*='appbar' i]", "[class*='app-bar' i]",
    "aside", "[class*='MuiDrawer-paper']",
)

CHROMIUM_ARGS = (
    "--no-sandbox",
    "--disable-background-networking",
    "--disable-component-update",
    "--disable-domain-reliability",
    "--disable-sync",
    "--no-pings",
    "--dns-prefetch-disable",
    "--metrics-recording-only",
    "--disable-features=OptimizationHints,MediaRouter,Translate,AutofillServerCommunication",
)

_stop = False


# ---------------------------------------------------------------- JS ที่ฉีด
INIT_JS = r"""
(() => {
  const CFG = /*CFG*/null;
  if (window.__vcPrivacy) return;
  const MARK = 'data-vc-blur';
  const SKIP = new Set(['SCRIPT', 'STYLE', 'NOSCRIPT', 'TEMPLATE', 'HEAD', 'TITLE']);
  const mk = p => ({kind: p.kind, re: new RegExp(p.source, p.flags)});
  const TEXT = CFG.text_patterns.map(mk), LABEL = CFG.label_patterns.map(mk), SCOPED = CFG.scoped_patterns.map(mk);
  const SCOPE = CFG.scope_selectors.join(',');
  const inOverlay = el => !!(el && el.closest && el.closest('[data-vc-overlay]'));
  const isRoot = el => !el || el === document.documentElement || el === document.body;
  function bigger(el) {
    const r = el.getBoundingClientRect();
    return r.width * r.height > 0.3 * innerWidth * innerHeight;
  }
  function apply(el, kind) {
    if (!el || el.nodeType !== 1 || isRoot(el) || inOverlay(el)) return 0;
    if (!el.hasAttribute(MARK)) el.setAttribute(MARK, kind);
    if (el.style.getPropertyValue('filter') !== CFG.filter || el.style.getPropertyPriority('filter') !== 'important')
      el.style.setProperty('filter', CFG.filter, 'important');
    return 1;
  }
  function classify(s, el, isInput) {
    const out = [];
    for (const p of TEXT) if (p.re.test(s)) out.push([p.kind, el]);
    if (!isInput) {
      const t = s.trim();
      for (const p of LABEL) if (p.re.test(t)) {
        const par = el.parentElement;
        if (par && !isRoot(par) && !bigger(par)) out.push([p.kind, par]);
        else { out.push([p.kind, el]); if (el.nextElementSibling) out.push([p.kind, el.nextElementSibling]); }
      }
    }
    if (SCOPE && el.closest(SCOPE)) for (const p of SCOPED) if (p.re.test(s)) out.push([p.kind, el]);
    return out;
  }
  function* sensitive() {
    const root = document.body || document.documentElement;
    if (!root) return;
    for (const sel of CFG.selectors) {
      let list = [];
      try { list = document.querySelectorAll(sel); } catch (e) { continue; }
      for (const el of list) if (!isRoot(el) && !inOverlay(el)) yield ['selector', el, el];
    }
    const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    while (w.nextNode()) {
      const n = w.currentNode, s = n.nodeValue, el = n.parentElement;
      if (!s || !el || SKIP.has(el.tagName) || inOverlay(el) || !s.trim()) continue;
      for (const [k, tgt] of classify(s, el, false)) yield [k, tgt, el];
    }
    for (const el of document.querySelectorAll('input, textarea')) {
      const v = el.value || '';
      if (v) for (const [k] of classify(v, el, true)) yield [k, el, el];
    }
  }
  function ensureStyle() {
    const host = document.head || document.documentElement;
    if (!host || document.querySelector('style[data-vc-style]')) return;
    const st = document.createElement('style');
    st.setAttribute('data-vc-style', '1');
    const ok = CFG.selectors.filter(s => { try { document.querySelector(s); return true; } catch (e) { return false; } });
    st.textContent = ok.concat(['[' + MARK + ']']).map(s => s + '{filter:' + CFG.filter + ' !important}').join('\n') +
      '\n[data-vc-overlay]{filter:none !important}';
    host.appendChild(st);
  }
  function scan() { ensureStyle(); let n = 0; for (const [k, tgt] of sensitive()) n += apply(tgt, k); return n; }
  function blurFilter(el) {
    for (let a = el; a && a.nodeType === 1; a = a.parentElement) {
      const f = getComputedStyle(a).filter || '';
      if (f.indexOf('blur(') >= 0) return f;
    }
    return '';
  }
  function visible(el) {
    if (!el.getClientRects().length) return false;
    const cs = getComputedStyle(el);
    return cs.visibility !== 'hidden' && cs.display !== 'none';
  }
  function leaks() {
    const out = [];
    for (const [k, tgt, src] of sensitive())
      if (visible(src) && !blurFilter(src)) out.push({kind: k, tag: src.tagName.toLowerCase()});
    return out;
  }
  function textHolders(needle) {
    const res = [];
    const root = document.body || document.documentElement;
    const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    while (w.nextNode()) {
      const n = w.currentNode, el = n.parentElement;
      if (el && !inOverlay(el) && !SKIP.has(el.tagName) && (n.nodeValue || '').includes(needle)) res.push(el);
    }
    for (const el of document.querySelectorAll('input, textarea')) if ((el.value || '').includes(needle)) res.push(el);
    return res;
  }
  function probe(needles) {
    const out = {};
    for (const nd of needles) {
      const els = textHolders(nd);
      const filters = els.map(blurFilter);
      out[nd] = {found: els.length, blurred: els.length > 0 && filters.every(f => !!f), filter: filters[0] || getComputedStyle(els[0] || document.body).filter};
    }
    return out;
  }
  function hasText(needle) { return textHolders(needle).some(visible); }
  function highlight(needle) {
    const el = textHolders(needle).find(visible);
    if (!el) return false;
    const row = el.closest('tr, [role="row"], li') || el;
    row.scrollIntoView({block: 'center', inline: 'nearest'});
    row.style.setProperty('outline', '3px solid #ffd400', 'important');
    row.style.setProperty('outline-offset', '-2px', 'important');
    return true;
  }
  function overlay() {
    if (!CFG.overlay_nonce) return;
    const host = document.body || document.documentElement;
    if (!host) return;
    let d = document.querySelector('[data-vc-overlay]');
    if (!d) {
      d = document.createElement('div');
      d.setAttribute('data-vc-overlay', '1');
      d.style.cssText = 'position:fixed;right:10px;bottom:10px;z-index:2147483647;background:rgba(0,0,0,.85);' +
        'color:#fff;font:700 18px/1.35 ui-monospace,Menlo,Consolas,monospace;padding:7px 12px;border-radius:6px;' +
        'border:2px solid #ffd400;pointer-events:none;white-space:pre;text-align:right;filter:none';
      host.appendChild(d);
    }
    const t = new Date().toISOString().slice(0, 19).replace('T', ' ') + ' UTC\nnonce ' + CFG.overlay_nonce;
    if (d.textContent !== t) d.textContent = t;
  }
  function overlayText() { const d = document.querySelector('[data-vc-overlay]'); return d ? d.textContent : ''; }
  function badSelectors() {
    const bad = [];
    for (const sel of CFG.selectors.concat(CFG.scope_selectors)) { try { document.querySelectorAll(sel); } catch (e) { bad.push(sel); } }
    return bad;
  }
  let busy = false, paused = false;
  const setPaused = b => { paused = !!b; return paused; };
  const tick = () => { if (busy || paused) return; busy = true; try { scan(); overlay(); } catch (e) {} finally { busy = false; } };
  ensureStyle();
  const hasStyle = () => !!document.querySelector('style[data-vc-style]');
  window.__vcPrivacy = {scan, leaks, probe, hasText, highlight, overlayText, badSelectors, setPaused, hasStyle};  // setPaused: selftest only
  new MutationObserver(tick).observe(document, {childList: true, subtree: true, characterData: true});
  document.addEventListener('DOMContentLoaded', tick);
  setInterval(tick, CFG.rescan_ms);
  if (CFG.overlay_nonce) setInterval(overlay, 250);
  tick();
})();
"""


def build_init_js(overlay_nonce: str | None = None, extra_selectors=()) -> str:
    cfg = {
        "selectors": list(BLUR_SELECTORS) + list(extra_selectors),
        "text_patterns": list(TEXT_PATTERNS),
        "label_patterns": list(LABEL_PATTERNS),
        "scoped_patterns": list(SCOPED_PATTERNS),
        "scope_selectors": list(SCOPE_SELECTORS),
        "filter": BLUR_FILTER,
        "rescan_ms": RESCAN_MS,
        "overlay_nonce": overlay_nonce,
    }
    return INIT_JS.replace("/*CFG*/null", json.dumps(cfg))


def py_regex(p: dict) -> re.Pattern:
    return re.compile(p["source"], re.I if "i" in p["flags"] else 0)


def classify_text(s: str) -> set:
    """ฝั่ง Python ของกฎข้อความ (ใช้ทดสอบ regex ชุดเดียวกับที่ฉีดในหน้า) - ไม่รวม scope/selector"""
    kinds = {p["kind"] for p in TEXT_PATTERNS if py_regex(p).search(s)}
    kinds |= {p["kind"] for p in LABEL_PATTERNS if py_regex(p).search(s.strip())}
    return kinds


# ---------------------------------------------------------------- ยูทิลิตี
def utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def log(msg: str) -> None:
    print(f"{utc()} {msg}", flush=True)


def short_err(e: BaseException) -> str:
    s = str(e).strip().splitlines()
    return f"{type(e).__name__}: {s[0][:200] if s else ''}"


class UsageError(Exception):
    pass


class PrivacyError(Exception):
    pass


class LoginRequired(Exception):
    pass


def url_allowed(url: str) -> bool:
    try:
        p = urlsplit(url)
    except ValueError:
        return False
    scheme = (p.scheme or "").lower()
    if scheme in LOCAL_SCHEMES:
        return True
    if scheme not in ALLOWED_REMOTE_SCHEMES:
        return False
    host = (p.hostname or "").lower().rstrip(".")
    return host == ALLOWED_HOST_SUFFIX or host.endswith("." + ALLOWED_HOST_SUFFIX)


def check_target_url(url: str) -> str:
    if urlsplit(url).scheme.lower() not in ("https", "file") or not url_allowed(url):
        raise UsageError(f"URL ต้องเป็น https://*.vast.ai หรือ file:// (ได้ {urlsplit(url).scheme}://{urlsplit(url).hostname})")
    return url


def looks_like_login(url: str) -> bool:
    p = urlsplit(url)
    if p.scheme == "file":
        return False
    path = (p.path + "#" + p.fragment).lower()
    return any(h in path for h in LOGIN_PATH_HINTS)


def check_storage_state(path_s: str | None) -> Path | None:
    """ตรวจเฉพาะ metadata ของไฟล์ (ไม่อ่านเนื้อหา)"""
    if (Path.home() / "hw" / "PHASE").exists():
        raise UsageError("พบ ~/hw/PHASE ดูเหมือนรันบนเครื่องเช่า: ห้ามใช้ storage state บนเครื่องเช่า ให้รันบนเครื่องตัวเอง")
    if path_s is None:
        return None
    p = Path(path_s).expanduser().resolve()
    if not p.is_file():
        raise UsageError(f"ไม่พบไฟล์ storage state: {p}")
    try:
        p.relative_to(APP)
        raise UsageError("storage state อยู่ในโฟลเดอร์แอป/repository: ย้ายไปไว้นอก repository ก่อน (ห้าม commit)")
    except ValueError:
        pass
    for parent in p.parents:
        if (parent / ".git").exists():
            log(f"WARN storage state อยู่ใน git work tree ({parent}) ตรวจว่าไม่ถูก commit")
            break
    if os.name == "posix" and p.stat().st_mode & 0o077:
        log("WARN storage state อ่านได้โดยผู้ใช้อื่น แนะนำ chmod 600")
    return p


def atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        with open(tmp, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()


def jpeg_size(data: bytes) -> tuple[int, int]:
    """อ่านกว้าง/สูงจาก SOF marker ของ JPEG (stdlib)"""
    if data[:2] != b"\xff\xd8":
        raise ValueError("not a JPEG")
    i = 2
    while i + 9 < len(data):
        if data[i] != 0xFF:
            i += 1
            continue
        marker = data[i + 1]
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7 or marker == 0xFF:
            i += 1 if marker == 0xFF else 2
            continue
        seg = int.from_bytes(data[i + 2:i + 4], "big")
        if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
            h = int.from_bytes(data[i + 5:i + 7], "big")
            w = int.from_bytes(data[i + 7:i + 9], "big")
            return w, h
        i += 2 + seg
    raise ValueError("SOF marker not found")


# ---------------------------------------------------------------- เบราว์เซอร์
def open_context(pw, storage_state: Path | None, *, overlay_nonce=None, extra_selectors=(),
                 record_dir: str | None = None, headed: bool = False):
    """คืน (browser, context, blocked) - blocked = {host: จำนวนคำขอที่ถูกตัด}"""
    browser = pw.chromium.launch(headless=not headed, args=list(CHROMIUM_ARGS))
    kw = dict(viewport=VIEWPORT, device_scale_factor=1, bypass_csp=True, service_workers="block",
              locale="en-US", timezone_id="UTC", accept_downloads=False)
    if storage_state is not None:
        kw["storage_state"] = str(storage_state)   # ส่ง path ให้ Playwright อ่านเอง
    if record_dir:
        kw["record_video_dir"] = record_dir
        kw["record_video_size"] = VIEWPORT
    ctx = browser.new_context(**kw)
    blocked: dict[str, int] = {}

    def note(url):
        p = urlsplit(url)
        host = p.hostname or p.scheme or "?"
        blocked[host] = blocked.get(host, 0) + 1

    def on_route(route):
        url = route.request.url
        if url_allowed(url):
            route.continue_()
        else:
            note(url)
            route.abort("blockedbyclient")

    ctx.route("**/*", on_route)
    if hasattr(ctx, "route_web_socket"):
        def on_ws(ws):
            if url_allowed(ws.url):
                ws.connect_to_server()
            else:
                note(ws.url)
                ws.close()
        ctx.route_web_socket(re.compile(r".*"), on_ws)
    ctx.add_init_script(script=build_init_js(overlay_nonce, extra_selectors))
    return browser, ctx, blocked


def settle(page, seconds: float, idle_timeout_ms: int = 10000) -> None:
    try:
        page.wait_for_load_state("networkidle", timeout=idle_timeout_ms)
    except Exception:
        pass   # SPA ที่ poll ตลอดอาจไม่ idle
    page.wait_for_timeout(int(seconds * 1000))


def privacy_pass(page) -> int:
    """scan + ตรวจ computed style; ยังรั่วหลังลองซ้ำ -> PrivacyError (ไม่พิมพ์ข้อความที่รั่ว)"""
    n = page.evaluate("() => window.__vcPrivacy ? window.__vcPrivacy.scan() : -1")
    if n < 0:
        raise PrivacyError("privacy script ไม่ทำงานในหน้า")
    leaks = page.evaluate("() => window.__vcPrivacy.leaks()")
    if leaks:
        page.wait_for_timeout(300)
        page.evaluate("() => window.__vcPrivacy.scan()")
        leaks = page.evaluate("() => window.__vcPrivacy.leaks()")
    if leaks:
        kinds = sorted({x["kind"] for x in leaks})
        raise PrivacyError(f"พบข้อความอ่อนไหวที่ยังไม่ถูกเบลอ {len(leaks)} จุด ชนิด {kinds}")
    return n


def goto(page, url: str, timeout_s: float) -> None:
    page.goto(url, wait_until="domcontentloaded", timeout=max(1000, int(timeout_s * 1000)))
    if looks_like_login(page.url):
        raise LoginRequired("หน้า Vast.ai พาไปหน้าเข้าสู่ระบบ: storage state หมดอายุ ให้ล็อกอินใหม่แล้วสร้าง storage state ใหม่")


def _install_signals():
    def on_sig(*_):
        global _stop
        _stop = True
    signal.signal(signal.SIGINT, on_sig)
    signal.signal(signal.SIGTERM, on_sig)


def _import_playwright():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        raise UsageError("ไม่พบ playwright: pip install playwright && python -m playwright install chromium")
    return sync_playwright


# ---------------------------------------------------------------- snapshot
def snapshot_once(page, url: str, out: Path, settle_s: float) -> dict:
    goto(page, url, 45)
    settle(page, settle_s)
    blurred = privacy_pass(page)
    data = page.screenshot(type="jpeg", quality=JPEG_QUALITY, full_page=False)
    privacy_pass(page)   # มีเนื้อหาใหม่โผล่ระหว่างจับ -> ไม่เขียน
    w, h = jpeg_size(data)
    if w != VIEWPORT["width"]:
        raise RuntimeError(f"ภาพกว้าง {w} ไม่ใช่ {VIEWPORT['width']}")
    atomic_write(out, data)
    return {"bytes": len(data), "width": w, "height": h, "blurred_elements": blurred}


def cmd_snapshot(a) -> int:
    url = check_target_url(a.url)
    ss = check_storage_state(a.storage_state)
    out = Path(a.out)
    if a.interval < 5:
        raise UsageError("--interval ต้อง ≥ 5 วินาที")
    count = 1 if a.once else a.count
    sync_playwright = _import_playwright()
    _install_signals()
    ok = fail = 0
    with sync_playwright() as pw:
        browser, ctx, blocked = open_context(pw, ss, extra_selectors=a.blur_selector, headed=a.headed)
        page = ctx.new_page()
        log(f"snapshot start out={out} interval={a.interval}s count={count or 'inf'}")
        start = time.time()
        k = 0
        while not _stop:
            try:
                r = snapshot_once(page, url, out, a.settle)
                ok += 1
                log(f"OK {out.name} {r['width']}x{r['height']} {r['bytes'] // 1024}KB blurred={r['blurred_elements']}")
            except LoginRequired as e:
                log(f"FAIL {e}")
                fail += 1
                break
            except Exception as e:   # noqa: BLE001 - วนต่อรอบหน้า
                fail += 1
                log(f"ERROR {short_err(e)} (ไม่เขียนภาพรอบนี้)")
                if page.is_closed():
                    page = ctx.new_page()
            k += 1
            if count and k >= count:
                break
            now = time.time()
            k = max(k, int((now - start) // a.interval) + 1)   # ตารางเวลาไม่ไหล ข้ามรอบที่เลยไปแล้ว
            target = start + a.interval * k
            while not _stop and time.time() < target:
                time.sleep(min(0.5, target - time.time()))
        ctx.close()
        browser.close()
    result = {"mode": "snapshot", "out": str(out), "ok": ok, "fail": fail, "blocked_hosts": blocked}
    print("RESULT " + json.dumps(result, ensure_ascii=False), flush=True)
    return 0 if ok and (count == 0 or fail == 0) else 1


# ---------------------------------------------------------------- backcheck
def ffmpeg_bins() -> tuple[str, str]:
    ff, fp = shutil.which("ffmpeg"), shutil.which("ffprobe")
    if not ff or not fp:
        raise UsageError("ต้องมี ffmpeg และ ffprobe ใน PATH")
    return ff, fp


def to_mp4(webm: Path, out: Path, ffmpeg: str, max_bytes=MP4_MAX_BYTES, max_seconds=MP4_MAX_SECONDS) -> tuple[int, int]:
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(f".{out.stem}.{os.getpid()}.tmp.mp4")
    vf = (f"scale={VIEWPORT['width']}:{VIEWPORT['height']}:force_original_aspect_ratio=decrease,"
          f"pad={VIEWPORT['width']}:{VIEWPORT['height']}:(ow-iw)/2:(oh-ih)/2,setsar=1")
    try:
        for crf in CRF_LADDER:
            cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", str(webm),
                   "-t", f"{max_seconds - 0.5:.1f}", "-an", "-vf", vf, "-r", "25",
                   "-c:v", "libx264", "-preset", "slow", "-crf", str(crf), "-pix_fmt", "yuv420p",
                   "-movflags", "+faststart", str(tmp)]
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
            if r.returncode != 0:
                raise RuntimeError(f"ffmpeg ล้มเหลว: {r.stderr.strip()[:300]}")
            size = tmp.stat().st_size
            if size <= max_bytes:
                os.replace(tmp, out)
                return crf, size
            log(f"mp4 {size / 1e6:.1f}MB > {max_bytes / 1e6:.0f}MB ที่ crf={crf} ลองค่าถัดไป")
        raise RuntimeError("บีบไฟล์ให้ ≤ 10 MB ไม่ได้แม้ crf สูงสุด")
    finally:
        if tmp.exists():
            tmp.unlink()


def probe_mp4(path: Path, ffprobe: str) -> dict:
    r = subprocess.run([ffprobe, "-v", "error", "-select_streams", "v:0",
                        "-show_entries", "stream=codec_name,width,height:format=duration,size",
                        "-of", "json", str(path)], capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        raise RuntimeError(f"ffprobe ล้มเหลว: {r.stderr.strip()[:200]}")
    j = json.loads(r.stdout)
    st = j["streams"][0]
    return {"codec": st.get("codec_name"), "width": st.get("width"), "height": st.get("height"),
            "duration": round(float(j["format"]["duration"]), 2), "bytes": int(j["format"]["size"])}


def cmd_backcheck(a) -> int:
    nonce = a.nonce.strip()
    if not NONCE_RE.match(nonce):
        raise UsageError("--nonce ต้องเป็น a-z0-9 ยาว 12 ตัว")
    tag = a.tag.strip()
    if not TAG_RE.match(tag) or not tag.endswith("-" + nonce[:6]):
        raise UsageError(f"ป้ายเครื่อง {tag} ไม่ตรงกับ nonce (ต้องลงท้าย -{nonce[:6]})")
    if not (3 <= a.billing_seconds < a.total_seconds <= MP4_MAX_SECONDS - 4):
        raise UsageError(f"ต้องได้ 3 ≤ --billing-seconds < --total-seconds ≤ {MP4_MAX_SECONDS - 4}")
    ss = check_storage_state(a.storage_state)
    billing_url = check_target_url(a.billing_url)
    instances_url = check_target_url(a.instances_url)
    ffmpeg, ffprobe = ffmpeg_bins()
    out = Path(a.out)
    sync_playwright = _import_playwright()
    tmpdir = tempfile.mkdtemp(prefix="vast_backcheck_")
    rep = {"mode": "backcheck", "tag": tag}
    try:
        with sync_playwright() as pw:
            browser, ctx, blocked = open_context(pw, ss, overlay_nonce=nonce, extra_selectors=a.blur_selector,
                                                 record_dir=tmpdir, headed=a.headed)
            try:
                page = ctx.new_page()
                t0 = time.monotonic()
                left = lambda until: max(1.0, t0 + until - time.monotonic())   # noqa: E731

                # ---- Billing
                goto(page, billing_url, min(25, left(a.billing_seconds)))
                settle(page, 1.5, idle_timeout_ms=int(min(8, left(a.billing_seconds)) * 1000))
                rep["billing_blurred"] = privacy_pass(page)
                found = False
                while time.monotonic() < t0 + a.billing_seconds:
                    if not found:
                        found = page.evaluate("t => window.__vcPrivacy.highlight(t)", tag)
                    privacy_pass(page)
                    page.wait_for_timeout(1000)
                rep["billing_tag_found"] = bool(found)
                ov = page.evaluate("() => window.__vcPrivacy.overlayText()")
                rep["overlay_ok"] = nonce in ov and " UTC" in ov
                if not found:
                    log(f"WARN ไม่พบป้าย {tag} บนหน้า Billing (ตรวจวิดีโอด้วยตา; บิลอาจยังไม่ขึ้น)")

                # ---- Instances (ว่าง)
                goto(page, instances_url, min(25, left(a.total_seconds)))
                settle(page, 1.5, idle_timeout_ms=int(min(8, left(a.total_seconds)) * 1000))
                rep["instances_blurred"] = privacy_pass(page)
                while time.monotonic() < t0 + a.total_seconds:
                    privacy_pass(page)
                    page.wait_for_timeout(1000)
                rep["instances_tag_absent"] = not page.evaluate("t => window.__vcPrivacy.hasText(t)", tag)
                ov = page.evaluate("() => window.__vcPrivacy.overlayText()")
                rep["overlay_ok"] = rep["overlay_ok"] and nonce in ov
                if not rep["instances_tag_absent"]:
                    log(f"WARN หน้า Instances ยังเห็นป้าย {tag} (ยังไม่ได้ลบเครื่อง?)")
                video = page.video
            finally:
                ctx.close()   # ปิด context เพื่อให้ไฟล์วิดีโอเขียนเสร็จ
                browser.close()
            webm = Path(video.path())
        rep["blocked_hosts"] = blocked
        if not rep["overlay_ok"]:
            raise RuntimeError("overlay นาฬิกา UTC/nonce ไม่ปรากฏ")
        crf, size = to_mp4(webm, out, ffmpeg)
        info = probe_mp4(out, ffprobe)
        rep.update({"out": str(out), "crf": crf, **info})
        ok = (info["codec"] == "h264" and info["width"] == VIEWPORT["width"]
              and info["height"] == VIEWPORT["height"] and info["duration"] <= MP4_MAX_SECONDS
              and info["bytes"] <= MP4_MAX_BYTES)
        rep["ok"] = ok
        print("RESULT " + json.dumps(rep, ensure_ascii=False), flush=True)
        return 0 if ok else 1
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)   # webm ดิบ (อาจรั่ว ถ้าล้มกลางทาง) ถูกลบเสมอ


# ---------------------------------------------------------------- selftest
SELFTEST_NONCE = "7fhuqxvpywzk"   # ต้องขึ้นต้นด้วย nonce6 ของ DEFAULT_TAG
STATE_SENTINEL = "VCSENTINEL" + "q9z" * 6                       # ค่า cookie ปลอมใน storage state ของ selftest
FAKE_HEX_KEY = "3f9a" * 16                                     # 64 hex (ปลอม)
FAKE_SK_KEY = "sk-test_FAKEonlyQ7w2e9r4t6y8u1i3"
FAKE_B62 = "FakeTok3nAbCdEfGh1jKlMnOpQrStUvWxYz0123456789AbCd"    # 50 ตัว ผสมตัวอักษร/ตัวเลข
SENSITIVE_NEEDLES = {
    "email_header": "shop.owner.fake@example.com",
    "email_body": "someone.else@example.org",
    "email_dynamic": "late.user@example.net",
    "balance_header": "$123.45",
    "balance_pair": "$67.89",
    "balance_inline": "Balance: $42.00",
    "balance_selector": "9,999.00",
    "key_hex": FAKE_HEX_KEY,
    "key_sk_input": FAKE_SK_KEY,
    "key_b62": FAKE_B62,
}
SAFE_NEEDLES = {
    "tag": DEFAULT_TAG,
    "rate": "$0.452/hr",
    "charge": "$1.23",
    "start": "2026-12-20 08:01:12",
    "instance_id": "29384756",
}

_FIXTURE_HEAD = """<!doctype html><html><head><meta charset="utf-8"><title>{title}</title>
<style>body{{font:16px sans-serif;margin:0;background:#f5f7fa}}header{{display:flex;gap:24px;padding:14px 20px;background:#1d2b3a;color:#fff}}
main{{padding:20px}}table{{border-collapse:collapse;background:#fff}}td,th{{border:1px solid #ccd;padding:6px 10px}}
.acct{{display:flex;gap:8px;margin:10px 0}}code{{background:#eee;padding:2px 4px}}</style></head><body>
<header class="app-header"><b>vast.ai (fixture)</b><span id="email-header">{email_header}</span>
<span id="bal-header">{balance_header}</span></header>
<main><h2>{title}</h2>
<div class="acct"><span>Credit balance</span><span id="bal-pair">{balance_pair}</span></div>
<p id="bal-inline">{balance_inline}</p>
<p>Alt balance: <span class="account-balance">฿ {balance_selector}</span></p>
<p>Contact: <span id="email-body">{email_body}</span></p>
<p>API key: <code id="key-hex">{key_hex}</code></p>
<p>Token: <span id="key-b62">{key_b62}</span></p>
<p><label>Key input <input id="key-input" size="40" value="{key_sk_input}"></label></p>
<img src="https://example.com/pixel.png" width="1" height="1" alt="">
<script>fetch('https://tracker.example.org/c').catch(()=>{{}});fetch('https://vast.ai.evil.example/x').catch(()=>{{}});
setTimeout(()=>{{const d=document.createElement('div');d.id='dyn';d.textContent='Late: {email_dynamic}';document.querySelector('main').appendChild(d)}},400);</script>
"""

_FIXTURE_BODIES = {
    "billing.html": """<h3>Invoices / charges</h3><table><tr><th>Instance</th><th>Label</th><th>Start</th><th>End</th><th>GPU</th><th>Total</th></tr>
<tr><td>{instance_id}</td><td>{tag}</td><td>{start}</td><td>2026-12-20 11:40:03</td><td>2x RTX 5090</td><td>{charge}</td></tr></table>""",
    "instances_running.html": """<table><tr><th>ID</th><th>Label</th><th>GPU</th><th>Rate</th><th>Up</th></tr>
<tr><td>{instance_id}</td><td>{tag}</td><td>2x RTX 5090</td><td>{rate}</td><td>{start}</td></tr></table>""",
    "instances_empty.html": """<p>No instances. Rent a GPU from the Search page.</p><p>Reference rate {rate}</p>""",
}


def write_fixtures(d: Path) -> dict:
    vals = {**SENSITIVE_NEEDLES, **SAFE_NEEDLES}
    urls = {}
    for name, body in _FIXTURE_BODIES.items():
        html = _FIXTURE_HEAD.format(title=name.split(".")[0], **vals) + body.format(**vals) + "</main></body></html>"
        (d / name).write_text(html, encoding="utf-8")
        urls[name] = (d / name).as_uri()
    return urls


def selftest(keep: bool) -> int:
    fails = []

    def check(name, cond, detail=""):
        print(f"{'PASS' if cond else 'FAIL'} {name}{(' - ' + detail) if detail else ''}", flush=True)
        if not cond:
            fails.append(name)

    # 1) ตรรกะล้วน (ไม่ใช้เบราว์เซอร์)
    for s in (SENSITIVE_NEEDLES["email_header"], "a.b+c@sub.example.co.th"):
        check(f"regex email '{s}'", "email" in classify_text(s))
    for s in (FAKE_HEX_KEY, FAKE_SK_KEY, FAKE_B62, "Bearer abcdefghijklmnop1234"):
        check(f"regex api_key '{s[:14]}...'", "api_key" in classify_text(s))
    for s in ("Balance: $42.00", "Credits $1,234.56", "account balance - $5"):
        check(f"regex balance '{s}'", "balance" in classify_text(s))
    for s in ("Balance", "Credit balance:", "Credits"):
        check(f"regex balance_label '{s}'", "balance_label" in classify_text(s))
    for s in (DEFAULT_TAG, SELFTEST_NONCE, "29384756", "$0.452/hr", "$1.23", "2026-12-20T08:01:12Z",
              "GPU-8f2a1c3e-5b6d-4e7f-9a0b-1c2d3e4f5a6b", "Billing", "Credit card", "Total $9.10"):
        check(f"regex safe '{s}'", not classify_text(s), str(classify_text(s) or ""))
    m = py_regex(SCOPED_PATTERNS[0])
    check("regex scoped money", bool(m.search("$123.45")) and bool(m.search("-$5")) and not m.search("12 GPUs"))
    for u, exp in (("https://cloud.vast.ai/instances/", True), ("https://console.vast.ai/api/v0/x", True),
                   ("wss://cloud.vast.ai/ws", True), ("https://vast.ai/", True), ("file:///tmp/x.html", True),
                   ("http://cloud.vast.ai/", False), ("https://vast.ai.evil.example/x", False),
                   ("https://evilvast.ai/", False), ("https://example.com/p.png", False),
                   ("https://cdn.jsdelivr.net/x.js", False)):
        check(f"url_allowed {u}", url_allowed(u) == exp)
    check("login detect", looks_like_login("https://cloud.vast.ai/login/?next=x")
          and not looks_like_login("https://cloud.vast.ai/instances/"))
    for argv in (["backcheck", "--storage-state", "/nonexist", "--nonce", "SHORT"],
                 ["backcheck", "--storage-state", "/nonexist", "--nonce", "aaaaaaaaaaaa"],
                 ["snapshot", "--storage-state", "/nonexist", "--url", "https://example.com/"]):
        check(f"usage error rc=2 {' '.join(argv[:1] + argv[-2:])}", main(argv) == 2)

    # 2) เบราว์เซอร์จริงกับหน้า file:// ปลอม
    try:
        sync_playwright = _import_playwright()
    except UsageError as e:
        print(f"SKIP browser tests: {e}")
        print(f"SELFTEST INCOMPLETE ({len(fails)} fail)")
        return 1
    tmp = Path(tempfile.mkdtemp(prefix="vast_capture_selftest_"))
    try:
        urls = write_fixtures(tmp)
        fake_state = tmp / "fake_state.json"          # ไฟล์ปลอมของ selftest เอง (cookie ปลอมเป็น sentinel)
        fake_state.write_text(json.dumps({"cookies": [{
            "name": "vc_selftest", "value": STATE_SENTINEL, "domain": "cloud.vast.ai", "path": "/",
            "expires": -1, "httpOnly": True, "secure": True, "sameSite": "Lax"}], "origins": []}), encoding="utf-8")
        fake_state.chmod(0o600)

        with sync_playwright() as pw:
            browser, ctx, blocked = open_context(pw, fake_state)
            page = ctx.new_page()
            page.goto(urls["billing.html"], wait_until="load")
            page.wait_for_timeout(900)   # ให้ element ที่แทรกช้า (400ms) โผล่
            bad = page.evaluate("() => window.__vcPrivacy.badSelectors()")
            check("all selectors valid in Chromium", not bad, str(bad))
            n = privacy_pass(page)
            check("privacy_pass no leaks", n > 0, f"blurred={n}")
            pr = page.evaluate("n => window.__vcPrivacy.probe(n)", list(SENSITIVE_NEEDLES.values()))
            for k, v in SENSITIVE_NEEDLES.items():
                r = pr[v]
                check(f"blurred {k}", r["found"] > 0 and r["blurred"] and "blur(" in r["filter"],
                      f"found={r['found']} filter={r['filter']}")
            pr = page.evaluate("n => window.__vcPrivacy.probe(n)", list(SAFE_NEEDLES.values()))
            for k, v in SAFE_NEEDLES.items():
                if k == "rate":
                    continue   # ไม่มีในหน้า billing
                r = pr[v]
                check(f"not blurred {k}", r["found"] > 0 and not r["blurred"], f"filter={r['filter']}")
            check("CSS stylesheet injected", page.evaluate("() => window.__vcPrivacy.hasStyle()"))
            # ชั้น CSS: ลบ inline filter ของ element ที่ตรง selector แล้วต้องยังเบลอจาก stylesheet
            page.evaluate("() => { window.__vcPrivacy.setPaused(true); const e = document.querySelector('#email-header');"
                          " e.style.removeProperty('filter'); e.removeAttribute('data-vc-blur'); }")
            f = page.evaluate("() => getComputedStyle(document.querySelector('#email-header')).filter")
            check("CSS layer keeps selector match blurred", "blur(" in f, f)
            # หลักฐานเชิงพิกเซล: element ที่เบลอด้วย regex เอา blur ออกแล้วภาพต้องต่าง
            loc = page.locator("#key-b62")
            a_img = loc.screenshot()
            page.evaluate("() => { const e = document.querySelector('#key-b62');"
                          " e.style.removeProperty('filter'); e.removeAttribute('data-vc-blur'); }")
            b_img = loc.screenshot()
            check("pixel diff blurred vs unblurred", a_img != b_img)
            leaks = page.evaluate("() => window.__vcPrivacy.leaks()")
            check("leak detector catches unblurred api key", any(x["kind"] == "api_key" for x in leaks),
                  f"{len(leaks)} leak(s)")
            page.evaluate("() => { window.__vcPrivacy.setPaused(false); return window.__vcPrivacy.scan(); }")
            check("rescan re-blurs", not page.evaluate("() => window.__vcPrivacy.leaks()"))
            page.wait_for_timeout(300)
            check("network: example.com blocked", blocked.get("example.com", 0) >= 1, str(blocked))
            check("network: tracker.example.org blocked", blocked.get("tracker.example.org", 0) >= 1)
            check("network: vast.ai.evil.example blocked", blocked.get("vast.ai.evil.example", 0) >= 1)
            ctx.close()
            browser.close()

        env = dict(os.environ)
        me = [sys.executable, str(Path(__file__).resolve())]

        cli_output = []

        def run_cli(args, timeout):
            r = subprocess.run(me + args, capture_output=True, text=True, timeout=timeout, env=env)
            cli_output.append(r.stdout + r.stderr)
            res = None
            for line in r.stdout.splitlines():
                if line.startswith("RESULT "):
                    res = json.loads(line[7:])
            if r.returncode != 0:
                print(r.stdout[-1500:], r.stderr[-1500:], sep="\n")
            return r.returncode, res

        # snapshot CLI (จับภาพจริง)
        jpg = tmp / "out" / "vast.jpg"
        rc, res = run_cli(["snapshot", "--storage-state", str(fake_state), "--url", urls["instances_running.html"],
                           "--out", str(jpg), "--once", "--settle", "1"], 120)
        check("snapshot CLI rc=0", rc == 0, json.dumps(res, ensure_ascii=False))
        if jpg.exists():
            w, h = jpeg_size(jpg.read_bytes())
            check("snapshot JPEG 1280 wide", w == 1280, f"{w}x{h} {jpg.stat().st_size // 1024}KB")
            check("snapshot no leftover tmp", not list(jpg.parent.glob(".*.tmp")))
        else:
            check("snapshot JPEG exists", False)
        check("snapshot blocked external hosts", bool(res and res.get("blocked_hosts", {}).get("example.com")))

        # backcheck CLI (อัดวิดีโอจริงแบบสั้น + แปลง mp4)
        mp4 = tmp / "out" / "vast_backcheck.mp4"
        rc, res = run_cli(["backcheck", "--storage-state", str(fake_state), "--out", str(mp4),
                           "--nonce", SELFTEST_NONCE, "--tag", DEFAULT_TAG,
                           "--billing-url", urls["billing.html"], "--instances-url", urls["instances_empty.html"],
                           "--billing-seconds", "4", "--total-seconds", "7"], 300)
        check("backcheck CLI rc=0", rc == 0, json.dumps(res, ensure_ascii=False))
        if res:
            check("backcheck tag found on billing", res.get("billing_tag_found") is True)
            check("backcheck instances empty", res.get("instances_tag_absent") is True)
            check("backcheck overlay UTC+nonce", res.get("overlay_ok") is True)
            check("backcheck mp4 h264 1280x720 ≤60s ≤10MB",
                  res.get("codec") == "h264" and res.get("width") == 1280 and res.get("height") == 720
                  and res.get("duration", 99) <= 60 and res.get("bytes", 1 << 40) <= MP4_MAX_BYTES,
                  f"{res.get('codec')} {res.get('width')}x{res.get('height')} {res.get('duration')}s "
                  f"{res.get('bytes', 0) // 1024}KB crf={res.get('crf')}")
        # ค่าใน storage state ต้องไม่ถูกพิมพ์หรือเขียนลงไฟล์ผลลัพธ์
        check("storage state value never printed", not any(STATE_SENTINEL in o for o in cli_output))
        leaked_files = [f.name for f in (tmp / "out").glob("*") if f.is_file() and STATE_SENTINEL.encode() in f.read_bytes()]
        check("storage state value not in output files", not leaked_files, str(leaked_files))
        # ดึงเฟรมกลางวิดีโอไว้ดูด้วยตา (เมื่อ --keep)
        if mp4.exists() and keep:
            subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-ss", "3", "-i", str(mp4),
                            "-frames:v", "1", str(tmp / "out" / "backcheck_frame_3s.jpg")], timeout=60)
    finally:
        if keep:
            print(f"KEEP artifacts: {tmp}")
        else:
            shutil.rmtree(tmp, ignore_errors=True)
    print(f"SELFTEST {'PASS' if not fails else 'FAIL'} ({len(fails)} fail){': ' + ', '.join(fails) if fails else ''}")
    return 0 if not fails else 1


# ---------------------------------------------------------------- CLI
def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="vast_capture.py", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--selftest", action="store_true", help="ทดสอบด้วยหน้า HTML ปลอมในเครื่อง (file://) แล้วจบ")
    ap.add_argument("--keep", action="store_true", help="(--selftest) เก็บไฟล์ภาพ/วิดีโอผลทดสอบไว้ดู")
    sub = ap.add_subparsers(dest="cmd")

    def common(p):
        p.add_argument("--storage-state", required=True,
                       help="path ของ Playwright storage state ที่ล็อกอิน Vast.ai แล้ว (นอก repository; ไม่ถูกอ่าน/พิมพ์)")
        p.add_argument("--blur-selector", action="append", default=[], metavar="CSS",
                       help="CSS selector เพิ่มเติมที่ต้องเบลอ (ใส่ซ้ำได้)")
        p.add_argument("--headed", action="store_true", help="เปิดหน้าต่างเบราว์เซอร์ให้เห็น (ดีบัก)")

    sp = sub.add_parser("snapshot", help="จับภาพหน้า Instances เป็น JPEG กว้าง 1280 ทุก --interval วินาที",
                        formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    common(sp)
    sp.add_argument("--out", default=DEFAULT_SNAPSHOT_OUT, help="ไฟล์ JPEG ปลายทาง (เขียนแบบ atomic)")
    sp.add_argument("--interval", type=float, default=30, help="วินาทีระหว่างภาพ")
    sp.add_argument("--count", type=int, default=0, help="จำนวนภาพแล้วจบ (0 = ไม่จำกัด)")
    sp.add_argument("--once", action="store_true", help="จับ 1 ภาพแล้วจบ")
    sp.add_argument("--settle", type=float, default=3.0, help="วินาทีที่รอหลังหน้าโหลดก่อนจับ")
    sp.add_argument("--url", default=INSTANCES_URL, help="หน้า (https://*.vast.ai หรือ file:// สำหรับทดสอบ)")

    bp = sub.add_parser("backcheck", help="อัดวิดีโอ Billing -> Instances ที่ว่าง แล้วแปลงเป็น MP4 H.264",
                        formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    common(bp)
    bp.add_argument("--out", default=DEFAULT_BACKCHECK_OUT, help="ไฟล์ MP4 ปลายทาง (≤ 10 MB, ≤ 60 วินาที)")
    bp.add_argument("--nonce", required=True, help="nonce ของข้อนี้ (12 ตัว) แสดงที่มุมจอ")
    bp.add_argument("--tag", default=DEFAULT_TAG, help="ป้ายเครื่องที่ต้องเห็นในหน้า Billing")
    bp.add_argument("--billing-seconds", type=float, default=30, help="วินาทีที่อยู่หน้า Billing (นับจากเริ่มอัด)")
    bp.add_argument("--total-seconds", type=float, default=50, help="ความยาวรวมของการอัด")
    bp.add_argument("--billing-url", default=BILLING_URL)
    bp.add_argument("--instances-url", default=INSTANCES_URL)
    return ap


def main(argv=None) -> int:
    ap = build_parser()
    a = ap.parse_args(argv)
    try:
        if a.selftest:
            return selftest(a.keep)
        if a.cmd == "snapshot":
            return cmd_snapshot(a)
        if a.cmd == "backcheck":
            return cmd_backcheck(a)
        ap.print_help()
        return 2
    except UsageError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    except (LoginRequired, PrivacyError) as e:
        print(f"FAIL: {e}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
