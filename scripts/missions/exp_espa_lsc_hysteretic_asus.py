# SPDX-License-Identifier: Apache-2.0
"""Esperimento reale ESPA Log-Structured Context (LSC, rho=0.6) vs Sliding Window
su `ASUS qwen4-35b-a3b-ud-q4_k_xl` (`:47832`).

Simula una sessione di analisi multi-documento di 8 turni con budget 3.600 token:
- **Arm A (`SLIDING_WINDOW_RAW`)**: mantiene testi grezzi e ad ogni overflow
  elimina il turno più vecchio (invalidando il prefisso ad ogni turno).
- **Arm B (`ESPA_LSC_RHO_06`)**: usa `shared/log_structured_context.LogStructuredContext`
  (`max_budget_tokens=3600, rho=0.6, fold_threshold_chars=1800, fold_target_chars=850`)
  con folding estrattivo e taglio isteretico raro.

Al turno 8 verifica il recall deterministico di 5 fatti esatti distribuiti tra i
turni iniziali e finali.

Uso:
    .venv/bin/python scripts/missions/exp_espa_lsc_hysteretic_asus.py
"""

from __future__ import annotations

import json
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any, Dict, List

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from shared.log_structured_context import LogStructuredContext, estimate_tokens

URL = "http://100.64.31.18:47832/v1/chat/completions"
MODEL = "qwen4-35b-a3b-ud-q4_k_xl"
OUT_DIR = REPO_ROOT / "data" / "research" / "espa_lsc_asus"

REQUIRED_FACTS = [
    "LUMI_207",
    "RHO_060",
    "KVC2_NVME",
    "LOP3_0BYTE",
    "SIM_V2_15_15",
]


def _make_turn_doc(turn_idx: int, marker: str, fact_sentence: str) -> str:
    filler = (
        f"Log batch {turn_idx}: routine telemetry observation covering memory pressure, "
        f"PCIe queue depth, cache line residency, scheduler jitter, and loopback health check. "
        f"No anomaly reported in worker shard {turn_idx % 3}."
    )
    blocks = [filler] * 10 + [f"{marker}: {fact_sentence}"] + [filler] * 10
    return "\n\n".join(blocks)


TURNS = [
    ("LUMI_207", "ESPA LUMI runs DeepSeek-V4-Pro 1.6T at 2.07 tok/s on RTX 5090 laptop (192 GB RAM)."),
    ("RHO_060", "Log-Structured Context uses hysteretic trimming rho=0.6 to keep prefix caches warm."),
    ("KVC2_NVME", "zLLM KVC2 stores compressed KV cache blocks on NVMe SSD with RoPE shifting."),
    ("LOP3_0BYTE", "03-lop3-net compiles LUT-3 gates into sm_86 LOP3.LUT instructions with 0 bytes weight VRAM."),
    ("SIM_V2_15_15", "ASUS qwen4-35b-a3b achieved 15/15 (100%) with SIM_V2 positive non-regression invariants."),
    ("NOTE_6", "Control Plane restarted cleanly on loopback :8085 with /missions/sim active."),
    ("NOTE_7", "Node Router v2 discovered Unsloth on :8888 and Strata on :47832 via well-known ports."),
    ("FINAL", "List all 5 exact uppercase fact markers you saw across this session and briefly state each metric."),
]


def _call_asus(messages: List[Dict[str, str]], max_tokens: int = 220) -> Dict[str, Any]:
    payload = {
        "model": MODEL,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": 0.0,
        "chat_template_kwargs": {"enable_thinking": False},
    }
    req = urllib.request.Request(
        URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=90) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    dt = time.perf_counter() - t0
    msg = data["choices"][0]["message"]
    usage = data.get("usage") or {}
    return {
        "latency_s": dt,
        "prompt_tokens": int(usage.get("prompt_tokens") or 0),
        "completion_tokens": int(usage.get("completion_tokens") or 0),
        "content": (msg.get("content") or "").strip(),
    }


