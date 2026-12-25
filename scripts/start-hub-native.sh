#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# HyperSpace Hub — Native Dockerless Launcher (macOS / Linux)
# Avvia Registry (:8086), Control Plane (:8085), Infra-UI (:8099) e
# Onboarding + Node Copilot (:8088) direttamente nel .venv locale (zero Docker).
#
# Uso:
#   ./scripts/start-hub-native.sh start
#   ./scripts/start-hub-native.sh status
#   ./scripts/start-hub-native.sh stop
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PY="$ROOT/.venv/bin/python"
RUN_DIR="$ROOT/data/runtime/native_hub"
DATA_DIR="$RUN_DIR/data"
LOG_DIR="$ROOT/data/reports/native_hub"
BIND_HOST="${HYPERSPACE_HUB_BIND:-127.0.0.1}"

mkdir -p "$RUN_DIR" "$DATA_DIR" "$DATA_DIR/typography-images" "$DATA_DIR/forge" "$DATA_DIR/websites" "$DATA_DIR/instagram-media" "$LOG_DIR"

if [[ ! -x "$PY" ]]; then
  PY="$(command -v python3 || command -v python)"
fi

start_svc() {
  local name="$1"
  local cwd="$2"
  local port="$3"
  shift 3
  local pidfile="$RUN_DIR/${name}.pid"
  local logfile="$LOG_DIR/${name}.log"

  if [[ -f "$pidfile" ]] && kill -0 "$(cat "$pidfile")" 2>/dev/null; then
    echo "[SKIP] $name già attivo (PID $(cat "$pidfile"), :$port)"
    return 0
  fi

  (
    cd "$cwd"
    export PYTHONPATH="$ROOT:$ROOT/shared:${PYTHONPATH:-}"
    export ENV_FILE_PATH="$ROOT/.env"
    export ENV_EXAMPLE_PATH="$ROOT/.env.example"
    export REGISTRY_URL="http://127.0.0.1:8086"
    export CONTROL_PLANE_URL="http://127.0.0.1:8085"
    export CP_URL="http://127.0.0.1:8085"
    export HYPERSPACE_DATA_DIR="$DATA_DIR"
    export MISSION_DATA_DIR="$DATA_DIR"
    export NIGHTLY_DEV_DATA_DIR="$DATA_DIR"
    export TYPOGRAPHY_IMAGES_DIR="$DATA_DIR/typography-images"
    export FORGE_DIR="$DATA_DIR/forge"
    export WEBSITE_PROJECT_DIR="$DATA_DIR/websites"
    export IMAGE_QUEUE_FILE="$DATA_DIR/image-jobs.json"
    export INSTAGRAM_MEDIA_DIR="$DATA_DIR/instagram-media"
    export INSTAGRAM_VIP_FILE="$DATA_DIR/instagram-vips.json"
    export INSTAGRAM_MEMORY_FILE="$DATA_DIR/instagram-memory.json"
    export INSTAGRAM_REPLY_OUTBOX_FILE="$DATA_DIR/instagram-replies.json"
    export ANNA_REVIEW_STATE_FILE="$DATA_DIR/anna-selection.json"
    export ANNA_SECOND_PASS_STATE_FILE="$DATA_DIR/anna-second-pass.json"
    export WEBUI_SHARE_DIR="$ROOT/data"
    export WEBUI_ANNA_IMAGES_DIR="$DATA_DIR/anna-images"
    nohup "$@" >>"$logfile" 2>&1 &
    echo $! >"$pidfile"
  )
  echo "[START] $name -> http://${BIND_HOST}:${port} (PID $(cat "$pidfile"), log: $logfile)"
}

stop_svc() {
  local name="$1"
  local pidfile="$RUN_DIR/${name}.pid"
  if [[ -f "$pidfile" ]]; then
    local pid
    pid="$(cat "$pidfile")"
    if kill -0 "$pid" 2>/dev/null; then
      kill "$pid" 2>/dev/null || true
      echo "[STOP] $name (PID $pid)"
    fi
    rm -f "$pidfile"
  else
    echo "[SKIP] $name non attivo"
  fi
}

status_svc() {
  local name="$1"
  local port="$2"
  local pidfile="$RUN_DIR/${name}.pid"
  local state="STOPPED"
  if [[ -f "$pidfile" ]] && kill -0 "$(cat "$pidfile")" 2>/dev/null; then
    state="RUNNING (PID $(cat "$pidfile"))"
  fi
  printf "  %-16s :%-5s %s\n" "$name" "$port" "$state"
}

cmd="${1:-start}"
case "$cmd" in
  start)
    echo "=== HyperSpace Native Hub (Dockerless) — START ==="
    start_svc "registry" "$ROOT/registry" 8086 "$PY" registry.py
    start_svc "control-plane" "$ROOT/control-plane" 8085 "$PY" main.py
    start_svc "infra-ui" "$ROOT/infra-ui" 8099 "$PY" -m uvicorn server:app --host "$BIND_HOST" --port 8099 --workers 1
    start_svc "onboarding" "$ROOT/onboarding" 8088 "$PY" -m uvicorn server:app --host "$BIND_HOST" --port 8088 --workers 1
    start_svc "federation-gateway" "$ROOT/federation-gateway" 8095 "$PY" main.py
    echo ""
    echo "Dashboard & Copilot:"
    echo "  Onboarding + Copilot : http://${BIND_HOST}:8088"
    echo "  Infra-UI             : http://${BIND_HOST}:8099"
    echo "  Control Plane        : http://${BIND_HOST}:8085"
    echo "  Registry             : http://${BIND_HOST}:8086"
    echo "  Federation Gateway   : http://${BIND_HOST}:8095"
    ;;
  stop)
    echo "=== HyperSpace Native Hub (Dockerless) — STOP ==="
    stop_svc "federation-gateway"
    stop_svc "onboarding"
    stop_svc "infra-ui"
    stop_svc "control-plane"
    stop_svc "registry"
    ;;
  status)
    echo "=== HyperSpace Native Hub (Dockerless) — STATUS ==="
    status_svc "registry" 8086
    status_svc "control-plane" 8085
    status_svc "infra-ui" 8099
    status_svc "onboarding" 8088
    status_svc "federation-gateway" 8095
    ;;
  *)
    echo "Uso: $0 {start|stop|status}"
    exit 1
    ;;
esac
