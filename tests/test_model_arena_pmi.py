# SPDX-License-Identifier: Apache-2.0
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import model_arena_pmi as arena  # noqa: E402


class ModelArenaPmiTests(unittest.TestCase):
    def test_synthetic_invoice_png_is_valid_png(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "invoice.png"
            data = arena.generate_synthetic_invoice_png(out)
            self.assertTrue(data.startswith(b"\x89PNG\r\n\x1a\n"))
            self.assertGreater(len(data), 1000)
            self.assertEqual(out.read_bytes(), data)

    def test_full_arena_scoring_with_mocked_endpoint(self):
        def fake_post(_url, payload, timeout=300):
            msgs = payload["messages"]
            tools = payload.get("tools") or []
            if any(isinstance(m.get("content"), list) for m in msgs):
                return {"choices": [{"message": {"content": "NUMERO=2026-418, CODICE=PMI-884, TOTALE=1525.00"}}],
                        "usage": {"prompt_tokens": 100, "completion_tokens": 20}}, 1.2
            if tools and tools[0]["function"]["name"] == "crea_preventivo_office":
                return {"choices": [{"message": {
                    "content": None,
                    "tool_calls": [{
                        "id": "c1",
                        "type": "function",
                        "function": {
                            "name": "crea_preventivo_office",
                            "arguments": json.dumps({
                                "cliente": "Rossi Meccanica Srl",
                                "importo_netto": 4800,
                                "scadenza_giorni": 30,
                            }),
                        },
                    }],
                }}], "usage": {"prompt_tokens": 90, "completion_tokens": 18}}, 0.9
            if tools and tools[0]["function"]["name"] == "run_python":
                if not any(m.get("role") == "tool" for m in msgs):
                    return {"choices": [{"message": {
                        "content": None,
                        "tool_calls": [{
                            "id": "py1",
                            "type": "function",
                            "function": {
                                "name": "run_python",
                                "arguments": json.dumps({"code": "u = int(145*7.5*0.96) + 92*6 + int(210*4.2) - 12; print(u * 12.5 * 0.96)"}),
                            },
                        }],
                    }}], "usage": {"prompt_tokens": 110, "completion_tokens": 30}}, 1.0
                return {"choices": [{"message": {"content": "FINAL ANSWER: 29592"}}],
                        "usage": {"prompt_tokens": 130, "completion_tokens": 10}}, 0.5
            return {"choices": [{"message": {
                "content": "Buongiorno, confermiamo per Bianchi Impianti l'ordine ORD-772 con consegna fissata il 15 gennaio 2027. Cordiali saluti."
            }}], "usage": {"prompt_tokens": 60, "completion_tokens": 22}}, 0.8

        with tempfile.TemporaryDirectory() as td, patch.object(arena, "_post_chat", side_effect=fake_post):
            rc = arena.main([
                "--base-url", "http://127.0.0.1:11434/v1/chat/completions",
                "--models", "inkling-mock",
                "--out", td,
            ])
            self.assertEqual(rc, 0)
            res = json.loads((Path(td) / "results.json").read_text(encoding="utf-8"))
            self.assertEqual(res["models"][0]["score"], 4)
            self.assertIn("**4/4**", (Path(td) / "REPORT.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
