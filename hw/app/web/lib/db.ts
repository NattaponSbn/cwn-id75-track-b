/**
 * PostgreSQL access for ShopSnap (DESIGN §2).
 * - pool():  single Pool from DATABASE_URL, cached on globalThis so every
 *            Next.js route bundle, the in-process Dispatcher and scripts
 *            (migrate / seed) share one pool per process.
 * - query(): convenience wrapper → rows.
 * - withTx(fn): BEGIN … COMMIT on one client, ROLLBACK on throw.
 */
import { Pool, type PoolClient, type QueryResultRow } from 'pg';

export type { PoolClient };

const KEY = Symbol.for('shopsnap.db.pool');
const g = globalThis as unknown as Record<symbol, Pool | undefined>;

export function pool(): Pool {
  let p = g[KEY];
  if (!p) {
    const url = process.env.DATABASE_URL;
    if (!url) throw new Error('DATABASE_URL is not set');
    p = new Pool({
      connectionString: url,
      max: Number(process.env.DB_POOL_MAX ?? 10),
      application_name: process.env.DB_APPLICATION_NAME ?? 'shopsnap-web',
    });
    p.on('error', (err) => {
      console.error('[db] idle client error:', err.message);
    });
    g[KEY] = p;
  }
  return p;
}

export async function query<T extends QueryResultRow = QueryResultRow>(
  text: string,
  params: unknown[] = [],
): Promise<T[]> {
  const r = await pool().query<T>(text, params);
  return r.rows;
}

export async function queryOne<T extends QueryResultRow = QueryResultRow>(
  text: string,
  params: unknown[] = [],
): Promise<T | null> {
  const rows = await query<T>(text, params);
  return rows[0] ?? null;
}

/** Run fn inside BEGIN … COMMIT on one pooled client (ROLLBACK on error). */
export async function withTx<T>(fn: (c: PoolClient) => Promise<T>, p: Pool = pool()): Promise<T> {
  const c = await p.connect();
  try {
    await c.query('BEGIN');
    const out = await fn(c);
    await c.query('COMMIT');
    return out;
  } catch (e) {
    try {
      await c.query('ROLLBACK');
    } catch {
      /* connection already broken */
    }
    throw e;
  } finally {
    c.release();
  }
}

/** Alias kept for code adapted from sitesafe. */
export const withTransaction = withTx;

/** Close the shared pool (used by migrate / seed scripts so the process can exit). */
export async function closePool(): Promise<void> {
  const p = g[KEY];
  if (p) {
    g[KEY] = undefined;
    await p.end();
  }
}
