import { NextResponse, type NextRequest } from 'next/server';
import { clearSessionCookie, destroySession, SESSION_COOKIE } from '../../../../lib/auth';

export const dynamic = 'force-dynamic';

/** Revoke the current database session and expire the browser cookie. */
export async function POST(request: NextRequest): Promise<NextResponse> {
  const token = request.cookies.get(SESSION_COOKIE)?.value;
  await destroySession(token);

  const response = NextResponse.json(
    { ok: true },
    { headers: { 'Cache-Control': 'no-store' } },
  );
  clearSessionCookie(response);
  return response;
}
