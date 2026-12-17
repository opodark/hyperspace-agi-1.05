#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""HyperSpace Live Tailscale Mesh Trace Benchmark (Experiment 3 for Paper).

Measures real-world control-plane health latency, Strata model-discovery latency,
and real parallel dual-engine inference throughput (ASUS RTX 5060 vs HP OMEN 16)
over the live Tailscale overlay network.

Outputs:
  - data/reports/live_mesh_trace_latest.json
  - data/reports/live_mesh_trace_latest.md
"""
from __future__ import annotations

import concurrent.futures
import datetime
import json
import os
import statistics
import time
import urllib.request
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[1]
OUT_JSON = ROOT / "data" / "reports" / "live_mesh_trace_latest.json"
OUT_MD = ROOT / "data" / "reports" / "live_mesh_trace_latest.md"


def _pct(vals: List[float], p: float) -> float:
    if not vals:
        return 0.0
    s = sorted(vals)
    idx = min(len(s) - 1, max(0, int(round((p / 100.0) * (len(s) - 1)))))
    return round(s[idx], 2)


def _probe_get(url: str, n: int = 10, timeout_s: float = 4.0) -> Dict[str, Any]:
    latencies: List[float] = []
    ok = 0
    last_body: Any = None
    for _ in range(n):
        t0 = time.perf_counter()
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "HyperSpace-PaperBench/1.05"})
            with urllib.request.urlopen(req, timeout=timeout_s) as resp:
                raw = resp.read().decode("utf-8", errors="ignore")
                if 200 <= getattr(resp, "status", 200) < 300:
                    ok += 1
                    latencies.append((time.perf_counter() - t0) * 1000.0)
                    try:
                        last_body = json.loads(raw)
                    except Exception:
                        last_body = raw[:120]
        except Exception:
            pass
    return {
        "url": url,
        "probes": n,
        "ok": ok,
        "availability_pct": round(100.0 * ok / n, 1),
        "p50_ms": _pct(latencies, 50),
        "p95_ms": _pct(latencies, 95),
        "mean_ms": round(statistics.mean(latencies), 2) if latencies else 0.0,
        "sample": last_body if isinstance(last_body, dict) else None,
    }


def _strata_loaded_model(base_url: str) -> str:
    try:
        with urllib.request.urlopen(f"{base_url}/v1/models", timeout=5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        models = data.get("data") or []
        if models and isinstance(models[0], dict) and models[0].get("id"):
            return str(models[0]["id"])
    except Exception:
        pass
    return ""


def _run_short_inference(name: str, base_url: str, prompt: str, max_tokens: int = 96) -> Dict[str, Any]:
    model = _strata_loaded_model(base_url)
    if not model:
        return {"node": name, "url": base_url, "status": "unreachable", "elapsed_s": 0.0, "tok_s": 0.0}
    payload = json.dumps({
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "stream": False,
        "think": False,
        "max_tokens": max_tokens,
        "temperature": 0.1,
    }).encode("utf-8")
    req = urllib.request.Request(
        f"{base_url}/v1/chat/completions",
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=180) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        elapsed = round(time.perf_counter() - t0, 2)
        usage = data.get("usage") or {}
        timings = data.get("timings") or {}
        comp_tok = int(usage.get("completion_tokens") or 0)
        tok_s = round(float(timings.get("predicted_per_second") or 0.0), 2)
        if not tok_s and comp_tok and elapsed > 0:
            tok_s = round(comp_tok / elapsed, 2)
        return {
            "node": name,
            "url": base_url,
            "model": model,
            "status": "ok",
            "elapsed_s": elapsed,
            "completion_tokens": comp_tok,
            "tok_s": tok_s,
        }
    except Exception as exc:
        return {
            "node": name,
            "url": base_url,
            "model": model,
            "status": "error",
            "error": str(exc)[:160],
            "elapsed_s": round(time.perf_counter() - t0, 2),
            "tok_s": 0.0,
        }


def main() -> int:
    mac_cp = os.getenv("MAC_CP_URL", "http://127.0.0.1:8085").rstrip("/")
    asus_cp = os.getenv("ASUS_CP_URL", "http://100.64.31.18:8085").rstrip("/")
    asus_strata = os.getenv("ASUS_STRATA_URL", "http://100.64.31.18:47832").rstrip("/")
    omen_strata = os.getenv("OMEN_STRATA_URL", "http://100.104.238.125:47832").rstrip("/")

    probes = {
        "mac_cp_health": _probe_get(f"{mac_cp}/health", n=10),
        "asus_cp_health": _probe_get(f"{asus_cp}/health", n=10),
        "asus_strata_models": _probe_get(f"{asus_strata}/v1/models", n=10),
        "omen_strata_models": _probe_get(f"{omen_strata}/v1/models", n=10),
    }

    prompt_a = "Write a concise 5-line Python function implementing exponential pheromone decay s0 * exp(-rate * dt) with docstring."
    prompt_b = "Write a concise 5-line Python function implementing Lamport vector clock merge(a, b) with docstring."

    t_par0 = time.perf_counter()
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        f_asus = pool.submit(_run_short_inference, "ASUS-RTX5060", asus_strata, prompt_a, 96)
        f_omen = pool.submit(_run_short_inference, "OMEN-16", omen_strata, prompt_b, 96)
        res_asus = f_asus.result()
        res_omen = f_omen.result()
    wall_parallel_s = round(time.perf_counter() - t_par0, 2)
    seq_est_s = round(res_asus["elapsed_s"] + res_omen["elapsed_s"], 2)
    speedup = round(seq_est_s / wall_parallel_s, 2) if wall_parallel_s > 0 and res_asus["status"] == "ok" and res_omen["status"] == "ok" else 1.0

    report = {
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "probes": probes,
        "dual_engine_parallel": {
            "asus": res_asus,
            "omen": res_omen,
            "wall_parallel_s": wall_parallel_s,
            "sequential_sum_s": seq_est_s,
            "parallel_speedup_x": speedup,
        },
    }

    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(report, indent=2), encoding="utf-8")

    md_lines = [
        "# HyperSpace Live Tailscale Mesh Trace (Experiment 3)",
        "",
        f"Generated: `{report['generated_at']}`",
        "",
        "## Control Plane & Strata Endpoint Probes (10 probes each)",
        "",
        "| Endpoint | Availability | p50 (ms) | p95 (ms) | Mean (ms) |",
        "|---|---:|---:|---:|---:|",
    ]
    for label, key in (
        ("Mac Primary CP (`/health`)", "mac_cp_health"),
        ("ASUS Standby CP (`/health`)", "asus_cp_health"),
        ("ASUS Strata (`/v1/models`)", "asus_strata_models"),
        ("OMEN Strata (`/v1/models`)", "omen_strata_models"),
    ):
        p = probes[key]
        md_lines.append(f"| {label} | {p['availability_pct']}% ({p['ok']}/{p['probes']}) | {p['p50_ms']} | {p['p95_ms']} | {p['mean_ms']} |")

    md_lines += [
        "",
        "## Parallel Dual-Engine Inference (Simultaneous ASUS + OMEN, `max_tokens=96`)",
        "",
        "| Node | Model | Status | Elapsed (s) | Completion Tokens | Throughput (tok/s) |",
        "|---|---|---|---:|---:|---:|",
        f"| **ASUS RTX 5060** | `{res_asus.get('model','')}` | {res_asus['status']} | {res_asus['elapsed_s']} | {res_asus.get('completion_tokens',0)} | {res_asus['tok_s']} |",
        f"| **HP OMEN 16** | `{res_omen.get('model','')}` | {res_omen['status']} | {res_omen['elapsed_s']} | {res_omen.get('completion_tokens',0)} | {res_omen['tok_s']} |",
        "",
        f"- **Parallel Wall-Clock Time:** `{wall_parallel_s}s` vs. Sequential Sum `{seq_est_s}s` → **Speedup: `{speedup}x`**",
        "",
    ]
    md = "\n".join(md_lines)
    OUT_MD.write_text(md, encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
