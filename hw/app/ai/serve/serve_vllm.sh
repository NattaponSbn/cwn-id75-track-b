#!/usr/bin/env bash
# ShopSnap · track B · vLLM replica launcher (1 vLLM per GPU). Run ON the rented node.
#
#   serve_vllm.sh start <gpu0|gpu1|both|0|1> [--baseline | --adapter DIR | --merged DIR] [--model PATH_OR_HF_ID]
#        gpu0 -> CUDA_VISIBLE_DEVICES=0, port 8001      gpu1 -> CUDA_VISIBLE_DEVICES=1, port 8002
#        default mode = LoRA when $HW_ADAPTER (or --adapter) is set, otherwise baseline.
#        --baseline      base model only, no adapter; served model name = $SERVED_BASE
#        --adapter DIR   --enable-lora --lora-modules shopsnap=DIR ; clients send "model": "shopsnap"
#        --merged DIR    merged weights as the model itself (no LoRA); served name = shopsnap
#        waits for GET /health = 200 and a GET /v1/models (with key) before returning.
#   serve_vllm.sh stop [gpu0|gpu1|both]     SIGTERM then SIGKILL; waits until the port is free   (default both)
#   serve_vllm.sh kill gpu1                 SIGKILL at once (failover test), prints UTC ms time
#   serve_vllm.sh status                    port · pid · /health · served models
#   serve_vllm.sh cmd <gpu0|gpu1> [mode...] print the vllm command that `start` would run (key masked), no GPU needed
#
# env (all optional except the key):
#   VLLM_API_KEY | AI_API_KEY | API_KEY   API key; passed to vLLM through the VLLM_API_KEY env var (not on argv,
#                                          so it is not visible in `ps`). Required for start. Never printed.
#   HW_MODEL         base model (default Qwen/Qwen3-VL-2B-Instruct)
#   HW_ADAPTER       default LoRA adapter dir (used when no mode flag is given)
#   SERVED_BASE      served name of the base model (default Qwen3-VL-2B-Instruct)
#   MAX_MODEL_LEN (4096) · GPU_MEM_UTIL (0.90) · MAX_NUM_SEQS (256) · MAX_LORA_RANK (64) · MAX_LORAS (1)
#   LIMIT_MM ({"image":1,"video":0}) · DTYPE (bfloat16) · EXTRA_ARGS (extra vllm flags, word-split)
#   VLLM (command, default "vllm") · HW_HOME (default ~/hw) · READY_TIMEOUT (900 s) · HOST (127.0.0.1)
# logprobs: supported by default in the OpenAI server (request: logprobs=true, top_logprobs=1); no flag needed.
# Server logs: $HW_HOME/logs/vllm_<port>.log (not under results/).
set -u

HW=${HW_HOME:-$HOME/hw}
LOGS=$HW/logs
VLLM_BIN=${VLLM:-vllm}
HOST=${HOST:-127.0.0.1}
BASE_MODEL=${HW_MODEL:-Qwen/Qwen3-VL-2B-Instruct}
SERVED_BASE=${SERVED_BASE:-Qwen3-VL-2B-Instruct}
MAX_MODEL_LEN=${MAX_MODEL_LEN:-4096}
GPU_MEM_UTIL=${GPU_MEM_UTIL:-0.90}
MAX_NUM_SEQS=${MAX_NUM_SEQS:-256}
MAX_LORA_RANK=${MAX_LORA_RANK:-64}
MAX_LORAS=${MAX_LORAS:-1}
LIMIT_MM=${LIMIT_MM:-'{"image":1,"video":0}'}
DTYPE=${DTYPE:-bfloat16}
READY_TIMEOUT=${READY_TIMEOUT:-900}

say() { echo "[serve_vllm] $*"; }
die() { echo "[serve_vllm] ERROR: $*" >&2; exit 1; }
utc_ms() { date -u +%Y-%m-%dT%H:%M:%S.%3NZ; }
http_code() { curl -s -o /dev/null -m 3 -w '%{http_code}' "$@" 2>/dev/null; }

port_of() { case "$1" in gpu0|0) echo 8001;; gpu1|1) echo 8002;; *) die "gpu must be gpu0, gpu1 or both (got '$1')";; esac; }
idx_of()  { case "$1" in gpu0|0) echo 0;; gpu1|1) echo 1;; *) die "bad gpu '$1'";; esac; }
gpus_of() { case "$1" in both|"") echo "gpu0 gpu1";; *) echo "$1";; esac; }
api_key() { local k=${VLLM_API_KEY:-${AI_API_KEY:-${API_KEY:-}}}; [ -n "$k" ] || die "set VLLM_API_KEY (or AI_API_KEY) first"; printf '%s' "$k"; }
pid_of()  { pgrep -f -- "vllm.*--port $1( |\$)" | head -1; }

# build_args <mode> <path> -> fills global ARGS (array) with the vllm argv after the binary
build_args() {
  local mode=$1 path=$2 port=$3
  ARGS=(serve)
  case "$mode" in
    baseline) ARGS+=("$BASE_MODEL" --served-model-name "$SERVED_BASE");;
    lora)     [ -n "$path" ] || die "adapter dir missing (--adapter DIR or HW_ADAPTER)"
              ARGS+=("$BASE_MODEL" --served-model-name "$SERVED_BASE"
                     --enable-lora --lora-modules "shopsnap=$path"
                     --max-lora-rank "$MAX_LORA_RANK" --max-loras "$MAX_LORAS");;
    merged)   [ -n "$path" ] || die "merged model dir missing"
              ARGS+=("$path" --served-model-name shopsnap);;
  esac
  ARGS+=(--host "$HOST" --port "$port" --dtype "$DTYPE"
         --max-model-len "$MAX_MODEL_LEN" --gpu-memory-utilization "$GPU_MEM_UTIL"
         --max-num-seqs "$MAX_NUM_SEQS" --limit-mm-per-prompt "$LIMIT_MM")
  # shellcheck disable=SC2206
  [ -n "${EXTRA_ARGS:-}" ] && ARGS+=($EXTRA_ARGS)
  return 0
}

