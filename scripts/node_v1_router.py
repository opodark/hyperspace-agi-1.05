#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""HyperSpace Dynamic Node /v1 Router v2 — Zero-Config Reverse Proxy (Pure Stdlib).

Novità v2 (da specifica R&D notturna `03_dynamic_mesh_router_v2_spec.md`):
- Auto-discovery per nome processo (`strata*`, `llama-server*`, `unsloth*`,
  `ollama*`, `lm-studio*`, `vllm*`) + probe `/v1/models`.
- Rewrite automatico dell'header `Host: 127.0.0.1:<upstream_port>` sui proxy call.
- Supporto opzionale `NODE_ROUTER_UPSTREAM_KEY` (o `--upstream-key`) per backend
  autenticati come Unsloth/Strata: **mai** stampato nei log né in `/router/status`.
- `HeartbeatReporter` opzionale verso il Registry (`--registry-url http://...:8086`)
  con `node_id`, `models`, `upstreams`, `listen_port` e `last_scan_epoch`.

Uso:
  python scripts/node_v1_router.py --host 0.0.0.0 --port 8889
  NODE_ROUTER_UPSTREAM_KEY=... python scripts/node_v1_router.py --registry-url http://100.x.y.z:8086
"""
from __future__ import annotations

import argparse
import http.server
import json
import os
import platform
import re
import shutil
import socket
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

WELL_KNOWN_ENGINE_PORTS: Tuple[int, ...] = (
    8888, 47832, 11434, 1234, 8080, 8081, 8082, 8000, 8001,
)


def _mask_key(key: str) -> str:
    if not key:
        return "none"
    return f"configured(len={len(key)})"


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
                ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps_cmd],
                capture_output=True, text=True, timeout=6.0, check=False,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000),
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


def _probe_openai_models(port: int, *, upstream_key: str = "", timeout: float = 1.5) -> Tuple[bool, List[str]]:
    url = f"http://127.0.0.1:{port}/v1/models"
    headers = {"Accept": "application/json", "Host": f"127.0.0.1:{port}"}
    if upstream_key:
        headers["Authorization"] = f"Bearer {upstream_key}"
    req = urllib.request.Request(url, headers=headers)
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


def _detect_public_host() -> str:
    """Best-effort detection of local Tailscale 100.x.y.z IPv4."""
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = str(info[4][0])
            if ip.startswith("100."):
                return ip
    except Exception:
        pass
    if shutil.which("tailscale"):
        try:
            proc = subprocess.run(["tailscale", "ip", "-4"], capture_output=True, text=True, timeout=2.0, check=False)
            for ln in (proc.stdout or "").splitlines():
                ip = ln.strip()
                if ip.startswith("100."):
                    return ip
        except Exception:
            pass
    return "127.0.0.1"


def _probe_local_lop3(timeout: float = 0.6) -> bool:
    try:
        req = urllib.request.Request("http://127.0.0.1:8890/health", headers={"Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status != 200:
                return False
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
            return bool(data.get("ok"))
    except Exception:
        return False


class RouterState:
    """Thread-safe registry of discovered local OpenAI-compatible engines."""

    def __init__(
        self,
        *,
        listen_port: int,
        scan_interval_s: float = 5.0,
        upstream_key: str = "",
        node_id: str = "",
        public_host: str = "",
    ) -> None:
        self.listen_port = listen_port
        self.scan_interval_s = max(1.0, float(scan_interval_s))
        self.upstream_key = (upstream_key or "").strip()
        self.node_id = node_id or socket.gethostname()
        self.public_host = (public_host or "").strip() or _detect_public_host()
        self._lock = threading.RLock()
        self._hb_seq = 0
        self.upstreams: List[Dict[str, Any]] = []
        self.last_scan: float = 0.0
        self.last_heartbeat_ok: Optional[bool] = None
        self.last_heartbeat_epoch: float = 0.0

    def refresh_once(
        self,
        *,
        candidates: Optional[List[Dict[str, Any]]] = None,
        probe_fn=None,
    ) -> List[Dict[str, Any]]:
        cands = list(candidates) if candidates is not None else list(_scan_engine_ports())
        if candidates is None:
            # Fallback: probe well-known local OpenAI-compatible ports even when the
            # engine runs under a generic interpreter name (e.g. python.exe / node.exe).
            seen_ports = {int(c.get("port") or 0) for c in cands}
            for wk_port in WELL_KNOWN_ENGINE_PORTS:
                if wk_port == self.listen_port or wk_port in seen_ports:
                    continue
                cands.append({"process": f"well-known:{wk_port}", "port": wk_port, "addr": f"127.0.0.1:{wk_port}"})
        discovered: List[Dict[str, Any]] = []
        for c in cands:
            port = int(c["port"])
            if port == self.listen_port:
                continue
            if probe_fn is not None:
                ok, models = probe_fn(port)
            else:
                ok, models = _probe_openai_models(port, upstream_key=self.upstream_key)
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

    def build_heartbeat_payload(self) -> Dict[str, Any]:
        models = [m["id"] for m in self.merged_models()]
        lop3_ok = _probe_local_lop3()
        caps = list(models) + (["lop3-guard:0B-VRAM"] if lop3_ok else [])
        with self._lock:
            self._hb_seq += 1
            seq = self._hb_seq
            return {
                "envelope_version": "2.0",
                "node_id": self.node_id,
                "public_address": f"http://{self.public_host}:{self.listen_port}",
                "port": self.listen_port,
                "role": "inference-router-v2",
                "seq": seq,
                "idempotency_key": f"{self.node_id}:{seq}:{int(self.last_scan)}",
                "models": models,
                "capabilities": caps,
                "upstream_count": len(self.upstreams),
                "lop3_guard": lop3_ok,
                "vram_gb": 8.0,
            }

    def snapshot(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "ok": True,
                "version": "2.0",
                "node_id": self.node_id,
                "listen_port": self.listen_port,
                "upstream_auth": _mask_key(self.upstream_key),
                "last_scan_epoch": round(self.last_scan, 1),
                "last_heartbeat_ok": self.last_heartbeat_ok,
                "last_heartbeat_epoch": round(self.last_heartbeat_epoch, 1),
                "upstream_count": len(self.upstreams),
                "upstreams": list(self.upstreams),
            }


def _send_heartbeat(registry_url: str, payload: Dict[str, Any], timeout: float = 4.0) -> bool:
    url = f"{registry_url.rstrip('/')}/nodes/heartbeat"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return 200 <= resp.status < 300
    except Exception:
        return False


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
            # HostHeaderRewriter: rewrite Host to match local upstream socket
            headers = {"Host": f"127.0.0.1:{upstream['port']}"}
            for key in ("Content-Type", "Accept"):
                val = self.headers.get(key)
                if val:
                    headers[key] = val
            # UpstreamKeyManager: inject configured key or forward caller header
            if state.upstream_key:
                headers["Authorization"] = f"Bearer {state.upstream_key}"
            elif self.headers.get("Authorization"):
                headers["Authorization"] = self.headers["Authorization"]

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

        def _proxy_lop3(self, method: str) -> None:
            content_len = int(self.headers.get("Content-Length") or "0")
            body = self.rfile.read(content_len) if content_len > 0 else None
            target_url = f"http://127.0.0.1:8890{self.path}"
            headers = {"Host": "127.0.0.1:8890"}
            ct = self.headers.get("Content-Type")
            if ct:
                headers["Content-Type"] = ct
            req = urllib.request.Request(target_url, data=body, headers=headers, method=method)
            try:
                with urllib.request.urlopen(req, timeout=10.0) as resp:
                    data = resp.read()
                    self.send_response(resp.status)
                    self.send_header("Content-Type", resp.headers.get("Content-Type", "application/json"))
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
            except urllib.error.HTTPError as exc:
                err_body = exc.read()
                self.send_response(exc.code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(err_body)))
                self.end_headers()
                self.wfile.write(err_body)
            except Exception as exc:
                self._send_json(503, {"ok": False, "error": f"LOP3 sidecar offline on :8890: {exc}"})

        def do_GET(self) -> None:
            if self.path in ("/health", "/router/status"):
                self._send_json(200, state.snapshot())
                return
            if self.path.rstrip("/") == "/v1/models":
                self._send_json(200, {"object": "list", "data": state.merged_models()})
                return
            if self.path.startswith("/v1/lop3/"):
                self._proxy_lop3("GET")
                return
            self._proxy("GET")

        def do_POST(self) -> None:
            if self.path.startswith("/v1/lop3/"):
                self._proxy_lop3("POST")
                return
            self._proxy("POST")

    return ProxyHandler


class _ThreadedServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def main() -> int:
    parser = argparse.ArgumentParser(description="HyperSpace Dynamic Local /v1 Router v2")
    parser.add_argument("--host", default="0.0.0.0", help="Bind host (default 0.0.0.0)")
    parser.add_argument("--port", type=int, default=8889, help="Fixed Tailscale/LAN port (default 8889)")
    parser.add_argument("--scan-interval", type=float, default=5.0, help="Rescan interval in seconds")
    parser.add_argument("--upstream-key", default=os.getenv("NODE_ROUTER_UPSTREAM_KEY", ""), help="Optional local upstream Bearer key")
    parser.add_argument("--registry-url", default=os.getenv("REGISTRY_URL", ""), help="Optional Registry URL for heartbeat announce")
    parser.add_argument("--heartbeat-interval", type=float, default=30.0, help="Heartbeat interval in seconds")
    parser.add_argument("--node-id", default=os.getenv("NODE_ID", ""), help="Node identifier for Registry heartbeat")
    parser.add_argument("--public-host", default=os.getenv("NODE_PUBLIC_HOST", ""), help="Public/Tailscale host advertised in heartbeat")
    args = parser.parse_args()

    state = RouterState(
        listen_port=args.port,
        scan_interval_s=args.scan_interval,
        upstream_key=args.upstream_key,
        node_id=args.node_id,
        public_host=args.public_host,
    )
    found = state.refresh_once()
    print(
        f"[ROUTER-v2] Listen http://{args.host}:{args.port} | auth={_mask_key(state.upstream_key)} | "
        f"Discovered {len(found)} engine(s)",
        flush=True,
    )

    def _scan_loop() -> None:
        while True:
            time.sleep(state.scan_interval_s)
            try:
                state.refresh_once()
            except Exception:
                pass

    def _hb_loop() -> None:
        while args.registry_url:
            ok = _send_heartbeat(args.registry_url, state.build_heartbeat_payload())
            state.last_heartbeat_ok = ok
            state.last_heartbeat_epoch = time.time()
            time.sleep(max(5.0, float(args.heartbeat_interval)))

    threading.Thread(target=_scan_loop, daemon=True).start()
    if args.registry_url:
        threading.Thread(target=_hb_loop, daemon=True).start()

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
