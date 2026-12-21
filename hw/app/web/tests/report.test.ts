import { describe, expect, it } from 'vitest';
import { aggregateReport, CSV_HEADER, toCsv, type AggRow } from '../lib/report';
import { bangkokDate } from '../lib/rules';

const counts = (unit: string, status: string, n: number): AggRow => ({ unit, status, n });

describe('daily report aggregation (G9/G10)', () => {
  it('always returns U1 and U2, counts current statuses, and excludes INVALID/ERROR from ok rate', () => {
    const rows = aggregateReport([
      counts('U1', 'OK', 3),
      counts('U1', 'WARN', 1),
      counts('U1', 'ALERT', 1),
      counts('U1', 'INVALID', 2),
      counts('U1', 'ERROR', 1),
    ]);

    expect(rows).toEqual([
      { unit: 'U1', total: 8, ok: 3, warn: 1, alert: 1, invalid: 2, error: 1, okRate: '60.0', red: true },
      { unit: 'U2', total: 0, ok: 0, warn: 0, alert: 0, invalid: 0, error: 0, okRate: 'NA', red: false },
    ]);
  });

  it('rounds half up and marks only rates below 75.0 as red', () => {
    const rows = aggregateReport([
      counts('U1', 'OK', 1), counts('U1', 'WARN', 7), counts('U1', 'ALERT', 8),
      counts('U2', 'OK', 3), counts('U2', 'WARN', 1),
    ]);
    expect(rows[0]).toMatchObject({ okRate: '6.3', red: true });
    expect(rows[1]).toMatchObject({ okRate: '75.0', red: false });
  });

  it('handles rates on either side of the threshold and an INVALID-only unit', () => {
    const rows = aggregateReport([
      counts('U1', 'OK', 149), counts('U1', 'WARN', 40), counts('U1', 'ALERT', 10),
      counts('U2', 'INVALID', 2),
    ]);
    expect(rows[0]).toMatchObject({ total: 199, okRate: '74.9', red: true });
    expect(rows[1]).toMatchObject({ total: 2, okRate: 'NA', red: false });
  });

  it('reflects overridden status counts in the supplied aggregate rows', () => {
    const rows = aggregateReport([
      counts('U1', 'OK', 4), counts('U1', 'ALERT', 1),
    ]);
    expect(rows[0]).toMatchObject({ total: 5, ok: 4, alert: 1, okRate: '80.0', red: false });
  });
});

describe('CSV report (G11)', () => {
  it('emits the required header and values matching report rows, including the empty U2 row', () => {
    const rows = aggregateReport([
      counts('U1', 'OK', 3), counts('U1', 'WARN', 1), counts('U1', 'ALERT', 1),
    ]);
    expect(CSV_HEADER).toBe('date,unit,total,ok,warn,alert,invalid,error,ok_rate');
    expect(toCsv('2026-12-21', rows)).toBe([
      CSV_HEADER,
      '2026-12-21,U1,5,3,1,1,0,0,60.0',
      '2026-12-21,U2,0,0,0,0,0,0,NA',
      '',
    ].join('\n'));
  });
});

describe('Bangkok report date (G9)', () => {
  it('switches at midnight in Asia/Bangkok', () => {
    expect(bangkokDate(new Date('2026-12-20T16:59:59Z'))).toBe('2026-12-20');
    expect(bangkokDate(new Date('2026-12-20T17:00:00Z'))).toBe('2026-12-21');
  });
});
