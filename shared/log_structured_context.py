# SPDX-License-Identifier: Apache-2.0
"""ESPA Log-Structured Context (LSC) — arXiv:2612.29160v1 §3.3.

Mantiene un log append-only byte-exact della conversazione per preservare la
prefix/KV-cache fra turni successivi:
- **Byte-exact immutability**: i messaggi già aggiunti non vengono mai riscritti.
- **Hysteretic trimming** (`rho = 0.6`): quando `total_tokens > max_budget_tokens`,
  elimina blocchi completi più vecchi (non pinnati) fino a `<= max_budget_tokens * rho`
  invece di invalidare il prefisso ad ogni singolo turno.
- **Extractive folding**: su output `tool`/`user` non fidati oltre
  `fold_threshold_chars`, estrae i segmenti più rilevanti **in ordine originale**
  e li incapsula con `[FOLDED UNTRUSTED SOURCE: ...]`.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Mapping, Optional

from shared.web_search import wrap_untrusted_source

DEFAULT_HYSTERETIC_RHO = 0.6
DEFAULT_FOLD_THRESHOLD_CHARS = 2400
DEFAULT_FOLD_TARGET_CHARS = 900


def estimate_tokens(text: str) -> int:
    """Stimatore veloce e deterministico (~4 byte UTF-8 per token)."""
    raw = str(text or "")
    if not raw:
        return 0
    return max(1, (len(raw.encode("utf-8")) + 3) // 4)


def extractive_fold(
    text: str,
    query: str = "",
    *,
    target_chars: int = DEFAULT_FOLD_TARGET_CHARS,
    source_label: str = "tool",
) -> str:
    """Riduce un testo molto lungo preservando i segmenti più informativi in ordine.

    Usa overlap lessicale con `query`, densità numerica/codice e bonus testa/coda,
    mantenendo l'ordine originale del documento e marcando il blocco come
    `[FOLDED UNTRUSTED SOURCE: ...]`.
    """
    raw = str(text or "").strip()
    orig_len = len(raw)
    label = str(source_label or "tool").replace("\n", " ").strip()[:120]
    if target_chars <= 0 or not raw:
        return f"[FOLDED UNTRUSTED SOURCE: {label} | original_chars={orig_len} -> folded_chars=0]\n[/FOLDED UNTRUSTED SOURCE]"

    if orig_len <= target_chars:
        return (
            f"[FOLDED UNTRUSTED SOURCE: {label} | original_chars={orig_len} -> folded_chars={orig_len}]\n"
            f"{raw}\n"
            "[/FOLDED UNTRUSTED SOURCE]"
        )

    # Suddivisione adattiva: paragrafi se presenti, altrimenti righe.
    chunks = [p.strip() for p in re.split(r"\n\s*\n", raw) if p.strip()]
    if len(chunks) <= 2:
        chunks = [ln.strip() for ln in raw.splitlines() if ln.strip()]
    if not chunks:
        body = raw[:target_chars]
        return (
            f"[FOLDED UNTRUSTED SOURCE: {label} | original_chars={orig_len} -> folded_chars={len(body)}]\n"
            f"{body}\n"
            "[/FOLDED UNTRUSTED SOURCE]"
        )

    q_terms = {w.lower() for w in re.findall(r"[a-zA-Z0-9_]+", str(query or "")) if len(w) > 2}
    scored = []
    n_chunks = len(chunks)
    for idx, ch in enumerate(chunks):
        words = set(re.findall(r"[a-zA-Z0-9_]+", ch.lower()))
        overlap = len(q_terms & words) if q_terms else 0
        has_num = 1 if re.search(r"\d", ch) else 0
        has_code = 1 if re.search(r"[=:{}()\[\]/]", ch) else 0
        anchor = 1 if (idx == 0 or idx == n_chunks - 1) else 0
        score = overlap * 4 + has_num * 2 + has_code + anchor
        scored.append((score, -idx, idx, ch))

    scored.sort(reverse=True)
    picked_idx: List[int] = []
    used = 0
    for _sc, _nidx, idx, ch in scored:
        sep = 2 if picked_idx else 0
        if used + sep + len(ch) > target_chars:
            if not picked_idx:
                picked_idx.append(idx)
                used = len(ch)
            continue
        picked_idx.append(idx)
        used += sep + len(ch)
        if used >= target_chars:
            break

    picked_idx.sort()
    body = "\n\n".join(chunks[i] for i in picked_idx)[:target_chars]
    return (
        f"[FOLDED UNTRUSTED SOURCE: {label} | original_chars={orig_len} -> folded_chars={len(body)}]\n"
        f"{body}\n"
        "[/FOLDED UNTRUSTED SOURCE]"
    )


@dataclass
class LSCEntry:
    """Singola voce immutabile del Log-Structured Context."""

    seq: int
    role: str
    raw_content: str
    tokens: int
    pinned: bool = False
    folded: bool = False
    provenance: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "LSCEntry":
        raw_content = str(data.get("raw_content", ""))
        return cls(
            seq=int(data.get("seq", 0)),
            role=str(data.get("role", "user")),
            raw_content=raw_content,
            tokens=int(data.get("tokens", estimate_tokens(raw_content))),
            pinned=bool(data.get("pinned", False)),
            folded=bool(data.get("folded", False)),
            provenance=str(data.get("provenance", "")),
        )


class LogStructuredContext:
    """Buffer conversazionale append-only con trimming isteretico (`rho=0.6`)."""

    def __init__(
        self,
        *,
        max_budget_tokens: int = 8192,
        rho: float = DEFAULT_HYSTERETIC_RHO,
        fold_threshold_chars: int = DEFAULT_FOLD_THRESHOLD_CHARS,
        fold_target_chars: int = DEFAULT_FOLD_TARGET_CHARS,
    ) -> None:
        if int(max_budget_tokens) < 128:
            raise ValueError("max_budget_tokens must be >= 128")
        if not (0.2 <= float(rho) < 1.0):
            raise ValueError("rho must be in [0.2, 1.0)")
        self.max_budget_tokens = int(max_budget_tokens)
        self.rho = float(rho)
        self.fold_threshold_chars = max(128, int(fold_threshold_chars))
        self.fold_target_chars = max(64, int(fold_target_chars))
        self._entries: List[LSCEntry] = []
        self._next_seq = 1
        self.trim_events = 0
        self.evicted_entries = 0
        self.prefix_preserved_appends = 0
        self.folded_entries = 0

    @property
    def total_tokens(self) -> int:
        return sum(e.tokens for e in self._entries)

    def _maybe_hysteretic_trim(self) -> bool:
        """Taglia blocchi più vecchi non pinnati solo quando si supera il budget."""
        if self.total_tokens <= self.max_budget_tokens:
            self.prefix_preserved_appends += 1
            return False

        target = int(self.max_budget_tokens * self.rho)
        trimmed_any = False
        newest_seq = self._entries[-1].seq if self._entries else -1

        while self.total_tokens > target:
            # Trova il primo elemento non pinnato che non sia l'ultimo appena inserito.
            drop_idx: Optional[int] = None
            for i, entry in enumerate(self._entries):
                if not entry.pinned and entry.seq != newest_seq:
                    drop_idx = i
                    break
            if drop_idx is None:
                break

            # Evita di lasciare un messaggio `tool` orfano subito dopo la rimozione di `assistant`.
            removed = [self._entries.pop(drop_idx)]
            while (
                drop_idx < len(self._entries)
                and not self._entries[drop_idx].pinned
                and self._entries[drop_idx].seq != newest_seq
                and self._entries[drop_idx].role == "tool"
            ):
                removed.append(self._entries.pop(drop_idx))

            self.evicted_entries += len(removed)
            trimmed_any = True

        if trimmed_any:
            self.trim_events += 1
        else:
            self.prefix_preserved_appends += 1
        return trimmed_any

    def append(
        self,
        role: str,
        content: str,
        *,
        pinned: Optional[bool] = None,
        untrusted_source: str = "",
        focus_query: str = "",
        allow_fold: bool = True,
    ) -> LSCEntry:
        """Aggiunge una voce immutabile (con folding opzionale su input non fidati)."""
        norm_role = str(role or "user").strip().lower()
        is_pinned = (norm_role == "system") if pinned is None else bool(pinned)
        raw = str(content or "")
        folded = False
        provenance = str(untrusted_source or "").strip()

        if allow_fold and norm_role in ("tool", "user") and provenance and len(raw) > self.fold_threshold_chars:
            raw = extractive_fold(
                raw,
                focus_query,
                target_chars=self.fold_target_chars,
                source_label=provenance,
            )
            folded = True
            self.folded_entries += 1
        elif provenance:
            raw = wrap_untrusted_source(provenance, raw)

        entry = LSCEntry(
            seq=self._next_seq,
            role=norm_role,
            raw_content=raw,
            tokens=estimate_tokens(raw),
            pinned=is_pinned,
            folded=folded,
            provenance=provenance,
        )
        self._next_seq += 1
        self._entries.append(entry)
        self._maybe_hysteretic_trim()
        return entry

    def to_messages(self) -> List[Dict[str, str]]:
        """Ritorna la vista messaggi byte-exact per `/v1/chat/completions`."""
        return [{"role": e.role, "content": e.raw_content} for e in self._entries]

    def prefix_digest(self, upto_count: Optional[int] = None) -> str:
        """SHA-256 canonico del prefisso (prova matematica di immutabilità)."""
        msgs = self.to_messages()
        if upto_count is not None:
            msgs = msgs[: int(upto_count)]
        payload = json.dumps(msgs, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(payload).hexdigest()

    def stats(self) -> Dict[str, Any]:
        total_appends = self.trim_events + self.prefix_preserved_appends
        return {
            "entries": len(self._entries),
            "pinned_entries": sum(1 for e in self._entries if e.pinned),
            "folded_entries": self.folded_entries,
            "total_tokens": self.total_tokens,
            "max_budget_tokens": self.max_budget_tokens,
            "rho": self.rho,
            "trim_target_tokens": int(self.max_budget_tokens * self.rho),
            "trim_events": self.trim_events,
            "evicted_entries": self.evicted_entries,
            "prefix_preserved_appends": self.prefix_preserved_appends,
            "prefix_stability_ratio": round(
                self.prefix_preserved_appends / max(1, total_appends), 4
            ),
        }

    def to_dict(self) -> Dict[str, Any]:
        return {
            "max_budget_tokens": self.max_budget_tokens,
            "rho": self.rho,
            "fold_threshold_chars": self.fold_threshold_chars,
            "fold_target_chars": self.fold_target_chars,
            "next_seq": self._next_seq,
            "trim_events": self.trim_events,
            "evicted_entries": self.evicted_entries,
            "prefix_preserved_appends": self.prefix_preserved_appends,
            "folded_entries": self.folded_entries,
            "entries": [e.to_dict() for e in self._entries],
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "LogStructuredContext":
        ctx = cls(
            max_budget_tokens=int(data.get("max_budget_tokens", 8192)),
            rho=float(data.get("rho", DEFAULT_HYSTERETIC_RHO)),
            fold_threshold_chars=int(data.get("fold_threshold_chars", DEFAULT_FOLD_THRESHOLD_CHARS)),
            fold_target_chars=int(data.get("fold_target_chars", DEFAULT_FOLD_TARGET_CHARS)),
        )
        ctx._entries = [LSCEntry.from_dict(e) for e in data.get("entries", [])]
        max_seq = max((e.seq for e in ctx._entries), default=0)
        ctx._next_seq = max(int(data.get("next_seq", 1)), max_seq + 1)
        ctx.trim_events = int(data.get("trim_events", 0))
        ctx.evicted_entries = int(data.get("evicted_entries", 0))
        ctx.prefix_preserved_appends = int(data.get("prefix_preserved_appends", 0))
        ctx.folded_entries = int(data.get("folded_entries", 0))
        return ctx
