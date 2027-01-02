# SPDX-License-Identifier: Apache-2.0
"""Unit tests for shared/fast_weight_memory.py (Falcon-1/2/3)."""
from __future__ import annotations

import numpy as np

from shared.fast_weight_memory import FalconFastWeightMemory, rms_norm


def test_rms_norm_keeps_expected_l2_scale():
    x = np.array([3.0, -4.0, 5.0, -6.0], dtype=np.float32) * 100.0
    nx = rms_norm(x)
    assert np.isclose(np.dot(nx, nx), float(x.size), rtol=1e-4)


def test_falcon1_nlms_reduces_instantaneous_error_and_resists_scale_spike():
    rng = np.random.default_rng(7)
    mem = FalconFastWeightMemory(16, 8, variant="falcon1", beta=1.0, ridge_lambda=0.01, use_rms_norm=False)
    x = rng.normal(size=16).astype(np.float32) * 50.0  # large scale input
    v = rng.normal(size=8).astype(np.float32)

    s1 = mem.update_pair(x, v)
    s2 = mem.update_pair(x, v)
    assert s2.residual_norm < s1.residual_norm * 0.2
    assert np.isfinite(s2.state_frobenius)


def test_falcon3_sliding_window_retains_older_items_better_than_single_step():
    rng = np.random.default_rng(42)
    # Non-orthogonal keys in R^8 -> single-step falcon1 overwrites earlier items,
    # whereas falcon3 sliding window balances all 4 items in the window.
    keys = [rng.normal(size=8).astype(np.float32) for _ in range(4)]
    vals = [rng.normal(size=8).astype(np.float32) for _ in range(4)]

    f1 = FalconFastWeightMemory(8, 8, variant="falcon1", beta=1.2, ridge_lambda=0.01)
    f3 = FalconFastWeightMemory(8, 8, variant="falcon3", beta=1.2, ridge_lambda=0.01, window_size=4)

    for k, v in zip(keys, vals):
        f1.update_pair(k, v)
        f3.update_pair(k, v)

    err_f1 = np.mean([np.linalg.norm(f1.predict(k) - v) for k, v in zip(keys[:-1], vals[:-1])])
    err_f3 = np.mean([np.linalg.norm(f3.predict(k) - v) for k, v in zip(keys[:-1], vals[:-1])])
    assert err_f3 < err_f1


def test_raw_alignment_boundary_sentinel_and_per_channel_falcon2():
    mem = FalconFastWeightMemory(8, 4, variant="falcon2", beta=0.9, ridge_lambda=0.05)
    k1 = np.ones(8, dtype=np.float32)
    k2 = np.arange(8, dtype=np.float32)
    v2 = np.array([1.0, -1.0, 2.0, 0.5], dtype=np.float32)

    # t=1: boundary x1=0, no write
    out1, st1 = mem.observe_raw(k1, v2)
    assert st1 is None
    assert np.allclose(out1, 0.0)

    # t=2: writes (k1, v2)
    _, st2 = mem.observe_raw(k2, v2)
    assert st2 is not None
    assert st2.step_index == 1
    assert st2.surprise_ratio > 0.5
    pred_k1 = mem.predict(k1)
    assert float(np.dot(pred_k1, v2)) > 0.0
