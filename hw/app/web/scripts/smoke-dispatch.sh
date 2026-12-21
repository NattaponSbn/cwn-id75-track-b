#!/usr/bin/env bash
set -uo pipefail

BASE=${BASE:-http://127.0.0.1:3430}
TEST_KEY=${TEST_KEY:-hw-test-key}
COOKIE_JAR=$(mktemp)
TMP_DIR=$(mktemp -d)
trap 'rm -rf "$COOKIE_JAR" "$TMP_DIR"' EXIT
FAILS=0
PASS=0

say() { if "$@"; then printf 'PASS %s\n' "$1"; PASS=$((PASS + 1)); else printf 'FAIL %s\n' "$1"; FAILS=$((FAILS + 1)); fi; }
db() { docker compose exec -T db psql -U shopsnap -d shopsnap -Atqc "$1"; }
api_reset() { curl -sS -o /dev/null -w '%{http_code}' -X POST "$BASE/api/test/reset" -H "X-Test-Key: $TEST_KEY"; }
pause_dispatcher() { curl -sS -o /dev/null -w '%{http_code}' -X POST "$BASE/api/test/dispatcher" -H "X-Test-Key: $TEST_KEY" -H 'Content-Type: application/json' -d "{\"paused\":$1}"; }
make_jpg() {
  local name=$1 count=${2:-1}
  for ((i=1;i<=count;i++)); do cp "$TMP_DIR/base.jpg" "$TMP_DIR/${name}_${i}.jpg"; done
}
submit_files() {
  local urgent=${1:-false}; shift
  local args=()
  local f
  for f in "$@"; do args+=( -F "files=@$f" ); done
  [[ $urgent == true ]] && args+=( -F urgent=true )
  curl -sS -b "$COOKIE_JAR" -c "$COOKIE_JAR" -D "$TMP_DIR/headers" -o "$TMP_DIR/body" -w '%{http_code}' -X POST "$BASE/api/submit" "${args[@]}"
}
wait_terminal() {
  local expected=$1 i n
  for ((i=0;i<60;i++)); do
    n=$(db "SELECT count(*) FROM items WHERE status IN ('QUEUED','PROCESSING')") || return 1
    [[ $n == "$expected" ]] && return 0
    sleep 1
  done
  return 1
}
json_count() { python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("count",-1))' "$TMP_DIR/body"; }
status_count() { db "SELECT count(*) FROM items WHERE status='$1'"; }

# Small valid 1×1 JPEG. The submit route reads its dimensions from the real header.
base64 -d >"$TMP_DIR/base.jpg" <<'JPEG'
/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAP//////////////////////////////////////////////////////////////////////////////////////2wBDAf//////////////////////////////////////////////////////////////////////////////////////wAARCAABAAEDASIAAhEBAxEB/8QAFQABAQAAAAAAAAAAAAAAAAAAAAb/xAAUEAEAAAAAAAAAAAAAAAAAAAAA/9oADAMBAAIQAxAAAAF//8QAFBABAAAAAAAAAAAAAAAAAAAAAP/aAAgBAQABBQJ//8QAFBEBAAAAAAAAAAAAAAAAAAAAAP/aAAgBAwEBPwF//8QAFBEBAAAAAAAAAAAAAAAAAAAAAP/aAAgBAgEBPwF//8QAFBABAAAAAAAAAAAAAAAAAAAAAP/aAAgBAQAGPwJ//8QAFBABAAAAAAAAAAAAAAAAAAAAAP/aAAgBAQABPyF//9oADAMBAAIAAwAAABD/xAAUEQEAAAAAAAAAAAAAAAAAAAAA/9oACAEDAQE/EAH/xAAUEQEAAAAAAAAAAAAAAAAAAAAA/9oACAECAQE/EAH/xAAUEAEAAAAAAAAAAAAAAAAAAAAA/9oACAEBAAE/EAH/2Q==
JPEG

# Obtain a staff session from the seeded account directly, so this smoke script also works
# while the optional login route is being assembled. No credentials are written to disk.
TOKEN=$(node -e "process.stdout.write(require('crypto').randomBytes(32).toString('base64url'))")
TOKEN_HASH=$(node -e "process.stdout.write(require('crypto').createHash('sha256').update(process.argv[1]).digest('hex'))" "$TOKEN")
docker compose exec -T db psql -U shopsnap -d shopsnap -v ON_ERROR_STOP=1 -q \
  -c "INSERT INTO sessions(token_hash,user_id,expires_at) SELECT '$TOKEN_HASH',id,now()+interval '1 hour' FROM users WHERE username='staff1' ON CONFLICT(token_hash) DO NOTHING" >/dev/null
printf 'cc_session=%s\n' "$TOKEN" >"$COOKIE_JAR"

code=$(api_reset)
[[ $code == 200 ]] && printf 'PASS reset\n' || { printf 'FAIL reset (%s)\n' "$code"; FAILS=$((FAILS+1)); }

# Authentication guard for the test routes.
code=$(curl -sS -o /dev/null -w '%{http_code}' -X POST "$BASE/api/test/reset")
[[ $code == 403 ]] && { printf 'PASS test-key-required\n'; PASS=$((PASS+1)); } || { printf 'FAIL test-key-required (%s)\n' "$code"; FAILS=$((FAILS+1)); }

# G4: pause to preserve enqueue order, then verify the exact 4:1 service order.
code=$(pause_dispatcher true)
[[ $code == 200 ]] || { printf 'FAIL pause (%s)\n' "$code"; FAILS=$((FAILS+1)); }
make_jpg normal 10; make_jpg urgent 5
code=$(submit_files false "$TMP_DIR"/normal_*.jpg)
[[ $code == 201 ]] || { printf 'FAIL normal-submit (%s)\n' "$code"; FAILS=$((FAILS+1)); }
code=$(submit_files true "$TMP_DIR"/urgent_*.jpg)
[[ $code == 201 ]] || { printf 'FAIL urgent-submit (%s)\n' "$code"; FAILS=$((FAILS+1)); }
code=$(pause_dispatcher false)
[[ $code == 200 ]] || { printf 'FAIL resume (%s)\n' "$code"; FAILS=$((FAILS+1)); }
check_order() {
  local got expected
  got=$(db "SELECT string_agg(regexp_replace(filename, '\\.jpg$', ''), ',' ORDER BY seq) FROM items") || return 1
  expected='urgent_1,urgent_2,urgent_3,urgent_4,normal_1,urgent_5,normal_2,normal_3,normal_4,normal_5,normal_6,normal_7,normal_8,normal_9,normal_10'
  [[ $got == "$expected" ]] || { echo "sequence mismatch: $got" >&2; return 1; }
  [[ $(db 'SELECT count(DISTINCT seq) FROM items') == 15 && $(db 'SELECT min(seq) FROM items') == 1 ]]
}
wait_terminal 0
say check_order

# G5 retries and poison isolation; filenames encode category, confidence, and description length.
api_reset >/dev/null; pause_dispatcher true >/dev/null
cp "$TMP_DIR/base.jpg" "$TMP_DIR/kC_f50_d20_fail2.jpg"
cp "$TMP_DIR/base.jpg" "$TMP_DIR/kF_f90_d100_poison.jpg"
cp "$TMP_DIR/base.jpg" "$TMP_DIR/kA_f90_d100_ok.jpg"
submit_files false "$TMP_DIR/kC_f50_d20_fail2.jpg" "$TMP_DIR/kF_f90_d100_poison.jpg" "$TMP_DIR/kA_f90_d100_ok.jpg" >/dev/null
pause_dispatcher false >/dev/null
check_retry() { wait_terminal 0 && [[ $(db "SELECT attempts FROM items WHERE filename='kC_f50_d20_fail2.jpg'") == 3 ]] && [[ $(db "SELECT status||':'||attempts FROM items WHERE filename='kF_f90_d100_poison.jpg'") == ERROR:3 ]] && [[ $(db "SELECT status FROM items WHERE filename='kA_f90_d100_ok.jpg'") == OK ]] && [[ $(db "SELECT category||':'||gender||':'||colour||':'||conf_pct||':'||desc_len FROM items WHERE filename='kC_f50_d20_fail2.jpg'") == 'Accessories:Unisex:Black:50:20' ]] && [[ $(db "SELECT image_short_side FROM items WHERE filename='kA_f90_d100_ok.jpg'") == 1 ]]; }
say check_retry

# G1/G2/G3 rejection is atomic; oversized file and invalid extension are also covered.
api_reset >/dev/null
make_jpg too_many 31
check_31() { [[ $(submit_files false "$TMP_DIR"/too_many_*.jpg) == 422 ]] && [[ $(db 'SELECT count(*) FROM items') == 0 ]]; }
say check_31
cp "$TMP_DIR/base.jpg" "$TMP_DIR/urgent_6.jpg"
check_urgent6() { [[ $(submit_files true "$TMP_DIR"/urgent_{1..6}.jpg) == 422 ]] && [[ $(db 'SELECT count(*) FROM items') == 0 ]]; }
say check_urgent6
dd if=/dev/zero of="$TMP_DIR/kA_f90_d100_large.jpg" bs=1M count=5 status=none
dd if=/dev/zero bs=1 count=1 status=none >>"$TMP_DIR/kA_f90_d100_large.jpg"
check_large() { [[ $(submit_files false "$TMP_DIR/kA_f90_d100_large.jpg") == 422 ]] && [[ $(db 'SELECT count(*) FROM items') == 0 ]]; }
say check_large
cp "$TMP_DIR/base.jpg" "$TMP_DIR/kA_f90_d100.gif"
check_gif() { [[ $(submit_files false "$TMP_DIR/kA_f90_d100.gif") == 422 ]] && [[ $(db 'SELECT count(*) FROM items') == 0 ]]; }
say check_gif

# G6: fill normal pending capacity while paused; 201st is rejected with Retry-After: 60,
# leaves no rows, while urgent submissions bypass the normal queue admission check.
api_reset >/dev/null; pause_dispatcher true >/dev/null
for chunk in {1..6}; do
  files=(); for i in $(seq 1 30); do f="$TMP_DIR/cap_${chunk}_${i}.jpg"; cp "$TMP_DIR/base.jpg" "$f"; files+=("$f"); done
  [[ $(submit_files false "${files[@]}") == 201 ]] || break
done
make_jpg reject 21
check_429() {
  local code retry rows
  code=$(submit_files false "$TMP_DIR"/reject_*.jpg)
  retry=$(awk 'BEGIN{IGNORECASE=1} /^Retry-After:/ {gsub("\r", "", $2); print $2}' "$TMP_DIR/headers")
  rows=$(db 'SELECT count(*) FROM items')
  [[ $code == 429 && $retry == 60 && $rows == 180 ]]
}
say check_429
cp "$TMP_DIR/base.jpg" "$TMP_DIR/urgent_cap.jpg"
check_urgent_bypass() { [[ $(submit_files true "$TMP_DIR/urgent_cap.jpg") == 201 ]] && [[ $(db "SELECT count(*) FROM items WHERE urgent=false") == 180 ]]; }
say check_urgent_bypass

printf 'smoke-dispatch: %s passed, %s failed\n' "$PASS" "$FAILS"
exit "$FAILS"
