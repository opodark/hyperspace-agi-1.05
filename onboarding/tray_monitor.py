# SPDX-License-Identifier: Apache-2.0
"""HyperSpace v1.06 Live Telemetry & System Tray Helper (Resources, Ports & Mesh Nodes)."""
from __future__ import annotations

import ctypes
import json
import os
import platform
import shutil
import socket
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    from onboarding.catalog import get_node_settings
    from onboarding.node_copilot import probe_runtimes
except ImportError:
    from catalog import get_node_settings  # type: ignore[no-redef]
    from node_copilot import probe_runtimes  # type: ignore[no-redef]


_PREV_WIN_CPU: Optional[Tuple[int, int, int]] = None
_PREV_LINUX_CPU: Optional[Tuple[int, int]] = None


def _run_quiet(argv: List[str], timeout: float = 2.5) -> Tuple[int, str]:
    kwargs: Dict[str, Any] = {
        "capture_output": True,
        "text": True,
        "timeout": timeout,
        "check": False,
    }
    if platform.system() == "Windows":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    try:
        proc = subprocess.run(argv, **kwargs)
        return proc.returncode, (proc.stdout or "").strip()
    except Exception:
        return 1, ""


def _read_ram_and_cpu() -> Dict[str, Any]:
    """Zero-shell-overhead RAM & CPU probe (ctypes on Windows, /proc on Linux, sysctl/vm_stat on macOS)."""
    global _PREV_WIN_CPU, _PREV_LINUX_CPU
    sys_name = platform.system()
    ram_total_gb = 0.0
    ram_used_gb = 0.0
    ram_percent = 0.0
    cpu_percent = 0.0

    if sys_name == "Windows":
        try:
            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            stat = MEMORYSTATUSEX()
            stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):  # type: ignore[attr-defined]
                total = stat.ullTotalPhys
                avail = stat.ullAvailPhys
                used = max(0, total - avail)
                ram_total_gb = round(total / (1024 ** 3), 1)
                ram_used_gb = round(used / (1024 ** 3), 1)
                ram_percent = round((used / total) * 100.0, 1) if total else float(stat.dwMemoryLoad)

            class FILETIME(ctypes.Structure):
                _fields_ = [("dwLowDateTime", ctypes.c_uint32), ("dwHighDateTime", ctypes.c_uint32)]

            def _ft_int(ft: FILETIME) -> int:
                return (ft.dwHighDateTime << 32) | ft.dwLowDateTime

            idle_ft, kernel_ft, user_ft = FILETIME(), FILETIME(), FILETIME()
            if ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(idle_ft), ctypes.byref(kernel_ft), ctypes.byref(user_ft)):  # type: ignore[attr-defined]
                cur = (_ft_int(idle_ft), _ft_int(kernel_ft), _ft_int(user_ft))
                if _PREV_WIN_CPU is not None:
                    d_idle = cur[0] - _PREV_WIN_CPU[0]
                    d_kern = cur[1] - _PREV_WIN_CPU[1]
                    d_user = cur[2] - _PREV_WIN_CPU[2]
                    d_total = d_kern + d_user
                    if d_total > 0:
                        cpu_percent = round(max(0.0, min(100.0, (1.0 - (d_idle / d_total)) * 100.0)), 1)
                _PREV_WIN_CPU = cur
        except Exception:
            pass

    elif sys_name == "Darwin":
        rc_m, out_m = _run_quiet(["sysctl", "-n", "hw.memsize"])
        total_bytes = int(out_m) if rc_m == 0 and out_m.isdigit() else 0
        if total_bytes:
            ram_total_gb = round(total_bytes / (1024 ** 3), 1)
        rc_v, out_v = _run_quiet(["vm_stat"])
        if rc_v == 0 and out_v and total_bytes:
            page_size = 16384
            first_line = out_v.splitlines()[0]
            if "page size of" in first_line:
                for tok in first_line.split():
                    if tok.isdigit():
                        page_size = int(tok)
                        break
            pages: Dict[str, int] = {}
            for ln in out_v.splitlines()[1:]:
                if ":" in ln:
                    k, v = ln.split(":", 1)
                    num = v.strip().rstrip(".")
                    if num.isdigit():
                        pages[k.strip()] = int(num)
            used_pages = pages.get("Pages active", 0) + pages.get("Pages wired down", 0) + pages.get("Pages occupied by compressor", 0)
            used_bytes = used_pages * page_size
            ram_used_gb = round(min(total_bytes, used_bytes) / (1024 ** 3), 1)
            ram_percent = round((min(total_bytes, used_bytes) / total_bytes) * 100.0, 1)
        rc_p, out_p = _run_quiet(["ps", "-A", "-o", "%cpu"])
        if rc_p == 0 and out_p:
            cores = max(1, os.cpu_count() or 1)
            total_pct = 0.0
            for ln in out_p.splitlines()[1:]:
                try:
                    total_pct += float(ln.strip().replace(",", "."))
                except ValueError:
                    continue
            cpu_percent = round(min(100.0, total_pct / cores), 1)

    else:
        try:
            meminfo: Dict[str, int] = {}
            with open("/proc/meminfo", "r", encoding="utf-8") as f:
                for ln in f:
                    if ":" in ln:
                        k, v = ln.split(":", 1)
                        tok = v.strip().split()[0]
                        if tok.isdigit():
                            meminfo[k] = int(tok)
            total_kb = meminfo.get("MemTotal", 0)
            avail_kb = meminfo.get("MemAvailable", meminfo.get("MemFree", 0))
            if total_kb:
                used_kb = max(0, total_kb - avail_kb)
                ram_total_gb = round(total_kb / (1024 ** 2), 1)
                ram_used_gb = round(used_kb / (1024 ** 2), 1)
                ram_percent = round((used_kb / total_kb) * 100.0, 1)
        except OSError:
            pass
        try:
            with open("/proc/stat", "r", encoding="utf-8") as f:
                first = f.readline().split()
            if first and first[0] == "cpu":
                vals = [int(x) for x in first[1:8]]
                idle = vals[3] + (vals[4] if len(vals) > 4 else 0)
                total = sum(vals)
                if _PREV_LINUX_CPU is not None:
                    d_tot = total - _PREV_LINUX_CPU[0]
                    d_idl = idle - _PREV_LINUX_CPU[1]
                    if d_tot > 0:
                        cpu_percent = round(max(0.0, min(100.0, (1.0 - d_idl / d_tot) * 100.0)), 1)
                _PREV_LINUX_CPU = (total, idle)
        except OSError:
            pass

    return {
        "cpu_percent": cpu_percent,
        "cpu_cores": os.cpu_count() or 1,
        "ram_used_gb": ram_used_gb,
        "ram_total_gb": ram_total_gb,
        "ram_percent": ram_percent,
    }


