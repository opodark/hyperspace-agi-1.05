#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# shared/synaptic_decay_scheduler.py
# Modulo promosso in produzione da HyperSpace R&D Sovereign Lab
# Prototipo sorgente: proto_modular_intellect_1796901563.py
# Data promozione: 2026-12-10T11:19:40.167516+00:00
# Autore: auto_promoter

"""
SynapticDecayScheduler — Complementary component for ModularIntellect.

Addresses the SYNAPTIC DECAY problem: without biological-inspired forgetting,
the graph traversal space grows unbounded and retrieval precision degrades.
This module implements a decay scheduler that modulates node salience over time,
pruning low-value nodes while preserving structurally critical ones (hubs,
recursion anchors). Inspired by Hebbian plasticity and memory consolidation theory.
"""

import unittest
from typing import Dict, List, Optional, Tuple


# --- Constants ---
DEFAULT_DECAY_RATE: float = 0.15          # exponential decay factor per epoch
REINFORCEMENT_BONUS: float = 0.35         # salience boost on access
PRUNING_THRESHOLD: float = 0.05           # below this, node is pruned
HUB_PROTECTION_FLOOR: float = 0.40        # minimum salience for hub nodes
MAX_SALIENCE: float = 1.0


class SynapticDecayScheduler:
    """Manages temporal salience decay and reinforcement across memory nodes."""

    def __init__(self, decay_rate: float = DEFAULT_DECAY_RATE) -> None:
        self._decay_rate: float = max(0.0, min(decay_rate, 1.0))
        self._salience_map: Dict[str, float] = {}
        self._access_counts: Dict[str, int] = {}
        self._hub_nodes: set[str] = set()

    def register_node(self, node_id: str, initial_salience: float = 1.0) -> None:
        """Register a memory node with an initial salience value."""
        clamped: float = max(0.0, min(initial_salience, MAX_SALIENCE))
        self._salience_map[node_id] = clamped
        self._access_counts.setdefault(node_id, 0)

    def mark_as_hub(self, node_id: str) -> None:
        """Protect a structurally critical node from aggressive pruning."""
        self._hub_nodes.add(node_id)
        if node_id in self._salience_map:
            self._salience_map[node_id] = max(
                self._salience_map[node_id], HUB_PROTECTION_FLOOR
            )

    def reinforce(self, node_id: str) -> float:
        """Boost salience on access (Hebbian reinforcement). Returns new salience."""
        if node_id not in self._salience_map:
            return 0.0
        current: float = self._salience_map[node_id]
        boost: float = REINFORCEMENT_BONUS * (1.0 - current)
        self._salience_map[node_id] = min(current + boost, MAX_SALIENCE)
        self._access_counts[node_id] = self._access_counts.get(node_id, 0) + 1
        return self._salience_map[node_id]

    def apply_decay(self, epochs: int = 1) -> List[str]:
        """Apply exponential decay over `epochs` steps. Returns pruned node IDs."""
        pruned: List[str] = []
        for node_id in list(self._salience_map.keys()):
            if node_id in self._hub_nodes:
                # Hubs decay slower (square root of rate)
                effective_rate: float = self._decay_rate ** 0.5
            else:
                effective_rate = self._decay_rate
            salience: float = self._salience_map[node_id]
            decayed: float = salience * ((1.0 - effective_rate) ** epochs)
            if decayed < PRUNING_THRESHOLD and node_id not in self._hub_nodes:
                pruned.append(node_id)
                del self._salience_map[node_id]
                del self._access_counts[node_id]
            else:
                self._salience_map[node_id] = max(decayed, 0.0)
        return pruned

    def get_salience_ranking(self, top_k: int = 10) -> List[Tuple[str, float]]:
        """Return top-k nodes by salience (descending)."""
        ranked: List[Tuple[str, float]] = sorted(
            self._salience_map.items(), key=lambda x: x[1], reverse=True
        )
        return ranked[:top_k]

    def consolidate(self, node_id: str, neighbor_ids: List[str]) -> None:
        """Hebbian consolidation: reinforce a node based on active neighbors."""
        if node_id not in self._salience_map:
            return
        active_neighbors: int = sum(
            1 for n in neighbor_ids if n in self._salience_map
        )
        if active_neighbors > 0:
            boost: float = (active_neighbors / len(neighbor_ids)) * REINFORCEMENT_BONUS * 0.5
            self._salience_map[node_id] = min(
                self._salience_map[node_id] + boost, MAX_SALIENCE
            )

    @property
    def node_count(self) -> int:
        return len(self._salience_map)


class TestSynapticDecayScheduler(unittest.TestCase):

    def test_decay_reduces_salience_and_prunes_weak_nodes(self) -> None:
        sched = SynapticDecayScheduler(decay_rate=0.5)
        sched.register_node("weak", initial_salience=0.1)
        sched.register_node("strong", initial_salience=0.9)
        pruned = sched.apply_decay(epochs=3)
        self.assertIn("weak", pruned)
        self.assertNotIn("strong", pruned)
        self.assertLess(sched._salience_map["strong"], 0.9)

    def test_hub_protection_prevents_pruning(self) -> None:
        sched = SynapticDecayScheduler(decay_rate=0.8)
        sched.register_node("hub_node", initial_salience=0.5)
        sched.mark_as_hub("hub_node")
        pruned = sched.apply_decay(epochs=10)
        self.assertNotIn("hub_node", pruned)
        self.assertIn("hub_node", sched._salience_map)

    def test_reinforcement_increases_salience(self) -> None:
        sched = SynapticDecayScheduler(decay_rate=0.2)
        sched.register_node("mem_1", initial_salience=0.3)
        before: float = sched._salience_map["mem_1"]
        after: float = sched.reinforce("mem_1")
        self.assertGreater(after, before)
        self.assertEqual(sched._access_counts["mem_1"], 1)

    def test_consolidation_boosts_with_active_neighbors(self) -> None:
        sched = SynapticDecayScheduler(decay_rate=0.1)
        sched.register_node("target", initial_salience=0.5)
        sched.register_node("n1", initial_salience=0.8)
        sched.register_node("n2", initial_salience=0.7)
        before: float = sched._salience_map["target"]
        sched.consolidate("target", ["n1", "n2"])
        self.assertGreater(sched._salience_map["target"], before)

    def test_ranking_returns_sorted_top_k(self) -> None:
        sched = SynapticDecayScheduler()
        for i, val in enumerate([0.9, 0.3, 0.7, 0.1, 0.5]):
            sched.register_node(f"n{i}", initial_salience=val)
        top = sched.get_salience_ranking(top_k=3)
        self.assertEqual(len(top), 3)
        self.assertEqual(top[0][0], "n0")
        self.assertGreaterEqual(top[0][1], top[1][1])
