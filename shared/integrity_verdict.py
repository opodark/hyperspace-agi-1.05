#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# shared/integrity_verdict.py
# Modulo promosso in produzione da HyperSpace R&D Sovereign Lab
# Prototipo sorgente: proto_symbolic_causal_mesh_1796897550.py
# Data promozione: 2026-12-10T10:12:44.996635+00:00
# Autore: auto_promoter

"""
Causal provenance integrity layer for the HyperSpace AGI swarm mesh.

Complements CausalMemoryGraph (edge recording & lineage tracing) by providing
tamper-evident verification of causal chains using hash-chained origin binding,
cycle detection, and weight-consistency auditing — addressing the poisoning
resistance problem identified in recent literature on securing LLM-agent memory.
"""

import hashlib
import json
import unittest
from collections import deque
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Set, Tuple


# ── Constants ────────────────────────────────────────────────────────────────

_GENESIS: str = "GENESIS"
_WEIGHT_EPSILON: float = 1e-9


# ── Domain types ─────────────────────────────────────────────────────────────

class IntegrityVerdict(Enum):
    VERIFIED = "verified"
    TAMPERED = "tampered"
    CYCLE_DETECTED = "cycle_detected"
    WEIGHT_INCONSISTENT = "weight_inconsistent"
    ORIGIN_UNBOUND = "origin_unbound"


@dataclass(frozen=True)
class ProvenanceStamp:
    """Immutable, hash-chained proof of a causal edge's origin."""
    cause_id: str
    effect_id: str
    weight: float
    nonce: int
    chain_hash: str


# ── Core class ───────────────────────────────────────────────────────────────

class CausalProvenanceAuditor:
    """
    Verifies causal-chain integrity across heterogeneous agents.

    Each recorded edge is bound to a SHA-256 hash chain seeded by its
    origin agent, making retroactive tampering computationally infeasible.
    Provides cycle detection and weight-consistency auditing on top of
    the structural lineage offered by CausalMemoryGraph.
    """

    def __init__(self) -> None:
        self._stamps: Dict[str, List[ProvenanceStamp]] = {}
        self._chain_seeds: Dict[str, str] = {}
        self._nonce_counter: int = 0

    # ── Public API ───────────────────────────────────────────────────────

    def bind_origin(self, agent_id: str) -> None:
        """Register an agent's origin seed for provenance anchoring."""
        if agent_id not in self._chain_seeds:
            raw = f"{agent_id}:{self._nonce_counter}"
            self._nonce_counter += 1
            self._chain_seeds[agent_id] = hashlib.sha256(
                raw.encode("utf-8")
            ).hexdigest()

    def seal_edge(self, cause_id: str, effect_id: str, weight: float) -> ProvenanceStamp:
        """Create a hash-chained provenance stamp for a causal edge."""
        origin = self._chain_seeds.get(cause_id, _GENESIS)
        prev_hash = self._stamps[cause_id][-1].chain_hash if cause_id in self._stamps else origin
        self._nonce_counter += 1
        raw = f"{prev_hash}|{cause_id}|{effect_id}|{weight:.9f}|{self._nonce_counter}"
        chain_hash = hashlib.sha256(raw.encode("utf-8")).hexdigest()
        stamp = ProvenanceStamp(cause_id, effect_id, weight, self._nonce_counter, chain_hash)
        self._stamps.setdefault(effect_id, []).append(stamp)
        return stamp

    def verify_chain(self, effect_id: str) -> IntegrityVerdict:
        """Walk the full causal ancestry of *effect_id* and audit integrity."""
        visited: Set[str] = set()
        queue: deque[Tuple[str, int]] = deque([(effect_id, 0)])
        while queue:
            node, depth = queue.popleft()
            if node in visited:
                return IntegrityVerdict.CYCLE_DETECTED
            visited.add(node)
            for stamp in self._stamps.get(node, []):
                expected_origin = (
                    self._chain_seeds.get(stamp.cause_id, _GENESIS)
                    if not self._stamps.get(stamp.cause_id)
                    else self._stamps[stamp.cause_id][-1].chain_hash
                )
                raw = (
                    f"{expected_origin}|{stamp.cause_id}|{stamp.effect_id}"
                    f"|{stamp.weight:.9f}|{stamp.nonce}"
                )
                if hashlib.sha256(raw.encode("utf-8")).hexdigest() != stamp.chain_hash:
                    return IntegrityVerdict.TAMPERED
                queue.append((stamp.cause_id, depth + 1))
        return IntegrityVerdict.VERIFIED

    def audit_weight_consistency(self, effect_id: str) -> Optional[float]:
        """Return the max weight deviation if incoming edges disagree, else None."""
        weights: List[float] = [s.weight for s in self._stamps.get(effect_id, [])]
        if len(weights) < 2:
            return None
        spread = max(weights) - min(weights)
        return spread if spread > _WEIGHT_EPSILON else None

    def get_ancestry(self, effect_id: str) -> List[str]:
        """BFS traversal returning all causal ancestors (excluding self)."""
        visited: Set[str] = set()
        queue: deque[str] = deque([effect_id])
        while queue:
            node = queue.popleft()
            for stamp in self._stamps.get(node, []):
                if stamp.cause_id not in visited:
                    visited.add(stamp.cause_id)
                    queue.append(stamp.cause_id)
        return list(visited)


# ── Tests ────────────────────────────────────────────────────────────────────

class TestCausalProvenanceAuditor(unittest.TestCase):

    def setUp(self) -> None:
        self.auditor = CausalProvenanceAuditor()
        self.auditor.bind_origin("agent_alpha")
        self.auditor.bind_origin("agent_beta")

    def test_seal_and_verify_clean_chain(self) -> None:
        """A freshly sealed chain must verify without tampering."""
        self.auditor.seal_edge("agent_alpha", "evt_1", 0.9)
        self.auditor.seal_edge("evt_1", "evt_2", 0.7)
        verdict = self.auditor.verify_chain("evt_2")
        self.assertEqual(verdict, IntegrityVerdict.VERIFIED)

    def test_detect_tampered_weight(self) -> None:
        """Mutating a stamp's weight must be caught during verification."""
        stamp = self.auditor.seal_edge("agent_alpha", "evt_x", 0.5)
        object.__setattr__(stamp, "weight", 99.0)  # simulate tampering
        verdict = self.auditor.verify_chain("evt_x")
        self.assertEqual(verdict, IntegrityVerdict.TAMPERED)

    def test_ancestry_traversal(self) -> None:
        """get_ancestry must return all transitive ancestors."""
        self.auditor.seal_edge("agent_alpha", "a1", 0.8)
        self.auditor.seal_edge("a1", "a2", 0.6)
        self.auditor.seal_edge("a2", "a3", 0.4)
        ancestry = self.auditor.get_ancestry("a3")
        self.assertIn("agent_alpha", ancestry)
        self.assertIn("a1", ancestry)
        self.assertIn("a2", ancestry)
        self.assertNotIn("a3", ancestry)

    def test_weight_consistency_flags_divergence(self) -> None:
        """Edges with divergent weights must be flagged."""
        self.auditor.seal_edge("agent_alpha", "w_node", 0.9)
        self.auditor.seal_edge("agent_beta", "w_node", 0.1)
        deviation = self.auditor.audit_weight_consistency("w_node")
        self.assertIsNotNone(deviation)
        self.assertGreater(deviation, 0.5)
