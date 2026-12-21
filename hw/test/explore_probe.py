"""สคริปต์สำรวจ (D1) ของ ShopSnap: ใช้ Api/ตัวสร้างภาพของ e2e/conftest.py + Playwright (python)
ผลทุกข้อเขียนลง evidence/exploration/probe-results.json (ค่าที่ 'พบ' มาจากเว็บจริง)
ใช้: BASE_URL=http://localhost:3430 python explore_probe.py  (ทำ reset ฐานข้อมูลของเว็บที่ชี้ไป)"""
import json, os, sys, time, tempfile, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent / "e2e"))
import conftest as c
from playwright.sync_api import sync_playwright

BASE = os.environ.get("BASE_URL", "http://localhost:3430")
OUT = pathlib.Path(__file__).parent / "evidence" / "exploration"; OUT.mkdir(parents=True, exist_ok=True)
api = c.Api(BASE, c.TEST_KEY)
tmp = pathlib.Path(tempfile.mkdtemp()); R = []
FINAL = ("OK","WARN","ALERT","INVALID","ERROR")

def rec(ch, key, expect, found, note=""):
    R.append({"charter": ch, "probe": key, "expected": expect, "found": found, "note": note}); print(ch, key, "->", str(found)[:150])
def mk(name, **kw): return c.write_image(tmp, name, **kw)
def rows(ck):
    j = api.get("/api/results", cookie=ck).json()
    if isinstance(j, list): return j
    for k in ("rows","items"):
        if isinstance(j, dict) and k in j: return j[k]
    return []
def wait_final(ck, n, t=60):
    end = time.time() + t
    while time.time() < end:
        rs = rows(ck)
        if len(rs) >= n and all(x.get("status") in FINAL for x in rs): return rs
        time.sleep(0.5)
    return rows(ck)
def fresh(*users):
    api.reset(); return {u: api.login(u)[0] for u in users}

# ---------- CH-1
for n in (0,1,29,30,31):
    ck = fresh("staff1"); r = api.submit(ck["staff1"], [mk(f"kA_f90_d100_n{i:02d}.jpg") for i in range(n)])
    rec("CH-1", f"batch-{n}", "รับถ้า 1–30 · ปฏิเสธถ้า 0/31", f"HTTP {r.status} {r.text[:90]}")
ck = fresh("staff1"); s1 = ck["staff1"]
for ext,fmt in ((".JPG","JPEG"),(".jpeg","JPEG"),(".PNG","PNG"),(".gif","GIF"),(".webp","WEBP")):
    r = api.submit(s1, [mk(f"kA_f90_d100_x{ext}", fmt=fmt)]); rec("CH-1", f"ext{ext}", "jpg/jpeg/png รับ · gif/webp ปฏิเสธ (.JPG ไม่ระบุ)", f"HTTP {r.status} {r.text[:80]}")
r = api.submit(s1, [mk("doc.pdf", data=b"%PDF-1.4\n%%EOF\n")]); rec("CH-1","pdf","ปฏิเสธ", f"HTTP {r.status} {r.text[:80]}")
r = api.submit(s1, [mk("fake.jpg", data=b"hello")]); rec("CH-1","fake-jpg-hello","ปฏิเสธ (magic bytes)", f"HTTP {r.status} {r.text[:80]}")
r = api.submit(s1, [mk("empty.png", data=b"")]); rec("CH-1","empty-0-byte","ปฏิเสธ", f"HTTP {r.status} {r.text[:80]}")
r = api.submit(s1, [mk("kA_f90_d100_png_as_jpg.jpg", fmt="PNG")]); rec("CH-1","png-content-named-jpg","ไม่ระบุ (เอกสารไม่ระบุ)", f"HTTP {r.status} {r.text[:80]}")
for sz in (5242879, 5242880, 5242881):
    ck = fresh("staff1"); r = api.submit(ck["staff1"], [mk(f"kA_f90_d100_sz{sz}.png", size=sz)]); rec("CH-1", f"size-{sz}", "รับ ≤5,242,880 · ปฏิเสธ 5,242,881", f"HTTP {r.status} {r.text[:70]}")
