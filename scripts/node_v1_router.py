#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""HyperSpace Dynamic Node /v1 Router — Zero-Config Reverse Proxy (Pure Stdlib).

Risolve per sempre il problema delle porte casuali (es. `strata-desktop` su 127.0.0.1:63136):
- Espone UNA sola porta fissa verso Tailscale/LAN (default: `0.0.0.0:8889`).
- Scansiona in background i processi locali (`strata*`, `llama-server*`, `unsloth*`,
  `lm-studio*`, `ollama*`, `vllm*`) per nome e verifica `http://127.0.0.1:<port>/v1/models`.
- Se un motore cambia porta dopo un riavvio, il router aggiorna la destinazione da solo
  senza `netsh portproxy` né nuove regole firewall.

Uso:
  python scripts/node_v1_router.py --host 0.0.0.0 --port 8889
"""
from __future__ import annotations

import argparse
import http.server
import json
import platform
import re
import shutil
import socketserver
import subprocess
import threading
import time
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

ENGINE_PATTERNS = re.compile(
    r"(strata|llama-server|llama_server|unsloth|ollama|lm-studio|lmstudio|vllm|lms)",
    re.IGNORECASE,
)


def _scan_engine_ports() -> List[Dict[str, Any]]:
    """Return local listening TCP ports owned by known AI inference processes."""
    sys_name = platform.system()
    results: List[Dict[str, Any]] = []
    seen: set[int] = set()

    if sys_name in ("Darwin", "Linux") and shutil.which("lsof"):
        try:
            proc = subprocess.run(
                ["lsof", "-nP", "-iTCP", "-sTCP:LISTEN"],
                capture_output=True, text=True, timeout=4.0, check=False,
            )
            for ln in (proc.stdout or "").splitlines()[1:]:
                cols = ln.split()
                if len(cols) < 9:
                    continue
                pname, addr = cols[0], cols[8]
                if not ENGINE_PATTERNS.search(pname):
                    continue
                m = re.search(r":(\d+)$", addr)
                if not m:
                    continue
                port = int(m.group(1))
                if port not in seen:
                    seen.add(port)
                    results.append({"process": pname, "port": port, "addr": addr})
        except Exception:
            pass
    elif sys_name == "Windows":
        ps_cmd = (
            "Get-Process | Where-Object {$_.ProcessName -match 'strata|llama|unsloth|ollama|lm.?studio|vllm'} | "
            "ForEach-Object { $p=$_.Id; $n=$_.ProcessName; "
            "Get-NetTCPConnection -State Listen -OwningProcess $p -ErrorAction SilentlyContinue | "
            "ForEach-Object { [pscustomobject]@{process=$n; port=$_.LocalPort; addr=\"$($_.LocalAddress):$($_.LocalPort)\"} } } | "
            "ConvertTo-Json -Compress"
        )
        try:
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps_cmd],
                capture_output=True, text=True, timeout=6.0, check=False,
            )
            raw = (proc.stdout or "").strip()
            if raw:
                rows = json.loads(raw)
                if isinstance(rows, dict):
                    rows = [rows]
                for r in rows if isinstance(rows, list) else []:
                    port = int(r.get("port") or 0)
                    if port and port not in seen:
                        seen.add(port)
                        results.append({
                            "process": str(r.get("process") or ""),
                            "port": port,
                            "addr": str(r.get("addr") or f"127.0.0.1:{port}"),
                        })
        except Exception:
            pass

    return results


def _probe_openai_models(port: int, timeout: float = 1.5) -> Tuple[bool, List[str]]:
    url = f"http://127.0.0.1:{port}/v1/models"
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status != 200:
                return False, []
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
            items = data.get("data") or data.get("models") or []
            ids: List[str] = []
            for item in items if isinstance(items, list) else []:
                if isinstance(item, dict):
                    mid = item.get("id") or item.get("name")
                    if mid:
                        ids.append(str(mid))
            return True, ids
    except Exception:
        return False, []


class RouterState:
    """Thread-safe registry of discovered local OpenAI-compatible engines."""

    def __init__(self, *, listen_port: int, scan_interval_s: float = 5.0) -> None:
        self.listen_port = listen_port
        self.scan_interval_s = max(1.0, float(scan_interval_s))
        self._lock = threading.RLock()
        self.upstreams: List[Dict[str, Any]] = []
        self.last_scan: float = 0.0

    def refresh_once(self, *, candidates: Optional[List[Dict[str, Any]]] = None, probe_fn=None) -> List[Dict[str, Any]]:
        cands = candidates if candidates is not None else _scan_engine_ports()
        probe = probe_fn or _probe_openai_models
        discovered: List[Dict[str, Any]] = []
        for c in cands:
            port = int(c["port"])
            if port == self.listen_port:
                continue
            ok, models = probe(port)
            if ok:
                discovered.append({
                    "process": c.get("process", "unknown"),
                    "port": port,
                    "url": f"http://127.0.0.1:{port}",
                    "models": models,
                })
        with self._lock:
            self.upstreams = discovered
            self.last_scan = time.time()
        return list(discovered)

    def pick_upstream(self, model: str = "") -> Optional[Dict[str, Any]]:
        with self._lock:
            if not self.upstreams:
                return None
            if model:
                low = model.lower()
                for up in self.upstreams:
                    if any(low == m.lower() or low in m.lower() for m in up.get("models", [])):
                        return dict(up)
            return dict(self.upstreams[0])

    def merged_models(self) -> List[Dict[str, Any]]:
        with self._lock:
            out: List[Dict[str, Any]] = []
            seen: set[str] = set()
            for up in self.upstreams:
                for mid in up.get("models", []):
                    if mid not in seen:
                        seen.add(mid)
                        out.append({
                            "id": mid,
                            "object": "model",
                            "owned_by": up.get("process", "local"),
                        })
            return out

    def snapshot(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "ok": True,
                "listen_port": self.listen_port,
                "last_scan_epoch": round(self.last_scan, 1),
                "upstream_count": len(self.upstreams),
                "upstreams": list(self.upstreams),
            }


def _make_handler(state: RouterState):
    class ProxyHandler(http.server.BaseHTTPRequestHandler):
        def log_message(self, format: str, *args) -> None:
            return

        def _send_json(self, code: int, obj: Any) -> None:
            body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _proxy(self, method: str) -> None:
            content_len = int(self.headers.get("Content-Length") or "0")
            body = self.rfile.read(content_len) if content_len > 0 else None
            requested_model = ""
            if body:
                try:
                    parsed = json.loads(body.decode("utf-8", errors="ignore"))
                    if isinstance(parsed, dict):
                        requested_model = str(parsed.get("model") or "")
                except Exception:
                    pass

            upstream = state.pick_upstream(requested_model)
            if not upstream:
                self._send_json(503, {"error": "No local /v1 inference engine discovered yet"})
                return

            target_url = f"{upstream['url']}{self.path}"
            headers = {}
            for key in ("Content-Type", "Accept", "Authorization"):
                val = self.headers.get(key)
                if val:
                    headers[key] = val

            req = urllib.request.Request(target_url, data=body, headers=headers, method=method)
            try:
                with urllib.request.urlopen(req, timeout=300.0) as resp:
                    self.send_response(resp.status)
                    ct = resp.headers.get("Content-Type", "application/json")
                    self.send_header("Content-Type", ct)
                    self.end_headers()
                    while True:
                        chunk = resp.read(8192)
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                        self.wfile.flush()
            except urllib.error.HTTPError as exc:
                err_body = exc.read()
                self.send_response(exc.code)
                self.send_header("Content-Type", exc.headers.get("Content-Type", "application/json"))
                self.send_header("Content-Length", str(len(err_body)))
                self.end_headers()
                self.wfile.write(err_body)
            except Exception as exc:
                self._send_json(502, {"error": f"Upstream {upstream['url']} error: {exc}"})

        def do_GET(self) -> None:
            if self.path in ("/health", "/router/status"):
                self._send_json(200, state.snapshot())
                return
            if self.path.rstrip("/") == "/v1/models":
                self._send_json(200, {"object": "list", "data": state.merged_models()})
                return
            self._proxy("GET")

        def do_POST(self) -> None:
            self._proxy("POST")

    return ProxyHandler


class _ThreadedServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def main() -> int:
    parser = argparse.ArgumentParser(description="HyperSpace Dynamic Local /v1 Router")
    parser.add_argument("--host", default="0.0.0.0", help="Bind host (default 0.0.0.0)")
    parser.add_argument("--port", type=int, default=8889, help="Fixed Tailscale/LAN port (default 8889)")
    parser.add_argument("--scan-interval", type=float, default=5.0, help="Rescan interval in seconds")
    args = parser.parse_args()

    state = RouterState(listen_port=args.port, scan_interval_s=args.scan_interval)
    found = state.refresh_once()
    print(f"[ROUTER] Listen http://{args.host}:{args.port} | Discovered {len(found)} engine(s): {found}", flush=True)

    def _loop() -> None:
        while True:
            time.sleep(state.scan_interval_s)
            try:
                state.refresh_once()
            except Exception:
                pass

    threading.Thread(target=_loop, daemon=True).start()
    server = _ThreadedServer((args.host, args.port), _make_handler(state))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
