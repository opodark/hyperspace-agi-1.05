#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""weakness_mining_bfcl.py — Weakness Mining automatico sulle tracce BFCL v4 HyperSpace.

Ispirato a Self-Harness (arXiv:2606.09498) e Agentic Harness Engineering (arXiv:2604.25850):
analizza i fallimenti residui dello SmartFleetToolRouter incrociandoli con i 3 nodi
(HP OMEN, Mac M5 Ornith-9B, ASUS Qwen4-35B) e produce cluster di errori + proposte
mirate falsificabili (sola lettura, zero side-effect).

Uso:
    .venv/bin/python scripts/diagnostics/weakness_mining_bfcl.py
"""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict

ROOT = Path(__file__).resolve().parents[2]
RUNS_DIR = ROOT / "benchmarks" / "public" / "runs" / "2026-12-31"


def _load_node(core_dir: str, live_dir: str) -> Dict[str, Dict[str, Any]]:
    out: Dict[str, Dict[str, Any]] = {}
    for d in (core_dir, live_dir):
        p = RUNS_DIR / d / "results.jsonl"
        with p.open(encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    rec = json.loads(line)
                    out[rec["id"]] = rec
    return out


def _err_bucket(err: Any) -> str:
    s = str(err or "").lower()
    if not s or s == "none":
        return "none"
    if "wrong number of functions" in s:
        return "wrong_num_functions"
    if "could not find a matching function" in s:
        return "wrong_function_or_args_match"
    if "expected_tool_call_got_none" in s:
        return "missed_tool_call (abstained)"
    if "expected_no_tool_call_got_" in s:
        return "false_positive_tool_call (irrelevance)"
    if "invalid_json_args" in s or "http_500" in s or "timed out" in s:
        return "infra_or_json_truncation"
    if "invalid value for parameter" in s:
        return "invalid_param_value"
    if "nested type checking" in s or "invalid type" in s:
        return "param_type_mismatch"
    return s[:48]


def main() -> int:
    router_file = RUNS_DIR / "SMART_FLEET_ROUTER_BFCL_212.json"
    router_data = json.loads(router_file.read_text(encoding="utf-8"))
    records = router_data["records"]

    omen = _load_node("bfcl_v4_100_omen_gemma4_26b", "bfcl_v4_live_omen_gemma4_26b")
    orn9 = _load_node("bfcl_v4_100_mac_ornith15_9b", "bfcl_v4_live_mac_ornith15_9b")
    asus = _load_node("bfcl_v4_100_asus_qwen4_35b", "bfcl_v4_live_asus_qwen4_35b")

    fails = [r for r in records if not r["valid"]]
    recoverable = [r for r in fails if r["omen_valid"] or r["orn9_valid"] or r["asus_valid"]]
    hard_all3 = [r for r in fails if not (r["omen_valid"] or r["orn9_valid"] or r["asus_valid"])]

    print(f"=== BFCL v4 Weakness Mining ({len(records)} items) ===")
    print(f"Router valid: {len(records) - len(fails)}/{len(records)} ({100*(len(records)-len(fails))/len(records):.2f}%)")
    print(f"Total fails : {len(fails)} -> Recoverable (Oracle>=1): {len(recoverable)} | Hard (all 3 fail): {len(hard_all3)}\n")

    print("--- 1. Recoverable Failures (Routing/Harness Gap) ---")
    by_strat = Counter(r["strategy"] for r in recoverable)
    print("By router strategy:", dict(by_strat))
    for r in recoverable:
        iid = r["id"]
        winners = [n for n, m in (("omen", omen), ("orn9", orn9), ("asus", asus)) if m[iid]["valid"]]
        chosen_map = {"omen": omen, "mac_ornith9b": orn9, "asus_judge": asus}[r["chosen_node"]]
        err = _err_bucket(chosen_map[iid].get("error"))
        print(
            f"  {iid:30s} | strat={r['strategy']:16s} | chosen={r['chosen_node']:12s} "
            f"| winners={','.join(winners):12s} | err={err}"
        )

    print("\n--- 2. Hard Failures (All 3 Nodes Fail) ---")
    err_clusters = defaultdict(list)
    for r in hard_all3:
        iid = r["id"]
        eb = _err_bucket(omen[iid].get("error"))
        err_clusters[eb].append((iid, r["category"], _err_bucket(orn9[iid].get("error")), _err_bucket(asus[iid].get("error"))))
    for eb, items in sorted(err_clusters.items(), key=lambda kv: len(kv[1]), reverse=True):
        print(f"  [{len(items):2d}x] {eb}")
        for iid, cat, e_o9, e_as in items:
            print(f"       - {iid:30s} ({cat}) | orn9={e_o9} | asus={e_as}")

    # Save structured summary for Harness Evolution loop
    out = {
        "total_items": len(records),
        "router_valid": len(records) - len(fails),
        "recoverable_count": len(recoverable),
        "hard_all3_count": len(hard_all3),
        "recoverable_by_strategy": dict(by_strat),
        "hard_error_clusters": {k: [x[0] for x in v] for k, v in err_clusters.items()},
    }
    out_path = RUNS_DIR / "WEAKNESS_MINING_BFCL_212.json"
    out_path.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"\nSaved: {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
