#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# shared/provenance_trust.py
# Modulo promosso in produzione da HyperSpace R&D Sovereign Lab
# Prototipo sorgente: proto_symbolic_causal_mesh_1796900669.py
# Data promozione: 2026-12-10T11:04:45.403746+00:00
# Autore: auto_promoter

"""
CausalLineageTracer — Tracciamento della genesi causale distribuita.

Componente complementare a CausalMemoryGraph: mentre quest'ultimo registra
edge causali pesati, il LineageTracer gestisce la *provenienza* degli eventi
(chi li ha prodotti, quando, con quale confidentia) e calcola il grado di
contaminazione controfattuale lungo i percorsi causali.

Ispirato ai concetti di Intervention-Aware Spatio-Causal Graph Networks
(arXiv:2507.00083) e alla protezione della memoria episodica da poisoning
(arXiv:2606.24322), ma senza dipendenze esterne.
"""

import unittest
from collections import defaultdict, deque
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Set, Tuple


# ── Costanti e tipi ──────────────────────────────────────────────────────────

MAX_LINEAGE_DEPTH: int = 64
DEFAULT_CONTAMINATION_THRESHOLD: float = 0.85


class ProvenanceTrust(Enum):
    """Livello di fiducia nella provenienza di un evento."""
    VERIFIED = "verified"
    SELF_REPORTED = "self_reported"
    INFERRED = "inferred"
    SUSPECT = "suspect"


@dataclass(frozen=True)
class LineageNode:
    """Nodo nel grafo di genesi causale con metadati di provenienza."""
    node_id: str
    agent_origin: str
    trust_level: ProvenanceTrust
    timestamp_ns: int
    payload_hash: str = ""


@dataclass
class CausalPathSegment:
    """Un segmento contiguo del percorso causale tra due nodi."""
    source_id: str
    target_id: str
    weight: float
    contamination_score: float = 0.0


# ── Classe principale ────────────────────────────────────────────────────────

class CausalLineageTracer:
    """
    Grafo di provenienza causale per lo swarm mesh di HyperSpace AGI.

    Registra eventi con metadati di agente e trust, costruisce percorsi
    causali retroattivi (lineage) e calcola il *contamination score* —
    la probabilità che un evento discenda da una fonte SUSPECT lungo il
    percorso causale più critico.
    """

    def __init__(self) -> None:
        self._nodes: Dict[str, LineageNode] = {}
        # edge: causa → lista di (effetto, peso)
        self._edges: Dict[str, List[Tuple[str, float]]] = defaultdict(list)
        # reverse: effetto → lista di cause
        self._reverse: Dict[str, List[Tuple[str, float]]] = defaultdict(list)

    # ── Registrazione ────────────────────────────────────────────────────

    def register_node(
        self,
        node_id: str,
        agent_origin: str,
        trust_level: ProvenanceTrust = ProvenanceTrust.SELF_REPORTED,
        timestamp_ns: int = 0,
        payload_hash: str = "",
    ) -> LineageNode:
        """Registra un nodo nel grafo di provenienza."""
        node = LineageNode(
            node_id=node_id,
            agent_origin=agent_origin,
            trust_level=trust_level,
            timestamp_ns=timestamp_ns,
            payload_hash=payload_hash,
        )
        self._nodes[node_id] = node
        return node

    def link_cause(self, cause_id: str, effect_id: str, weight: float) -> None:
        """Collega un evento causale al suo effetto con un peso [0, 1]."""
        if not (0.0 <= weight <= 1.0):
            raise ValueError(f"Peso fuori range: {weight}")
        self._edges[cause_id].append((effect_id, weight))
        self._reverse[effect_id].append((cause_id, weight))

    # ── Tracciamento lineage ─────────────────────────────────────────────

    def trace_lineage(self, effect_id: str) -> List[CausalPathSegment]:
        """
        Ritorna tutti i segmenti causali che portano a *effect_id*,
        esplorando il grafo a ritroso fino a MAX_LINEAGE_DEPTH livelli.
        """
        visited: Set[str] = set()
        segments: List[CausalPathSegment] = []
        queue: deque[Tuple[str, int]] = deque([(effect_id, 0)])

        while queue:
            current, depth = queue.popleft()
            if depth >= MAX_LINEAGE_DEPTH or current in visited:
                continue
            visited.add(current)
            for cause_id, weight in self._reverse.get(current, []):
                node = self._nodes.get(cause_id)
                contam = (
                    1.0 - weight
                    if node and node.trust_level == ProvenanceTrust.SUSPECT
                    else 0.0
                )
                segments.append(CausalPathSegment(
                    source_id=cause_id,
                    target_id=current,
                    weight=weight,
                    contamination_score=contam,
                ))
                queue.append((cause_id, depth + 1))

        return segments

    # ── Contaminazione controfattuale ────────────────────────────────────

    def contamination_score(self, effect_id: str) -> float:
        """
        Calcola il punteggio di contaminazione massimo lungo qualsiasi
        percorso causale che porta a *effect_id*.  Il valore è il prodotto
        dei pesi inversi (1 - weight) dei segmenti SUSPECT trovati.
        """
        segments = self.trace_lineage(effect_id)
        suspect_segments = [s for s in segments if s.contamination_score > 0]
        if not suspect_segments:
            return 0.0
        # Il percorso più critico è quello con il minor prodotto di pesi
        worst = min(
            s.contamination_score * (1.0 - s.weight) for s in suspect_segments
        )
        return min(worst, 1.0)

    def is_contaminated(self, effect_id: str) -> bool:
        """True se il contamination score supera la soglia di sicurezza."""
        return self.contamination_score(effect_id) >= DEFAULT_CONTAMINATION_THRESHOLD


