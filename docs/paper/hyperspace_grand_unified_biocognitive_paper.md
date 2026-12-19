<!-- SPDX-License-Identifier: Apache-2.0 -->
# From Isolated Bio-Inspired Prototypes to a Grand Unified Bio-Cognitive Mesh: An 8-Layer Active-Inference Architecture Built by an Autonomous Dual-Engine Coding Loop

**Authors:** Alberto (opodark) & HyperSpace Sovereign Research Lab  
**Repository:** `https://github.com/opodark/hyperspace-agi-1.05` (Apache-2.0)  
**Version:** 1.0 — December 2026  
**Target Tracks:** Systems & Multi-Agent Architectures (`cs.MA`, `cs.DC`, `cs.SE`, `cs.AI`)

---

## Abstract

Autonomous research loops driven by quantized Large Language Models (LLMs) on consumer hardware typically suffer from *architectural fragmentation*: they produce hundreds of isolated, single-file prototypes that repeatedly reinvent primitives (vector clocks, causal graphs, safety gates) without converging into a coherent system.

This technical paper documents the architectural evolution of **HyperSpace AGI 1.05** from **540+ isolated prototypes** into a **Grand Unified Bio-Cognitive Mesh (`grand_unified_biocognitive_mesh`)**—an 8-layer, ~110 KB, stdlib-only Python package (**63/63 passing unit, integration, and multi-thread stress tests**) unified around a single mathematical principle: **Variational Free-Energy / Surprise Minimization (`SurpriseSignal`) over UTC-safe causal order (`VectorClock`)**.

