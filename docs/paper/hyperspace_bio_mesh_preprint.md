<!-- SPDX-License-Identifier: Apache-2.0 -->
# Bio-Inspired Stigmergic Routing and Epigenetic Causal Memory for Heterogeneous Consumer LLM Meshes

**Authors:** Alberto (opodark) & HyperSpace Sovereign Research Lab  
**Target Venues:** arXiv (`cs.MA`, `cs.DC`, `cs.AI`) / Multi-Agent Systems & Edge AI Workshops  
**Repository & Artifacts:** `https://github.com/opodark/hyperspace-agi-1.05` (Apache-2.0)  
**Draft Version:** 0.1 — December 2026

---

## Abstract

Deploying autonomous Large Language Model (LLM) agent swarms outside hyperscale data centers requires orchestrating heterogeneous, intermittent consumer hardware—such as Apple Silicon laptops, mobile GPUs, and edge nodes connected over overlay networks (e.g., Tailscale)—under strict single-slot concurrency, asymmetric VRAM budgets, and frequent disconnections or host sleep events. Classical centralized orchestrators assume stable, homogeneous workers and suffer from head-of-line blocking, Out-Of-Memory (OOM) failures, or unbounded memory growth when operating in consumer environments.

We present **HyperSpace Bio-Mesh**, a sovereign multi-agent runtime combining three bio-inspired mechanisms: (1) a **Stigmergic VRAM-Latency Router** using UTC-safe exponentially decaying pheromone traces, causal vector clocks, and deterministic failover; (2) an **Epigenetic Causal Memory** layer providing bounded-memory episodic storage, reinforcement/attenuation weighting, and cycle-safe lineage queries; and (3) a **Fail-Closed Control Plane Standby & Adversarial Dual-Engine R&D Loop** pairing a primary high-context architect node with an independent red-team reviewer node.

In reproducible fault-injection ablation experiments (500 heterogeneous tasks across 4 consumer-grade nodes with injected node outages and congestion spikes), HyperSpace-Stigmergic achieves **100.0% task completion (0 OOM, 0 downed-node failures)** while reducing **p95 latency by 68.2%** (`477.2 ms` vs. `1500.0 ms`) and **mean latency by 39.3%** (`351.4 ms` vs. `578.6 ms`) compared to Greedy-VRAM-Only routing, and outperforming Static Round-Robin (`70.8%` completion) and Greedy-Latency-Only (`89.6%` completion, 52 OOMs). On causal memory workloads (300 episodic events, 10 injected causal cycles), Epigenetic Causal Memory enforces a **78.7% memory reduction** (`64` vs. `300` retained events), **100.0% cycle detection**, and **17.2 µs p50 / 22.4 µs p95** 20-hop lineage retrieval. All code, unit/stress tests (53/53 passing), and benchmark scripts are released openly under Apache-2.0.

**Keywords:** Multi-Agent Systems, Bio-Inspired Computing, Stigmergy, Causal Memory, Edge LLM Orchestration, Fault Tolerance.

---

## 1. Introduction

Modern agentic frameworks (e.g., LangGraph, CrewAI, AutoGen) focus primarily on prompt-level orchestration and cloud APIs. However, a growing class of privacy-sensitive, sovereign AI deployments runs **quantized open-weights LLMs** (e.g., 35B MoE models at IQ3/IQ4 quantization) directly on personal consumer clusters: a laptop hub (e.g., Apple Silicon Mac), one or more Windows GPU laptops (e.g., NVIDIA RTX 5060 / OMEN 16), and mobile or browser leaf nodes connected via a private mesh VPN (Tailscale).

Operating an agent swarm on such hardware exposes four systemic failure modes rarely addressed by cloud-first orchestrators:
1. **Single-Slot Contention & Asymmetric VRAM:** Local inference engines (e.g., Strata / llama.cpp) process one active slot efficiently; naïve concurrency queues requests and triggers HTTP 502/504 timeouts, while VRAM-unaware routing causes OOM failures on smaller nodes.
2. **Intermittent Availability & Control Plane Single Point of Failure:** Consumer laptops sleep, reboot, or drop Wi-Fi. Without automatic Control Plane standby failover, worker nodes become orphaned.
3. **Unbounded Episodic Memory & Causal Cycles:** Long-running autonomous R&D loops accumulate thousands of episodic logs; without bounded pruning and cycle detection, memory grows linearly $O(N)$ and lineage traversals risk infinite recursion.
4. **Self-Evaluation Blind Spots:** When the same model generates code and writes its own unit tests, trivial or toy implementations pass static checks unless challenged by an independent reviewer or fail-closed gate.

To address these challenges, we draw from **biological self-organization**—specifically *stigmergy* (indirect coordination through decaying environmental traces), *Physarum* conductance adaptation, and *epigenetic* modulation of causal memory—and formalize them into deterministic, testable, stdlib-only software modules.

---

## 2. Related Work

