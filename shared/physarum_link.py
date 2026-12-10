#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# shared/physarum_link.py
# Modulo promosso in produzione da HyperSpace R&D Sovereign Lab
# Prototipo sorgente: proto_biomimetic_nature_mesh_1796870485.py
# Data promozione: 2026-12-10T09:50:52.448409+00:00
# Autore: auto_promoter

"""HyperSpace AGI — Bio-Architected Sovereign Mesh Orchestrator.

Integra quattro meccanismi biologici in una mesh distribuita:
  1. Physarum (micelio):      rinforzo conduttivo + pruning alta latenza
  2. Quorum Sensing batterico: autoinduttori per soglia densità critica
  3. Epidemic Gossip virale:   replicazione esponenziale con filtro antigenico
  4. Cleptoparassitismo:       edge nodes rubano cicli idle senza deadlock

Solo libreria standard Python. Nessun codice eseguito a livello di modulo.
"""

import math
import time
import hashlib
import unittest
from collections import defaultdict


# ── Costanti bio-ispirate ──────────────────────────────────────────────
QUORUM_THRESHOLD = 0.65          # densità critica per task pesanti (MoE/WAL)
LATENCY_PRUNE_CEILING = 200.0    # ms oltre il quale un link viene potato
CONDUCTIVITY_DECAY = 0.92        # fattore di decadimento per link inattivi
GOSSIP_TTL_ROUNDS = 5            # generazioni prima che uno stato muoia
ENTROPY_MAX = math.log(1e6)      # normalizzazione entropia


# ── 1. Physarum: Conduttanza e Pruning ────────────────────────────────
class PhysarumLink:
    """Rappresenta un singolo collegamento nella mesh con conduttanza dinamica."""

    __slots__ = ("source", "target", "conductivity", "latency_ms", "flow")

    def __init__(self, source: str, target: str, latency_ms: float = 10.0):
        self.source = source
        self.target = target
        self.conductivity = 1.0
        self.latency_ms = latency_ms
        self.flow = 0.0

    def reinforce(self, delta: float) -> None:
        """Rinforzo proporzionale al flusso osservato (feedback positivo)."""
        self.conductivity = min(10.0, self.conductivity + delta * 0.1)

    def decay(self) -> None:
        self.conductivity *= CONDUCTIVITY_DECAY

    def should_prune(self) -> bool:
        return (self.latency_ms > LATENCY_PRUNE_CEILING
                and self.conductivity < 0.3)


class PhysarumMesh:
    """Gestisce l'insieme di link e applica rinforzo/potatura."""

    def __init__(self):
        self.links: dict[tuple[str, str], PhysarumLink] = {}

    def add_link(self, src: str, dst: str, latency_ms: float = 10.0) -> None:
        self.links[(src, dst)] = PhysarumLink(src, dst, latency_ms)

    def tick(self, active_flows: dict[tuple[str, str], float]) -> list[tuple]:
        """Un ciclo di adattamento: rinforza flussi attivi, pota link deboli."""
        pruned = []
        for key, link in self.links.items():
            flow = active_flows.get(key, 0.0)
            if flow > 0:
                link.reinforce(flow)
                link.flow = flow
            else:
                link.decay()
                link.flow = 0.0
            if link.should_prune():
                pruned.append(key)
        for key in pruned:
            del self.links[key]
        return pruned

    def effective_bandwidth(self) -> float:
        """Somma della conduttanza totale — proxy della capacità di flusso."""
        return sum(lk.conductivity for lk in self.links.values())


# ── 2. Quorum Sensing Batterico ────────────────────────────────────────
class QuorumSensor:
    """Accumula autoinduttori; abilita task pesanti solo sopra soglia."""

    def __init__(self, threshold: float = QUORUM_THRESHOLD):
        self.threshold = threshold
        self._signals: dict[str, float] = defaultdict(float)

    def secrete(self, node_id: str, amount: float = 1.0) -> None:
        self._signals[node_id] += amount

    def density(self) -> float:
        if not self._signals:
            return 0.0
        total = sum(self._signals.values())
        # Densità normalizzata: saturazione iperbolica (Hill-like)
        return total / (total + self.threshold * len(self._signals))

    def quorum_reached(self) -> bool:
        return self.density() >= self.threshold

    def heavy_task_gate(self, task_name: str) -> bool:
        """Ritorna True solo se il quorum è raggiunto."""
        return self.quorum_reached()


# ── 3. Epidemic Gossip con Filtro Antigenico ───────────────────────────
class ViralGossipState:
    """Stato immutabile replicato via gossip, con hash di integrità."""

    __slots__ = ("payload", "digest", "generation", "alive")

    def __init__(self, payload: bytes, generation: int = 0):
        self.payload = payload
        self.digest = hashlib.sha256(payload).hexdigest()[:16]
        self.generation = generation
        self.alive = True


