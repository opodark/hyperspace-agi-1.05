# SPDX-License-Identifier: Apache-2.0
"""Pool multi-Control Plane con failover automatico e failback ordinato.

Consente ai nodi worker, agli script R&D e ai client della mesh di avere una lista
ordinata di Control Plane (es. Mac primario -> ASUS standby -> OMEN/Pocket Hub)
passando automaticamente al backup quando il primario diventa irraggiungibile e
rientrando sul primario appena torna sano.
"""
from __future__ import annotations

import os
import threading
import time
import urllib.request
from typing import Callable, Dict, List, Optional


def parse_cp_urls(
    primary_url: str = "",
    failover_urls: str = "",
    env_keys: tuple[str, ...] = ("CP_FAILOVER_URLS", "CONTROL_PLANE_URLS"),
) -> List[str]:
    """Costruisce una lista deduplicata e ordinata di URL base Control Plane."""
    raw_items: List[str] = []
    if primary_url:
        raw_items.append(primary_url)
    if failover_urls:
        raw_items.extend(failover_urls.split(","))
    for key in env_keys:
        val = os.getenv(key, "").strip()
        if val:
            raw_items.extend(val.split(","))
    out: List[str] = []
    seen = set()
    for item in raw_items:
        url = item.strip().rstrip("/")
        if not url or url in seen:
            continue
        seen.add(url)
        out.append(url)
    return out


def _default_health_probe(base_url: str, timeout_s: float = 2.5) -> bool:
    try:
        req = urllib.request.Request(
            f"{base_url.rstrip('/')}/health",
            headers={"User-Agent": "HyperSpace-CPFailover/1.05"},
        )
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            return 200 <= getattr(resp, "status", 200) < 300
    except Exception:
        return False


class ControlPlaneFailoverPool:
    """Seleziona il primo Control Plane sano in ordine di priorità con cooldown sui guasti."""

    def __init__(
        self,
        urls: List[str],
        *,
        probe_fn: Optional[Callable[[str, float], bool]] = None,
        probe_timeout_s: float = 2.5,
        cooldown_s: float = 30.0,
        cache_ttl_s: float = 15.0,
    ) -> None:
        self._urls = [u.strip().rstrip("/") for u in urls if u and u.strip()]
        self._probe_fn = probe_fn or _default_health_probe
        self._probe_timeout_s = max(0.5, float(probe_timeout_s))
        self._cooldown_s = max(1.0, float(cooldown_s))
        self._cache_ttl_s = max(0.5, float(cache_ttl_s))
        self._lock = threading.Lock()
        self._cooldown_until: Dict[str, float] = {}
        self._last_selected: str = self._urls[0] if self._urls else ""
        self._last_checked_at: float = 0.0

    @property
    def urls(self) -> List[str]:
        return list(self._urls)

    def mark_failed(self, url: str) -> None:
        """Segna un Control Plane come temporaneamente non raggiungibile."""
        clean = (url or "").strip().rstrip("/")
        if not clean:
            return
        with self._lock:
            self._cooldown_until[clean] = time.monotonic() + self._cooldown_s
            self._last_checked_at = 0.0

    def mark_ok(self, url: str) -> None:
        clean = (url or "").strip().rstrip("/")
        if not clean:
            return
        with self._lock:
            self._cooldown_until.pop(clean, None)
            self._last_selected = clean
            self._last_checked_at = time.monotonic()

    def active_url(self, *, force_probe: bool = False) -> str:
        """Restituisce il primo CP raggiungibile in ordine di priorità (o il primo configurato se tutti giù)."""
        if not self._urls:
            return ""
        if len(self._urls) == 1:
            return self._urls[0]

        now = time.monotonic()
        with self._lock:
            if (
                not force_probe
                and self._last_selected
                and (now - self._last_checked_at) < self._cache_ttl_s
                and self._cooldown_until.get(self._last_selected, 0.0) <= now
            ):
                return self._last_selected
            cooldowns = dict(self._cooldown_until)

        # Prova prima gli URL non in cooldown, poi quelli in cooldown come ultima spiaggia
        ordered = [u for u in self._urls if cooldowns.get(u, 0.0) <= now]
        ordered.extend(u for u in self._urls if u not in ordered)

        for cand in ordered:
            if self._probe_fn(cand, self._probe_timeout_s):
                self.mark_ok(cand)
                return cand
            with self._lock:
                self._cooldown_until[cand] = time.monotonic() + self._cooldown_s

        # Tutti irraggiungibili: ritorna il primario così il chiamante registra l'errore atteso
        return self._urls[0]

    def ordered_candidates(self) -> List[str]:
        """Restituisce gli URL ordinati mettendo per primo il CP attivo corrente (utile per retry)."""
        if not self._urls:
            return []
        best = self.active_url()
        out = [best] if best else []
        for u in self._urls:
            if u not in out:
                out.append(u)
        return out