- **Agentic Orchestration Frameworks:** LangGraph formalizes explicit typed state graphs and checkpointing; CrewAI separates open Crews from deterministic Flows; AutoGen explores distributed actor runtimes. HyperSpace complements these paradigms at the **infrastructure and memory substrate layer**, targeting heterogeneous consumer hardware rather than homogeneous cloud endpoints.
- **Bio-Inspired Distributed Systems:** Ant Colony Optimization (ACO), digital pheromone fields, and *Physarum polycephalum* network models have been extensively studied in MANETs, robotics, and swarm routing. Our contribution adapts stigmergic decay and causal vector clocks specifically to **LLM inference routing** (jointly optimizing VRAM feasibility, congestion, and failover) and pairs it with **epigenetic causal graphs** for agent memory.

---

## 3. System Architecture & Bio-Inspired Mechanisms

### 3.1 Heterogeneous Mesh & Failover Topology
HyperSpace operates as a sovereign mesh over Tailscale:
- **Primary Hub (Mac Apple Silicon):** Hosts the primary Control Plane (`:8085`), Registry (`:8086`), and R&D coordinator.
- **High-Throughput GPU Node (ASUS V16, RTX 5060, 256k context):** Serves `qwen4-35b-a3b-ud-iq4_xs` via Strata (`:47832`) and runs a **Standby Control Plane** (`control-plane/cp/failover.py`) backed by `PocketHubGuard` (`shared/pocket_hub_guard.py`) with mirrored memory. If the primary Mac fails 3 consecutive `/health` probes (~30s), ASUS automatically promotes to `active_failover` and demotes cleanly upon primary recovery.
- **Secondary GPU Node (HP OMEN 16):** Serves `qwen4-35b-a3b-ud-iq3_xxs` via Strata (`:47832`) for parallel distillation, independent code review, and adversarial red-teaming, protected by a 180s circuit breaker to avoid invading the primary node's single inference slot on transient errors.

### 3.2 Stigmergic VRAM-Latency Router (`mesh_stigmergic_router`)
Nodes deposit immutable `PheromoneTrace` records carrying a `SignalType`, `source_node`, UTC timestamp $t_0$ (avoiding cross-host `time.monotonic()` skew), `VectorClock`, initial strength $s_0$, and decay rate $\lambda \ge 0$. At query time $t$, the effective strength of a trace decays exponentially:

$$s(t) = s_0 \cdot e^{-\lambda \cdot \max(0,\, t - t_0)}$$

Traces whose strength falls below a residual threshold are pruned, and the store is strictly bounded (`max_pheromones`) to prevent memory leaks. For each healthy candidate node $n$ satisfying the task's VRAM requirement ($V_n \ge V_{\text{req}}$) and `status != DOWN`, the perceived congestion $\bar{s}_n$ is computed as the mean effective strength of active `INFO` traces on $n$. The router deterministically selects:

$$n^* = \arg\max_{n \in \mathcal{C}_{\text{alive}}} \frac{V_n}{1 + \bar{s}_n}$$

with deterministic lexicographical tie-breaking and explicit `FailoverError` signaling when no healthy candidates remain.

### 3.3 Epigenetic Causal Memory (`epigenetic_causal_memory`)
Rather than storing flat, unbounded logs, episodic events are linked via directed `CausalArc(cause_id, effect_id, base_weight)` records. Agents attach `EpigeneticAnnotation` marks (`REINFORCEMENT`, `ATTENUATION`, `ANNOTATION`) that modulate effective arc weights over logical ticks $\Delta \tau$:
- **Bounded Event Log:** Enforces a strict `max_events` cap with FIFO pruning and deduplication.
- **Cycle-Safe Lineage Traversal:** `trace_lineage(effect_id, max_depth)` performs depth-bounded DFS with active-path cycle detection, raising `CycleDetectedError` on cycles and `MaxDepthExceededError` when exceeding `max_depth`.

### 3.4 Adversarial Dual-Engine R&D Loop (`shared/epic_research_engine.py`)
To avoid toy single-file prototypes, autonomous R&D executes multi-phase **Epics** (`architecture_contracts` → `core_engine` → `integration_bridge` → `hardening_and_benchmark`) grounded in real repository files. On each phase, the primary architect (ASUS) generates multi-file modules and unit tests; failed phases inject the exact pytest traceback into the next iteration (`last_failure_output`). Once base tests pass, the secondary engine (OMEN) performs adversarial red-teaming (`test_redteam_<phase>.py`), and any exposed defects trigger a targeted repair pass. Automatic promotion to `shared/` is guarded by a **fail-closed** review gate (`require_review_approval=True`).

---

## 4. Experimental Evaluation

All experiments are fully deterministic (`seed=42`) and reproducible via `python benchmarks/bio_mesh_ablation.py`.

### 4.1 Experiment 1: Heterogeneous Cluster Routing & Fault Tolerance
We simulate 500 heterogeneous tasks (`req_vram` $\in \{2, 6, 12\}$ GB) across 4 consumer nodes (`asus-5060` 16 GB, `mac-m5` 16 GB, `omen-16` 8 GB, `web-node` 4 GB) with injected node outages (`omen-16` down at steps 120–220; `mac-m5` down at steps 380–430) and load spikes (`mac-m5` at steps 60–110; `asus-5060` at steps 250–360).

