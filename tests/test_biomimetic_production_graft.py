# SPDX-License-Identifier: Apache-2.0
"""Chaos, fault-injection & production integration tests for Operazione Bio-Graft (Branch A + Branch B)."""

from __future__ import annotations

import sys
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "control-plane") not in sys.path:
    sys.path.insert(0, str(ROOT / "control-plane"))

from cp import inferenza as cp_inferenza  # noqa: E402
from cp import mesh as cp_mesh  # noqa: E402
from shared.bio_runtime import get_bio_runtime, reset_bio_runtime  # noqa: E402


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
    "capacity": 2,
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
    "capacity": 2,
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
    "capacity": 1,
}

PER_NODE_3 = [
    {"node_id": "asus-v16-0001", "base_model": "qwen4-35b-a3b-heretic-ud-iq4_xs"},
    {"node_id": "hp-omen-0002", "base_model": "qwen4-35b-a3b-heretic-ud-iq3_xxs"},
    {"node_id": "mac-air-0003", "base_model": "qwen4-35b-a3b-heretic-reap-ud-iq2_m"},
]


class BranchAVascularGraftTests(unittest.TestCase):
    def setUp(self):
        reset_bio_runtime()
        self._old_ctx = cp_mesh._contesto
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

    def tearDown(self):
        cp_mesh._contesto = self._old_ctx
        reset_bio_runtime()

    def test_strata_502_trips_breaker_and_diverts_virtual_pool_to_healthy_peer(self):
        """Simulates 3 consecutive Strata 502 errors on ASUS and verifies automatic failover to OMEN."""
        # Baseline: ASUS wins qwen4-35b:deep thanks to 128k context
        initial = cp_mesh._rank_candidate_nodes(
            [MAC_NODE, OMEN_NODE, ASUS_NODE],
            model="qwen4-35b:deep",
            required_ctx=8192,
        )
        self.assertEqual(initial[0]["node_id"], "asus-v16-0001")

        # Simulate 3 real HTTP 502 responses through cp.inferenza._call_ollama_one
        cp_inferenza.collega("priv", mock.Mock(), "cp-node", "pub", lambda r: None)
        self.addCleanup(cp_inferenza.collega, None, None, None, None, None)

        bad_resp = mock.Mock(status_code=502, text="<html>502 Bad Gateway</html>")
        bad_resp.json.side_effect = ValueError("No JSON")
        with mock.patch.object(cp_inferenza, "make_request_headers", return_value={}), \
             mock.patch.object(cp_inferenza.requests, "post", return_value=bad_resp):
            for _ in range(3):
                with self.assertRaises(ValueError):
                    cp_inferenza._call_ollama_one(
                        ASUS_NODE["endpoint"],
                        {"model": "qwen4-35b-a3b-heretic-ud-iq4_xs", "messages": []},
                        sign=True,
                        node_id="asus-v16-0001",
                    )

        snap = get_bio_runtime().vascular.snapshot()
        asus_bio = snap["nodes"]["asus-v16-0001"]
        self.assertEqual(asus_bio["breaker_state"], "OPEN")
        self.assertLess(asus_bio["conductivity"], 1.0)

        # Next routing decision must skip OPEN ASUS and promote healthy OMEN
        diverted = cp_mesh._rank_candidate_nodes(
            [MAC_NODE, OMEN_NODE, ASUS_NODE],
            model="qwen4-35b:deep",
            required_ctx=8192,
        )
        diverted_ids = [n["node_id"] for n in diverted]
        self.assertNotIn("asus-v16-0001", diverted_ids)
        self.assertEqual(diverted[0]["node_id"], "hp-omen-0002")
        self.assertEqual(diverted[0]["_resolved_pool_model"], "qwen4-35b-a3b-heretic-ud-iq3_xxs")

    def test_survival_reflex_never_returns_empty_when_all_breakers_open(self):
        """If every node trips OPEN simultaneously, vascular governor probes the oldest-failed peer."""
        bio = get_bio_runtime().vascular
        for nid in ("asus-v16-0001", "hp-omen-0002", "mac-air-0003"):
            for _ in range(3):
                bio.record_outcome(nid, ok=False, latency_s=10.0, error="HTTP 502")

        ranked = cp_mesh._rank_candidate_nodes(
            [ASUS_NODE, OMEN_NODE, MAC_NODE],
            model="qwen4-35b",
            required_ctx=8192,
        )
        self.assertEqual(len(ranked), 1)
        self.assertGreaterEqual(bio.snapshot()["stats"]["survival_probes"], 1)

    def test_physarum_reinforcement_and_pid_homeostasis_shift_affinity(self):
        """Fast completions reinforce Physarum + PID while slow completions contract PID scale."""
        bio = get_bio_runtime().vascular
        # OMEN responds fast (1.2s), ASUS responds sluggishly (70s > 25s target)
        for _ in range(4):
            bio.record_outcome("hp-omen-0002", ok=True, latency_s=1.2)
            bio.record_outcome("asus-v16-0001", ok=True, latency_s=70.0)

        snap = bio.snapshot()["nodes"]
        self.assertGreater(snap["hp-omen-0002"]["conductivity"], snap["asus-v16-0001"]["conductivity"])
        self.assertLess(snap["asus-v16-0001"]["pid_scale"], 1.0)
        self.assertGreater(snap["hp-omen-0002"]["vascular_multiplier"], snap["asus-v16-0001"]["vascular_multiplier"])

        ranked = cp_mesh._rank_candidate_nodes(
            [ASUS_NODE, OMEN_NODE],
            model="qwen4-35b",
            required_ctx=8192,
        )
        self.assertEqual(ranked[0]["node_id"], "hp-omen-0002")

    def test_mesh_biomimetics_endpoint_exposes_live_telemetry(self):
        from flask import Flask
        app = Flask(__name__)
        cp_mesh._nodes_by_id.clear()
        cp_mesh._nodes_by_id["asus-v16-0001"] = dict(ASUS_NODE)
        cp_mesh.monta(
            app,
            advanced_config={},
            recent_routing_lock=threading.Lock(),
            aggregate_mesh_models=lambda: {"bare": [], "per_node": PER_NODE_3},
            latest_metrics=lambda nid: None,
            recent_ts=lambda nid: 0.0,
            score_terms_breakdown=lambda b: 0.0,
            local_node_id="local-test",
            models_cache={},
            rimuovi_campioni=lambda nid, m=None: None,
        )
        get_bio_runtime().vascular.record_outcome("asus-v16-0001", ok=True, latency_s=2.0)
        client = app.test_client()
        resp = client.get("/mesh/biomimetics")
        self.assertEqual(resp.status_code, 200)
        body = resp.get_json()
        self.assertTrue(body["ok"])
        self.assertIn("vascular", body)
        self.assertIn("metabolism", body)
        self.assertIn("epigenetics", body)
        self.assertIn("asus-v16-0001", body["vascular"]["nodes"])


