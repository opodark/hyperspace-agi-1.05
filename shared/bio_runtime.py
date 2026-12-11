#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""
shared/bio_runtime.py — Unified Production Substrate for HyperSpace R&D Biomimetic Organs.

Bridges validated R&D Sovereign Lab modules from `shared/` into the live runtime:
- Branch A (Vascular 00MESH Routing & Homeostasis):
  * PhysarumMesh / PhysarumLink (`shared/physarum_link.py`) — adaptive hyphal conductivity
  * AdaptiveMeshCircuitBreaker (`shared/adaptive_mesh_circuit_breaker.py`) — fail-fast isolation
  * InferenceLatencyPIDController (`shared/inference_latency_pid.py`) — latency homeostasis
- Branch B (Symbiotic Metabolism & Scheduler):
  * SymbioticResourceThief (`shared/thief_phase.py`) — Probe -> Lease -> Yield cycle stealing
  * QuorumSensor (`shared/physarum_link.py`) — bacterial quorum gate for heavy phenotypes
  * WorkStealingDAGScheduler (`shared/work_stealing_dag_scheduler.py`) — balanced wave dispatch
- Branch C (Epigenetic & Synaptic Memory Plasticity):
  * EpigeneticRegistry (`shared/epigenetic_mark.py`) — methylation/acetylation/phosphorylation
  * SynapticDecayScheduler (`shared/synaptic_decay_scheduler.py`) — Hebbian decay with hub protection
  * StigmergicMeshSwarm (`shared/stigmergic_mesh_swarm.py`) — pheromone trails & vector clock consensus

