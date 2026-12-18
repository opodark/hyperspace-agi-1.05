# SPDX-License-Identifier: Apache-2.0
"""Failover Standby / Auto-Promozione per il Control Plane HyperSpace.

Permette a un Control Plane secondario (es. ASUS V16 con memoria in mirror) di
monitorare il Control Plane primario (es. Mac M5) tramite ``PocketHubGuard``:
- Se ``CP_STANDBY_PRIMARY_URL`` non è configurato: il nodo opera come CP primario
  (nessun watchdog avviato, zero overhead).
- Se ``CP_STANDBY_PRIMARY_URL`` è configurato:
  - resta in ``standby`` finché il primario risponde su ``/health``;
  - dopo ``CP_FAILOVER_THRESHOLD_MISSES`` (default 3) mancate risposte consecutive
    si auto-promuove in ``active_failover`` prendendo il posto del primario;
  - al rientro del primario (``CP_FAILOVER_RECOVERY_HITS``, default 2) torna
    ordinatamente in ``standby``.
"""
from __future__ import annotations

import logging
import os
from typing import Any, Callable, Dict, Optional

from flask import jsonify, request

from shared.pocket_hub_guard import PocketHubGuard, PocketHubState

logger = logging.getLogger("hyperspace.cp.failover")

_guard: Optional[PocketHubGuard] = None


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, str(default)).strip())
    except Exception:
        return default


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)).strip())
    except Exception:
        return default


def get_failover_guard() -> Optional[PocketHubGuard]:
    return _guard


def failover_status_payload() -> Dict[str, Any]:
    """Stato dettagliato del ruolo CP (primary vs standby/active_failover)."""
    if _guard is None:
        return {
            "cp_role": "primary",
            "standby_enabled": False,
            "is_active_cp": True,
            "failover_active": False,
            "state": "primary",
            "primary_cp_url": "",
        }
    st = _guard.snapshot()
    state_val = str(st.get("state") or "standby")
    active = bool(st.get("is_active_hub"))
    return {
        "cp_role": "active_failover" if active else state_val,
        "standby_enabled": True,
        "is_active_cp": active,
        "failover_active": active,
        **st,
    }


def failover_health_fields() -> Dict[str, Any]:
    """Campi sintetici da includere in GET /health."""
    payload = failover_status_payload()
    out: Dict[str, Any] = {
        "cp_role": payload["cp_role"],
        "failover_active": payload["failover_active"],
    }
    if payload["standby_enabled"]:
        out["primary_cp_url"] = payload.get("primary_cp_url", "")
    return out


def monta_failover(
    app: Any,
    *,
    push_log: Optional[Callable[..., Any]] = None,
    primary_url: Optional[str] = None,
    start_watchdog: bool = True,
) -> Optional[PocketHubGuard]:
    """Inizializza il watchdog standby (se configurato) e registra le route /failover/*."""
    global _guard

    target_primary = (
        primary_url
        if primary_url is not None
        else os.getenv("CP_STANDBY_PRIMARY_URL", "").strip()
    ).rstrip("/")

    if target_primary:
        def _on_change(old_st: PocketHubState, new_st: PocketHubState) -> None:
            msg = f"Failover Control Plane: {old_st.value} -> {new_st.value} (primario: {target_primary})"
            logger.warning("[CP-FAILOVER] %s", msg)
            if push_log:
                try:
                    push_log(
                        "system",
                        msg,
                        source="cp-failover",
                        status="warn" if new_st == PocketHubState.ACTIVE_FAILOVER else "info",
                    )
                except Exception:
                    pass

        _guard = PocketHubGuard(
            primary_cp_url=target_primary,
            enabled=True,
            check_interval_s=_env_float("CP_FAILOVER_CHECK_INTERVAL_S", 10.0),
            failover_threshold_misses=_env_int("CP_FAILOVER_THRESHOLD_MISSES", 3),
            recovery_threshold_hits=_env_int("CP_FAILOVER_RECOVERY_HITS", 2),
            on_state_change=_on_change,
        )
        if start_watchdog:
            _guard.start_watchdog()
            logger.info("[CP-FAILOVER] Modalità standby attiva: monitoraggio primario %s", target_primary)
    else:
        _guard = None

    if "cp_failover_status" not in app.view_functions:
        @app.route("/failover/status", methods=["GET"])
        def cp_failover_status():
            return jsonify(failover_status_payload())

    if "cp_failover_force" not in app.view_functions:
        @app.route("/failover/force", methods=["POST"])
        def cp_failover_force():
            if _guard is None:
                return jsonify({"ok": False, "error": "failover_standby_not_configured"}), 400
            data = request.get_json(silent=True) or {}
            active = bool(data.get("active", True))
            _guard.set_forced_active(active)
            return jsonify({"ok": True, **failover_status_payload()})

    return _guard
