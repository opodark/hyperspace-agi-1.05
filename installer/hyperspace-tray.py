#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""HyperSpace Node v1.06 — Standalone Menu Bar / System Tray Monitor (macOS & Linux)."""
from __future__ import annotations

import os
import sys
import threading
import time
import webbrowser
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from onboarding.tray_monitor import (  # noqa: E402
    collect_live_telemetry,
    create_tray_image,
    format_tray_tooltip,
)

ONBOARDING_PORT = int(os.getenv("HYPERSPACE_ONBOARDING_PORT", "8088"))


def main() -> int:
    try:
        import pystray  # type: ignore[import-not-found]
        from PIL import Image  # noqa: F401
    except Exception:
        print("Installa `pystray` e `pillow` per l'icona nella barra di sistema (macOS/Linux):")
        print("  .venv/bin/pip install pystray pillow")
        tel = collect_live_telemetry(BASE_DIR)
        print("Telemetria corrente:", tel)
        return 1

    latest = {"data": collect_live_telemetry(BASE_DIR)}
    stop_evt = threading.Event()
    icon = None

    def _open_onboarding(_icon=None, _item=None):
        webbrowser.open(f"http://127.0.0.1:{ONBOARDING_PORT}")

    def _res_label(_item=None) -> str:
        r = latest["data"].get("resources") or {}
        return f"CPU {r.get('cpu_percent', 0)}% · RAM {r.get('ram_used_gb', 0)}/{r.get('ram_total_gb', 0)} GB · Disco {r.get('disk_free_gb', 0)} GB"

    def _ports_items():
        svcs = (latest["data"].get("ports") or {}).get("active_ai_services") or []
        if not svcs:
            return [pystray.MenuItem("Nessuna porta AI attiva", None, enabled=False)]
        return [pystray.MenuItem(f":{s['port']} · {s['service']}", None, enabled=False) for s in svcs[:12]]

    def _mesh_items():
        nodes = (latest["data"].get("mesh") or {}).get("nodes") or []
        if not nodes:
            return [pystray.MenuItem("Nessun nodo mesh rilevato", None, enabled=False)]
        return [
            pystray.MenuItem(
                f"{'●' if n.get('status') == 'online' else '○'} {n['name']} · {n['address']}",
                None,
                enabled=False,
            )
            for n in nodes[:12]
        ]

    def _quit(_icon=None, _item=None):
        stop_evt.set()
        if icon is not None:
            icon.stop()

    menu = pystray.Menu(
        pystray.MenuItem(f"Apri Onboarding (:{ONBOARDING_PORT})", _open_onboarding, default=True),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem(_res_label, None, enabled=False),
        pystray.MenuItem("Porte AI attive", pystray.Menu(_ports_items)),
        pystray.MenuItem("Nodi Mesh", pystray.Menu(_mesh_items)),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Esci Tray Monitor", _quit),
    )

    icon = pystray.Icon("HyperSpaceNodeTray", create_tray_image(), "HyperSpace v1.06", menu)

    def _loop():
        while not stop_evt.wait(8.0):
            try:
                latest["data"] = collect_live_telemetry(BASE_DIR)
                icon.title = format_tray_tooltip(latest["data"])
                icon.update_menu()
            except Exception:
                pass

    threading.Thread(target=_loop, daemon=True).start()
    icon.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
