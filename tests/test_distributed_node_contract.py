# SPDX-License-Identifier: Apache-2.0
"""Test contratto distribuito P2 per registry/registry.py."""

from __future__ import annotations

import importlib.util
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REG_PATH = ROOT / "registry" / "registry.py"
spec = importlib.util.spec_from_file_location("hs_registry", REG_PATH)
assert spec and spec.loader
reg = importlib.util.module_from_spec(spec)
sys.modules["hs_registry"] = reg
spec.loader.exec_module(reg)


def _reset():
    reg.nodes.clear()
    reg.node_seq.clear()
    reg.node_idem.clear()


def test_envelope_v2_registration_and_capabilities():
    _reset()
    env = reg.RouterHeartbeatEnvelope(
        node_id="HpOmen",
        public_address="http://100.104.238.125:8889",
        seq=1,
        idempotency_key="HpOmen:1:100",
        models=["unsloth/gemma-4-26B-A4B-it-GGUF"],
        capabilities=["unsloth/gemma-4-26B-A4B-it-GGUF", "lop3-guard:0B-VRAM"],
        upstream_count=1,
        lop3_guard=True,
    )
    res = reg.nodes_heartbeat_v2(env)
    assert res["ok"] is True
    assert res["duplicate"] is False
    assert res["ignored_late"] is False
    rec = reg.nodes["HpOmen"]
    assert rec.metadata["version"] == "2.0"
    assert rec.metadata["lop3_guard"] == "true"
    assert "lop3-guard:0B-VRAM" in rec.metadata["capabilities"]


def test_duplicate_idempotency_and_late_rejection():
    _reset()
    env5 = reg.RouterHeartbeatEnvelope(
        node_id="ASUS",
        public_address="http://100.64.31.18:8889",
        seq=5,
        idempotency_key="ASUS:5:200",
        models=["qwen4-35b-a3b-ud-q4_k_xl"],
        upstream_count=1,
    )
    r1 = reg.nodes_heartbeat_v2(env5)
    assert r1["duplicate"] is False and r1["seq"] == 5

    # Duplicato identico
    r_dup = reg.nodes_heartbeat_v2(env5)
    assert r_dup["duplicate"] is True

    # Messaggio tardivo (seq=3 < seq=5) ignorato senza sovrascrivere lo stato!
    env3 = reg.RouterHeartbeatEnvelope(
        node_id="ASUS",
        public_address="http://100.64.31.18:8889",
        seq=3,
        idempotency_key="ASUS:3:150",
        models=["stale-model"],
        upstream_count=0,
    )
    r_late = reg.nodes_heartbeat_v2(env3)
    assert r_late["ignored_late"] is True
    assert r_late["accepted_seq"] == 5
    assert reg.nodes["ASUS"].metadata["models"] == "qwen4-35b-a3b-ud-q4_k_xl"


def test_ttl_eviction_resets_sequence_state():
    _reset()
    env = reg.RouterHeartbeatEnvelope(
        node_id="GhostNode",
        public_address="http://100.1.2.3:8889",
        seq=10,
        idempotency_key="GhostNode:10:1",
        upstream_count=1,
    )
    reg.nodes_heartbeat_v2(env)
    reg.nodes["GhostNode"].last_seen = time.time() - (reg.TTL_SECONDS + 5)
    reg.prune_stale_nodes()
    assert "GhostNode" not in reg.nodes
    assert "GhostNode" not in reg.node_seq
    assert "GhostNode" not in reg.node_idem
