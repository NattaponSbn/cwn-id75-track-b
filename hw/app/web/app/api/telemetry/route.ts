import { lookup } from 'node:dns/promises';
import { NextResponse, type NextRequest } from 'next/server';
import { requireUser, canTelemetry } from '@/lib/access';
import { pool } from '@/lib/db';

export const dynamic = 'force-dynamic';

const headers = { 'Cache-Control': 'no-store' };
type AttemptRow = { upstream: string | null; ok: boolean; t_recv: Date | string | null };
type UpstreamStats = { count: number; latestAt: number; latestOk: boolean; recentAt: number };

function splitUpstreams(value: string | null): string[] {
  if (!value) return [];
  return value
    .split(/\s*,\s*|\s+:\s+/)
    .map((part) => part.trim())
    .filter(Boolean);
}

async function knownMockUpstreams(): Promise<string[]> {
  if ((process.env.AI_MODE ?? '').trim().toLowerCase() !== 'mock') return [];
  const names = ['mock-ai-0', 'mock-ai-1'];
  const resolved = await Promise.all(
    names.map(async (name, index) => {
      try {
        const { address } = await lookup(name);
        return `${address}:${index === 0 ? '8101' : '8201'}`;
      } catch {
        return null;
      }
    }),
  );
  return resolved.filter((value): value is string => value !== null);
}

export async function GET(req: NextRequest) {
  const auth = await requireUser(req, canTelemetry);
  if (auth.response) return auth.response;

  const db = pool();
  const [pendingResult, attemptsResult, known] = await Promise.all([
    db.query<{ pending: string }>(
      `SELECT count(*)::text AS pending
         FROM items
        WHERE urgent = false AND status IN ('QUEUED', 'PROCESSING')`,
    ),
    db.query<AttemptRow>(
      `SELECT upstream, ok, t_recv
         FROM attempts
        WHERE upstream IS NOT NULL AND upstream <> ''
        ORDER BY t_recv ASC NULLS FIRST, id ASC`,
    ),
    knownMockUpstreams(),
  ]);

  const stats = new Map<string, UpstreamStats>();
  const ensure = (upstream: string) => {
    let stat = stats.get(upstream);
    if (!stat) {
      stat = { count: 0, latestAt: -Infinity, latestOk: false, recentAt: -Infinity };
      stats.set(upstream, stat);
    }
    return stat;
  };

  for (const upstream of known) ensure(upstream);
  const now = Date.now();
  const recentWindow = now - 30_000;
  for (const attempt of attemptsResult.rows) {
    const timestamp = attempt.t_recv == null ? NaN : new Date(attempt.t_recv).getTime();
    for (const upstream of splitUpstreams(attempt.upstream)) {
      const stat = ensure(upstream);
      if (attempt.ok) stat.count += 1;
      if (Number.isFinite(timestamp)) {
        if (timestamp >= stat.latestAt) {
          stat.latestAt = timestamp;
          stat.latestOk = attempt.ok;
        }
        if (attempt.ok && timestamp >= recentWindow) stat.recentAt = Math.max(stat.recentAt, timestamp);
      }
    }
  }

  const rows = [...stats.entries()].sort(([a], [b]) => a.localeCompare(b)).map(([upstream, stat]) => {
    const otherHasRecentAnswer = [...stats.entries()].some(
      ([other, otherStat]) => other !== upstream && otherStat.recentAt >= recentWindow,
    );
    const down = (stat.latestAt !== -Infinity && !stat.latestOk)
      || (stat.recentAt < recentWindow && otherHasRecentAnswer);
    return { upstream, state: down ? 'down' : 'up', count: stat.count };
  });

  return NextResponse.json(
    { pending: Number(pendingResult.rows[0]?.pending ?? 0), upstreams: rows },
    { headers },
  );
}
