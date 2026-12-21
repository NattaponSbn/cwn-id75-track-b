#!/usr/bin/env python3
"""Build results/deploy/E2E.md (step C1) from REAL data only: GET /api/results + nginx_access.log.

Run on the rented machine after submitting the first 10 ORDER items through the web (AI_MODE=gpu):
  E2E_PASSWORD=... python3 make_e2e.py --base http://localhost:3430 --nginx-log results/serving/nginx_access.log \
      --groups 8101-8104,8201-8204 --out results/deploy/E2E.md [--n 10] [--user reviewer1]
Exit 0 only if every row has request_id + status, every request_id is in the log, and every GPU group appears.
Nothing is estimated: a missing value is written as MISSING and the exit code is 1.
"""
import argparse, json, os, sys, urllib.request, http.cookiejar


def parse_groups(spec):
    out = []
    for part in spec.split(','):
        a, _, b = part.partition('-')
        out.append((part, int(a), int(b or a)))
    return out


def group_of(addr, groups):
    last = (addr or '').split(',')[-1].strip()          # failover: only the last hop answered
    try:
        port = int(last.rsplit(':', 1)[1])
    except (IndexError, ValueError):
        return None
    for name, lo, hi in groups:
        if lo <= port <= hi:
            return name
    return None


def read_log(path):
    log = {}
    for line in open(path, encoding='utf-8', errors='replace'):
        f = line.rstrip('\n').split('|')
        if len(f) >= 9:
            log[f[0]] = dict(upstream=f[2], status=f[5], method=f[6], uri=f[7])
    return log


def build(rows, log, groups):
    lines = ['# E2E (ขั้น C1) — ส่งผ่านเว็บ โหมด GPU', '',
             f'สร้างโดย `app/scripts/make_e2e.py` จากข้อมูลจริง: `GET /api/results` + `nginx_access.log` ({len(rows)} รายการ)', '',
             '| # | ไฟล์ | request_id | x_upstream (เว็บ) | upstream ใน nginx_access.log | สถานะ | พบใน log | กลุ่ม GPU |',
             '|---:|---|---|---|---|---|---|---|']
    ok, seen = True, set()
    for i, r in enumerate(rows, 1):
        rid = r.get('requestId') or ''
        lg = log.get(rid)
        grp = group_of(r.get('upstream'), groups)
        if grp:
            seen.add(grp)
        bad = not rid or not r.get('status') or lg is None
        ok &= not bad
        lines.append(f"| {i} | {r.get('filename')} | {rid or 'MISSING'} | {r.get('upstream') or 'MISSING'} | "
                     f"{lg['upstream'] if lg else 'MISSING'} | {r.get('status') or 'MISSING'} | {'ใช่' if lg else 'ไม่พบ'} | {grp or '-'} |")
    missing = [g[0] for g in groups if g[0] not in seen]
    ok &= not missing
    lines += ['', f"- ทุก request_id พบใน nginx_access.log: **{'ใช่' if all(log.get(r.get('requestId') or '') for r in rows) else 'ไม่'}**",
              f"- กลุ่ม GPU ที่พบ: {', '.join(sorted(seen)) or '-'}" + (f" · **ขาด: {', '.join(missing)}**" if missing else ''), '']
    return '\n'.join(lines), ok


def fetch(base, user, pw):
    cj = http.cookiejar.CookieJar()
    op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
    req = urllib.request.Request(base + '/api/auth/login', json.dumps({'username': user, 'password': pw}).encode(),
                                 {'Content-Type': 'application/json'})
    op.open(req, timeout=30).read()
    return json.load(op.open(base + '/api/results', timeout=30))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--base', default='http://localhost:3430'); ap.add_argument('--nginx-log', required=True)
    ap.add_argument('--groups', required=True); ap.add_argument('--out', default='results/deploy/E2E.md')
    ap.add_argument('--n', type=int, default=10); ap.add_argument('--user', default='reviewer1')
    ap.add_argument('--results-json', help='use a saved /api/results response instead of fetching (tests)')
    a = ap.parse_args()
    data = json.load(open(a.results_json)) if a.results_json else fetch(a.base, a.user, os.environ['E2E_PASSWORD'])
    rows = data['rows'] if isinstance(data, dict) else data
    rows = [r for r in rows if r.get('seq') not in ('', None)]
    rows.sort(key=lambda r: int(r['seq']))
    rows = rows[:a.n]
    doc, ok = build(rows, read_log(a.nginx_log), parse_groups(a.groups))
    if len(rows) < a.n:
        ok = False; doc += f'\n**ไม่ครบ:** มี {len(rows)} จาก {a.n} รายการ\n'
    os.makedirs(os.path.dirname(a.out) or '.', exist_ok=True)
    open(a.out, 'w', encoding='utf-8').write(doc)
    print(doc); sys.exit(0 if ok else 1)


if __name__ == '__main__':
    main()
