#!/usr/bin/env bash
# ShopSnap · track B serving on the rented node (run ON the rented machine, cwd = hw/app or anywhere).
# vLLM (Qwen/Qwen3-VL-2B-Instruct + LoRA) 1 replica per GPU, started through serve_vllm.sh, behind NGINX :8080.
#
#   cluster.sh keyfile                       write the NGINX API-key map from $AI_API_KEY (chmod 600, never committed)
#   cluster.sh start c1|c2|c3 [--model trained|baseline] [--adapter DIR | --merged DIR] [--max-num-seqs N]
#        c1 = 1 vLLM :8001 CUDA_VISIBLE_DEVICES=0 --max-num-seqs 1                 -> nginx_c1.conf
#        c2 = 1 vLLM :8001 CUDA_VISIBLE_DEVICES=0 --max-num-seqs N (>= 2, def 256)  -> nginx_c2.conf
#        c3 = 2 vLLM :8001 GPU0 + :8002 GPU1, --max-num-seqs N (>= 2, def 256)      -> nginx.conf
#        --model trained (default): base + LoRA "shopsnap" from --adapter DIR (default $HW_ADAPTER or
#              $HW_HOME/results/train/adapter); base name Qwen3-VL-2B-Instruct is served too (baseline eval).
#        --model baseline: base model only.   --merged DIR: merged weights served as "shopsnap".
#        stops old replicas, starts the new ones (in parallel), waits for /health + /v1/models on every port,
#        then `nginx -t` + start (or reload) NGINX on :8080 and checks: no key -> 401, key -> 200.
#   cluster.sh stop                          stop NGINX and every vLLM (8001 + 8002, whole process groups)
#   cluster.sh stop-gpu1                     SIGKILL the whole :8002 replica at once (Failover), prints STOP_UTC=...
#   cluster.sh start-gpu1                    start :8002 again with the settings of the last `start c3`,
#                                            prints START_UTC=... when it is ready
#   cluster.sh status                        ports · pid · /health · models · nginx · nvidia-smi  (exit 0 OK, 1 problem, 3 down)
#   cluster.sh conftest [c1|c2|c3|all]       `nginx -t` of the committed conf files (temp key map if none exists)
#
# env: AI_API_KEY (or VLLM_API_KEY / API_KEY; start-gpu1 may also read it back from the key file) · HW_NGINX_KEYFILE
#      (default /etc/nginx/hw_api_key.conf; other path -> the conf is rendered with that include path)
#      HW_HOME (default ~/hw) · HW_ADAPTER · MAX_NUM_SEQS (256, c2/c3) · GPU_MEM_UTIL (0.90) · READY_TIMEOUT (900 s)
#      NGINX (nginx binary) · VLLM, HW_MODEL, MAX_MODEL_LEN, EXTRA_ARGS ... are passed on to serve_vllm.sh
#      HW_NGINX_LOGDIR (tests only: rewrite the fixed /root/hw/results/serving log path of the conf files)
# vLLM logs: $HW_HOME/logs/vllm_<port>.log (not under results/). NGINX logs: /root/hw/results/serving/ (fixed
# in the conf files, one continuous file for c1, c2, c3 and failover: never rotated or truncated by this script).
set -u

SERVE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)          # app/ai/serve
HW=${HW_HOME:-$HOME/hw}
LOGS=$HW/logs
NDIR=$LOGS/nginx
STATE=$LOGS/cluster.state
FIXED_LOGDIR=/root/hw/results/serving
NLOGDIR=${HW_NGINX_LOGDIR:-$FIXED_LOGDIR}
RESULTS_SERVING=$HW/results/serving
DEFAULT_ADAPTER=${HW_ADAPTER:-$HW/results/train/adapter}
DEFAULT_KEYFILE=/etc/nginx/hw_api_key.conf
KEYFILE=${HW_NGINX_KEYFILE:-$DEFAULT_KEYFILE}
ACTIVE_CONF=$NDIR/nginx_active.conf
NGINX_PID=$NDIR/nginx.pid
NGINX_BIN=${NGINX:-nginx}
SERVE_VLLM=$SERVE/serve_vllm.sh
LB_PORT=8080
GPU0_PORT=8001
GPU1_PORT=8002
ALL_PORTS="$GPU0_PORT $GPU1_PORT"
SERVED_BASE=${SERVED_BASE:-Qwen3-VL-2B-Instruct}
export READY_TIMEOUT=${READY_TIMEOUT:-900}

