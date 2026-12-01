# SPDX-License-Identifier: Apache-2.0
"""Test unitari e d'integrazione Flask per `/v1/responses` (`control-plane/cp/responses.py`).

Verifica la compatibilità con:
- il client Go `thirdparty/llm` di `go-bot` (`encode.go`, `decode.go`, `stream.go`,
  incluso il tool `structured_output` di `internal/proactive`);
- i client OpenAI Responses standard (`input` stringa o lista di item, `instructions`,
  `developer` role, `function_call` / `function_call_output`, `text.format`, SSE);
- i contratti strutturali del Control Plane (`cp_source`, memory gate, nessun
  effetto collaterale su `v1_chat_completions`).
"""

from __future__ import annotations

import ast
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from flask import Flask

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "control-plane"))

from cp import chat as cp_chat  # noqa: E402
from cp import responses as cp_responses  # noqa: E402
from tests import cp_source  # noqa: E402


def _parse_sse_events(raw_bytes: bytes) -> list[tuple[str, dict]]:
    text = raw_bytes.decode("utf-8")
    events: list[tuple[str, dict]] = []
    for block in text.strip().split("\n\n"):
        if not block.strip():
            continue
        ev_type = ""
        data_lines: list[str] = []
        for line in block.splitlines():
            if line.startswith("event:"):
                ev_type = line[6:].strip()
            elif line.startswith("data:"):
                data_lines.append(line[5:].lstrip(" "))
        if data_lines:
            joined = "\n".join(data_lines)
            events.append((ev_type, json.loads(joined)))
    return events


class ResponsesRequestTranslationTests(unittest.TestCase):
    def test_string_input_and_instructions(self):
        chat_req = cp_responses.responses_to_chat_request({
            "model": "flint:latest",
            "instructions": "Rispondi in italiano.",
            "input": "Ciao mondo",
            "max_output_tokens": 512,
        })
        self.assertEqual(chat_req["model"], "flint:latest")
        self.assertEqual(chat_req["max_tokens"], 512)
        self.assertFalse(chat_req["stream"])
        self.assertEqual(chat_req["messages"], [
            {"role": "system", "content": "Rispondi in italiano."},
            {"role": "user", "content": "Ciao mondo"},
        ])

    def test_gobot_multiturn_items_and_tools_encoding(self):
        """Riproduce il wire format esatto di `go-bot/thirdparty/llm/encode.go`."""
        payload = {
            "model": "flint:latest",
            "store": False,
            "stream": True,
            "reasoning": {"effort": "medium"},
            "input": [
                {
                    "type": "message",
                    "role": "developer",
                    "content": [{"type": "input_text", "text": "System instructions"}],
                },
                {
                    "type": "message",
                    "role": "user",
                    "content": [
                        {"type": "input_text", "text": "Guarda questa immagine"},
                        {"type": "input_image", "image_url": "https://example.com/a.png", "detail": "high"},
                    ],
                },
                {
                    "type": "reasoning",
                    "content": [{"type": "reasoning_text", "text": "Analizzo prima il tool..."}],
                },
                {
                    "type": "message",
                    "role": "assistant",
                    "content": [{"type": "output_text", "text": "Controllo subito."}],
                },
                {
                    "type": "function_call",
                    "call_id": "call_abc",
                    "name": "officecli_create",
                    "arguments": '{"path":"report.docx"}',
                },
                {
                    "type": "function_call_output",
                    "call_id": "call_abc",
                    "output": "Created report.docx",
                },
            ],
            "tools": [
                {
                    "type": "function",
                    "name": "structured_output",
                    "description": "Conclude background proactive check",
                    "parameters": {"type": "object", "required": ["workSummary", "nextCheck", "notify"]},
                    "strict": True,
                },
                {"type": "web_search"},
            ],
            "tool_choice": {"type": "function", "name": "structured_output"},
            "text": {
                "format": {
                    "type": "json_schema",
                    "name": "proactive_result",
                    "schema": {"type": "object"},
                    "strict": True,
                }
            },
        }
        chat_req = cp_responses.responses_to_chat_request(payload)
        self.assertTrue(chat_req["stream"])
        # `reasoning: {"effort": "medium"}` di default in go-bot NON deve forzare `think=True`
        self.assertNotIn("think", chat_req)

        msgs = chat_req["messages"]
        self.assertEqual(msgs[0], {"role": "system", "content": "System instructions"})
        self.assertEqual(msgs[1]["role"], "user")
        self.assertEqual(msgs[1]["content"], [
            {"type": "text", "text": "Guarda questa immagine"},
            {"type": "image_url", "image_url": {"url": "https://example.com/a.png", "detail": "high"}},
        ])
        self.assertEqual(msgs[2]["role"], "assistant")
        self.assertEqual(msgs[2]["content"], "Controllo subito.")
        self.assertEqual(msgs[2]["reasoning_content"], "Analizzo prima il tool...")
        self.assertEqual(msgs[2]["tool_calls"], [{
            "id": "call_abc",
            "type": "function",
            "function": {"name": "officecli_create", "arguments": '{"path":"report.docx"}'},
        }])
        self.assertEqual(msgs[3], {
            "role": "tool",
            "tool_call_id": "call_abc",
            "content": "Created report.docx",
        })

        self.assertEqual(len(chat_req["tools"]), 1)
        self.assertEqual(chat_req["tools"][0]["function"]["name"], "structured_output")
        self.assertTrue(chat_req["tools"][0]["function"]["strict"])
        self.assertEqual(
            chat_req["tool_choice"],
            {"type": "function", "function": {"name": "structured_output"}},
        )
        self.assertEqual(chat_req["response_format"]["type"], "json_schema")
        self.assertEqual(chat_req["response_format"]["json_schema"]["name"], "proactive_result")

    def test_invalid_requests_raise_value_error(self):
        for bad in (
            [],
            {"model": "flint:latest"},
            {"input": "ciao", "max_output_tokens": 0},
            {"input": "ciao", "max_output_tokens": -5},
            {"input": [{"type": "item_reference", "id": "msg_123"}]},
            {"input": [{"type": "function_call", "call_id": "c1"}]},
        ):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    cp_responses.responses_to_chat_request(bad)


