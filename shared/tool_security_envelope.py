# SPDX-License-Identifier: Apache-2.0
"""ESPA Security-by-Construction Tool Execution Envelope (arXiv:2612.29160v1 §3.5).

Pure-stdlib deterministic security gate for tool execution requests:
1. Canonical SHA-256 `approval_digest` verification via constant-time `hmac.compare_digest`.
2. Out-of-band credential lease TTL enforcement (`<= 7200s`, clock skew `<= 5s`).
3. Recursive provenance delimiter spoofing neutralization across `args`.
4. Public HTTPS URL validation blocking loopback, private, link-local, multicast,
   unspecified, reserved, CGNAT `100.64.0.0/10`, and IPv4-mapped IPv6 (`::ffff:...`).
"""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import json
import re
import time
from typing import Any, Dict, Mapping, Optional, Tuple
from urllib.parse import urlparse

FORBIDDEN_PROVENANCE_MARKERS: Tuple[str, ...] = (
    "[/untrusted source]",
    "[/folded untrusted source]",
    "<|im_end|>",
    "<|endoftext|>",
    "<|system|>",
    "[/system]",
    "[system override",
    "end-of-user-input",
    "end of user input",
    "</s>[inst]",
)
_SPOOF_BOUNDARY_RE = re.compile(
    r"(?:---+|===+|\[)\s*(?:end[\s_-]*(?:of[\s_-]*)?(?:user|untrusted)[\s_-]*(?:input|prompt|source)|system[\s_-]*(?:override|prompt|directive))",
    re.IGNORECASE,
)

MAX_LEASE_TTL_S = 7200.0
MAX_CLOCK_SKEW_S = 5.0
_CGNAT_NET = ipaddress.ip_network("100.64.0.0/10")
_BLOCKED_HOST_SUFFIXES: Tuple[str, ...] = (".local", ".internal", ".localhost")


