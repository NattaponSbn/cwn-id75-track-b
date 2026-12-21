import { describe, expect, it } from 'vitest';
import {
  admitNormalBatch, bangkokDate, computeStatus, formatOkRate, isRed, nextPickUrgent,
  okRateTenths, STATUS_RANK, validateBatch, validateReason, type Status,
} from '../lib/rules';

const f = (name: string, size = 1000) => ({ name, size });
const many = (n: number) => Array.from({ length: n }, (_, i) => f(`a${i}.jpg`));

describe('R1–R4 boundary table', () => {
  const rows: [string, number, number, number, Status][] = [
    // TC-R1-1..6: conf_pct 49, 50, 51, 79, 80, 81.
    ['Apparel', 49, 100, 80, 'ALERT'], ['Apparel', 50, 100, 80, 'WARN'],
    ['Apparel', 51, 100, 80, 'WARN'], ['Apparel', 79, 100, 80, 'WARN'],
    ['Apparel', 80, 100, 80, 'OK'], ['Apparel', 81, 100, 80, 'OK'],
    // TC-R2-1..6: description boundaries 19, 20, 21, 199, 200, 201.
    ['Apparel', 90, 19, 80, 'WARN'], ['Apparel', 90, 20, 80, 'OK'],
    ['Apparel', 90, 21, 80, 'OK'], ['Apparel', 90, 199, 80, 'OK'],
    ['Apparel', 90, 200, 80, 'OK'], ['Apparel', 90, 201, 80, 'WARN'],
    // TC-R3-1..4: Personal Care requires review; other mock categories do not.
    ['Personal Care', 90, 100, 80, 'WARN'], ['Apparel', 90, 100, 80, 'OK'],
    ['Accessories', 90, 100, 80, 'OK'], ['Footwear', 90, 100, 80, 'OK'],
    // TC-R4-1..3, where the short side comes from the uploaded image dimensions.
    ['Apparel', 90, 100, 49, 'INVALID'], ['Apparel', 90, 100, 50, 'OK'],
    ['Apparel', 90, 100, 51, 'OK'],
  ];
  it.each(rows)('category=%s conf=%i desc_len=%i shortSide=%i → %s', (category, conf_pct, desc_len, shortSide, exp) => {
    expect(computeStatus({ category, conf_pct, desc_len, shortSide })).toBe(exp);
  });
  it('applies TC-PRI-1 and TC-PRI-2 using G7 precedence', () => {
    expect(computeStatus({ category: 'Personal Care', conf_pct: 40, desc_len: 100, shortSide: 80 })).toBe('ALERT');
    expect(computeStatus({ category: 'Apparel', conf_pct: 40, desc_len: 100, shortSide: 49 })).toBe('INVALID');
  });
  it('applies TC-MOCK-1 default facts for an unrecognized filename', () => {
    // mock-ai maps shirt.jpg to kA_f90_d100: Apparel, conf 90, desc length 100.
    expect(computeStatus({ category: 'Apparel', conf_pct: 90, desc_len: 100, shortSide: 60 })).toBe('OK');
  });
  it('fails closed when the image short side is unavailable', () => {
    expect(computeStatus({ category: 'Apparel', conf_pct: 90, desc_len: 100, shortSide: Number.NaN })).toBe('INVALID');
  });
  it('rank', () => {
    expect(STATUS_RANK.INVALID).toBeGreaterThan(STATUS_RANK.ALERT);
    expect(STATUS_RANK.ALERT).toBeGreaterThan(STATUS_RANK.WARN);
    expect(STATUS_RANK.WARN).toBeGreaterThan(STATUS_RANK.OK);
  });
});

