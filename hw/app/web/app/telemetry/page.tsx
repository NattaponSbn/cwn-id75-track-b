import { lookup } from 'node:dns/promises';
import { cookies } from 'next/headers';
import { forbidden, redirect } from 'next/navigation';
import { getSessionUser } from '@/lib/auth';
import { pool } from '@/lib/db';

export const dynamic = 'force-dynamic';

type AttemptRow = { upstream: string | null; ok: boolean; t_recv: Date | string | null };
type Stats = { count: number; latestAt: number; latestOk: boolean; recentAt: number };

function splitUpstreams(value: string | null): string[] {
  return value?.split(/\s*,\s*|\s+:\s+/).map((part) => part.trim()).filter(Boolean) ?? [];
}

async function knownMockUpstreams(): Promise<string[]> {
  if ((process.env.AI_MODE ?? '').trim().toLowerCase() !== 'mock') return [];
  const names = ['mock-ai-0', 'mock-ai-1'];
  const resolved = await Promise.all(names.map(async (name, index) => {
    try {
      const { address } = await lookup(name);
      return `${address}:${index === 0 ? '8101' : '8201'}`;
    } catch {
      return null;
    }
  }));
  return resolved.filter((value): value is string => value !== null);
}

export default async function TelemetryPage() {
  const user = await getSessionUser(await cookies());
  if (!user) redirect('/login');

  if (user.role !== 'admin') forbidden();

  const db = pool();
  const [pendingResult, attemptsResult, known] = await Promise.all([
    db.query<{ pending: string }>(
      `SELECT count(*)::text AS pending FROM items
        WHERE urgent = false AND status IN ('QUEUED', 'PROCESSING')`,
    ),
    db.query<AttemptRow>(
      `SELECT upstream, ok, t_recv FROM attempts
        WHERE upstream IS NOT NULL AND upstream <> ''
        ORDER BY t_recv ASC NULLS FIRST, id ASC`,
    ),
    knownMockUpstreams(),
  ]);

  const stats = new Map<string, Stats>();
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
    const hops = splitUpstreams(attempt.upstream);
    hops.forEach((upstream, i) => {
      // NGINX failover: every hop but the last failed; only the last one answered.
      const hopOk = attempt.ok && i === hops.length - 1;
      const stat = ensure(upstream);
      if (hopOk) stat.count += 1;
      if (Number.isFinite(timestamp)) {
        if (timestamp >= stat.latestAt) {
          stat.latestAt = timestamp;
          stat.latestOk = hopOk;
        }
        if (hopOk && timestamp >= recentWindow) stat.recentAt = Math.max(stat.recentAt, timestamp);
      }
    });
  }

  const rows = [...stats.entries()].sort(([a], [b]) => a.localeCompare(b)).map(([upstream, stat]) => {
    const otherHasRecentAnswer = [...stats.entries()].some(
      ([other, otherStat]) => other !== upstream && otherStat.recentAt >= recentWindow,
    );
    const down = (stat.latestAt !== -Infinity && !stat.latestOk)
      || (stat.recentAt < recentWindow && otherHasRecentAnswer);
    return { upstream, state: down ? 'down' : 'up', count: stat.count };
  });

  return (
    <main className="mx-auto max-w-5xl p-6">
      <meta httpEquiv="refresh" content="2" />
      <h1 className="mb-4 text-xl font-bold">สถานะระบบ</h1>
      <p className="mb-5">งานคิวปกติค้าง: <strong data-testid="telemetry-pending">{Number(pendingResult.rows[0]?.pending ?? 0)}</strong></p>
      <div className="overflow-x-auto">
        <table className="w-full border-collapse text-left">
          <thead><tr><th className="border p-2">Upstream</th><th className="border p-2">สถานะ</th><th className="border p-2">สำเร็จตั้งแต่ reset</th></tr></thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.upstream} data-testid="upstream-row" data-upstream={row.upstream} data-state={row.state} data-count={row.count}>
                <td className="border p-2">{row.upstream}</td>
                <td className={`border p-2 ${row.state === 'down' ? 'text-red-700' : 'text-green-700'}`}>{row.state}</td>
                <td className="border p-2">{row.count}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </main>
  );
}
