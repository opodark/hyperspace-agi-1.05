# SPDX-License-Identifier: Apache-2.0
"""Unit tests for shared/geometric_memory_probe.py."""
from __future__ import annotations

import torch

from shared.geometric_memory_probe import (
    clifford_features,
    cosine_feature,
    nli_baseline_features,
)


def test_wedge_is_strictly_antisymmetric_and_zero_on_identical_vectors():
    u = torch.randn(4, 16)
    v = torch.randn(4, 16)

    w_uv = clifford_features(u, v, shifts=(1, 2), mode="wedge")
    w_vu = clifford_features(v, u, shifts=(1, 2), mode="wedge")
    assert torch.allclose(w_uv, -w_vu, atol=1e-6)

    w_uu = clifford_features(u, u, shifts=(1, 2), mode="wedge")
    assert torch.allclose(w_uu, torch.zeros_like(w_uu), atol=1e-6)


def test_feature_dimensions_match_contract():
    u = torch.randn(3, 384)
    v = torch.randn(3, 384)
    assert clifford_features(u, v, shifts=(1,), mode="full").shape == (3, 768)
    assert clifford_features(u, v, shifts=(1, 2), mode="full").shape == (3, 1536)
    assert clifford_features(u, v, shifts=(1, 2), mode="inner").shape == (3, 768)
    assert nli_baseline_features(u, v).shape == (3, 768)
    assert cosine_feature(u, v).shape == (3, 1)
