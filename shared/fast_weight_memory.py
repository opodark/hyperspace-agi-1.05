# SPDX-License-Identifier: Apache-2.0
"""Fast Weight Attention Memory (Falcon-1 / Falcon-2 / Falcon-3) — Pure NumPy.

Implementa il predittore lineare associativo online descritto in:
"Fast Weight Attention for Continual Learning" (Zhang et al., 2026):

- Allineamento Read-After-Write (RAW): la coppia causale al passo t è
  `(x_t, v_t) = (phi(k_{t-1}), v_t)` (prefisso disponibile prima di osservare `v_t`).
- Normalizzazione QK-RMSNorm per stabilità numerica in qualsiasi scala.
- Tre varianti di aggiornamento NLMS + ridge decay `lambda_t`:
  * `falcon1`: plasticità scalare `eta_t = beta / (||x_t||^2 + lambda_t + eps)`
  * `falcon2`: plasticità per-canale `eta_t in R^{d_v}` (vettoriale su colonne di `S`)
  * `falcon3`: sliding-window mini-batch FIFO di ampiezza `B` con passo
    `eta_t = beta / (mu_t^(B) + lambda_t + eps)` dove `mu_t^(B) = lambda_max(X_t^T X_t) / B_t`
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Deque, Optional, Tuple

import numpy as np


def rms_norm(u: np.ndarray, eps: float = 1e-6) -> np.ndarray:
    """QK-RMSNorm: mantiene ||RMSNorm(u)||_2^2 ~= d_u (stabile in mixed precision)."""
    arr = np.asarray(u, dtype=np.float32)
    denom = float(np.sqrt(np.mean(arr * arr) + eps))
    return arr / denom


@dataclass(frozen=True)
class FalconStepStats:
    """Esito diagnostico di uno step di predizione/aggiornamento RAW."""

    step_index: int
    residual_norm: float
    surprise_ratio: float  # ||v_t - S^T x_t|| / (||v_t|| + eps)
    eta_mean: float
    state_frobenius: float


class FalconFastWeightMemory:
    """Memoria associativa online a dimensione fissa `S in R^{d_x x d_v}`."""

    def __init__(
        self,
        dx: int,
        dv: Optional[int] = None,
        *,
        variant: str = "falcon3",  # falcon1 | falcon2 | falcon3
        beta: float = 0.8,
        ridge_lambda: float = 0.05,
        window_size: int = 4,
        use_rms_norm: bool = True,
        eps: float = 1e-6,
    ) -> None:
        if variant not in ("falcon1", "falcon2", "falcon3"):
            raise ValueError(f"Unsupported Falcon variant: {variant}")
        if not (0.0 < beta < 2.0):
            raise ValueError(f"beta must be in (0, 2), got {beta}")
        self.dx = int(dx)
        self.dv = int(dv if dv is not None else dx)
        self.variant = variant
        self.beta = float(beta)
        self.ridge_lambda = float(max(0.0, ridge_lambda))
        self.window_size = max(1, int(window_size))
        self.use_rms_norm = bool(use_rms_norm)
        self.eps = float(eps)

        self.state = np.zeros((self.dx, self.dv), dtype=np.float32)
        self._window: Deque[Tuple[np.ndarray, np.ndarray]] = deque(maxlen=self.window_size)
        self._prev_key: Optional[np.ndarray] = None
        self._step = 0

    def _feat(self, k: np.ndarray) -> np.ndarray:
        arr = np.asarray(k, dtype=np.float32).reshape(self.dx)
        return rms_norm(arr, self.eps) if self.use_rms_norm else arr

    def predict(self, query: np.ndarray) -> np.ndarray:
        """Read: `o_t = S_t^T phi(q_t)`."""
        q = self._feat(query)
        return self.state.T @ q

    def update_pair(
        self,
        x_raw: np.ndarray,
        v: np.ndarray,
        *,
        beta_vec: Optional[np.ndarray] = None,
    ) -> FalconStepStats:
        """Aggiornamento diretto su coppia causale `(x_t, v_t)` con regola NLMS."""
        x = self._feat(x_raw)
        target = np.asarray(v, dtype=np.float32).reshape(self.dv)
        self._step += 1

        pred = self.state.T @ x
        residual = target - pred
        res_norm = float(np.linalg.norm(residual))
        tgt_norm = float(np.linalg.norm(target))
        surprise = res_norm / (tgt_norm + self.eps)

        if self.variant == "falcon3":
            self._window.append((x, target))
            bt = len(self._window)
            x_mat = np.stack([item[0] for item in self._window], axis=1)  # (dx, bt)
            gram = x_mat.T @ x_mat  # (bt, bt)
            eigvals = np.linalg.eigvalsh(gram)
            mu_b = float(max(0.0, eigvals[-1])) / float(bt)
            eta = self.beta / (mu_b + self.ridge_lambda + self.eps)
            grad_acc = np.zeros_like(self.state)
            for xj, vj in self._window:
                rj = vj - (self.state.T @ xj)
                grad_acc += np.outer(xj, rj)
            self.state = (1.0 - eta * self.ridge_lambda) * self.state + (eta / float(bt)) * grad_acc
            eta_mean = eta
        elif self.variant == "falcon2":
            energy = float(np.dot(x, x))
            if beta_vec is not None:
                b_vec = np.clip(np.asarray(beta_vec, dtype=np.float32).reshape(self.dv), 1e-4, 1.99)
            else:
                # Plasticità adattiva per-canale guidata dall'ampiezza relativa del residuo
                rel = np.abs(residual) / (np.max(np.abs(residual)) + self.eps)
                b_vec = self.beta * (0.5 + 0.5 * rel)
            eta_vec = b_vec / (energy + self.ridge_lambda + self.eps)
            decay_vec = 1.0 - self.ridge_lambda * eta_vec
            self.state = self.state * decay_vec[None, :] + np.outer(x, eta_vec * residual)
            eta_mean = float(np.mean(eta_vec))
        else:
            energy = float(np.dot(x, x))
            eta = self.beta / (energy + self.ridge_lambda + self.eps)
            self.state = (1.0 - eta * self.ridge_lambda) * self.state + eta * np.outer(x, residual)
            eta_mean = eta

        return FalconStepStats(
            step_index=self._step,
            residual_norm=round(res_norm, 6),
            surprise_ratio=round(surprise, 6),
            eta_mean=round(eta_mean, 6),
            state_frobenius=round(float(np.linalg.norm(self.state)), 6),
        )

    def observe_raw(
        self,
        key_t: np.ndarray,
        value_t: Optional[np.ndarray] = None,
    ) -> Tuple[np.ndarray, Optional[FalconStepStats]]:
        """Semantica Read-After-Write (RAW):

        Al passo `t=1` impone la boundary `x_1 = 0` (nessuna scrittura) e salva `k_1`.
        Dal passo `t>=2`, se `value_t` è fornito, scrive `(phi(k_{t-1}), v_t)` e legge `S_t^T phi(k_t)`.
        """
        stats: Optional[FalconStepStats] = None
        if self._prev_key is not None and value_t is not None:
            stats = self.update_pair(self._prev_key, value_t)
        self._prev_key = np.asarray(key_t, dtype=np.float32).reshape(self.dx).copy()
        out = self.predict(key_t)
        return out, stats
