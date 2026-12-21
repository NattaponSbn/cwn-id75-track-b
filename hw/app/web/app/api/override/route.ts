import { NextResponse, type NextRequest } from 'next/server';
import { withTx } from '@/lib/db';
import { canOverride, requireUser } from '@/lib/access';
import { validateReason } from '@/lib/rules';

export const dynamic = 'force-dynamic';

const TARGETS = ['OK', 'WARN', 'ALERT', 'INVALID'];
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const H = { 'Cache-Control': 'no-store' };

function err(status: number, error: string) {
  return NextResponse.json({ error }, { status, headers: H });
}

/** POST /api/override {itemId,status,reason} — reviewer only (G8). */
export async function POST(req: NextRequest) {
  const auth = await requireUser(req, canOverride);
  if (auth.response) return auth.response;
  const user = auth.user;

  let body: unknown;
  try {
    body = await req.json();
  } catch {
    return err(400, 'รูปแบบคำขอไม่ถูกต้อง');
  }
  const b = (body ?? {}) as Record<string, unknown>;
  const { itemId, status, reason } = b;
  if (typeof itemId !== 'string' || !UUID.test(itemId)) return err(400, 'itemId ไม่ถูกต้อง');
  if (typeof status !== 'string' || !TARGETS.includes(status)) return err(422, 'สถานะใหม่ต้องเป็น OK WARN ALERT หรือ INVALID');
  if (typeof reason !== 'string' || !validateReason(reason)) return err(422, 'เหตุผลต้องยาวอย่างน้อย 10 ตัวอักษร');

  const result = await withTx(async (c) => {
    const r = await c.query<{ status: string }>(`SELECT status FROM items WHERE id = $1 FOR UPDATE`, [itemId]);
    const row = r.rows[0];
    if (!row) return { code: 404, error: 'ไม่พบรายการ' };
    if (!TARGETS.includes(row.status)) return { code: 409, error: `รายการสถานะ ${row.status} แก้ผลไม่ได้` };
    await c.query(
      `INSERT INTO overrides (item_id, from_status, to_status, reason, user_id) VALUES ($1,$2,$3,$4,$5)`,
      [itemId, row.status, status, reason.trim(), user.id],
    );
    // original_status is left untouched (set by the dispatcher when the AI result was stored).
    await c.query(`UPDATE items SET status = $2 WHERE id = $1`, [itemId, status]);
    return { code: 200, from: row.status };
  });

  if (result.code !== 200) return err(result.code, result.error as string);
  return NextResponse.json({ ok: true, itemId, from: result.from, status }, { headers: H });
}
