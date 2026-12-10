#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# shared/mesh_node.py
# Modulo promosso in produzione da HyperSpace R&D Sovereign Lab
# Prototipo sorgente: proto_biomimetic_nature_mesh_1796876652.py
# Data promozione: 2026-12-10T09:51:01.096596+00:00
# Autore: auto_promoter

"""HyperSpace AGI — Bio-Architected Sovereign Mesh Orchestrator.

Four biological mechanisms unified:
  1. Physarum reinforcement / pruning of flow paths
  2. Bacterial quorum sensing for heavy-task gating
  3. Epidemic gossip with antigenic filtering
  4. Symbiotic cleptoparasitism (edge nodes steal idle cycles)
"""

import math
import time
import unittest
from collections import defaultdict


# ── Constants ──────────────────────────────────────────────────────────────
QUORUM_THRESHOLD = 0.65          # fraction of nodes that must agree
ANTIGEN_REJECT_RATE = 0.9        # min purity before a state is accepted
PHYSARUM_DECAY = 0.92            # per-tick conductance decay
PHYSARUM_FLOW_GAIN = 1.3         # reinforcement multiplier
GOSSIP_FANOUT = 4                # epidemic spread factor
CLEPTO_STEAL_RATIO = 0.15        # fraction of idle cycles borrowed


# ── Core mesh node ─────────────────────────────────────────────────────────
class MeshNode:
    """Single sovereign node in the HyperSpace mesh."""

    def __init__(self, node_id: str, compute_capacity: float = 1.0):
        self.node_id = node_id
        self.capacity = compute_capacity          # total FLOP budget
        self.idle_cycles = compute_capacity       # currently unused
        self.conductance: dict[str, float] = {}   # physarum edges
        self.autoinducer_level: float = 0.0       # quorum signal
        self.known_states: set[str] = set()       # gossip ledger
        self.is_edge = False                      # clepto role flag

    def receive_gossip(self, state_id: str, payload_valid: bool):
        """Epidemic gossip with antigenic filter (mechanism 3)."""
        if not payload_valid:
            return False                          # reject corrupted payload
        self.known_states.add(state_id)
        return True

    def secrete_autoinducer(self, amount: float = 0.1):
        """Quorum sensing — accumulate signal (mechanism 2)."""
        self.autoinducer_level = min(1.0, self.autoinducer_level + amount)

    def quorum_ready(self) -> bool:
        return self.autoinducer_level >= QUORUM_THRESHOLD


