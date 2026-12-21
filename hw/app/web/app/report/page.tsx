// /report — reviewer-only daily report, calculated from current item statuses.
import { cookies } from 'next/headers';
import { forbidden, redirect } from 'next/navigation';
import NavBar from '@/components/NavBar';
import { getSessionUser } from '@/lib/auth';
import { canReport } from '@/lib/access';
import { loadReport, isValidDate } from '@/lib/report';
import { bangkokDate } from '@/lib/rules';

export const dynamic = 'force-dynamic';

type SearchParams = Promise<{ date?: string | string[] }>;

export default async function ReportPage({ searchParams }: { searchParams: SearchParams }) {
  const user = await getSessionUser(await cookies());
  if (!user) redirect('/login');

  if (!canReport(user)) forbidden();

  const params = await searchParams;
  const requested = typeof params.date === 'string' ? params.date : undefined;
  const date = requested && isValidDate(requested) ? requested : bangkokDate(new Date());
  const rows = await loadReport(date);

  return (
    <>
      <NavBar user={user} />
      <main className="mx-auto max-w-7xl space-y-4 p-6">
        <h1 className="text-xl font-bold">รายงานประจำวัน</h1>
        <form method="get" className="flex items-center gap-3">
          <label htmlFor="report-date">วันที่</label>
          <input
            id="report-date"
            data-testid="report-date"
            name="date"
            type="date"
            defaultValue={date}
            className="rounded border px-3 py-2"
          />
          <button type="submit" className="rounded bg-blue-600 px-4 py-2 text-white">ดูรายงาน</button>
        </form>
        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-left">
            <thead>
              <tr>
                <th className="border p-2">หน่วย</th><th className="border p-2">รวม</th>
                <th className="border p-2">OK</th><th className="border p-2">WARN</th>
                <th className="border p-2">ALERT</th><th className="border p-2">INVALID</th>
                <th className="border p-2">ERROR</th><th className="border p-2">อัตราปกติ</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr
                  key={row.unit}
                  data-testid="report-row"
                  data-unit={row.unit}
                  data-ok-rate={row.okRate}
                  data-alert={row.red ? 'red' : 'none'}
                  data-total={row.total}
                  data-n-ok={row.ok}
                  data-n-warn={row.warn}
                  data-n-alert={row.alert}
                  data-n-invalid={row.invalid}
                  data-n-error={row.error}
                  className={row.red ? 'bg-red-100 text-red-900' : undefined}
                >
                  <td className="border p-2">{row.unit}</td>
                  <td className="border p-2">{row.total}</td>
                  <td className="border p-2">{row.ok}</td>
                  <td className="border p-2">{row.warn}</td>
                  <td className="border p-2">{row.alert}</td>
                  <td className="border p-2">{row.invalid}</td>
                  <td className="border p-2">{row.error}</td>
                  <td className="border p-2">{row.okRate}%</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <a
          data-testid="report-export-csv"
          href={`/api/report/csv?date=${encodeURIComponent(date)}`}
          className="inline-block rounded border px-4 py-2"
        >
          ส่งออก CSV
        </a>
      </main>
    </>
  );
}