ck = fresh("staff1"); r = api.submit(ck["staff1"], [mk("kA_f90_d100_big.png", size=5242881)] + [mk(f"kA_f90_d100_at{i}.jpg") for i in range(4)])
rec("CH-1","atomic","ปฏิเสธทั้งชุด · 0 แถวใหม่", f"HTTP {r.status} · rows={len(rows(ck['staff1']))}")
for n in (5,6):
    ck = fresh("staff1"); r = api.submit(ck["staff1"], [mk(f"kA_f90_d100_u{i}.jpg") for i in range(n)], urgent=True); rec("CH-1", f"urgent-{n}", "5 รับ · 6 ปฏิเสธ", f"HTTP {r.status} {r.text[:60]}")
r = api.submit(None, [mk("kA_f90_d100_noauth.jpg")]); rec("CH-1","submit-no-login","401", f"HTTP {r.status}")
ck = fresh("staff1"); r = api.submit(ck["staff1"], [mk("เสื้อยืดสีแดง.jpg")]); rr = wait_final(ck["staff1"],1,15)
rec("CH-1","thai-filename","รับและไม่พัง (ไม่ระบุ)", f"HTTP {r.status}", f"status={rr[0].get('status') if rr else None}")

# ---------- CH-2
ck = fresh("staff1"); s1 = ck["staff1"]
cases = {"kA_f49_d100.jpg":{}, "kA_f50_d100.jpg":{}, "kA_f80_d100.jpg":{}, "kA_f90_d19.jpg":{}, "kA_f90_d201.jpg":{}, "kP_f90_d100.jpg":{},
         "kP_f40_d100.jpg":{}, "kZ_f90_d100.jpg":{}, "kA_f101_d100.jpg":{}, "kA_f100_d100.jpg":{}, "kA_f0_d0.jpg":{}, "KA_F90_D100.jpg":{}, "shirt.jpg":{}, "kA_f90_d1000.jpg":{}, "kA_f90_d100_note.jpg":{}}
files = [mk(n) for n in cases]
files += [mk("kA_f90_d100_w49h80.jpg", w=49, h=80), mk("kA_f90_d100_w50h80.jpg", w=50, h=80), mk("kA_f90_d100_w80h49.jpg", w=80, h=49), mk("kA_f40_d100_w49h80.jpg", w=49, h=80),
          mk("kP_f40_d19_w49h80.jpg", w=49, h=80), mk("kA_f90_d100_w49h49.png", w=49, h=49), mk("kA_f90_d100_w1h1.png", w=1, h=1),
          mk("kA_f90_d100_w4000h50.jpg", w=4000, h=50), mk("kA_f90_d100_w50h4000.png", w=50, h=4000), mk("kA_f90_d100_w49h80.png", w=49, h=80)]
api.submit(s1, files); rs = wait_final(s1, len(files), 90)
expd = {"kA_f49_d100.jpg":"ALERT","kA_f50_d100.jpg":"WARN","kA_f80_d100.jpg":"OK","kA_f90_d19.jpg":"WARN","kA_f90_d201.jpg":"WARN","kP_f90_d100.jpg":"WARN","kP_f40_d100.jpg":"ALERT","kA_f90_d100_w49h80.jpg":"INVALID","kA_f90_d100_w50h80.jpg":"OK","kA_f90_d100_w80h49.jpg":"INVALID","kA_f40_d100_w49h80.jpg":"INVALID","kP_f40_d19_w49h80.jpg":"INVALID","kA_f90_d100_w49h49.png":"INVALID","kA_f90_d100_w1h1.png":"INVALID","kA_f90_d100_w4000h50.jpg":"OK","kA_f90_d100_w50h4000.png":"OK","kA_f90_d100_w49h80.png":"INVALID","shirt.jpg":"OK","kA_f90_d100_note.jpg":"OK"}
for x in rs:
    rec("CH-2", f"mock-{x.get('filename')}", expd.get(x.get("filename"), "ตามกติกา/ค่าตั้งต้น"), x.get("status"), json.dumps({k:x.get(k) for k in x if k not in ("id","requestId","upstream","filename","unit","urgent","seq","originalStatus","attempts","status")}, ensure_ascii=False)[:120])