def _read_gpu_usage() -> Dict[str, Any]:
    if shutil.which("nvidia-smi"):
        rc, out = _run_quiet(
            [
                "nvidia-smi",
                "--query-gpu=name,utilization.gpu,memory.used,memory.total",
                "--format=csv,noheader,nounits",
            ],
            timeout=2.0,
        )
        if rc == 0 and out:
            parts = [p.strip() for p in out.splitlines()[0].split(",")]
            if len(parts) >= 4:
                return {
                    "gpu_name": parts[0],
                    "gpu_backend": "cuda",
                    "gpu_util_percent": float(parts[1]) if parts[1].replace(".", "", 1).isdigit() else 0.0,
                    "vram_used_mb": int(parts[2]) if parts[2].isdigit() else 0,
                    "vram_total_mb": int(parts[3]) if parts[3].isdigit() else 0,
                }
    if platform.system() == "Darwin" and platform.machine() == "arm64":
        return {
            "gpu_name": "Apple Silicon (Metal Unified)",
            "gpu_backend": "metal",
            "gpu_util_percent": None,
            "vram_used_mb": None,
            "vram_total_mb": None,
        }
    return {
        "gpu_name": "CPU / Integrated",
        "gpu_backend": "cpu",
        "gpu_util_percent": None,
        "vram_used_mb": None,
        "vram_total_mb": None,
    }


