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

from onboarding.node_copilot import (  # noqa: E402
    ask_copilot,
    collect_diagnostics,
    create_support_ticket,
    discover_mesh,
    probe_hardware,
    probe_runtimes,
    recommend_profile,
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
                self._send_json(200, {
                    "hardware": hw,
                    "runtimes": probe_runtimes(),
                    "advisor": recommend_profile(hw),
                    "mesh_endpoints": discover_mesh(),
                })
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
                )
                self._send_json(200, res)
                return

            self._send_json(404, {"error": f"Unknown route: {path}"})

    return Handler


class HyperSpaceNodeApp(ctk.CTk):
    def __init__(self) -> None:
        super().__init__()
        ctk.set_appearance_mode("dark")
        self.title("HyperSpace Node v1.06 — Native (Zero Docker)")
        self.geometry("620x420")
        self.resizable(False, False)
        self.configure(fg_color=BG)

        self._onboarding_srv: _ThreadedServer | None = None
        self._router_srv: _ThreadedServer | None = None
        self._router_state = RouterState(
            listen_port=ROUTER_PORT,
            scan_interval_s=5.0,
            upstream_key=os.getenv("NODE_ROUTER_UPSTREAM_KEY", ""),
        )

        self._build_ui()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        threading.Thread(target=self._boot_services, daemon=True).start()

    def _build_ui(self) -> None:
        hdr = ctk.CTkFrame(self, fg_color=PANEL, corner_radius=12, border_width=1, border_color=LINE)
        hdr.pack(fill="x", padx=20, pady=(20, 12))
        ctk.CTkLabel(
            hdr, text="⬡  HyperSpace Node v1.06", font=("Segoe UI", 20, "bold"), text_color=ACC
        ).pack(anchor="w", padx=16, pady=(14, 2))
        ctk.CTkLabel(
            hdr, text="Zero Docker · Zero Git · Setup Copilot + Dynamic /v1 Router",
            font=("Segoe UI", 12), text_color=MUTE,
        ).pack(anchor="w", padx=16, pady=(0, 14))

        card = ctk.CTkFrame(self, fg_color=PANEL, corner_radius=12, border_width=1, border_color=LINE)
        card.pack(fill="both", expand=True, padx=20, pady=(0, 12))

        self.lbl_hw = ctk.CTkLabel(card, text="Scansione hardware in corso...", font=("Consolas", 12), text_color=INK, justify="left")
        self.lbl_hw.pack(anchor="w", padx=16, pady=(16, 8))

        self.lbl_onb = ctk.CTkLabel(card, text=f"• Onboarding + Copilot : avvio su http://127.0.0.1:{ONBOARDING_PORT}", font=("Consolas", 12), text_color=MUTE)
        self.lbl_onb.pack(anchor="w", padx=16, pady=3)

        self.lbl_rtr = ctk.CTkLabel(card, text=f"• Dynamic /v1 Router v2 : avvio su http://0.0.0.0:{ROUTER_PORT}", font=("Consolas", 12), text_color=MUTE)
        self.lbl_rtr.pack(anchor="w", padx=16, pady=3)

        self.lbl_eng = ctk.CTkLabel(card, text="• Motori rilevati : scansione...", font=("Consolas", 12), text_color=MUTE, justify="left")
        self.lbl_eng.pack(anchor="w", padx=16, pady=(8, 12))

        btns = ctk.CTkFrame(self, fg_color="transparent")
        btns.pack(fill="x", padx=20, pady=(0, 20))
        ctk.CTkButton(
            btns, text="Apri Onboarding & Copilot ↗", fg_color=ACC, text_color="#07080A",
            hover_color="#d4ff47", font=("Segoe UI", 13, "bold"), height=38,
            command=lambda: webbrowser.open(f"http://127.0.0.1:{ONBOARDING_PORT}"),
        ).pack(side="left", expand=True, fill="x", padx=(0, 8))
        ctk.CTkButton(
            btns, text="↻ Riscansiona motori", fg_color=PANEL, border_width=1, border_color=LINE,
            text_color=INK, height=38, command=self._refresh_engines,
        ).pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            btns, text="Esci", fg_color=PANEL, border_width=1, border_color=LINE,
            text_color=MUTE, width=76, height=38, command=self._on_close,
        ).pack(side="right")

    def _boot_services(self) -> None:
        hw = probe_hardware()
        adv = recommend_profile(hw)
        hw_txt = (
            f"OS/GPU : {hw.get('os')} ({hw.get('arch')}) · {hw.get('gpu_name')} ({hw.get('gpu_backend')})\n"
            f"RAM    : {hw.get('ram_total_gb')} GB · Tier: {adv.get('tier')}"
        )
        self.after(0, lambda: self.lbl_hw.configure(text=hw_txt))

        # 1. Start Onboarding + Copilot HTTP server (127.0.0.1:8088)
        try:
            self._onboarding_srv = _ThreadedServer(("127.0.0.1", ONBOARDING_PORT), _make_onboarding_handler())
            threading.Thread(target=self._onboarding_srv.serve_forever, daemon=True).start()
            self.after(0, lambda: self.lbl_onb.configure(
                text=f"✓ Onboarding + Copilot : http://127.0.0.1:{ONBOARDING_PORT}", text_color=ACC
            ))
        except Exception as exc:
            self.after(0, lambda e=exc: self.lbl_onb.configure(text=f"✗ Onboarding : {e}", text_color="#ff5c5c"))

        # 2. Start Dynamic /v1 Router v2 (0.0.0.0:8889)
        try:
            self._router_srv = _ThreadedServer(("0.0.0.0", ROUTER_PORT), _make_router_handler(self._router_state))
            threading.Thread(target=self._router_srv.serve_forever, daemon=True).start()
            self.after(0, lambda: self.lbl_rtr.configure(
                text=f"✓ Dynamic /v1 Router v2 : http://0.0.0.0:{ROUTER_PORT}", text_color=ACC
            ))
        except Exception as exc:
            self.after(0, lambda e=exc: self.lbl_rtr.configure(text=f"⚠ Router :{ROUTER_PORT} occupata ({e})", text_color="#f59e0b"))

        # 3. Initial engine scan + background loop
        self._refresh_engines()
        time.sleep(0.6)
        webbrowser.open(f"http://127.0.0.1:{ONBOARDING_PORT}")

        while True:
            time.sleep(15.0)
            try:
                self._refresh_engines()
            except Exception:
                break

    def _refresh_engines(self) -> None:
        def _run():
            found = self._router_state.refresh_once()
            if found:
                txt = "• Motori /v1 attivi : " + ", ".join(f"{e['process']}:{e['port']}" for e in found)
                col = ACC
            else:
                txt = "• Motori /v1 attivi : nessuno al momento (avvia Strata/Unsloth/Ollama/llama-server)"
                col = MUTE
            self.after(0, lambda: self.lbl_eng.configure(text=txt, text_color=col))
        threading.Thread(target=_run, daemon=True).start()

    def _on_close(self) -> None:
        for srv in (self._onboarding_srv, self._router_srv):
            if srv is not None:
                try:
                    srv.shutdown()
                except Exception:
                    pass
        self.destroy()


def main() -> int:
    app = HyperSpaceNodeApp()
    app.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