say()  { echo "[cluster] $*"; }
die()  { echo "[cluster] ERROR: $*" >&2; exit 1; }
utc_ms() { date -u +%Y-%m-%dT%H:%M:%S.%3NZ; }
http_code() { curl -s -o /dev/null -m 3 -w '%{http_code}' "$@" 2>/dev/null; }
have() { command -v "$1" >/dev/null 2>&1; }
gpu_of_port() { [ "$1" = "$GPU1_PORT" ] && echo 1 || echo 0; }
port_open() { (exec 3<>"/dev/tcp/127.0.0.1/$1") 2>/dev/null; }

conf_of() {   # conf_of c1|c2|c3 -> committed conf file of that layout
  case "$1" in
    c1) echo "$SERVE/nginx_c1.conf";;
    c2) echo "$SERVE/nginx_c2.conf";;
    c3) echo "$SERVE/nginx.conf";;
    *)  die "layout must be c1, c2 or c3 (got '$1')";;
  esac
}

# ---------------------------------------------------------------- API key
api_key_soft() {   # the key, or nothing (never printed)
  local k=${AI_API_KEY:-${VLLM_API_KEY:-${API_KEY:-}}}
  if [ -z "$k" ] && [ -r "$KEYFILE" ]; then   # start-gpu1 / status from a shell without the env: read it back
    k=$(sed -n 's/^ *"Bearer \(.*\)" *1; *$/\1/p' "$KEYFILE" | head -1 | sed 's/\\"/"/g; s/\\\\/\\/g')
  fi
  printf '%s' "$k"
}

api_key() {
  local k; k=$(api_key_soft)
  [ -n "$k" ] || die "AI_API_KEY is not set (export AI_API_KEY=... first)"
  printf '%s' "$k"
}

write_keyfile() {   # write_keyfile <path> <key>
  local path=$1 key=$2 esc dir tmp
  case "$key" in *$'\n'*|*$'\r'*) die "API key must be one line";; esac
  [ "${#key}" -ge 8 ] || die "API key is too short (>= 8 characters)"
  esc=$(printf '%s' "$key" | sed 's/\\/\\\\/g; s/"/\\"/g')
  dir=$(dirname "$path"); mkdir -p "$dir" || die "cannot create $dir"
  tmp=$(mktemp "$dir/.hw_api_key.XXXXXX") || die "cannot write in $dir"
  chmod 600 "$tmp"
  {
    echo "# generated by ai/serve/cluster.sh keyfile - holds the real API key: never commit, never print"
    echo "map \$http_authorization \$hw_key_ok {"
    echo "    default 0;"
    printf '    "Bearer %s" 1;\n' "$esc"
    echo "}"
  } > "$tmp"
  mv -f "$tmp" "$path"; chmod 600 "$path"
}

cmd_keyfile() {
  [ -n "${AI_API_KEY:-${VLLM_API_KEY:-${API_KEY:-}}}" ] || die "AI_API_KEY is not set"
  local key; key=$(api_key) || exit 1
  write_keyfile "$KEYFILE" "$key"
  say "key file written: $KEYFILE (chmod 600, $(wc -l < "$KEYFILE") lines; key not shown)"
}

# ---------------------------------------------------------------- NGINX
nginx_master() {   # pid of our running NGINX master, or nothing
  local p; p=$(cat "$NGINX_PID" 2>/dev/null)
  [ -n "$p" ] && kill -0 "$p" 2>/dev/null && echo "$p"
}

