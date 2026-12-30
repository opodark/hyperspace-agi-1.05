#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Strumento diagnostico e operativo CLI per il cluster 3-nodi HyperSpace
(`mac-m5`, `hpomen`, `asus`) via HTTP + OpenSSH.

Perimetro di sicurezza (Regola 4 e Regola 6 `AGENTS.md`):
- Sola lettura di default (`status`, `probe`).
- Le azioni mutanti (`restart-router`) sono dry-run salvo opzione esplicita `--apply`.
- Zero lettura o stampa di file `.env`, variabili d'ambiente sensibili o token.
- Tutte le sonde SSH sono rigorosamente in allowlist (nessuna interpolazione libera di comandi).

Uso:
  .venv/bin/python scripts/diagnostics/mesh_cluster_ctl.py status [--json]
  .venv/bin/python scripts/diagnostics/mesh_cluster_ctl.py probe --node hpomen --kind gpu [--json]
  .venv/bin/python scripts/diagnostics/mesh_cluster_ctl.py restart-router --node hpomen [--apply]
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import subprocess
import sys
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class RemoteNode:
    name: str
    ssh_target: str
    ip: str
    router_url: str
    engine_url: str
    win_repo: str = r"C:\Users\opoda\hyperspace-agi-1.05"


REMOTE_NODES: Dict[str, RemoteNode] = {
    "hpomen": RemoteNode(
        name="hpomen",
        ssh_target="opoda@100.104.238.125",
        ip="100.104.238.125",
        router_url="http://100.104.238.125:8889",
        engine_url="http://100.104.238.125:8888",
    ),
    "asus": RemoteNode(
        name="asus",
        ssh_target="opoda@100.64.31.18",
        ip="100.64.31.18",
        router_url="http://100.64.31.18:8889",
        engine_url="http://100.64.31.18:47832",
    ),
}

ALLOWED_PROBE_KINDS = ("gpu", "router", "disk", "git", "lop3")

LOCAL_CP_URL = "http://127.0.0.1:8085"
LOCAL_OLLAMA_URL = "http://127.0.0.1:11434"


def parse_nvidia_smi_csv(raw: str) -> Dict[str, Any]:
    """Parsa una riga CSV `name,memory.used,memory.total,utilization.gpu,temperature.gpu`."""
    line = (raw or "").strip().splitlines()[0].strip() if (raw or "").strip() else ""
    if not line:
        return {"ok": False, "error": "empty nvidia-smi output"}
    parts = [p.strip() for p in line.split(",")]
    if len(parts) < 4:
        return {"ok": False, "error": f"unexpected nvidia-smi csv: {line[:120]}"}
    try:
        mem_used = int(float(parts[1]))
        mem_total = int(float(parts[2]))
        util = int(float(parts[3]))
        temp = int(float(parts[4])) if len(parts) >= 5 else None
    except ValueError as exc:
        return {"ok": False, "error": f"invalid numeric field: {exc}"}
    return {
        "ok": True,
        "name": parts[0],
        "memory_used_mib": mem_used,
        "memory_total_mib": mem_total,
        "utilization_gpu_pct": util,
        "temperature_c": temp,
    }


