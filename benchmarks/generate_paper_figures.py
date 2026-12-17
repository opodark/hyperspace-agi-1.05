#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Generate clean publication-ready SVG figures for the HyperSpace Bio-Mesh paper.

Outputs:
  - docs/paper/figures/fig1_mesh_architecture.svg
  - docs/paper/figures/fig2_ablation_results.svg
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIG_DIR = ROOT / "docs" / "paper" / "figures"
ABLATION_JSON = ROOT / "data" / "reports" / "bio_mesh_ablation_latest.json"


def build_fig1_architecture() -> str:
    return """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 920 420" font-family="Helvetica, Arial, sans-serif">
  <defs>
    <marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path d="M 0 1 L 10 5 L 0 9 z" fill="#334155"/>
    </marker>
    <marker id="arrow-green" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path d="M 0 1 L 10 5 L 0 9 z" fill="#0f766e"/>
    </marker>
  </defs>
  <rect width="920" height="420" fill="#ffffff"/>
  <text x="460" y="28" text-anchor="middle" font-size="16" font-weight="700" fill="#0f172a">
    HyperSpace Bio-Mesh: Sovereign Heterogeneous Cluster Architecture
  </text>

  <!-- Tailscale Overlay Box -->
  <rect x="24" y="46" width="872" height="354" rx="12" fill="#f8fafc" stroke="#cbd5e1" stroke-dasharray="6,4" stroke-width="1.5"/>
  <text x="40" y="68" font-size="11" font-weight="600" fill="#64748b">Tailscale Private Mesh Overlay</text>

  <!-- Mac Primary Hub -->
  <rect x="46" y="88" width="250" height="145" rx="10" fill="#eff6ff" stroke="#2563eb" stroke-width="2"/>
  <text x="171" y="110" text-anchor="middle" font-size="13" font-weight="700" fill="#1e3a8a">Mac Apple Silicon (Primary Hub)</text>
  <text x="62" y="132" font-size="11" fill="#1e293b">• Primary Control Plane (:8085)</text>
  <text x="62" y="150" font-size="11" fill="#1e293b">• Mesh Registry (:8086) &amp; Hermes</text>
  <text x="62" y="168" font-size="11" fill="#1e293b">• Epic R&amp;D Coordinator</text>
  <text x="62" y="186" font-size="11" fill="#1e293b">• ControlPlaneFailoverPool</text>
  <text x="62" y="210" font-size="10" font-weight="600" fill="#2563eb">cp_role: primary</text>

  <!-- ASUS Standby + Primary Architect -->
  <rect x="340" y="88" width="265" height="145" rx="10" fill="#ecfdf5" stroke="#059669" stroke-width="2"/>
  <text x="472" y="110" text-anchor="middle" font-size="13" font-weight="700" fill="#065f46">ASUS V16 — RTX 5060 (Architect)</text>
  <text x="356" y="132" font-size="11" fill="#1e293b">• Strata (:47832): Qwen4-35B IQ4_XS</text>
  <text x="356" y="150" font-size="11" fill="#1e293b">• Context: 256K tokens (single-slot)</text>
  <text x="356" y="168" font-size="11" fill="#1e293b">• Standby CP (:8085) + Mirror Memory</text>
  <text x="356" y="186" font-size="11" fill="#1e293b">• PocketHubGuard (3-miss failover)</text>
  <text x="356" y="210" font-size="10" font-weight="600" fill="#059669">cp_role: standby → active_failover</text>

  <!-- OMEN Red-Team / Worker -->
  <rect x="646" y="88" width="228" height="145" rx="10" fill="#fef3c7" stroke="#d97706" stroke-width="2"/>
  <text x="760" y="110" text-anchor="middle" font-size="13" font-weight="700" fill="#92400e">HP OMEN 16 (Reviewer)</text>
  <text x="662" y="132" font-size="11" fill="#1e293b">• Strata (:47832): Qwen4 IQ3_XXS</text>
  <text x="662" y="150" font-size="11" fill="#1e293b">• Parallel CoT Distillation</text>
  <text x="662" y="168" font-size="11" fill="#1e293b">• Adversarial Red-Team Tests</text>
  <text x="662" y="186" font-size="11" fill="#1e293b">• Fail-Closed Review Gate</text>
  <text x="662" y="210" font-size="10" font-weight="600" fill="#b45309">180s Circuit Breaker</text>

  <!-- Bio-Inspired Substrate Boxes -->
  <rect x="46" y="266" width="398" height="114" rx="10" fill="#ffffff" stroke="#0f766e" stroke-width="1.8"/>
  <text x="245" y="288" text-anchor="middle" font-size="12.5" font-weight="700" fill="#0f766e">
    Stigmergic VRAM-Latency Router (mesh_stigmergic_router)
  </text>
  <text x="62" y="310" font-size="11" fill="#334155">• UTC-safe exponential pheromone decay: s(t) = s₀ · exp(-λ · Δt)</text>
  <text x="62" y="328" font-size="11" fill="#334155">• Lamport VectorClock causal ordering + bounded trace store</text>
  <text x="62" y="346" font-size="11" fill="#334155">• Score: VRAM / (1 + load) + automatic DOWN-node exclusion</text>
  <text x="62" y="364" font-size="10.5" font-weight="600" fill="#0f766e">31/31 unit &amp; stress tests passing · 100% completion, -68% p95</text>

  <rect x="476" y="266" width="398" height="114" rx="10" fill="#ffffff" stroke="#7c3aed" stroke-width="1.8"/>
  <text x="675" y="288" text-anchor="middle" font-size="12.5" font-weight="700" fill="#6d28d9">
    Epigenetic Causal Memory (epigenetic_causal_memory)
  </text>
  <text x="492" y="310" font-size="11" fill="#334155">• Directed CausalArc graph with epigenetic reinforcement marks</text>
  <text x="492" y="328" font-size="11" fill="#334155">• Bounded FIFO event log (max_events cap, -78.7% memory)</text>
  <text x="492" y="346" font-size="11" fill="#334155">• Depth-bounded DFS with 100% CycleDetectedError safety</text>
  <text x="492" y="364" font-size="10.5" font-weight="600" fill="#6d28d9">22/22 unit &amp; stress tests passing · 17.2 µs p50 lineage (20-hop)</text>

  <!-- Arrows -->
  <line x1="296" y1="145" x2="338" y2="145" stroke="#334155" stroke-width="1.8" marker-end="url(#arrow)" marker-start="url(#arrow)"/>
  <text x="317" y="137" text-anchor="middle" font-size="9.5" fill="#475569">mirror</text>
  <line x1="605" y1="145" x2="644" y2="145" stroke="#334155" stroke-width="1.8" marker-end="url(#arrow)" marker-start="url(#arrow)"/>
  <text x="624" y="137" text-anchor="middle" font-size="9.5" fill="#475569">ping-pong</text>
  <line x1="171" y1="233" x2="171" y2="264" stroke="#0f766e" stroke-width="1.8" marker-end="url(#arrow-green)"/>
  <line x1="472" y1="233" x2="380" y2="264" stroke="#0f766e" stroke-width="1.8" marker-end="url(#arrow-green)"/>
  <line x1="760" y1="233" x2="720" y2="264" stroke="#7c3aed" stroke-width="1.8" marker-end="url(#arrow)"/>
</svg>
"""


