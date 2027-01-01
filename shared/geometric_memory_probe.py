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

import json
import math
import urllib.request
from collections import OrderedDict
from dataclasses import dataclass
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np

try:
    import torch
    import torch.nn as nn
    import torch.nn.functional as F
except ImportError:  # pragma: no cover - runtime without torch
    torch = None  # type: ignore[assignment]
    nn = None  # type: ignore[assignment]
    F = None  # type: ignore[assignment]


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


class LinearProbeClassifier(nn.Module if nn is not None else object):
    """Classificatore lineare L2-regolarizzato per confronti A/B equi."""

    def __init__(self, in_dim: int, num_classes: int) -> None:
        super().__init__()
        self.proj = nn.Linear(in_dim, num_classes)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.proj(x)


@dataclass(frozen=True)
class GeometricPairScore:
    """Metriche 3D compatte `(cosine, wedge_norm, diff_norm)` per pre-filtro memoria."""

    cosine: float
    wedge_norm: float
    diff_norm: float
    relation: str  # coherent_duplicate | geometric_tension | complementary | unrelated
    needs_verification: bool


def score_pair_3d_np(
    u: np.ndarray,
    v: np.ndarray,
    *,
    coherent_cos_min: float = 0.78,
    tension_cos_min: float = 0.48,
    complementary_cos_min: float = 0.35,
    tension_wedge_min: float = 0.045,
    tension_diff_min: float = 0.66,
) -> GeometricPairScore:
    """Calcola in puro NumPy le 3 feature geometriche su vettori 1D `(D,)`.

    Soglie calibrate su `all-minilm` (384D) con vettori L2-normalizzati:
    - `cos >= 0.78` e `diff < 0.66` -> `coherent_duplicate`
    - `cos >= 0.48` e (`diff >= 0.66` o `wedge >= 0.045`) -> `geometric_tension`
    - `0.35 <= cos < 0.48` -> `complementary`
    - `cos < 0.35` -> `unrelated`
    """
    u_arr = np.asarray(u, dtype=np.float32)
    v_arr = np.asarray(v, dtype=np.float32)
    u_norm = float(np.linalg.norm(u_arr)) or 1.0
    v_norm = float(np.linalg.norm(v_arr)) or 1.0
    un = u_arr / u_norm
    vn = v_arr / v_norm

    cos_val = float(np.dot(un, vn))
    un_s = np.roll(un, -1)
    vn_s = np.roll(vn, -1)
    wedge_vec = un * vn_s - un_s * vn
    wedge_val = float(np.linalg.norm(wedge_vec))
    diff_val = float(np.linalg.norm(un - vn))

    if cos_val < complementary_cos_min:
        relation = "unrelated"
        needs_verif = False
    elif cos_val < tension_cos_min:
        relation = "complementary"
        needs_verif = False
    elif cos_val >= coherent_cos_min and diff_val < tension_diff_min and wedge_val < tension_wedge_min:
        relation = "coherent_duplicate"
        needs_verif = False
    elif diff_val >= tension_diff_min or wedge_val >= tension_wedge_min:
        relation = "geometric_tension"
        needs_verif = True
    else:
        relation = "complementary"
        needs_verif = False

    return GeometricPairScore(
        cosine=round(cos_val, 4),
        wedge_norm=round(wedge_val, 4),
        diff_norm=round(diff_val, 4),
        relation=relation,
        needs_verification=needs_verif,
    )


def extract_entry_text(entry: Any) -> str:
    """Estrae testo confrontabile da una voce di memoria Hermes/legacy."""
    if isinstance(entry, str):
        return entry.strip()
    if not isinstance(entry, dict):
        return ""
    for key in ("text", "content", "summary", "fact", "message", "note"):
        val = entry.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    payload = entry.get("payload")
    if isinstance(payload, dict):
        for key in ("text", "content", "summary", "fact", "message"):
            val = payload.get(key)
            if isinstance(val, str) and val.strip():
                return val.strip()
    return ""