def _http_get_json(url: str, timeout: float = 4.0) -> Tuple[bool, Any]:
    try:
        req = urllib.request.Request(url, headers={"Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status != 200:
                return False, f"HTTP {resp.status}"
            return True, json.loads(resp.read().decode("utf-8", errors="replace"))
    except Exception as exc:
        return False, str(exc)


def _run_ssh(ssh_target: str, remote_cmd: str, *, stdin_bytes: Optional[bytes] = None, timeout: float = 8.0) -> Tuple[int, str, str]:
    cmd = [
        "ssh",
        "-o", "BatchMode=yes",
        "-o", "ConnectTimeout=4",
        ssh_target,
        remote_cmd,
    ]
    try:
        proc = subprocess.run(
            cmd,
            input=stdin_bytes,
            capture_output=True,
            timeout=timeout,
            check=False,
        )
        return (
            int(proc.returncode),
            (proc.stdout or b"").decode("utf-8", errors="replace").strip(),
            (proc.stderr or b"").decode("utf-8", errors="replace").strip(),
        )
    except subprocess.TimeoutExpired:
        return 124, "", f"ssh timeout after {timeout}s"
    except Exception as exc:
        return 1, "", str(exc)


def build_probe_command(node_name: str, kind: str) -> Tuple[RemoteNode, str]:
    """Valida nodo e sonda contro l'allowlist; rifiuta qualsiasi input arbitrario."""
    nkey = str(node_name or "").strip().lower()
    pkey = str(kind or "").strip().lower()
    if nkey not in REMOTE_NODES:
        raise ValueError(f"Unsupported node '{node_name}'. Allowed: {', '.join(sorted(REMOTE_NODES))}")
    if pkey not in ALLOWED_PROBE_KINDS:
        raise ValueError(f"Unsupported probe kind '{kind}'. Allowed: {', '.join(ALLOWED_PROBE_KINDS)}")
    node = REMOTE_NODES[nkey]
    if pkey == "gpu":
        cmd = "nvidia-smi --query-gpu=name,memory.used,memory.total,utilization.gpu,temperature.gpu --format=csv,noheader,nounits"
    elif pkey == "router":
        cmd = "powershell -NoProfile -Command \"(Invoke-WebRequest -UseBasicParsing -TimeoutSec 3 http://127.0.0.1:8889/health).Content\""
    elif pkey == "disk":
        cmd = "powershell -NoProfile -Command \"Get-PSDrive C | Select-Object Name,@{N='UsedGB';E={[math]::Round($_.Used/1GB,1)}},@{N='FreeGB';E={[math]::Round($_.Free/1GB,1)}} | ConvertTo-Json -Compress\""
    elif pkey == "lop3":
        cmd = "powershell -NoProfile -Command \"(Invoke-WebRequest -UseBasicParsing -TimeoutSec 3 http://127.0.0.1:8889/v1/lop3/health).Content\""
    else:  # git
        cmd = f'git -C "{node.win_repo}" rev-parse --short HEAD'
    return node, cmd


def probe_remote_node(node_name: str, kind: str) -> Dict[str, Any]:
    node, cmd = build_probe_command(node_name, kind)
    t0 = time.monotonic()
    rc, out, err = _run_ssh(node.ssh_target, cmd, timeout=8.0)
    elapsed_ms = round((time.monotonic() - t0) * 1000.0, 1)
    result: Dict[str, Any] = {
        "node": node.name,
        "kind": kind,
        "ok": rc == 0,
        "rc": rc,
        "latency_ms": elapsed_ms,
    }
    if rc != 0:
        result["error"] = err or out or f"ssh rc={rc}"
        return result
    if kind == "gpu":
        result["gpu"] = parse_nvidia_smi_csv(out)
        result["ok"] = bool(result["gpu"].get("ok"))
    elif kind in ("router", "disk", "lop3"):
        try:
            parsed = json.loads(out)
            # Redigi eventuali chiavi sensibili in modo difensivo.
            if isinstance(parsed, dict):
                parsed.pop("api_key", None)
                parsed.pop("token", None)
            result["data"] = parsed
        except Exception:
            result["raw"] = out[:500]
    else:
        result["git_head"] = out.splitlines()[0].strip() if out else ""
    return result


def collect_local_mac_status() -> Dict[str, Any]:
    cp_ok, cp_health = _http_get_json(f"{LOCAL_CP_URL}/health", timeout=3.0)
    sim_ok, sim_data = _http_get_json(f"{LOCAL_CP_URL}/missions/sim", timeout=3.0)
    ol_ok, ol_data = _http_get_json(f"{LOCAL_OLLAMA_URL}/api/tags", timeout=3.0)
    models = []
    if ol_ok and isinstance(ol_data, dict):
        models = [str(m.get("name")) for m in (ol_data.get("models") or []) if isinstance(m, dict) and m.get("name")]
    load = os.getloadavg() if hasattr(os, "getloadavg") else (0.0, 0.0, 0.0)
    return {
        "node": "mac-m5",
        "role": "control-plane",
        "cp_ok": cp_ok,
        "cp_url": LOCAL_CP_URL,
        "cp_version": cp_health.get("version") if (cp_ok and isinstance(cp_health, dict)) else None,
        "sim_stats": sim_data.get("stats") if (sim_ok and isinstance(sim_data, dict)) else None,
        "ollama_ok": ol_ok,
        "models": models,
        "load_avg_1m": round(load[0], 2),
    }


def collect_remote_status(node: RemoteNode) -> Dict[str, Any]:
    router_ok, router_data = _http_get_json(f"{node.router_url}/health", timeout=4.0)
    models: List[str] = []
    upstream_count = 0
    if router_ok and isinstance(router_data, dict):
        upstream_count = int(router_data.get("upstream_count") or 0)
        for up in router_data.get("upstreams") or []:
            if isinstance(up, dict):
                models.extend(str(m) for m in (up.get("models") or []))
    lop3_ok, lop3_data = _http_get_json(f"{node.router_url}/v1/lop3/health", timeout=1.5)
    gpu_probe = probe_remote_node(node.name, "gpu")
    git_probe = probe_remote_node(node.name, "git")
    return {
        "node": node.name,
        "ip": node.ip,
        "role": "gpu-worker",
        "router_ok": router_ok,
        "router_url": node.router_url,
        "upstream_count": upstream_count,
        "models": sorted(set(models)),
        "lop3_guard": lop3_data if (lop3_ok and isinstance(lop3_data, dict)) else None,
        "ssh_ok": bool(gpu_probe.get("ok") or git_probe.get("ok")),
        "gpu": gpu_probe.get("gpu") if gpu_probe.get("ok") else None,
        "git_head": git_probe.get("git_head") if git_probe.get("ok") else None,
        "ssh_error": None if gpu_probe.get("ok") else gpu_probe.get("error"),
    }


def collect_cluster_status() -> Dict[str, Any]:
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        f_mac = pool.submit(collect_local_mac_status)
        f_omen = pool.submit(collect_remote_status, REMOTE_NODES["hpomen"])
        f_asus = pool.submit(collect_remote_status, REMOTE_NODES["asus"])
        nodes = [f_mac.result(), f_omen.result(), f_asus.result()]
    return {
        "ok": True,
        "ts_epoch": round(time.time(), 2),
        "nodes": nodes,
    }


def _run_scp(local_path: Path, remote_spec: str, *, timeout: float = 20.0) -> Tuple[int, str, str]:
    cmd = [
        "scp",
        "-o", "BatchMode=yes",
        "-o", "ConnectTimeout=5",
        str(local_path),
        remote_spec,
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, timeout=timeout, check=False)
        return (
            int(proc.returncode),
            (proc.stdout or b"").decode("utf-8", errors="replace").strip(),
            (proc.stderr or b"").decode("utf-8", errors="replace").strip(),
        )
    except subprocess.TimeoutExpired:
        return 124, "", f"scp timeout after {timeout}s"
    except Exception as exc:
        return 1, "", str(exc)


def restart_router(
    node_arg: str,
    *,
    apply: bool = False,
    ssh_runner: Optional[Callable[..., Tuple[int, str, str]]] = None,
    scp_runner: Optional[Callable[..., Tuple[int, str, str]]] = None,
    http_getter: Optional[Callable[..., Tuple[bool, Any]]] = None,
) -> Dict[str, Any]:
    """Riavvia `node_v1_router.py` sui nodi Windows (dry-run senza `--apply`)."""
    nkey = str(node_arg or "").strip().lower()
    if nkey == "all":
        targets = [REMOTE_NODES["hpomen"], REMOTE_NODES["asus"]]
    elif nkey in REMOTE_NODES:
        targets = [REMOTE_NODES[nkey]]
    else:
        raise ValueError(f"Unsupported node '{node_arg}'. Allowed: hpomen, asus, all")

    router_src = REPO_ROOT / "scripts" / "node_v1_router.py"
    if not apply:
        return {
            "ok": True,
            "mutated": False,
            "dry_run": True,
            "message": "Dry-run: passa --apply per sincronizzare e riavviare il router.",
            "targets": [
                {
                    "node": n.name,
                    "ssh_target": n.ssh_target,
                    "dest": f"{n.win_repo}\\scripts\\node_v1_router.py",
                    "health_url": f"{n.router_url}/health",
                }
                for n in targets
            ],
        }

    if not router_src.is_file():
        return {"ok": False, "mutated": False, "error": f"Missing {router_src}"}

    run_ssh = ssh_runner or _run_ssh
    run_scp = scp_runner or _run_scp
    get_json = http_getter or _http_get_json
    registry_url = os.getenv("HYPERSPACE_REGISTRY_URL", "http://100.81.234.102:8086").strip()
    results = []
    all_ok = True

    for node in targets:
        remote_spec = f"{node.ssh_target}:hyperspace-agi-1.05/scripts/node_v1_router.py"
        rc_up, out_up, err_up = run_scp(router_src, remote_spec, timeout=20.0)
        if rc_up != 0:
            all_ok = False
            results.append({"node": node.name, "ok": False, "stage": "upload", "error": err_up or out_up})
            continue

        # Termina eventuale listener su :8889 e riavvia WMI-detached (sopravvive alla chiusura SSH).
        router_args = (
            f"scripts\\node_v1_router.py --host 0.0.0.0 --port 8889 "
            f"--public-host {node.ip} --registry-url {registry_url} --heartbeat-interval 25"
        )
        restart_cmd = (
            f"powershell -NoProfile -Command \""
            f"$c = Get-NetTCPConnection -LocalPort 8889 -State Listen -ErrorAction SilentlyContinue; "
            f"if ($c) {{ Stop-Process -Id $c.OwningProcess -Force -ErrorAction SilentlyContinue }}; "
            f"Start-Sleep -Seconds 1; "
            f"$py = (Get-Command python).Source; "
            f"Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{{ "
            f"CommandLine = \\\"$py {node.win_repo}\\{router_args}\\\"; "
            f"CurrentDirectory = '{node.win_repo}' }} | Out-Null\""
        )
        rc_rs, out_rs, err_rs = run_ssh(node.ssh_target, restart_cmd, timeout=15.0)
        if rc_rs != 0:
            all_ok = False
            results.append({"node": node.name, "ok": False, "stage": "restart", "error": err_rs or out_rs})
            continue

        time.sleep(2.5)
        h_ok, h_data = get_json(f"{node.router_url}/health", timeout=4.0)
        if not h_ok:
            all_ok = False
        results.append({
            "node": node.name,
            "ok": h_ok,
            "stage": "health",
            "upstream_count": h_data.get("upstream_count") if (h_ok and isinstance(h_data, dict)) else 0,
            "error": None if h_ok else str(h_data),
        })

    return {"ok": all_ok, "mutated": True, "dry_run": False, "results": results}


def sync_git(
    node_arg: str,
    *,
    apply: bool = False,
    ssh_runner: Optional[Callable[..., Tuple[int, str, str]]] = None,
) -> Dict[str, Any]:
    """Allinea via `git pull --ff-only` i nodi Windows (dry-run senza `--apply`)."""
    nkey = str(node_arg or "").strip().lower()
    if nkey == "all":
        targets = [REMOTE_NODES["hpomen"], REMOTE_NODES["asus"]]
    elif nkey in REMOTE_NODES:
        targets = [REMOTE_NODES[nkey]]
    else:
        raise ValueError(f"Unsupported node '{node_arg}'. Allowed: hpomen, asus, all")

    if not apply:
        return {
            "ok": True,
            "mutated": False,
            "dry_run": True,
            "message": "Dry-run: passa --apply per eseguire git pull --ff-only.",
            "targets": [{"node": n.name, "win_repo": n.win_repo} for n in targets],
        }

    run_ssh = ssh_runner or _run_ssh
    results = []
    all_ok = True
    for node in targets:
        rc_b, before_head, err_b = run_ssh(node.ssh_target, f'git -C "{node.win_repo}" rev-parse --short HEAD', timeout=10.0)
        if rc_b != 0:
            all_ok = False
            results.append({"node": node.name, "ok": False, "stage": "rev-parse", "error": err_b or before_head})
            continue
        # Ripristina solo node_v1_router.py se modificato localmente da un scp precedente.
        run_ssh(node.ssh_target, f'git -C "{node.win_repo}" checkout -- scripts/node_v1_router.py', timeout=10.0)
        rc_p, out_p, err_p = run_ssh(node.ssh_target, f'git -C "{node.win_repo}" pull --ff-only', timeout=25.0)
        rc_a, after_head, _ = run_ssh(node.ssh_target, f'git -C "{node.win_repo}" rev-parse --short HEAD', timeout=10.0)
        ok = (rc_p == 0 and rc_a == 0)
        if not ok:
            all_ok = False
        results.append({
            "node": node.name,
            "ok": ok,
            "before_head": before_head.strip(),
            "after_head": after_head.strip(),
            "output": (out_p or err_p)[:300],
        })
    return {"ok": all_ok, "mutated": True, "dry_run": False, "results": results}


def _print_status_table(report: Dict[str, Any]) -> None:
    print("HyperSpace 3-Node Cluster Status")
    print("-" * 72)
    for n in report.get("nodes", []):
        name = n.get("node")
        if name == "mac-m5":
            cp_s = "OK" if n.get("cp_ok") else "DOWN"
            ol_s = "OK" if n.get("ollama_ok") else "DOWN"
            models = ", ".join(n.get("models") or []) or "-"
            print(f"[mac-m5] CP={cp_s} Ollama={ol_s} load1m={n.get('load_avg_1m')} models=[{models}]")
        else:
            r_s = "OK" if n.get("router_ok") else "DOWN"
            s_s = "OK" if n.get("ssh_ok") else "DOWN"
            gpu = n.get("gpu") or {}
            gpu_s = (
                f"{gpu.get('name')} {gpu.get('memory_used_mib')}/{gpu.get('memory_total_mib')} MiB "
                f"util={gpu.get('utilization_gpu_pct')}% temp={gpu.get('temperature_c')}C"
                if gpu.get("ok")
                else "n/a"
            )
            models = ", ".join(n.get("models") or []) or "-"
            lop3_tag = " [LOP3=OK 0B]" if (n.get("lop3_guard") or {}).get("ok") else ""
            print(f"[{name}] SSH={s_s} Router={r_s}{lop3_tag} git={n.get('git_head') or '-'} | {gpu_s} | models=[{models}]")


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="HyperSpace 3-node SSH+HTTP diagnostic & operations CLI (read-only by default)."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_status = sub.add_parser("status", help="Inspect Mac M5, HPOMEN, and ASUS in parallel.")
    p_status.add_argument("--json", action="store_true", help="Print JSON output.")

    p_probe = sub.add_parser("probe", help="Run an allowlisted read-only SSH probe on a Windows node.")
    p_probe.add_argument("--node", required=True, choices=sorted(REMOTE_NODES))
    p_probe.add_argument("--kind", required=True, choices=ALLOWED_PROBE_KINDS)
    p_probe.add_argument("--json", action="store_true", help="Print JSON output.")

    p_rs = sub.add_parser("restart-router", help="Sync & restart node_v1_router.py (dry-run unless --apply).")
    p_rs.add_argument("--node", required=True, choices=["hpomen", "asus", "all"])
    p_rs.add_argument("--apply", action="store_true", help="Execute mutation (otherwise dry-run).")
    p_rs.add_argument("--json", action="store_true", help="Print JSON output.")

    p_sg = sub.add_parser("sync-git", help="Fast-forward Windows nodes via git pull --ff-only (dry-run unless --apply).")
    p_sg.add_argument("--node", required=True, choices=["hpomen", "asus", "all"])
    p_sg.add_argument("--apply", action="store_true", help="Execute mutation (otherwise dry-run).")
    p_sg.add_argument("--json", action="store_true", help="Print JSON output.")

    args = parser.parse_args(argv)
    if args.command == "status":
        rep = collect_cluster_status()
        if args.json:
            print(json.dumps(rep, indent=2))
        else:
            _print_status_table(rep)
        return 0
    if args.command == "probe":
        rep = probe_remote_node(args.node, args.kind)
        print(json.dumps(rep, indent=2))
        return 0 if rep.get("ok") else 1
    if args.command == "restart-router":
        rep = restart_router(args.node, apply=args.apply)
        print(json.dumps(rep, indent=2))
        return 0 if rep.get("ok") else 1
    if args.command == "sync-git":
        rep = sync_git(args.node, apply=args.apply)
        print(json.dumps(rep, indent=2))
        return 0 if rep.get("ok") else 1
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