# ---------- CH-3
ck = fresh("staff1"); s1 = ck["staff1"]; api.pause()
api.submit(s1, [mk(f"n{i:02d}_kA_f90_d100.jpg") for i in range(1,11)])
api.submit(s1, [mk(f"u{i:02d}_kA_f90_d100.jpg") for i in range(1,6)], urgent=True)
api.submit(s1, [mk(f"u{i:02d}_kA_f90_d100.jpg") for i in range(6,11)], urgent=True)
api.resume(); rs = wait_final(s1, 20)
order = [x.get("filename","")[:3] for x in sorted(rs, key=lambda x: int(x.get("seq") or 0))]
rec("CH-3","order-4to1","u01-u04 n01 u05-u08 n02 u09 u10 n03…", " ".join(order))
ck = fresh("staff1","staff2"); api.pause()
for k in range(10): api.submit(ck["staff1"], [mk(f"p{k}_{i:02d}_kA_f90_d100.jpg") for i in range(20)])
rec("CH-3","pending-10x20","200 ค้างคิว", f"{len(rows(ck['staff1']))} rows")
r = api.submit(ck["staff2"], [mk("over1_kA_f90_d100.jpg")]); rec("CH-3","cap-201-other-unit","429 (P รวมทั้งระบบ ไม่แยกหน่วย) · Retry-After 60", f"HTTP {r.status} retry-after={r.header('retry-after')}")
r = api.submit(ck["staff1"], [mk(f"o{i}_kA_f90_d100.jpg") for i in range(8)]); rec("CH-3","cap-208","429 · 60", f"HTTP {r.status} retry-after={r.header('retry-after')}")
r = api.submit(ck["staff1"], [mk(f"q{i}_kA_f90_d100.jpg") for i in range(9)]); rec("CH-3","cap-209","429 · 120", f"HTTP {r.status} retry-after={r.header('retry-after')}")
r = api.submit(ck["staff1"], [mk(f"uu{i}_kA_f90_d100.jpg") for i in range(5)], urgent=True); rec("CH-3","urgent-at-cap","รับ ไม่นับ P", f"HTTP {r.status}")
api.resume()

# ---------- CH-4
ck = fresh("staff1","reviewer1"); s1 = ck["staff1"]
api.submit(s1, [mk("kA_f90_d100_p1.jpg"), mk("kA_f40_d100_p2.jpg"), mk("kA_f90_d100_poison_p3.jpg"), mk("kA_f90_d100_fail2_p4.jpg")])
rs = wait_final(s1, 4, 60)
rec("CH-4","retry-poison","OK/1 · ALERT/1 · ERROR/3 · OK/3", json.dumps({x.get("filename"):[x.get("status"),x.get("attempts")] for x in rs}, ensure_ascii=False))
poison = [x for x in rs if "poison" in str(x.get("filename"))]
if poison:
    r = api.post("/api/override", json_body={"itemId": poison[0]["id"], "status":"OK","reason":"x"*12}, cookie=ck["reviewer1"]); rec("CH-4","override-ERROR-item","ปฏิเสธ", f"HTTP {r.status} {r.text[:80]}")
time.sleep(4); rec("CH-4","attempts-stable","attempts ไม่เพิ่ม", json.dumps(sorted(x.get("attempts") for x in rows(s1))))
r = api.submit(s1, [mk("kA_f90_d100_poison_p3.jpg")]); rr = wait_final(s1, 5, 40)
rec("CH-4","resubmit-poison","รับเป็นรายการใหม่ · ERROR อีกครั้ง", f"HTTP {r.status} · rows={len(rr)} · ERROR={sum(x.get('status')=='ERROR' for x in rr)}")

# ---------- CH-5
users = ("staff1","staff2","reviewer1","admin1")
for label, reason in [("9 ตัว","abcdefghi"),("10 ตัว","abcdefghij"),("ไทย 9","ตู้ว่างมา"),("ไทย 10","ตู้ว่างมาก"),("ช่องว่าง+9","   abcdefghi  "),("emoji ×10","😀"*10),("ว่าง","")]:
    ck = fresh(*users); api.submit(ck["staff1"], [mk("kA_f60_d100.jpg")]); rs = wait_final(ck["staff1"],1); iid = rs[0]["id"]
    r = api.post("/api/override", json_body={"itemId": iid,"status":"OK","reason":reason}, cookie=ck["reviewer1"]); rec("CH-5", f"reason-{label}", "≥10 code point หลัง trim รับ", f"HTTP {r.status} {r.text[:60]}")
