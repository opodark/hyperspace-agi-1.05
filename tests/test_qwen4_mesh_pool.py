# SPDX-License-Identifier: Apache-2.0
"""Test per il pool virtuale e routing context-aware Qwen4-35B Heretic + Strata."""
import sys
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "control-plane"))

from cp import mesh as cp_mesh  # noqa: E402
from shared.qwen4_mesh_pool import (  # noqa: E402
    VIRTUAL_POOL_IDS,
    estimate_node_ctx_cap,
    estimate_request_tokens,
    is_heretic_variant,
    is_qwen4_35b_model,
    is_virtual_pool_id,
    pick_best_qwen4_model,
    resolve_direct_pool_model,
    resolve_pool_candidates,
    virtual_pool_entries,
)


ASUS_NODE = {
    "node_id": "asus-v16-0001",
    "endpoint": "http://100.64.31.18:8084",
    "status": "active",
    "tier": "hub",
    "engine": "strata",
    "backend_type": "inference_server",
    "vram_gb": 8.0,
    "system_ram_gb": 48.0,
    "degraded": False,
    "uptime_s": 7200,
    "active_requests": 0,
    "queued_requests": 0,
    "capacity": 1.0,
}

OMEN_NODE = {
    "node_id": "hp-omen-0002",
    "endpoint": "http://100.104.238.125:8084",
    "status": "active",
    "tier": "hub",
    "engine": "strata",
    "backend_type": "inference_server",
    "vram_gb": 8.0,
    "system_ram_gb": 32.0,
    "degraded": False,
    "uptime_s": 3600,
    "active_requests": 0,
    "queued_requests": 0,
    "capacity": 1.0,
}

MAC_NODE = {
    "node_id": "mac-air-0003",
    "endpoint": "http://100.81.234.102:8084",
    "status": "active",
    "tier": "hub",
    "engine": "strata",
    "backend_type": "inference_server",
    "vram_gb": 16.0,
    "system_ram_gb": 16.0,
    "degraded": False,
    "uptime_s": 5400,
    "active_requests": 0,
    "queued_requests": 0,
    "capacity": 1.0,
}

PER_NODE_3 = [
    {"node_id": "asus-v16-0001", "base_model": "qwen4-35b-a3b-heretic-ud-iq4_xs"},
    {"node_id": "hp-omen-0002", "base_model": "qwen4-35b-a3b-heretic-ud-iq3_xxs"},
    {"node_id": "mac-air-0003", "base_model": "qwen4-35b-a3b-heretic-reap-ud-iq2_m"},
]


class Qwen4PoolHelpersTests(unittest.TestCase):
    def test_identificazione_modelli_e_pool(self):
        for pid in VIRTUAL_POOL_IDS:
            self.assertTrue(is_virtual_pool_id(pid))
            self.assertFalse(is_qwen4_35b_model(pid))

        self.assertTrue(is_qwen4_35b_model("qwen4-35b-a3b-ud-iq3_xxs"))
        self.assertTrue(is_qwen4_35b_model("qwen4-35b-a3b-heretic-ud-iq4_xs"))
        self.assertTrue(is_qwen4_35b_model("qwen4-35b-a3b-heretic-reap-ud-iq2_m"))
        self.assertFalse(is_qwen4_35b_model("flint-1.1:latest"))

        self.assertTrue(is_heretic_variant("qwen4-35b-a3b-heretic-ud-iq4_xs"))
        self.assertFalse(is_heretic_variant("qwen4-35b-a3b-ud-iq3_xxs"))

    def test_tetto_contesto_per_nodo(self):
        self.assertEqual(estimate_node_ctx_cap(ASUS_NODE), 131072)
        self.assertEqual(estimate_node_ctx_cap(OMEN_NODE), 65536)
        self.assertEqual(estimate_node_ctx_cap(MAC_NODE), 32768)
        self.assertEqual(estimate_node_ctx_cap({"vram_gb": 8.0, "engine": "ollama"}), 8192)
        self.assertEqual(estimate_node_ctx_cap({"vram_gb": 16.0, "engine": "ollama"}), 32768)

    def test_virtual_pool_entries_attivo_solo_se_presente_qwen4(self):
        self.assertEqual(virtual_pool_entries(["flint-1.1:latest"], []), [])
        pools = virtual_pool_entries(["qwen4-35b-a3b-ud-iq3_xxs"], [])
        self.assertEqual(tuple(pools), VIRTUAL_POOL_IDS)

    def test_stima_token_richiesta(self):
        self.assertEqual(estimate_request_tokens([{"role": "user", "content": "ciao"}]), 1025)
        self.assertEqual(estimate_request_tokens([{"role": "user", "content": "a" * 30000}], requested_ctx=4096), 11024)
        self.assertEqual(estimate_request_tokens([{"role": "user", "content": "ciao"}], requested_ctx=49152), 49152)