render_conf() {   # render_conf <committed conf> <out> [ports that run] : the conf NGINX actually runs
  # identical to the committed file except: pid file under ~/hw/logs/nginx, the include path of the key file
  # (only when HW_NGINX_KEYFILE is used), the log dir (only when HW_NGINX_LOGDIR is used) and upstream lines
  # of ports without a replica are commented out (c1/c2 conf files only list 8001 anyway).
  local src=$1 out=$2 running=${3:-$ALL_PORTS} p
  local sedargs=(-e "s#include[[:space:]]\\{1,\\}${DEFAULT_KEYFILE}[[:space:]]*;#include $KEYFILE;#" -e '/^[[:space:]]*pid[[:space:]]/d')
  [ "$NLOGDIR" != "$FIXED_LOGDIR" ] && sedargs+=(-e "s#$FIXED_LOGDIR/#$NLOGDIR/#g")
  for p in $ALL_PORTS; do
    case " $running " in *" $p "*) ;; *) sedargs+=(-e "s/^\\([[:space:]]*\\)\\(server[[:space:]]\\{1,\\}127\\.0\\.0\\.1:${p}[[:space:];]\\)/\\1# not started: \\2/");; esac
  done
  mkdir -p "$(dirname "$out")"
  { echo "pid $NGINX_PID;   # added by cluster.sh (rendered from $src)"; sed "${sedargs[@]}" "$src"; } > "$out.tmp" \
    && mv -f "$out.tmp" "$out"
  grep -q "include $KEYFILE;" "$out" || die "$src does not include $DEFAULT_KEYFILE"
  grep -q '^[[:space:]]*server[[:space:]]\{1,\}127\.0\.0\.1:' "$out" || die "$src: no upstream left for ports [$running]"
}

prepare_log_dirs() {   # the conf files write to /root/hw/results/serving (fixed path); create, never truncate
  mkdir -p "$RESULTS_SERVING" "$LOGS" "$NDIR" "$NLOGDIR" 2>/dev/null || true
}

nginx_test() {   # nginx_test <conf> : nginx -t, output kept in the logs
  "$NGINX_BIN" -t -c "$1" > "$NDIR/configtest.log" 2>&1 || { cat "$NDIR/configtest.log" >&2; return 1; }
}

lb_codes() {   # "no_key=<code> with_key=<code>" of GET /v1/models through NGINX
  local key no wk=000; key=$(api_key_soft)
  no=$(http_code "http://127.0.0.1:$LB_PORT/v1/models")
  [ -n "$key" ] && wk=$(http_code -H "Authorization: Bearer $key" "http://127.0.0.1:$LB_PORT/v1/models")
  echo "no_key=$no with_key=$wk"
}

start_nginx() {   # start_nginx <layout> <ports that run>
  local layout=$1 ports=$2 src; src=$(conf_of "$layout")
  have "$NGINX_BIN" || die "nginx not found (apt-get install -y nginx)"
  [ -f "$src" ] || die "missing $src"
  [ -s "$KEYFILE" ] || die "key file $KEYFILE missing: run 'cluster.sh keyfile' first"
  prepare_log_dirs
  render_conf "$src" "$ACTIVE_CONF" "$ports"
  nginx_test "$ACTIVE_CONF" || die "nginx -t failed for $src"
  local m; m=$(nginx_master)
  if [ -n "$m" ]; then
    "$NGINX_BIN" -c "$ACTIVE_CONF" -s reload || die "nginx reload failed"
    say "nginx reloaded (master pid $m) with $(basename "$src")"
    sleep 1
  else
    "$NGINX_BIN" -c "$ACTIVE_CONF" || die "nginx did not start (see $NLOGDIR/nginx_error.log)"
    say "nginx started with $(basename "$src")"
  fi
  # the committed (key-free) conf files are part of results/serving/
  cp -f "$SERVE/nginx.conf" "$SERVE/nginx_c1.conf" "$SERVE/nginx_c2.conf" "$RESULTS_SERVING/" 2>/dev/null || true
  local codes="" i
  for i in $(seq 1 40); do   # no key -> NGINX answers 401 itself; key -> vLLM answers 200
    codes=$(lb_codes); [ "$codes" = "no_key=401 with_key=200" ] && break; sleep 0.25
  done
  [ "$codes" = "no_key=401 with_key=200" ] || die "nginx :$LB_PORT check failed: $codes (want no_key=401 with_key=200)"
  say "nginx :$LB_PORT check: $codes"
}

stop_nginx() {
  local m; m=$(nginx_master)
  [ -n "$m" ] || return 0
  "$NGINX_BIN" -c "$ACTIVE_CONF" -s quit 2>/dev/null || kill -QUIT "$m" 2>/dev/null
  local i; for i in $(seq 1 20); do kill -0 "$m" 2>/dev/null || break; sleep 0.25; done
  kill -0 "$m" 2>/dev/null && kill -9 "$m" 2>/dev/null
  rm -f "$NGINX_PID"
  say "nginx stopped"
}

