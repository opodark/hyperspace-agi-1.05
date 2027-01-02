# SPDX-License-Identifier: Apache-2.0
"""Unit tests for shared/fleet_tool_router.py (deterministic, zero network)."""
from __future__ import annotations

import pytest

from shared.fleet_tool_router import (
    CandidateResponse,
    FalconAdaptivePreRouter,
    FleetNode,
    SmartFleetToolRouter,
    build_tool_schema_map,
    parse_judge_verdict,
    parse_openai_tool_calls,
    validate_tool_calls_against_schema,
)


SAMPLE_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_weather",
            "description": "Get weather for a city.",
            "parameters": {
                "type": "object",
                "properties": {
                    "city": {"type": "string"},
                    "unit": {"type": "string", "enum": ["celsius", "fahrenheit"]},
                    "days": {"type": "integer"},
                },
                "required": ["city"],
            },
        },
    }
]


def _make_nodes():
    return (
        FleetNode("omen", "http://omen/v1/chat/completions", "gemma-4-26b"),
        FleetNode("mac", "http://mac/v1/chat/completions", "ornith-1.5-9b"),
        FleetNode("asus", "http://asus/v1/chat/completions", "qwen4-35b"),
    )


def test_schema_gate_catches_missing_required_type_and_enum():
    smap = build_tool_schema_map(SAMPLE_TOOLS)
    score_ok, details_ok = validate_tool_calls_against_schema(
        [{"get_weather": {"city": "Rome", "unit": "celsius", "days": 3}}], smap
    )
    assert score_ok == 0
    assert details_ok == []

    score_bad, details_bad = validate_tool_calls_against_schema(
        [{"get_weather": {"unit": "kelvin", "days": "three"}}], smap
    )
    assert score_bad >= 8  # missing required city (+3), enum (+3), integer (+2)
    assert any("missing_required:city" in d for d in details_bad)
    assert any("enum_mismatch" in d for d in details_bad)
    assert any("expected_integer" in d for d in details_bad)


def test_schema_gate_catches_nested_array_item_type_mismatch():
    tools = [{
        "type": "function",
        "function": {
            "name": "plot_series",
            "parameters": {
                "type": "object",
                "properties": {"interval": {"type": "array", "items": {"type": "integer"}}},
                "required": ["interval"],
            },
        },
    }]
    smap = build_tool_schema_map(tools)
    ok_score, _ = validate_tool_calls_against_schema([{"plot_series": {"interval": [1, 5]}}], smap)
    assert ok_score == 0
    bad_score, bad_details = validate_tool_calls_against_schema(
        [{"plot_series": {"interval": ["1", "5"]}}], smap
    )
    assert bad_score >= 2
    assert any("expected_integer" in d for d in bad_details)


def test_parse_judge_verdict_handles_json_and_thinking_tags():
    w, r = parse_judge_verdict('<think>Let me compare...</think>{"winner": "B", "reason": "Covers both cities."}')
    assert w == "B"
    assert "both cities" in r

    w2, _ = parse_judge_verdict('Winner is A because B missed required city.')
    assert w2 == "A"


def test_parse_openai_tool_calls_detects_truncated_json():
    calls, err = parse_openai_tool_calls(
        {"tool_calls": [{"function": {"name": "get_weather", "arguments": '{"city": "Rom'}}]}
    )
    assert calls == []
    assert err is not None and "invalid_json_args" in err


def test_router_quorum_agree_uses_only_2_calls():
    p, s, j = _make_nodes()
    called = []

    def fake_invoke(node, messages, tools, **kwargs):
        called.append(node.name)
        return CandidateResponse(node_name=node.name, tool_calls=[{"get_weather": {"city": "Rome"}}])

    router = SmartFleetToolRouter(p, s, j, invoker=fake_invoke)
    decision = router.route([{"role": "user", "content": "Weather in Rome"}], SAMPLE_TOOLS)
    assert decision.strategy == "quorum_agree"
    assert decision.calls_made == 2
    assert "asus" not in called


def test_router_schema_gate_picks_clean_candidate_without_calling_judge():
    p, s, j = _make_nodes()

    def fake_invoke(node, messages, tools, **kwargs):
        if node.name == "omen":
            return CandidateResponse(node_name="omen", tool_calls=[{"get_weather": {"days": "bad"}}])
        return CandidateResponse(node_name="mac", tool_calls=[{"get_weather": {"city": "Rome", "days": 2}}])

    router = SmartFleetToolRouter(p, s, j, invoker=fake_invoke)
    decision = router.route([{"role": "user", "content": "Weather in Rome for 2 days"}], SAMPLE_TOOLS)
    assert decision.strategy == "schema_gate_win"
    assert decision.chosen.node_name == "mac"
    assert decision.calls_made == 2