class Qwen4PoolRoutingTests(unittest.TestCase):
    def test_filtro_contesto_esclude_mac_e_poi_omen(self):
        nodes = [ASUS_NODE, OMEN_NODE, MAC_NODE]

        c_small, m_small = resolve_pool_candidates("qwen4-35b", nodes, PER_NODE_3, required_ctx=8192)
        self.assertEqual({n["node_id"] for n in c_small}, {"asus-v16-0001", "hp-omen-0002", "mac-air-0003"})
        self.assertEqual(m_small["mac-air-0003"], "qwen4-35b-a3b-heretic-reap-ud-iq2_m")

        c_mid, _ = resolve_pool_candidates("qwen4-35b", nodes, PER_NODE_3, required_ctx=48000)
        self.assertEqual({n["node_id"] for n in c_mid}, {"asus-v16-0001", "hp-omen-0002"})

        c_deep, m_deep = resolve_pool_candidates("qwen4-35b", nodes, PER_NODE_3, required_ctx=100000)
        self.assertEqual([n["node_id"] for n in c_deep], ["asus-v16-0001"])
        self.assertEqual(m_deep["asus-v16-0001"], "qwen4-35b-a3b-heretic-ud-iq4_xs")

    def test_preferenza_heretic_e_fallback_grazioso(self):
        mixed_per_node = [
            {"node_id": "asus-v16-0001", "base_model": "qwen4-35b-a3b-ud-iq3_xxs"},
            {"node_id": "hp-omen-0002", "base_model": "qwen4-35b-a3b-heretic-ud-iq3_xxs"},
        ]
        c_heretic, _ = resolve_pool_candidates("qwen4-35b-heretic", [ASUS_NODE, OMEN_NODE], mixed_per_node)
        self.assertEqual([n["node_id"] for n in c_heretic], ["hp-omen-0002"])

        only_base = [{"node_id": "asus-v16-0001", "base_model": "qwen4-35b-a3b-ud-iq3_xxs"}]
        c_fb, m_fb = resolve_pool_candidates("qwen4-35b-heretic", [ASUS_NODE], only_base)
        self.assertEqual([n["node_id"] for n in c_fb], ["asus-v16-0001"])
        self.assertEqual(m_fb["asus-v16-0001"], "qwen4-35b-a3b-ud-iq3_xxs")

    def test_pick_best_e_direct_pool(self):
        models = [
            "qwen4-35b-a3b-ud-iq3_xxs",
            "qwen4-35b-a3b-heretic-ud-iq4_xs",
            "qwen4-35b-a3b-heretic-reap-ud-iq2_m",
        ]
        self.assertEqual(pick_best_qwen4_model(models, "qwen4-35b:deep"), "qwen4-35b-a3b-heretic-ud-iq4_xs")
        self.assertEqual(pick_best_qwen4_model(models, "qwen4-35b:fast"), "qwen4-35b-a3b-heretic-reap-ud-iq2_m")
        self.assertEqual(resolve_direct_pool_model("qwen4-35b", [], "qwen4-35b-a3b-ud-iq3_xxs"), "qwen4-35b-a3b-ud-iq3_xxs")

    def test_rank_candidate_nodes_deep_e_risoluzione_modello_reale(self):
        old_ctx = cp_mesh._contesto
        cp_mesh._contesto = SimpleNamespace(
            advanced_config={},
            recent_routing_lock=threading.Lock(),
            aggregate_mesh_models=lambda: {"bare": [], "per_node": PER_NODE_3},
            latest_metrics=lambda nid: None,
            recent_ts=lambda nid: 0.0,
            score_terms_breakdown=lambda b: 0.0,
            models_cache={},
            rimuovi_campioni=lambda nid, m: None,
        )
        try:
            ranked = cp_mesh._rank_candidate_nodes(
                [MAC_NODE, OMEN_NODE, ASUS_NODE],
                model="qwen4-35b:deep",
                required_ctx=8192,
            )
            self.assertEqual(ranked[0]["node_id"], "asus-v16-0001")
            self.assertEqual(ranked[0]["_resolved_pool_model"], "qwen4-35b-a3b-heretic-ud-iq4_xs")
            self.assertEqual(len(ranked), 3)
        finally:
            cp_mesh._contesto = old_ctx


if __name__ == "__main__":
    unittest.main()
