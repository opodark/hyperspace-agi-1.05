# SPDX-License-Identifier: Apache-2.0
"""HyperSpace Node Copilot Core — Hardware Probe, Mesh Discovery, Redacted Diagnostics & Micro-LLM."""
from __future__ import annotations

import json
import os
import platform
import re
import shutil
import socket
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

SUPPORT_EMAIL_DEFAULT = "info@zerozerocomputer.it"

_SECRET_LINE_RE = re.compile(
    r"(?im)^(\s*[A-Z0-9_]*(?:TOKEN|SECRET|KEY|PASSWORD|PASS|AUTH|CREDENTIAL|COOKIE)[A-Z0-9_]*\s*=\s*).+$"
)
_BEARER_RE = re.compile(r"(?i)(Bearer\s+)[A-Za-z0-9._\-+/=]{8,}")
_GOCSPX_RE = re.compile(r"GOCSPX-[A-Za-z0-9_\-]{10,}")
_HEX64_RE = re.compile(r"\b[0-9a-fA-F]{48,}\b")


def redact_secrets(text: str) -> str:
    """Strip tokens, API keys, Bearer headers, and OAuth secrets before exporting logs."""
    out = _SECRET_LINE_RE.sub(r"\1<REDACTED>", text)
    out = _BEARER_RE.sub(r"\1<REDACTED>", out)
    out = _GOCSPX_RE.sub("<REDACTED_OAUTH_SECRET>", out)
    out = _HEX64_RE.sub("<REDACTED_HEX_TOKEN>", out)
    return out


def _run_cmd(argv: List[str], timeout: float = 4.0) -> Tuple[int, str]:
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
    except Exception as exc:
        return 1, str(exc)


def probe_hardware() -> Dict[str, Any]:
    """Detect OS, arch, CPU cores, RAM, GPU/VRAM, and Tailscale IP without Docker."""
    sys_name = platform.system()
    arch = platform.machine()
    cpu_count = os.cpu_count() or 1
    ram_total_gb = 0.0
    gpu_name = "CPU-only"
    gpu_backend = "cpu"
    vram_gb = 0.0
    unified_memory = False

    if sys_name == "Darwin":
        rc, out = _run_cmd(["sysctl", "-n", "hw.memsize"])
        if rc == 0 and out.isdigit():
            ram_total_gb = round(int(out) / (1024 ** 3), 1)
        rc_b, brand = _run_cmd(["sysctl", "-n", "machdep.cpu.brand_string"])
        if arch == "arm64":
            gpu_name = brand if (rc_b == 0 and brand) else "Apple Silicon GPU"
            gpu_backend = "metal"
            unified_memory = True
            vram_gb = round(ram_total_gb * 0.70, 1)
        else:
            gpu_name = brand or "macOS x86_64"
    elif sys_name == "Linux":
        try:
            with open("/proc/meminfo", "r", encoding="utf-8") as f:
                for ln in f:
                    if ln.startswith("MemTotal:"):
                        kb = int(ln.split()[1])
                        ram_total_gb = round(kb / (1024 ** 2), 1)
                        break
        except OSError:
            pass
        rc_nv, nv_out = _run_cmd(
            ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"]
        )
        if rc_nv == 0 and nv_out:
            parts = [p.strip() for p in nv_out.splitlines()[0].split(",")]
            gpu_name = parts[0]
            gpu_backend = "cuda"
            if len(parts) > 1 and parts[1].isdigit():
                vram_gb = round(int(parts[1]) / 1024.0, 1)
    elif sys_name == "Windows":
        rc_nv, nv_out = _run_cmd(
            ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"]
        )
        if rc_nv == 0 and nv_out:
            parts = [p.strip() for p in nv_out.splitlines()[0].split(",")]
            gpu_name = parts[0]
            gpu_backend = "cuda"
            if len(parts) > 1 and parts[1].isdigit():
                vram_gb = round(int(parts[1]) / 1024.0, 1)
        rc_ram, ram_out = _run_cmd(
            ["powershell", "-NoProfile", "-Command", "(Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory"]
        )
        if rc_ram == 0 and ram_out.isdigit():
            ram_total_gb = round(int(ram_out) / (1024 ** 3), 1)

    tailscale_ip = ""
    if shutil.which("tailscale"):
        rc_ts, ts_out = _run_cmd(["tailscale", "ip", "-4"], timeout=3.0)
        if rc_ts == 0 and ts_out:
            tailscale_ip = ts_out.splitlines()[0].strip()

    disk_free_gb = 0.0
    disk_total_gb = 0.0
    try:
        du = shutil.disk_usage(Path.home())
        disk_total_gb = round(du.total / (1024 ** 3), 1)
        disk_free_gb = round(du.free / (1024 ** 3), 1)
    except OSError:
        pass

    return {
        "os": sys_name,
        "arch": arch,
        "hostname": socket.gethostname(),
        "cpu_cores": cpu_count,
        "ram_total_gb": ram_total_gb,
        "gpu_name": gpu_name,
        "gpu_backend": gpu_backend,
        "vram_gb": vram_gb,
        "unified_memory": unified_memory,
        "tailscale_ip": tailscale_ip,
        "disk_free_gb": disk_free_gb,
        "disk_total_gb": disk_total_gb,
    }


