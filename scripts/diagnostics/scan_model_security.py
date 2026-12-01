#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Diagnostica di sicurezza modelli GGUF / Chat Template per HyperSpace & OMEN.

Perimetro:
  - Modalita' default (SOLA LETTURA): ispeziona file `.gguf` locali, cartelle di
    modelli (es. ComfyUI / Ollama / LM Studio) o repository Hugging Face remoti
    scaricando solo gli header metadati, senza MAI eseguire il modello ne' il
    suo chat template Jinja2.
  - Azione mutante (`--sanitize-output <percorso>`): richiede opzione esplicita e
    scrive una copia bonificata di un singolo file `.gguf` locale senza toccare
    l'originale.
  - Credenziali: eventuale token Hugging Face letto solo da variabile d'ambiente
    `HF_TOKEN` (mai accettato su riga di comando in chiaro nei report, mai stampato).

Uso:
  .venv/bin/python scripts/diagnostics/scan_model_security.py --doctor
  .venv/bin/python scripts/diagnostics/scan_model_security.py Qwen/Qwen2.5-0.5B-Instruct-GGUF
  .venv/bin/python scripts/diagnostics/scan_model_security.py /percorso/modelli/
  .venv/bin/python scripts/diagnostics/scan_model_security.py modello.gguf --sanitize-output modello.clean.gguf
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VENDOR_GGUF_RADAR_SRC = ROOT / "vendor" / "gguf-radar" / "src"

CANDIDATE_PYTHONS = [
    os.environ.get("HYPERSPACE_GGUF_PYTHON", ""),
    "/Users/opo/Downloads/tiktok_editor/.venv/bin/python",
    str(ROOT / ".venv" / "bin" / "python"),
    sys.executable,
]


def _pick_python() -> str | None:
    """Trova un interprete Python locale che abbia numpy + jinja2 per gguf-radar."""
    for cand in CANDIDATE_PYTHONS:
        if not cand or not Path(cand).exists():
            continue
        res = subprocess.run(
            [cand, "-c", "import numpy, jinja2"],
            capture_output=True,
            text=True,
            timeout=8,
        )
        if res.returncode == 0:
            return cand
    return None


def cmd_doctor() -> int:
    manifest = ROOT / "vendor" / "gguf-radar" / "manifest.json"
    py = _pick_python()
    status = {
        "tool": "scan_model_security",
        "vendor_present": VENDOR_GGUF_RADAR_SRC.is_dir(),
        "manifest_present": manifest.is_file(),
        "runtime_ready": py is not None,
        "python_runtime": py or "missing (serve numpy>=1.24 + jinja2>=3.1)",
        "hf_token_configured": bool(os.environ.get("HF_TOKEN")),
        "mode": "read-only by default (--sanitize-output required for writes)",
    }
    print(json.dumps(status, indent=2))
    return 0 if (status["vendor_present"] and status["runtime_ready"]) else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Scansione statica anti-malware e chat-template poisoning per modelli GGUF/HF."
    )
    parser.add_argument(
        "targets",
        nargs="*",
        help="File .gguf locali, cartelle modelli o repo Hugging Face (es. org/model-GGUF).",
    )
    parser.add_argument(
        "--doctor",
        action="store_true",
        help="Verifica integrita' del motore vendorizzato e delle dipendenze locali.",
    )
    parser.add_argument(
        "--max-files",
        type=int,
        default=0,
        help="Limite opzionale di file GGUF da ispezionare per repo remoto (0 = tutti, necessario per verdetto CLEAN).",
    )
    parser.add_argument(
        "--sanitize-output",
        default="",
        help="AZIONE MUTANTE ESPLICITA: genera una copia bonificata del singolo file .gguf nel percorso indicato.",
    )
    args = parser.parse_args(argv)

    if args.doctor:
        return cmd_doctor()

    if not args.targets:
        parser.error("specificare almeno un target oppure usare --doctor")

    py = _pick_python()
    if not py or not VENDOR_GGUF_RADAR_SRC.is_dir():
        print(
            json.dumps(
                {
                    "ok": False,
                    "error": "Runtime gguf-radar non pronto: esegui con --doctor per dettagli.",
                }
            ),
            file=sys.stderr,
        )
        return 2

    env = {k: v for k, v in os.environ.items()}
    existing_pp = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = (
        f"{VENDOR_GGUF_RADAR_SRC}:{existing_pp}" if existing_pp else str(VENDOR_GGUF_RADAR_SRC)
    )
    if not env.get("SSL_CERT_FILE"):
        try:
            import certifi

            env["SSL_CERT_FILE"] = certifi.where()
        except ImportError:
            pass

    if args.sanitize_output:
        if len(args.targets) != 1 or not Path(args.targets[0]).is_file():
            parser.error("--sanitize-output accetta esattamente un file .gguf locale esistente.")
        out_path = Path(args.sanitize_output).resolve()
        if out_path == Path(args.targets[0]).resolve():
            parser.error("--sanitize-output non puo' sovrascrivere il file sorgente.")
        cmd = [
            py,
            "-m",
            "gguf_radar",
            "sanitize",
            args.targets[0],
            "-o",
            str(out_path),
            "--no-color",
        ]
        res = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=300)
        print(
            json.dumps(
                {
                    "action": "sanitize",
                    "exit_code": res.returncode,
                    "output_file": str(out_path),
                    "exists": out_path.is_file(),
                },
                indent=2,
            )
        )
        return res.returncode

    with tempfile.TemporaryDirectory(prefix="hs_gguf_scan_") as tmp:
        report_json = Path(tmp) / "report.json"
        cmd = [
            py,
            "-m",
            "gguf_radar",
            "scan",
            *args.targets,
            "--json",
            str(report_json),
            "--no-color",
        ]
        if args.max_files > 0:
            cmd.extend(["--max-files", str(args.max_files)])
        if os.environ.get("HF_TOKEN"):
            cmd.extend(["-t", os.environ["HF_TOKEN"]])
        else:
            cmd.append("--no-token")

        res = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=120)
        summary: dict[str, object] = {
            "action": "scan",
            "exit_code": res.returncode,
            "targets": args.targets,
        }
        if report_json.is_file():
            raw = json.loads(report_json.read_text(encoding="utf-8"))
            summary["summary"] = raw.get("summary", {})
            results_clean = []
            for item in raw.get("results", []):
                results_clean.append(
                    {
                        "target": item.get("path") or item.get("target") or item.get("filename"),
                        "verdict": item.get("verdict") or item.get("status"),
                        "findings_count": len(item.get("findings", [])),
                        "findings": [
                            {
                                "rule": f.get("rule_id") or f.get("id") or f.get("category"),
                                "severity": f.get("severity"),
                                "title": f.get("title") or f.get("message"),
                            }
                            for f in item.get("findings", [])[:10]
                        ],
                    }
                )
            summary["results"] = results_clean
        else:
            summary["stdout_tail"] = "\n".join(res.stdout.splitlines()[-15:])
            summary["stderr_tail"] = "\n".join(res.stderr.splitlines()[-10:])
        print(json.dumps(summary, indent=2))
        return res.returncode


if __name__ == "__main__":
    raise SystemExit(main())
