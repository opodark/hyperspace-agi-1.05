#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Esperimento A/B: Fast Weight Attention (Falcon-1/2/3) su dati reali HyperSpace.

Test A — Online Adaptive Pre-Router su 212 item BFCL v4 (`all-minilm` 384D):
  Obiettivo: predire online se un singolo nodo (`hp_omen` vs `mac_ornith9b`) basta
  o se serve l'escalation Dual-Quorum + Active Judge (`SmartFleetToolRouter`).
  Confronta: Falcon-1 vs Falcon-3 (window B=4) vs Majority-Only / Quorum fisso.

Test B — Continual Learning & Regime-Shift Surprise su sequenza SIM:
  Sequenza di 3 regimi (errori ripetuti -> stabilizzazione -> improvviso cambio causa radice
  con 1 outlier ad alta norma). Misura:
  - Retention sui pattern passati (no catastrophic forgetting)
  - Rapporto sorpresa spike su regime shift vs stazionarietà.
"""
from __future__ import annotations

import json
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Sequence

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from shared.fast_weight_memory import FalconFastWeightMemory, rms_norm


def _fetch_embeddings(texts: Sequence[str], model: str = "all-minilm") -> Dict[str, np.ndarray]:
    unique = list(dict.fromkeys(texts))
    out: Dict[str, np.ndarray] = {}
    for idx in range(0, len(unique), 64):
        chunk = unique[idx : idx + 64]
        req = urllib.request.Request(
            "http://127.0.0.1:11434/api/embed",
            data=json.dumps({"model": model, "input": chunk}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=60) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        for txt, vec in zip(chunk, body["embeddings"]):
            out[txt] = np.asarray(vec, dtype=np.float32)
    return out


def run_bfcl_prerouter_ab() -> Dict[str, Any]:
    router_file = ROOT / "benchmarks/public/runs/2026-12-31/SMART_FLEET_ROUTER_BFCL_212.json"
    data = json.loads(router_file.read_text(encoding="utf-8"))
    records = data["records"]

    # Costruisci feature testuali compatte (categoria + id) in ordine di arrivo misto
    rng = np.random.default_rng(2027)
    shuffled = list(records)
    rng.shuffle(shuffled)

    texts = [f"category {r['category']} task {r['id']}" for r in shuffled]
    t0 = time.perf_counter()
    embs = _fetch_embeddings(texts)
    emb_ms = (time.perf_counter() - t0) * 1000.0
    dim = len(next(iter(embs.values())))

    # Target vector in R^3: [omen_ok, orn9_ok, need_quorum_or_judge]
    # Dove need_quorum = 1.0 se omen e orn9 divergono in esito o omen fallisce
    results_summary: Dict[str, Any] = {"embed_ms": round(emb_ms, 1), "dim": dim, "variants": {}}

    for variant, beta, lam, win in [
        ("falcon1", 0.7, 0.05, 1),
        ("falcon2", 0.7, 0.05, 1),
        ("falcon3_b4", 0.7, 0.05, 4),
        ("falcon3_b8", 0.8, 0.05, 8),
    ]:
        for esc_thresh in (0.25, 0.35, 0.45):
            mem = FalconFastWeightMemory(
                dim, 3, variant=variant.split("_")[0], beta=beta, ridge_lambda=lam, window_size=win
            )
            correct = 0
            calls = 0
            escalations = 0
            for r, txt in zip(shuffled, texts):
                x = embs[txt]
                pred = mem.predict(x)
                # pred[2] = probabilità stimata di disaccordo/rischio su OMEN
                if float(pred[2]) >= esc_thresh:
                    # Escalate -> usa l'esito reale dello SmartFleetToolRouter
                    escalations += 1
                    calls += int(r["calls_made"])
                    is_ok = bool(r["valid"])
                else:
                    # Fast-path sul nodo predetto migliore tra OMEN e Ornith-9B
                    calls += 1
                    if float(pred[1]) > float(pred[0]) + 0.08:
                        is_ok = bool(r["orn9_valid"])
                    else:
                        is_ok = bool(r["omen_valid"])
                if is_ok:
                    correct += 1

                # Aggiornamento online post-osservazione (RAW)
                need_esc = 1.0 if (bool(r["omen_valid"]) != bool(r["orn9_valid"]) or not bool(r["omen_valid"])) else 0.0
                target = np.array([float(r["omen_valid"]), float(r["orn9_valid"]), need_esc], dtype=np.float32)
                mem.update_pair(x, target)

            key = f"{variant}@t={esc_thresh}"
            results_summary["variants"][key] = {
                "valid": correct,
                "total": len(shuffled),
                "accuracy_pct": round(100.0 * correct / len(shuffled), 2),
                "avg_calls": round(calls / len(shuffled), 2),
                "escalation_pct": round(100.0 * escalations / len(shuffled), 1),
            }
    return results_summary


def run_sim_regime_shift_ab() -> Dict[str, Any]:
    """Valuta Falcon-1/2/3 su una sequenza a 3 regimi per SelfImprovementMemory."""
    rng = np.random.default_rng(123)
    dim = 64
    # 3 regimi ortogonali (cause radice distinte)
    k_reg = [rng.normal(size=dim).astype(np.float32) for _ in range(3)]
    v_reg = [rng.normal(size=16).astype(np.float32) for _ in range(3)]

    stream = []
    # Regime 0 (steps 0..7)
    for _ in range(8):
        stream.append(("reg0", k_reg[0] + 0.05 * rng.normal(size=dim).astype(np.float32), v_reg[0]))
    # Regime 1 (steps 8..15)
    for _ in range(8):
        stream.append(("reg1", k_reg[1] + 0.05 * rng.normal(size=dim).astype(np.float32), v_reg[1]))
    # Regime 2 con spike iniziale (step 16) + ritorno su Regime 0 (steps 20..23)
    for i in range(4):
        scale = 25.0 if i == 0 else 1.0  # outlier di scala allo shift
        stream.append(("reg2", scale * k_reg[2], v_reg[2]))
    for _ in range(4):
        stream.append(("reg0_revisit", k_reg[0] + 0.05 * rng.normal(size=dim).astype(np.float32), v_reg[0]))

    out: Dict[str, Any] = {}
    for label, var, w in [("falcon1", "falcon1", 1), ("falcon2", "falcon2", 1), ("falcon3_b4", "falcon3", 4)]:
        mem = FalconFastWeightMemory(dim, 16, variant=var, beta=0.9, ridge_lambda=0.05, window_size=w)
        surprises = []
        for tag, x, v in stream:
            st = mem.update_pair(x, v)
            surprises.append((tag, st.surprise_ratio))
        steady = [s for t, s in surprises[2:8]] + [s for t, s in surprises[10:16]]
        shifts = [surprises[8][1], surprises[16][1]]
        revisit_first = surprises[20][1]
        out[label] = {
            "steady_mean_surprise": round(float(np.mean(steady)), 4),
            "shift_mean_surprise": round(float(np.mean(shifts)), 4),
            "shift_to_steady_ratio": round(float(np.mean(shifts) / max(np.mean(steady), 1e-6)), 2),
            "reg0_revisit_surprise": round(float(revisit_first), 4),
            "final_state_norm": round(float(np.linalg.norm(mem.state)), 4),
        }
    return out


def main() -> int:
    bfcl_res = run_bfcl_prerouter_ab()
    sim_res = run_sim_regime_shift_ab()

    print("=== TEST A: Falcon Online Pre-Router on BFCL v4 (212 items) ===")
    print(f"Baseline single HP OMEN: 86.32% (1.00 calls) | SmartFleetRouter full: 91.51% (2.14 calls)\n")
    for k, v in bfcl_res["variants"].items():
        print(f"  {k:22s}: {v['valid']:3d}/212 ({v['accuracy_pct']:5.2f}%) | avg_calls={v['avg_calls']:.2f} | esc={v['escalation_pct']:4.1f}%")

    print("\n=== TEST B: Falcon Surprise & Retention on SIM Regime-Shift Stream ===")
    for k, v in sim_res.items():
        print(f"  {k:12s}: steady={v['steady_mean_surprise']:.4f} | shift={v['shift_mean_surprise']:.4f} (ratio={v['shift_to_steady_ratio']:.2f}x) | reg0_revisit={v['reg0_revisit_surprise']:.4f} | ||S||={v['final_state_norm']:.2f}")

    out_path = ROOT / "data" / "rd_experiments" / "falcon_fast_weight_ab_2027-01-02.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps({"bfcl_prerouter": bfcl_res, "sim_regime_shift": sim_res}, indent=2), encoding="utf-8")
    print(f"\nSaved: {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
