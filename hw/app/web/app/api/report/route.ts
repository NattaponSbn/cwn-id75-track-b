import { NextResponse, type NextRequest } from 'next/server';
import { canReport, requireUser } from '@/lib/access';
import { loadReport, isValidDate } from '@/lib/report';
import { bangkokDate } from '@/lib/rules';

export const dynamic = 'force-dynamic';

const HEADERS = { 'Cache-Control': 'no-store' };

/** GET /api/report?date=YYYY-MM-DD — reviewer only; counts current item statuses. */
export async function GET(req: NextRequest) {
  const auth = await requireUser(req, canReport);
  if (auth.response) return auth.response;

  const requestedDate = req.nextUrl.searchParams.get('date');
  const date = requestedDate ?? bangkokDate(new Date());
  if (!isValidDate(date)) {
    return NextResponse.json({ error: 'วันที่ไม่ถูกต้อง' }, { status: 400, headers: HEADERS });
  }

  const rows = await loadReport(date);
  return NextResponse.json({ date, rows }, { headers: HEADERS });
}
