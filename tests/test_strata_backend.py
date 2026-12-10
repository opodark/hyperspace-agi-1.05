# SPDX-License-Identifier: Apache-2.0
"""Adapter Strata (github.com/niko1221/strata) — verificato contro uno stub HTTP locale.

Copre:
  - node/backend_metrics.py: profilo capability, factory get_provider("strata"),
    StrataMetricsProvider (modelli loaded/unloaded, auth Bearer opzionale,
    errori HTTP/porta chiusa, EWMA dal log interazioni).
  - node/ollama_proxy.py: traduzione think=False -> reasoning_effort="none",
    estrazione tok/s da timings.predicted_per_second.
  - shared/node_telemetry.py: get_services_status() su backend OpenAI/Strata.
  - scripts/diagnostics/check_strata.py: diagnostica modelli + controllo Host 403 + smoke.
  - control-plane/cp/env_meta.py: "strata" presente nelle opzioni INFERENCE_BACKEND.
"""
import ast
import importlib.util
import json
import os
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    import httpx  # noqa: F401
    _NODE_DEPS = True
except ImportError:
    _NODE_DEPS = False

bm = None
if _NODE_DEPS:
    _BM_SPEC = importlib.util.spec_from_file_location("node_backend_metrics_strata",
                                                       ROOT / "node" / "backend_metrics.py")
    bm = importlib.util.module_from_spec(_BM_SPEC)
    sys.modules["node_backend_metrics_strata"] = bm
    _BM_SPEC.loader.exec_module(bm)

RUNTIME_KEYS = {"loaded", "vram_gb", "tokens_per_sec_ewma", "latency_ms_ewma",
                "requests_seen", "last_sample_ts", "data_age_s", "sample_source"}

requires_node_deps = unittest.skipUnless(_NODE_DEPS, "httpx non installato (dipendenze del nodo)")


class _StrataHandler(BaseHTTPRequestHandler):
    models_data = [
        {
            "id": "qwen4-35b-a3b-ud-iq3_xxs",
            "object": "model",
            "owned_by": "strata",
            "status": {"value": "loaded"},
            "architecture": {"input_modalities": ["text", "image"], "output_modalities": ["text"]},
            "context_length": 524288,
        },
        {
            "id": "qwen4-unloaded",
            "object": "model",
            "owned_by": "strata",
            "status": {"value": "unloaded"},
        },
    ]
    status = 200
    require_bearer = ""
    reject_docker_host = False

    def _send_json(self, code: int, payload: dict):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.reject_docker_host and "host.docker.internal" in (self.headers.get("Host") or ""):
            self._send_json(403, {"error": "bad-host"})
            return
        if self.require_bearer and self.headers.get("Authorization") != f"Bearer {self.require_bearer}":
            self._send_json(401, {"error": "unauthorized"})
            return
        if self.status != 200:
            self._send_json(self.status, {"error": "boom"})
            return
        if self.path == "/v1/models":
            self._send_json(200, {"object": "list", "data": self.models_data})
        else:
            self._send_json(404, {"error": "not_found"})

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        req = json.loads(raw.decode("utf-8"))
        if self.path == "/v1/chat/completions":
            self._send_json(200, {
                "id": "chatcmpl-test",
                "object": "chat.completion",
                "model": req.get("model", "qwen4-35b-a3b-ud-iq3_xxs"),
                "choices": [{"index": 0, "message": {"role": "assistant", "content": "OK"}, "finish_reason": "stop"}],
                "usage": {
                    "prompt_tokens": 12,
                    "completion_tokens": 2,
                    "completion_tokens_details": {"reasoning_tokens": 0 if req.get("reasoning_effort") == "none" else 5},
                },
                "timings": {"predicted_per_second": 24.5, "prompt_per_second": 110.0},
            })
            return
        self._send_json(404, {"error": "not_found"})

    def log_message(self, *args):
        pass


