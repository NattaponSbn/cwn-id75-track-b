// /results — SSR of every visible row (no pagination), then ResultsTable polls /api/results every 2 s.
// staff: own unit only · reviewer: all units · admin: 403 · not logged in: redirect /login (G12).
import { cookies } from 'next/headers';
import { redirect } from 'next/navigation';
import { pool } from '@/lib/db';
import { getSessionUser } from '@/lib/auth';
import NavBar from '@/components/NavBar';
import ResultsTable from '@/components/ResultsTable';

export const dynamic = 'force-dynamic';

export default async function ResultsPage() {
  const user = await getSessionUser(await cookies());
  if (!user) redirect('/login');

  if (user.role === 'admin') {
    return (
      <>
        <NavBar user={user} />
        <main className="mx-auto max-w-7xl p-6">
          <h1 className="text-xl font-bold">403 · ไม่มีสิทธิ์</h1>
          <p>บัญชีนี้ไม่มีสิทธิ์เปิดหน้านี้</p>
        </main>
      </>
    );
  }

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

  return (
    <>
      <NavBar user={user} />
      <main className="mx-auto max-w-7xl p-4">
        <h1 className="mb-3 text-xl font-bold">ผลการตรวจ</h1>
        <ResultsTable initialRows={rows} canOverride={user.role === 'reviewer'} />
      </main>
    </>
  );
}
