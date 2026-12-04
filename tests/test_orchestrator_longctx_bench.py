# SPDX-License-Identifier: Apache-2.0
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts import orchestrator_longctx_bench as olb


class OrchestratorLongCtxBenchTests(unittest.TestCase):
    def test_build_pmi_dossier_contains_three_needles_and_length(self):
        dossier = olb.build_pmi_dossier(target_chars=24000)
        self.assertGreaterEqual(len(dossier), 24000)
        self.assertIn("FATT-2026-0914", dossier)
        self.assertIn("17250", dossier)
        self.assertIn("14800", dossier)
        self.assertIn("CTR-PMI-309", dossier)
        self.assertIn("180 EUR/giorno", dossier)
        self.assertIn("6 giorni", dossier)
        self.assertIn("SKU-8841-VALVOLA", dossier)

    def test_parse_orchestrator_json_strips_think_and_fences(self):
        raw = (
            "<think>ragionamento lungo con {finto: 1}</think>\n"
            "```json\n"
            '{"discrepanza_fattura_eur": 2450, "penale_sla_eur": 1080, '
            '"riordino_unita": 28, "sku_critico": "SKU-8841-VALVOLA", '
            '"piano_missione": ['
            '{"step": 1, "role": "extractor", "target": "FATT-2026-0914"},'
            '{"step": 2, "role": "verifier", "target": "CTR-PMI-309"},'
            '{"step": 3, "role": "human_review", "target": "SKU-8841-VALVOLA"}'
            "]}\n"
            "```"
        )
        parsed = olb.parse_orchestrator_json(raw)
        self.assertIsNotNone(parsed)
        self.assertEqual(parsed["discrepanza_fattura_eur"], 2450)
        self.assertIsNone(olb.parse_orchestrator_json('{"step": 3, "role": "human_review"}'))
        self.assertIsNone(olb.parse_orchestrator_json("nessun json valido qui"))

    def test_score_orchestrator_output_full_and_partial(self):
        exact = {
            "discrepanza_fattura_eur": 2450,
            "penale_sla_eur": 1080,
            "riordino_unita": 28,
            "sku_critico": "SKU-8841-VALVOLA",
            "piano_missione": [
                {"step": 1, "role": "extractor", "target": "a"},
                {"step": 2, "role": "verifier", "target": "b"},
                {"step": 3, "role": "human_review", "target": "c"},
            ],
        }
        res_full = olb.score_orchestrator_output(exact)
        self.assertEqual(res_full["score"], 5)
        self.assertTrue(all(res_full["checks"].values()))

        partial = {
            "discrepanza_fattura_eur": 2450,
            "penale_sla_eur": 999,
            "riordino_unita": 28,
            "sku_critico": "ALTRO",
            "piano_missione": [{"step": 1, "role": "extractor", "target": "a"}],
        }
        res_partial = olb.score_orchestrator_output(partial)
        self.assertEqual(res_partial["score"], 2)
        self.assertTrue(res_partial["checks"]["discrepanza_fattura_eur"])
        self.assertTrue(res_partial["checks"]["riordino_unita"])
        self.assertFalse(res_partial["checks"]["piano_missione"])

    def test_run_benchmark_ollama_chat_mode_cpu_and_no_think(self):
        captured = {}
        exact_json = json.dumps({
            "discrepanza_fattura_eur": 2450,
            "penale_sla_eur": 1080,
            "riordino_unita": 28,
            "sku_critico": "SKU-8841-VALVOLA",
            "piano_missione": [
                {"step": 1, "role": "extractor", "target": "a"},
                {"step": 2, "role": "verifier", "target": "b"},
                {"step": 3, "role": "human_review", "target": "c"},
            ],
        })

        def fake_post(url, payload, timeout=600):
            captured["url"] = url
            captured["payload"] = payload
            return ({
                "message": {"content": exact_json, "thinking": ""},
                "prompt_eval_count": 5120,
                "eval_count": 140,
            }, 12.5)

        with tempfile.TemporaryDirectory() as tmpdir:
            with mock.patch.object(olb, "_post_chat", side_effect=fake_post), \
                 mock.patch.object(olb, "_unload_ollama_model"):
                summary = olb.run_benchmark(
                    base_url="http://100.64.31.18:11434/v1/chat/completions",
                    models=["inkling-2-mini:latest"],
                    out_dir=Path(tmpdir),
                    target_chars=6000,
                    max_tokens=4096,
                    num_ctx=16384,
                    cpu_models=["inkling-2-mini:latest"],
                    no_think_models=["inkling-2-mini:latest"],
                )
        self.assertEqual(captured["url"], "http://100.64.31.18:11434/api/chat")
        self.assertEqual(captured["payload"]["options"]["num_gpu"], 0)
        self.assertEqual(captured["payload"]["options"]["num_ctx"], 16384)
        self.assertIs(captured["payload"]["think"], False)
        row = summary["models"][0]
        self.assertEqual(row["score"], 5)
        self.assertEqual(row["prompt_tokens"], 5120)
        self.assertEqual(row["completion_tokens"], 140)


if __name__ == "__main__":
    unittest.main()