def _probe_http_json(url: str, timeout: float = 1.0) -> Tuple[bool, float, Any]:
    t0 = time.monotonic()
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            ms = round((time.monotonic() - t0) * 1000.0, 1)
            raw = resp.read().decode("utf-8", errors="replace")
            return True, ms, json.loads(raw)
    except Exception:
        return False, round((time.monotonic() - t0) * 1000.0, 1), None


def collect_mesh_nodes(repo_root: Path, *, registry_url: Optional[str] = None) -> List[Dict[str, Any]]:
    """Collect active Mesh nodes from Registry (:8086), Tailscale status, and env peers (secret-free)."""
    nodes: List[Dict[str, Any]] = []
    seen_ips: set[str] = set()

    # 1. Local / configured Registry (:8086/nodes/active)
    reg_candidates = []
    if registry_url:
        reg_candidates.append(registry_url.rstrip("/"))
    settings = get_node_settings(repo_root)
    hub_url = str(settings.get("hub_peer_url") or "").strip().rstrip("/")
    if hub_url.endswith(":8085"):
        reg_candidates.append(hub_url[:-5] + ":8086")
    reg_candidates.append("http://127.0.0.1:8086")

    for reg in dict.fromkeys(reg_candidates):
        ok, ms, payload = _probe_http_json(f"{reg}/nodes/active", timeout=1.0)
        if ok and isinstance(payload, dict):
            for n in payload.get("nodes") or []:
                if not isinstance(n, dict):
                    continue
                ip = str(n.get("endpoint") or n.get("host") or n.get("node_id") or "")
                seen_ips.add(ip)
                nodes.append({
                    "name": str(n.get("node_id") or n.get("hostname") or ip),
                    "address": ip,
                    "status": "online",
                    "source": "registry",
                    "latency_ms": ms,
                    "models": list(n.get("models") or [])[:4],
                })
            break

    # 2. Tailscale peers (`tailscale status --json`)
    if shutil.which("tailscale"):
        rc, out = _run_quiet(["tailscale", "status", "--json"], timeout=2.5)
        if rc == 0 and out:
            try:
                ts = json.loads(out)
                self_node = ts.get("Self") or {}
                self_ips = self_node.get("TailscaleIPs") or []
                if self_ips:
                    ip0 = str(self_ips[0])
                    if ip0 not in seen_ips:
                        seen_ips.add(ip0)
                        nodes.append({
                            "name": f"{self_node.get('HostName') or socket.gethostname()} (questo nodo)",
                            "address": ip0,
                            "status": "online" if self_node.get("Online", True) else "offline",
                            "source": "tailscale-self",
                            "latency_ms": 0.0,
                            "models": [],
                        })
                peers = ts.get("Peer") or {}
                for peer in peers.values() if isinstance(peers, dict) else []:
                    raw_name = str(peer.get("HostName") or peer.get("DNSName") or "").rstrip(".")
                    lower_name = raw_name.lower()
                    if any(skip in lower_name for skip in ("funnel-ingress", "mullvad", "exit-node")):
                        continue
                    p_ips = peer.get("TailscaleIPs") or []
                    ip = next((str(x) for x in p_ips if "." in str(x)), "")
                    if not ip or ip in seen_ips:
                        continue
                    seen_ips.add(ip)
                    nodes.append({
                        "name": raw_name or ip,
                        "address": ip,
                        "status": "online" if peer.get("Online") else "offline",
                        "source": "tailscale-peer",
                        "latency_ms": None,
                        "models": [],
                    })
                nodes.sort(key=lambda n: (0 if n.get("source") == "tailscale-self" else (1 if n.get("status") == "online" else 2), str(n.get("name", ""))))
            except Exception:
                pass

    # 3. Extra env peers (`HYPERSPACE_MESH_PEERS`)
    env_peers = os.getenv("HYPERSPACE_MESH_PEERS", "")
    for item in (env_peers.split(",") if env_peers else []):
        host = item.strip()
        if not host or any(host in str(n.get("address", "")) for n in nodes):
            continue
        ok, ms, _ = _probe_http_json(f"http://{host}:8889/v1/models", timeout=0.8)
        nodes.append({
            "name": host,
            "address": host,
            "status": "online" if ok else "unreachable",
            "source": "env-peer",
            "latency_ms": ms if ok else None,
            "models": [],
        })

    return nodes