for u in ("staff1","staff2","admin1"):
    r = api.post("/api/override", json_body={"itemId": iid,"status":"OK","reason":"x"*12}, cookie=ck[u]); rec("CH-5", f"override-by-{u}","403", f"HTTP {r.status}")
r = api.post("/api/override", json_body={"itemId": iid,"status":"OK","reason":"x"*12}); rec("CH-5","override-no-login","401", f"HTTP {r.status}")
r = api.post("/api/override", json_body={"itemId": iid,"status":"BOGUS","reason":"x"*12}, cookie=ck["reviewer1"]); rec("CH-5","override-bad-status","422", f"HTTP {r.status}")
r = api.post("/api/override", json_body={"itemId": "nope","status":"OK","reason":"x"*12}, cookie=ck["reviewer1"]); rec("CH-5","override-unknown-id","4xx", f"HTTP {r.status} {r.text[:50]}")
api.post("/api/override", json_body={"itemId": iid,"status":"OK","reason":"x"*12}, cookie=ck["reviewer1"]); api.post("/api/override", json_body={"itemId": iid,"status":"ALERT","reason":"y"*12}, cookie=ck["reviewer1"])
rr = [x for x in rows(ck["reviewer1"]) if x["id"]==iid][0]; rec("CH-5","two-overrides","originalStatus คงเดิม", json.dumps(rr, ensure_ascii=False)[:300])
rec("CH-5","staff2-sees-U1","0 แถว", f"{len(rows(ck['staff2']))} rows · raw={api.get('/api/results', cookie=ck['staff2']).text[:80]}")
r = api.submit(ck["admin1"], [mk("kA_f90_d100_adm.jpg")]); rec("CH-5","admin-submit","403", f"HTTP {r.status}")
for u in ("staff1","admin1","reviewer1"):
    for p in ("/telemetry","/report","/submit","/results"):
        r = api.get(p, cookie=ck[u]); rec("CH-5", f"{u}-GET{p}", "ตามสิทธิ์ (REQUIREMENTS)", f"HTTP {r.status}")
for p in ("/results","/report","/telemetry","/submit"):
    r = api.get(p); rec("CH-5", f"anon-GET{p}", "redirect /login", f"HTTP {r.status} → {r.header('location')}")
_, r = api.login("staff1","wrong-pass"); rec("CH-5","wrong-pass","401", f"HTTP {r.status}")
_, r = api.login("staff1"); rec("CH-5","cookie-flags","HttpOnly", "; ".join(r.set_cookies))

# ---------- CH-6
ck = fresh("staff1","reviewer1","staff2")
api.submit(ck["staff1"], [mk(f"kA_f90_d100_k{i}.jpg") for i in range(3)]); wait_final(ck["staff1"],3)
r = api.get("/api/report/csv", cookie=ck["reviewer1"]); rec("CH-6","csv-default","header ตามโจทย์", r.text.replace("\n"," | ")[:200]+f" · content-type={r.header('content-type')} disp={r.header('content-disposition')}")
for q in ("date=2026-12-20","date=2026-02-30","date=abc","date=","date=2099-01-01"):
    r = api.get(f"/api/report/csv?{q}", cookie=ck["reviewer1"]); rec("CH-6", f"csv-{q}","ไม่พัง (ไม่ระบุ)", f"HTTP {r.status} {r.text[:60]!r}")
r = api.get("/api/report/csv", cookie=ck["staff1"]); rec("CH-6","csv-by-staff","403", f"HTTP {r.status}")
r = api.get("/api/report/csv"); rec("CH-6","csv-anon","401", f"HTTP {r.status}")
# ขอบเส้นแดง 75.0: OK 3 · WARN 1 = 75.0 (ไม่แดง) · OK 2 + WARN 1 = 66.7 (แดง)
for label, (a,w) in {"75.0":(3,1),"66.7":(2,1)}.items():
    ck = fresh("staff1","reviewer1")
    api.submit(ck["staff1"], [mk(f"kA_f90_d100_o{i}.jpg") for i in range(a)] + [mk(f"kA_f60_d100_w{i}.jpg") for i in range(w)]); wait_final(ck["staff1"], a+w)
    csv = api.get("/api/report/csv", cookie=ck["reviewer1"]).text.splitlines()[1]
    pg = api.get("/report", cookie=ck["reviewer1"]).text
    rec("CH-6", f"red-line-{label}", "75.0 ไม่แดง · 66.7 แดง", f"csv={csv} · หน้า: data-alert=\"red\" {'พบ' if 'data-alert=\"red\"' in pg else 'ไม่พบ'}")

