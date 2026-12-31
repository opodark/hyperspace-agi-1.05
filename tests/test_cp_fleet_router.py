# SPDX-License-Identifier: Apache-2.0
"""Tests for Control Plane `/v1/fleet/tool-call` endpoint."""
from __future__ import annotations

import json
import sys
from pathlib import Path

from flask import Flask

ROOT = Path(__file__).resolve().parents[1]
CP_DIR = ROOT / "control-plane"
if str(CP_DIR) not in sys.path:
    sys.path.insert(0, str(CP_DIR))

from cp.fleet_router import monta_fleet_router
from shared.fleet_tool_router import CandidateResponse


SAMPLE_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "search_docs",
            "description": "Search local docs.",
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string"}},
                "required": ["query"],
            },
        },
    }
]


def _make_app(monkeypatch, invoker):
    monkeypatch.setattr("cp.fleet_router._dream_review_auth_error", lambda: None)
    app = Flask(__name__)
    monta_fleet_router(app, invoker=invoker)
    return app.test_client()


def test_fleet_tool_call_quorum_agree_and_status(monkeypatch):
    def fake_invoke(node, messages, tools, **kwargs):
        return CandidateResponse(
            node_name=node.name,
            tool_calls=[{"search_docs": {"query": "lop3"}}],
        )

    client = _make_app(monkeypatch, fake_invoke)
    resp = client.post(
        "/v1/fleet/tool-call",
        json={"messages": [{"role": "user", "content": "Find lop3 docs"}], "tools": SAMPLE_TOOLS},
    )
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["object"] == "chat.completion"
    assert data["fleet_routing"]["strategy"] == "quorum_agree"
    assert data["fleet_routing"]["calls_made"] == 2
    tc = data["choices"][0]["message"]["tool_calls"]
    assert len(tc) == 1
    assert tc[0]["function"]["name"] == "search_docs"
    assert json.loads(tc[0]["function"]["arguments"]) == {"query": "lop3"}

    st = client.get("/v1/fleet/tool-call/status")
    assert st.status_code == 200
    st_data = st.get_json()
    assert st_data["ok"] is True
    assert st_data["metrics"]["requests_total"] == 1
    assert st_data["metrics"]["by_strategy"]["quorum_agree"] == 1


def test_fleet_tool_call_active_judge_on_disagreement(monkeypatch):
    def fake_invoke(node, messages, tools, **kwargs):
        if tools is None:
            return CandidateResponse(
                node_name=node.name,
                raw_content='{"winner": "B", "reason": "B calls search_docs with exact query"}',
            )
        if node.name == "hp_omen":
            return CandidateResponse(node_name=node.name, tool_calls=[])
        return CandidateResponse(
            node_name=node.name,
            tool_calls=[{"search_docs": {"query": "bfcl"}}],
        )

    client = _make_app(monkeypatch, fake_invoke)
    resp = client.post(
        "/v1/fleet/tool-call",
        json={"messages": [{"role": "user", "content": "Find bfcl docs"}], "tools": SAMPLE_TOOLS},
    )
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["fleet_routing"]["strategy"] == "active_judge"
    assert data["fleet_routing"]["judge_winner"] == "B"
    assert data["fleet_routing"]["chosen_node"] == "mac_m5"
    assert data["fleet_routing"]["calls_made"] == 3


def test_fleet_tool_call_validation_and_auth_enforcement(monkeypatch):
    def fake_invoke(node, messages, tools, **kwargs):
        return CandidateResponse(node_name=node.name, tool_calls=[])

    client = _make_app(monkeypatch, fake_invoke)
    bad = client.post("/v1/fleet/tool-call", json={"messages": [], "tools": SAMPLE_TOOLS})
    assert bad.status_code == 400

    # Enforce auth rejection when _dream_review_auth_error returns 401
    app2 = Flask(__name__)
    monkeypatch.setattr(
        "cp.fleet_router._dream_review_auth_error",
        lambda: ({"error": "unauthorized"}, 401),
    )
    monta_fleet_router(app2, invoker=fake_invoke)
    unauth = app2.test_client().post(
        "/v1/fleet/tool-call",
        json={"messages": [{"role": "user", "content": "hi"}], "tools": SAMPLE_TOOLS},
    )
    assert unauth.status_code == 401
