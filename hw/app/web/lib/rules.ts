/**
 * ShopSnap business rules (R1–R4, G1–G4, G6, G8–G10) — single source of truth.
 * Pure module: no database, no I/O.
 */

export type Status = 'OK' | 'WARN' | 'ALERT' | 'INVALID';

/** Higher = worse. INVALID > ALERT > WARN > OK. */
export const STATUS_RANK: Readonly<Record<Status, number>> = {
  OK: 0,
  WARN: 1,
  ALERT: 2,
  INVALID: 3,
};

/** Bug-injection switch (BUGS-SECRET BUG-01..03). Read only here; 0 = correct behaviour. */
const BUG_MODE: boolean = process.env.BUG_MODE?.trim() === '1';

// ---- R1–R4 (ShopSnap · spec 04 §5) ----
/** R1: conf_pct >= 80 → OK · 50..79 → WARN · < 50 → ALERT */
export const CONF_OK_MIN = 80;
export const CONF_WARN_MIN = 50;
/** R2: desc_len < 20 or > 200 → at least WARN */
export const DESC_LEN_MIN = 20;
export const DESC_LEN_MAX = 200;
/** R3: this category → at least WARN */
export const LABEL_CHECK_CATEGORY = 'Personal Care';
/** R4: short side of the uploaded image (px) < 50 → INVALID */
export const MIN_SHORT_SIDE_PX = 50;

export interface ItemFacts {
  /** int 0–100, computed from logprobs of the category value tokens */
  conf_pct: number;
  /** characters of trimmed description, 0–2000 */
  desc_len: number;
  category: string;
  /** short side of the uploaded image in pixels, read from the real JPG/PNG header */
  shortSide: number;
}

function worse(a: Status, b: Status): Status {
  return STATUS_RANK[a] >= STATUS_RANK[b] ? a : b;
}

export function isLabelCheckCategory(category: string): boolean {
  return category.trim().toLowerCase() === LABEL_CHECK_CATEGORY.toLowerCase();
}

/** R1–R4 combined with G7 (INVALID > ALERT > WARN > OK). */
export function classifyItemStatus({ conf_pct, desc_len, category, shortSide }: ItemFacts): Status {
  // R4 — fail closed when the size is unknown
  if (!Number.isFinite(shortSide)) return 'INVALID';
  if (BUG_MODE ? shortSide <= MIN_SHORT_SIDE_PX : shortSide < MIN_SHORT_SIDE_PX) return 'INVALID';

  // R1
  const okByConf = BUG_MODE ? conf_pct > CONF_OK_MIN : conf_pct >= CONF_OK_MIN;
  let s: Status = okByConf ? 'OK' : conf_pct >= CONF_WARN_MIN ? 'WARN' : 'ALERT';

  // R2
  if (desc_len < DESC_LEN_MIN || desc_len > DESC_LEN_MAX) s = worse(s, 'WARN');

  // R3
  if (isLabelCheckCategory(category)) s = worse(s, 'WARN');

  return s;
}

/** Aliases kept for callers (dispatcher uses computeStatus). */
export const computeStatus = classifyItemStatus;
export const statusOf = classifyItemStatus;

// ---- G1–G3 ----
export const MAX_BATCH = 30;
export const MAX_URGENT_BATCH = 5;
export const MAX_FILE_BYTES = 5 * 1024 * 1024;

export type BatchResult =
  | { ok: true }
  | { ok: false; code: 'G1' | 'G2' | 'G3'; message: string };

export function validateBatch(files: { name: string; size: number }[], urgent: boolean): BatchResult {
  const n = files.length;
  if (n < 1 || n > MAX_BATCH) {
    return { ok: false, code: 'G1', message: `จำนวนไฟล์ต้องอยู่ระหว่าง 1–${MAX_BATCH}` };
  }
  for (const f of files) {
    if (!/\.(jpe?g|png)$/i.test(f.name)) {
      return { ok: false, code: 'G2', message: `ไฟล์ ${f.name} ต้องเป็น .jpg .jpeg หรือ .png` };
    }
    if (f.size > MAX_FILE_BYTES) {
      return { ok: false, code: 'G2', message: `ไฟล์ ${f.name} ใหญ่เกิน ${MAX_FILE_BYTES} ไบต์` };
    }
  }
  if (urgent && n > MAX_URGENT_BATCH) {
    return { ok: false, code: 'G3', message: `ชุดด่วนมีได้ไม่เกิน ${MAX_URGENT_BATCH} รูป` };
  }
  return { ok: true };
}

// ---- G6 ----
export const MAX_NORMAL_QUEUE = 200;

export type AdmitResult = { ok: true } | { ok: false; retryAfter: number };

export function admitNormalBatch(P: number, n: number): AdmitResult {
  const accepted = BUG_MODE ? P + n < MAX_NORMAL_QUEUE : P + n <= MAX_NORMAL_QUEUE;
  if (accepted) return { ok: true };
  const over = Math.max(0, P + n - MAX_NORMAL_QUEUE);
  return { ok: false, retryAfter: Math.max(60, Math.ceil(over / 8) * 60) };
}

// ---- G4 ----
export function nextPickUrgent(s: {
  urgentWaiting: boolean;
  normalWaiting: boolean;
  streak: number;
}): boolean {
  return s.urgentWaiting && (s.streak < 4 || !s.normalWaiting);
}

// ---- G5 attempts limit ----
export const MAX_ATTEMPTS = 3;

// ---- G8 ----
export function validateReason(s: string): boolean {
  return [...s.trim()].length >= 10;
}

// ---- G9 / G10 ----
/** OK rate in tenths of a percent, half-up, integer arithmetic. null when no denominator. */
export function okRateTenths(ok: number, warn: number, alert: number): number | null {
  const d = ok + warn + alert;
  if (d === 0) return null;
  return Math.floor((2 * ok * 1000 + d) / (2 * d));
}

export function formatOkRate(t: number | null): string {
  return t === null ? 'NA' : (t / 10).toFixed(1);
}

/** G10 · ShopSnap: red when OK rate < 75.0 */
export const RED_BELOW_TENTHS = 750;
export function isRed(t: number | null): boolean {
  return t !== null && t < RED_BELOW_TENTHS;
}

// ---- G9 day bucket (Asia/Bangkok) ----
export function bangkokDate(d: Date): string {
  return new Intl.DateTimeFormat('en-CA', {
    timeZone: 'Asia/Bangkok',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).format(d);
}
