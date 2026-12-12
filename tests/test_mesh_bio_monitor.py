# SPDX-License-Identifier: Apache-2.0
# tests/test_mesh_bio_monitor.py
"""Test esercitanti per shared/mesh_bio_monitor.py (organo promosso in produzione).

Questi test esistono anche per il registro di promozione: `find_exercising_tests`
li rileva e `promote_research_prototype.py --verify-installed` li usa per
promuovere il modulo dal tier "plausible" a "verified". Esercitano l'API pubblica
dei quattro meccanismi (Physarum, Quorum, Gossip, Leech) e dell'orchestratore.
"""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from shared.mesh_bio_monitor import (CONDUCTIVITY_BOOST, CONDUCTIVITY_DECAY,
                                     PRUNING_LATENCY_MS, AntigenFilter,
                                     BioMeshOrchestrator, EpidemicGossip,
                                     PhysarumNetwork, QuorumSensor, SymbioticLeech)


class PhysarumNetworkTests(unittest.TestCase):
    def test_link_created_with_neutral_conductivity(self):
        net = PhysarumNetwork()
        link = net.add_link("A", "B")
        self.assertEqual(link.conductivity, 1.0)
        self.assertEqual(link.latency_ms, 0.0)
        self.assertIn(("A", "B"), net.links)

    def test_fast_link_boosts_slow_link_decays(self):
        """Sotto la soglia il condutto si rinforza; sopra, si atrofizza."""
        net = PhysarumNetwork()
        fast = net.add_link("A", "B")
        slow = net.add_link("C", "D")
        net.update_flow("A", "B", flow=0.9, latency_ms=10.0)
        net.update_flow("C", "D", flow=0.1, latency_ms=PRUNING_LATENCY_MS + 100)
        self.assertAlmostEqual(fast.conductivity, 1.0 * CONDUCTIVITY_BOOST, places=6)
        self.assertAlmostEqual(slow.conductivity, 1.0 * CONDUCTIVITY_DECAY, places=6)
        self.assertGreater(fast.conductivity, slow.conductivity)

    def test_prune_removes_high_latency_link(self):
        net = PhysarumNetwork()
        net.add_link("A", "B")
        net.add_link("C", "D")
        net.update_flow("C", "D", flow=0.0, latency_ms=PRUNING_LATENCY_MS + 50)
        pruned = net.prune()
        self.assertIn(("C", "D"), pruned)
        self.assertNotIn(("C", "D"), net.links)
        self.assertIn(("A", "B"), net.links)

    def test_total_conductivity_sums_links(self):
        net = PhysarumNetwork()
        net.add_link("A", "B")
        net.add_link("C", "D")
        self.assertAlmostEqual(net.total_conductivity(), 2.0, places=6)


class QuorumSensorTests(unittest.TestCase):
    def test_density_grows_with_signals(self):
        sensor = QuorumSensor(threshold=0.5)
        self.assertEqual(sensor.density(), 0.0)
        sensor.emit("node-1", intensity=1.0)
        self.assertGreater(sensor.density(), 0.0)

    def test_quorum_reached_when_density_above_threshold(self):
        sensor = QuorumSensor(threshold=0.5)
        self.assertFalse(sensor.quorum_reached())
        # Un solo nodo con intensita' alta basta a superare la soglia (n=1).
        sensor.emit("node-1", intensity=1.0)
        self.assertTrue(sensor.quorum_reached())

    def test_reset_clears_signals(self):
        sensor = QuorumSensor()
        sensor.emit("node-1")
        sensor.reset()
        self.assertEqual(sensor.density(), 0.0)


class EpidemicGossipTests(unittest.TestCase):
    def test_valid_payload_replicates(self):
        gossip = EpidemicGossip()
        copies = gossip.replicate("payload-valido-123")
        self.assertGreater(copies, 0)
        self.assertGreater(gossip.total_replicas(), 0)

    def test_short_payload_is_rejected_by_antigen_filter(self):
        gossip = EpidemicGossip()
        # Un payload troppo corto non passa il filtro antigenico.
        copies = gossip.replicate("corto")
        self.assertEqual(copies, 0)

    def test_blacklisted_payload_is_rejected(self):
        filt = AntigenFilter(blacklist={"bad-payload-id"})
        self.assertFalse(filt.is_valid("bad-payload-id"))
        self.assertTrue(filt.is_valid("good-payload-id"))


class SymbioticLeechTests(unittest.TestCase):
    def test_steal_is_capped_by_max_pct(self):
        leech = SymbioticLeech(host_id="host", max_steal_pct=0.3)
        stolen = leech.steal(idle_cycles=100.0)
        self.assertAlmostEqual(stolen, 30.0, places=6)

    def test_utilization_reflects_stolen_cycles(self):
        leech = SymbioticLeech(host_id="host", max_steal_pct=0.5)
        leech.steal(idle_cycles=100.0)  # ruba 50
        self.assertAlmostEqual(leech.utilization(), 50.0 / 100.0, places=6)


class BioMeshOrchestratorTests(unittest.TestCase):
    def test_orchestrator_holds_all_organs(self):
        orch = BioMeshOrchestrator()
        self.assertIsInstance(orch.physarum, PhysarumNetwork)
        self.assertIsInstance(orch.quorum, QuorumSensor)
        self.assertIsInstance(orch.gossip, EpidemicGossip)

    def test_mesh_entropy_uniform_for_equal_conductivity(self):
        orch = BioMeshOrchestrator()
        orch.physarum.add_link("A", "B")
        orch.physarum.add_link("C", "D")
        # Due link con conduttivita' identica: distribuzione uniforme -> entropia 1.
        self.assertAlmostEqual(orch.mesh_entropy(), 1.0, places=5)

    def test_mesh_entropy_empty_network(self):
        orch = BioMeshOrchestrator()
        self.assertEqual(orch.mesh_entropy(), 0.0)

    def test_register_leech(self):
        orch = BioMeshOrchestrator()
        orch.register_leech("edge-1", host_id="core")
        self.assertIn("edge-1", orch._leeches)


if __name__ == "__main__":
    unittest.main()