def collect_live_telemetry(repo_root: Path, *, scan_ports: bool = True) -> Dict[str, Any]:
    """Build lightweight live snapshot of node Resources, active Ports, and Mesh Nodes."""
    res = _read_ram_and_cpu()
    gpu = _read_gpu_usage()
    try:
        du = shutil.disk_usage(Path.home())
        disk_free_gb = round(du.free / (1024 ** 3), 1)
        disk_total_gb = round(du.total / (1024 ** 3), 1)
    except OSError:
        disk_free_gb, disk_total_gb = 0.0, 0.0

    rt = probe_runtimes(scan_ports=scan_ports)
    known_active = rt.get("known_active_ports") or {}
    listening = rt.get("listening_ports") or []
    mesh = collect_mesh_nodes(repo_root)

    active_services: List[Dict[str, Any]] = []
    for svc, ports in known_active.items():
        for p in ports:
            active_services.append({"service": svc, "port": p})

    online_mesh = sum(1 for n in mesh if n.get("status") == "online")

    return {
        "timestamp": time.strftime("%H:%M:%S"),
        "hostname": socket.gethostname(),
        "resources": {
            **res,
            **gpu,
            "disk_free_gb": disk_free_gb,
            "disk_total_gb": disk_total_gb,
        },
        "ports": {
            "active_ai_services": active_services,
            "listening_count": len(listening),
            "listening": listening[:24],
        },
        "mesh": {
            "total": len(mesh),
            "online": online_mesh,
            "nodes": mesh[:16],
        },
    }


def format_tray_tooltip(telemetry: Dict[str, Any]) -> str:
    """Short Windows/macOS tray tooltip (<120 chars for Windows 128-char limit)."""
    r = telemetry.get("resources") or {}
    p = telemetry.get("ports") or {}
    m = telemetry.get("mesh") or {}
    svcs = p.get("active_ai_services") or []
    vram_txt = (
        f" GPU:{int(r['gpu_util_percent'])}%"
        if r.get("gpu_util_percent") is not None
        else ""
    )
    txt = (
        f"HyperSpace v1.06\n"
        f"CPU:{r.get('cpu_percent', 0)}% RAM:{r.get('ram_used_gb', 0)}/{r.get('ram_total_gb', 0)}GB{vram_txt}\n"
        f"Porte AI:{len(svcs)} · Mesh:{m.get('online', 0)}/{m.get('total', 0)} nodi"
    )
    return txt[:124]


def create_tray_image(color_hex: str = "#C6F432"):
    """Draw a crisp 64x64 00 / hexagon badge for pystray using Pillow."""
    from PIL import Image, ImageDraw  # optional GUI dependency

    img = Image.new("RGBA", (64, 64), (7, 8, 10, 0))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle([4, 4, 60, 60], radius=14, fill=(14, 16, 19, 255), outline=color_hex, width=4)
    draw.ellipse([17, 21, 30, 43], outline=(232, 234, 227, 255), width=4)
    draw.ellipse([34, 21, 47, 43], outline=color_hex, width=4)
    return img
