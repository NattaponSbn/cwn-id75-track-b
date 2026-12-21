/**
 * Page guard for ShopSnap (FR-01, FR-02, G12).
 *
 * Middleware runs in the Edge runtime, so it checks only whether the session
 * cookie is present. Server pages resolve the session against PostgreSQL and
 * enforce role access; API route handlers return their own 401/403 responses.
 */
import { NextResponse, type NextRequest } from 'next/server';

const SESSION_COOKIE = 'cc_session';
const PUBLIC_PAGES = new Set(['/login']);

export function middleware(req: NextRequest) {
  const { pathname, search } = req.nextUrl;
  if (PUBLIC_PAGES.has(pathname)) return NextResponse.next();
  if (req.cookies.get(SESSION_COOKIE)?.value) return NextResponse.next();

  const url = req.nextUrl.clone();
  url.pathname = '/login';
  url.search = '';
  if (pathname !== '/') url.searchParams.set('next', `${pathname}${search}`);
  return NextResponse.redirect(url);
}

export const config = {
  // API handlers check sessions and roles directly. Excluding uploads here
  // also avoids middleware buffering multipart request bodies.
  matcher: ['/((?!api/|_next/static|_next/image|favicon\\.ico|logo\\.png|robots\\.txt).*)'],
};