describe('G1–G3', () => {
  it('G1', () => {
    expect(validateBatch([], false)).toMatchObject({ ok: false, code: 'G1' });
    expect(validateBatch(many(1), false).ok).toBe(true);
    expect(validateBatch(many(30), false).ok).toBe(true);
    expect(validateBatch(many(31), false)).toMatchObject({ ok: false, code: 'G1' });
  });
  it('G2', () => {
    expect(validateBatch([f('a.JPG', 5242880)], false).ok).toBe(true);
    expect(validateBatch([f('a.png', 5242881)], false)).toMatchObject({ ok: false, code: 'G2' });
    expect(validateBatch([f('a.gif')], false)).toMatchObject({ ok: false, code: 'G2' });
    expect(validateBatch([f('a.JpEg')], false).ok).toBe(true);
  });
  it('G3', () => {
    expect(validateBatch(many(5), true).ok).toBe(true);
    expect(validateBatch(many(6), true)).toMatchObject({ ok: false, code: 'G3' });
    expect(validateBatch(many(6), false).ok).toBe(true);
  });
});

describe('G6', () => {
  it('admit / reject', () => {
    expect(admitNormalBatch(180, 19)).toEqual({ ok: true });
    expect(admitNormalBatch(180, 20)).toEqual({ ok: true });
    expect(admitNormalBatch(180, 21)).toEqual({ ok: false, retryAfter: 60 });
    expect(admitNormalBatch(180, 29)).toEqual({ ok: false, retryAfter: 120 });
  });
});

describe('G4 nextPickUrgent', () => {
  it('table', () => {
    expect(nextPickUrgent({ urgentWaiting: true, normalWaiting: true, streak: 3 })).toBe(true);
    expect(nextPickUrgent({ urgentWaiting: true, normalWaiting: true, streak: 4 })).toBe(false);
    expect(nextPickUrgent({ urgentWaiting: true, normalWaiting: false, streak: 9 })).toBe(true);
    expect(nextPickUrgent({ urgentWaiting: false, normalWaiting: true, streak: 0 })).toBe(false);
    expect(nextPickUrgent({ urgentWaiting: false, normalWaiting: false, streak: 0 })).toBe(false);
  });
  it('sequence U1..U10 / N1..N10', () => {
    let u = 10, n = 10, streak = 0;
    const out: string[] = [];
    while (u + n > 0) {
      const pickU = nextPickUrgent({ urgentWaiting: u > 0, normalWaiting: n > 0, streak });
      if (pickU) { out.push(`U${11 - u--}`); streak++; } else { out.push(`N${11 - n--}`); streak = 0; }
    }
    expect(out.slice(0, 13).join(' ')).toBe('U1 U2 U3 U4 N1 U5 U6 U7 U8 N2 U9 U10 N3');
  });
});

describe('G8', () => {
  it('code points', () => {
    expect(validateReason('123456789')).toBe(false);
    expect(validateReason('1234567890')).toBe(true);
    expect(validateReason('12345678901')).toBe(true);
    expect(validateReason('😀'.repeat(9))).toBe(false);
    expect(validateReason('😀'.repeat(10))).toBe(true);
    expect(validateReason('   123456789   ')).toBe(false);
  });
});

describe('G9 / G10', () => {
  it('rate', () => {
    expect(formatOkRate(okRateTenths(2, 1, 0))).toBe('66.7');
    expect(formatOkRate(okRateTenths(1, 4, 3))).toBe('12.5');
    expect(okRateTenths(0, 0, 0)).toBeNull();
    expect(formatOkRate(null)).toBe('NA');
    expect(formatOkRate(okRateTenths(1, 0, 0))).toBe('100.0');
  });
  it('red', () => {
    expect(isRed(749)).toBe(true);
    expect(isRed(750)).toBe(false);
    expect(isRed(751)).toBe(false);
    expect(isRed(null)).toBe(false);
  });
});

describe('G7', () => {
  it('Bangkok date', () => {
    expect(bangkokDate(new Date('2026-12-20T16:59:59Z'))).toBe('2026-12-20');
    expect(bangkokDate(new Date('2026-12-20T17:00:00Z'))).toBe('2026-12-21');
  });
});
