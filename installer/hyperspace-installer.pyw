#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""HyperSpace Node v1.06 — Native Dockerless Windows Launcher & Cockpit.

Zero Docker Desktop. Zero Git. Zero Python esterno richiesto una volta compilato in .exe.
Avvia in-process (stdlib puro, zero dipendenze uvicorn/fastapi):
  1. Web server locale su `http://127.0.0.1:8088` che serve `onboarding/wizard.html`
     e tutte le API del Setup Copilot (`probe`, `diagnostics`, `chat`, `ticket`).
  2. Dynamic /v1 Node Router v2 (`scripts/node_v1_router.py`) su `0.0.0.0:8889`
     che aggancia automaticamente Strata, Unsloth, llama-server, Ollama, LM Studio.
"""
from __future__ import annotations

import http.server
import json
import os
import socketserver
import sys
import threading
import time
import urllib.parse
import webbrowser
from pathlib import Path
from typing import Any, Dict

import customtkinter as ctk

try:
    import pystray as _pystray  # type: ignore[import-not-found]
    from PIL import Image as _pil_image  # type: ignore[import-not-found]
except Exception:
    _pystray = None
    _pil_image = None

# ---------------------------------------------------------------------------
# Resource resolution (works both from source and inside PyInstaller --onefile)
# ---------------------------------------------------------------------------
def _base_dir() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)  # type: ignore[attr-defined]
    return Path(__file__).resolve().parent.parent


BASE_DIR = _base_dir()
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from onboarding.catalog import (  # noqa: E402
    apply_tools_and_skills,
    check_for_updates,
    configure_core_stack,
    export_node_profile,
    get_catalog_state,
    import_node_profile,
    install_app,
    list_ollama_models,
    manage_autostart_and_firewall,
    run_e2e_self_test,
    save_node_settings,
    stream_ollama_pull,
)
from onboarding.node_copilot import (  # noqa: E402
    ask_copilot,
    collect_diagnostics,
    create_support_ticket,
    discover_mesh,
    probe_hardware,
    probe_preflight,
    probe_runtimes,
    recommend_profile,
)
from onboarding.tray_monitor import (  # noqa: E402
    collect_live_telemetry,
    create_tray_image,
    format_tray_tooltip,
)
from scripts.node_v1_router import RouterState, _make_handler as _make_router_handler  # noqa: E402

ONBOARDING_PORT = int(os.getenv("HYPERSPACE_ONBOARDING_PORT", "8088"))
ROUTER_PORT = int(os.getenv("HYPERSPACE_ROUTER_PORT", "8889"))
WIZARD_HTML = BASE_DIR / "onboarding" / "wizard.html"
DATA_ROOT = Path(os.path.expanduser("~")) / ".hyperspace"

# Exact www.zerozerocomputer.it palette
BG = "#07080A"
PANEL = "#0E1013"
LINE = "#23262B"
INK = "#E8EAE3"
MUTE = "#9EA39A"
ACC = "#C6F432"


class _ThreadedServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def _make_onboarding_handler():
    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, format: str, *args) -> None:
            return

        def _send_json(self, code: int, obj: Any, extra_headers: Dict[str, str] | None = None) -> None:
            body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            for k, v in (extra_headers or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def _read_json(self) -> Dict[str, Any]:
            length = int(self.headers.get("Content-Length") or "0")
            if length <= 0:
                return {}
            return json.loads(self.rfile.read(length).decode("utf-8", errors="replace"))

        def do_GET(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            qs = urllib.parse.parse_qs(parsed.query)

            if path in ("/", "/index.html"):
                if WIZARD_HTML.exists():
                    raw = WIZARD_HTML.read_bytes()
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(raw)))
                    self.end_headers()
                    self.wfile.write(raw)
                else:
                    self._send_json(404, {"error": "wizard.html non trovato"})
                return

            if path == "/api/health":
                self._send_json(200, {"status": "ok", "version": "1.06", "mode": "native-dockerless"})
                return

            if path == "/api/copilot/probe":
                hw = probe_hardware()
                rt = probe_runtimes()
                self._send_json(200, {
                    "hardware": hw,
                    "preflight": probe_preflight(hw),
                    "runtimes": rt,
                    "advisor": recommend_profile(hw),
                    "mesh_endpoints": discover_mesh(),
                    "catalog": get_catalog_state(BASE_DIR, rt),
                })
                return

            if path == "/api/copilot/catalog":
                self._send_json(200, get_catalog_state(BASE_DIR))
                return

            if path == "/api/copilot/profile/export":
                bundle = export_node_profile(BASE_DIR)
                hdr = {}
                if qs.get("download", ["0"])[0] == "1":
                    hdr["Content-Disposition"] = 'attachment; filename="hyperspace-node-profile.json"'
                self._send_json(200, bundle, hdr)
                return

            if path == "/api/copilot/updates":
                self._send_json(200, check_for_updates(BASE_DIR))
                return

            if path == "/api/copilot/telemetry":
                self._send_json(200, collect_live_telemetry(BASE_DIR))
                return

            if path == "/api/ollama/tags":
                url = qs.get("url", ["http://127.0.0.1:11434"])[0]
                self._send_json(200, list_ollama_models(url))
                return

            if path == "/api/copilot/diagnostics":
                bundle = collect_diagnostics(DATA_ROOT)
                hdr = {}
                if qs.get("download", ["0"])[0] == "1":
                    hdr["Content-Disposition"] = 'attachment; filename="hyperspace-diagnostics-redacted.json"'
                self._send_json(200, bundle, hdr)
                return

            if path == "/api/copilot/tickets":
                tdir = DATA_ROOT / "data" / "tickets"
                out = []
                if tdir.is_dir():
                    for p in sorted(tdir.glob("HS-*.json"), reverse=True)[:25]:
                        try:
                            d = json.loads(p.read_text(encoding="utf-8"))
                            out.append({
                                "ticket_id": d.get("ticket_id"),
                                "created_at": d.get("created_at"),
                                "status": d.get("status"),
                                "category": d.get("category"),
                                "summary": d.get("summary"),
                            })
                        except Exception:
                            continue
                self._send_json(200, {"tickets": out})
                return

            if path == "/api/mesh-status":
                self._send_json(200, {"nodes": discover_mesh(), "ttl_seconds": 30})
                return

            self._send_json(404, {"error": f"Unknown route: {path}"})

        def do_POST(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            try:
                body = self._read_json()
            except Exception as exc:
                self._send_json(400, {"error": f"Invalid JSON: {exc}"})
                return

            if path == "/api/copilot/chat":
                diag = collect_diagnostics(DATA_ROOT)
                res = ask_copilot(
                    str(body.get("question") or ""),
                    diag,
                    llm_url=body.get("llm_url"),
                    model=body.get("model"),
                )
                self._send_json(200, res)
                return

            if path == "/api/copilot/ticket":
                diag = collect_diagnostics(DATA_ROOT)
                res = create_support_ticket(
                    str(body.get("summary") or "Richiesta assistenza"),
                    str(body.get("details") or ""),
                    diag,
                    DATA_ROOT,
                    category=str(body.get("category") or "setup"),
                    reply_email=str(body.get("reply_email") or ""),
                    include_diagnostics=bool(body.get("include_diagnostics", True)),
                )
                self._send_json(200, res)
                return

            if path == "/api/copilot/core/configure":
                res = configure_core_stack(
                    BASE_DIR,
                    targets=body.get("targets"),
                    direct_router=bool(body.get("direct_router", False)),
                )
                self._send_json(200, res)
                return

            if path == "/api/copilot/apps/install":
                res = install_app(str(body.get("app_id") or ""), BASE_DIR)
                self._send_json(200, res)
                return

            if path == "/api/copilot/tools/apply":
                selected = body.get("selected") or []
                if not isinstance(selected, list):
                    selected = []
                res = apply_tools_and_skills([str(x) for x in selected], BASE_DIR)
                self._send_json(200, res)
                return

            if path == "/api/copilot/node-settings":
                self._send_json(200, save_node_settings(body, BASE_DIR))
                return

            if path == "/api/copilot/profile/import":
                self._send_json(200, import_node_profile(body, BASE_DIR))
                return

            if path == "/api/copilot/selftest":
                self._send_json(200, run_e2e_self_test(BASE_DIR))
                return

            if path == "/api/copilot/autostart":
                self._send_json(200, manage_autostart_and_firewall(str(body.get("action") or "status"), BASE_DIR))
                return

            if path == "/api/ollama/pull":
                model = str(body.get("model") or "")
                url = str(body.get("url") or "http://127.0.0.1:11434")
                self.send_response(200)
                self.send_header("Content-Type", "application/x-ndjson")
                self.end_headers()
                for chunk in stream_ollama_pull(model, url):
                    self.wfile.write(chunk)
                    self.wfile.flush()
                return

            self._send_json(404, {"error": f"Unknown route: {path}"})

    return Handler


class HyperSpaceNodeApp(ctk.CTk):
    def __init__(self, *, start_in_tray: bool = False) -> None:
        super().__init__()
        ctk.set_appearance_mode("dark")
        self.title("HyperSpace Node v1.06 — Portable System Tray")
        self.geometry("700x535")
        self.minsize(640, 490)
        self.configure(fg_color=BG)

        self._start_in_tray = start_in_tray
        self._active_onboarding_port = ONBOARDING_PORT
        self._onboarding_srv: _ThreadedServer | None = None
        self._router_srv: _ThreadedServer | None = None
        self._tray_icon: Any = None
        self._stop_event = threading.Event()
        self._latest_telemetry: Dict[str, Any] = {}
        self._router_state = RouterState(
            listen_port=ROUTER_PORT,
            scan_interval_s=5.0,
            upstream_key=os.getenv("NODE_ROUTER_UPSTREAM_KEY", ""),
        )

        self._build_ui()
        self.protocol("WM_DELETE_WINDOW", self._on_window_close_btn)
        self._start_tray_icon()
        if self._start_in_tray and self._tray_icon is not None:
            self.withdraw()
        threading.Thread(target=self._boot_services, daemon=True).start()

    def _build_ui(self) -> None:
        hdr = ctk.CTkFrame(self, fg_color=PANEL, corner_radius=12, border_width=1, border_color=LINE)
        hdr.pack(fill="x", padx=18, pady=(16, 10))
        ctk.CTkLabel(
            hdr, text="⬡  HyperSpace Node v1.06", font=("Segoe UI", 19, "bold"), text_color=ACC
        ).pack(anchor="w", padx=16, pady=(12, 2))
        ctk.CTkLabel(
            hdr, text="Portatile (Zero Installazione) · System Tray · Risorse, Porte & Nodi Mesh",
            font=("Segoe UI", 12), text_color=MUTE,
        ).pack(anchor="w", padx=16, pady=(0, 12))

        card = ctk.CTkFrame(self, fg_color=PANEL, corner_radius=12, border_width=1, border_color=LINE)
        card.pack(fill="both", expand=True, padx=18, pady=(0, 10))

        self.lbl_hw = ctk.CTkLabel(card, text="Scansione hardware...", font=("Consolas", 12), text_color=INK, justify="left")
        self.lbl_hw.pack(anchor="w", padx=16, pady=(12, 4))

        self.lbl_res = ctk.CTkLabel(card, text="Risorse : rilevamento CPU / RAM / GPU / Disco...", font=("Consolas", 11), text_color=ACC, justify="left", anchor="w", wraplength=640)
        self.lbl_res.pack(anchor="w", fill="x", padx=16, pady=(4, 6))

        self.lbl_tray = ctk.CTkLabel(card, text="• System Tray    : inizializzazione icona...", font=("Consolas", 11), text_color=MUTE, justify="left", anchor="w", wraplength=640)
        self.lbl_tray.pack(anchor="w", fill="x", padx=16, pady=2)

        self.lbl_onb = ctk.CTkLabel(card, text=f"• Onboarding Web : http://127.0.0.1:{ONBOARDING_PORT}", font=("Consolas", 11), text_color=MUTE, justify="left", anchor="w", wraplength=640)
        self.lbl_onb.pack(anchor="w", fill="x", padx=16, pady=2)

        self.lbl_rtr = ctk.CTkLabel(card, text=f"• Router /v1     : http://0.0.0.0:{ROUTER_PORT}", font=("Consolas", 11), text_color=MUTE, justify="left", anchor="w", wraplength=640)
        self.lbl_rtr.pack(anchor="w", fill="x", padx=16, pady=2)

        self.lbl_eng = ctk.CTkLabel(card, text="• Porte & Motori : scansione...", font=("Consolas", 11), text_color=MUTE, justify="left", wraplength=640)
        self.lbl_eng.pack(anchor="w", padx=16, pady=(6, 4))

        self.lbl_mesh = ctk.CTkLabel(card, text="• Nodi Mesh      : scansione...", font=("Consolas", 11), text_color=MUTE, justify="left", wraplength=640)
        self.lbl_mesh.pack(anchor="w", padx=16, pady=(2, 12))

        btns = ctk.CTkFrame(self, fg_color="transparent")
        btns.pack(fill="x", padx=18, pady=(0, 16))
        ctk.CTkButton(
            btns, text="Apri Onboarding Web ↗", fg_color=ACC, text_color="#07080A",
            hover_color="#d4ff47", font=("Segoe UI", 12, "bold"), height=36,
            command=lambda: webbrowser.open(f"http://127.0.0.1:{self._active_onboarding_port}"),
        ).pack(side="left", expand=True, fill="x", padx=(0, 6))
        ctk.CTkButton(
            btns, text="↻ Aggiorna", fg_color=PANEL, border_width=1, border_color=LINE,
            text_color=INK, height=36, width=96, command=self._refresh_telemetry,
        ).pack(side="left", padx=(0, 6))
        ctk.CTkButton(
            btns, text="⬡ Riduci in System Tray", fg_color=PANEL, border_width=1, border_color=LINE,
            text_color=INK, height=36, command=self._hide_to_tray,
        ).pack(side="left", padx=(0, 6))
        ctk.CTkButton(
            btns, text="Esci", fg_color=PANEL, border_width=1, border_color=LINE,
            text_color=MUTE, width=72, height=36, command=self._quit_completely,
        ).pack(side="right")

    def _start_tray_icon(self) -> None:
        if _pystray is None:
            self.lbl_tray.configure(text="⚠ System Tray    : modulo pystray non presente", text_color="#f59e0b")
            return
        pystray = _pystray

        try:
            img = create_tray_image(ACC)

            def _open_web(_icon=None, _item=None):
                webbrowser.open(f"http://127.0.0.1:{self._active_onboarding_port}")

            def _show_win(_icon=None, _item=None):
                self.after(0, self._restore_from_tray)

            def _refresh(_icon=None, _item=None):
                self._refresh_telemetry()

            def _exit(_icon=None, _item=None):
                self.after(0, self._quit_completely)

            def _res_label(_item=None) -> str:
                r = (self._latest_telemetry.get("resources") or {})
                return f"Risorse: CPU {r.get('cpu_percent', 0)}% · RAM {r.get('ram_used_gb', 0)}/{r.get('ram_total_gb', 0)} GB · Disco {r.get('disk_free_gb', 0)} GB"

            def _ports_items():
                svcs = (self._latest_telemetry.get("ports") or {}).get("active_ai_services") or []
                if not svcs:
                    return [pystray.MenuItem("Nessuna porta AI attiva", None, enabled=False)]
                return [pystray.MenuItem(f":{s['port']} · {s['service']}", None, enabled=False) for s in svcs[:12]]

            def _mesh_items():
                nodes = (self._latest_telemetry.get("mesh") or {}).get("nodes") or []
                if not nodes:
                    return [pystray.MenuItem("Nessun nodo mesh rilevato", None, enabled=False)]
                out = []
                for n in nodes[:12]:
                    lat = f" ({n['latency_ms']} ms)" if n.get("latency_ms") is not None else ""
                    dot = "●" if n.get("status") == "online" else "○"
                    out.append(pystray.MenuItem(f"{dot} {n['name']} · {n['address']}{lat}", None, enabled=False))
                return out

            menu = pystray.Menu(
                pystray.MenuItem("Mostra Monitor", _show_win, default=True),
                pystray.MenuItem(lambda _item=None: f"Apri Onboarding (:{self._active_onboarding_port})", _open_web),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem(_res_label, None, enabled=False),
                pystray.MenuItem("Porte AI attive", pystray.Menu(_ports_items)),
                pystray.MenuItem("Nodi Mesh", pystray.Menu(_mesh_items)),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("↻ Aggiorna ora", _refresh),
                pystray.MenuItem("Esci completamente", _exit),
            )
            self._tray_icon = pystray.Icon("HyperSpaceNode", img, "HyperSpace v1.06", menu)
            if hasattr(self._tray_icon, "run_detached"):
                self._tray_icon.run_detached()
            else:
                threading.Thread(target=self._tray_icon.run, daemon=True).start()
            self.lbl_tray.configure(text="✓ System Tray    : icona attiva nell'area di notifica (chiudi finestra per ridurre)", text_color=ACC)
        except Exception as exc:
            self._tray_icon = None
            self.lbl_tray.configure(text=f"⚠ System Tray    : non avviata ({exc})", text_color="#f59e0b")

    def _hide_to_tray(self) -> None:
        if self._tray_icon is not None:
            self.withdraw()
        else:
            self.iconify()

    def _restore_from_tray(self) -> None:
        self.deiconify()
        self.lift()
        self.focus_force()

    def _on_window_close_btn(self) -> None:
        if self._tray_icon is not None:
            self._hide_to_tray()
        else:
            self._quit_completely()

    def _boot_services(self) -> None:
        hw = probe_hardware()
        adv = recommend_profile(hw)
        hw_txt = (
            f"OS/GPU : {hw.get('os')} ({hw.get('arch')}) · {hw.get('gpu_name')} ({hw.get('gpu_backend')})\n"
            f"Tier   : {adv.get('tier')} · Tailscale: {hw.get('tailscale_ip') or 'non attivo'}"
        )
        self.after(0, lambda: self.lbl_hw.configure(text=hw_txt))

        # 1. Start Onboarding + Copilot HTTP server (with auto-fallback if Windows Hyper-V reserves :8088)
        started_onb = False
        last_err: Exception | None = None
        for cand_port in (ONBOARDING_PORT, 18088, 18089, 28088, 0):
            try:
                srv = _ThreadedServer(("127.0.0.1", cand_port), _make_onboarding_handler())
                bound_port = int(srv.server_address[1])
                self._onboarding_srv = srv
                self._active_onboarding_port = bound_port
                threading.Thread(target=srv.serve_forever, daemon=True).start()
                suffix = f" (fallback da :{ONBOARDING_PORT} riservata)" if bound_port != ONBOARDING_PORT else ""
                self.after(0, lambda p=bound_port, s=suffix: self.lbl_onb.configure(
                    text=f"✓ Onboarding Web : http://127.0.0.1:{p}{s}", text_color=ACC
                ))
                started_onb = True
                break
            except Exception as exc:
                last_err = exc
        if not started_onb:
            self.after(0, lambda e=last_err: self.lbl_onb.configure(text=f"✗ Onboarding : {e}", text_color="#ff5c5c"))

        # 2. Start Dynamic /v1 Router v2 (0.0.0.0:8889)
        try:
            self._router_srv = _ThreadedServer(("0.0.0.0", ROUTER_PORT), _make_router_handler(self._router_state))
            threading.Thread(target=self._router_srv.serve_forever, daemon=True).start()
            self.after(0, lambda: self.lbl_rtr.configure(
                text=f"✓ Router /v1     : http://0.0.0.0:{ROUTER_PORT}", text_color=ACC
            ))
        except Exception as exc:
            self.after(0, lambda e=exc: self.lbl_rtr.configure(text=f"⚠ Router :{ROUTER_PORT} occupata ({e})", text_color="#f59e0b"))

        # 3. Initial telemetry + background loop (8s refresh for taskbar monitor)
        self._refresh_telemetry()
        if not self._start_in_tray and started_onb:
            time.sleep(0.5)
            webbrowser.open(f"http://127.0.0.1:{self._active_onboarding_port}")

        while not self._stop_event.wait(8.0):
            try:
                self._refresh_telemetry()
            except Exception:
                break

    def _refresh_telemetry(self) -> None:
        def _run():
            self._router_state.refresh_once()
            tel = collect_live_telemetry(BASE_DIR)
            self._latest_telemetry = tel
            r = tel.get("resources") or {}
            p = tel.get("ports") or {}
            m = tel.get("mesh") or {}

            gpu_extra = ""
            if r.get("gpu_util_percent") is not None:
                gpu_extra = f" · GPU {int(r['gpu_util_percent'])}% ({r.get('vram_used_mb', 0)}/{r.get('vram_total_mb', 0)} MB)"
            res_txt = (
                f"Risorse ({tel.get('timestamp')}) : CPU {r.get('cpu_percent', 0)}% · "
                f"RAM {r.get('ram_used_gb', 0)}/{r.get('ram_total_gb', 0)} GB ({r.get('ram_percent', 0)}%) · "
                f"Disco {r.get('disk_free_gb', 0)} GB{gpu_extra}"
            )

            svcs = p.get("active_ai_services") or []
            if svcs:
                ports_txt = "• Porte AI attive : " + ", ".join(f":{s['port']} ({s['service']})" for s in svcs[:8])
                ports_col = ACC
            else:
                ports_txt = f"• Porte AI attive : nessuna ({p.get('listening_count', 0)} porte TCP in ascolto)"
                ports_col = MUTE

            nodes = m.get("nodes") or []
            if nodes:
                mesh_summary = " | ".join(
                    f"{'●' if n.get('status') == 'online' else '○'} {n['name']} ({n['address']})"
                    for n in nodes[:4]
                )
                mesh_txt = f"• Nodi Mesh ({m.get('online', 0)}/{m.get('total', 0)}) : {mesh_summary}"
                mesh_col = ACC if m.get("online", 0) > 0 else MUTE
            else:
                mesh_txt = "• Nodi Mesh      : solo questo nodo (avvia Registry :8086 o Tailscale)"
                mesh_col = MUTE

            if self._tray_icon is not None:
                try:
                    self._tray_icon.title = format_tray_tooltip(tel)
                    self._tray_icon.update_menu()
                except Exception:
                    pass

            self.after(0, lambda: (
                self.lbl_res.configure(text=res_txt),
                self.lbl_eng.configure(text=ports_txt, text_color=ports_col),
                self.lbl_mesh.configure(text=mesh_txt, text_color=mesh_col),
            ))
        threading.Thread(target=_run, daemon=True).start()

    def _quit_completely(self) -> None:
        self._stop_event.set()
        if self._tray_icon is not None:
            try:
                self._tray_icon.stop()
            except Exception:
                pass
        for srv in (self._onboarding_srv, self._router_srv):
            if srv is not None:
                try:
                    srv.shutdown()
                except Exception:
                    pass
        self.destroy()


def main() -> int:
    start_in_tray = ("--tray" in sys.argv) or ("--minimized" in sys.argv)
    app = HyperSpaceNodeApp(start_in_tray=start_in_tray)
    app.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