class BranchBSymbioticMetabolismGraftTests(unittest.TestCase):
    def setUp(self):
        reset_bio_runtime()

    def tearDown(self):
        reset_bio_runtime()

    def test_quorum_sensor_allows_idle_cluster_and_blocks_saturated_cluster(self):
        met = get_bio_runtime().metabolism
        # Idle 3-node cluster -> high autoinducer secretion -> quorum reached
        met.update_host_vitals([ASUS_NODE, OMEN_NODE, MAC_NODE])
        q_ok = met.check_heavy_quorum("autonomous_mission_tick")
        self.assertTrue(q_ok["allowed"])
        self.assertGreaterEqual(q_ok["density"], q_ok["threshold"])
        self.assertEqual(len(q_ok["viable_hosts"]), 3)

        # Saturate all 3 hosts -> autoinducer drops & viable hosts become empty -> quorum blocked
        saturated = [
            {**ASUS_NODE, "active_requests": 2, "capacity": 2, "saturation": 1.0},
            {**OMEN_NODE, "active_requests": 2, "capacity": 2, "saturation": 1.0},
            {**MAC_NODE, "active_requests": 1, "capacity": 1, "saturation": 1.0},
        ]
        met.update_host_vitals(saturated)
        q_blocked = met.check_heavy_quorum("autonomous_mission_tick")
        self.assertFalse(q_blocked["allowed"])

    def test_parasitic_lease_yields_immediately_on_foreground_activity_and_saturation(self):
        met = get_bio_runtime().metabolism
        met.update_host_vitals([ASUS_NODE, OMEN_NODE])

        tasks = [
            {"task_id": "t1", "role": "coder", "title": "Task 1", "dependencies": []},
            {"task_id": "t2", "role": "coder", "title": "Task 2", "dependencies": []},
        ]
        selected, leases = met.plan_wave_dispatch("mission-test-1", tasks, max_concurrency=2)
        self.assertEqual(len(selected), 2)
        self.assertEqual(len(leases), 2)
        self.assertEqual(met.snapshot()["active_leases_count"], 2)

        # User chat arrives in foreground -> immediate symbiotic reflex revokes all leases
        revoked = met.notify_foreground_activity()
        self.assertEqual(sorted(revoked), sorted(leases))
        self.assertEqual(met.snapshot()["active_leases_count"], 0)
        self.assertEqual(met.snapshot()["stats"]["leases_reclaimed_foreground"], 2)

    def test_mission_controller_executes_dag_with_work_stealing_and_zero_leaked_leases(self):
        import tempfile
        from shared.mission import MissionStore
        from shared.mission_controller import MissionController

        met = get_bio_runtime().metabolism
        met.update_host_vitals([ASUS_NODE, OMEN_NODE, MAC_NODE])

        with tempfile.TemporaryDirectory() as tmp:
            store = MissionStore(tmp)
            mission = store.create("Build biomimetic DAG synthesis", ["all tasks verified"])

            # T2 unlocks both T4 and T5 (highest downstream fan-out = 2), while T1 and T3 have fan-out 0/1
            plan_tasks = [
                {"key": "t1", "role": "repo-analyst", "title": "Leaf scan", "instruction": "scan", "dependencies": []},
                {"key": "t2", "role": "coder", "title": "Core substrate", "instruction": "build core", "dependencies": []},
                {"key": "t3", "role": "worker", "title": "Aux check", "instruction": "aux", "dependencies": []},
                {"key": "t4", "role": "coder", "title": "Branch A", "instruction": "a", "dependencies": ["t2"]},
                {"key": "t5", "role": "verifier", "title": "Branch B", "instruction": "b", "dependencies": ["t2", "t3"]},
            ]
            events = []
            execution_order = []

            def fake_planner(_m, _reason=""):
                return plan_tasks

            def fake_worker(task, _m):
                execution_order.append(task["task_id"])
                return {"ok": True, "output": f"done:{task['task_id']}", "artifacts": [], "model": "qwen4-35b", "tokens": 32}

            def fake_verifier(_scope, **_kw):
                return {"verdict": "pass", "reason": "verified"}

            controller = MissionController(
                store,
                planner=fake_planner,
                worker=fake_worker,
                verifier=fake_verifier,
                concurrency=2,
                on_event=lambda ev, mid, det: events.append((ev, det)),
            )
            summary = controller.run(mission["id"])
            self.assertEqual(summary["status"], "done")
            # High fan-out bottleneck t2 must be scheduled in the very first wave (concurrency=2)
            self.assertIn("t2", execution_order[:2])

            bio_events = [det for ev, det in events if ev == "bio_wave_dispatch"]
            self.assertGreaterEqual(len(bio_events), 2)

            # All leases must be yielded back cleanly after waves complete (zero leaks)
            st = controller.status()
            self.assertIn("biomimetic_metabolism", st)
            bio_snap = st["biomimetic_metabolism"]
            self.assertEqual(bio_snap["active_leases_count"], 0)
            self.assertGreaterEqual(bio_snap["stats"]["leases_acquired"], 4)
            self.assertEqual(bio_snap["stats"]["leases_acquired"], bio_snap["stats"]["leases_yielded"])
            self.assertGreaterEqual(bio_snap["stats"]["work_steal_events"], 1)

    def test_feature_flag_off_restores_classic_passthrough(self):
        with mock.patch.dict("os.environ", {"HYPERSPACE_BIOMESH_ENABLED": "false"}):
            bio = get_bio_runtime()
            bio.vascular.record_outcome("asus-v16-0001", ok=False, latency_s=10.0, error="502")
            bio.vascular.record_outcome("asus-v16-0001", ok=False, latency_s=10.0, error="502")
            bio.vascular.record_outcome("asus-v16-0001", ok=False, latency_s=10.0, error="502")
            # Even with 3 failures, disabled flag passes candidates untouched
            cands = bio.vascular.filter_and_rank_candidates([ASUS_NODE, OMEN_NODE])
            self.assertEqual([c["node_id"] for c in cands], ["asus-v16-0001", "hp-omen-0002"])


