// GET /api/results — rows polled by ResultsTable every 2 s (same row shape as the SSR in /results/page.tsx).
// staff: own unit only · reviewer: all units · admin: 403 · not logged in: 401 (G12).
import { NextResponse, type NextRequest } from 'next/server';
import { pool } from '@/lib/db';
import { requireUser } from '@/lib/access';

export const dynamic = 'force-dynamic';

export async function GET(req: NextRequest) {
  const auth = await requireUser(req, (u) => u.role === 'reviewer' || (u.role === 'staff' && !!u.unit));
  if (auth.response) return auth.response;
  const { user } = auth;

  const params: unknown[] = [];
  let where = '';
  if (user.role === 'staff') {
    params.push(user.unit);
    where = 'WHERE unit = $1';
  }
  const r = await pool().query(
    `SELECT id, filename, unit, urgent, status, original_status, seq, attempts, upstream,
            request_id, image_short_side, category, gender, colour, conf_pct, desc_len
       FROM items ${where} ORDER BY enqueue_no DESC`,
    params,
  );
  const rows = r.rows.map((x) => ({
    id: x.id as string,
    filename: x.filename as string,
    unit: x.unit as string,
    urgent: Boolean(x.urgent),
    status: x.status as string,
    originalStatus: (x.original_status ?? '') as string,
    seq: x.seq === null ? '' : String(x.seq),
    attempts: Number(x.attempts),
    upstream: (x.upstream ?? '') as string,
    requestId: (x.request_id ?? '') as string,
    imageShortSide: Number(x.image_short_side),
    category: x.category as string | null,
    gender: x.gender as string | null,
    colour: x.colour as string | null,
    confPct: x.conf_pct === null ? null : Number(x.conf_pct),
    descLen: x.desc_len === null ? null : Number(x.desc_len),
  }));
  return NextResponse.json({ rows }, { headers: { 'Cache-Control': 'no-store' } });
}