cmd_conftest() {   # nginx -t of the committed files with a temporary key map when there is none
  local which=${1:-all} l tmpk="" rc=0
  have "$NGINX_BIN" || die "nginx not found"
  if [ ! -s "$KEYFILE" ]; then
    tmpk=$(mktemp -d)/hw_api_key.conf
    write_keyfile "$tmpk" "conftest-dummy-key-not-real"
    KEYFILE=$tmpk
  fi
  prepare_log_dirs
  for l in c1 c2 c3; do
    [ "$which" = all ] || [ "$which" = "$l" ] || continue
    render_conf "$(conf_of "$l")" "$NDIR/conftest_$l.conf"
    if nginx_test "$NDIR/conftest_$l.conf"; then say "conftest $l ($(basename "$(conf_of "$l")")): ok"
    else say "conftest $l: FAILED"; rc=1; fi
    rm -f "$NDIR/conftest_$l.conf"
  done
  [ -n "$tmpk" ] && rm -rf "$(dirname "$tmpk")"
  return $rc
}

# ---------------------------------------------------------------- vLLM replicas
# Each replica is started by `setsid -w serve_vllm.sh start gpuN`, so the vLLM API server and its
# engine-core children (whose argv carries no --port) share one process group; the group id is saved in
# $LOGS/vllm_<port>.pgid and the whole group is killed at once on stop / stop-gpu1.
descendants() {   # descendants <pid...> : the pids and all their children, recursively
  local p c
  for p in "$@"; do
    echo "$p"
    for c in $(pgrep -P "$p" 2>/dev/null); do descendants "$c"; done
  done
}

port_pgid() {   # saved process group of the replica on <port>, only if it is safe to signal
  local g; g=$({ tr -dc 0-9 < "$LOGS/vllm_$1.pgid"; } 2>/dev/null)
  [ -n "$g" ] && [ "$g" -gt 1 ] || return 0
  [ "$g" = "$(ps -o pgid= -p $$ | tr -dc 0-9)" ] && return 0   # never our own group
  pgrep -g "$g" >/dev/null 2>&1 && echo "$g"
}

port_pids() {   # every process of the replica on <port>: pid file, argv match, process group, children
  local port=$1 p g roots=""
  p=$({ tr -dc 0-9 < "$LOGS/vllm_$port.pid"; } 2>/dev/null)
  [ -n "$p" ] && kill -0 "$p" 2>/dev/null && roots="$roots $p"
  roots="$roots $(pgrep -f -- "vllm.*--port $port( |\$)" 2>/dev/null | tr '\n' ' ')"
  g=$(port_pgid "$port"); [ -n "$g" ] && roots="$roots $(pgrep -g "$g" 2>/dev/null | tr '\n' ' ')"
  # shellcheck disable=SC2086
  [ -n "${roots// /}" ] && descendants $roots | grep -vx "$$" | sort -un
}

pids_of_ports() { local port; for port in "$@"; do port_pids "$port"; done | sort -un; }

signal_ports() {   # signal_ports <signal> <ports...> : signal every process (and group) of the ports, echo pids
  local sig=$1 port g pids; shift
  pids=$(pids_of_ports "$@")
  for port in "$@"; do g=$(port_pgid "$port"); [ -n "$g" ] && kill "-$sig" -- "-$g" 2>/dev/null; done
  # shellcheck disable=SC2086
  [ -n "$pids" ] && kill "-$sig" $pids 2>/dev/null
  echo $pids
}

wait_dead() {   # wait_dead <seconds> <pids...>
  local t=$1 i p left; shift
  for i in $(seq 1 $((t * 10))); do
    left=0; for p in "$@"; do kill -0 "$p" 2>/dev/null && left=$((left + 1)); done
    [ "$left" = 0 ] && return 0; sleep 0.1
  done
  return 1
}

forget_ports() { local port; for port in "$@"; do rm -f "$LOGS/vllm_$port.pid" "$LOGS/vllm_$port.pgid"; done; }

wait_gpu_free() {   # wait_gpu_free <gpu idx...> : until no vLLM process holds GPU memory (max 60 s)
  have nvidia-smi || return 0
  local i g used busy free_mb=${GPU_FREE_MB:-2048}
  for i in $(seq 1 120); do
    busy=""
    for g in "$@"; do
      used=$(nvidia-smi -i "$g" --query-gpu=memory.used --format=csv,noheader,nounits 2>/dev/null | tr -dc 0-9)
      [ -n "$used" ] && [ "$used" -gt "$free_mb" ] && busy="$busy gpu$g=${used}MiB"
    done
    [ -z "$busy" ] && return 0
    sleep 0.5
  done
  say "warning: GPU memory still in use after 60 s:$busy (another process on the GPU?)"
}