def build_fig2_ablation() -> str:
    data = json.loads(ABLATION_JSON.read_text(encoding="utf-8"))
    rows = data["experiment_1_routing"]
    colors = ["#94a3b8", "#f59e0b", "#38bdf8", "#059669"]

    # Left panel: Completion Rate (%) [0..100]
    # Right panel: p95 Latency (ms) [0..1600]
    left_bars = []
    right_bars = []
    for i, r in enumerate(rows):
        y = 95 + i * 62
        comp = float(r["completion_rate_pct"])
        p95 = float(r["p95_latency_ms"])
        w_comp = max(4.0, (comp / 100.0) * 260.0)
        w_p95 = max(4.0, (p95 / 1600.0) * 260.0)
        c = colors[i % len(colors)]
        label = r["strategy"]
        left_bars.append(
            f'  <text x="155" y="{y + 20}" text-anchor="end" font-size="11.5" font-weight="600" fill="#1e293b">{label}</text>\n'
            f'  <rect x="165" y="{y}" width="{w_comp:.1f}" height="30" rx="5" fill="{c}"/>\n'
            f'  <text x="{172 + w_comp:.1f}" y="{y + 20}" font-size="11" font-weight="700" fill="#0f172a">{comp:.1f}%</text>'
        )
        right_bars.append(
            f'  <rect x="520" y="{y}" width="{w_p95:.1f}" height="30" rx="5" fill="{c}"/>\n'
            f'  <text x="{527 + w_p95:.1f}" y="{y + 20}" font-size="11" font-weight="700" fill="#0f172a">{p95:.1f} ms</text>'
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 880 370" font-family="Helvetica, Arial, sans-serif">
  <rect width="880" height="370" fill="#ffffff"/>
  <text x="440" y="28" text-anchor="middle" font-size="15.5" font-weight="700" fill="#0f172a">
    Experiment 1: Heterogeneous Cluster Routing Ablation (500 Tasks, Fault Injection)
  </text>

  <text x="295" y="64" text-anchor="middle" font-size="12.5" font-weight="700" fill="#334155">
    Task Completion Rate (%) — Higher is Better
  </text>
  <text x="650" y="64" text-anchor="middle" font-size="12.5" font-weight="700" fill="#334155">
    p95 Tail Latency (ms) — Lower is Better
  </text>

  <line x1="165" y1="80" x2="165" y2="335" stroke="#cbd5e1" stroke-width="1.2"/>
  <line x1="520" y1="80" x2="520" y2="335" stroke="#cbd5e1" stroke-width="1.2"/>

{chr(10).join(left_bars)}
{chr(10).join(right_bars)}

  <text x="440" y="356" text-anchor="middle" font-size="10.5" fill="#64748b">
    HyperSpace-Stigmergic achieves 100.0% completion (0 OOM, 0 node-down failures) with -68.2% p95 latency vs. Greedy-VRAM-Only.
  </text>
</svg>
"""


def main() -> int:
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    f1 = FIG_DIR / "fig1_mesh_architecture.svg"
    f2 = FIG_DIR / "fig2_ablation_results.svg"
    f1.write_text(build_fig1_architecture(), encoding="utf-8")
    f2.write_text(build_fig2_ablation(), encoding="utf-8")
    print(f"Wrote {f1} ({f1.stat().st_size}B)")
    print(f"Wrote {f2} ({f2.stat().st_size}B)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
