# SPDX-License-Identifier: Apache-2.0
# tests/test_valenced_mycelium.py
"""Test esercitanti per shared/valenced_mycelium.py (ibridoPhysarum+valenza).

Questi test esistono anche per il registro di promozione: `find_exercising_tests`
li rileve e `promote_research_prototype.py --verify-installed` li usa per portare
il modulo dal tier "plausible" a "verified".
"""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from shared.valenced_mycelium import (VALENCE_PRUNING_LATENCY_MS,
                                      VALENCE_SUFFERING_THRESHOLD, ValencedLink,
                                      ValencedMycelium)


class ValencedMyceliumTests(unittest.TestCase):
    def test_link_starts_neutral(self):
        net = ValencedMycelium()
        link = net.add_link("A", "B")
        self.assertIsInstance(link, ValencedLink)
        self.assertEqual(link.conductivity, 1.0)
        self.assertEqual(link.valence, 0.0)

    def test_fast_link_positive_valence_boosts(self):
        net = ValencedMycelium()
        net.add_link("A", "B")
        net.update_flow("A", "B", flow=0.9, latency_ms=10.0)
        link = net.get_link("A", "B")
        self.assertGreater(link.valence, 0.0)
        self.assertGreater(link.conductivity, 1.0)

    def test_slow_link_negative_valence_decays(self):
        net = ValencedMycelium()
        net.add_link("A", "B")
        net.update_flow("A", "B", flow=0.1, latency_ms=450.0)
        link = net.get_link("A", "B")
        self.assertLess(link.valence, 0.0)
        self.assertLess(link.conductivity, 1.0)

    def test_suffering_link_pruned(self):
        net = ValencedMycelium()
        net.add_link("C", "D")
        for _ in range(3):
            net.update_flow("C", "D", flow=0.0, latency_ms=600.0, errors=2)
        pruned = net.prune()
        self.assertIn(("C", "D"), pruned)
        self.assertNotIn(("C", "D"), net.links)

    def test_valence_signal_bounded(self):
        net = ValencedMycelium()
        for lat, flow, err in [(0, 1, 0), (1000, 0, 5), (500, 0.5, 0), (0, 0, 0)]:
            v = net._valence_signal(lat, flow, err)
            self.assertGreaterEqual(v, -1.0)
            self.assertLessEqual(v, 1.0)

    def test_mean_valence_and_entropy(self):
        net = ValencedMycelium()
        net.add_link("A", "B")
        net.add_link("C", "D")
        net.update_flow("A", "B", flow=0.9, latency_ms=10.0)
        net.update_flow("C", "D", flow=0.9, latency_ms=10.0)
        self.assertGreater(net.mean_valence(), 0.0)
        self.assertAlmostEqual(net.mesh_entropy(), 1.0, places=5)

    def test_remove_link(self):
        net = ValencedMycelium()
        net.add_link("A", "B")
        self.assertTrue(net.remove_link("A", "B"))
        self.assertFalse(net.remove_link("A", "B"))


if __name__ == "__main__":
    unittest.main()