# ---------- CH-7 + UI
ck = fresh("staff1","admin1"); api.submit(ck["staff1"], [mk(f"kA_f90_d100_lb{i:02d}.jpg") for i in range(30)]); wait_final(ck["staff1"],30)
rec("CH-7","health","200 ok", f"HTTP {api.get('/api/health').status} {api.get('/api/health').text}")
with sync_playwright() as p:
    b = p.chromium.launch(); ctx = b.new_context(viewport={"width":1280,"height":800}); pg = ctx.new_page()
    def login(u):
        pg.goto(BASE+"/login"); pg.get_by_test_id("login-username").fill(u); pg.get_by_test_id("login-password").fill(c.PASSWORD); pg.get_by_test_id("login-submit").click(); pg.wait_for_load_state("networkidle")
    login("admin1"); pg.goto(BASE+"/telemetry"); pg.wait_for_load_state("networkidle")
    ups = pg.get_by_test_id("upstream-row").evaluate_all("els=>els.map(e=>({u:e.dataset.upstream,s:e.dataset.state,c:e.dataset.count}))")
    rec("CH-7","telemetry-ui","2 upstream (8001/8002 ในวัน GPU; mock 2 ตัวตอนนี้) · ผลรวม count=30 · build-stamp", json.dumps(ups)+" pending="+pg.get_by_test_id("telemetry-pending").inner_text()+" stamp="+(pg.get_by_test_id("build-stamp").inner_text().replace("\n"," ") if pg.get_by_test_id("build-stamp").count() else "ไม่พบ"))
    pg.screenshot(path=str(OUT/"ch7-telemetry-admin.png"))
    pg.goto(BASE+"/results"); rec("CH-5","admin-ui-results","403 (UI)", f"url={pg.url} text={pg.inner_text('body')[:80]!r}"); pg.screenshot(path=str(OUT/"ch5-admin-results-403.png"))
    ctx.clear_cookies(); login("reviewer1"); pg.goto(BASE+"/report"); inp = pg.get_by_test_id("report-date"); yd = "2026-12-19"; inp.fill(yd)
    rec("CH-6","report-date-ui","ช่องวันที่เปลี่ยนค่าได้", f"fill({yd}) → ค่าในช่อง {inp.input_value()}"); pg.get_by_role("button", name="ดูรายงาน").click(); pg.wait_for_timeout(1500)
    rec("CH-6","report-date-submit","URL มี date=…", pg.url); pg.screenshot(path=str(OUT/"ch6-report-other-date.png"))
    ctx.clear_cookies(); api.reset(); login("staff1"); pg.goto(BASE+"/submit"); pg.screenshot(path=str(OUT/"ch1-submit-staff1.png"))
    f = [str(mk(f"kA_f90_d100_dbl{i}.jpg")) for i in range(3)]
    pg.get_by_test_id("submit-files").set_input_files(f); pg.get_by_test_id("submit-send").dblclick(); pg.wait_for_timeout(2500)
    rec("CH-1","double-click-send","ไม่เกิดชุดซ้ำ (ไม่ระบุ)", f"{len(rows(api.login('staff1')[0]))} rows จากไฟล์ 3 ไฟล์ · url={pg.url}"); pg.screenshot(path=str(OUT/"ch1-double-click.png"))
    pg.goto(BASE+"/submit"); pg.get_by_test_id("submit-send").click(); pg.wait_for_timeout(800)
    rec("CH-1","send-no-file","มี submit-error", pg.get_by_test_id("submit-error").inner_text() if pg.get_by_test_id("submit-error").count() else "ไม่พบ"); pg.screenshot(path=str(OUT/"ch1-no-file-error.png"))
    b.close()
api.reset()
(OUT/"probe-results.json").write_text(json.dumps(R, ensure_ascii=False, indent=1)); print("DONE", len(R))
