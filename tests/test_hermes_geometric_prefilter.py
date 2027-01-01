# SPDX-License-Identifier: Apache-2.0
"""Tests for 3D GeometricMemoryPrefilter and `/memory/prefilter` on Hermes/memoria."""
from __future__ import annotations

import numpy as np

from shared.geometric_memory_probe import GeometricMemoryPrefilter, score_pair_3d_np


def test_score_pair_3d_distinguishes_coherent_tension_and_unrelated():
    u = np.zeros(16, dtype=np.float32)
    u[0:4] = 1.0

    # Nearly identical direction -> coherent_duplicate
    v_coh = u.copy()
    v_coh[0] = 0.98
    sc_coh = score_pair_3d_np(u, v_coh)
    assert sc_coh.relation == "coherent_duplicate"
    assert sc_coh.needs_verification is False
    assert sc_coh.cosine > 0.99

    # Shared topic component + orthogonal flip -> geometric_tension
    v_ten = u.copy()
    v_ten[4:8] = 1.15
    sc_ten = score_pair_3d_np(u, v_ten)
    assert sc_ten.relation == "geometric_tension"
    assert sc_ten.needs_verification is True
    assert sc_ten.wedge_norm >= 0.045 or sc_ten.diff_norm >= 0.66

    # Orthogonal topic -> unrelated
    v_unr = np.zeros(16, dtype=np.float32)
    v_unr[12:16] = 1.0
    sc_unr = score_pair_3d_np(u, v_unr)
    assert sc_unr.relation == "unrelated"
    assert sc_unr.needs_verification is False


def test_geometric_memory_prefilter_caches_embeddings_and_flags_tension():
    calls = []
    vecs = {
        "Payment gateway is operational.": np.array([1.0, 1.0, 0.0, 0.0, 0.0, 0.0], dtype=np.float32),
        "Payment gateway is offline.": np.array([1.0, 0.9, 0.95, 0.0, 0.0, 0.0], dtype=np.float32),
        "Weather in Milan is sunny.": np.array([0.0, 0.0, 0.0, 0.0, 1.0, 1.0], dtype=np.float32),
    }

    def fake_embed(texts):
        calls.append(list(texts))
        return [vecs[t] for t in texts]

    pf = GeometricMemoryPrefilter(embedder=fake_embed, cache_size=32)
    existing = [
        {"id": "m1", "text": "Payment gateway is operational."},
        {"id": "m2", "text": "Weather in Milan is sunny."},
    ]

    r1 = pf.screen({"text": "Payment gateway is offline."}, existing)
    assert r1["ok"] is True
    assert r1["needs_verification"] is True
    assert r1["tension_candidates"] == 1
    assert r1["matches"][0]["id"] == "m1"
    assert len(calls) == 1

    # Second run reuses cached embeddings -> 0 embedder calls
    r2 = pf.screen({"text": "Payment gateway is offline."}, existing)
    assert r2["needs_verification"] is True
    assert len(calls) == 1
