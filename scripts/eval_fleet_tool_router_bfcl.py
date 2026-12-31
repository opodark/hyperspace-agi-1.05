#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Valutazione Zero-Oracle di `shared/fleet_tool_router.py` sui 212 item ufficiali BFCL v4.

Usa gli output reali già raccolti da HP OMEN (gemma-4-26B-A4B), Mac M5 (Ornith-1.5-9B)
e ASUS (qwen4-35b-a3b) come Stage 1, ed esegue LIVE l'Active Judge su ASUS (:8889)
esclusivamente sui disaccordi (~10-12% degli item).
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from bfcl_eval.constants.enums import ModelStyle
from bfcl_eval.constants.type_mappings import GORILLA_TO_OPENAPI
from bfcl_eval.model_handler.utils import convert_to_tool
from bfcl_eval.utils import load_dataset_entry

from shared.fleet_tool_router import (
    CandidateResponse,
    FleetNode,
    SmartFleetToolRouter,
    call_openai_node,
)

CATEGORIES = [
    "simple_python",
    "multiple",
    "parallel",
    "parallel_multiple",
    "irrelevance",
    "live_simple",
    "live_multiple",
    "live_parallel",
    "live_parallel_multiple",
    "live_irrelevance",
    "live_relevance",
]


def _load_run(base: Path, core_dir: str, live_dir: str) -> Dict[str, Dict[str, Any]]:
    out: Dict[str, Dict[str, Any]] = {}
    for d in (core_dir, live_dir):
        with (base / d / "results.jsonl").open(encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    rec = json.loads(line)
                    out[rec["id"]] = rec
    return out


def _to_candidate(node_name: str, rec: Dict[str, Any]) -> CandidateResponse:
    return CandidateResponse(
        node_name=node_name,
        tool_calls=rec.get("tool_calls") or [],
        error=rec.get("error"),
        elapsed_ms=float(rec.get("elapsed_ms") or 0.0),
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Eval SmartFleetToolRouter on BFCL v4 (212 items)")
    parser.add_argument("--runs-dir", default="benchmarks/public/runs/2026-12-31")
    parser.add_argument("--judge-url", default="http://100.64.31.18:8889/v1/chat/completions")
    parser.add_argument("--judge-model", default="qwen4-35b-a3b-ud-q4_k_xl")
    parser.add_argument("--compare-exact-args", action="store_true")
    parser.add_argument("--no-live-judge", action="store_true", help="Offline majority-only mode")
    parser.add_argument("--out-prefix", default="benchmarks/public/runs/2026-12-31/SMART_FLEET_ROUTER_BFCL_212")
    args = parser.parse_args()

    base = ROOT / args.runs_dir
    omen = _load_run(base, "bfcl_v4_100_omen_gemma4_26b", "bfcl_v4_live_omen_gemma4_26b")
    orn9 = _load_run(base, "bfcl_v4_100_mac_ornith15_9b", "bfcl_v4_live_mac_ornith15_9b")
    asus = _load_run(base, "bfcl_v4_100_asus_qwen4_35b", "bfcl_v4_live_asus_qwen4_35b")

    # Load prompts + OpenAI tool schemas for all 212 items
    dataset: Dict[str, Dict[str, Any]] = {}
    for cat in CATEGORIES:
        for entry in load_dataset_entry(cat, include_prereq=False)[:20]:
            msgs = entry["question"][0]
            tools = convert_to_tool(entry["function"], GORILLA_TO_OPENAPI, ModelStyle.OPENAI_COMPLETIONS)
            dataset[entry["id"]] = {"category": cat, "messages": msgs, "tools": tools}

    node_primary = FleetNode("omen", "http://100.104.238.125:8889/v1/chat/completions", "unsloth/gemma-4-26B-A4B-it-GGUF")
    node_secondary = FleetNode("mac_ornith9b", "http://127.0.0.1:11434/v1/chat/completions", "hf.co/ornith-ai/Ornith-1.5-9B-GGUF:Q4_K_M")
    node_judge = FleetNode("asus_judge", args.judge_url, args.judge_model, timeout_s=120.0)

    ids = sorted(omen.keys())
    records: List[Dict[str, Any]] = []
    strategy_counts: Dict[str, int] = {}
    by_cat: Dict[str, List[int]] = {}
    total_valid = 0
    total_calls = 0
    live_judge_calls = 0
    live_judge_correct = 0
    t_start = time.perf_counter()

    for idx, item_id in enumerate(ids, start=1):
        entry = dataset[item_id]
        cat = entry["category"]
        by_cat.setdefault(cat, [0, 0])
        by_cat[cat][1] += 1

        cached_map = {
            "omen": _to_candidate("omen", omen[item_id]),
            "mac_ornith9b": _to_candidate("mac_ornith9b", orn9[item_id]),
            "asus_judge": _to_candidate("asus_judge", asus[item_id]),
        }

        def hybrid_invoker(node: FleetNode, messages, tools, **kwargs) -> CandidateResponse:
            # Stage 1 & voter fallback use the recorded real fleet outputs;
            # Active Judge (tools is None) calls ASUS LIVE!
            if tools is None:
                return call_openai_node(node, messages, None, **kwargs)
            return cached_map[node.name]

        router = SmartFleetToolRouter(
            node_primary,
            node_secondary,
            node_judge,
            invoker=hybrid_invoker,
            use_active_judge=not args.no_live_judge,
            compare_exact_args=args.compare_exact_args,
        )
        decision = router.route(entry["messages"], entry["tools"])
        chosen_node = decision.chosen.node_name
        src_map = {"omen": omen, "mac_ornith9b": orn9, "asus_judge": asus}
        is_valid = bool(src_map[chosen_node][item_id]["valid"])

        if is_valid:
            total_valid += 1
            by_cat[cat][0] += 1
        total_calls += decision.calls_made
        strategy_counts[decision.strategy] = strategy_counts.get(decision.strategy, 0) + 1

        if decision.strategy == "active_judge":
            live_judge_calls += 1
            if is_valid:
                live_judge_correct += 1
            print(
                f"  [LIVE JUDGE #{live_judge_calls:2d}] {item_id:30s} -> winner={decision.judge_winner} "
                f"({chosen_node:12s}) valid={is_valid} | omen={omen[item_id]['valid']} orn9={orn9[item_id]['valid']} "
                f"| {decision.judge_reason[:80]}",
                flush=True,
            )

        records.append({
            "id": item_id,
            "category": cat,
            "chosen_node": chosen_node,
            "valid": is_valid,
            "strategy": decision.strategy,
            "calls_made": decision.calls_made,
            "judge_winner": decision.judge_winner,
            "judge_reason": decision.judge_reason,
            "omen_valid": bool(omen[item_id]["valid"]),
            "orn9_valid": bool(orn9[item_id]["valid"]),
            "asus_valid": bool(asus[item_id]["valid"]),
        })

    elapsed_s = time.perf_counter() - t_start
    acc_pct = 100.0 * total_valid / len(ids)
    avg_calls = total_calls / len(ids)

    summary = {
        "mode": "active_judge_live" if not args.no_live_judge else "offline_majority",
        "compare_exact_args": args.compare_exact_args,
        "judge_model": args.judge_model,
        "total_items": len(ids),
        "total_valid": total_valid,
        "accuracy_pct": round(acc_pct, 2),
        "avg_calls_per_item": round(avg_calls, 2),
        "live_judge_calls": live_judge_calls,
        "live_judge_correct": live_judge_correct,
        "strategy_counts": strategy_counts,
        "elapsed_s": round(elapsed_s, 1),
        "by_category": {c: {"passed": by_cat[c][0], "total": by_cat[c][1], "pct": round(100.0 * by_cat[c][0] / by_cat[c][1], 1)} for c in CATEGORIES},
        "records": records,
    }

    out_json = ROOT / f"{args.out_prefix}.json"
    out_md = ROOT / f"{args.out_prefix}.md"
    out_json.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    lines = [
        f"# Smart Fleet Tool Router — BFCL v4 Full 212 Evaluation (Zero-Oracle)",
        "",
        f"- **Modalità:** `{summary['mode']}` (`compare_exact_args={args.compare_exact_args}`)",
        f"- **Flotta:** Primary=`HP OMEN (gemma-4-26B-A4B)` · Secondary=`Mac M5 (Ornith-1.5-9B)` · Active Judge=`ASUS ({args.judge_model})`",
        f"- **Risultato Zero-Oracle:** **`{total_valid}/{len(ids)} ({acc_pct:.2f}%)`** (vs miglior singolo nodo `183/212 = 86.32%`, **`+{acc_pct - 86.32:.2f}` punti**, Oracle 3-nodi `202/212 = 95.28%`)",
        f"- **Chiamate medie per richiesta:** **`{avg_calls:.2f}`** (`ASUS` invocato live come Judge solo **`{live_judge_calls}/{len(ids)}`** volte = `{100.0 * live_judge_calls / len(ids):.1f}%`, accuratezza Judge sui disaccordi: `{live_judge_correct}/{live_judge_calls}`)",
        f"- **Distribuzione strategie:** `{strategy_counts}`",
        "",
        "## Confronto per Categoria",
        "",
        "| Categoria | N | HP OMEN (26B) | Mac Ornith (9B) | ASUS (35B) | **Smart Fleet Router** |",
        "| :--- | :---: | :---: | :---: | :---: | :---: |",
    ]
    for c in CATEGORIES:
        c_ids = [i for i in ids if omen[i]["category"] == c]
        n = len(c_ids)
        po = sum(1 for i in c_ids if omen[i]["valid"])
        pm = sum(1 for i in c_ids if orn9[i]["valid"])
        pa = sum(1 for i in c_ids if asus[i]["valid"])
        pr, _ = by_cat[c]
        lines.append(
            f"| `{c}` | {n} | {po}/{n} ({100*po/n:.1f}%) | {pm}/{n} ({100*pm/n:.1f}%) | {pa}/{n} ({100*pa/n:.1f}%) | **{pr}/{n} ({100*pr/n:.1f}%)** |"
        )
    out_md.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"\n=== SMART FLEET ROUTER RESULT: {total_valid}/{len(ids)} ({acc_pct:.2f}%) | avg_calls={avg_calls:.2f} | live_judge={live_judge_correct}/{live_judge_calls} | {elapsed_s:.1f}s ===")
    print(f"Saved: {out_md}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
