#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""HyperSpace Bio-Inspired Mesh — Reproducible Ablation Study Benchmark.

Evaluates the two completed Epic packages on reproducible, deterministic workloads
with fault injection (node failures, congestion spikes, VRAM constraints, causal cycles,
and memory pressure):

1. Experiment 1 (Mesh Routing & Fault Tolerance):
   Compares Static Round-Robin, Greedy VRAM-Only, Greedy Latency-Only, and
   HyperSpace Stigmergic Bio-Mesh (data/research/epics/mesh_stigmergic_router)
   across 500 heterogeneous tasks with injected node failures and load spikes.

2. Experiment 2 (Epigenetic Causal Memory vs Flat Log):
   Evaluates data/research/epics/epigenetic_causal_memory on 300 episodic events,
   injected causal cycles, epigenetic reinforcement, and bounded memory cap.

Outputs:
  - data/reports/bio_mesh_ablation_latest.json
  - data/reports/bio_mesh_ablation_latest.md
"""
from __future__ import annotations

import datetime
import importlib.util
import json
import random
import statistics
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[1]
MESH_EPIC_DIR = ROOT / "data" / "research" / "epics" / "mesh_stigmergic_router"
EPI_EPIC_DIR = ROOT / "data" / "research" / "epics" / "epigenetic_causal_memory"
OUT_JSON = ROOT / "data" / "reports" / "bio_mesh_ablation_latest.json"
OUT_MD = ROOT / "data" / "reports" / "bio_mesh_ablation_latest.md"


def _load_epic_modules(epic_dir: Path):
    """Load (contracts, engine, bridge) cleanly from an Epic directory."""
    epic_str = str(epic_dir)
    for key in ("contracts", "engine", "bridge"):
        sys.modules.pop(key, None)
    if epic_str in sys.path:
        sys.path.remove(epic_str)
    sys.path.insert(0, epic_str)
    import importlib
    contracts = importlib.import_module("contracts")
    engine = importlib.import_module("engine")
    bridge = importlib.import_module("bridge")
    return contracts, engine, bridge


def _pct(values: List[float], p: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    idx = min(len(s) - 1, max(0, int(round((p / 100.0) * (len(s) - 1)))))
    return round(s[idx], 2)


def run_routing_ablation(num_tasks: int = 500, seed: int = 42) -> List[Dict[str, Any]]:
    """Experiment 1: Heterogeneous consumer cluster routing with fault injection."""
    contracts, _, bridge_mod = _load_epic_modules(MESH_EPIC_DIR)

    SignalType = contracts.SignalType
    FailoverError = contracts.FailoverError
    FailoverReason = contracts.FailoverReason
    IntegrationBridge = bridge_mod.IntegrationBridge

    # Cluster topology mirroring HyperSpace (ASUS 5060, Mac M5, OMEN 16, Web Node)
    cluster_spec = [
        {"id": "asus-5060", "vram_gb": 16.0, "base_ms": 120.0},
        {"id": "mac-m5", "vram_gb": 16.0, "base_ms": 180.0},
        {"id": "omen-16", "vram_gb": 8.0, "base_ms": 210.0},
        {"id": "web-node", "vram_gb": 4.0, "base_ms": 320.0},
    ]

    # Pre-generate identical workload + fault schedule for all strategies (fair comparison)
    rng = random.Random(seed)
    workload = []
    for i in range(num_tasks):
        req_vram = rng.choices([2.0, 6.0, 12.0], weights=[0.35, 0.40, 0.25])[0]
        # Fault schedule: omen-16 goes DOWN in [120..220], asus-5060 spikes load in [250..360]
        down_nodes = set()
        if 120 <= i < 220:
            down_nodes.add("omen-16")
        if 380 <= i < 430:
            down_nodes.add("mac-m5")
        load_spike = {}
        if 250 <= i < 360:
            load_spike["asus-5060"] = 4.5
        if 60 <= i < 110:
            load_spike["mac-m5"] = 3.5
        workload.append({
            "step": i,
            "req_vram": req_vram,
            "down_nodes": down_nodes,
            "load_spike": load_spike,
            "jitter_ms": rng.uniform(0.0, 40.0),
        })

    strategies = [
        "Static-RoundRobin",
        "Greedy-VRAM-Only",
        "Greedy-Latency-Only",
        "HyperSpace-Stigmergic",
    ]
    results: List[Dict[str, Any]] = []

    for strat in strategies:
        bridge = IntegrationBridge(max_pheromones=64)
        for n in cluster_spec:
            bridge.register_node(n["id"], vram_gb=n["vram_gb"])

        completed = 0
        failed_down = 0
        failed_oom = 0
        latencies: List[float] = []
        node_load = {n["id"]: 0.0 for n in cluster_spec}

        for task in workload:
            step = task["step"]
            req_vram = task["req_vram"]
            down = task["down_nodes"]
            spikes = task["load_spike"]

            # Decay simulated queue load
            for nid in node_load:
                node_load[nid] = max(0.0, node_load[nid] * 0.7) + spikes.get(nid, 0.0)

            chosen_id = None
            if strat == "Static-RoundRobin":
                chosen_id = cluster_spec[step % len(cluster_spec)]["id"]
            elif strat == "Greedy-VRAM-Only":
                # Always picks highest VRAM node (ignoring load & down status)
                chosen_id = max(cluster_spec, key=lambda x: x["vram_gb"])["id"]
            elif strat == "Greedy-Latency-Only":
                # Picks lowest current load among non-down nodes, ignoring VRAM
                alive = [n for n in cluster_spec if n["id"] not in down]
                chosen_id = min(alive, key=lambda x: x["base_ms"] * (1.0 + node_load[x["id"]]))["id"]
            else:
                # HyperSpace Stigmergic Bio-Mesh: update node health + deposit load pheromones
                for n in cluster_spec:
                    nid = n["id"]
                    if nid in down:
                        try:
                            bridge.failover(nid, FailoverReason.HEARTBEAT_TIMEOUT)
                        except FailoverError:
                            pass
                    else:
                        bridge.register_node(nid, vram_gb=n["vram_gb"])
                        if node_load[nid] > 0.2:
                            bridge.deposit(nid, SignalType.INFO, payload=f"load-{step}", decay_rate=0.25, strength=min(node_load[nid], 6.0))
                eligible = [n["id"] for n in cluster_spec if n["vram_gb"] >= req_vram and n["id"] not in down]
                if not eligible:
                    eligible = [n["id"] for n in cluster_spec if n["id"] not in down]
                try:
                    decision = bridge.route(payload=f"task-{step}", candidates=eligible)
                    chosen_id = decision.target_node
                except FailoverError:
                    chosen_id = None

            if chosen_id is None or chosen_id in down:
                failed_down += 1
                continue
            spec = next(n for n in cluster_spec if n["id"] == chosen_id)
            if spec["vram_gb"] < req_vram:
                failed_oom += 1
                continue

            # Simulated execution latency grows with queue congestion
            eff_ms = spec["base_ms"] * (1.0 + 0.65 * node_load[chosen_id]) + task["jitter_ms"]
            latencies.append(eff_ms)
            node_load[chosen_id] += 1.0
            completed += 1

        comp_rate = round(100.0 * completed / num_tasks, 2)
        results.append({
            "strategy": strat,
            "tasks_total": num_tasks,
            "completed": completed,
            "completion_rate_pct": comp_rate,
            "failed_down": failed_down,
            "failed_oom": failed_oom,
            "p50_latency_ms": _pct(latencies, 50),
            "p95_latency_ms": _pct(latencies, 95),
            "mean_latency_ms": round(statistics.mean(latencies), 2) if latencies else 0.0,
        })

    return results


def run_epigenetic_memory_ablation(num_events: int = 300, max_events: int = 64) -> Dict[str, Any]:
    """Experiment 2: Epigenetic Causal Memory boundedness, cycle safety, and lineage latency."""
    contracts, _, bridge_mod = _load_epic_modules(EPI_EPIC_DIR)

    EpigeneticMarkType = contracts.EpigeneticMarkType
    CycleDetectedError = contracts.CycleDetectedError
    IntegrationBridge = bridge_mod.IntegrationBridge

    bridge = IntegrationBridge(max_events=max_events)

    # 1. Build a 20-step causal chain + apply 300 epigenetic marks
    for i in range(20):
        bridge.register_causal(f"E{i}", f"E{i+1}", weight=1.0)

    t0 = time.perf_counter()
    for i in range(num_events):
        bridge.apply_mark(
            effect_id=f"E{(i % 20) + 1}",
            mark_type=EpigeneticMarkType.REINFORCEMENT if i % 3 == 0 else EpigeneticMarkType.ANNOTATION,
            source_agent=f"agent-{i % 4}",
            payload={"step": i},
        )
    ingest_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    # 2. Measure lineage query latency over 100 queries
    q_us: List[float] = []
    lineage_len = 0
    for _ in range(100):
        qt0 = time.perf_counter()
        segs = bridge.trace_lineage("E20", max_depth=25)
        q_us.append((time.perf_counter() - qt0) * 1_000_000.0)
        lineage_len = len(segs)

    # 3. Cycle injection safety (10/10 cycles must be caught)
    cycles_caught = 0
    for c in range(10):
        u, v = f"CYC_U_{c}", f"CYC_V_{c}"
        bridge.register_causal(u, v, weight=1.0)
        bridge.register_causal(v, u, weight=1.0)
        try:
            bridge.trace_lineage(u, max_depth=10)
        except CycleDetectedError:
            cycles_caught += 1

    retained = len(bridge._engine._event_log)
    return {
        "events_ingested": num_events,
        "max_events_cap": max_events,
        "retained_event_log_len": retained,
        "flat_unbounded_log_len": num_events,
        "memory_reduction_pct": round(100.0 * (1.0 - retained / num_events), 1),
        "ingest_total_ms": ingest_ms,
        "lineage_chain_len": lineage_len,
        "lineage_p50_us": _pct(q_us, 50),
        "lineage_p95_us": _pct(q_us, 95),
        "cycles_injected": 10,
        "cycles_caught": cycles_caught,
        "cycle_detection_pct": round(100.0 * cycles_caught / 10, 1),
    }


def render_markdown(routing: List[Dict[str, Any]], memory: Dict[str, Any]) -> str:
    lines = [
        "# HyperSpace Bio-Inspired Mesh — Ablation Study Results",
        "",
        f"Generated: `{datetime.datetime.now(datetime.timezone.utc).isoformat()}` (seed=42, deterministic)",
        "",
        "## Experiment 1: Heterogeneous Cluster Routing & Fault Tolerance (500 tasks)",
        "",
        "| Strategy | Completion (%) | Failed (Node Down) | Failed (OOM) | p50 Latency (ms) | p95 Latency (ms) | Mean Latency (ms) |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for r in routing:
        lines.append(
            f"| **{r['strategy']}** | {r['completion_rate_pct']:.2f}% | {r['failed_down']} | {r['failed_oom']} | "
            f"{r['p50_latency_ms']:.1f} | {r['p95_latency_ms']:.1f} | {r['mean_latency_ms']:.1f} |"
        )
    lines += [
        "",
        "## Experiment 2: Epigenetic Causal Memory vs Flat Unbounded Log (300 events)",
        "",
        "| Metric | Flat Unbounded Log | HyperSpace Epigenetic Causal Memory |",
        "|---|---:|---:|",
        f"| Retained Events (cap={memory['max_events_cap']}) | {memory['flat_unbounded_log_len']} | **{memory['retained_event_log_len']}** (-{memory['memory_reduction_pct']}%) |",
        f"| Cycle Detection (10 injected) | 0% (infinite loop risk) | **{memory['cycle_detection_pct']}%** ({memory['cycles_caught']}/10) |",
        f"| 20-Hop Lineage Query p50 / p95 | N/A | **{memory['lineage_p50_us']} µs / {memory['lineage_p95_us']} µs** |",
        f"| 300-Event Ingest Time | — | **{memory['ingest_total_ms']} ms** |",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    routing = run_routing_ablation()
    memory = run_epigenetic_memory_ablation()
    report = {
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "seed": 42,
        "experiment_1_routing": routing,
        "experiment_2_epigenetic_memory": memory,
    }
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(report, indent=2), encoding="utf-8")
    md = render_markdown(routing, memory)
    OUT_MD.write_text(md, encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