class AntigenicFilter:
    """Scarta payload corrotti (firma non valida o dimensione anomala)."""

    MAX_PAYLOAD_SIZE = 4096

    @staticmethod
    def is_valid(state: ViralGossipState) -> bool:
        if len(state.payload) > AntigenicFilter.MAX_PAYLOAD_SIZE:
            return False
        recomputed = hashlib.sha256(state.payload).hexdigest()[:16]
        return recomputed == state.digest


class EpidemicGossipNetwork:
    """Replica esponenziale con filtro antigenico e TTL generazionale."""

    def __init__(self):
        self.replicas: list[ViralGossipState] = []
        self._filter = AntigenicFilter()

    def inject(self, payload: bytes) -> ViralGossipState | None:
        state = ViralGossipState(payload)
        if not self._filter.is_valid(state):
            return None
        self.replicas.append(state)
        return state

    def spread(self, fanout: int = 3) -> int:
        """Un round di gossip: ogni stato vivo genera `fanout` copie figlie."""
        new_replicas = []
        for r in self.replicas:
            if not r.alive or r.generation >= GOSSIP_TTL_ROUNDS:
                r.alive = False
                continue
            for _ in range(fanout):
                child = ViralGossipState(r.payload, generation=r.generation + 1)
                new_replicas.append(child)
        self.replicas.extend(new_replicas)
        return len([r for r in self.replicas if r.alive])

    def prune_dead(self) -> int:
        before = len(self.replicas)
        self.replicas = [r for r in self.replicas if r.alive]
        return before - len(self.replicas)


# ── 4. Cleptoparassitismo Simbiotico ───────────────────────────────────
class SymbioticScheduler:
    """Nodi edge rubano cicli idle dagli host potenti senza deadlock."""

    def __init__(self):
        self._host_capacity: dict[str, float] = {}   # nodi potenti
        self._edge_demand: dict[str, float] = {}      # nodi edge leggeri
        self._allocations: dict[tuple[str, str], float] = {}

    def register_host(self, node_id: str, capacity: float) -> None:
        self._host_capacity[node_id] = capacity

    def register_edge(self, node_id: str, demand: float) -> None:
        self._edge_demand[node_id] = demand

    def allocate(self) -> dict[tuple[str, str], float]:
        """Allocazione greedy non-preemptive: nessun deadlock per design."""
        self._allocations.clear()
        remaining = dict(self._host_capacity)
        for edge, demand in sorted(self._edge_demand.items(),
                                   key=lambda x: -x[1]):
            for host in sorted(remaining, key=lambda h: -remaining[h]):
                if remaining[host] <= 0:
                    continue
                steal = min(demand, remaining[host])
                self._allocations[(edge, host)] = steal
                remaining[host] -= steal
                demand -= steal
                if demand <= 0:
                    break
        return dict(self._allocations)

    def utilization(self) -> float:
        total_cap = sum(self._host_capacity.values()) or 1.0
        used = sum(self._allocations.values())
        return used / total_cap


# ── Orchestratore Integrato ─────────────────────────


import unittest


class TestPhysarumLink(unittest.TestCase):

    def test_reinforce_caps_at_ten(self):
        link = PhysarumLink("A", "B")
        for _ in range(200):
            link.reinforce(100.0)
        self.assertEqual(link.conductivity, 10.0)

    def test_decay_reduces_conductivity(self):
        link = PhysarumLink("A", "B")
        initial = link.conductivity
        link.decay()
        self.assertAlmostEqual(link.conductivity, initial * CONDUCTIVITY_DECAY)

    def test_should_prune_true_when_high_latency_low_conductivity(self):
        link = PhysarumLink("A", "B", latency_ms=300.0)
        link.conductivity = 0.1
        self.assertTrue(link.should_prune())

    def test_should_prune_false_when_latency_below_ceiling(self):
        link = PhysarumLink("A", "B", latency_ms=50.0)
        link.conductivity = 0.05
        self.assertFalse(link.should_prune())


class TestPhysarumMesh(unittest.TestCase):

    def test_add_and_effective_bandwidth(self):
        mesh = PhysarumMesh()
        mesh.add_link("A", "B")
        mesh.add_link("C", "D")
        self.assertAlmostEqual(mesh.effective_bandwidth(), 2.0)

    def test_tick_prunes_high_latency_weak_links(self):
        mesh = PhysarumMesh()
        mesh.add_link("X", "Y", latency_ms=500.0)
        # Force low conductivity so should_prune triggers after decay
        mesh.links[("X", "Y")].conductivity = 0.1
        pruned = mesh.tick({})
        self.assertIn(("X", "Y"), pruned)
        self.assertNotIn(("X", "Y"), mesh.links)

    def test_tick_reinforces_active_flows(self):
        mesh = PhysarumMesh()
        mesh.add_link("A", "B")
        before = mesh.links[("A", "B")].conductivity
        mesh.tick({("A", "B"): 5.0})
        self.assertGreater(mesh.links[("A", "B")].conductivity, before)


