/**
 * Daily report per unit (G9–G11). Counted from items.status at request time (post-override).
 * Formulas come from lib/rules only. aggregateReport/toCsv are pure.
 */
import { query } from './db';
import { formatOkRate, isRed, okRateTenths } from './rules';

export const REPORT_UNITS = ['U1', 'U2'] as const;
export type ReportUnit = (typeof REPORT_UNITS)[number];

export interface AggRow {
  unit: string;
  status: string;
  n: number | string;
}

export interface ReportRow {
  unit: ReportUnit;
  total: number;
  ok: number;
  warn: number;
  alert: number;
  invalid: number;
  error: number;
  okRate: string; // '90.0' | 'NA'
  red: boolean;
}

export const CSV_HEADER = 'date,unit,total,ok,warn,alert,invalid,error,ok_rate';

/** Turn (unit, status, count) rows into exactly one row per unit (U1, U2), zero-filled. */
export function aggregateReport(rows: AggRow[]): ReportRow[] {
  return REPORT_UNITS.map((unit) => {
    const c = { OK: 0, WARN: 0, ALERT: 0, INVALID: 0, ERROR: 0 } as Record<string, number>;
    for (const r of rows) {
      if (r.unit === unit && r.status in c) c[r.status] += Number(r.n);
    }
    const t = okRateTenths(c.OK, c.WARN, c.ALERT);
    return {
      unit,
      total: c.OK + c.WARN + c.ALERT + c.INVALID + c.ERROR,
      ok: c.OK,
      warn: c.WARN,
      alert: c.ALERT,
      invalid: c.INVALID,
      error: c.ERROR,
      okRate: formatOkRate(t),
      red: isRed(t),
    };
  });
}

export function toCsv(date: string, rows: ReportRow[]): string {
  const lines = rows.map((r) =>
    [date, r.unit, r.total, r.ok, r.warn, r.alert, r.invalid, r.error, r.okRate].join(','),
  );
  return [CSV_HEADER, ...lines].join('\n') + '\n';
}

export const DATE_RE = /^\d{4}-\d{2}-\d{2}$/;

export function isValidDate(s: string): boolean {
  if (!DATE_RE.test(s)) return false;
  const d = new Date(`${s}T00:00:00Z`);
  return !Number.isNaN(d.getTime()) && d.toISOString().slice(0, 10) === s;
}

export async function loadReport(date: string): Promise<ReportRow[]> {
  const rows = await query<AggRow>(
    `SELECT unit, status, count(*)::int AS n
       FROM items
      WHERE submitted_date = $1::date
      GROUP BY unit, status`,
    [date],
  );
  return aggregateReport(rows as AggRow[]);
}