def _ollama_embed_batch(
    texts: Sequence[str],
    *,
    embed_url: str = "http://127.0.0.1:11434/api/embed",
    model: str = "all-minilm",
    timeout_s: float = 5.0,
) -> List[np.ndarray]:
    req = urllib.request.Request(
        embed_url,
        data=json.dumps({"model": model, "input": list(texts)}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout_s) as resp:
        body = json.loads(resp.read().decode("utf-8"))
    return [np.asarray(vec, dtype=np.float32) for vec in (body.get("embeddings") or [])]


class GeometricMemoryPrefilter:
    """Pre-filtro 3D leggero (Stage 1) per memoria condivisa Hermes.

    Usa una LRU cache in RAM sugli embedding già calcolati così i controlli
    ripetuti sulle voci attive costano <1 ms senza ri-embeddare tutta la memoria.
    """

    def __init__(
        self,
        *,
        embedder: Optional[Callable[[Sequence[str]], List[np.ndarray]]] = None,
        embed_url: str = "http://127.0.0.1:11434/api/embed",
        model: str = "all-minilm",
        cache_size: int = 512,
    ) -> None:
        self._embedder = embedder
        self.embed_url = embed_url
        self.model = model
        self._cache_size = max(16, int(cache_size))
        self._cache: "OrderedDict[str, np.ndarray]" = OrderedDict()

    def _get_embeddings(self, texts: Sequence[str]) -> Dict[str, np.ndarray]:
        missing = [t for t in dict.fromkeys(texts) if t and t not in self._cache]
        if missing:
            vecs = (
                self._embedder(missing)
                if self._embedder is not None
                else _ollama_embed_batch(missing, embed_url=self.embed_url, model=self.model)
            )
            for txt, vec in zip(missing, vecs):
                self._cache[txt] = np.asarray(vec, dtype=np.float32)
                self._cache.move_to_end(txt)
                while len(self._cache) > self._cache_size:
                    self._cache.popitem(last=False)
        out: Dict[str, np.ndarray] = {}
        for t in texts:
            if t in self._cache:
                self._cache.move_to_end(t)
                out[t] = self._cache[t]
        return out

    def screen(
        self,
        candidate_entry: Any,
        existing_entries: Sequence[Any],
        *,
        top_k: int = 5,
    ) -> Dict[str, Any]:
        """Confronta `candidate_entry` contro `existing_entries` e segnala tensioni/duplicati."""
        cand_text = extract_entry_text(candidate_entry)
        if not cand_text:
            return {
                "ok": True,
                "candidate_text": "",
                "checked": 0,
                "needs_verification": False,
                "coherent_duplicates": 0,
                "tension_candidates": 0,
                "matches": [],
            }

        items: List[Tuple[int, str, Any]] = []
        for idx, ent in enumerate(existing_entries or []):
            txt = extract_entry_text(ent)
            if txt and txt != cand_text:
                items.append((idx, txt, ent))

        if not items:
            return {
                "ok": True,
                "candidate_text": cand_text,
                "checked": 0,
                "needs_verification": False,
                "coherent_duplicates": 0,
                "tension_candidates": 0,
                "matches": [],
            }

        embs = self._get_embeddings([cand_text] + [txt for _, txt, _ in items])
        u = embs.get(cand_text)
        if u is None:
            return {
                "ok": False,
                "error": "missing_candidate_embedding",
                "candidate_text": cand_text,
                "checked": 0,
                "needs_verification": False,
                "matches": [],
            }

        scored: List[Dict[str, Any]] = []
        coherent_dups = 0
        tension_cnt = 0
        for idx, txt, ent in items:
            v = embs.get(txt)
            if v is None:
                continue
            sc = score_pair_3d_np(u, v)
            if sc.relation == "coherent_duplicate":
                coherent_dups += 1
            elif sc.relation == "geometric_tension":
                tension_cnt += 1
            if sc.relation != "unrelated":
                entry_id = ent.get("id") if isinstance(ent, dict) else None
                scored.append({
                    "index": idx,
                    "id": entry_id,
                    "text": txt[:200],
                    "cosine": sc.cosine,
                    "wedge_norm": sc.wedge_norm,
                    "diff_norm": sc.diff_norm,
                    "relation": sc.relation,
                    "needs_verification": sc.needs_verification,
                })

        scored.sort(
            key=lambda r: (r["needs_verification"], r["cosine"], r["wedge_norm"]),
            reverse=True,
        )
        return {
            "ok": True,
            "candidate_text": cand_text,
            "checked": len(items),
            "needs_verification": tension_cnt > 0,
            "coherent_duplicates": coherent_dups,
            "tension_candidates": tension_cnt,
            "matches": scored[: max(1, int(top_k))],
        }
