#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""NeuroPulse Closed-Loop Bio-Sensing & Modular Neuro-Stimulation HTTP/OSC Service."""
from __future__ import annotations

import argparse
import json
import signal
import socket
import sys
import threading
import time
from functools import partial
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from integrations.neuropulse.engine import NeuroPulseEngine

UI_INDEX_PATH = REPO_ROOT / "integrations" / "neuropulse" / "ui" / "index.html"
MAX_JSON_BODY_BYTES = 1024 * 1024


class LanDiscoveryBeacon:
    """Broadcasts a UDP discovery beacon on the local network so watches and companion phones auto-connect."""

    def __init__(self, http_port: int = 8096, beacon_port: int = 8097) -> None:
        self.http_port = http_port
        self.beacon_port = beacon_port
        self._running = False
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._running = True
        self._thread = threading.Thread(target=self._broadcast_loop, daemon=True, name="LanDiscoveryBeacon")
        self._thread.start()

    def stop(self) -> None:
        self._running = False

    def _broadcast_loop(self) -> None:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        while self._running:
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                s.connect(("8.8.8.8", 80))
                local_ip = s.getsockname()[0]
                s.close()
            except Exception:
                local_ip = "127.0.0.1"

            payload = json.dumps({
                "service": "neuropulse",
                "version": "1.0",
                "http_port": self.http_port,
                "url": f"http://{local_ip}:{self.http_port}",
                "tailscale_url": "http://100.81.234.102:8096"
            }).encode("utf-8")

            for dest in ("255.255.255.255", "<broadcast>"):
                try:
                    sock.sendto(payload, (dest, self.beacon_port))
                except Exception:
                    pass
            time.sleep(1.5)
        try:
            sock.close()
        except Exception:
            pass