stop_replicas() {   # stop_replicas <ports...> : TERM the whole replica, KILL after 30 s, wait for the ports
  local pids port i; pids=$(signal_ports TERM "$@")
  if [ -n "$pids" ]; then
    # shellcheck disable=SC2086
    wait_dead 30 $pids || { signal_ports KILL "$@" >/dev/null; wait_dead 5 $pids; }
    say "stopped $(echo $pids | wc -w) vLLM process(es) on [$*]"
  fi
  for port in "$@"; do
    for i in $(seq 1 50); do port_open "$port" || break; sleep 0.2; done
    port_open "$port" && say "warning: port $port is still open (not ours?)"
  done
  forget_ports "$@"
}

mode_args() {   # mode_args <mode> <path> -> serve_vllm.sh mode flags
  case "$1" in
    baseline) echo "--baseline";;
    lora)     echo "--adapter $2";;
    merged)   echo "--merged $2";;
  esac
}

launch_gpu() {   # launch_gpu <0|1> <mode> <path> <max_num_seqs> <key> : start one replica, wait until ready
  local gpu=$1 mode=$2 path=$3 seqs=$4 key=$5 port rc p g
  port=$GPU0_PORT; [ "$gpu" = 1 ] && port=$GPU1_PORT
  [ -z "$(port_pids "$port")" ] || die "port $port is still used by an old vLLM"
  port_open "$port" && die "port $port is open but not by a vLLM of ours"
  mkdir -p "$LOGS"
  echo "===== $(utc_ms) cluster start gpu$gpu port=$port mode=$mode path=${path:--} max_num_seqs=$seqs" >> "$LOGS/vllm_$port.history"
  # shellcheck disable=SC2046
  ( export VLLM_API_KEY="$key"; unset AI_API_KEY API_KEY       # key by environment only, never on argv
    export MAX_NUM_SEQS="$seqs" SERVED_BASE
    exec setsid -w bash "$SERVE_VLLM" start "gpu$gpu" $(mode_args "$mode" "$path") ) < /dev/null
  rc=$?
  p=$({ tr -dc 0-9 < "$LOGS/vllm_$port.pid"; } 2>/dev/null)
  if [ -n "$p" ]; then
    g=$(ps -o pgid= -p "$p" 2>/dev/null | tr -dc 0-9)
    [ -n "$g" ] && [ "$g" != "$(ps -o pgid= -p $$ | tr -dc 0-9)" ] && echo "$g" > "$LOGS/vllm_$port.pgid"
  fi
  [ "$rc" = 0 ] || { tail -20 "$LOGS/vllm_$port.log" >&2 2>/dev/null; return 1; }
  return 0
}

launch_parallel() {   # launch_parallel <mode> <path> <seqs> <key> <gpu...> : start all, fail if one fails
  local mode=$1 path=$2 seqs=$3 key=$4 g bad=0 pid; shift 4
  local pids=()
  for g in "$@"; do launch_gpu "$g" "$mode" "$path" "$seqs" "$key" & pids+=($!); done
  for pid in "${pids[@]}"; do wait "$pid" || bad=$((bad + 1)); done
  return $bad
}

