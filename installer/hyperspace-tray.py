#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""HyperSpace Node v1.06 — Standalone Menu Bar / System Tray Monitor (macOS & Linux)."""
from __future__ import annotations

import os
import sys
import threading
import traceback
import webbrowser
from pathlib import Path
from typing import Any, Dict, List

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from onboarding.tray_monitor import (  # noqa: E402
    collect_live_telemetry,
    create_tray_image,
    format_tray_tooltip,
)

ONBOARDING_PORT = int(os.getenv("HYPERSPACE_ONBOARDING_PORT", "8088"))
CP_PORT = int(os.getenv("HYPERSPACE_CP_PORT", "8085"))


def _log(msg: str) -> None:
    try:
        with open("/tmp/hyperspace-tray.log", "a", encoding="utf-8") as fh:
            fh.write(msg.rstrip() + "\n")
    except Exception:
        pass


def main() -> int:
    try:
        import pystray  # type: ignore[import-not-found]
        from PIL import Image  # noqa: F401
    except Exception:
        _log("ERR: pystray/pillow mancanti")
        print("Installa `pystray` e `pillow` per l'icona nella barra di sistema (macOS/Linux):")
        print("  .venv/bin/pip install pystray pillow")
        return 1

    call_after = None
    if sys.platform == "darwin":
        try:
            from PyObjCTools import AppHelper  # type: ignore[import-not-found]
            call_after = AppHelper.callAfter
        except Exception:
            call_after = None

    latest: Dict[str, Any] = {"data": collect_live_telemetry(BASE_DIR)}
    stop_evt = threading.Event()
    icon = None

    def _open_url(url: str):
        try:
            webbrowser.open(url)
        except Exception as exc:
            _log(f"WARN open_url({url}): {exc}")

    def _open_missions(_icon=None, _item=None):
        _open_url(f"http://127.0.0.1:{CP_PORT}/missions.html")

    def _open_onboarding(_icon=None, _item=None):
        _open_url(f"http://127.0.0.1:{ONBOARDING_PORT}")

    def _open_dashboard(_icon=None, _item=None):
        _open_url(f"http://127.0.0.1:{CP_PORT}/dashboard")

    def _refresh_now(_icon=None, _item=None):
        threading.Thread(target=_refresh_once, daemon=True).start()

    def _quit(_icon=None, _item=None):
        _log("INFO: Esci HyperSpace Tray premuto")
        stop_evt.set()
        try:
            if icon is not None:
                icon.stop()
        finally:
            os._exit(0)

    def _build_menu(data: Dict[str, Any]):
        r = data.get("resources") or {}
        res_text = (
            f"CPU {r.get('cpu_percent', 0)}% · "
            f"RAM {r.get('ram_used_gb', 0)}/{r.get('ram_total_gb', 0)} GB · "
            f"Disco {r.get('disk_free_gb', 0)} GB"
        )

        svcs = (data.get("ports") or {}).get("active_ai_services") or []
        port_items: List[Any] = (
            [pystray.MenuItem(f":{s.get('port')} · {s.get('service')}", None, enabled=False) for s in svcs[:12]]
            if svcs
            else [pystray.MenuItem("Nessuna porta AI attiva", None, enabled=False)]
        )

        nodes = (data.get("mesh") or {}).get("nodes") or []
        mesh_items: List[Any] = (
            [
                pystray.MenuItem(
                    f"{'●' if n.get('status') == 'online' else '○'} {n.get('name', '?')} · {n.get('address', '')}",
                    None,
                    enabled=False,
                )
                for n in nodes[:12]
            ]
            if nodes
            else [pystray.MenuItem("Nessun nodo mesh rilevato", None, enabled=False)]
        )

        return pystray.Menu(
            pystray.MenuItem(f"Apri Mission Control (:{CP_PORT})", _open_missions),
            pystray.MenuItem(f"Apri Onboarding (:{ONBOARDING_PORT})", _open_onboarding),
            pystray.MenuItem(f"Apri Dashboard (:{CP_PORT})", _open_dashboard),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(res_text, None, enabled=False),
            pystray.MenuItem("Porte AI attive", pystray.Menu(*port_items)),
            pystray.MenuItem("Nodi Mesh", pystray.Menu(*mesh_items)),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Aggiorna ora", _refresh_now),
            pystray.MenuItem("Esci HyperSpace Tray", _quit),
        )

    def _apply_menu_on_main(data: Dict[str, Any]) -> None:
        try:
            if icon is None:
                return
            icon.title = format_tray_tooltip(data)
            icon.menu = _build_menu(data)
            icon.update_menu()
        except Exception:
            _log("ERR _apply_menu_on_main:\n" + traceback.format_exc())

    def _refresh_once() -> None:
        try:
            data = collect_live_telemetry(BASE_DIR)
            latest["data"] = data
            if call_after is not None:
                call_after(_apply_menu_on_main, data)
            else:
                _apply_menu_on_main(data)
        except Exception:
            _log("ERR _refresh_once:\n" + traceback.format_exc())

    _log("INFO: Avvio HyperSpace Tray v1.06")
    icon = pystray.Icon(
        "HyperSpaceNodeTray",
        create_tray_image(),
        "HyperSpace v1.06",
        _build_menu(latest["data"]),
    )

    def _loop():
        while not stop_evt.wait(10.0):
            _refresh_once()

    threading.Thread(target=_loop, daemon=True).start()
    icon.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
