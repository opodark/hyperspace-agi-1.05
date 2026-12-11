# SPDX-License-Identifier: Apache-2.0
import argparse
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import gaia_bench as g  # noqa: E402


class GaiaBenchTests(unittest.TestCase):
    def test_extract_final(self):
        self.assertEqual(g.extract_final("ragiono...\nFINAL ANSWER: 42."), "42")
        self.assertEqual(g.extract_final("FINAL ANSWER: a\nFINAL ANSWER: b"), "b")
        self.assertIsNone(g.extract_final("niente"))
        self.assertEqual(g.extract_final("FINAL ANSWER: 1386</think>FINAL ANSWER: 1386"), "1386")
        self.assertIsNone(g.extract_final("Devo rispondere con FINAL ANSWER: [YOUR FINAL ANSWER]"))
        self.assertEqual(
            g.extract_final("FINAL ANSWER: 99\nNota: formato FINAL ANSWER: [YOUR FINAL ANSWER]"),
            "99",
        )

    def test_match_numbers_lists_strings(self):
        self.assertTrue(g.match("1,000", "1000"))
        self.assertTrue(g.match("$12.50", "12.5"))
        self.assertTrue(g.match("a, b ,c", "a,b,c"))
        self.assertFalse(g.match("a,b", "a,b,c"))
        self.assertTrue(g.match("The Cat", "the cat"))
        self.assertFalse(g.match(None, "x"))
        self.assertFalse(g.match("12", "13"))

    def test_run_python_isolated(self):
        self.assertEqual(g.run_python("print(2+2)").strip(), "4")

    def test_fetch_rejects_non_http(self):
        self.assertIn("errore", g.fetch_url("file:///etc/passwd"))

    def test_build_image_data_uri_and_inline_vision_detection(self):
        with tempfile.TemporaryDirectory() as td:
            png = Path(td) / "sample.png"
            # 1x1 PNG minimo valido
            png.write_bytes(
                b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
                b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc```\x00\x00"
                b"\x00\x04\x00\x01\xf6\x178U\x00\x00\x00\x00IEND\xaeB`\x82"
            )
            uri = g.build_image_data_uri(png)
            self.assertTrue(uri.startswith("data:image/png;base64,"))
            ctx, uris = g.prepare_attachment_context(png)
            self.assertEqual(uris, [uri])
            self.assertIn("sample.png", ctx)
        self.assertTrue(g._model_supports_inline_vision("hf.co/unsloth/Inkling-2-Mini-GGUF:UD-Q4_K_M"))
        self.assertTrue(g._model_supports_inline_vision("gemma4-abliterated:12b"))
        self.assertFalse(g._model_supports_inline_vision("flint:latest"))

    def test_xlsx_attachment_via_officecli_and_run_python(self):
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            xlsx = td_path / "dati.xlsx"
            oc_bin = g._find_officecli_bin()
            if not oc_bin:
                self.skipTest("officecli non presente in questo ambiente")
            env = {**os.environ, "OFFICECLI_NO_AUTO_RESIDENT": "1", "DISABLE_TELEMETRY": "1"}
            subprocess.run([oc_bin, "create", str(xlsx)], env=env, check=True, capture_output=True)
            subprocess.run([oc_bin, "set", str(xlsx), "/Sheet1/A1", "--prop", "value=FatturatoPMI"], env=env, check=True, capture_output=True)
            subprocess.run([oc_bin, "set", str(xlsx), "/Sheet1/B1", "--prop", "value=48200"], env=env, check=True, capture_output=True)

            ctx, uris = g.prepare_attachment_context(xlsx)
            self.assertEqual(uris, [])
            self.assertIn("FatturatoPMI", ctx)
            self.assertIn("48200", ctx)

            py_out = g.run_python(
                "import os, pathlib; p = pathlib.Path(os.environ['ATTACHMENT_FILE']); print(p.name, p.stat().st_size > 0)",
                attachment_path=xlsx,
            )
            self.assertEqual(py_out.strip(), "dati.xlsx True")

    def test_cmd_run_marks_missing_attachment_without_crash(self):
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            data_file = td_path / "metadata.jsonl"
            out_dir = td_path / "out"
            data_file.write_text(
                json.dumps({
                    "task_id": "t-missing-1",
                    "Level": 3,
                    "Question": "Read the missing file",
                    "file_name": "nonexistent.png",
                    "Final answer": "42",
                }) + "\n",
                encoding="utf-8",
            )
            args = argparse.Namespace(
                data=str(data_file),
                attachments_dir=str(td_path),
                base_url="http://127.0.0.1:1/v1/chat/completions",
                model="inkling-2-mini:latest",
                vision_base_url=None,
                vision_model=None,
                inline_vision=False,
                out=str(out_dir),
                level=3,
                only_text=False,
                offset=0,
                limit=1,
                max_turns=2,
                max_tokens=256,
                searxng_url="http://localhost:8092",
                client_tools=True,
                allow_python=False,
                secondary_base_url=None,
                secondary_model="lfm",
                enable_laya_arbitrage=False,
                resume=False,
            )
            rc = g.cmd_run(args)
            self.assertEqual(rc, 0)
            rec = json.loads((out_dir / "answers.jsonl").read_text(encoding="utf-8").strip())
            self.assertEqual(rec["note"], "allegato_mancante")
            self.assertIsNone(rec["model_answer"])

    def test_audio_attachment_uses_whisper_transcript(self):
        with tempfile.TemporaryDirectory() as td:
            mp3 = Path(td) / "clip.mp3"
            mp3.write_bytes(b"ID3")
            with mock.patch.object(g, "_transcribe_audio", return_value="hello world transcript"):
                notes, uris = g.prepare_attachment_context(mp3)
            self.assertEqual(uris, [])
            self.assertIn("hello world transcript", notes)

    def test_fetch_url_uses_playwright_fallback_when_sparse(self):
        with mock.patch.object(g, "SCRAPLING_SCRIPT", Path("/nonexistent")), \
             mock.patch("urllib.request.urlopen") as m_open, \
             mock.patch.object(g, "_fetch_url_playwright", return_value="Rendered JS content " * 20) as m_pw:
            m_open.return_value.__enter__.return_value.read.return_value = b"<html><body>Please enable JavaScript</body></html>"
            out = g.fetch_url("https://example.com/app")
        m_pw.assert_called_once_with("https://example.com/app")
        self.assertIn("Rendered JS content", out)

    def test_system_prompt_lists_preinstalled_packages(self):
        self.assertIn("pypdf", g.SYSTEM)
        self.assertIn("openpyxl", g.SYSTEM)

    def test_run_python_handles_non_ascii_and_raw_bytes(self):
        out = g.run_python("import sys; sys.stdout.buffer.write(b'ok \\xa0 \\x96 \\xe2\\x82\\xac\\n')")
        self.assertIn("ok", out)

    def test_fetch_url_extracts_remote_pdf(self):
        fake_resp = mock.MagicMock()
        fake_resp.headers = {"Content-Type": "application/pdf"}
        fake_resp.read.return_value = b"%PDF-1.4\nfake"
        with mock.patch("urllib.request.urlopen") as m_open, \
             mock.patch.object(g, "_extract_pdf_text", return_value="Volume = 0.1777 m^3") as m_pdf:
            m_open.return_value.__enter__.return_value = fake_resp
            out = g.fetch_url("https://example.com/paper.pdf")
        m_pdf.assert_called_once()
        self.assertIn("0.1777", out)

    def test_duplicate_tool_call_guard_blocks_repetition(self):
        dup_call = {
            "id": "call_1",
            "type": "function",
            "function": {"name": "web_search", "arguments": '{"query": "same query"}'},
        }
        responses = [
            {"choices": [{"message": {"role": "assistant", "content": "", "tool_calls": [dup_call]}}]},
            {"choices": [{"message": {"role": "assistant", "content": "", "tool_calls": [dup_call]}}]},
            {"choices": [{"message": {"role": "assistant", "content": "FINAL ANSWER: 42"}}]},
        ]
        args = mock.MagicMock(
            base_url="http://127.0.0.1:8085/v1/chat/completions",
            model="qwen4-35b-a3b-ud-iq3_xxs",
            max_turns=6,
            max_tokens=256,
            searxng_url="http://127.0.0.1:8092",
            allow_python=False,
            client_tools=True,
            inline_vision=False,
            vision_base_url=None,
            vision_model=None,
            enable_laya_arbitrage=False,
            secondary_base_url=None,
        )
        with mock.patch.object(g, "chat", side_effect=responses), \
             mock.patch.object(g, "web_search", return_value="result once") as m_ws:
            out = g.solve("What is the answer?", args)
        self.assertEqual(m_ws.call_count, 1)
        self.assertEqual(out["answer"], "42")


if __name__ == "__main__":
    unittest.main()
