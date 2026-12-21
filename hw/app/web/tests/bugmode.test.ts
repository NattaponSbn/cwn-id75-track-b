import { afterAll, beforeAll, describe, expect, it, vi } from 'vitest';

let r: typeof import('../lib/rules');
const saved = process.env.BUG_MODE;

beforeAll(async () => {
  process.env.BUG_MODE = '1';
  vi.resetModules();
  r = await import('../lib/rules');
});
afterAll(() => {
  if (saved === undefined) delete process.env.BUG_MODE; else process.env.BUG_MODE = saved;
  vi.resetModules();
});

const item = (conf_pct: number, desc_len = 100, category = 'Apparel', shortSide = 100) =>
  ({ conf_pct, desc_len, category, shortSide });

describe('BUG_MODE=1: only the specified boundaries change', () => {
  it('R1: confidence 80 becomes WARN; adjacent values and lower bands stay correct', () => {
    expect(r.classifyItemStatus(item(79))).toBe('WARN');
    expect(r.classifyItemStatus(item(80))).toBe('WARN');
    expect(r.classifyItemStatus(item(81))).toBe('OK');
    expect(r.classifyItemStatus(item(50))).toBe('WARN');
    expect(r.classifyItemStatus(item(49))).toBe('ALERT');
  });

  it('R4: short side 50 becomes INVALID; 49 and 51 retain their normal outcomes', () => {
    expect(r.classifyItemStatus(item(90, 100, 'Apparel', 49))).toBe('INVALID');
    expect(r.classifyItemStatus(item(90, 100, 'Apparel', 50))).toBe('INVALID');
    expect(r.classifyItemStatus(item(90, 100, 'Apparel', 51))).toBe('OK');
  });

  it('G6 bug: total 200 is rejected (P+n<200), 199 accepted', () => {
    expect(r.admitNormalBatch(180, 20)).toEqual({ ok: false, retryAfter: 60 });
    expect(r.admitNormalBatch(179, 20)).toEqual({ ok: true });
  });

  it('R2, R3 and G7 remain active', () => {
    expect(r.classifyItemStatus(item(90, 19))).toBe('WARN');
    expect(r.classifyItemStatus(item(90, 201))).toBe('WARN');
    expect(r.classifyItemStatus(item(90, 100, 'Personal Care'))).toBe('WARN');
    expect(r.classifyItemStatus(item(10, 100, 'Personal Care', 49))).toBe('INVALID');
  });
});

describe('unrelated shared rules remain unchanged in BUG_MODE', () => {
  it('batch limits, urgency fairness, override reason and report threshold', () => {
    const mk = (n: number) => Array.from({ length: n }, (_, i) => ({ name: `a${i}.jpg`, size: 1 }));
    expect(r.validateBatch(mk(5), true).ok).toBe(true);
    expect(r.validateBatch(mk(6), true)).toMatchObject({ ok: false, code: 'G3' });
    expect(r.nextPickUrgent({ urgentWaiting: true, normalWaiting: true, streak: 3 })).toBe(true);
    expect(r.nextPickUrgent({ urgentWaiting: true, normalWaiting: true, streak: 4 })).toBe(false);
    expect(r.validateReason('123456789')).toBe(false);
    expect(r.validateReason('1234567890')).toBe(true);
    expect(r.isRed(749)).toBe(true);
    expect(r.isRed(750)).toBe(false);
  });
});