| Strategy | Completion (%) | Failed (Node Down) | Failed (OOM) | p50 Latency (ms) | p95 Latency (ms) | Mean Latency (ms) |
|---|---:|---:|---:|---:|---:|---:|
| **Static-RoundRobin** | 70.80% | 38 | 108 | 245.7 | 1342.9 | 371.5 |
| **Greedy-VRAM-Only** | 100.00% | 0 | 0 | 329.4 | 1500.0 | 578.6 |
| **Greedy-Latency-Only** | 89.60% | 0 | 52 | 252.3 | 308.8 | 253.1 |
| **HyperSpace-Stigmergic** | **100.00%** | **0** | **0** | 332.9 | **477.2** | **351.4** |

**Key Findings:**
- `Static-RoundRobin` fails on 29.2% of tasks due to downed nodes and VRAM mismatches.
- `Greedy-Latency-Only` achieves low latency on small tasks but suffers 52 OOM failures (10.4% failure rate).
- `Greedy-VRAM-Only` avoids OOMs but saturates the largest node during spikes (`p95 = 1500.0 ms`).
- **HyperSpace-Stigmergic** achieves **100.0% completion** while cutting **p95 latency by 68.2%** and **mean latency by 39.3%** vs. `Greedy-VRAM-Only`.

### 4.2 Experiment 2: Epigenetic Causal Memory vs. Flat Unbounded Log
We ingest 300 episodic marks across a 20-hop causal chain (`max_events=64`), execute 100 lineage queries, and inject 10 causal cycles.

| Metric | Flat Unbounded Log | HyperSpace Epigenetic Causal Memory |
|---|---:|---:|
| Retained Events (`cap=64`) | 300 | **64** (**-78.7%**) |
| Cycle Detection (10 injected) | 0% (infinite loop risk) | **100.0%** (`10/10`) |
| 20-Hop Lineage Query p50 / p95 | N/A | **17.21 µs / 22.37 µs** |
| 300-Event Ingest Time | — | **0.9 ms** |

### 4.3 Real-World Sovereign Benchmark Context (GAIA 2023)
Beyond synthetic ablations, the HyperSpace dual-engine consumer cluster completed **301 / 301** tasks on the official GAIA 2023 test split (L1: 93/93, L2: 159/159, L3: 49/49, 0 empty answers) using quantized local models (Qwen4-35B-A3B / Flint 1.1) with headless Playwright and local Whisper tooling, demonstrating practical end-to-end viability on consumer hardware.

---

## 5. Limitations, Reproducibility & Safety Boundaries

- **Simulated vs. Live Network Variance:** Experiment 1 uses a deterministic fault-injection simulator to guarantee fair apples-to-apples comparison across strategies; future work will add live multi-hour Tailscale traces across Mac/ASUS/OMEN.
- **Quantized Model Constraints:** Local IQ3/IQ4 models remain slower and less accurate than frontier cloud models on complex multi-hop reasoning; our architecture mitigates this via parallel dual-engine execution and strict fail-closed verification gates.
- **Reproducibility:**
  ```bash
  # Unit & stress suites for both bio-inspired packages (53 tests)
  PYTHONPATH=data/research/epics/mesh_stigmergic_router .venv/bin/python -m pytest data/research/epics/mesh_stigmergic_router/test_*.py -q
  PYTHONPATH=data/research/epics/epigenetic_causal_memory .venv/bin/python -m pytest data/research/epics/epigenetic_causal_memory/test_*.py -q

  # Reproducible ablation study (generates JSON + Markdown tables)
  .venv/bin/python benchmarks/bio_mesh_ablation.py
  ```

---

## 6. Conclusion & Future Work

We demonstrated that bio-inspired stigmergic routing and epigenetic causal memory provide measurable, reproducible improvements in fault tolerance, tail latency, and memory boundedness for sovereign LLM clusters on consumer hardware. Future work includes integrating both packages directly into the production `control-plane/cp/mesh.py` and Hermes memory pipeline, running live multi-day Tailscale fault benchmarks, and expanding the Epic backlog to Mission Control idempotent checkpoints.

---

## References (Skeleton for LaTeX / BibTeX)
1. Dorigo, M., & Stützle, T. (2004). *Ant Colony Optimization*. MIT Press.
2. Tero, A., et al. (2010). *Rules for biologically inspired adaptive network design* (*Physarum polycephalum*). Science, 327(5964), 439–442.
3. Lamport, L. (1978). *Time, clocks, and the ordering of events in a distributed system*. Communications of the ACM, 21(7), 558–565.
4. Mialon, G., et al. (2023). *GAIA: a benchmark for General AI Assistants*. arXiv:2311.12983.
5. LangChain (2025). *LangGraph: Stateful Multi-Actor LLM Applications*.
6. Wu, Q., et al. (2023). *AutoGen: Enabling Next-Gen LLM Applications via Multi-Agent Conversation*. arXiv:2308.08155.
