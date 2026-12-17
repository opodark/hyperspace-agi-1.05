# SPDX-License-Identifier: Apache-2.0
"""Test suite per il Motore Notturno Sovrano (HP OMEN 16 & Mesh HyperSpace)."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from shared.dream_visual import parse_dream, filtra_dream
from shared.resumable_state_machine import CheckpointStore, ResumableStateMachine, RunState, ExecutionStatus
import scripts.omen_allnight_sovereign as allnight
from scripts.omen_allnight_sovereign import (
    is_thermal_safe,
    get_nightly_status,
    AUTONOMOUS_DEV_TASKS,
    IMAGE_SCENARIOS,
    run_autonomous_dev_distillation,
    run_nightly_dreams,
)


class TestOmenAllnightSovereign(unittest.TestCase):
    def setUp(self):
        # I log notturni veri (node_stream, dataset CoT, audit...) alimentano il Cockpit:
        # i test scrivono in una cartella temporanea, non in data/.
        self._tmp = tempfile.TemporaryDirectory(prefix="omen_allnight_test_")
        tmp = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        for name in ("STATE_FILE", "AUDIT_LOG", "COT_DATASET", "DREAM_LOG", "IMAGE_LOG", "NODE_STREAM_LOG"):
            patcher = patch.object(allnight, name, tmp / getattr(allnight, name).name)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.research_dir = tmp / "research"

    def test_thermal_safety_check(self):
        with patch("pathlib.Path.exists", return_value=False):
            self.assertTrue(is_thermal_safe())

    def test_nightly_status_structure(self):
        st = get_nightly_status()
        self.assertEqual(st.get("status"), "online")
        self.assertIn("metrics", st)
        self.assertIn("total_cot_samples", st["metrics"])
        self.assertIn("thermal_safe", st["metrics"])

    def test_autonomous_dev_tasks_configuration(self):
        self.assertGreaterEqual(len(AUTONOMOUS_DEV_TASKS), 4)
        for t in AUTONOMOUS_DEV_TASKS:
            self.assertIn("topic", t)
            self.assertIn("prompt", t)
            self.assertIn("<think>", t["prompt"])

    def test_image_scenarios_configuration(self):
        self.assertGreaterEqual(len(IMAGE_SCENARIOS), 4)
        for s in IMAGE_SCENARIOS:
            self.assertIn("title", s)
            self.assertIn("prompt", s)
            self.assertIn("family", s)

    def test_visual_dream_parser_and_filter(self):
        sample_response = (
            "SCENA: Una distesa di dune illuminate da laser quantici.\n"
            "DISEGNO: Silhouette di Anna che guarda l'orizzonte con cielo a gradienti ciano e violetto."
        )
        parsed = parse_dream(sample_response)
        self.assertIsNotNone(parsed)
        self.assertIn("dune", parsed["scena"])
        self.assertIn("Silhouette", parsed["disegno"])

        ok, reason = filtra_dream(parsed, autore="anna")
        self.assertTrue(ok)
        self.assertEqual(reason, "")

    def test_state_machine_steps_execution(self):
        tmp_store = MagicMock(spec=CheckpointStore)
        sm = ResumableStateMachine(tmp_store)

        step1 = MagicMock(return_value={"a": 1})
        step2 = MagicMock(return_value={"b": 2})

        sm.register_step(0, "s1", step1)
        sm.register_step(1, "s2", step2)

        st = sm.start_or_resume("test-nightly-run")
        self.assertEqual(st.step_index, 0)

        st1 = sm.step()
        self.assertEqual(st1.step_index, 1)

        st2 = sm.step()
        self.assertEqual(st2.status, ExecutionStatus.COMPLETED.value)
        self.assertEqual(st2.payload.get("a"), 1)
        self.assertEqual(st2.payload.get("b"), 2)

    @patch("shared.laya_client.decide_noul")
    @patch("scripts.omen_allnight_sovereign.execute_omen_prompt")
    def test_autonomous_dev_distillation_success(self, mock_exec, mock_laya):
        mock_exec.return_value = {
            "status": "ok",
            "model": "granite3.3:8b",
            "elapsed_s": 1.2,
            "response": "<think>Analisi dei requisiti Chase-Lev</think>\n```python\ndef calculate_pouw(difficulty: int) -> bool:\n    return True\n```"
        }
        mock_laya.return_value = {"noul": 0.9, "is_yes": True, "confidence": 0.8, "abstention": False}
        res = run_autonomous_dev_distillation(cycles=1)
        self.assertIn("distilled_count", res)
        self.assertGreaterEqual(res["distilled_count"], 1)
        self.assertTrue(res["tasks"][0]["valid"])

    @patch("shared.laya_client.decide_noul")
    @patch("scripts.omen_allnight_sovereign.execute_omen_prompt")
    def test_autonomous_dev_distillation_rejected_by_laya_triage(self, mock_exec, mock_laya):
        # Codice sintatticamente valido ma giudicato non pertinente dal triage Laya
        # (System 1): non deve finire nel dataset di distillazione.
        mock_exec.return_value = {
            "status": "ok",
            "model": "granite3.3:8b",
            "elapsed_s": 1.2,
            "response": "<think>stub</think>\n```python\ndef calculate_pouw(difficulty: int) -> bool:\n    return True\n```"
        }
        mock_laya.return_value = {"noul": 0.1, "is_yes": False, "confidence": 0.9, "abstention": False}
        res = run_autonomous_dev_distillation(cycles=1)
        self.assertEqual(res["distilled_count"], 0)
        self.assertFalse(res["tasks"][0]["valid"])
        self.assertIn("Laya", res["tasks"][0]["reason"])

    @patch("shared.laya_client.decide_noul")
    @patch("scripts.omen_allnight_sovereign.execute_omen_prompt")
    def test_autonomous_dev_distillation_fails_open_if_laya_unavailable(self, mock_exec, mock_laya):
        # Se Laya è offline o solleva un'eccezione, la distillazione non deve
        # bloccarsi: si comporta come prima dell'integrazione (fail-open).
        mock_exec.return_value = {
            "status": "ok",
            "model": "granite3.3:8b",
            "elapsed_s": 1.2,
            "response": "<think>Analisi dei requisiti Chase-Lev</think>\n```python\ndef calculate_pouw(difficulty: int) -> bool:\n    return True\n```"
        }
        mock_laya.side_effect = Exception("Laya non disponibile")
        res = run_autonomous_dev_distillation(cycles=1)
        self.assertGreaterEqual(res["distilled_count"], 1)
        self.assertTrue(res["tasks"][0]["valid"])

    def test_agi_research_pillars_and_execution(self):
        from shared.agi_research_engine import AGIResearchEngine, RESEARCH_PILLARS
        self.assertGreaterEqual(len(RESEARCH_PILLARS), 3)

        mock_omen_fn = MagicMock(return_value={
            "status": "ok",
            "model": "granite3.3:8b",
            "elapsed_s": 1.5,
            "response": "<think>Analisi dei 5 assiomi di Aleksander</think>\n```python\nclass SyntheticConsciousnessTestGovernor:\n    pass\n```"
        })

        engine = AGIResearchEngine(data_dir=self.research_dir)
        study = engine.execute_study_cycle("aleksander_axioms", omen_executor_fn=mock_omen_fn)
        self.assertEqual(study["pillar_id"], "aleksander_axioms")
        self.assertTrue(study["ast_valid"])
        self.assertTrue(study["prototype_file"].endswith(".py"))

        st = engine.get_research_status()
        self.assertGreaterEqual(st["total_studies"], 1)
        self.assertTrue(st["has_synthesis_document"])

    @patch("scripts.omen_allnight_sovereign._is_asus_available", return_value=False)
    @patch("urllib.request.urlopen")
    def test_flint_40b_routes_to_omen_when_asus_offline(self, mock_urlopen, mock_asus_check):
        from scripts.omen_allnight_sovereign import execute_omen_prompt

        mock_resp = MagicMock()
        mock_resp.read.return_value = json.dumps({"response": "OK"}).encode("utf-8")
        mock_resp.__enter__.return_value = mock_resp
        mock_urlopen.return_value = mock_resp

        res = execute_omen_prompt("Test prompt 40B", model="flint:latest", timeout=60)
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["routed_via"], "OMEN_NODE")
        # Verifica che la chiamata sia andata a OMEN (:8081) e non ad ASUS
        req_arg = mock_urlopen.call_args[0][0]
        self.assertIn("100.104.238.125:8081", req_arg.full_url)

    @patch("urllib.request.urlopen")
    def test_asus_disabled_keeps_everything_on_omen(self, mock_urlopen):
        """ALLNIGHT_USE_ASUS=false: nessuna richiesta verso ASUS, nemmeno la sonda."""
        from scripts.omen_allnight_sovereign import execute_omen_prompt

        mock_resp = MagicMock()
        mock_resp.read.return_value = json.dumps({"response": "OK"}).encode("utf-8")
        mock_resp.__enter__.return_value = mock_resp
        mock_urlopen.return_value = mock_resp

        with patch.object(allnight, "USE_ASUS", False):
            res = execute_omen_prompt("Test prompt 40B", model="flint:latest", timeout=60)
        self.assertEqual(res["routed_via"], "OMEN_NODE")
        urls = [c[0][0].full_url for c in mock_urlopen.call_args_list]
        self.assertTrue(urls)
        self.assertFalse([u for u in urls if "11434" in u])

    @patch("scripts.omen_allnight_sovereign._is_asus_available", return_value=True)
    @patch("urllib.request.urlopen")
    def test_asus_fallback_mode_tries_omen_first(self, mock_urlopen, mock_asus_check):
        """ALLNIGHT_USE_ASUS=fallback: anche un 24B parte dall'OMEN; ASUS solo se l'OMEN fallisce."""
        from scripts.omen_allnight_sovereign import execute_omen_prompt

        ok_resp = MagicMock()
        ok_resp.read.return_value = json.dumps({"response": "OK"}).encode("utf-8")
        ok_resp.__enter__.return_value = ok_resp
        model = "hf.co/AtomicChat/LFM2.5-24B-A2B-Uncensored-GGUF:Q4_K_M"

        with patch.object(allnight, "ASUS_PRIMARY", False):
            mock_urlopen.return_value = ok_resp
            res = execute_omen_prompt("Test 24B", model=model, timeout=60)
            self.assertEqual(res["routed_via"], "OMEN_NODE")
            self.assertEqual(mock_urlopen.call_count, 1)

            mock_urlopen.reset_mock()
            mock_urlopen.side_effect = [OSError("OMEN giù"), ok_resp]
            res = execute_omen_prompt("Test 24B", model=model, timeout=60)
            self.assertEqual(res["routed_via"], "ASUS_FALLBACK")
            urls = [c[0][0].full_url for c in mock_urlopen.call_args_list]
            self.assertIn("100.104.238.125:8081", urls[0])
            self.assertIn("100.64.31.18:11434", urls[1])

    @patch("scripts.omen_allnight_sovereign._is_asus_available", return_value=True)
    @patch("urllib.request.urlopen")
    def test_flint_40b_routes_to_asus_when_online(self, mock_urlopen, mock_asus_check):
        from scripts.omen_allnight_sovereign import execute_omen_prompt

        mock_resp = MagicMock()
        mock_resp.read.return_value = json.dumps({"response": "OK"}).encode("utf-8")
        mock_resp.__enter__.return_value = mock_resp
        mock_urlopen.return_value = mock_resp

        res = execute_omen_prompt("Test prompt 40B", model="flint:latest", timeout=60)
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["routed_via"], "ASUS_OLLAMA")
        # Verifica che la chiamata sia andata ad ASUS (:11434)
        req_arg = mock_urlopen.call_args[0][0]
        self.assertIn("100.64.31.18:11434", req_arg.full_url)

    @patch("urllib.request.urlopen")
    def test_execute_reviewer_prompt_routes_to_asus_strata(self, mock_urlopen):
        allnight._STRATA_MODEL_CACHE.clear()
        models_resp = MagicMock()
        models_resp.read.return_value = json.dumps({
            "data": [{"id": "qwen4-35b-a3b-ud-iq4_xs", "status": "loaded"}]
        }).encode("utf-8")
        models_resp.__enter__.return_value = models_resp

        chat_resp = MagicMock()
        chat_resp.read.return_value = json.dumps({
            "choices": [{"message": {"content": "def ok():\n    return 42"}}],
            "usage": {"completion_tokens": 12, "prompt_tokens": 20},
        }).encode("utf-8")
        chat_resp.__enter__.return_value = chat_resp
        mock_urlopen.side_effect = [models_resp, chat_resp]

        env = {
            "INFERENCE_BACKEND": "strata",
            "STRATA_URL": "http://100.104.238.125:47832",
            "ASUS_STRATA_URL": "http://100.64.31.18:47832",
            "ALLNIGHT_DUAL_ENGINE_PARALLEL": "1",
        }
        with patch.dict("os.environ", env, clear=False):
            self.assertTrue(allnight._dual_engine_enabled())
            res = allnight.execute_reviewer_prompt("Valida questo prototipo")

        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["routed_via"], "ASUS_STRATA_DIRECT")
        self.assertEqual(res["model"], "qwen4-35b-a3b-ud-iq4_xs")
        self.assertIn("return 42", res["response"])
        urls = [c[0][0].full_url for c in mock_urlopen.call_args_list]
        self.assertEqual(urls[0], "http://100.64.31.18:47832/v1/models")
        self.assertEqual(urls[1], "http://100.64.31.18:47832/v1/chat/completions")

    @patch("scripts.omen_allnight_sovereign.execute_omen_prompt")
    @patch("urllib.request.urlopen")
    def test_execute_reviewer_prompt_falls_back_to_omen_when_asus_down(self, mock_urlopen, mock_omen):
        allnight._STRATA_MODEL_CACHE.clear()
        mock_urlopen.side_effect = OSError("ASUS offline")
        mock_omen.return_value = {"status": "ok", "routed_via": "LOCAL_STRATA_CP", "response": "fallback"}

        env = {
            "INFERENCE_BACKEND": "strata",
            "STRATA_URL": "http://100.104.238.125:47832",
            "ASUS_STRATA_URL": "http://100.64.31.18:47832",
        }
        with patch.dict("os.environ", env, clear=False):
            res = allnight.execute_reviewer_prompt("Test fallback")

        self.assertEqual(res["routed_via"], "LOCAL_STRATA_CP")
        mock_omen.assert_called_once()

    @patch("scripts.omen_allnight_sovereign.execute_omen_prompt")
    @patch("urllib.request.urlopen")
    def test_execute_reviewer_prompt_no_fallback_opens_circuit_breaker(self, mock_urlopen, mock_omen):
        allnight._STRATA_MODEL_CACHE.clear()
        allnight._PEER_COOLDOWN_UNTIL.clear()
        mock_urlopen.side_effect = OSError("502 Bad Gateway")

        env = {
            "INFERENCE_BACKEND": "strata",
            "STRATA_URL": "http://100.64.31.18:47832",
            "MISSION_REVIEWER_URL": "http://100.104.238.125:47832",
        }
        with patch.dict("os.environ", env, clear=False):
            res = allnight.execute_reviewer_prompt("Task parallelo", allow_fallback=False)
            self.assertEqual(res["status"], "error")
            self.assertTrue(allnight._peer_in_cooldown("http://100.104.238.125:47832"))
            mock_omen.assert_not_called()
        allnight._PEER_COOLDOWN_UNTIL.clear()

    def test_pick_next_dev_task_deduplicates_full_round(self):
        allnight._DEV_TASK_BAG.clear()
        n = len(allnight.AUTONOMOUS_DEV_TASKS)
        picked = [allnight._pick_next_dev_task()["topic"] for _ in range(n)]
        self.assertEqual(len(set(picked)), n)


class TestPauseWindow(unittest.TestCase):
    def _at(self, hour):
        import datetime
        return datetime.datetime(2026, 11, 3, hour, 30)

    def test_window_inside_and_outside(self):
        for h in (10, 12, 13):
            self.assertTrue(allnight.in_pause_window(self._at(h), "10-14"), h)
        for h in (9, 14, 20):
            self.assertFalse(allnight.in_pause_window(self._at(h), "10-14"), h)

    def test_window_crossing_midnight(self):
        self.assertTrue(allnight.in_pause_window(self._at(23), "22-02"))
        self.assertTrue(allnight.in_pause_window(self._at(1), "22-02"))
        self.assertFalse(allnight.in_pause_window(self._at(12), "22-02"))

    def test_missing_or_malformed_window_never_pauses(self):
        for w in ("", "boh", "10", "10-10", "25-3", "a-b"):
            self.assertFalse(allnight.in_pause_window(self._at(11), w), w)


if __name__ == "__main__":
    unittest.main()
