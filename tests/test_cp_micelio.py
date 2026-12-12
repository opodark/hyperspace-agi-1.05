# SPDX-License-Identifier: Apache-2.0
# tests/test_cp_micelio.py
"""Test di unità per control-plane/cp/micelio.py.

Esercitano l'adapter micelio<->battito contro lo stato vivo del control-plane
(`cp.mesh`, `cp.metriche`) con iniezione di samples: nessun filo, nessuna rete.
"""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
CP_PATH = ROOT / "control-plane"
if str(CP_PATH) not in sys.path:
    sys.path.insert(0, str(CP_PATH))

import cp.mesh as mesh
import cp.metriche as metriche
import cp.micelio as micelio

LOCAL = "localnode01abcdef"
PEER_A = "peerAAAAAAAAaa"
PEER_B = "peerBBBBBBBBbb"


class MicelioTickTests(unittest.TestCase):
    def setUp(self):
        # Stato pulito: il modulo e' un singleton, i test non devono ereditarsi.
        micelio._net._links.clear()
        micelio._state.update({
            "running": False, "cycle": 0, "last_tick": None,
            "links": {}, "mesh_entropy": 0.0, "active_nodes": 0,
        })
        self._orig_local = mesh._LOCAL_NODE_ID
        self._orig_nodes = dict(mesh._nodes_by_id)
        self._orig_metrics = dict(metriche._node_metrics_cache)
        mesh._LOCAL_NODE_ID = LOCAL

    def tearDown(self):
        mesh._LOCAL_NODE_ID = self._orig_local
        mesh._nodes_by_id.clear()
        mesh._nodes_by_id.update(self._orig_nodes)
        metriche._node_metrics_cache.clear()
        metriche._node_metrics_cache.update(self._orig_metrics)
        micelio._net._links.clear()

    def test_alive_nodes_boost_and_record_latency(self):
        """Sotto la soglia di potatura (500ms) un nodo e' vivo: il condutto si
        rinforza a ogni giro e la latenza misurata resta tracciata. L'organo
        rinforza in modo binario, quindi 10ms e 400ms crescono allo stesso modo;
        la differenziazione veloce/lento vive nella soglia, non sotto di essa."""
        samples = {
            PEER_A: {"latency_ms_ewma": 10.0, "status": "ok"},
            PEER_B: {"latency_ms_ewma": 400.0, "status": "ok"},
        }
        micelio.tick(samples)
        micelio.tick(samples)
        links = micelio.snapshot()["links"]
        key_a = f"{LOCAL[:12]}->{PEER_A[:12]}"
        key_b = f"{LOCAL[:12]}->{PEER_B[:12]}"
        self.assertIn(key_a, links)
        self.assertIn(key_b, links)
        # Entrambi vivi: la conduzione e' salita sopra il valore neutro di 1.0.
        self.assertGreater(links[key_a]["conductivity"], 1.0)
        self.assertGreater(links[key_b]["conductivity"], 1.0)
        self.assertEqual(links[key_a]["latency_ms"], 10.0)
        self.assertEqual(links[key_b]["latency_ms"], 400.0)
        self.assertEqual(micelio.snapshot()["active_nodes"], 2)
        self.assertEqual(micelio.snapshot()["cycle"], 2)

    def test_slow_node_is_pruned_over_time(self):
        """Oltre PRUNING_LATENCY_MS l'organo pota il condutto: un nodo a 900ms
        e' sopra la soglia (500) e viene rimosso dal prune dell'organo stessa."""
        samples = {PEER_B: {"latency_ms_ewma": 900.0, "status": "ok"}}
        for _ in range(60):
            snap = micelio.tick(samples)
        key_b = f"{LOCAL[:12]}->{PEER_B[:12]}"
        # 900 > 500: prune() dell'organo lo elimina gia' al primo giro.
        self.assertNotIn(key_b, snap["links"])

    def test_vanished_node_loses_its_link(self):
        """Un nodo che esce dal registro perde l'arco: la rete non ricorda i morti."""
        snap = micelio.tick({PEER_A: {"latency_ms_ewma": 10.0}})
        self.assertEqual(len(snap["links"]), 1)
        # Secondo giro con PEER_A assente dai samples: l'arco deve sparire.
        snap2 = micelio.tick({})
        self.assertEqual(snap2["links"], {})
        self.assertEqual(snap2["active_nodes"], 0)

    def test_entropy_is_uniform_for_single_link_and_grows_with_balance(self):
        """Entropia: 0 con un solo arco (degenerata), 1.0 con conduttività uniformi."""
        # Un arco: l'entropia di Shannon su una distribuzione degenerata e' 0
        # per definizione (log2(1)=0). Il valore viene dalla rete, non dal
        # rounding della snapshot.
        micelio.tick({PEER_A: {"latency_ms_ewma": 5.0}})
        self.assertEqual(micelio._orchestrator.mesh_entropy(), 0.0)
        micelio.tick({PEER_A: {"latency_ms_ewma": 5.0}, PEER_B: {"latency_ms_ewma": 5.0}})
        # Due archi nutiti allo stesso modo: distribuzione uniforme -> entropia 1.
        # (5ms non e' 0: il flow pesato differisce di poco tra i due, quindi la
        # uniformita' e' asintotica, non esatta.)
        self.assertAlmostEqual(micelio._orchestrator.mesh_entropy(), 1.0, places=2)
        self.assertAlmostEqual(micelio.snapshot()["mesh_entropy"], 1.0, places=2)

    def test_local_node_never_gets_an_arc(self):
        """Il nodo locale non e' un peer: non deve crearsi un arco su se stesso."""
        samples = {LOCAL: {"latency_ms_ewma": 1.0}, PEER_A: {"latency_ms_ewma": 10.0}}
        snap = micelio.tick(samples)
        for key in snap["links"]:
            self.assertNotIn(f"{LOCAL[:12]}->{LOCAL[:12]}", key)
        self.assertEqual(len(snap["links"]), 1)

    def test_snapshot_is_json_serializable(self):
        import json
        micelio.tick({PEER_A: {"latency_ms_ewma": 10.0, "vram_gb": 8}})
        payload = json.dumps(micelio.snapshot())
        self.assertIn("mesh_entropy", payload)
        self.assertIn("->", payload)


if __name__ == "__main__":
    unittest.main()