def test_router_active_judge_resolves_disagreement():
    p, s, j = _make_nodes()

    def fake_invoke(node, messages, tools, **kwargs):
        if node.name == "omen":
            return CandidateResponse(node_name="omen", tool_calls=[{"get_weather": {"city": "Rome"}}])
        if node.name == "mac":
            return CandidateResponse(
                node_name="mac",
                tool_calls=[{"get_weather": {"city": "Rome"}}, {"get_weather": {"city": "Milan"}}],
            )
        # Judge node receives tools=None
        assert tools is None
        return CandidateResponse(node_name="asus", raw_content='{"winner": "B", "reason": "Both cities requested"}')

    router = SmartFleetToolRouter(p, s, j, invoker=fake_invoke)
    decision = router.route([{"role": "user", "content": "Weather in Rome and Milan"}], SAMPLE_TOOLS)
    assert decision.strategy == "active_judge"
    assert decision.judge_winner == "B"
    assert decision.chosen.node_name == "mac"
    assert decision.calls_made == 3


def test_router_infra_failover_replaces_crashed_node():
    p, s, j = _make_nodes()

    def fake_invoke(node, messages, tools, **kwargs):
        if node.name == "omen":
            return CandidateResponse(node_name="omen", tool_calls=[])
        if node.name == "mac":
            return CandidateResponse(node_name="mac", error="http_500: llama-server crashed")
        return CandidateResponse(node_name="asus", tool_calls=[{"get_weather": {"city": "Rome"}}])

    router = SmartFleetToolRouter(p, s, j, invoker=fake_invoke)
    decision = router.route([{"role": "user", "content": "Weather in Rome"}], SAMPLE_TOOLS)
    assert decision.calls_made == 3
    assert "asus" in decision.candidates
    assert decision.chosen.node_name in ("omen", "asus")


def test_router_multi_turn_auto_fast_path_uses_1_call():
    p, s, j = _make_nodes()
    called = []

    def fake_invoke(node, messages, tools, **kwargs):
        called.append(node.name)
        return CandidateResponse(node_name=node.name, tool_calls=[{"get_weather": {"city": "Milan"}}])

    router = SmartFleetToolRouter(p, s, j, invoker=fake_invoke, mode="auto")
    msgs = [
        {"role": "user", "content": "Weather in Rome"},
        {"role": "assistant", "content": None},
        {"role": "tool", "tool_call_id": "c1", "content": '{"temp": 22}'},
        {"role": "user", "content": "Now Milan"},
    ]
    decision = router.route(msgs, SAMPLE_TOOLS)
    assert decision.strategy == "fast_path_primary"
    assert decision.calls_made == 1
    assert called == ["omen"]


def test_router_multi_turn_escalates_to_quorum_on_tool_error():
    p, s, j = _make_nodes()
    called = []

    def fake_invoke(node, messages, tools, **kwargs):
        called.append(node.name)
        return CandidateResponse(node_name=node.name, tool_calls=[{"get_weather": {"city": "Rome", "unit": "celsius"}}])

    router = SmartFleetToolRouter(p, s, j, invoker=fake_invoke, mode="auto")
    msgs = [
        {"role": "user", "content": "Weather in Rome"},
        {"role": "assistant", "content": None},
        {"role": "tool", "tool_call_id": "c1", "content": "Error: invalid unit 'kelvin'"},
    ]
    decision = router.route(msgs, SAMPLE_TOOLS)
    assert decision.strategy == "quorum_agree"
    assert decision.calls_made == 2
    assert set(called) == {"omen", "mac"}


def test_falcon_adaptive_prerouter_learns_fast_path_and_fails_open():
    import numpy as np

    p, s, j = _make_nodes()
    vec_ok = np.zeros(8, dtype=np.float32)
    vec_ok[0] = 1.0

    pre = FalconAdaptivePreRouter(
        embed_dim=8,
        escalation_threshold=0.35,
        warmup_steps=2,
        embedder=lambda _: vec_ok,
    )

    def fake_invoke(node, messages, tools, **kwargs):
        return CandidateResponse(node_name=node.name, tool_calls=[{"get_weather": {"city": "Rome"}}])

    router = SmartFleetToolRouter(p, s, j, invoker=fake_invoke, falcon_prerouter=pre)
    # Warmup 2 steps use full quorum (2 calls each)
    d1 = router.route([{"role": "user", "content": "Weather in Rome"}], SAMPLE_TOOLS)
    d2 = router.route([{"role": "user", "content": "Weather in Rome"}], SAMPLE_TOOLS)
    assert d1.strategy == "quorum_agree" and d1.calls_made == 2
    assert d2.strategy == "quorum_agree" and d2.calls_made == 2

    # Step 3 uses Falcon-1 fast path (1 call only!)
    d3 = router.route([{"role": "user", "content": "Weather in Rome"}], SAMPLE_TOOLS)
    assert d3.strategy == "falcon_fast_path"
    assert d3.calls_made == 1
    assert pre.snapshot()["fast_path_hits"] == 1

    # Fail-open when embedder returns None
    pre_down = FalconAdaptivePreRouter(embed_dim=8, warmup_steps=0, embedder=lambda _: None)
    router_down = SmartFleetToolRouter(p, s, j, invoker=fake_invoke, falcon_prerouter=pre_down)
    d_down = router_down.route([{"role": "user", "content": "Weather in Rome"}], SAMPLE_TOOLS)
    assert d_down.strategy == "quorum_agree"
    assert d_down.calls_made == 2
