/**
 * Login and sessions for ShopSnap (DESIGN §2 users/sessions · FR-01 · NFR-08).
 * - Passwords: bcryptjs hashes (cost 10) in users.password_hash.
 * - Session token: 32 random bytes (base64url), sent only in the cookie `cc_session`
 *   (HttpOnly · SameSite=Lax · Path=/). The database keeps only SHA-256(token)
 *   in sessions.token_hash. Lifetime 12 hours.
 * - The site runs over plain HTTP on port 3430, so `Secure` is off unless COOKIE_SECURE=1.
 */
import { createHash, randomBytes } from 'node:crypto';
import bcrypt from 'bcryptjs';
import { pool } from './db';

export type Role = 'staff' | 'reviewer' | 'admin';
export type Unit = 'U1' | 'U2';

export type SessionUser = {
  id: number;
  username: string;
  role: Role;
  unit: Unit | null;
};

export const SESSION_COOKIE = 'cc_session';
/** Session lifetime: 12 hours. */
export const SESSION_TTL_SECONDS = 12 * 60 * 60;
export const BCRYPT_COST = 10;

export const SESSION_COOKIE_OPTIONS = {
  httpOnly: true,
  secure: process.env.COOKIE_SECURE === '1',
  sameSite: 'lax' as const,
  path: '/',
};

/** Anything with a Next.js-style cookie getter: NextRequest.cookies, cookies() from next/headers, … */
type CookieGetter = { get(name: string): { value: string } | undefined };
type CookieSource = CookieGetter | { cookies: CookieGetter } | null | undefined;

export function hashPassword(password: string): Promise<string> {
  return bcrypt.hash(password, BCRYPT_COST);
}

export function newSessionToken(): string {
  return randomBytes(32).toString('base64url'); // 256 bits → 43 chars
}

export function hashToken(token: string): string {
  return createHash('sha256').update(token, 'utf8').digest('hex');
}

// A valid bcrypt hash of a random string, so unknown usernames cost the same time as wrong passwords.
let dummyHash: string | null = null;
function getDummyHash(): string {
  return (dummyHash ??= bcrypt.hashSync(randomBytes(16).toString('hex'), BCRYPT_COST));
}

async function verifyPassword(stored: string | null, password: string): Promise<boolean> {
  const target = stored && /^\$2[aby]\$/.test(stored) ? stored : getDummyHash();
  let ok = false;
  try {
    ok = await bcrypt.compare(password, target);
  } catch {
    ok = false;
  }
  return ok && target === stored;
}

const USER_COLUMNS = `u.id, u.username, u.role, u.unit`;

/** Check username + password. Returns the user or null (same result for unknown user and wrong password). */
export async function login(username: unknown, password: unknown): Promise<SessionUser | null> {
  if (typeof username !== 'string' || typeof password !== 'string') return null;
  const name = username.trim();
  // bcrypt only uses the first 72 bytes; reject absurd input without hitting the DB.
  if (name.length === 0 || name.length > 64 || password.length === 0 || password.length > 256) {
    await verifyPassword(null, 'x');
    return null;
  }
  const r = await pool().query<SessionUser & { password_hash: string }>(
    `SELECT ${USER_COLUMNS}, u.password_hash FROM users u WHERE u.username = $1`,
    [name],
  );
  const row = r.rows[0];
  const ok = await verifyPassword(row?.password_hash ?? null, password);
  if (!row || !ok) return null;
  const { password_hash: _h, ...user } = row;
  return user;
}

/** Alias kept for code adapted from sitesafe. */
export const authenticate = login;

/** Create a session row and return the raw token (only its SHA-256 is stored). */
export async function createSession(userId: number): Promise<string> {
  const token = newSessionToken();
  await pool().query(`DELETE FROM sessions WHERE expires_at < now()`);
  await pool().query(
    `INSERT INTO sessions (token_hash, user_id, expires_at)
     VALUES ($1, $2, now() + make_interval(secs => $3))`,
    [hashToken(token), userId, SESSION_TTL_SECONDS],
  );
  return token;
}

/** Read the raw session token from a NextRequest, a cookies() store, or anything with `.get(name)`. */
export function readSessionToken(src: CookieSource): string | null {
  if (!src) return null;
  const jar: CookieGetter | undefined =
    'cookies' in src && src.cookies && typeof src.cookies.get === 'function'
      ? src.cookies
      : typeof (src as CookieGetter).get === 'function'
        ? (src as CookieGetter)
        : undefined;
  const v = jar?.get(SESSION_COOKIE)?.value;
  return v && v.length >= 32 && v.length <= 128 ? v : null;
}

/** Resolve the user owning a raw session token (null if missing/expired). */
export async function getUserByToken(token: string | null | undefined): Promise<SessionUser | null> {
  if (!token || token.length < 32 || token.length > 128) return null;
  const r = await pool().query<SessionUser>(
    `SELECT ${USER_COLUMNS}
       FROM sessions s
       JOIN users u ON u.id = s.user_id
      WHERE s.token_hash = $1 AND s.expires_at > now()`,
    [hashToken(token)],
  );
  return r.rows[0] ?? null;
}

/**
 * Resolve the logged-in user (server side, every request).
 * Accepts a NextRequest (API routes) or the store from `await cookies()` (server pages).
 */
export async function getSessionUser(src: CookieSource): Promise<SessionUser | null> {
  return getUserByToken(readSessionToken(src));
}

export async function destroySession(token: string | null | undefined): Promise<void> {
  if (!token) return;
  await pool().query(`DELETE FROM sessions WHERE token_hash = $1`, [hashToken(token)]);
}

/** Minimal shape of NextResponse.cookies used here (avoids importing next/server). */
type CookieSetter = { cookies: { set(name: string, value: string, opts: Record<string, unknown>): unknown } };

export function setSessionCookie(res: CookieSetter, token: string): void {
  res.cookies.set(SESSION_COOKIE, token, { ...SESSION_COOKIE_OPTIONS, maxAge: SESSION_TTL_SECONDS });
}

export function clearSessionCookie(res: CookieSetter): void {
  res.cookies.set(SESSION_COOKIE, '', { ...SESSION_COOKIE_OPTIONS, maxAge: 0 });
}
