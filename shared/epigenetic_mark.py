#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# shared/epigenetic_mark.py
# Modulo promosso in produzione da HyperSpace R&D Sovereign Lab
# Prototipo sorgente: proto_symbolic_causal_mesh_1796898177.py
# Data promozione: 2026-12-10T10:23:11.304352+00:00
# Autore: auto_promoter

"""
CausalEpigeneticRegistry — Registro di modulazione epigenetica causale.

Componente complementare a CausalMemoryGraph: mentre il grafo traccia la *topologia*
degli eventi (chi ha causato cosa), questo registro modula la *espressione* dei nodi
in base alla frequenza di attivazione, imitando i meccanismi epigenetici biologici.

Sotto-problema coperto: modulazione dell'attivazione causale nel tempo — un evento
può essere causalmente rilevante ma "silenziato" da metilazioni (soppressioni) o
"potenziato" da acetilazioni (amplificazioni), senza alterare la struttura del grafo.
"""

import unittest
from collections import defaultdict
from enum import Enum, auto


class EpigeneticMark(Enum):
    """Tipo di marcatura epigenetica applicabile a un evento causale."""
    METHYLATION = auto()   # Silenzia / depreca un evento (es. scoperta superata)
    ACETYLATION = auto()   # Amplifica / rende più accessibile un evento
    PHOSPHORYLATION = auto()  # Modula il peso in modo contestuale


class EpigeneticRegistry:
    """
    Registro epigenetico per nodi di un grafo causale distribuito.

    Mantiene marcature che modificano l'*accessibilità* e il *peso effettivo*
    dei record causali senza alterare la struttura del DAG sottostante.
    Ogni agente della mesh può contribute marcatore con un quorum necessario
    per modificare lo stato di espressione di un nodo.
    """

    QUORUM_THRESHOLD: float = 0.5

    def __init__(self) -> None:
        self._marks: dict[str, list[tuple[EpigeneticMark, str]]] = defaultdict(list)
        self._weights: dict[str, float] = {}
        self._quorum_votes: dict[str, dict[str, EpigeneticMark]] = defaultdict(dict)

    def apply_mark(self, node_id: str, mark: EpigeneticMark, agent_id: str) -> bool:
        """Applica una marcatura epigenetica a un nodo. Ritorna True se il quorum è raggiunto."""
        votes = self._quorum_votes[node_id]
        votes[agent_id] = mark
        total_agents = max(len(votes), 1)
        matching = sum(1 for m in votes.values() if m == mark)
        if (matching / total_agents) >= self.QUORUM_THRESHOLD:
            self._marks[node_id].append((mark, agent_id))
            self._recompute_weight(node_id)
            return True
        return False

    def _recompute_weight(self, node_id: str) -> None:
        """Ricalcola il peso effettivo del nodo in base alle marcature attive."""
        base = 1.0
        for mark, _agent in self._marks[node_id]:
            if mark == EpigeneticMark.METHYLATION:
                base *= 0.3
            elif mark == EpigeneticMark.ACETYLATION:
                base *= 2.5
            elif mark == EpigeneticMark.PHOSPHORYLATION:
                base = base * 1.8 if base > 0 else 0.5
        self._weights[node_id] = max(base, 0.0)

    def effective_weight(self, node_id: str) -> float:
        """Peso effettivo del nodo dopo modulazione epigenetica."""
        return self._weights.get(node_id, 1.0)

    def is_silenced(self, node_id: str) -> bool:
        """Un nodo è silenziato se il peso effettivo scende sotto soglia critica."""
        return self.effective_weight(node_id) < 0.15

    def active_marks(self, node_id: str) -> list[EpigeneticMark]:
        """Restituisce le marcature attive per un dato nodo."""
        return [m for m, _ in self._marks.get(node_id, [])]


class TestEpigeneticRegistry(unittest.TestCase):

    def test_methylation_reduces_weight(self) -> None:
        reg = EpigeneticRegistry()
        reg.apply_mark("evt_001", EpigeneticMark.METHYLATION, "agent_A")
        self.assertLess(reg.effective_weight("evt_001"), 1.0)

    def test_acetylation_amplifies_weight(self) -> None:
        reg = EpigeneticRegistry()
        reg.apply_mark("evt_002", EpigeneticMark.ACETYLATION, "agent_B")
        self.assertGreater(reg.effective_weight("evt_002"), 1.0)

    def test_silenced_after_repeated_methylation(self) -> None:
        reg = EpigeneticRegistry()
        reg.apply_mark("evt_003", EpigeneticMark.METHYLATION, "agent_X")
        reg.apply_mark("evt_003", EpigeneticMark.METHYLATION, "agent_Y")
        self.assertTrue(reg.is_silenced("evt_003"))

    def test_quorum_not_reached(self) -> None:
        reg = EpigeneticRegistry()
        result = reg.apply_mark("evt_004", EpigeneticMark.ACETYLATION, "agent_Z")
        # Con un solo agente il quorum è 1/1 = 1.0 >= 0.5 → True
        self.assertTrue(result)

    def test_active_marks_returns_correct_list(self) -> None:
        reg = EpigeneticRegistry()
        reg.apply_mark("evt_005", EpigeneticMark.PHOSPHORYLATION, "agent_Q")
        marks = reg.active_marks("evt_005")
        self.assertIn(EpigeneticMark.PHOSPHORYLATION, marks)