class ResponsesObjectAndStreamTranslationTests(unittest.TestCase):
    def test_chat_to_responses_object_with_text_and_tool_calls(self):
        chat_json = {
            "id": "chatcmpl-123456",
            "created": 1764416000,
            "model": "flint:latest",
            "choices": [{
                "index": 0,
                "finish_reason": "tool_calls",
                "message": {
                    "role": "assistant",
                    "reasoning": "Verifico il calendario.",
                    "content": "Eseguo il controllo.",
                    "tool_calls": [{
                        "id": "call_99",
                        "type": "function",
                        "function": {
                            "name": "structured_output",
                            "arguments": '{"workSummary":"ok","nextCheck":{"at":"2026-11-29T14:00:00Z","reason":"followup"},"notify":null}',
                        },
                    }],
                },
            }],
            "usage": {
                "prompt_tokens": 120,
                "completion_tokens": 45,
                "total_tokens": 165,
                "prompt_tokens_details": {"cached_tokens": 20},
                "completion_tokens_details": {"reasoning_tokens": 10},
            },
        }
        res = cp_responses.chat_to_responses_object(chat_json)
        self.assertEqual(res["id"], "resp_123456")
        self.assertEqual(res["object"], "response")
        self.assertEqual(res["status"], "completed")
        self.assertEqual(res["output_text"], "Eseguo il controllo.")
        self.assertEqual([item["type"] for item in res["output"]], ["reasoning", "message", "function_call"])
        self.assertEqual(res["output"][2]["call_id"], "call_99")
        self.assertEqual(res["output"][2]["name"], "structured_output")
        self.assertEqual(res["usage"]["input_tokens"], 120)
        self.assertEqual(res["usage"]["output_tokens"], 45)
        self.assertEqual(res["usage"]["input_tokens_details"]["cached_tokens"], 20)
        self.assertEqual(res["usage"]["output_tokens_details"]["reasoning_tokens"], 10)

    def test_length_finish_reason_maps_to_incomplete(self):
        chat_json = {
            "id": "chatcmpl-trunc",
            "model": "flint:latest",
            "choices": [{
                "index": 0,
                "finish_reason": "length",
                "message": {"role": "assistant", "content": "Testo parziale"},
            }],
        }
        res = cp_responses.chat_to_responses_object(chat_json)
        self.assertEqual(res["status"], "incomplete")
        self.assertEqual(res["incomplete_details"], {"reason": "max_output_tokens"})

    def test_sse_translation_text_and_function_call(self):
        chunks = [
            b'data: {"id":"chatcmpl-s1","model":"flint:latest","choices":[{"index":0,"delta":{"role":"assistant","content":"Ciao "}}]}\n\n',
            b'data: {"id":"chatcmpl-s1","model":"flint:latest","choices":[{"index":0,"delta":{"content":"mondo!"}}]}\n\n',
            b'data: {"id":"chatcmpl-s1","model":"flint:latest","choices":[{"index":0,"delta":{"tool_calls":[{"index":0,"id":"call_1","function":{"name":"ping","arguments":"{\\"ok\\":"}}]}}]}\n\n',
            b'data: {"id":"chatcmpl-s1","model":"flint:latest","choices":[{"index":0,"delta":{"tool_calls":[{"index":0,"function":{"arguments":"true}"}}]},"finish_reason":"tool_calls"}]}\n\n',
            b"data: [DONE]\n\n",
        ]
        raw_out = b"".join(cp_responses.chat_sse_to_responses_sse(chunks, fallback_model="flint:latest"))
        events = _parse_sse_events(raw_out)
        types = [t for t, _ in events]
        self.assertEqual(types[0], "response.created")
        self.assertIn("response.output_text.delta", types)
        self.assertIn("response.function_call_arguments.delta", types)
        self.assertIn("response.function_call_arguments.done", types)
        self.assertEqual(types[-1], "response.completed")

        final_resp = events[-1][1]["response"]
        self.assertEqual(final_resp["status"], "completed")
        self.assertEqual(final_resp["output_text"], "Ciao mondo!")
        self.assertEqual(len(final_resp["output"]), 2)
        self.assertEqual(final_resp["output"][0]["type"], "message")
        self.assertEqual(final_resp["output"][0]["content"][0]["text"], "Ciao mondo!")
        self.assertEqual(final_resp["output"][1]["type"], "function_call")
        self.assertEqual(final_resp["output"][1]["call_id"], "call_1")
        self.assertEqual(final_resp["output"][1]["name"], "ping")
        self.assertEqual(final_resp["output"][1]["arguments"], '{"ok":true}')


