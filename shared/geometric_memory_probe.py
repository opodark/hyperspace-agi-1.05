# SPDX-License-Identifier: Apache-2.0
"""Clifford Geometric Memory Probe — Sperimentazione controllata su embedding 1D.

Adatta il Prodotto Geometrico Sparse-Rolled di CliffordNet (arXiv:2601.06793v2)
da mappe 2D a coppie di embedding semantici 1D (u, v) in R^D:

  Dot_s(u, v)   = silu(u * roll(v, s))               [coerenza simmetrica]
  Wedge_s(u, v) = u * roll(v, s) - roll(u, s) * v    [struttura antisimmetrica]

Espone anche le feature baseline standard NLI (cosine, u*v, |u-v|, u-v)
per confronti A/B rigorosi a parità di dimensionalità.
"""
from __future__ import annotations

from typing import Iterable, Sequence

import torch
import torch.nn as nn
import torch.nn.functional as F


def clifford_features(
    u: torch.Tensor,
    v: torch.Tensor,
    shifts: Sequence[int] = (1, 2),
    mode: str = "full",
) -> torch.Tensor:
    """Calcola feature Clifford sparse-rolled su batch `(N, D)`."""
    if u.shape != v.shape or u.ndim != 2:
        raise ValueError(f"Expected matching 2D tensors, got {u.shape} and {v.shape}")
    if mode not in ("full", "inner", "wedge"):
        raise ValueError(f"Unsupported mode: {mode}")

    parts = []
    for s in shifts:
        u_s = torch.roll(u, shifts=-int(s), dims=-1)
        v_s = torch.roll(v, shifts=-int(s), dims=-1)
        if mode in ("full", "inner"):
            parts.append(F.silu(u * v_s))
        if mode in ("full", "wedge"):
            parts.append(u * v_s - u_s * v)
    return torch.cat(parts, dim=-1)


def nli_baseline_features(u: torch.Tensor, v: torch.Tensor) -> torch.Tensor:
    """Baseline standard NLI: `[u * v, |u - v|]` (dimensione `2D`)."""
    return torch.cat([u * v, torch.abs(u - v)], dim=-1)


def directional_baseline_features(u: torch.Tensor, v: torch.Tensor) -> torch.Tensor:
    """Baseline direzionale: `[u * v, u - v]` (dimensione `2D`, sensibile all'ordine)."""
    return torch.cat([u * v, u - v], dim=-1)


def cosine_feature(u: torch.Tensor, v: torch.Tensor) -> torch.Tensor:
    """Baseline scalare 1D: `cos(u, v)`."""
    return F.cosine_similarity(u, v, dim=-1).unsqueeze(-1)


class LinearProbeClassifier(nn.Module):
    """Classificatore lineare L2-regolarizzato per confronti A/B equi."""

    def __init__(self, in_dim: int, num_classes: int) -> None:
        super().__init__()
        self.proj = nn.Linear(in_dim, num_classes)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.proj(x)
