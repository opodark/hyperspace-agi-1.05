# SPDX-License-Identifier: Apache-2.0
"""Control Plane endpoint `/v1/fleet/tool-call` basato su `SmartFleetToolRouter`.

Espone la pipeline Zero-Oracle multi-nodo (91.51% LIVE su BFCL v4 212 item):
- Stage 0: Schema/Type Gate deterministico (<1 ms)
- Stage 1: Dual-Node Parallel Quorum (Primary HP OMEN + Secondary Mac M5)
- Stage 2: Failover & Active Judge LIVE (ASUS) sui soli disaccordi (~8%)

Rotte registrate da `monta_fleet_router(app)`:
- `GET  /v1/fleet/tool-call/status` : topologia attiva e metriche runtime
- `POST /v1/fleet/tool-call`        : chat completion OpenAI-compatible con `fleet_routing`
"""
from __future__ import annotations

import json
import os
import threading
import time
import uuid
from typing import Any, Callable, Dict, List, Optional

from flask import jsonify, request

from cp.budget import _dream_review_auth_error
from shared.fleet_tool_router import (
    CandidateResponse,
    FalconAdaptivePreRouter,
    FleetNode,
    SmartFleetToolRouter,
)


def _default_fleet_nodes() -> tuple[FleetNode, FleetNode, FleetNode]:
    timeout_s = float(os.getenv("FLEET_ROUTER_TIMEOUT_S", "120"))
    primary = FleetNode(
        name=os.getenv("FLEET_ROUTER_PRIMARY_NAME", "hp_omen"),
        base_url=os.getenv(
            "FLEET_ROUTER_PRIMARY_URL",
            "http://100.104.238.125:8889/v1/chat/completions",
        ),
        model=os.getenv(
            "FLEET_ROUTER_PRIMARY_MODEL",
            "unsloth/gemma-4-26B-A4B-it-GGUF",
        ),
        timeout_s=timeout_s,
    )
    secondary = FleetNode(
        name=os.getenv("FLEET_ROUTER_SECONDARY_NAME", "mac_m5"),
        base_url=os.getenv(
            "FLEET_ROUTER_SECONDARY_URL",
            "http://127.0.0.1:11434/v1/chat/completions",
        ),
        model=os.getenv(
            "FLEET_ROUTER_SECONDARY_MODEL",
            "hf.co/ornith-ai/Ornith-1.5-9B-GGUF:Q4_K_M",
        ),
        timeout_s=timeout_s,
    )
    judge = FleetNode(
        name=os.getenv("FLEET_ROUTER_JUDGE_NAME", "asus_judge"),
        base_url=os.getenv(
            "FLEET_ROUTER_JUDGE_URL",
            "http://100.64.31.18:8889/v1/chat/completions",
        ),
        model=os.getenv(
            "FLEET_ROUTER_JUDGE_MODEL",
            "qwen4-35b-a3b-ud-q4_k_xl",
        ),
        timeout_s=timeout_s,
    )
    return primary, secondary, judge


def _to_openai_tool_calls(tool_calls: List[Dict[str, Dict[str, Any]]]) -> List[Dict[str, Any]]:
    """Converte `[{fname: args_dict}]` nel formato OpenAI standard `message.tool_calls`."""
    out: List[Dict[str, Any]] = []
    for idx, call in enumerate(tool_calls or []):
        if not isinstance(call, dict) or not call:
            continue
        fname, fargs = next(iter(call.items()))
        out.append({
            "id": f"call_fleet_{idx}_{uuid.uuid4().hex[:8]}",
            "type": "function",
            "function": {
                "name": fname,
                "arguments": json.dumps(fargs, ensure_ascii=False),
            },
        })
    return out


class _FleetMetrics:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.requests_total = 0
        self.calls_total = 0
        self.by_strategy: Dict[str, int] = {}

    def record(self, strategy: str, calls_made: int) -> None:
        with self._lock:
            self.requests_total += 1
            self.calls_total += calls_made
            self.by_strategy[strategy] = self.by_strategy.get(strategy, 0) + 1

    def snapshot(self) -> Dict[str, Any]:
        with self._lock:
            avg = round(self.calls_total / self.requests_total, 2) if self.requests_total else 0.0
            return {
                "requests_total": self.requests_total,
                "calls_total": self.calls_total,
                "avg_calls_per_request": avg,
                "by_strategy": dict(self.by_strategy),
            }