class ResponsesFlaskRouteTests(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__)
        self.app.testing = True
        self.tasks: dict = {}
        cp_chat.monta(
            self.app,
            advanced_config={"ollama": {"url": "http://127.0.0.1:11434", "defaultModel": "flint:latest"}},
            tasks=self.tasks,
            cp_identity={"node_id": "cp-test", "public_key": "", "_private_key": None},
            forge_read_skill=None,
        )
        cp_responses.monta_responses(self.app)
        self.client = self.app.test_client()

    def tearDown(self):
        cp_chat.smonta()

    def test_options_returns_204(self):
        resp = self.client.open("/v1/responses", method="OPTIONS")
        self.assertEqual(resp.status_code, 204)

    @patch.object(cp_chat, "_rank_candidate_nodes", return_value=[])
    @patch.object(cp_chat, "_node_list", return_value=[])
    @patch.object(cp_chat, "_maybe_review_response", side_effect=lambda p, m, r: r)
    @patch.object(cp_chat, "_finalize_task")
    @patch.object(cp_chat.db, "insert_task")
    @patch.object(cp_chat.db, "update_task")
    @patch.object(cp_chat, "_run_tool_loop")
    def test_post_non_streaming_and_proactive_structured_output(
        self, mock_loop, _upd, _ins, _fin, _rev, _nodes, _rank
    ):
        mock_loop.return_value = {
            "id": "chatcmpl-proactive1",
            "created": 1764416111,
            "model": "flint:latest",
            "choices": [{
                "index": 0,
                "finish_reason": "tool_calls",
                "message": {
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [{
                        "id": "call_proactive_1",
                        "type": "function",
                        "function": {
                            "name": "structured_output",
                            "arguments": json.dumps({
                                "workSummary": "Controllate ultime note: nessuna urgenza.",
                                "nextCheck": {"at": "2026-11-29T15:00:00Z", "reason": "Verifica pomeridiana"},
                                "notify": None,
                            }),
                        },
                    }],
                },
            }],
            "usage": {"prompt_tokens": 80, "completion_tokens": 35, "total_tokens": 115},
        }
        resp = self.client.post(
            "/v1/responses",
            headers={"X-Hyperspace-Surface": "workbench", "X-Hyperspace-Tools": "off"},
            json={
                "model": "flint:latest",
                "input": [{"type": "message", "role": "user", "content": [{"type": "input_text", "text": "Check"}]}],
                "tools": [{
                    "type": "function",
                    "name": "structured_output",
                    "description": "Finish proactive turn",
                    "parameters": {"type": "object"},
                }],
                "tool_choice": "required",
                "stream": False,
            },
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.get_json()
        self.assertEqual(body["object"], "response")
        self.assertEqual(body["status"], "completed")
        self.assertEqual(len(body["output"]), 1)
        self.assertEqual(body["output"][0]["type"], "function_call")
        self.assertEqual(body["output"][0]["name"], "structured_output")
        forwarded_data = mock_loop.call_args[0][0]
        self.assertTrue(forwarded_data["_hyperspace_tools_off"])
        self.assertEqual(forwarded_data["_hyperspace_surface"], "workbench")

    @patch.object(cp_chat, "_record_routing_pick")
    @patch.object(cp_chat, "_node_list", return_value=[{
        "node_id": "node-omen-123456",
        "status": "active",
        "models": ["flint:latest"],
        "url": "http://100.104.238.125:8001",
    }])
    @patch.object(cp_chat, "_rank_candidate_nodes", return_value=[{
        "node_id": "node-omen-123456",
        "status": "active",
        "models": ["flint:latest"],
        "url": "http://100.104.238.125:8001",
    }])
    @patch.object(cp_chat.db, "insert_task")
    @patch.object(cp_chat.db, "update_task")
    @patch.object(cp_chat, "_run_tool_loop")
    def test_post_streaming_end_to_end_without_contextvar_error(
        self, mock_loop, _upd, _ins, _rank, _nodes, _pick
    ):
        mock_loop.return_value = {
            "id": "chatcmpl-stream99",
            "created": 1764416222,
            "model": "flint:latest",
            "choices": [{
                "index": 0,
                "finish_reason": "stop",
                "message": {"role": "assistant", "content": "Risposta in streaming da HyperSpace."},
            }],
        }
        resp = self.client.post(
            "/v1/responses",
            json={"model": "flint:latest", "input": "Dimmi ciao", "stream": True},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.mimetype.startswith("text/event-stream"))
        events = _parse_sse_events(resp.get_data())
        event_types = [t for t, _ in events]
        self.assertEqual(event_types[0], "response.created")
        self.assertIn("response.output_text.delta", event_types)
        self.assertEqual(event_types[-1], "response.completed")
        self.assertEqual(
            events[-1][1]["response"]["output_text"],
            "Risposta in streaming da HyperSpace.",
        )

    def test_post_missing_input_returns_400_with_code(self):
        resp = self.client.post("/v1/responses", json={"model": "flint:latest"})
        self.assertEqual(resp.status_code, 400)
        err = resp.get_json()["error"]
        self.assertEqual(err["code"], "invalid_request_error")


class ControlPlaneWiringContractTests(unittest.TestCase):
    def test_main_wires_monta_responses_and_hooks(self):
        sorgente_main = (cp_source.CONTROL_PLANE / "main.py").read_text(encoding="utf-8")
        self.assertIn("monta_responses(app)", sorgente_main)

        fn_mem = cp_source.funzioni()["_chat_memory_entry"]
        self.assertIn("/v1/responses", ast.unparse(fn_mem))

        fn_act = cp_source.funzioni()["_track_foreground_activity"]
        self.assertIn("/v1/responses", ast.unparse(fn_act))


if __name__ == "__main__":
    unittest.main()
