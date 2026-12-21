I wrote `test/e2e/test_rules.py`, but it hasn't run against the real web yet: `http://localhost:3430` wasn't answering (connection refused). So the PASS results below are from a mock server I built in `/tmp` to try the script's steps, not from ShopSnap.

**What I did**
- The file has 40 test codes, matched 1:1 with the plan (none missing, none duplicated, none outside the plan). That is the 38 codes in section 2.1: TC-R1-1…8, TC-R2-1…7, TC-R3-1…4, TC-R4-1…7, TC-PRI-1…6, TC-MOCK-1…3, TC-ANS-1/2 and TC-RULE-1. It also has TC-BUG-1/2. Their plan row lists all 4 files, and `test_rules.py` runs last alphabetically, so I put them here.
- Test order follows section 1.8 of the plan: send the B-R1 batch once through the UI (27 files) → R4 one file per batch → TC-PRI-2 → TC-PRI-6 → TC-RULE-1 → TC-ANS-2 → TC-BUG.
- The status checks read `data-status` from `/results` and wait with `expect` (no long sleeps). The API is used only for reset, for waiting until results are final, and for the plan's API-type cases (TC-ANS-1, TC-RULE-1, and the image short side in R4).
- The real `/results` page has no item id and doesn't show the short side. Several R4 files share the name `kA_f90_d100.jpg`, so the script tells their rows apart using the item id from `/api/results`, which lists rows in the same order as the page.
- The conftest doesn't create the `prog49/` folder (it would give a 60×80 image), so for TC-R4-7 the script builds a real progressive 49×80 JPEG with Pillow.

**What I actually verified**
- Collection: all 40 codes match the plan exactly.
- Every expected value matches the plan table and the B-track rule calculation in conftest. The R4 test files really have a short side of 49 / 50 / 51 px.
- **TC-ANS-2 passed against the real `ai/common/hw.py`**: conf_pct = 95, 80, 79, 50, 49, 100, 0 and desc_len = 13, 0, 0, 13.
- TC-R1-1 against port 3430 came out as BLOCKED (setup error), which is the right outcome when the web is down.
- On the mock server (using the same testids as the real code and the inline submit script copied from `submit/page.tsx`), 38 passed. When I seeded wrong behaviour into the mock (short side 50 → INVALID, conf 80 → WARN), the script caught it: TC-R1-5, TC-R4-2, TC-R4-5 and TC-RULE-1 failed. TC-BUG-1 found 2 rules failing newly and wrote `bug-summary.json`, and TC-BUG-2 passed after switching back. GIFs came out at about 200 KB per TC.

**Not yet verified**
- None of the 38 web cases have run against the real ShopSnap. Things still unconfirmed there: real login and `/submit`, the mock AI's category names and how the dispatcher records `originalStatus`, the 36-row count for TC-RULE-1, and how `imageShortSide` is read from a progressive JPEG.
- TC-BUG-1/2 have not been tried with the real web's `BUG_MODE`.
- For the record, I opened `web/lib/rules.ts` (allowed in the brief) and it contains the `BUG_MODE` branches. The tests don't use any of that; all expectations come from the plan.

To run it: `BASE_URL=http://localhost:3430 /tmp/e0venv/bin/python -m pytest test/e2e/test_rules.py` (that venv has playwright and Chromium working).