parse_mode() {  # parse_mode args... -> MODE PATH (and BASE_MODEL override)
  MODE=""; MPATH=""
  while [ $# -gt 0 ]; do
    case "$1" in
      --baseline) MODE=baseline;;
      --adapter)  MODE=lora;   MPATH=${2:-}; shift;;
      --merged)   MODE=merged; MPATH=${2:-}; shift;;
      --model)    BASE_MODEL=${2:-}; shift;;
      *) die "unknown option '$1'";;
    esac; shift
  done
  if [ -z "$MODE" ]; then
    if [ -n "${HW_ADAPTER:-}" ]; then MODE=lora; MPATH=$HW_ADAPTER; else MODE=baseline; fi
  fi
}

start_one() {  # start_one gpu
  local g=$1 port idx pid log
  port=$(port_of "$g"); idx=$(idx_of "$g"); log=$LOGS/vllm_$port.log
  [ -z "$(pid_of "$port")" ] || die "port $port already served (pid $(pid_of "$port")); stop first"
  mkdir -p "$LOGS" || die "cannot create $LOGS"
  build_args "$MODE" "$MPATH" "$port"
  say "gpu$idx :$port mode=$MODE log=$log"
  CUDA_VISIBLE_DEVICES=$idx VLLM_API_KEY=$KEY nohup "$VLLM_BIN" "${ARGS[@]}" >"$log" 2>&1 &
  echo $! >"$LOGS/vllm_$port.pid"
}

wait_ready() {  # wait_ready gpu
  local port t0 pid; port=$(port_of "$1"); t0=$SECONDS; pid=$(cat "$LOGS/vllm_$port.pid" 2>/dev/null)
  while [ $((SECONDS - t0)) -lt "$READY_TIMEOUT" ]; do
    if [ -n "$pid" ] && ! kill -0 "$pid" 2>/dev/null; then die "vllm :$port exited early; see $LOGS/vllm_$port.log"; fi
    if [ "$(http_code "http://$HOST:$port/health")" = 200 ] &&
       [ "$(http_code -H "Authorization: Bearer $KEY" "http://$HOST:$port/v1/models")" = 200 ]; then
      say ":$port ready after $((SECONDS - t0))s"; return 0
    fi
    sleep 3
  done
  die ":$port not ready after ${READY_TIMEOUT}s; see $LOGS/vllm_$port.log"
}

stop_one() {
  local port pid i; port=$(port_of "$1"); pid=$(pid_of "$port")
  [ -n "$pid" ] || { say ":$port not running"; return 0; }
  pkill -TERM -f -- "vllm.*--port $port( |\$)"
  for i in $(seq 1 60); do [ -z "$(pid_of "$port")" ] && break; sleep 1; done
  [ -z "$(pid_of "$port")" ] || pkill -KILL -f -- "vllm.*--port $port( |\$)"
  # engine-core children carry no --port in argv; wait for the port to close
  for i in $(seq 1 30); do [ -z "$(pid_of "$port")" ] && ! (exec 3<>/dev/tcp/127.0.0.1/"$port") 2>/dev/null && break; sleep 1; done
  say ":$port stopped"
}

cmd=${1:-}; [ $# -gt 0 ] && shift
case "$cmd" in
  start)
    target=${1:-}; [ -n "$target" ] || die "usage: start <gpu0|gpu1|both> [mode]"; shift
    parse_mode "$@"; KEY=$(api_key) || exit 1
    gl=$(gpus_of "$target")
    for g in $gl; do start_one "$g"; done
    for g in $gl; do wait_ready "$g"; done
    say "up: mode=$MODE model_name=$([ "$MODE" = baseline ] && echo "$SERVED_BASE" || { [ "$MODE" = lora ] && echo "shopsnap (LoRA; base $SERVED_BASE also available)" || echo shopsnap; })";;
  stop)
    for g in $(gpus_of "${1:-both}"); do stop_one "$g"; done;;
  kill)
    [ "${1:-}" = gpu1 ] || [ "${1:-}" = gpu0 ] || die "usage: kill gpu0|gpu1"
    port=$(port_of "$1"); t=$(utc_ms)
    pkill -KILL -f -- "vllm.*--port $port( |\$)"; pkill -KILL -P "$(cat "$LOGS/vllm_$port.pid" 2>/dev/null || echo 0)" 2>/dev/null
    echo "KILL_UTC=$t  $1 :$port";;
  status)
    for g in gpu0 gpu1; do
      port=$(port_of "$g"); pid=$(pid_of "$port")
      echo "$g :$port pid=${pid:--} health=$(http_code "http://$HOST:$port/health")"
    done;;
  cmd)
    g=${1:-}; [ -n "$g" ] || die "usage: cmd <gpu0|gpu1> [mode]"; shift
    parse_mode "$@"; port=$(port_of "$g"); build_args "$MODE" "$MPATH" "$port"
    echo "CUDA_VISIBLE_DEVICES=$(idx_of "$g") VLLM_API_KEY=*** $VLLM_BIN ${ARGS[*]}";;
  *) sed -n '2,12p' "${BASH_SOURCE[0]}"; exit 2;;
esac
