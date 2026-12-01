#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Diagnostica e benchmark di compressione token con Headroom (Apache-2.0).

Perimetro:
  - SOLA LETTURA: misura il tasso di compressione reale di `headroom-ai` su
    output JSON/log di tool HyperSpace e Mission Control senza contattare API
    esterne ne' modificare file di configurazione.
  - Il runtime `headroom-ai` vive isolato in `~/.local/share/hyperspace-tools/headroom-venv`
    per mantenere snello il `.venv` del repository.

Uso:
  .venv/bin/python scripts/diagnostics/headroom_compress_probe.py --doctor
  .venv/bin/python scripts/diagnostics/headroom_compress_probe.py --benchmark
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
from pathlib import Path

DEFAULT_HEADROOM_PYTHON = Path.home() / ".local/share/hyperspace-tools/headroom-venv/bin/python"
DEFAULT_HEADROOM_BIN = Path.home() / ".npm-global/bin/headroom"


def _headroom_python() -> str | None:
    cand = os.environ.get("HYPERSPACE_HEADROOM_PYTHON") or str(DEFAULT_HEADROOM_PYTHON)
    return cand if Path(cand).is_file() else None


def cmd_doctor() -> int:
    py = _headroom_python()
    version = None
    if py:
        res = subprocess.run(
            [py, "-c", "import headroom; print(getattr(headroom, '__version__', 'installed'))"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if res.returncode == 0:
            version = res.stdout.strip()
    report = {
        "tool": "headroom_compress_probe",
        "license": "Apache-2.0",
        "runtime_ready": version is not None,
        "headroom_version": version,
        "isolated_python": py,
        "cli_symlink": str(DEFAULT_HEADROOM_BIN) if DEFAULT_HEADROOM_BIN.exists() else None,
        "mcp_command": f"{DEFAULT_HEADROOM_BIN} mcp",
    }
    print(json.dumps(report, indent=2))
    return 0 if version is not None else 1


def cmd_benchmark() -> int:
    py = _headroom_python()
    if not py:
        print(json.dumps({"ok": False, "error": "Headroom runtime non installato"}), flush=True)
        return 1

    probe_code = """
import json, headroom
from headroom import compress

# Simula un payload JSON di telemetria 00MESH / Mission Control con 120 log ripetitivi e 1 errore critico
items = []
for i in range(120):
    if i == 67:
        items.append({"step": i, "node": "omen-rtx3070", "status": "FATAL", "code": "verification_failed", "detail": "ComfyUI room_042 depth mask mismatch"})
    else:
        items.append({"step": i, "node": "omen-rtx3070", "status": "OK", "latency_ms": 42 + (i % 5), "sector": "settore_04", "worker": "interior_architect"})

messages = [
    {"role": "user", "content": "Analizza i log del nodo OMEN e trova la causa del fallimento."},
    {"role": "assistant", "content": None, "tool_calls": [{"id": "call_1", "type": "function", "function": {"name": "get_mesh_logs", "arguments": "{}"}}]},
    {"role": "tool", "tool_call_id": "call_1", "content": json.dumps({"logs": items})},
]

res = compress(messages, model="gpt-4o")
compressed_str = json.dumps(res.messages)
fatal_preserved = ("verification_failed" in compressed_str) and ("room_042" in compressed_str)
tokens_saved = res.tokens_before - res.tokens_after
savings_pct = round((tokens_saved / max(1, res.tokens_before)) * 100.0, 2)
print(json.dumps({
    "ok": True,
    "tokens_before": res.tokens_before,
    "tokens_after": res.tokens_after,
    "tokens_saved": tokens_saved,
    "savings_percent": savings_pct,
    "fatal_anomaly_preserved": fatal_preserved,
}, indent=2))
"""
    res = subprocess.run([py, "-c", probe_code], capture_output=True, text=True, timeout=30)
    if res.returncode != 0:
        print(json.dumps({"ok": False, "stderr": res.stderr[-600:]}))
        return res.returncode
    print(res.stdout.strip())
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Probe isolato per Headroom token compression.")
    parser.add_argument("--doctor", action="store_true", help="Controlla stato installazione isolata.")
    parser.add_argument("--benchmark", action="store_true", help="Esegue test di compressione reale su log JSON 00MESH.")
    args = parser.parse_args(argv)
    if args.benchmark:
        return cmd_benchmark()
    return cmd_doctor()


if __name__ == "__main__":
    raise SystemExit(main())