def monta_fleet_router(
    app: Any,
    *,
    invoker: Optional[Callable[..., CandidateResponse]] = None,
    falcon_prerouter: Optional[FalconAdaptivePreRouter] = None,
) -> None:
    """Registra `/v1/fleet/tool-call` e `/v1/fleet/tool-call/status` sull'app Flask."""
    metrics = _FleetMetrics()
    prerouter = falcon_prerouter or FalconAdaptivePreRouter(
        escalation_threshold=float(os.getenv("FLEET_FALCON_THRESHOLD", "0.35")),
        warmup_steps=int(os.getenv("FLEET_FALCON_WARMUP", "6")),
        embed_url=os.getenv("FLEET_FALCON_EMBED_URL", "http://127.0.0.1:11434/api/embed"),
        embed_model=os.getenv("FLEET_FALCON_EMBED_MODEL", "all-minilm"),
    )

    @app.route("/v1/fleet/tool-call/status", methods=["GET"])
    def fleet_tool_call_status():
        auth_err = _dream_review_auth_error()
        if auth_err is not None:
            return auth_err
        primary, secondary, judge = _default_fleet_nodes()
        return jsonify({
            "ok": True,
            "nodes": {
                "primary": {"name": primary.name, "base_url": primary.base_url, "model": primary.model},
                "secondary": {"name": secondary.name, "base_url": secondary.base_url, "model": secondary.model},
                "judge": {"name": judge.name, "base_url": judge.base_url, "model": judge.model},
            },
            "metrics": metrics.snapshot(),
            "falcon_prerouter": prerouter.snapshot(),
        })

    @app.route("/v1/fleet/tool-call", methods=["POST"])
    def fleet_tool_call():
        auth_err = _dream_review_auth_error()
        if auth_err is not None:
            return auth_err

        body = request.get_json(silent=True) or {}
        messages = body.get("messages")
        tools = body.get("tools")
        if not isinstance(messages, list) or not messages:
            return jsonify({"error": "messages must be a non-empty list"}), 400
        if not isinstance(tools, list):
            return jsonify({"error": "tools must be a list of OpenAI tool definitions"}), 400

        temperature = float(body.get("temperature", 0.0))
        max_tokens = int(body.get("max_tokens", 1024))
        use_active_judge = bool(body.get("use_active_judge", True))
        compare_exact_args = bool(body.get("compare_exact_args", False))
        mode = str(body.get("mode", "auto"))
        use_falcon = bool(body.get("use_falcon_prerouter", True))

        primary, secondary, judge = _default_fleet_nodes()
        router = SmartFleetToolRouter(
            primary,
            secondary,
            judge,
            invoker=invoker,
            use_active_judge=use_active_judge,
            compare_exact_args=compare_exact_args,
            mode=mode,
            falcon_prerouter=(prerouter if use_falcon else None),
        )
        decision = router.route(
            messages,
            tools,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        metrics.record(decision.strategy, decision.calls_made)

        openai_calls = _to_openai_tool_calls(decision.chosen.tool_calls)
        message_obj: Dict[str, Any] = {
            "role": "assistant",
            "content": decision.chosen.raw_content or (None if openai_calls else ""),
        }
        if openai_calls:
            message_obj["tool_calls"] = openai_calls

        return jsonify({
            "id": f"chatcmpl-fleet-{uuid.uuid4().hex[:12]}",
            "object": "chat.completion",
            "created": int(time.time()),
            "model": f"fleet:{decision.chosen.node_name}",
            "choices": [
                {
                    "index": 0,
                    "message": message_obj,
                    "finish_reason": "tool_calls" if openai_calls else "stop",
                }
            ],
            "fleet_routing": {
                "strategy": decision.strategy,
                "chosen_node": decision.chosen.node_name,
                "calls_made": decision.calls_made,
                "schema_violations": decision.chosen.schema_violations,
                "violation_details": decision.chosen.violation_details,
                "judge_winner": decision.judge_winner,
                "judge_reason": decision.judge_reason,
                "total_elapsed_ms": round(decision.total_elapsed_ms, 1),
                "candidates_evaluated": list(decision.candidates.keys()),
            },
        })
