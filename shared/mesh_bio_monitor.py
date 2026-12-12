#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# shared/mesh_bio_monitor.py
# Modulo promosso in produzione da HyperSpace R&D Sovereign Lab
# Prototipo sorgente: proto_biomimetic_nature_mesh_1796887127.py
# Data promozione: 2026-12-11T17:13:27.263407+00:00
# Autore: antigravity_sovereign

"""HyperSpace AGI — Bio-Architected Sovereign Mesh Orchestrator.

Integra quattro meccanismi biologici in una mesh distribuita:
  1. Physarum (micelio):      rinforzo conduttivo / pruning connessioni lente
  2. Quorum Sensing batterico: autoinduttori per gating di task pesanti
  3. Epidemic Gossip virale:   replicazione esponenziale con filtro antigenico
  4. Cleptoparassitismo:       edge nodes rubano cicli idle senza deadlock

Solo libreria standard Python. Nessun effetto collaterale a livello di modulo.
"""

import math
import unittest
from collections import defaultdict


# ─────────────────────────── Costanti ────────────────────────────

QUORUM_THRESHOLD = 0.65          # densità critica per task pesanti
CONDUCTIVITY_DECAY = 0.92        # fattore di decadimento per link inattivo
CONDUCTIVITY_BOOST = 1.15        # fattore di rinforzo per flusso attivo
PRUNING_LATENCY_MS = 500.0       # soglia latenza oltre la quale potare
ANTIGEN_CHECKSUM_LEN = 8         # lunghezza checksum filtro antigenico
GOSSIP_FANOUT = 3                # nodi per round di gossip


# ─────────────────────── 1. Physarum Network ─────────────────────

class PhysarumLink:
    """Singolo collegamento nella rete a micelio."""
    __slots__ = ("src", "dst", "conductivity", "latency_ms", "flow")

    def __init__(self, src: str, dst: str):
        self.src = src
        self.dst = dst
        self.conductivity = 1.0
        self.latency_ms = 0.0
        self.flow = 0.0


class PhysarumNetwork:
    """Rete adattiva ispirata a Physarum polycephalum."""

    def __init__(self):
        self._links: dict[tuple[str, str], PhysarumLink] = {}

    def add_link(self, src: str, dst: str) -> PhysarumLink:
        link = PhysarumLink(src, dst)
        self._links[(src, dst)] = link
        return link

    def update_flow(self, src: str, dst: str, flow: float, latency_ms: float):
        key = (src, dst)
        if key not in self._links:
            return
        lk = self._links[key]
        lk.flow = flow
        lk.latency_ms = latency_ms
        # Rinforzo conduttivo proporzionale al flusso
        if flow > 0 and latency_ms < PRUNING_LATENCY_MS:
            lk.conductivity *= CONDUCTIVITY_BOOST
        else:
            lk.conductivity *= CONDUCTIVITY_DECAY

    def prune(self) -> list[tuple[str, str]]:
        """Potare connessioni ad alta latenza o conduttività nulla."""
        pruned = []
        for key, lk in list(self._links.items()):
            if lk.latency_ms > PRUNING_LATENCY_MS or lk.conductivity < 0.01:
                del self._links[key]
                pruned.append(key)
        return pruned

    def total_conductivity(self) -> float:
        return sum(lk.conductivity for lk in self._links.values())

    @property
    def links(self) -> dict[tuple[str, str], PhysarumLink]:
        return dict(self._links)


# ────────────────────── 2. Quorum Sensing ────────────────────────

class QuorumSensor:
    """Autoinduttori per gating di task pesanti (MoE 40B, WAL compaction)."""

    def __init__(self, threshold: float = QUORUM_THRESHOLD):
        self.threshold = threshold
        self._signals: dict[str, float] = defaultdict(float)

    def emit(self, node_id: str, intensity: float = 1.0):
        self._signals[node_id] += intensity

    def density(self) -> float:
        if not self._signals:
            return 0.0
        total = sum(self._signals.values())
        # Densità normalizzata: quante unità rispetto al numero di nodi × soglia
        n = len(self._signals)
        return min(1.0, total / (n * self.threshold)) if n else 0.0

    def quorum_reached(self) -> bool:
        return self.density() >= self.threshold

    def reset(self):
        self._signals.clear()


