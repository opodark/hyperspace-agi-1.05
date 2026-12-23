# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

from scripts.node_v1_router import ENGINE_PATTERNS, RouterState


def test_engine_patterns_match_strata_and_all_engines():
    for name in ("strata-desktop", "llama-server.exe", "ollama", "UnslothStudio", "LM-Studio", "vllm"):
        assert ENGINE_PATTERNS.search(name), f"should match {name}"


def test_router_state_tracks_ephemeral_port_changes():
    state = RouterState(listen_port=8889)

    def fake_probe_v1(port: int):
        if port == 63136:
            return True, ["qwen4-q4-xl"]
        return False, []

    found = state.refresh_once(
        candidates=[{"process": "strata-desktop", "port": 63136}],
        probe_fn=fake_probe_v1,
    )
    assert len(found) == 1
    assert state.pick_upstream("qwen4")["port"] == 63136

    # Simulate Strata restarting onto a brand-new random port
    def fake_probe_v2(port: int):
        if port == 54210:
            return True, ["qwen4-q4-xl"]
        return False, []

    state.refresh_once(
        candidates=[{"process": "strata-desktop", "port": 54210}],
        probe_fn=fake_probe_v2,
    )
    assert state.pick_upstream("qwen4")["port"] == 54210
    assert [m["id"] for m in state.merged_models()] == ["qwen4-q4-xl"]


def test_router_state_skips_own_listen_port():
    state = RouterState(listen_port=8889)
    found = state.refresh_once(
        candidates=[{"process": "llama-server", "port": 8889}],
        probe_fn=lambda p: (True, ["should-skip"]),
    )
    assert found == []
    assert state.pick_upstream() is None