class TestQuorumSensor(unittest.TestCase):

    def test_density_empty_is_zero(self):
        qs = QuorumSensor()
        self.assertEqual(qs.density(), 0.0)

    def test_quorum_not_reached_initially(self):
        qs = QuorumSensor(threshold=0.65)
        self.assertFalse(qs.quorum_reached())

    def test_heavy_task_gate_opens_with_enough_signals(self):
        qs = QuorumSensor(threshold=0.1)
        # With a very low threshold, a single signal should suffice
        qs.secrete("node1", 100.0)
        self.assertTrue(qs.heavy_task_gate("task_X"))

    def test_density_increases_with_more_signals(self):
        qs = QuorumSensor(threshold=0.5)
        d_before = qs.density()
        qs.secrete("n1", 10.0)
        qs.secrete("n2", 10.0)
        self.assertGreater(qs.density(), d_before)


class TestViralGossipState(unittest.TestCase):

    def test_digest_is_correct_prefix(self):
        import hashlib
        payload = b"hello"
        state = ViralGossipState(payload)
        expected = hashlib.sha256(payload).hexdigest()[:16]
        self.assertEqual(state.digest, expected)

    def test_alive_defaults_true(self):
        state = ViralGossipState(b"data")
        self.assertTrue(state.alive)


class TestAntigenicFilter(unittest.TestCase):

    def test_valid_state_passes(self):
        state = ViralGossipState(b"valid_payload")
        self.assertTrue(AntigenicFilter.is_valid(state))

    def test_corrupted_digest_fails(self):
        state = ViralGossipState(b"payload")
        state.digest = "0000000000000000"  # tampered
        self.assertFalse(AntigenicFilter.is_valid(state))

    def test_oversized_payload_fails(self):
        big = b"x" * (AntigenicFilter.MAX_PAYLOAD_SIZE + 1)
        state = ViralGossipState(big)
        self.assertFalse(AntigenicFilter.is_valid(state))


class TestEpidemicGossipNetwork(unittest.TestCase):

    def test_inject_returns_state(self):
        net = EpidemicGossipNetwork()
        state = net.inject(b"gene")
        self.assertIsNotNone(state)
        self.assertEqual(len(net.replicas), 1)

    def test_spread_increases_replicas(self):
        net = EpidemicGossipNetwork()
        net.inject(b"virus")
        initial_count = len(net.replicas)
        alive = net.spread(fanout=2)
        self.assertGreater(len(net.replicas), initial_count)
        self.assertEqual(alive, len([r for r in net.replicas if r.alive]))

    def test_prune_dead_removes_expired(self):
        net = EpidemicGossipNetwork()
        net.inject(b"seed")
        # Spread until TTL kills originals
        for _ in range(GOSSIP_TTL_ROUNDS + 1):
            net.spread(fanout=2)
        dead_count = net.prune_dead()
        self.assertGreater(dead_count, 0)


class TestSymbioticScheduler(unittest.TestCase):

    def test_allocate_greedy_fills_hosts(self):
        sched = SymbioticScheduler()
        sched.register_host("H1", 10.0)
        sched.register_edge("E1", 5.0)
        allocs = sched.allocate()
        self.assertIn(("E1", "H1"), allocs)
        self.assertAlmostEqual(allocs[("E1", "H1")], 5.0)

    def test_utilization_reflects_allocations(self):
        sched = SymbioticScheduler()
        sched.register_host("H1", 10.0)
        sched.register_edge("E1", 4.0)
        sched.allocate()
        self.assertAlmostEqual(sched.utilization(), 0.4)

    def test_no_overallocation(self):
        sched = SymbioticScheduler()
        sched.register_host("H1", 3.0)
        sched.register_edge("E1", 10.0)
        allocs = sched.allocate()
        total_to_E1 = sum(v for (e, h), v in allocs.items() if e == "E1")
        self.assertLessEqual(total_to_E1, 3.0)

    def test_multiple_edges_compete(self):
        sched = SymbioticScheduler()
        sched.register_host("H1", 5.0)
        sched.register_edge("E1", 3.0)
        sched.register_edge("E2", 4.0)
        allocs = sched.allocate()
        total_alloc = sum(allocs.values())
        self.assertLessEqual(total_alloc, 5.0)


if __name__ == "__main__":
    unittest.main()
