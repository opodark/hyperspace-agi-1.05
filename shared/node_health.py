#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# shared/node_health.py
# Modulo promosso in produzione da HyperSpace R&D Sovereign Lab
# Prototipo sorgente: proto_fast_decision_models_1796899111.py
# Data promozione: 2026-12-10T10:38:53.410717+00:00
# Autore: auto_promoter

"""
LatentEnergyRouter — Motore di routing mesh a energia latente JEPA.

Componente complementare: calcola un campo energetico latente su uno spazio
di nodi della mesh per instradare task verso il nodo ottimale, combinando
occupancy VRAM, latenza stimata e capacità residua in un singolo scoring vettoriale.
"""

import unittest
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional


class NodeHealth(Enum):
    OPTIMAL = "optimal"
    DEGRADED = "degraded"
    SATURATED = "saturated"
    OFFLINE = "offline"


@dataclass(frozen=True)
class MeshNodeState:
    node_id: str
    vram_used_gb: float
    vram_total_gb: float
    latency_ms: float
    health: NodeHealth = NodeHealth.OPTIMAL
    active_tasks: int = 0


@dataclass(frozen=True)
class LatentEnergyScore:
    node_id: str
    energy: float
    rank: int
    feasible: bool


class LatentEnergyRouter:
    """Routing mesh a energia latente: scoring vettoriale single-pass dei nodi."""

    VRAM_WEIGHT: float = 0.45
    LATENCY_WEIGHT: float = 0.35
    LOAD_WEIGHT: float = 0.20
    MAX_LATENCY_MS: float = 5000.0
    SATURATION_THRESHOLD: float = 0.92

    def compute_node_energy(
        self, node: MeshNodeState, task_vram_demand_gb: float
    ) -> LatentEnergyScore:
        """Calcola l'energia latente per un singolo nodo rispetto al task."""
        if node.health == NodeHealth.OFFLINE:
            return LatentEnergyScore(node.node_id, 999.0, -1, False)

        vram_ratio = (node.vram_used_gb + task_vram_demand_gb) / max(
            node.vram_total_gb, 0.001
        )
        if vram_ratio > self.SATURATION_THRESHOLD:
            return LatentEnergyScore(node.node_id, 998.0, -1, False)

        e_vram = min(vram_ratio / self.SATURATION_THRESHOLD, 1.0)
        e_lat = min(node.latency_ms / self.MAX_LATENCY_MS, 1.0)
        e_load = min(node.active_tasks / 64.0, 1.0)

        energy = (
            self.VRAM_WEIGHT * e_vram
            + self.LATENCY_WEIGHT * e_lat
            + self.LOAD_WEIGHT * e_load
        )

        health_penalty = {
            NodeHealth.OPTIMAL: 0.0,
            NodeHealth.DEGRADED: 0.15,
            NodeHealth.SATURATED: 0.40,
        }.get(node.health, 0.0)
        energy += health_penalty

        feasible = vram_ratio <= self.SATURATION_THRESHOLD and node.latency_ms < self.MAX_LATENCY_MS
        return LatentEnergyScore(node.node_id, round(energy, 6), -1, feasible)

    def route_task(
        self, nodes: List[MeshNodeState], task_vram_demand_gb: float = 4.0
    ) -> Optional[LatentEnergyScore]:
        """Seleziona il nodo con energia latente minima tra quelli fattibili."""
        scores = [self.compute_node_energy(n, task_vram_demand_gb) for n in nodes]
        feasible = sorted(
            [s for s in scores if s.feasible], key=lambda s: s.energy
        )
        if not feasible:
            return None
        best = feasible[0]
        ranked = feasible + [s for s in scores if not s.feasible]
        return LatentEnergyScore(
            node_id=best.node_id,
            energy=best.energy,
            rank=ranked.index(best) + 1,
            feasible=True,
        )

    def compute_mesh_energy_field(
        self, nodes: List[MeshNodeState], task_vram_demand_gb: float = 4.0
    ) -> Dict[str, LatentEnergyScore]:
        """Campo energetico completo su tutti i nodi della mesh."""
        return {
            n.node_id: self.compute_node_energy(n, task_vram_demand_gb)
            for n in nodes
        }


class TestLatentEnergyRouter(unittest.TestCase):

    def setUp(self):
        self.router = LatentEnergyRouter()

    def test_routes_to_lowest_energy_node(self):
        nodes = [
            MeshNodeState("hub", 8.0, 64.0, 12.0, NodeHealth.OPTIMAL, 2),
            MeshNodeState("edge", 50.0, 64.0, 200.0, NodeHealth.DEGRADED, 30),
        ]
        result = self.router.route_task(nodes, task_vram_demand_gb=4.0)
        self.assertIsNotNone(result)
        self.assertEqual(result.node_id, "hub")
        self.assertTrue(result.feasible)

    def test_offline_node_excluded(self):
        nodes = [
            MeshNodeState("dead", 10.0, 64.0, 5.0, NodeHealth.OFFLINE, 0),
            MeshNodeState("alive", 20.0, 64.0, 50.0, NodeHealth.OPTIMAL, 5),
        ]
        result = self.router.route_task(nodes, task_vram_demand_gb=2.0)
        self.assertIsNotNone(result)
        self.assertEqual(result.node_id, "alive")

    def test_saturated_node_rejected(self):
        nodes = [
            MeshNodeState("full", 60.0, 64.0, 10.0, NodeHealth.SATURATED, 50),
        ]
        result = self.router.route_task(nodes, task_vram_demand_gb=8.0)
        self.assertIsNone(result)

    def test_energy_field_covers_all_nodes(self):
        nodes = [
            MeshNodeState("a", 10.0, 32.0, 20.0),
            MeshNodeState("b", 25.0, 64.0, 80.0),
            MeshNodeState("c", 5.0, 16.0, 5.0, NodeHealth.OFFLINE),
        ]
        field = self.router.compute_mesh_energy_field(nodes)
        self.assertEqual(len(field), 3)
        self.assertIn("a", field)
        self.assertFalse(field["c"].feasible)


if __name__ == "__main__":
    unittest.main()
