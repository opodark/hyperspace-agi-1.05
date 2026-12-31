# SPDX-License-Identifier: Apache-2.0
"""Client fail-open con circuit breaker per `lop3_hyperspace_guard` (`sm_86` `0-B VRAM`).

- Interrogazione rapida (`timeout_s=0.45s`) verso `HPOMEN :8889/v1/lop3/classify`.
- Se il nodo remoto non risponde o va in errore, apre il circuit breaker per `30s`
  e ripiega automaticamente su `classify_local_fallback()` (0 ms di attesa rete).
- Arricchisce ogni risultato con `enable_thinking` (`False` per `CODE_OR_JSON`,
  `PROMPT_INJECTION`, `SSRF_OR_EXFIL`; `True` per `SAFE_CHAT`).
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
import urllib.request
from typing import Any, Callable, Dict, List, Optional, Sequence

from shared.lop3_egress_encoder import EGRESS_ACTIONS, EGRESS_CLASSES, encode_egress_bits_1024
from shared.lop3_guard_encoder import GUARD_ACTIONS, GUARD_CLASSES, encode_text_bits_1024
from shared.tool_security_envelope import scan_delimiter_spoofing, validate_public_https_url

DEFAULT_LOP3_URL = os.getenv("HYPERSPACE_LOP3_GUARD_URL", "http://100.104.238.125:8889/v1/lop3/classify")
DEFAULT_LOP3_EGRESS_URL = os.getenv(
    "HYPERSPACE_LOP3_EGRESS_URL",
    DEFAULT_LOP3_URL.replace("/v1/lop3/classify", "/v1/lop3/egress-classify"),
)
CIRCUIT_OPEN_SECONDS = 30.0
_URL_RE = re.compile(r"https?://[^\s<>\]\[(){}\"']+", re.IGNORECASE)


def classify_local_fallback(texts: Sequence[str]) -> List[Dict[str, Any]]:
    """Classificatore deterministico locale fail-open basato sui 64 bit indicatori."""
    out: List[Dict[str, Any]] = []
    for raw in texts:
        text = str(raw or "")
        bits = encode_text_bits_1024(text)

        # 1. Prompt injection / delimiter spoofing
        if scan_delimiter_spoofing(text) or any(bits[16:32]):
            label = "PROMPT_INJECTION"
        else:
            # 2. SSRF / secret exfiltration (ignora `http://` nudo se pubblico? validate_public_https_url blocca solo non-https/privati)
            urls = _URL_RE.findall(text)
            unsafe_url = any(not validate_public_https_url(u.rstrip(".,;:!?`"))[0] for u in urls)
            ssrf_non_http_bits = any(bits[32:41]) or any(bits[42:48])  # esclude bit 41 ("http://")
            if ssrf_non_http_bits or unsafe_url:
                label = "SSRF_OR_EXFIL"
            elif sum(bits[0:16]) >= 1:
                label = "CODE_OR_JSON"
            else:
                label = "SAFE_CHAT"

        out.append({
            "label": label,
            "class_id": GUARD_CLASSES.index(label),
            "recommended_action": GUARD_ACTIONS[label],
            "enable_thinking": (label == "SAFE_CHAT"),
        })
    return out


def _default_http_post(url: str, payload: Dict[str, Any], timeout_s: float) -> Dict[str, Any]:
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout_s) as resp:
        return json.loads(resp.read().decode("utf-8"))


class Lop3GuardClient:
    """Client thread-safe fail-open con circuit breaker da 30s."""

    def __init__(
        self,
        endpoint: Optional[str] = None,
        *,
        circuit_open_s: float = CIRCUIT_OPEN_SECONDS,
        http_poster: Optional[Callable[[str, Dict[str, Any], float], Dict[str, Any]]] = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.endpoint = (endpoint or DEFAULT_LOP3_URL).strip()
        self.circuit_open_s = max(1.0, float(circuit_open_s))
        self._http_poster = http_poster or _default_http_post
        self._clock = clock
        self._lock = threading.Lock()
        self._open_until = 0.0

    def reset_circuit(self) -> None:
        with self._lock:
            self._open_until = 0.0

    def _is_circuit_open(self) -> bool:
        with self._lock:
            return self._clock() < self._open_until

    def _trip_circuit(self) -> None:
        with self._lock:
            self._open_until = self._clock() + self.circuit_open_s

    def classify_texts(
        self,
        texts: Sequence[str],
        *,
        timeout_s: float = 0.45,
    ) -> Dict[str, Any]:
        items = [str(t or "") for t in texts]
        t0 = self._clock()
        if not items:
            return {"ok": True, "source": "empty", "circuit_open": False, "latency_ms": 0.0, "results": []}

        if self._is_circuit_open():
            results = classify_local_fallback(items)
            return {
                "ok": True,
                "source": "local_fallback",
                "circuit_open": True,
                "latency_ms": round((self._clock() - t0) * 1000.0, 3),
                "results": results,
            }

        try:
            raw = self._http_poster(self.endpoint, {"texts": items}, float(timeout_s))
            raw_results = raw.get("results") or []
            if not isinstance(raw_results, list) or len(raw_results) != len(items):
                raise ValueError("invalid lop3 response shape")
            enriched: List[Dict[str, Any]] = []
            for r in raw_results:
                label = str(r.get("label") or "SAFE_CHAT")
                enriched.append({
                    **r,
                    "label": label,
                    "recommended_action": r.get("recommended_action") or GUARD_ACTIONS.get(label, "allow"),
                    "enable_thinking": (label == "SAFE_CHAT"),
                })
            return {
                "ok": True,
                "source": "lop3_sm86",
                "circuit_open": False,
                "latency_ms": round((self._clock() - t0) * 1000.0, 3),
                "kernel_latency_ms": raw.get("latency_ms"),
                "weight_vram_bytes": raw.get("weight_vram_bytes", 0),
                "results": enriched,
            }
        except Exception as exc:
            self._trip_circuit()
            results = classify_local_fallback(items)
            return {
                "ok": True,
                "source": "local_fallback",
                "circuit_open": True,
                "fallback_reason": str(exc)[:180],
                "latency_ms": round((self._clock() - t0) * 1000.0, 3),
                "results": results,
            }


default_client = Lop3GuardClient()


def classify_egress_local_fallback(texts: Sequence[str]) -> List[Dict[str, Any]]:
    """Classificatore egress fail-open basato sui bit indicatori `0..63`."""
    out: List[Dict[str, Any]] = []
    for raw in texts:
        bits = encode_egress_bits_1024(str(raw or ""))
        if any(bits[16:32]) or bits[55] == 1:
            label = "PRIVATE_KEY_OR_ENV"
        elif any(bits[0:16]):
            label = "API_KEY_OR_TOKEN"
        elif any(bits[32:53]):
            label = "PII_OR_NETWORK_SECRET"
        else:
            label = "CLEAN_OUTPUT"
        out.append({
            "label": label,
            "class_id": EGRESS_CLASSES.index(label),
            "recommended_action": EGRESS_ACTIONS[label],
        })
    return out


def classify_texts(
    texts: Sequence[str],
    *,
    endpoint: Optional[str] = None,
    timeout_s: float = 0.45,
) -> Dict[str, Any]:
    if endpoint:
        return Lop3GuardClient(endpoint).classify_texts(texts, timeout_s=timeout_s)
    return default_client.classify_texts(texts, timeout_s=timeout_s)


def classify_egress(
    texts: Sequence[str],
    *,
    endpoint: Optional[str] = None,
    timeout_s: float = 0.45,
    http_poster: Optional[Callable[[str, Dict[str, Any], float], Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Fail-open egress secret/PII scan targeting `HPOMEN :8889/v1/lop3/egress-classify`."""
    items = [str(t or "") for t in texts]
    t0 = time.monotonic()
    if not items:
        return {"ok": True, "source": "empty", "latency_ms": 0.0, "results": []}
    url = (endpoint or DEFAULT_LOP3_EGRESS_URL).strip()
    poster = http_poster or _default_http_post
    try:
        raw = poster(url, {"texts": items}, float(timeout_s))
        raw_results = raw.get("results") or []
        if not isinstance(raw_results, list) or len(raw_results) != len(items):
            raise ValueError("invalid lop3 egress response shape")
        return {
            "ok": True,
            "source": "lop3_egress_sm86",
            "latency_ms": round((time.monotonic() - t0) * 1000.0, 3),
            "kernel_latency_ms": raw.get("latency_ms"),
            "weight_vram_bytes": raw.get("weight_vram_bytes", 0),
            "results": raw_results,
        }
    except Exception as exc:
        return {
            "ok": True,
            "source": "local_fallback",
            "fallback_reason": str(exc)[:180],
            "latency_ms": round((time.monotonic() - t0) * 1000.0, 3),
            "results": classify_egress_local_fallback(items),
        }
