import { NextResponse, type NextRequest } from 'next/server';
import { createSession, login, setSessionCookie } from '../../../../lib/auth';

export const dynamic = 'force-dynamic';

/** Authenticate a user and issue an HttpOnly session cookie. */
export async function POST(request: NextRequest): Promise<NextResponse> {
  let body: unknown;
  try {
    body = await request.json();
  } catch {
    return NextResponse.json(
      { error: 'Invalid username or password' },
      { status: 401, headers: { 'Cache-Control': 'no-store' } },
    );
  }

  const credentials = body && typeof body === 'object'
    ? body as { username?: unknown; password?: unknown }
    : {};
  try {
    const user = await login(credentials.username, credentials.password);
    if (!user) {
      return NextResponse.json(
        { error: 'Invalid username or password' },
        { status: 401, headers: { 'Cache-Control': 'no-store' } },
      );
    }

    const token = await createSession(user.id);
    const response = NextResponse.json(
      { username: user.username, role: user.role, unit: user.unit },
      { headers: { 'Cache-Control': 'no-store' } },
    );
    setSessionCookie(response, token);
    return response;
  } catch (error) {
    console.error('[auth/login] request failed:', error);
    return NextResponse.json(
      { error: 'Authentication unavailable' },
      { status: 500, headers: { 'Cache-Control': 'no-store' } },
    );
  }
}
