#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# shared/mesh_node_status.py
# Modulo promosso in produzione da HyperSpace R&D Sovereign Lab
# Prototipo sorgente: proto_fast_decision_models_1796897995.py
# Data promozione: 2026-12-10T10:20:10.263605+00:00
# Autore: auto_promoter

import unittest
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


# ── Domain primitives (nuovi nomi, non in shared/) ──────────────────────

class MeshNodeStatus(Enum):
    IDLE = "idle"
    BUSY = "busy"
    OFFLINE = "offline"


@dataclass(frozen=True)
class MeshNodeProfile:
    node_id: str
    status: MeshNodeStatus
    vram_used_gb: float
    vram_total_gb: float
    latency_ms: float
    capabilities: frozenset[str] = field(default_factory=frozenset)


@dataclass(frozen=True)
class LatentEnergyResult:
    energy: float
    compatible: bool
    margin: float


@dataclass(frozen=True)
class SafetyVerdict:
    allowed: bool
    violations: tuple[str, ...] = ()


# ── Classe principale ───────────────────────────────────────────────────

class LatentActionJudge:
    """Motore di decisione single-pass + routing mesh + safety gate + JEPA."""

    _DESTRUCTIVE_PATTERNS = frozenset({
        "rm -rf", "del /f", "format ", "shutdown", "mkfs",
        "dd if=", ":(){", "chmod 777", "chown -R",
    })
    _TRAVERSAL_TOKENS = frozenset({"../", "..\\", "%2e%2e"})

    # ── 1. Decisioni tipizzate single-pass ──────────────────────────────

    def evaluate_decision(
        self,
        context: dict[str, Any],
        options: list[dict[str, Any]],
        criteria: dict[str, float],
    ) -> list[tuple[dict[str, Any], float]]:
        """Ranking deterministico O(n·k) senza loop autoregressivo."""
        if not options:
            return []
        total_w = sum(criteria.values()) or 1.0
        scored: list[tuple[dict[str, Any], float]] = []
        for opt in options:
            scores = opt.get("scores", {})
            weighted = sum(
                scores.get(c, 0.0) * w / total_w for c, w in criteria.items()
            )
            scored.append((opt, round(weighted, 6)))
        scored.sort(key=lambda t: t[1], reverse=True)
        return scored

    # ── 2. Dispatching & Routing della Mesh Sovrana ─────────────────────

    def route_mesh_task(
        self,
        task_payload: dict[str, Any],
        cluster_nodes: list[MeshNodeProfile],
    ) -> MeshNodeProfile | None:
        """Seleziona il nodo con miglior rapporto capacità/occupazione."""
        required = frozenset(task_payload.get("required_caps", ()))
        candidates = [
            n for n in cluster_nodes
            if n.status is MeshNodeStatus.IDLE and required <= n.capabilities
        ]
        if not candidates:
            return None

        def _score(n: MeshNodeProfile) -> float:
            vram_free_ratio = (n.vram_total_gb - n.vram_used_gb) / max(n.vram_total_gb, 1e-9)
            return vram_free_ratio * 1000.0 - n.latency_ms

        best = min(candidates, key=_score)
        return best

    # ── 3. Safety Gate & Guardrail Deterministico ───────────────────────

    def verify_action_safety(
        self,
        action: str,
        safety_invariants: list[str],
    ) -> SafetyVerdict:
        """Filtraggio immediato senza decodifica token."""
        violations: list[str] = []
        action_lower = action.lower()

        for pattern in self._DESTRUCTIVE_PATTERNS:
            if pattern in action_lower:
                violations.append(f"destructive_pattern:{pattern}")

        for token in self._TRAVERSAL_TOKENS:
            if token in action:
                violations.append(f"path_traversal:{token}")

        for inv in safety_invariants:
            if inv.lower() not in action_lower and inv:
                violations.append(f"missing_invariant:{inv}")

        return SafetyVerdict(allowed=len(violations) == 0, violations=tuple(violations))

    # ── 4. Giudizio Latente JEPA ────────────────────────────────────────

    def evaluate_jepa_latent_state(
        self,
        current_state: dict[str, float],
        proposed_action: dict[str, float],
        target_goal: dict[str, float],
    ) -> LatentEnergyResult:
        """Energia L2 tra stato predetto (current+action) e goal."""
        keys = set(current_state) | set(proposed_action) | set(target_goal)
        energy = 0.0
        for k in keys:
            predicted = current_state.get(k, 0.0) + proposed_action.get(k, 0.0)
            diff = predicted - target_goal.get(k, 0.0)
            energy += diff * diff
        energy = round(energy ** 0.5, 6)
        threshold = max(target_goal.values(), default=1.0) * 0.1
        return LatentEnergyResult(
            energy=energy,
            compatible=energy <= threshold,
            margin=round(threshold - energy, 6),
        )


# ── Test deterministici ─────────────────────────────────────────────────

class TestLatentActionJudge(unittest.TestCase):

    def setUp(self):
        self.judge = LatentActionJudge()

    def test_evaluate_decision_ranking(self):
        options = [
            {"id": "a", "scores": {"speed": 0.9, "cost": 0.3}},
            {"id": "b", "scores": {"speed": 0.4, "cost": 0.95}},
        ]
        criteria = {"speed": 0.7, "cost": 0.3}
        ranked = self.judge.evaluate_decision({}, options, criteria)
        self.assertEqual(ranked[0][0]["id"], "a")
        self.assertGreater(ranked[0][1], ranked[1][1])

    def test_route_mesh_task_selects_idle_capable_node(self):
        nodes = [
            MeshNodeProfile("n1", MeshNodeStatus.BUSY, 8, 16, 5.0, frozenset({"gpu"})),
            MeshNodeProfile("n2", MeshNodeStatus.IDLE, 2, 16, 3.0, frozenset({"gpu", "llm"})),
            MeshNodeProfile("n3", MeshNodeStatus.OFFLINE, 0, 8, 99.0, frozenset()),
        ]
        result = self.judge.route_mesh_task({"required_caps": ["gpu"]}, nodes)
        self.assertIsNotNone(result)
        self.assertEqual(result.node_id, "n2")

    def test_verify_action_safety_blocks_destructive(self):
        verdict = self.judge.verify_action_safety("rm -rf /", [])
        self.assertFalse(verdict.allowed)
        self.assertTrue(any("destructive" in v for v in verdict.violations))

    def test_jepa_energy_zero_when_aligned(self):
        state = {"x": 1.0, "y": 2.0}
        action = {"x": 1.0, "y": -1.0}
        goal = {"x": 2.0, "y": 1.0}
        result = self.judge.evaluate_jepa_latent_state(state, action, goal)
        self.assertAlmostEqual(result.energy, 0.0, places=5)
        self.assertTrue(result.compatible)


if __name__ == "__main__":
    unittest.main()