# ──────────────────── 3. Epidemic Gossip ─────────────────────────

class AntigenFilter:
    """Filtro antigenico: scarta payload con checksum non valido."""

    def __init__(self, blacklist: set[str] | None = None):
        self._blacklist: set[str] = blacklist or set()

    def is_valid(self, payload_id: str) -> bool:
        return payload_id not in self._blacklist and len(payload_id) >= ANTIGEN_CHECKSUM_LEN

    def blacklist_add(self, payload_id: str):
        self._blacklist.add(payload_id)


class EpidemicGossip:
    """Replicazione esponenziale di stati immutabili con filtro antigenico."""

    def __init__(self):
        self._replicated: dict[str, int] = {}   # payload_id -> copie note
        self._filter = AntigenFilter()

    def replicate(self, payload_id: str, fanout: int = GOSSIP_FANOUT) -> int:
        if not self._filter.is_valid(payload_id):
            return 0  # payload corrotto scartato
        copies = self._replicated.get(payload_id, 1)
        new_copies = copies * (fanout ** 0.5)  # crescita sub-esponenziale controllata
        self._replicated[payload_id] = int(new_copies) + 1
        return self._replicated[payload_id]

    def total_replicas(self) -> int:
        return sum(self._replicated.values())

    @property
    def filter(self) -> AntigenFilter:
        return self._filter


# ──────────────── 4. Cleptoparassitismo Simbiotico ───────────────

class SymbioticLeech:
    """Nodo edge leggero che ruba cicli idle senza deadlock."""

    def __init__(self, host_id: str, max_steal_pct: float = 0.3):
        self.host_id = host_id
        self.max_steal_pct = max_steal_pct
        self._stolen_cycles: float = 0.0
        self._host_capacity: float = 100.0

    def steal(self, idle_cycles: float) -> float:
        """Rubare fino a max_steal_pct dei cicli idle disponibili."""
        allowed = idle_cycles * self.max_steal_pct
        stolen = min(allowed, idle_cycles)
        self._stolen_cycles += stolen
        return stolen

    def utilization(self) -> float:
        if self._host_capacity <= 0:
            return 0.0
        return self._stolen_cycles / self._host_capacity


# ──────────────── Mesh Orchestrator Integrativo ──────────────────

class BioMeshOrchestrator:
    """Orchestrazione unificata dei quattro meccanismi biologici."""

    def __init__(self):
        self.physarum = PhysarumNetwork()
        self.quorum = QuorumSensor()
        self.gossip = EpidemicGossip()
        self._leeches: dict[str, SymbioticLeech] = {}

    def register_leech(self, node_id: str, host_id: str):
        self._leeches[node_id] = SymbioticLeech(host_id)

    # ── Entropia della mesh: misura del disordine nel flusso ──
    def mesh_entropy(self) -> float:
        """Entropia di Shannon sulla distribuzione di conduttività dei link."""
        links = self.physarum.links
        if not links:
            return 0.0
        total_c = sum(lk.conductivity for lk in links.values())
        if total_c <= 0:
            return 0.0
        n = len(links)
        entropy = 0.0
        for lk in links.values():
            p = lk.conductivity / total_c
            if p > 0:
                entropy -= p * math.log2(p)
        # Normalizzata su [0, 1]
        return entropy / math.log2(n) if n > 1 else 0.0

    # ── Efficacia del flusso: rapporto tra conduzione utile e totale ──
    def flow_efficiency(self) -> float:
        """Quota di conduttività concentrata in link con basso latency."""
        links = self.physarum.links
        if not links:
            return 0


import unittest


