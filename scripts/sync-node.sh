#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# scripts/sync-node.sh
# Riallinea/ricostruisce Control Plane e Node sul nodo Mac/Linux e verifica /health.
#
# Uso:
#   ./scripts/sync-node.sh                # usa .env.mac se presente, altrimenti .env
#   ./scripts/sync-node.sh --pull         # fa anche git pull --ff-only prima del build
#   ./scripts/sync-node.sh --no-build     # riavvia senza rebuild

set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

DO_PULL=0
NO_BUILD=0
for arg in "$@"; do
  case "$arg" in
    --pull) DO_PULL=1 ;;
    --no-build) NO_BUILD=1 ;;
  esac
done

if [ "$DO_PULL" -eq 1 ]; then
  git pull --ff-only
fi

ENV_ARGS=()
if [ -f ".env.mac" ] && [ "$(uname -s)" = "Darwin" ]; then
  ENV_ARGS=(--env-file .env.mac)
fi

if [ "$NO_BUILD" -eq 1 ]; then
  docker compose "${ENV_ARGS[@]}" up -d control-plane node-1
else
  docker compose "${ENV_ARGS[@]}" up -d --build control-plane node-1
fi

sleep 3
curl -sS -m 5 http://127.0.0.1:8085/health && echo ""
