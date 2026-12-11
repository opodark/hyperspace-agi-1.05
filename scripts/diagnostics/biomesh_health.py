#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Read-only diagnostic check for HyperSpace Biomimetic Nervous System (Branch A + Branch B).

Scope:
- Read-only inspection of `/mesh/biomimetics` on the Control Plane (default `http://127.0.0.1:8085`).
- Falls back to an offline substrate self-test of `shared/bio_runtime.py` with `--self-test`.
- Prints no tokens, credentials, or environment variables.

Usage:
  python scripts/diagnostics/biomesh_health.py
  python scripts/diagnostics/biomesh_health.py --base http://127.0.0.1:8085 --json
  python scripts/diagnostics/biomesh_health.py --self-test
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
import urllib.error
import urllib.request
from typing import Any, Dict

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def fetch_live_biomimetics(base_url: str, timeout_s: float) -> Dict[str, Any]:
    url = f"{base_url.rstrip('/')}/mesh/biomimetics"
    req = urllib.request.Request(url, method="GET", headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout_s) as resp:
        return json.loads(resp.read().decode("utf-8"))


def run_offline_self_test() -> Dict[str, Any]:
    from shared.bio_runtime import BioRuntime
    bio = BioRuntime()
    bio.metabolism.update_host_vitals([
        {"node_id": "asus-v16", "status": "active", "vram_gb": 8.0, "system_ram_gb": 48.0, "active_requests": 0, "capacity": 2},
        {"node_id": "hp-omen", "status": "active", "vram_gb": 8.0, "system_ram_gb": 32.0, "active_requests": 0, "capacity": 2},
    ])
    bio.vascular.record_outcome("asus-v16", ok=True, latency_s=1.8)
    bio.vascular.record_outcome("hp-omen", ok=True, latency_s=2.4)
    bio.epigenetics.record_verdict(
        "self-test", "t1", role="coder", model="qwen4-35b", verdict="pass", reason="verified"
    )
    return {"ok": True, "mode": "offline_self_test", **bio.snapshot()}


def main() -> int:
    parser = argparse.ArgumentParser(description="Read-only health check for HyperSpace Biomimetic Runtime.")
    parser.add_argument(
        "--base",
        default=os.getenv("HYPERSPACE_CP_URL", "http://127.0.0.1:8085"),
        help="Control Plane base URL (default: HYPERSPACE_CP_URL or http://127.0.0.1:8085)",
    )
    parser.add_argument("--timeout", type=float, default=5.0, help="HTTP timeout in seconds")
    parser.add_argument("--json", action="store_true", help="Print structured JSON summary")
    parser.add_argument("--self-test", action="store_true", help="Run offline substrate self-test without network")
    args = parser.parse_args()

    if args.self_test:
        payload = run_offline_self_test()
    else:
        try:
            payload = {"mode": "live", **fetch_live_biomimetics(args.base, args.timeout)}
        except (urllib.error.URLError, TimeoutError, ValueError) as exc:
            err_payload = {"ok": False, "mode": "live", "base": args.base, "error": str(exc)[:200]}
            if args.json:
                print(json.dumps(err_payload, indent=2, ensure_ascii=False))
            else:
                print(f"[BIOMESH] Control Plane unreachable at {args.base}: {err_payload['error']}")
                print("          Tip: pass --self-test to verify the local BioRuntime substrate offline.")
            return 1

    if args.json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0

    vasc = payload.get("vascular", {})
    meta = payload.get("metabolism", {})
    epi = payload.get("epigenetics", {})
    quorum = meta.get("quorum", {})
    print(f"[BIOMESH] mode={payload.get('mode')} enabled={payload.get('enabled')}")
    print(
        f"  Branch A (Vascular): effective_bw={vasc.get('effective_bandwidth')} "
        f"tracked_nodes={len(vasc.get('nodes', {}))} "
        f"stats={vasc.get('stats', {})}"
    )
    for nid, ninfo in sorted((vasc.get("nodes") or {}).items()):
        print(
            f"    - {nid}: breaker={ninfo.get('breaker_state')} "
            f"cond={ninfo.get('conductivity')} pid={ninfo.get('pid_scale')} "
            f"lat_ms={ninfo.get('latency_ms')}"
        )
    print(
        f"  Branch B (Metabolism): quorum={quorum.get('density')}/{quorum.get('threshold')} "
        f"(reached={quorum.get('reached')}) active_leases={meta.get('active_leases_count')} "
        f"entropy={meta.get('entropy')} stats={meta.get('stats', {})}"
    )
    print(
        f"  Branch C (Epigenetics): tracked={epi.get('tracked_salience_nodes')} "
        f"hubs={epi.get('hub_nodes_count')} silenced={len(epi.get('silenced_nodes', []))} "
        f"consensus={epi.get('consensus_converged')} stats={epi.get('stats', {})}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
