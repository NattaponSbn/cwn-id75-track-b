// POST /api/submit — staff submits a batch of 1–30 photos (FR-03 · FR-04 · FR-19)
// G1 G2 G3 are checked before touching the database; G6 is checked inside the same
// transaction that inserts the batch (advisory lock 6), so a batch is all-or-nothing.
// All numeric limits live in lib/rules.ts — this file holds none of them.
import { NextResponse, type NextRequest } from 'next/server';
import { requireUser, canSubmit } from '@/lib/access';
import { withTx } from '@/lib/db';
import { admitNormalBatch, validateBatch } from '@/lib/rules';

export const runtime = 'nodejs';
export const dynamic = 'force-dynamic';

const NO_STORE = { 'Cache-Control': 'no-store' };
const G6_LOCK_KEY = 6;

function json(body: unknown, status: number, headers: Record<string, string> = {}) {
  return NextResponse.json(body, { status, headers: { ...NO_STORE, ...headers } });
}

function isUrgent(v: FormDataEntryValue | null): boolean {
  if (typeof v !== 'string') return false;
  const s = v.trim().toLowerCase();
  return s === 'true' || s === 'on' || s === '1';
}

// Short side (px) read straight from the JPG/PNG header — no image library.
// Returns null when the bytes are not a readable JPG/PNG with positive dimensions.
export function imageShortSide(b: Buffer): number | null {
  let w = 0;
  let h = 0;
  if (b.length >= 24 && b.readUInt32BE(0) === 0x89504e47 && b.readUInt32BE(4) === 0x0d0a1a0a && b.toString('latin1', 12, 16) === 'IHDR') {
    w = b.readUInt32BE(16);
    h = b.readUInt32BE(20);
  } else if (b.length >= 4 && b[0] === 0xff && b[1] === 0xd8) {
    let i = 2;
    while (i + 4 <= b.length) {
      if (b[i] !== 0xff) { i++; continue; }
      const m = b[i + 1];
      if (m === 0xff) { i++; continue; }
      if (m === 0xd8 || m === 0x01 || (m >= 0xd0 && m <= 0xd7)) { i += 2; continue; }
      if (m === 0xd9 || m === 0xda) break;
      const len = b.readUInt16BE(i + 2);
      if (len < 2) break;
      // SOF0–SOF15 except DHT(C4) JPG(C8) DAC(CC)
      if (m >= 0xc0 && m <= 0xcf && m !== 0xc4 && m !== 0xc8 && m !== 0xcc) {
        if (i + 9 > b.length) break;
        h = b.readUInt16BE(i + 5);
        w = b.readUInt16BE(i + 7);
        break;
      }
      i += 2 + len;
    }
  }
  const s = Math.min(w, h);
  return s > 0 ? s : null;
}

type Outcome = { kind: 'created'; batchId: string } | { kind: 'full'; retryAfter: number };

export async function POST(req: NextRequest) {
  const auth = await requireUser(req, canSubmit);
  if (auth.response) return auth.response;
  const user = auth.user;
  const unit = user.unit;
  if (unit !== 'U1' && unit !== 'U2') return json({ error: 'Forbidden' }, 403);

  let form: FormData;
  try {
    form = await req.formData();
  } catch {
    return json({ error: 'รูปแบบคำขอไม่ถูกต้อง (ต้องเป็น multipart/form-data)' }, 400);
  }

  // An empty <input type=file> posts one nameless 0-byte part — ignore it so G1 sees n = 0.
  const files = form
    .getAll('files')
    .filter((v): v is File => typeof v !== 'string')
    .filter((f) => !(f.name === '' && f.size === 0));
  const urgent = isUrgent(form.get('urgent'));

  // G1 · G2 · G3 (before any row is written)
  const check = validateBatch(
    files.map((f) => ({ name: f.name, size: f.size })),
    urgent,
  );
  if (!check.ok) return json({ error: check.message, code: check.code }, 422);

  const blobs = await Promise.all(files.map(async (f) => Buffer.from(await f.arrayBuffer())));
  const n = files.length;

  // Real image dimensions (both real and mock mode); S = shorter side in pixels.
  const sides: number[] = [];
  for (let i = 0; i < n; i++) {
    const side = imageShortSide(blobs[i]);
    if (side === null) {
      return json({ error: `ไฟล์ ${files[i].name} อ่านขนาดภาพไม่ได้ (ไม่ใช่ไฟล์ JPG/PNG ที่ถูกต้อง)`, code: 'G2' }, 422);
    }
    sides.push(side);
  }

  try {
    const out = await withTx<Outcome>(async (c) => {
      // G6 · normal batches only; urgent batches skip the count entirely.
      if (!urgent) {
        await c.query('SELECT pg_advisory_xact_lock($1)', [G6_LOCK_KEY]);
        const r = await c.query<{ p: number }>(
          `SELECT count(*)::int AS p FROM items
            WHERE urgent = false AND status IN ('QUEUED','PROCESSING')`,
        );
        const admit = admitNormalBatch(r.rows[0].p, n);
        if (!admit.ok) return { kind: 'full', retryAfter: admit.retryAfter };
      }

      const b = await c.query<{ id: string }>(
        `INSERT INTO batches (user_id, unit, urgent, size) VALUES ($1, $2, $3, $4) RETURNING id`,
        [user.id, unit, urgent, n],
      );
      const batchId = b.rows[0].id;

      // One row per photo, inserted in position order so enqueue_no follows the batch order.
      for (let i = 0; i < n; i++) {
        const it = await c.query<{ id: string }>(
          `INSERT INTO items (batch_id, position, unit, filename, size_bytes, image_short_side, urgent, status, submitted_date)
           VALUES ($1, $2, $3, $4, $5, $6, $7, 'QUEUED', (now() AT TIME ZONE 'Asia/Bangkok')::date)
           RETURNING id`,
          [batchId, i + 1, unit, files[i].name, files[i].size, sides[i], urgent],
        );
        await c.query(`INSERT INTO item_blobs (item_id, data) VALUES ($1, $2)`, [it.rows[0].id, blobs[i]]);
      }
      return { kind: 'created', batchId };
    });

    if (out.kind === 'full') {
      return json(
        { error: `คิวเต็ม กรุณาส่งใหม่ในอีก ${out.retryAfter} วินาที`, retryAfter: out.retryAfter },
        429,
        { 'Retry-After': String(out.retryAfter) },
      );
    }
    return json({ batchId: out.batchId, count: n, urgent }, 201);
  } catch (e) {
    console.error('[api/submit]', e);
    return json({ error: 'บันทึกไม่สำเร็จ กรุณาลองใหม่' }, 500);
  }
}