class _StubStrata:
    def __init__(self, **overrides):
        handler = type("H", (_StrataHandler,), overrides)
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.url = f"http://127.0.0.1:{self.httpd.server_port}"
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.httpd.shutdown()
        self.httpd.server_close()


@requires_node_deps
class StrataProfileTests(unittest.TestCase):
    def test_strata_is_inference_server_with_resident_model(self):
        profile = bm.capability_profile("strata")
        self.assertEqual(profile["backend_type"], "inference_server")
        self.assertTrue(profile["model_persistence"])
        self.assertFalse(profile["dynamic_loading"])
        self.assertTrue(profile["streaming"])

    def test_factory_prefers_strata_url_and_defaults_to_desktop_port(self):
        saved = {k: os.environ.pop(k, None) for k in ("STRATA_URL", "OLLAMA_URL", "STRATA_API_KEY")}
        try:
            self.assertEqual(bm.get_provider("strata").base, "http://127.0.0.1:47831")

            os.environ["OLLAMA_URL"] = "http://host.docker.internal:47831/"
            self.assertEqual(bm.get_provider("strata").base, "http://host.docker.internal:47831")

            os.environ["STRATA_URL"] = "http://127.0.0.1:8080/"
            os.environ["STRATA_API_KEY"] = "test-secret"
            provider = bm.get_provider("strata")
            self.assertEqual(provider.base, "http://127.0.0.1:8080")
            self.assertEqual(provider.api_key, "test-secret")
        finally:
            for k, v in saved.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v


@requires_node_deps
class StrataCollectTests(unittest.TestCase):
    def test_collect_distinguishes_loaded_and_unloaded_models(self):
        with _StubStrata() as stub:
            payload = bm.asyncio.run(bm.StrataMetricsProvider(stub.url).collect())
        server = payload["server"]
        self.assertTrue(server["health"]["up"])
        self.assertTrue(server["health"]["models_ok"])
        self.assertEqual(server["models_available"], ["qwen4-35b-a3b-ud-iq3_xxs", "qwen4-unloaded"])
        self.assertEqual(server["models_loaded"], ["qwen4-35b-a3b-ud-iq3_xxs"])
        self.assertTrue(payload["runtime"]["qwen4-35b-a3b-ud-iq3_xxs"]["loaded"])
        self.assertFalse(payload["runtime"]["qwen4-unloaded"]["loaded"])
        self.assertEqual(set(payload["runtime"]["qwen4-35b-a3b-ud-iq3_xxs"]), RUNTIME_KEYS)

    def test_collect_sends_bearer_token_when_configured(self):
        with _StubStrata(require_bearer="tok-123") as stub:
            unauth = bm.asyncio.run(bm.StrataMetricsProvider(stub.url).collect())
            auth = bm.asyncio.run(bm.StrataMetricsProvider(stub.url, api_key="tok-123").collect())
        self.assertFalse(unauth["server"]["health"]["up"])
        self.assertIn("HTTP 401", unauth["server"]["health"]["last_error"])
        self.assertTrue(auth["server"]["health"]["up"])

    def test_collect_survives_down_server_and_uses_interaction_ewma(self):
        down = bm.asyncio.run(bm.StrataMetricsProvider("http://127.0.0.1:1").collect())
        self.assertFalse(down["server"]["health"]["up"])
        self.assertEqual(down["server"]["models_loaded"], [])

        with tempfile.TemporaryDirectory() as tmp:
            log_file = Path(tmp) / "interactions.jsonl"
            log_file.write_text(
                json.dumps({"model": "qwen4-35b-a3b-ud-iq3_xxs", "tokens_per_sec": 21.5,
                            "duration_ms": 1200, "ts": bm._iso_now()}) + "\n",
                encoding="utf-8",
            )
            saved = bm.INTERACTION_LOG_FILE
            bm.INTERACTION_LOG_FILE = log_file
            try:
                with _StubStrata() as stub:
                    payload = bm.asyncio.run(bm.StrataMetricsProvider(stub.url).collect())
            finally:
                bm.INTERACTION_LOG_FILE = saved
        rt = payload["runtime"]["qwen4-35b-a3b-ud-iq3_xxs"]
        self.assertEqual(rt["tokens_per_sec_ewma"], 21.5)
        self.assertEqual(rt["sample_source"], "ewma")