# ── Test deterministici ──────────────────────────────────────────────────────

class TestCausalLineageTracer(unittest.TestCase):
    """Test unitari per CausalLineageTracer."""

    def setUp(self) -> None:
        self.tracer = CausalLineageTracer()
        # Grafo: A → B → D,  C → D
        self.tracer.register_node("A", "agent_alpha", ProvenanceTrust.VERIFIED)
        self.tracer.register_node("B", "agent_beta", ProvenanceTrust.SELF_REPORTED)
        self.tracer.register_node("C", "agent_gamma", ProvenanceTrust.VERIFIED)
        self.tracer.register_node("D", "agent_delta", ProvenanceTrust.INFERRED)
        self.tracer.link_cause("A", "B", 0.9)
        self.tracer.link_cause("B", "D", 0.8)
        self.tracer.link_cause("C", "D", 0.7)

    def test_trace_lineage_returns_all_paths(self) -> None:
        """Il lineage di D deve includere segmenti da B e C."""
        segments = self.tracer.trace_lineage("D")
        sources = {s.source_id for s in segments}
        self.assertIn("B", sources)
        self.assertIn("C", sources)
        # A è raggiungibile via B (A→B→D)
        self.assertIn("A", sources)

    def test_clean_chain_has_zero_contamination(self) -> None:
        """Una catena senza nodi SUSPECT deve avere contaminazione zero."""
        score = self.tracer.contamination_score("D")
        self.assertEqual(score, 0.0)

    def test_suspect_node_raises_contamination(self) -> None:
        """Un nodo SUSPECT nel percorso deve produrre contaminazione > 0."""
        self.tracer.register_node(
            "X", "rogue_agent", ProvenanceTrust.SUSPECT
        )
        self.tracer.link_cause("X", "D", 0.3)
        score = self.tracer.contamination_score("D")
        self.assertGreater(score, 0.0)

    def test_weight_validation(self) -> None:
        """Pesi fuori range devono sollevare ValueError."""
        with self.assertRaises(ValueError):
            self.tracer.link_cause("A", "B", 1.5)
        with self.assertRaises(ValueError):
            self.tracer.link_cause("A", "B", -0.1)

    def test_is_contaminated_threshold(self) -> None:
        """is_contaminated riflette correttamente la soglia di default."""
        self.assertFalse(self.tracer.is_contaminated("D"))
        #