class NeuroPulseRequestHandler(BaseHTTPRequestHandler):
    """HTTP API and Sovereign Cockpit UI handler backed by NeuroPulseEngine."""

    def __init__(self, *args: Any, engine: NeuroPulseEngine, **kwargs: Any) -> None:
        self.engine = engine
        super().__init__(*args, **kwargs)

    def log_message(self, fmt: str, *args: Any) -> None:  # pragma: no cover
        sys.stderr.write(f"[HTTP] {self.address_string()} - {fmt % args}\n")
        sys.stderr.flush()

    def _send_json(self, payload: Any, status: int = HTTPStatus.OK) -> None:
        raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def _send_html(self, html_bytes: bytes, status: int = HTTPStatus.OK) -> None:
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(html_bytes)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(html_bytes)

    def _read_json_body(self) -> dict[str, Any]:
        raw_len = self.headers.get("Content-Length", "0")
        try:
            length = int(raw_len)
        except ValueError as exc:
            raise ValueError("Invalid Content-Length header") from exc
        if length < 0 or length > MAX_JSON_BODY_BYTES:
            raise ValueError("Request body exceeds maximum allowed size")
        if length == 0:
            return {}
        data = self.rfile.read(length)
        try:
            parsed = json.loads(data.decode("utf-8"))
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON payload: {exc}") from exc
        if not isinstance(parsed, dict):
            raise ValueError("Expected JSON object payload")
        return parsed

    def do_HEAD(self) -> None:  # noqa: N802
        self.do_GET()

    def do_GET(self) -> None:  # noqa: N802
        path = self.path.split("?", 1)[0]
        if path in ("/", "/index.html"):
            if not UI_INDEX_PATH.exists():
                self._send_json({"error": "UI index.html missing"}, status=HTTPStatus.NOT_FOUND)
                return
            self._send_html(UI_INDEX_PATH.read_bytes())
            return

        if path == "/health":
            snap = self.engine.snapshot()
            self._send_json(
                {
                    "ok": True,
                    "service": "neuropulse",
                    "tick_count": snap["tick_count"],
                    "estop_active": snap["stimulator"]["estop_active"],
                    "input_source": snap["input_source"],
                    "control_mode": snap["control_mode"],
                }
            )
            return

        if path == "/api/status":
            self._send_json(self.engine.snapshot())
            return

        apk_routes = {
            "/download/wear.apk": ("neuropulse-wear-debug.apk", "Wear APK not found"),
            "/download/neuropulse-wear-debug.apk": ("neuropulse-wear-debug.apk", "Wear APK not found"),
            "/download/mobile.apk": ("neuropulse-mobile-debug.apk", "Mobile APK not found"),
            "/download/neuropulse-mobile-debug.apk": ("neuropulse-mobile-debug.apk", "Mobile APK not found"),
            "/download/watchface.apk": ("neuropulse-watchface-debug.apk", "WatchFace APK not found"),
            "/download/neuropulse-watchface-debug.apk": ("neuropulse-watchface-debug.apk", "WatchFace APK not found"),
        }
        if path in apk_routes:
            filename, missing_msg = apk_routes[path]
            self._serve_apk(filename, missing_msg)
            return

        self._send_json({"error": f"Unknown route: {path}"}, status=HTTPStatus.NOT_FOUND)

    def _serve_apk(self, filename: str, missing_msg: str) -> None:
        apk_path = Path(f"/Users/opo/00neuropulse/releases/{filename}")
        if not apk_path.exists():
            apk_path = Path(__file__).resolve().parent.parent / "releases" / filename
        if apk_path.exists():
            data = apk_path.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "application/vnd.android.package-archive")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(data)
            return
        self._send_json({"error": missing_msg}, status=HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:  # noqa: N802
        path = self.path.split("?", 1)[0]
        try:
            body = self._read_json_body()
            if path == "/api/mode":
                snap = self.engine.set_mode(
                    control_mode=body.get("control_mode"),
                    input_source=body.get("input_source"),
                    preset=body.get("preset"),
                    simulator_state=body.get("simulator_state"),
                )
                self._send_json(snap)
                return

            if path == "/api/stim/config":
                snap = self.engine.configure_stim(body)
                self._send_json(snap)
                return

            if path == "/api/stim/estop":
                active = bool(body.get("active", True))
                reason = str(body.get("reason", "api_estop"))
                snap = self.engine.set_estop(active=active, reason=reason)
                self._send_json(snap)
                return

            if path == "/api/webhook/biometrics":
                snap = self.engine.ingest_biometrics(body)
                self._send_json(snap)
                return

            self._send_json({"error": f"Unknown route: {path}"}, status=HTTPStatus.NOT_FOUND)
        except ValueError as exc:
            self._send_json({"error": str(exc)}, status=HTTPStatus.BAD_REQUEST)


def create_http_server(
    engine: NeuroPulseEngine,
    host: str = "127.0.0.1",
    port: int = 8096,
) -> ThreadingHTTPServer:
    """Create a ThreadingHTTPServer bound to `(host, port)` for the given NeuroPulseEngine."""
    handler = partial(NeuroPulseRequestHandler, engine=engine)
    ThreadingHTTPServer.allow_reuse_address = True
    return ThreadingHTTPServer((host, port), handler)


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="NeuroPulse closed-loop Muse 2 EEG + Smartwatch + Modular MNS Stimulation service."
    )
    parser.add_argument("--host", default="127.0.0.1", help="HTTP bind host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8096, help="HTTP bind port (default: 8096)")
    parser.add_argument("--osc-listen-port", type=int, default=5000, help="Muse OSC UDP listen port (default: 5000)")
    parser.add_argument("--td-osc-host", default="127.0.0.1", help="TouchDesigner OSC target host (default: 127.0.0.1)")
    parser.add_argument("--td-osc-port", type=int, default=9000, help="TouchDesigner OSC target port (default: 9000)")
    parser.add_argument("--no-osc", action="store_true", help="Disable UDP OSC listener and emitter")
    parser.add_argument("--once", action="store_true", help="Run one closed-loop step, print health JSON, and exit")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_arg_parser().parse_args(argv)
    engine = NeuroPulseEngine(
        osc_listen_port=args.osc_listen_port,
        td_osc_host=args.td_osc_host,
        td_osc_port=args.td_osc_port,
        td_osc_enabled=not args.no_osc,
        start_osc_server=False,
    )

    if args.once:
        snap = engine.step(dt=0.05, emit_osc=not args.no_osc)
        summary = {
            "ok": True,
            "tick_count": snap["tick_count"],
            "input_source": snap["input_source"],
            "control_mode": snap["control_mode"],
            "active_preset": snap["active_preset"],
            "mu_alpha_entrainment": snap["eeg_features"]["mu_alpha_entrainment"],
            "motor_urge_index": snap["eeg_features"]["motor_urge_index"],
            "stim_current_ma": snap["stimulator"]["current_ma"],
            "np01_frame_hex": snap["np01_frame_hex"],
        }
        print(json.dumps(summary, indent=2))
        engine.stop()
        return 0

    engine.set_mode(input_source="muse_osc")
    engine.configure_stim({"enabled": False})
    engine.start(start_osc=not args.no_osc)
    server = create_http_server(engine, host=args.host, port=args.port)

    beacon = LanDiscoveryBeacon(http_port=args.port)
    beacon.start()

    def _shutdown(signum: int, _frame: Any) -> None:  # pragma: no cover
        raise KeyboardInterrupt()

    signal.signal(signal.SIGTERM, _shutdown)
    print(f"NeuroPulse service listening on http://{args.host}:{args.port} (OSC RX :{args.osc_listen_port} -> TD :{args.td_osc_port})", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        beacon.stop()
        server.server_close()
        engine.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