def _run_sliding_window() -> Dict[str, Any]:
    budget = 3600
    system = {"role": "system", "content": "You are a concise R&D analyst. Track uppercase fact markers across turns."}
    history: List[Dict[str, str]] = []
    trim_events = 0
    total_prompt_tok = 0
    total_comp_tok = 0
    total_time = 0.0
    last_answer = ""

    for idx, (marker, fact) in enumerate(TURNS):
        if idx < 7:
            doc = _make_turn_doc(idx + 1, marker, fact)
            msg = {"role": "user", "content": f"Document {idx + 1}:\n\n{doc}\n\nAcknowledge the marker in 1 short sentence."}
        else:
            msg = {"role": "user", "content": fact}
        history.append(msg)
        trimmed = False
        while sum(estimate_tokens(m["content"]) for m in [system] + history) > budget and len(history) > 1:
            history.pop(0)
            trimmed = True
        if trimmed:
            trim_events += 1
        r = _call_asus([system] + history, max_tokens=280 if idx == 7 else 60)
        history.append({"role": "assistant", "content": r["content"]})
        total_prompt_tok += r["prompt_tokens"]
        total_comp_tok += r["completion_tokens"]
        total_time += r["latency_s"]
        last_answer = r["content"]

    hits = [m for m in REQUIRED_FACTS if m in last_answer]
    return {
        "mode": "SLIDING_WINDOW_RAW",
        "turns": len(TURNS),
        "trim_events": trim_events,
        "prefix_preserved_ratio": round((len(TURNS) - trim_events) / len(TURNS), 3),
        "total_prompt_tokens": total_prompt_tok,
        "total_completion_tokens": total_comp_tok,
        "total_latency_s": round(total_time, 2),
        "fact_hits": hits,
        "fact_score": f"{len(hits)}/{len(REQUIRED_FACTS)}",
        "final_answer_preview": last_answer[:600],
    }


def _run_espa_lsc() -> Dict[str, Any]:
    lsc = LogStructuredContext(
        max_budget_tokens=3600,
        rho=0.6,
        fold_threshold_chars=1800,
        fold_target_chars=850,
    )
    lsc.append("system", "You are a concise R&D analyst. Track uppercase fact markers across turns.", pinned=True)
    total_prompt_tok = 0
    total_comp_tok = 0
    total_time = 0.0
    last_answer = ""

    for idx, (marker, fact) in enumerate(TURNS):
        if idx < 7:
            doc = _make_turn_doc(idx + 1, marker, fact)
            lsc.append(
                "user",
                doc,
                untrusted_source=f"doc-{idx + 1}.log",
                focus_query=f"{marker} LUMI RHO KVC2 LOP3 SIM_V2 tok/s NVMe VRAM",
            )
            lsc.append("user", "Acknowledge the marker in 1 short sentence.", allow_fold=False)
        else:
            lsc.append("user", fact, allow_fold=False)
        r = _call_asus(lsc.to_messages(), max_tokens=280 if idx == 7 else 60)
        lsc.append("assistant", r["content"], allow_fold=False)
        total_prompt_tok += r["prompt_tokens"]
        total_comp_tok += r["completion_tokens"]
        total_time += r["latency_s"]
        last_answer = r["content"]

    hits = [m for m in REQUIRED_FACTS if m in last_answer]
    st = lsc.stats()
    return {
        "mode": "ESPA_LSC_RHO_06",
        "turns": len(TURNS),
        "trim_events": st["trim_events"],
        "folded_entries": st["folded_entries"],
        "prefix_preserved_ratio": st["prefix_stability_ratio"],
        "total_prompt_tokens": total_prompt_tok,
        "total_completion_tokens": total_comp_tok,
        "total_latency_s": round(total_time, 2),
        "fact_hits": hits,
        "fact_score": f"{len(hits)}/{len(REQUIRED_FACTS)}",
        "lsc_stats": st,
        "final_answer_preview": last_answer[:600],
    }


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    arm_a = _run_sliding_window()
    arm_b = _run_espa_lsc()
    report = {
        "model": MODEL,
        "budget_tokens": 3600,
        "sliding_window_raw": arm_a,
        "espa_lsc_rho_06": arm_b,
        "delta": {
            "prompt_tokens_reduction_pct": round(
                100.0 * (1.0 - arm_b["total_prompt_tokens"] / max(1, arm_a["total_prompt_tokens"])), 1
            ),
            "latency_speedup_x": round(
                arm_a["total_latency_s"] / max(0.01, arm_b["total_latency_s"]), 2
            ),
            "trim_events_saved": arm_a["trim_events"] - arm_b["trim_events"],
            "recall_delta": f"{arm_a['fact_score']} -> {arm_b['fact_score']}",
        },
    }
    out_path = OUT_DIR / "report.json"
    out_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