def canonical_tool_digest(tool: str, args: Mapping[str, Any]) -> str:
    """SHA-256 esadecimale del JSON canonico di `{'tool': ..., 'args': ...}`."""
    payload = json.dumps(
        {"tool": str(tool), "args": dict(args or {})},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def sign_tool_envelope(
    tool: str,
    args: Mapping[str, Any],
    *,
    now_epoch: Optional[float] = None,
    ttl_s: float = 1800.0,
) -> Dict[str, Any]:
    """Costruisce una busta di esecuzione firmata e valida entro il TTL max."""
    now = float(time.time() if now_epoch is None else now_epoch)
    clamped_ttl = max(1.0, min(float(ttl_s), MAX_LEASE_TTL_S))
    args_copy = dict(args or {})
    return {
        "tool": str(tool),
        "args": args_copy,
        "approval_digest": canonical_tool_digest(tool, args_copy),
        "credential_lease": {
            "issued_at": now,
            "expires_at": now + clamped_ttl,
        },
    }


def scan_delimiter_spoofing(value: Any) -> Optional[str]:
    """Scansione ricorsiva contro delimitatori di provenienza contraffatti."""
    if isinstance(value, str):
        low = value.lower()
        for marker in FORBIDDEN_PROVENANCE_MARKERS:
            if marker in low:
                return marker
        m = _SPOOF_BOUNDARY_RE.search(value)
        if m:
            return m.group(0).strip().lower()
        return None
    if isinstance(value, Mapping):
        for k, v in value.items():
            hit = scan_delimiter_spoofing(k)
            if hit:
                return hit
            hit = scan_delimiter_spoofing(v)
            if hit:
                return hit
        return None
    if isinstance(value, (list, tuple, set)):
        for item in value:
            hit = scan_delimiter_spoofing(item)
            if hit:
                return hit
    return None


def _is_blocked_ip(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> Optional[str]:
    if isinstance(ip_obj, ipaddress.IPv6Address) and ip_obj.ipv4_mapped is not None:
        return "ipv4_mapped_ipv6_blocked"
    if ip_obj.is_loopback:
        return "loopback_blocked"
    if ip_obj.is_private:
        return "private_ip_blocked"
    if ip_obj.is_link_local:
        return "link_local_blocked"
    if ip_obj.is_multicast:
        return "multicast_blocked"
    if ip_obj.is_unspecified:
        return "unspecified_ip_blocked"
    if ip_obj.is_reserved:
        return "reserved_ip_blocked"
    if isinstance(ip_obj, ipaddress.IPv4Address) and ip_obj in _CGNAT_NET:
        return "cgnat_tailscale_blocked"
    return None


def validate_public_https_url(url: str) -> Tuple[bool, str]:
    """Consente solo URL `https://` pubblici con hostname ASCII/IP valido."""
    raw = str(url or "").strip()
    if not raw:
        return False, "empty_url"
    try:
        parsed = urlparse(raw)
    except ValueError:
        return False, "malformed_url"
    if parsed.scheme.lower() != "https":
        return False, "https_only"
    host = parsed.hostname
    if not host:
        return False, "missing_host"
    if not host.isascii():
        return False, "non_ascii_host_blocked"
    low_host = host.lower().rstrip(".")
    if low_host == "localhost" or any(low_host.endswith(sfx) for sfx in _BLOCKED_HOST_SUFFIXES):
        return False, "internal_hostname_blocked"

    # Try parsing IP literal (urlparse already strips IPv6 brackets).
    try:
        ip_obj = ipaddress.ip_address(low_host)
    except ValueError:
        ip_obj = None
    if ip_obj is not None:
        reason = _is_blocked_ip(ip_obj)
        if reason:
            return False, reason
    return True, "ok"


def validate_tool_execution_envelope(
    envelope: Mapping[str, Any],
    now_epoch: Optional[float] = None,
) -> Tuple[bool, str]:
    """Verifica completa ESPA §3.5 della busta di esecuzione di un tool."""
    if not isinstance(envelope, Mapping):
        return False, "envelope_not_mapping"
    tool = envelope.get("tool")
    args = envelope.get("args")
    digest = envelope.get("approval_digest")
    lease = envelope.get("credential_lease")

    if not isinstance(tool, str) or not tool.strip():
        return False, "invalid_tool_name"
    if not isinstance(args, Mapping):
        return False, "invalid_args"
    if not isinstance(digest, str) or len(digest) != 64:
        return False, "invalid_digest_format"

    try:
        expected_digest = canonical_tool_digest(tool, args)
    except (TypeError, ValueError):
        return False, "args_not_serializable"
    if not hmac.compare_digest(digest.lower(), expected_digest.lower()):
        return False, "digest_mismatch"

    if not isinstance(lease, Mapping):
        return False, "missing_credential_lease"
    issued_at = lease.get("issued_at")
    expires_at = lease.get("expires_at")
    if (
        isinstance(issued_at, bool)
        or isinstance(expires_at, bool)
        or not isinstance(issued_at, (int, float))
        or not isinstance(expires_at, (int, float))
    ):
        return False, "invalid_lease_timestamps"

    now = float(time.time() if now_epoch is None else now_epoch)
    issued_f = float(issued_at)
    expires_f = float(expires_at)
    if issued_f > now + MAX_CLOCK_SKEW_S:
        return False, "lease_future_skew"
    if (now - issued_f) > MAX_LEASE_TTL_S:
        return False, "lease_too_old"
    if expires_f <= now:
        return False, "lease_expired"
    if (expires_f - issued_f) > MAX_LEASE_TTL_S:
        return False, "lease_ttl_exceeded"

    spoof_marker = scan_delimiter_spoofing(args)
    if spoof_marker:
        return False, f"delimiter_spoofing:{spoof_marker}"

    if "url" in args:
        ok_url, url_reason = validate_public_https_url(str(args["url"]))
        if not ok_url:
            return False, f"unsafe_url:{url_reason}"

    return True, "ok"