def probe_preflight(hw: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Check practical installation prerequisites (disk space, GPU drivers, CLI toolchains)."""
    hw_data = hw if hw is not None else probe_hardware()
    sys_name = str(hw_data.get("os") or platform.system())
    disk_free = float(hw_data.get("disk_free_gb") or 0.0)

    cuda_driver = ""
    if shutil.which("nvidia-smi"):
        rc_drv, drv_out = _run_cmd(
            ["nvidia-smi", "--query-gpu=driver_version", "--format=csv,noheader"], timeout=3.0
        )
        if rc_drv == 0 and drv_out:
            cuda_driver = drv_out.splitlines()[0].strip()

    xcode_clt = True
    if sys_name == "Darwin":
        rc_xc, _ = _run_cmd(["xcode-select", "-p"], timeout=3.0)
        xcode_clt = rc_xc == 0

    return {
        "disk_free_gb": disk_free,
        "disk_ok": disk_free >= 8.0,
        "disk_warn": disk_free < 8.0,
        "python": bool(shutil.which("python3") or shutil.which("python")),
        "git": bool(shutil.which("git")),
        "node": bool(shutil.which("node")),
        "npm": bool(shutil.which("npm")),
        "uv": bool(shutil.which("uv")),
        "ffmpeg": bool(shutil.which("ffmpeg")),
        "cuda_driver": cuda_driver,
        "xcode_clt": xcode_clt,
        "tailscale": bool(shutil.which("tailscale")),
    }


def _scan_listening_ports(max_ports: int = 80) -> List[Dict[str, Any]]:
    """Best-effort list of locally listening TCP ports (macOS/Linux/Windows, stdlib only)."""
    sys_name = platform.system()
    ports: List[Dict[str, Any]] = []
    seen: set[int] = set()

    if sys_name in ("Darwin", "Linux") and shutil.which("lsof"):
        rc, out = _run_cmd(["lsof", "-nP", "-iTCP", "-sTCP:LISTEN"], timeout=4.0)
        if rc == 0 and out:
            for ln in out.splitlines()[1:]:
                cols = ln.split()
                if len(cols) < 9:
                    continue
                proc = cols[0]
                addr = cols[8]
                m = re.search(r":(\d+)$", addr)
                if not m:
                    continue
                port = int(m.group(1))
                if port not in seen:
                    seen.add(port)
                    ports.append({"port": port, "addr": addr, "process": proc})
    elif sys_name == "Linux" and shutil.which("ss"):
        rc, out = _run_cmd(["ss", "-tlnH"], timeout=4.0)
        if rc == 0 and out:
            for ln in out.splitlines():
                cols = ln.split()
                if len(cols) < 4:
                    continue
                addr = cols[3]
                m = re.search(r":(\d+)$", addr)
                if not m:
                    continue
                port = int(m.group(1))
                if port not in seen:
                    seen.add(port)
                    ports.append({"port": port, "addr": addr, "process": ""})
    elif sys_name == "Windows":
        rc, out = _run_cmd(
            [
                "powershell", "-NoProfile", "-Command",
                "Get-NetTCPConnection -State Listen | Select-Object LocalAddress,LocalPort,OwningProcess | ConvertTo-Json -Compress",
            ],
            timeout=5.0,
        )
        if rc == 0 and out:
            try:
                rows = json.loads(out)
                if isinstance(rows, dict):
                    rows = [rows]
                for r in rows if isinstance(rows, list) else []:
                    port = int(r.get("LocalPort") or 0)
                    if port and port not in seen:
                        seen.add(port)
                        ports.append({
                            "port": port,
                            "addr": f"{r.get('LocalAddress', '')}:{port}",
                            "process": str(r.get("OwningProcess", "")),
                        })
            except Exception:
                pass

    ports.sort(key=lambda item: item["port"])
    return ports[:max_ports]


def _check_tcp_port(host: str, port: int, timeout: float = 0.25) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def probe_runtimes(*, scan_ports: bool = True) -> Dict[str, Any]:
    """Locate native inference/mesh runtimes and probe all known AI service ports."""
    home = Path.home()
    llama_path = shutil.which("llama-server") or ""
    ollama_path = shutil.which("ollama") or ""
    lmstudio_path = shutil.which("lms") or (str(home / ".lmstudio") if (home / ".lmstudio").exists() else "")
    unsloth_path = shutil.which("unsloth") or (str(home / ".unsloth") if (home / ".unsloth").exists() else "")
    strata_path = shutil.which("strata") or (str(home / ".strata") if (home / ".strata").exists() else "")
    vllm_path = shutil.which("vllm") or ""
    docker_path = shutil.which("docker") or ""
    tailscale_path = shutil.which("tailscale") or ""
    is_docker_llama = ".docker" in llama_path.replace("\\", "/").lower()

    known_services: List[Tuple[str, List[int]]] = [
        ("control_plane", [8085]),
        ("registry", [8086]),
        ("llama_server", [8889, 8080]),
        ("ollama", [11434]),
        ("lm_studio", [1234]),
        ("unsloth_studio", [8888, 8889]),
        ("strata", [47832, 8081, 8082, 8090]),
        ("vllm", [8000, 8001]),
        ("ace_music", [23765, 23766, 8001]),
        ("comfyui", [8188]),
        ("open_webui", [3000, 8080]),
    ]

    listening = _scan_listening_ports() if scan_ports else []
    listening_port_set = {item["port"] for item in listening}

    active_ports: Dict[str, List[int]] = {}
    if scan_ports:
        for svc, candidates in known_services:
            hits = [
                p for p in candidates
                if p in listening_port_set or _check_tcp_port("127.0.0.1", p)
            ]
            if hits:
                active_ports[svc] = hits

    return {
        "llama_server": {
            "installed": bool(llama_path),
            "path": llama_path,
            "is_docker_vulkan_stub": is_docker_llama,
            "active_ports": active_ports.get("llama_server", []),
        },
        "ollama": {
            "installed": bool(ollama_path) or bool(active_ports.get("ollama")),
            "path": ollama_path,
            "active_ports": active_ports.get("ollama", []),
        },
        "lm_studio": {
            "installed": bool(lmstudio_path) or bool(active_ports.get("lm_studio")),
            "path": lmstudio_path,
            "active_ports": active_ports.get("lm_studio", []),
        },
        "unsloth_studio": {
            "installed": bool(unsloth_path) or bool(active_ports.get("unsloth_studio")),
            "path": unsloth_path,
            "active_ports": active_ports.get("unsloth_studio", []),
        },
        "strata": {
            "installed": bool(strata_path) or bool(active_ports.get("strata")),
            "path": strata_path,
            "active_ports": active_ports.get("strata", []),
        },
        "vllm": {
            "installed": bool(vllm_path) or bool(active_ports.get("vllm")),
            "path": vllm_path,
            "active_ports": active_ports.get("vllm", []),
        },
        "ace_music": {
            "installed": bool(active_ports.get("ace_music")),
            "active_ports": active_ports.get("ace_music", []),
        },
        "comfyui": {
            "installed": bool(active_ports.get("comfyui")),
            "active_ports": active_ports.get("comfyui", []),
        },
        "open_webui": {
            "installed": bool(active_ports.get("open_webui")),
            "active_ports": active_ports.get("open_webui", []),
        },
        "tailscale": {"installed": bool(tailscale_path), "path": tailscale_path},
        "docker": {"installed": bool(docker_path), "path": docker_path},
        "known_active_ports": active_ports,
        "listening_ports": listening,
    }


def recommend_profile(hw: Dict[str, Any]) -> Dict[str, Any]:
    """Deterministic model & runtime advisor calibrated on real hardware limits."""
    vram = float(hw.get("vram_gb") or 0.0)
    ram = float(hw.get("ram_total_gb") or 0.0)
    backend = str(hw.get("gpu_backend") or "cpu")

    if backend == "cuda" and vram >= 20:
        tier = "heavy-gpu"
        recommended_models = ["Mistral/Qwen 32B-70B Q4_K_XL", "ACE-Step 1.5 (WAV lossless)"]
        note = "VRAM ampia: puo' eseguire vLLM o llama-server full GPU offload."
    elif backend == "cuda" and vram >= 7.5 and ram >= 24:
        tier = "hybrid-moe"
        recommended_models = ["Gemma 4 26B-A4B UD-Q4_K_XL (llama-server CUDA + offload RAM)", "Qwen 4"]
        note = "Sweet spot 8 GB VRAM + 32 GB RAM: usare llama-server CUDA nativo (evitare binary .docker Vulkan)."
    elif backend == "metal" and ram >= 16:
        tier = "apple-unified"
        recommended_models = ["gemma4:12b (Ollama / llama-server Metal)", "SDXL-Turbo (ComfyUI)"]
        note = "Memoria unificata Apple Silicon: usare motori nativi Metal (Docker non vede la GPU su macOS)."
    elif ram >= 12:
        tier = "light-cpu-or-igpu"
        recommended_models = ["Gemma-3-4B Q4_K_M", "Qwen3-1.7B Q4_K_M"]
        note = "Adatto a nodi leggeri o worker ausiliari."
    else:
        tier = "micro-edge"
        recommended_models = ["Qwen3-0.6B Q4_K_M", "Gemma-3-1B-it Q4_K_M"]
        note = "Macchina compatta: esegue solo il Micro-Copilot locale e si appoggia ai nodi mesh per compiti pesanti."

    if ram >= 8.0:
        copilot_micro_model = "Gemma 4 E2B Q4_K_M (~3.2 GB, italiano top + legge screenshot errori)"
        ollama_pull_tag = "gemma4:e2b"
    elif ram >= 6.0:
        copilot_micro_model = "Qwen3-1.7B Q4_K_M (~1.1 GB, veloce + JSON ticket solido)"
        ollama_pull_tag = "qwen3:1.7b"
    else:
        copilot_micro_model = "Gemma-3-1B-it Q4_K_M (~750 MB, ultra-leggero CPU-only)"
        ollama_pull_tag = "gemma3:1b"

    return {
        "tier": tier,
        "copilot_micro_model": copilot_micro_model,
        "ollama_pull_tag": ollama_pull_tag,
        "recommended_models": recommended_models,
        "note": note,
    }


def _http_probe(url: str, timeout: float = 1.5) -> Tuple[bool, int, float, Any]:
    t0 = time.monotonic()
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            ms = round((time.monotonic() - t0) * 1000.0, 1)
            raw = resp.read().decode("utf-8", errors="replace")
            try:
                return True, resp.status, ms, json.loads(raw)
            except json.JSONDecodeError:
                return True, resp.status, ms, raw[:200]
    except urllib.error.HTTPError as exc:
        ms = round((time.monotonic() - t0) * 1000.0, 1)
        return False, exc.code, ms, str(exc)
    except Exception as exc:
        ms = round((time.monotonic() - t0) * 1000.0, 1)
        return False, 0, ms, str(exc)


def discover_mesh(extra_hosts: Optional[List[str]] = None) -> List[Dict[str, Any]]:
    """Probe loopback and optional Tailscale/LAN hosts for Control Plane, Registry, and /v1 engines."""
    hosts = ["127.0.0.1"]
    env_peers = os.getenv("HYPERSPACE_MESH_PEERS", "")
    for item in (env_peers.split(",") if env_peers else []):
        h = item.strip()
        if h and h not in hosts:
            hosts.append(h)
    for h in extra_hosts or []:
        if h and h not in hosts:
            hosts.append(h)

    targets = [
        ("control-plane", 8085, "/health"),
        ("registry", 8086, "/health"),
        ("llama-server", 8889, "/v1/models"),
        ("llama-server", 8080, "/v1/models"),
        ("unsloth-studio", 8888, "/v1/models"),
        ("lm-studio", 1234, "/v1/models"),
        ("vllm", 8000, "/v1/models"),
        ("ace-step", 8001, "/health"),
        ("ace-music-v1", 23765, "/api/info"),
        ("ace-music-v1", 23766, "/api/info"),
        ("strata", 47832, "/v1/models"),
        ("strata", 8081, "/v1/models"),
        ("ollama", 11434, "/api/tags"),
        ("comfyui", 8188, "/system_stats"),
        ("open-webui", 3000, "/health"),
    ]

    found: List[Dict[str, Any]] = []
    for host in hosts:
        for service, port, path in targets:
            url = f"http://{host}:{port}{path}"
            ok, status, ms, payload = _http_probe(url, timeout=1.2)
            if ok or status in (401, 403):
                models: List[str] = []
                if isinstance(payload, dict):
                    if "data" in payload and isinstance(payload["data"], list):
                        models = [str(m.get("id")) for m in payload["data"] if isinstance(m, dict) and m.get("id")][:6]
                    elif "models" in payload and isinstance(payload["models"], list):
                        models = [
                            str(m.get("name") or m.get("id"))
                            for m in payload["models"]
                            if isinstance(m, dict) and (m.get("name") or m.get("id"))
                        ][:6]
                found.append({
                    "host": host,
                    "service": service,
                    "port": port,
                    "url": f"http://{host}:{port}",
                    "reachable": ok,
                    "http_status": status,
                    "latency_ms": ms,
                    "models": models,
                })
    return found


def collect_diagnostics(repo_root: Path, *, max_log_lines: int = 25) -> Dict[str, Any]:
    """Build a sanitized, shareable diagnostics snapshot (never exposes secrets)."""
    hw = probe_hardware()
    runtimes = probe_runtimes()
    advisor = recommend_profile(hw)
    mesh = discover_mesh()

    log_tails: Dict[str, List[str]] = {}
    reports_dir = repo_root / "data" / "reports"
    if reports_dir.is_dir():
        logs = sorted(reports_dir.glob("*.log"), key=lambda p: p.stat().st_mtime, reverse=True)[:5]
        for lp in logs:
            try:
                lines = lp.read_text(encoding="utf-8", errors="replace").splitlines()[-max_log_lines:]
                log_tails[lp.name] = [redact_secrets(ln) for ln in lines]
            except OSError:
                continue

    return {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "hardware": hw,
        "runtimes": runtimes,
        "advisor": advisor,
        "mesh_endpoints": mesh,
        "log_tails": log_tails,
    }


def ask_copilot(
    question: str,
    diagnostics: Dict[str, Any],
    *,
    llm_url: Optional[str] = None,
    model: Optional[str] = None,
) -> Dict[str, Any]:
    """Ask the local Micro-LLM (or any discovered /v1 endpoint), with deterministic offline fallback."""
    endpoints = diagnostics.get("mesh_endpoints") or []
    target_url = (llm_url or "").strip().rstrip("/")
    chosen_model = (model or "").strip()

    if not target_url:
        for ep in endpoints:
            if ep.get("reachable") and ep.get("service") in ("llama-server", "control-plane", "ollama"):
                target_url = ep["url"]
                if not chosen_model and ep.get("models"):
                    chosen_model = ep["models"][0]
                break

    compact_ctx = json.dumps(
        {
            "hardware": diagnostics.get("hardware"),
            "runtimes": diagnostics.get("runtimes"),
            "advisor": diagnostics.get("advisor"),
            "mesh_endpoints": diagnostics.get("mesh_endpoints"),
        },
        ensure_ascii=False,
    )

    if target_url:
        try:
            is_ollama = ":11434" in target_url
            api_url = f"{target_url}/api/chat" if is_ollama else f"{target_url}/v1/chat/completions"
            sys_prompt = (
                "Sei HyperSpace Setup Copilot. Rispondi in italiano chiaro, conciso e tecnico "
                "basandoti SOLO su questo snapshot locale (non inventare porte o hardware):\n" + compact_ctx
            )
            body: Dict[str, Any] = {
                "model": chosen_model or "default",
                "messages": [
                    {"role": "system", "content": sys_prompt},
                    {"role": "user", "content": question},
                ],
                "stream": False,
            }
            if is_ollama:
                body["think"] = False
            else:
                body["max_tokens"] = 512
                body["temperature"] = 0.3

            req = urllib.request.Request(
                api_url,
                data=json.dumps(body).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=20.0) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
            reply = (
                (data.get("message") or {}).get("content")
                if is_ollama
                else ((data.get("choices") or [{}])[0].get("message") or {}).get("content")
            )
            if reply:
                return {"ok": True, "source": target_url, "model": chosen_model or "auto", "answer": str(reply).strip()}
        except Exception:
            pass

    # Deterministic fallback when no local Micro-LLM is running yet
    hw = diagnostics.get("hardware", {})
    adv = diagnostics.get("advisor", {})
    rt = diagnostics.get("runtimes", {})
    lines = [
        f"Hardware rilevato: {hw.get('os')} ({hw.get('arch')}), {hw.get('ram_total_gb')} GB RAM, GPU {hw.get('gpu_name')} ({hw.get('gpu_backend')}).",
        f"Profilo consigliato: {adv.get('tier')} -> {', '.join(adv.get('recommended_models', []))}.",
        f"Nota: {adv.get('note')}",
    ]
    if rt.get("llama_server", {}).get("is_docker_vulkan_stub"):
        lines.append("Attenzione: `llama-server` nel PATH punta allo stub `.docker` (Vulkan): usa la build nativa CUDA/Metal.")
    if not endpoints:
        lines.append("Nessun servizio `/v1` attivo su localhost: avvia Ollama o `llama-server` per attivare la chat completa del Copilot.")
    else:
        lines.append("Servizi attivi trovati: " + ", ".join(f"{e['service']}:{e['port']}" for e in endpoints) + ".")

    return {"ok": True, "source": "deterministic-fallback", "model": "rule-based", "answer": "\n".join(lines)}


def _send_ticket_smtp(
    to_addr: str,
    subject: str,
    body_text: str,
    *,
    reply_to: str = "",
) -> Tuple[bool, str]:
    """Send support ticket email via SMTP if configured in environment (never logs secrets)."""
    host = (os.getenv("SUPPORT_SMTP_HOST") or os.getenv("SMTP_HOST") or "").strip()
    if not host:
        return False, "smtp_not_configured"
    try:
        import smtplib
        from email.message import EmailMessage
    except Exception as exc:
        return False, f"smtp_module_unavailable: {exc}"
    port = int(os.getenv("SUPPORT_SMTP_PORT") or os.getenv("SMTP_PORT") or "587")
    user = (os.getenv("SUPPORT_SMTP_USER") or os.getenv("SMTP_USER") or "").strip()
    password = (os.getenv("SUPPORT_SMTP_PASS") or os.getenv("SMTP_PASS") or "").strip()
    from_addr = (os.getenv("SUPPORT_SMTP_FROM") or os.getenv("SMTP_FROM") or user or to_addr).strip()

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = from_addr
    msg["To"] = to_addr
    if reply_to:
        msg["Reply-To"] = reply_to
    msg.set_content(body_text)

    try:
        if port == 465:
            with smtplib.SMTP_SSL(host, port, timeout=12.0) as smtp:
                if user and password:
                    smtp.login(user, password)
                smtp.send_message(msg)
        else:
            with smtplib.SMTP(host, port, timeout=12.0) as smtp:
                smtp.ehlo()
                try:
                    smtp.starttls()
                    smtp.ehlo()
                except smtplib.SMTPException:
                    pass
                if user and password:
                    smtp.login(user, password)
                smtp.send_message(msg)
        return True, "sent"
    except Exception as exc:
        return False, redact_secrets(str(exc))


def create_support_ticket(
    summary: str,
    details: str,
    diagnostics: Dict[str, Any],
    repo_root: Path,
    *,
    category: str = "setup",
    reply_email: str = "",
    include_diagnostics: bool = True,
) -> Dict[str, Any]:
    """Persist a structured support ticket with redacted diagnostics and email to info@zerozerocomputer.it."""
    tickets_dir = repo_root / "data" / "tickets"
    tickets_dir.mkdir(parents=True, exist_ok=True)
    ts = time.strftime("%Y%m%d-%H%M%S", time.gmtime())
    ticket_id = f"HS-{ts}"
    safe_summary = redact_secrets(summary.strip())[:180] or "Richiesta assistenza setup"
    safe_details = redact_secrets(details.strip())[:4000]
    safe_reply = redact_secrets(reply_email.strip())[:120]
    to_email = (os.getenv("HYPERSPACE_SUPPORT_EMAIL") or SUPPORT_EMAIL_DEFAULT).strip()

    attached_diag = diagnostics if include_diagnostics else {}
    ticket = {
        "ticket_id": ticket_id,
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "status": "open",
        "category": (category or "setup").strip().lower()[:40],
        "email_to": to_email,
        "reply_email": safe_reply,
        "summary": safe_summary,
        "details": safe_details,
        "diagnostics": attached_diag,
    }
    out_path = tickets_dir / f"{ticket_id}.json"
    out_path.write_text(json.dumps(ticket, indent=2, ensure_ascii=False), encoding="utf-8")

    hw = (diagnostics.get("hardware") or {}) if include_diagnostics else {}
    rt = (diagnostics.get("runtimes") or {}) if include_diagnostics else {}
    active_ports = rt.get("known_active_ports") or {}
    subject = f"[HyperSpace Ticket {ticket_id}] {safe_summary}"
    body_lines = [
        f"Ticket ID: {ticket_id}",
        f"Categoria: {ticket['category']}",
        f"Email utente: {safe_reply or '(non indicata)'}",
        "",
        "Descrizione:",
        safe_details or "(nessun dettaglio aggiuntivo)",
    ]
    if include_diagnostics:
        body_lines.extend([
            "",
            "--- Diagnostica Nodo (redatta, zero segreti) ---",
            f"OS/Arch: {hw.get('os', '?')} ({hw.get('arch', '?')})",
            f"RAM/CPU: {hw.get('ram_total_gb', 0)} GB · {hw.get('cpu_cores', 0)} core",
            f"GPU: {hw.get('gpu_name', '?')} ({hw.get('gpu_backend', '?')})",
            f"Disco libero: {hw.get('disk_free_gb', 0)} GB",
            f"Porte AI attive: {json.dumps(active_ports, ensure_ascii=False)}",
        ])
    email_body = "\n".join(body_lines)

    sent_ok, smtp_msg = _send_ticket_smtp(to_email, subject, email_body, reply_to=safe_reply)
    mailto_url = (
        f"mailto:{urllib.parse.quote(to_email)}"
        f"?subject={urllib.parse.quote(subject)}"
        f"&body={urllib.parse.quote(email_body[:1600])}"
    )

    return {
        "ok": True,
        "ticket_id": ticket_id,
        "path": str(out_path),
        "email_to": to_email,
        "email_sent": sent_ok,
        "email_method": "smtp" if sent_ok else "mailto_fallback",
        "email_note": "Email inviata via SMTP." if sent_ok else (
            "Client email pronto per inviare a info@zerozerocomputer.it (SMTP locale non configurato)."
            if smtp_msg == "smtp_not_configured"
            else f"Invio SMTP fallito ({smtp_msg}): usa il client email precompilato."
        ),
        "mailto_url": mailto_url,
        "email_body": email_body,
        "ticket": ticket,
    }