class StrataTelemetryAndDiagnosticTests(unittest.TestCase):
    def test_node_telemetry_detects_strata_models_via_openai_endpoint(self):
        from shared.node_telemetry import get_services_status
        with _StubStrata() as stub:
            res = get_services_status(
                ollama_url=stub.url,
                laya_url="http://127.0.0.1:59998",
                comfy_url="http://127.0.0.1:59997",
            )
        self.assertTrue(res["ollama"]["online"])
        self.assertEqual(res["ollama"]["engine"], "strata")
        self.assertEqual([m["name"] for m in res["ollama"]["models"]],
                         ["qwen4-35b-a3b-ud-iq3_xxs", "qwen4-unloaded"])
        self.assertEqual([m["name"] for m in res["ollama"]["active_in_vram"]],
                         ["qwen4-35b-a3b-ud-iq3_xxs"])

    def test_check_strata_diagnostic_reports_403_docker_host_and_smoke(self):
        from scripts.diagnostics.check_strata import check_strata
        with _StubStrata(reject_docker_host=True) as stub:
            report = check_strata(stub.url, smoke=True)
        self.assertTrue(report["reachable"])
        self.assertEqual(report["models"][0]["id"], "qwen4-35b-a3b-ud-iq3_xxs")
        self.assertTrue(report["docker_host_check"]["tested"])
        self.assertFalse(report["docker_host_check"]["ok"])
        self.assertEqual(report["docker_host_check"]["status"], 403)
        self.assertIn("STRATA_ALLOWED_HOSTS", report["docker_host_check"]["hint"])
        self.assertTrue(report["smoke"]["ok"])
        self.assertEqual(report["smoke"]["tokens_per_sec"], 24.5)
        self.assertEqual(report["smoke"]["reasoning_tokens"], 0)

    def test_env_meta_exposes_strata_option(self):
        src = (ROOT / "control-plane" / "cp" / "env_meta.py").read_text(encoding="utf-8")
        tree = ast.parse(src)
        env_meta = None
        for node in tree.body:
            if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "_ENV_META" for t in node.targets):
                env_meta = ast.literal_eval(node.value)
        self.assertIsNotNone(env_meta)
        backend_entry = next(m for m in env_meta if m["key"] == "INFERENCE_BACKEND")
        self.assertIn("strata", backend_entry["options"])

    def test_proxy_prepare_body_and_timings_metrics(self):
        src = (ROOT / "node" / "ollama_proxy.py").read_text(encoding="utf-8")
        tree = ast.parse(src)
        wanted = {"_prepare_openai_body", "_metrics_from_usage"}
        nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in wanted]
        scope = {"INFERENCE_BACKEND": "strata"}
        exec(compile(ast.Module(body=nodes, type_ignores=[]), "ollama_proxy", "exec"), scope)

        prepared = scope["_prepare_openai_body"]({"model": "qwen4-35b-a3b-ud-iq3_xxs", "think": False})
        self.assertEqual(prepared["reasoning_effort"], "none")
        kept = scope["_prepare_openai_body"]({"model": "qwen4-35b-a3b-ud-iq3_xxs", "think": False, "reasoning_effort": "low"})
        self.assertEqual(kept["reasoning_effort"], "low")

        metrics = scope["_metrics_from_usage"](
            {"prompt_tokens": 20, "completion_tokens": 10}, 5000,
            {"predicted_per_second": 21.5, "prompt_per_second": 80.2},
        )
        self.assertEqual(metrics["tokens_per_sec"], 21.5)
        self.assertEqual(metrics["prompt_tokens_per_sec"], 80.2)


if __name__ == "__main__":
    unittest.main()
