import { NextResponse, type NextRequest } from 'next/server';
import { getSessionUser, type SessionUser } from './auth';

/** Roles and authorization helpers for ShopSnap (G12). */
export type AccessUser = Pick<SessionUser, 'role' | 'unit'>;
export type AccessCheck = (user: AccessUser) => boolean;
export type RequiredUser =
  | { user: SessionUser; response?: never }
  | { user?: never; response: NextResponse };

export function canSubmit(user: AccessUser | null | undefined): boolean {
  return user?.role === 'staff';
}

/** Units visible in result lists. An empty array means no unit data access. */
export function visibleUnits(user: AccessUser | null | undefined): Array<'U1' | 'U2'> {
  if (!user) return [];
  if (user.role === 'reviewer') return ['U1', 'U2'];
  if (user.role === 'staff' && (user.unit === 'U1' || user.unit === 'U2')) return [user.unit];
  return [];
}

export function canOverride(user: AccessUser | null | undefined): boolean {
  return user?.role === 'reviewer';
}

export function canReport(user: AccessUser | null | undefined): boolean {
  return user?.role === 'reviewer';
}

export function canTelemetry(user: AccessUser | null | undefined): boolean {
  return user?.role === 'admin';
}

/** Resolve a request session and enforce a role check, returning 401 or 403 on denial. */
export async function requireUser(req: NextRequest, check: AccessCheck): Promise<RequiredUser> {
  const user = await getSessionUser(req);
  if (!user) {
    return {
      response: NextResponse.json({ error: 'Unauthorized' }, { status: 401, headers: { 'Cache-Control': 'no-store' } }),
    };
  }
  if (!check(user)) {
    return {
      response: NextResponse.json({ error: 'Forbidden' }, { status: 403, headers: { 'Cache-Control': 'no-store' } }),
    };
  }
  return { user };
}