class BranchCEpigeneticMemoryGraftTests(unittest.TestCase):
    def setUp(self):
        reset_bio_runtime()

    def tearDown(self):
        reset_bio_runtime()

    def test_acetylation_amplifies_and_methylation_silences_for_planner_guidance(self):
        epi = get_bio_runtime().epigenetics
        # Verified success acetylates pattern & deposits success pheromone
        ok_res = epi.record_verdict(
            "m1", "t-ok", role="coder", model="qwen4-35b", verdict="pass", reason="tests green"
        )
        self.assertEqual(ok_res["mark"], "ACETYLATION")
        self.assertGreater(ok_res["effective_weight"], 1.0)
        self.assertFalse(ok_res["is_silenced"])

        # Repeated failures methylate pattern until silenced
        epi.record_verdict(
            "m1", "t-bad-1", role="worker", model="broken-model", verdict="fail", reason="timeout"
        )
        bad_res = epi.record_verdict(
            "m1", "t-bad-2", role="worker", model="broken-model", verdict="fail", reason="502"
        )
        self.assertEqual(bad_res["mark"], "METHYLATION")
        self.assertTrue(bad_res["is_silenced"])

        ranked = epi.rank_candidates([ok_res["pattern_key"], bad_res["pattern_key"]])
        self.assertEqual([r["key"] for r in ranked], [ok_res["pattern_key"]])

        guidance = epi.planner_guidance()
        self.assertTrue(any(p["pattern"] == ok_res["pattern_key"] for p in guidance["preferred"]))
        self.assertIn(bad_res["pattern_key"], guidance["silenced"])
        self.assertIn(ok_res["pattern_key"], guidance["hint"])
        self.assertIn(bad_res["pattern_key"], guidance["hint"])

        snap = epi.snapshot()
        self.assertGreaterEqual(snap["pheromone_success"]["active_signals_count"], 1)
        self.assertGreaterEqual(snap["pheromone_failure"]["active_signals_count"], 1)

    def test_synaptic_decay_protects_goal_hub_and_prunes_weak_nodes(self):
        from shared.bio_runtime import EpigeneticMemoryGovernor
        epi = EpigeneticMemoryGovernor(decay_rate=0.6)
        epi.mark_hub("goal:m-hub")
        epi.synaptic.register_node("transient:leaf", initial_salience=0.1)

        result = epi.decay_epoch(epochs=5)
        self.assertIn("transient:leaf", result["pruned_salience_nodes"])
        self.assertNotIn("goal:m-hub", result["pruned_salience_nodes"])
        self.assertIn("goal:m-hub", epi.synaptic._salience_map)

    def test_mission_controller_applies_epigenetic_marks_and_preserves_causal_audit_dag(self):
        import tempfile
        from shared.causal_memory_graph import CausalMemoryGraph
        from shared.mission import MissionStore
        from shared.mission_controller import MissionController

        cg = CausalMemoryGraph(db_path=":memory:")
        events = []
        with tempfile.TemporaryDirectory() as tmp:
            store = MissionStore(tmp)
            mission = store.create("Epigenetic DAG mission", ["audit intact"])
            controller = MissionController(
                store,
                planner=lambda _m, _r="": [
                    {"key": "t1", "role": "coder", "title": "Build", "instruction": "build", "dependencies": []},
                    {"key": "t2", "role": "verifier", "title": "Verify", "instruction": "verify", "dependencies": ["t1"]},
                ],
                worker=lambda task, _m: {
                    "ok": True,
                    "output": f"done:{task['task_id']}",
                    "artifacts": [],
                    "model": "qwen4-35b",
                    "tokens": 16,
                },
                verifier=lambda _scope, **_kw: {"verdict": "pass", "reason": "ok"},
                causal_graph=cg,
                on_event=lambda ev, _mid, det: events.append((ev, det)),
            )
            summary = controller.run(mission["id"])
            self.assertEqual(summary["status"], "done")

            epi_events = [det for ev, det in events if ev == "bio_epigenetic_mark"]
            self.assertEqual(len(epi_events), 2)
            self.assertTrue(all(e["mark"] == "ACETYLATION" for e in epi_events))

            st = controller.status()
            self.assertIn("biomimetic_epigenetics", st)
            epi_snap = st["biomimetic_epigenetics"]
            self.assertEqual(epi_snap["stats"]["acetylations"], 2)
            self.assertGreaterEqual(epi_snap["stats"]["decay_epochs"], 1)

            subgraph = controller.export_mission_causal_subgraph(mission["id"])
            self.assertIn(f"goal:{mission['id']}", subgraph["nodes"])
            self.assertIn("epigenetic_states", subgraph)
            self.assertGreater(
                subgraph["epigenetic_states"][f"task:{mission['id']}:t1"]["effective_weight"],
                1.0,
            )


if __name__ == "__main__":
    unittest.main()