class TestBioMeshOrchestrator(unittest.TestCase):

    def test_physarum_network_add_and_prune(self):
        net = PhysarumNetwork()
        link_a = net.add_link("A", "B")
        link_b = net.add_link("C", "D")

        self.assertEqual(link_a.conductivity, 1.0)
        self.assertEqual(len(net.links), 2)

        # Simula alta latenza su un link per forzarne il pruning
        link_b.latency_ms = PRUNING_LATENCY_MS + 100.0
        pruned = net.prune()

        self.assertIn(("C", "D"), pruned)
        self.assertNotIn(("C", "D"), net.links)
        self.assertIn(("A", "B"), net.links)

    def test_physarum_update_flow_boost_and_decay(self):
        net = PhysarumNetwork()
        link = net.add_link("X", "Y")
        initial_cond = link.conductivity

        # Flusso attivo con bassa latenza → boost
        net.update_flow("X", "Y", flow=5.0, latency_ms=10.0)
        self.assertGreater(link.conductivity, initial_cond)

        cond_after_boost = link.conductivity

        # Flusso nullo o alta latenza → decay
        net.update_flow("X", "Y", flow=0.0, latency_ms=999.0)
        self.assertLess(link.conductivity, cond_after_boost)

    def test_quorum_sensor_density_and_reached(self):
        sensor = QuorumSensor(threshold=0.5)

        # Nessun segnale → densità 0, quorum non raggiunto
        self.assertEqual(sensor.density(), 0.0)
        self.assertFalse(sensor.quorum_reached())

        # Emetti segnali sufficienti per raggiungere il quorum
        sensor.emit("node1", intensity=1.0)
        sensor.emit("node2", intensity=1.0)
        # total = 2.0, n = 2, threshold = 0.5 → density = min(1.0, 2.0/(2*0.5)) = 1.0
        self.assertEqual(sensor.density(), 1.0)
        self.assertTrue(sensor.quorum_reached())

        sensor.reset()
        self.assertEqual(sensor.density(), 0.0)

    def test_antigen_filter_valid_and_blacklist(self):
        filt = AntigenFilter()
        valid_id = "abcdefgh"  # lunghezza >= ANTIGEN_CHECKSUM_LEN (8)
        short_id = "abc"       # troppo corto

        self.assertTrue(filt.is_valid(valid_id))
        self.assertFalse(filt.is_valid(short_id))

        filt.blacklist_add(valid_id)
        self.assertFalse(filt.is_valid(valid_id))

    def test_epidemic_gossip_replicate_and_filter(self):
        gossip = EpidemicGossip()
        valid_payload = "validpayload123"  # >= 8 caratteri, non in blacklist

        copies = gossip.replicate(valid_payload)
        self.assertGreater(copies, 0)

        total_before = gossip.total_replicas()
        gossip.replicate(valid_payload)
        total_after = gossip.total_replicas()
        self.assertGreater(total_after, total_before)

        # Payload invalido (troppo corto) → nessuna replicazione
        result_invalid = gossip.replicate("short")
        self.assertEqual(result_invalid, 0)

    def test_symbiotic_leech_steal_and_utilization(self):
        leech = SymbioticLeech(host_id="host1", max_steal_pct=0.3)

        stolen = leech.steal(idle_cycles=100.0)
        # allowed = 100 * 0.3 = 30, min(30, 100) = 30
        self.assertEqual(stolen, 30.0)

        stolen2 = leech.steal(idle_cycles=50.0)
        # allowed = 50 * 0.3 = 15, min(15, 50) = 15
        self.assertEqual(stolen2, 15.0)

        # Totale rubato = 45, capacità host = 100 → utilization = 0.45
        self.assertAlmostEqual(leech.utilization(), 0.45)

    def test_mesh_entropy_empty_and_single_link(self):
        orch = BioMeshOrchestrator()

        # Rete vuota → entropia 0
        self.assertEqual(orch.mesh_entropy(), 0.0)

        # Un solo link → entropia normalizzata 0 (n=1, log2(1)=0 gestito)
        orch.physarum.add_link("A", "B")
        self.assertEqual(orch.mesh_entropy(), 0.0)

    def test_mesh_entropy_multiple_links(self):
        orch = BioMeshOrchestrator()
        orch.physarum.add_link("A", "B")
        orch.physarum.add_link("C", "D")
        orch.physarum.add_link("E", "F")

        entropy = orch.mesh_entropy()
        # Con conduttività uniformi (tutte 1.0), entropia normalizzata ≈ 1.0
        self.assertAlmostEqual(entropy, 1.0, places=5)


if __name__ == "__main__":
    unittest.main()