# ── Mesh orchestrator ──────────────────────────────────────────────────────
class SovereignMesh:
    """Orchestrates all four bio-mechanisms across a multi-node mesh."""

    def __init__(self):
        self.nodes: dict[str, MeshNode] = {}
        self._tick_count = 0

    # ── Node management ────────────────────────────────────────────────
    def add_node(self, node_id: str, capacity: float = 1.0,
                 is_edge: bool = False) -> MeshNode:
        n = MeshNode(node_id, capacity)
        n.is_edge = is_edge
        self.nodes[node_id] = n
        return n

    def link(self, src: str, dst: str, initial_conductance: float = 1.0):
        """Create a physarum-style conductive edge."""
        if src in self.nodes and dst in self.nodes:
            self.nodes[src].conductance[dst] = initial_conductance

    # ── Mechanism 1: Physarum flow reinforcement & pruning ─────────────
    def physarum_tick(self, active_routes: list[tuple[str, str]]):
        """Reinforce high-traffic edges; decay and prune low-conductance."""
        for src, dst in active_routes:
            if src in self.nodes and dst in self.nodes:
                c = self.nodes[src].conductance.get(dst, 0.5)
                self.nodes[src].conductance[dst] = min(10.0,
                                                       c * PHYSARUM_FLOW_GAIN)
        for node in self.nodes.values():
            pruned = {}
            for dst, cond in node.conductance.items():
                new_cond = cond * PHYSARUM_DECAY
                if new_cond > 0.1:               # prune threshold
                    pruned[dst] = new_cond
            node.conductance = pruned

    # ── Mechanism 2: Quorum sensing gate ───────────────────────────────
    def quorum_check(self) -> bool:
        """Return True when enough nodes have signalled readiness."""
        if not self.nodes:
            return False
        ready = sum(1 for n in self.nodes.values() if n.quorum_ready())
        return (ready / len(self.nodes)) >= QUORUM_THRESHOLD

    def accumulate_quorum(self, amount: float = 0.2):
        for n in self.nodes.values():
            n.secrete_autoinducer(amount)

    # ── Mechanism 3: Epidemic gossip with antigenic filter ─────────────
    def broadcast_state(self, state_id: str, payload_valid: bool = True):
        """Flood a state through the mesh; invalid payloads are rejected."""
        accepted = 0
        for n in self.nodes.values():
            if n.receive_gossip(state_id, payload_valid):
                accepted += 1
        return accepted

    # ── Mechanism 4: Symbiotic cleptoparasitism ────────────────────────
    def clepto_tick(self):
        """Edge nodes steal idle cycles from powerful hosts without deadlock."""
        edge_nodes = [n for n in self.nodes.values() if n.is_edge]
        host_nodes = [n for n in self.nodes.values()
                      if not n.is_edge and n.idle_cycles > 0]
        for edge in edge_nodes:
            for host in host_nodes:
                steal = min(host.idle_cycles * CLEPTO_STEAL_RATIO,
                            edge.capacity - edge.idle_cycles)
                if steal > 0:
                    host.idle_cycles -= steal
                    edge.idle_cycles += steal

    # ── Entropy & flow metrics ─────────────────────────────────────────
    def mesh_entropy(self) -> float:
        """Shannon entropy of conductance distribution (normalised)."""
        all_cond = []
        for n in self.nodes.values():
            all_cond.extend(n.conductance.values())
        if not all_cond:
            return 0.0
        total = sum(all_cond)
        probs = [c / total for c in all_cond if c > 0]
        if len(probs) <= 1:
            return 0.0
        return -sum(p * math.log2(p) for p in probs)

    def flow_efficiency(self) -> float:
        """Ratio of surviving conductance to initial total (proxy metric)."""
        total = sum(sum(n.conductance.values())
                    for n in self.nodes.values())
        node_count = max(len(self.nodes), 1)
        return min(1.0, total / node_count)

    def mesh_health_report(self) -> dict:
        """Aggregated bio-metric snapshot."""
        return {
            "tick": self._tick_count,
            "nodes": len(self.nodes),
            "entropy": round(self.mesh_entropy(), 4),
            "flow_efficiency": round(self.flow_efficiency(), 4),
            "quorum_ready": self.quorum_check(),
            "total_states_replicated": sum(
                len(n.known_states) for n in self.nodes.values()),
        }

    def tick(self, active_routes: list[tuple[str, str]] | None = None):
        """Advance one mesh cycle through all four mechanisms."""
        self._tick_count += 1
        if active_routes:
            self.physarum_tick(active_routes)
        self.clepto_tick()


# ── Deterministic tests ────────────────────────────────────────────────────
class TestSovereignMesh(unittest.TestCase):

    def _build_mesh(self) -> SovereignMesh:
        m = SovereignMesh()
        for i in range(5):
            m.add_node(f"n{i}", capacity=10.0, is_edge=(i == 4))
        m.link("n0", "n1"); m.link("n1", "n2")
        m.link("n2", "n3"); m.link("n3", "n4")
        return m

    def test_physarum_pruning_removes_weak_edges(self):
        """After many decay ticks with no traffic, all edges are pruned."""
        m = self._build_mesh()
        for _ in range(60):
            m.physarum_tick([])
        total_edges = sum(len(n.conductance) for n in m.nodes.values())
        self.assertEqual(total_edges, 0)

    def test_quorum_sensing_threshold(self):
        """Quorum is NOT ready initially but becomes ready after accumulation."""
        m = self._build_mesh()
        self.assertFalse(m.quorum_check())
        m.accumulate_quorum(QUORUM_THRESHOLD + 0.1)
        self
