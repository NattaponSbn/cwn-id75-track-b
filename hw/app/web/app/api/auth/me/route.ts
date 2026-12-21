import { NextResponse, type NextRequest } from 'next/server';
import { getSessionUser } from '../../../../lib/auth';

export const dynamic = 'force-dynamic';

/** Return the current authenticated user's public profile, if any. */
export async function GET(request: NextRequest): Promise<NextResponse> {
  try {
    const user = await getSessionUser(request);
    if (!user) {
      return NextResponse.json(
        { error: 'Unauthorized' },
        { status: 401, headers: { 'Cache-Control': 'no-store' } },
      );
    }

    return NextResponse.json(
      { username: user.username, role: user.role, unit: user.unit },
      { headers: { 'Cache-Control': 'no-store' } },
    );
  } catch (error) {
    console.error('[auth/me] request failed:', error);
    return NextResponse.json(
      { error: 'Authentication unavailable' },
      { status: 500, headers: { 'Cache-Control': 'no-store' } },
    );
  }
}