# ---------------------------------------------------------------- start / stop
cmd_start() {
  local layout=${1:-}; shift || true
  conf_of "$layout" >/dev/null
  local model=trained adapter=$DEFAULT_ADAPTER merged="" seqs_opt=""
  while [ $# -gt 0 ]; do
    case "$1" in
      --model)        model=${2:-}; shift 2;;
      --adapter)      adapter=${2:-}; model=trained; shift 2;;
      --merged)       merged=${2:-}; model=merged; shift 2;;
      --max-num-seqs) seqs_opt=${2:-}; shift 2;;
      *) die "unknown option $1";;
    esac
  done
  local mode mpath=""
  case "$model" in
    trained)  mode=lora; mpath=$adapter
              [ -f "$mpath/adapter_config.json" ] || die "LoRA adapter not found: $mpath/adapter_config.json (--adapter DIR or HW_ADAPTER)";;
    merged)   mode=merged; mpath=$merged
              [ -f "$mpath/config.json" ] || die "merged model not found: $mpath/config.json";;
    baseline) mode=baseline;;
    *) die "--model must be trained or baseline (got '$model')";;
  esac
  [ "$mode" = baseline ] || mpath=$(cd "$mpath" && pwd)

  local seqs gpus
  case "$layout" in
    c1) seqs=1; gpus="0"
        [ -z "$seqs_opt" ] || [ "$seqs_opt" = 1 ] || die "c1 is defined as --max-num-seqs 1";;
    c2) seqs=${seqs_opt:-${MAX_NUM_SEQS:-256}}; gpus="0";;
    c3) seqs=${seqs_opt:-${MAX_NUM_SEQS:-256}}; gpus="0 1";;
  esac
  case "$seqs" in ''|*[!0-9]*) die "--max-num-seqs must be a positive integer (got '$seqs')";; esac
  [ "$layout" = c1 ] || [ "$seqs" -ge 2 ] || die "$layout needs continuous batching: --max-num-seqs >= 2"
  if [ "$layout" = c3 ] && have nvidia-smi; then
    local ng; ng=$(nvidia-smi --query-gpu=index --format=csv,noheader 2>/dev/null | wc -l)
    [ "$ng" -ge 2 ] || die "c3 needs 2 GPUs (found $ng)"
  fi
  [ -f "$SERVE_VLLM" ] || die "missing $SERVE_VLLM"
  local key; key=$(api_key) || exit 1
  [ -s "$KEYFILE" ] || write_keyfile "$KEYFILE" "$key"
  mkdir -p "$LOGS" "$NDIR"

  local ports="" g
  for g in $gpus; do [ "$g" = 0 ] && ports="$ports $GPU0_PORT" || ports="$ports $GPU1_PORT"; done
  ports=${ports# }
  local t0; t0=$(date +%s)
  say "start $layout: mode=$mode ${mpath:+path=$mpath }max_num_seqs=$seqs gpu_mem_util=${GPU_MEM_UTIL:-0.90} ports=[$ports]"
  rm -f "$STATE"
  stop_replicas $ALL_PORTS
  # shellcheck disable=SC2086
  wait_gpu_free $gpus
  # shellcheck disable=SC2086
  if ! launch_parallel "$mode" "$mpath" "$seqs" "$key" $gpus; then
    stop_replicas $ALL_PORTS
    die "vLLM did not become ready (logs $LOGS/vllm_<port>.log)"
  fi
  printf 'LAYOUT=%s\nMODE=%s\nMPATH="%s"\nMAX_NUM_SEQS=%s\nGPU_MEM_UTIL=%s\nPORTS="%s"\nSTARTED_UTC=%s\n' \
    "$layout" "$mode" "$mpath" "$seqs" "${GPU_MEM_UTIL:-0.90}" "$ports" "$(utc_ms)" > "$STATE"
  start_nginx "$layout" "$ports"
  local names="$SERVED_BASE"; [ "$mode" = lora ] && names="shopsnap (LoRA) + $SERVED_BASE"; [ "$mode" = merged ] && names=shopsnap
  say "READY in $(( $(date +%s) - t0 ))s: $layout nginx :$LB_PORT ($(basename "$(conf_of "$layout")")) -> [$ports] model=$names"
}

cmd_stop() {
  stop_nginx
  stop_replicas $ALL_PORTS
  wait_gpu_free 0 1
  rm -f "$STATE"
  say "stopped"
}

cmd_stop_gpu1() {   # Failover: the whole :8002 replica dies at the same moment, NGINX is not told
  local pids; pids=$(pids_of_ports "$GPU1_PORT")
  [ -n "$pids" ] || die "no running vLLM on port $GPU1_PORT"
  local t; t=$(utc_ms)
  signal_ports KILL "$GPU1_PORT" >/dev/null
  # shellcheck disable=SC2086
  wait_dead 5 $pids || die "some :$GPU1_PORT processes are still alive"
  forget_ports "$GPU1_PORT"
  echo "STOP_UTC=$t"
  [ -f "$STATE" ] && echo "STOPPED_UTC=$t" >> "$STATE"
  say "stop-gpu1 at $t: $(echo $pids | wc -w) process(es) SIGKILLed on :$GPU1_PORT; :$GPU0_PORT and nginx untouched"
}