Controlled by `HYPERSPACE_BIOMESH_ENABLED` (default: `true`). Thread-safe, stdlib-only.
"""

from __future__ import annotations

import os
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

from shared.adaptive_mesh_circuit_breaker import AdaptiveMeshCircuitBreaker
from shared.epigenetic_mark import EpigeneticMark, EpigeneticRegistry
from shared.inference_latency_pid import InferenceLatencyPIDController
from shared.physarum_link import (
    LATENCY_PRUNE_CEILING,
    QUORUM_THRESHOLD,
    PhysarumLink,
    PhysarumMesh,
    QuorumSensor,
)
from shared.stigmergic_mesh_swarm import StigmergicMeshSwarm
from shared.synaptic_decay_scheduler import DEFAULT_DECAY_RATE, SynapticDecayScheduler
from shared.thief_phase import HostVitalSign, ParasiticLease, SymbioticResourceThief
from shared.work_stealing_dag_scheduler import DAG, Task, Worker, WorkStealingDAGScheduler


def biomesh_enabled() -> bool:
    """Return True when the biomimetic production runtime is active."""
    val = os.getenv("HYPERSPACE_BIOMESH_ENABLED", "true").strip().lower()
    return val not in {"0", "false", "no", "off"}


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)) or default)
    except (TypeError, ValueError):
        return default


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, str(default)) or default)
    except (TypeError, ValueError):
        return default


# =====================================================================
# BRANCH A: Vascular 00MESH Routing & Latency Homeostasis
# =====================================================================

class VascularMeshGovernor:
    """Integrates Physarum hyphae, Circuit Breakers, and PID latency controllers."""

    SOURCE_HUB = "cp"

    def __init__(
        self,
        *,
        fail_thresh: Optional[int] = None,
        recov_timeout: Optional[float] = None,
        target_latency_s: Optional[float] = None,
    ) -> None:
        self._lock = threading.RLock()
        self.fail_thresh = max(1, fail_thresh if fail_thresh is not None else _env_int("BIOMESH_CB_FAIL_THRESHOLD", 3))
        self.recov_timeout = max(0.5, recov_timeout if recov_timeout is not None else _env_float("BIOMESH_CB_RECOVERY_S", 15.0))
        self.target_latency_s = max(1.0, target_latency_s if target_latency_s is not None else _env_float("BIOMESH_TARGET_LATENCY_S", 25.0))

        self.physarum = PhysarumMesh()
        self._breakers: Dict[str, AdaptiveMeshCircuitBreaker] = {}
        self._pids: Dict[str, InferenceLatencyPIDController] = {}
        self._stats: Dict[str, int] = {
            "routed_success": 0,
            "routed_failures": 0,
            "routed_busy": 0,
            "breaker_open_skips": 0,
            "survival_probes": 0,
            "hyphae_pruned": 0,
        }
        self._last_errors: Dict[str, str] = {}

    def _ensure_organ_unlocked(self, node_id: str, initial_latency_ms: float = 25.0) -> Tuple[PhysarumLink, AdaptiveMeshCircuitBreaker, InferenceLatencyPIDController]:
        key = (self.SOURCE_HUB, node_id)
        if key not in self.physarum.links:
            self.physarum.add_link(self.SOURCE_HUB, node_id, latency_ms=max(1.0, float(initial_latency_ms)))
        link = self.physarum.links[key]

        if node_id not in self._breakers:
            self._breakers[node_id] = AdaptiveMeshCircuitBreaker(
                name=f"biomesh:{node_id}",
                fail_thresh=self.fail_thresh,
                recov_timeout=self.recov_timeout,
            )
        breaker = self._breakers[node_id]

        if node_id not in self._pids:
            self._pids[node_id] = InferenceLatencyPIDController(
                target_latency_s=self.target_latency_s,
                min_output=0.35,
                max_output=1.65,
            )
        pid = self._pids[node_id]
        return link, breaker, pid

    def vascular_multiplier(self, node_id: str) -> float:
        """Combined hyphal conductivity + PID homeostasis affinity factor in [0.15, 2.5]."""
        if not node_id or not biomesh_enabled():
            return 1.0
        with self._lock:
            link, breaker, pid = self._ensure_organ_unlocked(node_id)
            if not breaker.is_available():
                return 0.05
            # Baseline conductivity is 1.0 (range ~[0.1, 10.0]); normalize gently around 1.0
            cond_norm = 0.65 + 0.35 * min(link.conductivity, 4.0)
            # Half-open probe gets slightly conservative weight until verified
            probe_penalty = 0.75 if breaker.state_name == "HALF_OPEN" else 1.0
            raw = cond_norm * pid.last_adjustment * probe_penalty
            return round(max(0.15, min(2.5, raw)), 4)

    def recommended_token_scale(self, node_id: str) -> float:
        """Return PID-derived scaling factor (1.0 nominal, <1.0 under latency pressure)."""
        if not node_id or not biomesh_enabled():
            return 1.0
        with self._lock:
            _link, _breaker, pid = self._ensure_organ_unlocked(node_id)
            return round(float(pid.last_adjustment), 4)

    def is_node_available(self, node_id: str) -> bool:
        """True if node's circuit breaker allows requests (CLOSED or HALF_OPEN)."""
        if not node_id or not biomesh_enabled():
            return True
        with self._lock:
            _link, breaker, _pid = self._ensure_organ_unlocked(node_id)
            return breaker.is_available()

    def filter_and_rank_candidates(
        self,
        candidates: List[Dict[str, Any]],
        base_scores: Optional[Dict[str, float]] = None,
        pinned_node_id: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Filter out OPEN circuit-breaker nodes (with survival fallback) and rank by vascular affinity."""
        if not candidates or not biomesh_enabled():
            return list(candidates or [])

        base_scores = base_scores or {}
        with self._lock:
            available: List[Tuple[float, int, Dict[str, Any]]] = []
            blocked: List[Tuple[float, int, Dict[str, Any]]] = []

            for idx, cand in enumerate(candidates):
                nid = str(cand.get("node_id") or "").strip()
                if not nid:
                    available.append((0.0, -idx, cand))
                    continue
                link, breaker, pid = self._ensure_organ_unlocked(nid)
                # Rank fallback order preserves incoming score order if base_scores omitted
                base = float(base_scores.get(nid, max(0.1, 1.0 - idx * 0.08)))
                mult = self.vascular_multiplier(nid)
                effective_score = round(base * mult, 6)
                enriched = {
                    **cand,
                    "_bio_score": effective_score,
                    "_bio_conductivity": round(link.conductivity, 4),
                    "_bio_pid_scale": round(pid.last_adjustment, 4),
                    "_bio_breaker": breaker.state_name,
                }
                if breaker.is_available():
                    available.append((effective_score, -idx, enriched))
                else:
                    self._stats["breaker_open_skips"] += 1
                    last_fail_ts = breaker.last_fail or 0.0
                    # Older failure = better candidate for survival probe
                    blocked.append((-last_fail_ts, -idx, enriched))

            if available:
                available.sort(key=lambda item: (item[0], item[1]), reverse=True)
                ranked = [item[2] for item in available]
            else:
                # Biological survival reflex: never leave 0 candidates if every breaker tripped;
                # probe the oldest-failed node first so recovery doesn't deadlock.
                self._stats["survival_probes"] += 1
                blocked.sort(key=lambda item: (item[0], item[1]), reverse=True)
                ranked = [item[2] for item in blocked[:1]]

            if pinned_node_id:
                pinned = next((n for n in ranked if n.get("node_id") == pinned_node_id), None)
                if pinned is not None:
                    ranked = [pinned] + [n for n in ranked if n is not pinned]
            return ranked

    def record_outcome(
        self,
        node_id: str,
        *,
        ok: bool,
        latency_s: float = 0.0,
        busy: bool = False,
        error: str = "",
    ) -> Dict[str, Any]:
        """Feed real request outcome back into Physarum, CircuitBreaker, and PID."""
        if not node_id:
            return {"ok": ok}
        elapsed_s = max(0.001, float(latency_s or 0.001))
        elapsed_ms = elapsed_s * 1000.0

        with self._lock:
            link, breaker, pid = self._ensure_organ_unlocked(node_id, initial_latency_ms=elapsed_ms)
            # Exponential moving average on observed latency
            link.latency_ms = round(0.6 * link.latency_ms + 0.4 * elapsed_ms, 2)

            if ok:
                self._stats["routed_success"] += 1
                with breaker._lock:
                    breaker._on_success()
                pid_factor = pid.compute(elapsed_s)
                # Fast responses generate higher flux reinforcement
                flux = max(0.5, min(5.0, self.target_latency_s / max(0.25, elapsed_s)))
                pruned = self.physarum.tick({(self.SOURCE_HUB, node_id): flux})
                self._stats["hyphae_pruned"] += len(pruned)
                # Re-ensure link exists after tick
                link, _, _ = self._ensure_organ_unlocked(node_id, initial_latency_ms=link.latency_ms)
                self._last_errors.pop(node_id, None)
            elif busy:
                # NodeBusyError (503 queue full): decay hypha & contract PID without hard-opening breaker immediately
                self._stats["routed_busy"] += 1
                link.decay()
                pid_factor = pid.compute(max(elapsed_s, self.target_latency_s * 1.35))
                if error:
                    self._last_errors[node_id] = str(error)[:200]
            else:
                # Hard transport / 502 / model error: trip circuit breaker failure counter & decay hypha strongly
                self._stats["routed_failures"] += 1
                with breaker._lock:
                    breaker._on_failure()
                link.decay()
                link.decay()
                link.latency_ms = max(link.latency_ms, LATENCY_PRUNE_CEILING + 50.0)
                pid_factor = pid.compute(max(elapsed_s, self.target_latency_s * 2.0))
                if link.should_prune():
                    # Prune and regenerate as thin nascent capillary (min conductivity 0.25)
                    self.physarum.links.pop((self.SOURCE_HUB, node_id), None)
                    self._stats["hyphae_pruned"] += 1
                    link, _, _ = self._ensure_organ_unlocked(node_id, initial_latency_ms=elapsed_ms)
                    link.conductivity = 0.25
                if error:
                    self._last_errors[node_id] = str(error)[:200]

            return {
                "node_id": node_id,
                "breaker_state": breaker.state_name,
                "failures": breaker.failures,
                "conductivity": round(link.conductivity, 4),
                "latency_ms": round(link.latency_ms, 2),
                "pid_scale": round(pid_factor, 4),
            }

    def snapshot(self) -> Dict[str, Any]:
        """Read-only JSON telemetry of all vascular organs."""
        with self._lock:
            nodes_view: Dict[str, Any] = {}
            all_ids = sorted(set(self._breakers.keys()) | {dst for (_src, dst) in self.physarum.links.keys()})
            for nid in all_ids:
                link, breaker, pid = self._ensure_organ_unlocked(nid)
                nodes_view[nid] = {
                    "breaker_state": breaker.state_name,
                    "failures": breaker.failures,
                    "conductivity": round(link.conductivity, 4),
                    "latency_ms": round(link.latency_ms, 2),
                    "last_flow": round(link.flow, 4),
                    "pid_scale": round(pid.last_adjustment, 4),
                    "vascular_multiplier": self.vascular_multiplier(nid),
                    "last_error": self._last_errors.get(nid, ""),
                }
            return {
                "enabled": biomesh_enabled(),
                "effective_bandwidth": round(self.physarum.effective_bandwidth(), 4),
                "config": {
                    "cb_fail_threshold": self.fail_thresh,
                    "cb_recovery_s": self.recov_timeout,
                    "target_latency_s": self.target_latency_s,
                },
                "stats": dict(self._stats),
                "nodes": nodes_view,
            }


# =====================================================================
# BRANCH B: Symbiotic Metabolism, Quorum Sensing & Work-Stealing DAG
# =====================================================================

class SymbioticMetabolismGovernor:
    """Integrates SymbioticResourceThief, QuorumSensor, and WorkStealingDAGScheduler."""

    def __init__(self, *, quorum_threshold: Optional[float] = None) -> None:
        self._lock = threading.RLock()
        q_thresh = quorum_threshold if quorum_threshold is not None else _env_float("BIOMESH_QUORUM_THRESHOLD", QUORUM_THRESHOLD)
        self.quorum_threshold = max(0.1, min(0.95, q_thresh))
        self.quorum = QuorumSensor(threshold=self.quorum_threshold)
        self.thief = SymbioticResourceThief()
        self._last_foreground_ts: float = 0.0
        self._active_mission_leases: Dict[str, List[str]] = {}
        self._stats: Dict[str, int] = {
            "leases_acquired": 0,
            "leases_yielded": 0,
            "leases_reclaimed_saturation": 0,
            "leases_reclaimed_foreground": 0,
            "work_steal_events": 0,
            "quorum_checks_passed": 0,
            "quorum_checks_blocked": 0,
        }

    def update_host_vitals(self, nodes: List[Dict[str, Any]]) -> List[str]:
        """Refresh host vital signs from active mesh nodes, update quorum density, and reclaim saturated leases."""
        with self._lock:
            # Reset quorum signals to reflect current instantaneous metabolic density
            self.quorum = QuorumSensor(threshold=self.quorum_threshold)
            idle_ratios: Dict[str, float] = {}

            for n in nodes or []:
                if not isinstance(n, dict):
                    continue
                nid = str(n.get("node_id") or "").strip()
                if not nid or n.get("is_web_node") or str(n.get("endpoint") or "").startswith("browser://"):
                    continue
                status = str(n.get("status") or "active").lower()
                if status != "active":
                    continue

                ram_gb = float(n.get("system_ram_gb") or 0.0)
                vram_gb = float(n.get("vram_gb") or 0.0)
                capacity_cycles = max(100.0, (ram_gb * 20.0) + (vram_gb * 40.0) or 400.0)

                degraded = bool(n.get("degraded"))
                sat = float(n.get("saturation") or 0.0)
                active_reqs = int(n.get("active_requests") or 0)
                queued_reqs = int(n.get("queued_requests") or 0)
                cap_slots = max(1, int(n.get("capacity") or n.get("max_concurrent") or 1))

                computed_load = max(sat, min(1.0, (active_reqs + queued_reqs) / float(cap_slots)))
                idle_ratio = 0.0 if degraded else round(max(0.0, 1.0 - computed_load), 4)
                latency_ms = float(n.get("latency_ms") or 25.0)

                self.thief.register_host(
                    HostVitalSign(
                        node_id=nid,
                        capacity_cycles=capacity_cycles,
                        idle_ratio=idle_ratio,
                        latency_ms=latency_ms,
                        saturation_threshold=0.85,
                    )
                )
                idle_ratios[nid] = idle_ratio
                # Secrete autoinducer proportional to idle ratio (healthy idle hosts raise quorum concentration)
                if idle_ratio > 0.05:
                    self.quorum.secrete(nid, amount=idle_ratio * 2.0)
                else:
                    # Busy node secretes minimal baseline so density drops below quorum
                    self.quorum.secrete(nid, amount=0.05)

            revoked = self.thief.reclaim_saturated(idle_ratios)
            if revoked:
                self._stats["leases_reclaimed_saturation"] += len(revoked)
                for m_leases in self._active_mission_leases.values():
                    for lid in revoked:
                        if lid in m_leases:
                            m_leases.remove(lid)
            return revoked

    def notify_foreground_activity(self, saturated_node_id: Optional[str] = None) -> List[str]:
        """Immediate symbiotic reflex: yield parasitic background leases when foreground user load arrives."""
        with self._lock:
            self._last_foreground_ts = time.time()
            revoked: List[str] = []
            for lid, lease in list(self.thief._leases.items()):
                if saturated_node_id is None or lease.target_host == saturated_node_id:
                    if self.thief.yield_lease(lid):
                        revoked.append(lid)
            if revoked:
                self._stats["leases_reclaimed_foreground"] += len(revoked)
                for m_leases in self._active_mission_leases.values():
                    for lid in revoked:
                        if lid in m_leases:
                            m_leases.remove(lid)
            return revoked

    def check_heavy_quorum(self, task_name: str = "heavy_phenotype", foreground_pause_s: float = 0.0) -> Dict[str, Any]:
        """Bacterial quorum gate before starting heavy autonomous tasks (background missions, dreams, deep replans)."""
        if not biomesh_enabled():
            return {"allowed": True, "reason": "biomesh_disabled", "density": 1.0, "threshold": self.quorum_threshold, "viable_hosts": []}

        with self._lock:
            if foreground_pause_s > 0 and (time.time() - self._last_foreground_ts) < foreground_pause_s:
                self._stats["quorum_checks_blocked"] += 1
                return {
                    "allowed": False,
                    "reason": "foreground_activity_yielding",
                    "density": round(self.quorum.density(), 4),
                    "threshold": self.quorum_threshold,
                    "viable_hosts": [],
                }

            viable = self.thief.probe_hosts("__scheduler__")
            # If no hosts have been registered yet (standalone local mode), allow execution cleanly
            if not self.thief._hosts:
                return {
                    "allowed": True,
                    "reason": "standalone_no_hosts_registered",
                    "density": 1.0,
                    "threshold": self.quorum_threshold,
                    "viable_hosts": [],
                }

            density = round(self.quorum.density(), 4)
            allowed = bool(self.quorum.heavy_task_gate(task_name) and len(viable) > 0)
            if allowed:
                self._stats["quorum_checks_passed"] += 1
            else:
                self._stats["quorum_checks_blocked"] += 1
            return {
                "allowed": allowed,
                "reason": "quorum_reached" if allowed else "quorum_below_threshold",
                "density": density,
                "threshold": self.quorum_threshold,
                "viable_hosts": viable,
            }

    def plan_wave_dispatch(
        self,
        mission_id: str,
        ready_tasks: List[Dict[str, Any]],
        max_concurrency: int,
        all_tasks: Optional[List[Dict[str, Any]]] = None,
        consumer_id: str = "mission-control",
    ) -> Tuple[List[Dict[str, Any]], List[str]]:
        """Schedule a wave of ready tasks using WorkStealingDAGScheduler + SymbioticResourceThief leases.

        Returns `(selected_tasks_in_dispatch_order, acquired_lease_ids)`.
        """
        max_c = max(1, int(max_concurrency or 1))
        if not ready_tasks:
            return [], []
        if not biomesh_enabled():
            return list(ready_tasks[:max_c]), []

        with self._lock:
            # 1. Prioritize tasks with highest downstream fan-out in the mission DAG, then run WorkStealingDAGScheduler
            downstream_fanout: Dict[str, int] = {}
            for t in (all_tasks or ready_tasks):
                if isinstance(t, dict):
                    for dep in (t.get("dependencies") or []):
                        downstream_fanout[dep] = downstream_fanout.get(dep, 0) + 1

            sorted_ready = sorted(
                ready_tasks,
                key=lambda t: (
                    downstream_fanout.get(str(t.get("task_id") or ""), 0),
                    1 if t.get("role") in {"coder", "repo-analyst"} else 0,
                ),
                reverse=True,
            )

            # Build virtual workers matching effective concurrency and run WorkStealingDAGScheduler
            viable_hosts = self.thief.probe_hosts(consumer_id)
            worker_ids = viable_hosts[:max_c] if viable_hosts else [f"slot-{i}" for i in range(max_c)]
            while len(worker_ids) < min(max_c, len(sorted_ready)):
                worker_ids.append(f"slot-{len(worker_ids)}")

            workers = [Worker(wid=wid, capacity=1) for wid in worker_ids]
            steal_events = 0

            def _on_steal(_task: Task, _src: Worker, _dst: Worker) -> None:
                nonlocal steal_events
                steal_events += 1

            ws_scheduler = WorkStealingDAGScheduler(workers=workers, steal_threshold=1)
            ws_scheduler.on_steal = _on_steal
            dag_tasks = [Task(node_id=str(t["task_id"]), deps=[], name=str(t.get("title") or t["task_id"])) for t in sorted_ready]
            ws_scheduler.submit(DAG(dag_tasks))

            # Overload first worker when multiple tasks arrive to exercise work-stealing rebalance across idle workers
            if len(workers) > 1 and len(ws_scheduler.ready_tasks) > 1:
                while ws_scheduler.ready_tasks:
                    workers[0].push(ws_scheduler.ready_tasks.pop(0))
                for _ in range(len(workers)):
                    ws_scheduler.dispatch_step()
            else:
                ws_scheduler.dispatch_step()

            self._stats["work_steal_events"] += steal_events

            task_by_id = {str(t["task_id"]): t for t in sorted_ready}
            dispatched_order: List[Dict[str, Any]] = []
            for w in workers:
                for scheduled_task in list(w.queue):
                    orig = task_by_id.get(str(scheduled_task.node_id))
                    if orig is not None and orig not in dispatched_order:
                        dispatched_order.append(orig)
            for t in sorted_ready:
                if t not in dispatched_order:
                    dispatched_order.append(t)

            # 2. Symbiotic Lease Acquisition: if hosts are registered, cap concurrency gracefully when hosts saturate
            lease_ids: List[str] = []
            if self.thief._hosts:
                if not viable_hosts:
                    # All hosts saturated (<30% idle): throttle autonomous wave to 1 minimal slot so we don't starve foreground
                    effective_slots = 1
                else:
                    for host_id in viable_hosts:
                        if len(lease_ids) >= min(max_c, len(dispatched_order)):
                            break
                        lease: Optional[ParasiticLease] = self.thief.acquire_lease(
                            edge_node_id=f"{consumer_id}:{mission_id}",
                            target_host_id=host_id,
                            requested_cycles=80.0,
                        )
                        if lease is not None:
                            lease_ids.append(lease.lease_id)
                            self._stats["leases_acquired"] += 1
                        else:
                            self.thief.apply_backoff(host_id)
                    effective_slots = max(1, len(lease_ids)) if viable_hosts else 1
                selected = dispatched_order[: min(max_c, effective_slots)]
            else:
                selected = dispatched_order[:max_c]

            if lease_ids:
                self._active_mission_leases.setdefault(mission_id, []).extend(lease_ids)
            return selected, lease_ids

    def release_leases(self, mission_id: str, lease_ids: Optional[List[str]] = None) -> int:
        """Yield parasitic leases back to hosts at wave/mission completion."""
        with self._lock:
            targets = list(lease_ids) if lease_ids is not None else list(self._active_mission_leases.get(mission_id, []))
            released = 0
            for lid in targets:
                if self.thief.yield_lease(lid):
                    released += 1
                    self._stats["leases_yielded"] += 1
                if mission_id in self._active_mission_leases and lid in self._active_mission_leases[mission_id]:
                    self._active_mission_leases[mission_id].remove(lid)
            if mission_id in self._active_mission_leases and not self._active_mission_leases[mission_id]:
                self._active_mission_leases.pop(mission_id, None)
            return released

    def snapshot(self) -> Dict[str, Any]:
        """Read-only JSON telemetry of symbiotic metabolism, quorum, and leases."""
        with self._lock:
            hosts_view = {
                nid: {
                    "capacity_cycles": round(h.capacity_cycles, 1),
                    "idle_ratio": round(h.idle_ratio, 4),
                    "latency_ms": round(h.latency_ms, 2),
                    "backoff": self.thief._backoff_counters.get(nid, 0),
                }
                for nid, h in self.thief._hosts.items()
            }
            leases_view = [
                {
                    "lease_id": l.lease_id,
                    "source_node": l.source_node,
                    "target_host": l.target_host,
                    "claimed_cycles": l.claimed_cycles,
                    "phase": l.phase.value,
                }
                for l in self.thief._leases.values()
            ]
            return {
                "enabled": biomesh_enabled(),
                "quorum": {
                    "density": round(self.quorum.density(), 4),
                    "threshold": self.quorum_threshold,
                    "reached": self.quorum.quorum_reached() if self.thief._hosts else True,
                },
                "entropy": self.thief.mesh_entropy(),
                "flow_efficiency": self.thief.flow_efficiency(),
                "active_leases_count": len(leases_view),
                "active_leases": leases_view,
                "hosts": hosts_view,
                "stats": dict(self._stats),
            }


# =====================================================================
# BRANCH C: Epigenetic & Synaptic Memory Plasticity
# =====================================================================

class EpigeneticMemoryGovernor:
    """Modulates causal memory expression via epigenetic marks, Hebbian decay, and pheromone trails.

    Historical nodes in `CausalMemoryGraph` are never deleted; instead, failing chains
    are silenced via methylation while verified chains are amplified via acetylation.
    """

    def __init__(self, *, decay_rate: Optional[float] = None) -> None:
        self._lock = threading.RLock()
        rate = decay_rate if decay_rate is not None else _env_float("BIOMESH_SYNAPTIC_DECAY_RATE", DEFAULT_DECAY_RATE)
        self.decay_rate = max(0.0, min(1.0, rate))
        self.epigenetics = EpigeneticRegistry()
        self.synaptic = SynapticDecayScheduler(decay_rate=self.decay_rate)
        self.swarm = StigmergicMeshSwarm()
        self._known_patterns: set[str] = set()
        self._stats: Dict[str, int] = {
            "acetylations": 0,
            "methylations": 0,
            "phosphorylations": 0,
            "decay_epochs": 0,
            "nodes_pruned_from_salience": 0,
            "pheromones_deposited": 0,
            "pheromones_evaporated": 0,
        }

    def _ensure_node_unlocked(self, node_id: str, initial_salience: float = 0.6, is_hub: bool = False) -> None:
        if node_id not in self.synaptic._salience_map:
            self.synaptic.register_node(node_id, initial_salience=initial_salience)
        if is_hub:
            self.synaptic.mark_as_hub(node_id)

    def mark_hub(self, node_id: str) -> None:
        """Protect a critical causal node (e.g., mission goal) from synaptic pruning."""
        if not node_id or not biomesh_enabled():
            return
        with self._lock:
            self._ensure_node_unlocked(node_id, initial_salience=1.0, is_hub=True)

    def record_verdict(
        self,
        mission_id: str,
        task_id: str,
        *,
        role: str,
        model: str = "",
        verdict: str,
        reason: str = "",
        agent_id: str = "verifier",
        hub_nodes: Optional[List[str]] = None,
        neighbor_nodes: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """Apply epigenetic marks, Hebbian reinforcement, and stigmergic pheromone for a task verdict."""
        if not biomesh_enabled():
            return {"enabled": False}

        dec = str(verdict or "fail").strip().lower()
        clean_role = str(role or "worker").strip().lower()
        clean_model = str(model or "default").strip() or "default"
        task_node = f"task:{mission_id}:{task_id}"
        pattern_key = f"pattern:{clean_role}:{clean_model}"
        goal_node = f"goal:{mission_id}"

        if dec == "pass":
            mark = EpigeneticMark.ACETYLATION
            signal_type = "strategy_success"
        elif dec == "retry":
            mark = EpigeneticMark.PHOSPHORYLATION
            signal_type = "strategy_retry"
        else:
            mark = EpigeneticMark.METHYLATION
            signal_type = "strategy_failure"

        with self._lock:
            self._known_patterns.add(pattern_key)
            self._ensure_node_unlocked(goal_node, initial_salience=1.0, is_hub=True)
            for h in hub_nodes or []:
                if h:
                    self._ensure_node_unlocked(h, initial_salience=1.0, is_hub=True)
            self._ensure_node_unlocked(task_node, initial_salience=0.6)
            self._ensure_node_unlocked(pattern_key, initial_salience=0.6)

            self.epigenetics.apply_mark(task_node, mark, agent_id)
            self.epigenetics.apply_mark(pattern_key, mark, agent_id)

            if mark == EpigeneticMark.ACETYLATION:
                self._stats["acetylations"] += 1
                self.synaptic.reinforce(task_node)
                self.synaptic.reinforce(pattern_key)
                if neighbor_nodes:
                    for nb in neighbor_nodes:
                        self._ensure_node_unlocked(nb, initial_salience=0.5)
                    self.synaptic.consolidate(task_node, neighbor_nodes)
            elif mark == EpigeneticMark.METHYLATION:
                self._stats["methylations"] += 1
            else:
                self._stats["phosphorylations"] += 1
                self.synaptic.reinforce(task_node)

            eff_weight = round(self.epigenetics.effective_weight(pattern_key), 4)
            salience = round(self.synaptic._salience_map.get(pattern_key, 0.0), 4)
            silenced = self.epigenetics.is_silenced(pattern_key)

            self.swarm.deposit_pheromone(
                signal_type=signal_type,
                payload={
                    "pattern": pattern_key,
                    "role": clean_role,
                    "model": clean_model,
                    "mission_id": mission_id,
                    "task_id": task_id,
                    "verdict": dec,
                    "reason": str(reason or "")[:160],
                    "importance": round(min(2.0, max(0.2, eff_weight)), 3),
                },
                decay_rate=0.05,
                node_id=agent_id,
            )
            self._stats["pheromones_deposited"] += 1

            return {
                "enabled": True,
                "task_node": task_node,
                "pattern_key": pattern_key,
                "mark": mark.name,
                "effective_weight": eff_weight,
                "salience": salience,
                "is_silenced": silenced,
            }

    def decay_epoch(self, epochs: int = 1) -> Dict[str, Any]:
        """Advance Hebbian synaptic decay and pheromone evaporation without touching audit DAG edges."""
        if not biomesh_enabled():
            return {"pruned_salience_nodes": [], "evaporated_pheromones": 0}
        steps = max(1, int(epochs or 1))
        with self._lock:
            pruned = self.synaptic.apply_decay(epochs=steps)
            evaporated = self.swarm.decay_pheromones(decay_rate=0.05 * steps)
            self._stats["decay_epochs"] += steps
            self._stats["nodes_pruned_from_salience"] += len(pruned)
            self._stats["pheromones_evaporated"] += evaporated
            return {
                "pruned_salience_nodes": pruned,
                "evaporated_pheromones": evaporated,
            }

    def is_silenced(self, key: str) -> bool:
        """True if epigenetic methylation silenced `key` below the critical expression threshold."""
        if not key or not biomesh_enabled():
            return False
        with self._lock:
            return self.epigenetics.is_silenced(key)

    def effective_weight(self, key: str) -> float:
        """Return effective epigenetic weight for `key` (1.0 default)."""
        if not key or not biomesh_enabled():
            return 1.0
        with self._lock:
            return round(self.epigenetics.effective_weight(key), 4)

    def rank_candidates(self, keys: List[str]) -> List[Dict[str, Any]]:
        """Filter out silenced keys and rank the rest by `effective_weight * salience`."""
        with self._lock:
            ranked: List[Dict[str, Any]] = []
            for key in keys or []:
                if self.epigenetics.is_silenced(key):
                    continue
                weight = self.epigenetics.effective_weight(key)
                salience = self.synaptic._salience_map.get(key, 0.5)
                score = round(weight * salience, 4)
                ranked.append({
                    "key": key,
                    "weight": round(weight, 4),
                    "salience": round(salience, 4),
                    "score": score,
                })
            ranked.sort(key=lambda item: item["score"], reverse=True)
            return ranked

    def planner_guidance(self, max_items: int = 6) -> Dict[str, Any]:
        """Summarize preferred (acetylated) and silenced (methylated) patterns for the planner."""
        if not biomesh_enabled():
            return {"preferred": [], "silenced": [], "hint": ""}
        with self._lock:
            silenced = sorted(k for k in self._known_patterns if self.epigenetics.is_silenced(k))
            preferred_raw = [
                {
                    "pattern": k,
                    "weight": round(self.epigenetics.effective_weight(k), 4),
                    "salience": round(self.synaptic._salience_map.get(k, 0.0), 4),
                }
                for k in self._known_patterns
                if not self.epigenetics.is_silenced(k) and self.epigenetics.effective_weight(k) > 1.2
            ]
            preferred_raw.sort(key=lambda item: item["weight"], reverse=True)
            preferred = preferred_raw[:max_items]
            silenced_out = silenced[:max_items]

            parts: List[str] = []
            if preferred:
                parts.append(
                    "Preferred verified patterns: "
                    + ", ".join(f"{p['pattern']} (w={p['weight']})" for p in preferred)
                )
            if silenced_out:
                parts.append(
                    "Avoid repeatedly failing (silenced) patterns: "
                    + ", ".join(silenced_out)
                )
            return {
                "preferred": preferred,
                "silenced": silenced_out,
                "hint": "\n".join(parts),
            }

    def snapshot(self) -> Dict[str, Any]:
        """Read-only JSON telemetry of epigenetic marks, synaptic salience, and pheromones."""
        with self._lock:
            salience_top = [
                {"node_id": nid, "salience": round(val, 4), "is_hub": nid in self.synaptic._hub_nodes}
                for nid, val in self.synaptic.get_salience_ranking(top_k=10)
            ]
            silenced_nodes = sorted(
                nid for nid in self.epigenetics._weights if self.epigenetics.is_silenced(nid)
            )
            guidance = self.planner_guidance(max_items=6)
            return {
                "enabled": biomesh_enabled(),
                "decay_rate": self.decay_rate,
                "tracked_salience_nodes": self.synaptic.node_count,
                "hub_nodes_count": len(self.synaptic._hub_nodes),
                "salience_top": salience_top,
                "silenced_nodes": silenced_nodes,
                "preferred_patterns": guidance["preferred"],
                "pheromone_success": self.swarm.compute_gradient_field("strategy_success"),
                "pheromone_failure": self.swarm.compute_gradient_field("strategy_failure"),
                "consensus_converged": self.swarm.consensus_converged(),
                "stats": dict(self._stats),
            }


# =====================================================================
# UNIFIED SINGLETON RUNTIME
# =====================================================================

class BioRuntime:
    """Unified biomimetic nervous system combining Branch A (vascular), Branch B (metabolism), and Branch C (epigenetics)."""

    def __init__(self) -> None:
        self.vascular = VascularMeshGovernor()
        self.metabolism = SymbioticMetabolismGovernor()
        self.epigenetics = EpigeneticMemoryGovernor()

    def snapshot(self) -> Dict[str, Any]:
        return {
            "enabled": biomesh_enabled(),
            "vascular": self.vascular.snapshot(),
            "metabolism": self.metabolism.snapshot(),
            "epigenetics": self.epigenetics.snapshot(),
        }


_RUNTIME_LOCK = threading.Lock()
_BIO_RUNTIME: Optional[BioRuntime] = None


def get_bio_runtime() -> BioRuntime:
    global _BIO_RUNTIME
    with _RUNTIME_LOCK:
        if _BIO_RUNTIME is None:
            _BIO_RUNTIME = BioRuntime()
        return _BIO_RUNTIME


def reset_bio_runtime() -> BioRuntime:
    """Reset global BioRuntime state (used in isolated unit/chaos tests)."""
    global _BIO_RUNTIME
    with _RUNTIME_LOCK:
        _BIO_RUNTIME = BioRuntime()
        return _BIO_RUNTIME
