import { readdirSync, readFileSync, statSync } from 'node:fs';
import path from 'node:path';
import { describe, expect, it } from 'vitest';

const ROOT = path.resolve(__dirname, '..');
const SKIP = new Set(['node_modules', '.next', 'tests', '.git']);
const EXTS = new Set(['.ts', '.tsx', '.sql']);
const RULES = path.join('lib', 'rules.ts');

function scan(dir: string, out: string[] = []): string[] {
  for (const name of readdirSync(dir)) {
    const abs = path.join(dir, name);
    if (statSync(abs).isDirectory()) {
      if (!SKIP.has(name)) scan(abs, out);
    } else if (EXTS.has(path.extname(name)) && !name.endsWith('.d.ts')) out.push(path.relative(ROOT, abs));
  }
  return out;
}
const files = scan(ROOT);
const matching = (re: RegExp) =>
  files.filter((x) => re.test(readFileSync(path.join(ROOT, x), 'utf8'))).sort();

describe('single source of rules', () => {
  it('scans rules.ts', () => expect(files).toContain(RULES));
  it('mode variable only in lib/rules.ts', () => {
    const name = ['BUG', 'MODE'].join('_');
    expect(matching(new RegExp(`\\b${name}\\b`))).toEqual([RULES]);
  });
  it('5 MB byte limit only in lib/rules.ts', () => {
    expect(matching(/5_?242_?880|5\s*\*\s*1024\s*\*\s*1024/)).toEqual([RULES]);
  });
});