cmd_start_gpu1() {
  [ -f "$STATE" ] || die "no state: start the system with 'cluster.sh start c3' first"
  local LAYOUT MODE MPATH MAX_NUM_SEQS GPU_MEM_UTIL PORTS STARTED_UTC STOPPED_UTC="" RESTARTED_UTC=""
  . "$STATE"
  [ "$LAYOUT" = c3 ] || die "start-gpu1 only for c3 (running layout: $LAYOUT)"
  local key; key=$(api_key) || exit 1
  if [ -n "$(port_pids "$GPU1_PORT")" ]; then
    say ":$GPU1_PORT is already running"
  else
    GPU_MEM_UTIL=$GPU_MEM_UTIL launch_gpu 1 "$MODE" "$MPATH" "$MAX_NUM_SEQS" "$key" \
      || die "vLLM :$GPU1_PORT did not become ready (log $LOGS/vllm_$GPU1_PORT.log)"
  fi
  local t; t=$(utc_ms)
  echo "RESTARTED_UTC=$t" >> "$STATE"
  echo "START_UTC=$t"
  say "start-gpu1: :$GPU1_PORT ready at $t"
}

cmd_status() {
  local LAYOUT="" MODE="" MPATH="" MAX_NUM_SEQS="" GPU_MEM_UTIL="" PORTS="" STARTED_UTC="" STOPPED_UTC="" RESTARTED_UTC=""
  if [ -f "$STATE" ]; then
    . "$STATE"
    say "layout=$LAYOUT mode=$MODE${MPATH:+ path=$MPATH} max_num_seqs=$MAX_NUM_SEQS gpu_mem_util=$GPU_MEM_UTIL started=$STARTED_UTC${STOPPED_UTC:+ gpu1-stopped=$STOPPED_UTC}${RESTARTED_UTC:+ gpu1-restarted=$RESTARTED_UTC}"
  else
    say "layout: (not started by cluster.sh)"
  fi
  local key; key=$(api_key_soft)
  local bad=0 port pid code models n
  for port in $ALL_PORTS; do
    pid=$(port_pids "$port" | head -1); n=$(port_pids "$port" | wc -l)
    code=$(http_code "http://127.0.0.1:$port/health")
    case " $PORTS " in *" $port "*) [ "$code" = 200 ] || bad=$((bad + 1));; *) [ -z "$pid" ] && [ "$code" != 200 ] && continue;; esac
    models=-
    [ -n "$key" ] && models=$(curl -s -m 3 -H "Authorization: Bearer $key" "http://127.0.0.1:$port/v1/models" 2>/dev/null \
      | python3 -c 'import json,sys
try: print(",".join(m["id"] for m in json.load(sys.stdin)["data"]))
except Exception: print("-")')
    echo "  vllm gpu$(gpu_of_port "$port") 127.0.0.1:$port pid=${pid:--} procs=$n health=$code models=$models"
  done
  local m; m=$(nginx_master)
  local codes; codes=$(lb_codes)
  echo "  nginx :$LB_PORT pid=${m:--} $codes conf=$ACTIVE_CONF upstreams=$(grep -c '^ *server 127' "$ACTIVE_CONF" 2>/dev/null || echo 0)"
  [ -n "$LAYOUT" ] && case "$codes" in "no_key=401 with_key=200"|"no_key=401 with_key=000") ;; *) bad=$((bad + 1));; esac
  if have nvidia-smi; then
    nvidia-smi --query-gpu=index,memory.used,memory.total,utilization.gpu --format=csv,noheader | sed 's/^/  gpu /'
  else
    echo "  (nvidia-smi not found)"
  fi
  [ -z "$LAYOUT" ] && { say "status: DOWN"; return 3; }
  [ "$bad" = 0 ] && say "status: OK" || { say "status: $bad problem(s)"; return 1; }
}

case "${1:-}" in
  keyfile)    cmd_keyfile;;
  start)      shift; cmd_start "$@";;
  stop)       cmd_stop;;
  stop-gpu1)  cmd_stop_gpu1;;
  start-gpu1) cmd_start_gpu1;;
  status)     cmd_status;;
  conftest)   shift; cmd_conftest "$@";;
  *) sed -n '2,29p' "$0"; exit 2;;
esac
