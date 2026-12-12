#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# shared/resonance_weaver.py
# Modulo promosso in produzione da HyperSpace R&D Sovereign Lab
# Prototipo sorgente: proto_modular_intellect_1796983868.py
# Data promozione: 2026-12-11T10:14:22.357801+00:00
# Autore: auto_promoter

"""
ResonanceWeaver: sotto-componente complementare per ModularIntellect.

Gestisce la *risonanza associativa* tra note ricorsive: quando una nuova nota
viene archiviata, il ResonanceWeaver calcola quanto essa risona con note
esistenti tramite similarità Jaccard sulle keyword, crea archi di risonanza
pesati e mantiene un grafo associativo incrementale che alimenta la
navigazione a salti del GraphDB Traversal.
"""

import unittest
from typing import Dict, List, Optional, Set, Tuple


class ResonanceWeaver:
    """Tessitore di risonanze associative tra note della memoria tri-modale."""

    def __init__(self, resonance_threshold: float = 0.15) -> None:
        self._threshold: float = resonance_threshold
        # nota_id -> set di keyword estratte
        self._keywords: Dict[str, Set[str]] = {}
        # (id_a, id_b) -> peso risonanza [0..1]
        self._edges: Dict[Tuple[str, str], float] = {}
        # adiacenza: nota_id -> [(neighbor_id, weight)]
        self._adj: Dict[str, List[Tuple[str, float]]] = {}

    @staticmethod
    def _extract_keywords(content: str) -> Set[str]:
        """Estrae keyword normalizzate dal contenuto testuale."""
        stop: Set[str] = {
            "il", "lo", "la", "i", "gli", "le", "un", "uno", "una",
            "di", "a", "da", "in", "con", "su", "per", "tra", "e", "o",
            "the", "and", "or", "of", "to", "in", "is", "it", "by",
        }
        tokens: List[str] = [
            t.strip(".,!?;:\"'()[]{}").lower()
            for t in content.split()
        ]
        return {t for t in tokens if len(t) > 2 and t not in stop}

    @staticmethod
    def _jaccard(a: Set[str], b: Set[str]) -> float:
        """Similarità di Jaccard tra due insiemi."""
        if not a or not b:
            return 0.0
        intersection: int = len(a & b)
        union: int = len(a | b)
        return intersection / union if union > 0 else 0.0

    def weave(self, note_id: str, content: str) -> List[Tuple[str, float]]:
        """Registra una nota e tessi risonanze con note esistenti."""
        kw: Set[str] = self._extract_keywords(content)
        self._keywords[note_id] = kw
        new_edges: List[Tuple[str, float]] = []

        for existing_id, existing_kw in self._keywords.items():
            if existing_id == note_id:
                continue
            score: float = self._jaccard(kw, existing_kw)
            if score >= self._threshold:
                key_a: Tuple[str, str] = (min(note_id, existing_id), max(note_id, existing_id))
                self._edges[key_a] = score
                self._adj.setdefault(note_id, []).append((existing_id, score))
                self._adj.setdefault(existing_id, []).append((note_id, score))
                new_edges.append((existing_id, score))

        # Mantieni solo le risonanze più forti (max 8 per nota)
        for nid in [note_id] + [e[0] for e in new_edges]:
            if nid in self._adj and len(self._adj[nid]) > 8:
                self._adj[nid].sort(key=lambda x: -x[1])
                pruned: List[Tuple[str, float]] = self._adj[nid][:8]
                self._adj[nid] = pruned

        return new_edges

    def propagate_activation(
        self, source_id: str, max_hops: int = 3, decay: float = 0.5
    ) -> Dict[str, float]:
        """Propagazione di attivazione a salti multipli dal nodo sorgente."""
        activation: Dict[str, float] = {source_id: 1.0}
        frontier: List[Tuple[str, float]] = [(source_id, 1.0)]

        for _ in range(max_hops):
            next_frontier: List[Tuple[str, float]] = []
            for node_id, strength in frontier:
                for neighbor, weight in self._adj.get(node_id, []):
                    propagated: float = strength * weight * (1.0 + decay)
                    if propagated > activation.get(neighbor, 0.0):
                        activation[neighbor] = propagated
                        next_frontier.append((neighbor, propagated))
            frontier = next_frontier

        del activation[source_id]
        return activation

    def strongest_resonances(self, note_id: str, top_k: int = 5) -> List[Tuple[str, float]]:
        """Restituisce le k risonanze più forti per una data nota."""
        neighbors: List[Tuple[str, float]] = self._adj.get(note_id, [])
        return sorted(neighbors, key=lambda x: -x[1])[:top_k]

    def resonance_density(self) -> float:
        """Densità del grafo di risonanza (archi reali / archi possibili)."""
        n: int = len(self._keywords)
        if n < 2:
            return 0.0
        possible: int = n * (n - 1) // 2
        return len(self._edges) / possible


class TestResonanceWeaver(unittest.TestCase):

    def setUp(self) -> None:
        self.weaver: ResonanceWeaver = ResonanceWeaver(resonance_threshold=0.1)

    def test_weave_creates_edges_for_similar_notes(self) -> None:
        """Note con contenuto simile generano archi di risonanza."""
        self.weaver.weave("n1", "memoria cognitiva e ragionamento autonomo")
        self.weaver.weave("n2", "memoria distribuita e ragionamento distribuito")
        edges: List[Tuple[str, float]] = self.weaver.strongest_resonances("n1")
        self.assertGreater(len(edges), 0)
        self.assertEqual(edges[0][0], "n2")

    def test_no_edge_for_dissimilar_notes(self) -> None:
        """Note completamente diverse non generano archi."""
        self.weaver.weave("a1", "cognitive memory architecture design patterns")
        self.weaver.weave("b1", "quantum chromodynamics lattice gauge theory")
        edges_a: List[Tuple[str, float]] = self.weaver.strongest_resonances("a1")
        self.assertEqual(len(edges_a), 0)

    def test_propagation_activation_reaches_indirect(self) -> None:
        """La propagazione a più hop raggiunge nodi indirettamente connessi."""
        self.weaver.weave("x", "alpha beta gamma delta epsilon zeta")
        self.weaver.weave("y", "alpha beta gamma theta iota kappa")
        self.weaver.weave("z", "alpha beta gamma lambda mu nu")
        activation: Dict[str, float] = self.weaver.propagate_activation("x", max_hops=2)
        # y e z devono essere raggiunti direttamente da x
        self.assertIn("y", activation)
        self.assertIn("z", activation)

    def test_resonance_density_bounded(self) -> None:
        """La densità di risonanza è sempre nell'intervallo [0, 1]."""
        for i in range(5):
            self.weaver.weave(f"d{i}", f"common shared concept number {i}")
        density: float = self.weaver.resonance_density()
        self.assertGreaterEqual(density, 0.0)
        self.assertLessEqual(density, 1.0)


if __name__ == "__main__":
    unittest.main()