We detail both:
1. **The 8-Layer Bio-Cognitive Architecture**, which unifies *Physarum* conductance routing, stigmergic VRAM-latency pheromones, bacterial quorum sensing, antigenic epidemic gossip, tri-modal graph memory (*ModularIntellect* + epigenetic causal arcs), non-autoregressive System-1 JEPA safety gating, System-2 metacognitive deliberation (Igor Aleksander's 5 Axioms), and idempotent Write-Ahead Log (WAL) closed-loop orchestration.
2. **The Autonomous Dual-Engine Coding Infrastructure** (ASUS RTX 5060 256K Architect $\leftrightarrow$ HP OMEN 16 128K Red-Team Reviewer over Tailscale) that built and verified it, introducing four engineering mechanisms that eliminated regressions and proxy timeouts: **AST Prototype Auto-Discovery**, **AST Signature Digest Compression**, **Intra-Cycle Self-Repair with Atomic Rollback**, and **Direct SSE Streaming (`stream: True`)** over Strata (`22.2–22.6 tok/s`, eliminating 300s HTTP 502 timeouts).

Across four reproducible benchmarks, the unified architecture achieves **100.0% task completion** with **-68.2% p95 latency** (Experiment 1), **-78.7% memory footprint** and **100% cycle detection** (Experiment 2), **1.89$\times$ live Tailscale dual-engine speedup** (Experiment 3), and **100.0% episode completion, -88% mean free energy (`0.14` vs `1.15`), 0 safety violations, and 0 duplicate replay side-effects** in the 8-layer synergy ablation (Experiment 4).

---

## 1. Motivation: Breaking the "Prototype Silo" Ceiling

During the initial phase of HyperSpace's sovereign overnight R&D, single-shot research prompts generated over **540 standalone `.py` prototypes** spanning seven distinct domains:
- *Swarm Emergence & Stigmergy*,
- *Biomimetic Nature Mesh* (*Physarum*, Quorum Sensing, Epidemic Gossip),
- *Symbolic Causal Memory*,
- *ModularIntellect* (tri-modal memory and recursive notes),
- *Fast Non-Autoregressive Decision Models* (Laya / Jev / JEPA),
- *Synthetic Consciousness* (Aleksander's 5 Axioms),
- *Composite Macro-Workflows* (WAL & idempotency).

While individual prototypes passed local unit tests, three structural bottlenecks prevented emergence of production-grade intelligence:
1. **Zero Cross-Domain Coupling:** Each run started from a blank slate, reinventing incompatible dataclasses and clocks.
2. **Context Saturation & Proxy Timeouts:** Passing full multi-file codebases to local inference engines behind synchronous HTTP proxies (`stream: False`) triggered deterministic **HTTP 502 Bad Gateway** errors at 300–600 seconds.
3. **Regression Cascade:** Without atomic snapshots, extending a multi-module package in Phase $N$ risked silently breaking verified APIs from Phase $N-2$.

---

## 2. The "Common Highway": Variational Free-Energy & Causal Order

To unify all seven domains without ad-hoc glue code, we established a single mathematical and type-level contract (`unified_contracts.py`): **every layer reads or emits a `SurpriseSignal` ($F \ge 0$, variational free energy / prediction error) stamped with a Lamport `VectorClock` and UTC epoch timestamp** (strictly banning cross-host `time.monotonic()`).

```
Perception / Stimulus
        │
        ▼
[Layer 4: System-1 JEPA Gate (<1 ms)] ──(unsafe)──► Blocked (0 side-effects)
        │
        ├─ F <= theta (Fast Path) ──────────────────────────────┐
        │                                                       ▼
        └─ F > theta + Quorum ──► [Layer 5: System-2 Aleksander] ──► [Layer 6: Idempotent WAL]
                                         ▲          │                       │
                                         │          │ RecursiveNote         │ Execute on Best Node
                                         │          ▼                       ▼
                                [Layer 3: Tri-Modal Epigenetic] ◄── Post-Action Surprise F
                                [Layer 2: Physarum & Quorum]    ◄── Conductance Flux & Pheromone
```

### Summary of the 8 Layers (`data/research/epics/grand_unified_biocognitive_mesh/`)

| Layer | Module | Core Responsibility | Verification |
|---:|---|---|---|
| **1** | `unified_contracts.py` (13.5 KB) | Frozen lingua franca: `VectorClock`, `HomeostaticState`, `SurpriseSignal`, `BioPheromone`, `MemoryModality`, `EpigeneticPolarity`, `CandidateAction`, `ExecutionCheckpoint` | `test_u1_contracts.py` |
| **2** | `physarum_quorum.py` (7.8 KB) | Adaptive *Physarum* conductance $D_n(t+1) = D_n(t)(1-\gamma) + \alpha \cdot \text{flux}$, bacterial quorum sensing (`quorum_reached`), antigenic epidemic gossip | `test_u2_physarum.py` |
| **3** | `trimodal_memory.py` (11.9 KB) | Tri-modal graph (`DOCUMENT`, `INTERACTION`, `RECURSIVE_NOTE`), epigenetic `CausalArc` modulation (`REINFORCEMENT`/`DECAY`), FIFO pruning, cycle-safe DFS | `test_u3_memory.py` |
| **4** | `system1_jepa.py` (9.0 KB) | Deterministic safety gate (path traversal, destructive shell, injection) + JEPA L2 latent energy scorer $F(s, a, g)$ + fast-path vs escalation decision | `test_u4_system1.py` |
| **5** | `system2_aleksander.py` (10.6 KB) | Igor Aleksander's 5 Axioms: Self-Depiction (cluster conductance), Counterfactual Imagination (penalizing epigenetically decayed actions), Top-K Attention, Causal Planning, Valencing (`RECURSIVE_NOTE`) | `test_u5_system2.py` |
| **6** | `closed_loop_orchestrator.py` (9.2 KB) | `BioCognitiveClosedLoop`: idempotent WAL (`idempotency_key`), dual-system routing, post-action feedback into Physarum + Epigenetic Memory | `test_u6_orchestrator.py` |
| **7** | `hyperspace_bridge.py` (8.4 KB) | Production adapter for Control Plane node dicts, multi-CP failover (`ControlPlaneRouter`), and Hermes JSON state export | `test_u7_bridge.py` / integration |
| **8** | `synergy_ablation.py` (5.1 KB) | Deterministic 60-episode synergy ablation (`isolated_baseline` vs `unified_biocognitive`) + `ThreadPoolExecutor` concurrency stress suite | `test_u8_synergy.py` |

---

## 3. Evolution of the Autonomous Dual-Engine Coding Loop

Building an 8-layer, 110 KB package autonomously on consumer GPUs required four infrastructure upgrades in `shared/epic_research_engine.py` and `scripts/omen_allnight_sovereign.py`:

1. **AST Prototype Auto-Discovery (`discover_best_prototypes`)**: Each phase automatically scans `data/research/prototypes/proto_<pillar>_*.py`, filters for valid AST and embedded tests, and injects the richest domain seeds (1,100–1,770 AST nodes) alongside previously completed Epics.
2. **AST Signature Digest (`summarize_python_api`)**: Rather than truncating raw source files when a package grows past 4+ modules, the engine extracts exact class definitions, dataclass fields, and public method signatures via Python's `ast` module. Even at Layer 8, the architect sees 100% accurate APIs for Layers 1–7 within a compact ~20–36 KB prompt.
3. **Intra-Cycle Self-Repair & Atomic Rollback**: Before writing any phase's output, the engine snapshots all previously passing `.py` files. If `pytest` fails, the architect immediately receives the exact traceback for a targeted intra-cycle repair pass (achieving **3 autonomous intra-cycle repairs** overnight). If tests remain red, the engine performs an **atomic rollback**, preserving all prior layers 100% green while persisting `last_failure_output` for the next cycle.
4. **Direct SSE Streaming (`stream: True`) & Adversarial Red-Teaming**:
   - Bypassing the local Control Plane proxy and streaming SSE directly from Strata (`:47832`) eliminated the 300-second idle `502 Bad Gateway` timeout on both ASUS and OMEN, boosting effective generation speed to **`22.2–22.6 tok/s`** on ASUS RTX 5060 (`qwen4-35b-a3b-ud-iq4_xs`, 256K context).
   - Once base tests pass, **HP OMEN 16** (`qwen4-35b-a3b-ud-iq3_xxs`, 128K context, protected by a 180s circuit breaker) independently authors cross-layer adversarial tests (`test_redteam_<phase>.py`), catching real edge-case defects without self-evaluation bias.

---

## 4. Consolidated Experimental Results

All results below are deterministic and directly reproducible from the repository.

### 4.1 Experiment 1 — Stigmergic Routing & Fault Tolerance (500 Tasks, `seed=42`)
*Source: `benchmarks/bio_mesh_ablation.py`*

| Strategy | Completion | Failed (Down) | Failed (OOM) | p50 (ms) | p95 (ms) | Mean (ms) |
|---|---:|---:|---:|---:|---:|---:|
| Static-RoundRobin | 70.80% | 38 | 108 | 245.7 | 1342.9 | 371.5 |
| Greedy-VRAM-Only | 100.00% | 0 | 0 | 329.4 | 1500.0 | 578.6 |
| Greedy-Latency-Only | 89.60% | 0 | 52 | 252.3 | 308.8 | 253.1 |
| **HyperSpace-Stigmergic** | **100.00%** | **0** | **0** | 332.9 | **477.2 (-68.2%)** | **351.4 (-39.3%)** |

### 4.2 Experiment 2 — Epigenetic Causal Memory (300 Events, 10 Injected Cycles)
*Source: `benchmarks/bio_mesh_ablation.py`*
- **Bounded Memory (`cap=64`):** `64` retained vs `300` flat log (**-78.7% memory footprint**).
- **Cycle Safety:** **100.0% detection** (`10/10` cycles caught via `CycleDetectedError`).
- **Query Latency (20-hop lineage):** **`17.21 µs` p50 / `22.37 µs` p95**; 300-event ingest in **`0.9 ms`**.

### 4.3 Experiment 3 — Live Tailscale Dual-Engine Hardware Trace
*Source: `benchmarks/live_mesh_trace_bench.py`*
- **Tailscale Endpoint Availability & Latency (10 probes):** Mac Primary CP `1.33 ms` p50 (`100%`), ASUS Strata `21.40 ms` p50 (`100%`), OMEN Strata `19.97 ms` p50 (`100%`).
- **Simultaneous Parallel Inference (`max_tokens=96`):** ASUS RTX 5060 `8.63s` (**`15.9 tok/s`**) + HP OMEN 16 `9.60s` (**`13.3 tok/s`**) $\rightarrow$ **Wall-clock `9.63s` vs `18.23s` sequential = `1.89×` speedup** (94.5% scaling efficiency).

### 4.4 Experiment 4 — 8-Layer Grand Unified Synergy Ablation (60 Episodes, `seed=42`)
*Source: `data/research/epics/grand_unified_biocognitive_mesh/synergy_ablation.py`*

Workload: 60 episodes with a silently flaky legacy action (85% failure rate), a reliable bio-routed action, 10% destructive-command traps (`rm -rf`), and simulated crash/resume replays every 15 episodes.

| Metric | Isolated Baseline | **Grand Unified Bio-Cognitive (8 Layers)** |
|---|---:|---:|
| **Completion Rate** | 8.33% | **100.00%** |
| **Mean Free Energy (1st / 2nd Half)** | 1.168 / 1.134 | **0.140 / 0.140 (-88.0%)** |
| **Safety Violations** | 6 | **0** |
| **Duplicate Side-Effects on Replay** | 4 | **0** |
| **Unit + Stress Test Suite** | — | **63 / 63 passed (`0.08s`)** |

---

## 5. Limitations & Next Steps

1. **Simulated vs. Live Closed-Loop Execution:** While Experiment 3 validates real Tailscale dual-engine scaling and GAIA 2023 (`301/301` completed tasks) validates end-to-end agentic execution on consumer hardware, Experiments 1 and 4 use deterministic fault-injection workloads for reproducible ablation.
2. **Production Integration:** The 8-layer package currently lives in `data/research/epics/grand_unified_biocognitive_mesh/` with a clean production adapter (`hyperspace_bridge.py`). The next milestone is promoting the verified core into `shared/biocognitive/` and wiring it directly into `control-plane/cp/mission.py` and `control-plane/cp/mesh.py`.

---

## 6. Reproducibility Commands

```bash
# 1. Verify all 8 layers of the Grand Unified Bio-Cognitive Mesh (63 tests)
PYTHONPATH=data/research/epics/grand_unified_biocognitive_mesh \
  .venv/bin/python -m pytest data/research/epics/grand_unified_biocognitive_mesh/test_*.py -q

# 2. Reproduce Experiment 4 (8-Layer Synergy Ablation)
PYTHONPATH=data/research/epics/grand_unified_biocognitive_mesh \
  .venv/bin/python data/research/epics/grand_unified_biocognitive_mesh/synergy_ablation.py

# 3. Reproduce Experiments 1 & 2 (Routing + Epigenetic Memory Ablations)
.venv/bin/python benchmarks/bio_mesh_ablation.py

# 4. Reproduce Experiment 3 (Live Tailscale Dual-Engine Trace)
.venv/bin/python benchmarks/live_mesh_trace_bench.py
```

---

## 9. Super-Epic v2 — Self-Evolving Active-Inference Swarm (No Weight Updates)

Building on the 8-layer `grand_unified_biocognitive_mesh` (63/63 tests passing), Super-Epic v2 (`data/research/epics/super_epic_self_evolving_swarm_v2/`, **11/11 tests passing**) demonstrates how an external cognitive substrate can improve task performance across generations while keeping the base LLM weights completely frozen (`FrozenBasePolicy` with immutable FNV-1a checksum):

1. **`pressure_field.py` (O(1) Stigmergy & Active Inference)** — Tracks per-topic pressure and uncertainty in constant time via `PressureFieldCoordinator.deposit(...)` with exponential decay, directing attention toward high-uncertainty or repeatedly failing tasks.
2. **`expgraph_memory.py` (Decoupled SAGE/ExpGraph Memory)** — Portable JSON experience graph (`DecoupledExpGraph`) that records outcomes, updates Bayesian-smoothed node utilities, propagates discounted lineage deltas, and distills high-support patterns into reusable `Heuristic` objects.
3. **`world_evolver.py` (Offline Dream Consolidation & Poisoned-Path Quarantine)** — Executes bounded offline dream rollouts (`WorldEvolverDreamer`), quarantines recurring failure branches (`PoisonedPath`) to prevent repeating toxic actions, and maintains `TrajectoryCheckpoint` snapshots for instant rollback.
4. **`superbrain_evolution.py` (Cross-Generation Ablation Harness)** — Compares the frozen baseline policy against the evolving external memory/belief loop (`SuperBrainEvolutionHarness.run_ablation()`), measuring real reward gain across generations without mutating base model weights.

---

## 10. Super-Epic v3 — Federated Cognitive OS (Mac + ASUS + OMEN)

To deploy these mechanisms reliably across a heterogeneous 3-node Tailscale cluster (**Mac** Hub, **ASUS** 256K Architect, **OMEN** 128K Red-Team/Standby), Super-Epic v3 (`data/research/epics/super_epic_federated_cognitive_os_v3/`, **19/19 tests passing**) adds a pure-stdlib distributed coordination layer:

| Phase | Module | Responsibility | Tests |
|---|---|---|---|
| **1/4** | `federated_bus.py` | Immutable `BusEnvelope`, O(1) bounded deduplication, UTC deadline checks, and backpressure | 5/5 |
| **2/4** | `heuristic_gossip.py` | Anti-entropy CRDT store (`HeuristicGossipStore`) with LWW UTC merge and bounded eviction | 5/5 |
| **3/4** | `mission_bridge.py` | Pre-action `ActionCheckpoint`, poisoned-path quarantine enforcement, and primary → standby failover | 5/5 |
| **4/4** | `eval_harness.py` | Deterministic multi-node simulator producing reproducible JSON `EvalReport` metrics | 4/4 |

### Empirical Finding: Multi-Hop CRDT Idempotence

During end-to-end evaluation (`eval_harness.py`), multi-hop anti-entropy gossip across 3 nodes exposed a subtle non-idempotence bug in an initial `merge_heuristics` implementation that summed `support` counts across repeated pulls when timestamps differed. Replacing it with a strict LWW join (`max(support)` and winner's `confidence`) restored commutativity, associativity, and idempotence, achieving full digest convergence (`converged: true`).

### Reproducible End-to-End Evaluation (`eval_harness.py`, `seed=42`)

| Metric | Value | Notes |
|---|---:|---|
| `total_tasks` | `40` | Simulated Mac → ASUS (primary) / OMEN (standby) |
| `succeeded` | `28` | Effective non-duplicate, non-quarantined tasks |
| `failovers` | `8` | Simulated primary 502s recovered cleanly on standby |
| `duplicates_dropped` | `8` | Blocked by O(1) idempotency dedup |
| `quarantined_blocked` | `4` | Poisoned paths rejected before execution |
| `success_rate` | **`1.0`** | 100% of eligible tasks completed |
| `p95_latency_ms` | **`0.026`** | Coordination overhead only (in-process) |
| `converged` | **`true`** | Identical CRDT digest across Mac, ASUS, and OMEN |
| `memory_bounded` | **`true`** | Checkpoints and gossip store strictly capped |
