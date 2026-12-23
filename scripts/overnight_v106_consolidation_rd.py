#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""HyperSpace v1.06 Overnight Consolidation R&D (Read-Only Repo Audit + Blueprint Synthesis).

Produces concrete, reviewable morning artifacts in `data/reports/v106_overnight_rd/`:
  - v106_audit_metrics.json      (real file counts, LOC, targeted pytest metrics)
  - keep_manifest.json           (exact verified file paths for the clean v1.06 repo)
  - V106_CONSOLIDATION_REPORT.md (executive consolidation plan synthesized via OMEN Gemma 4 26B)

Never modifies repository source code, never commits/pushes, never reads or prints secrets.
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "data" / "reports" / "v106_overnight_rd"
LOG_FILE = OUT_DIR / "run.log"
OMEN_GEMMA_BASE = "http://100.104.238.125:8889"
MAC_OLLAMA = "http://127.0.0.1:11434/api/chat"

PILLARS: Dict[str, List[str]] = {
    "onboarding_native": [
        "onboarding",
        "installer",
        "hostctl",
        "scripts/start-hub-native.sh",
        "scripts/start-hub-native.ps1",
        "docs/universal-node-installer.md",
    ],
    "office_tools": [
        "vendor/officecli",
        "vendor/anydoc",
        "shared/webui_custom_tools",
    ],
    "connectors": [
        "control-plane/connectors",
        "config/hermes-agent.config.yaml.example",
        "scripts/configure_hermes_agent.ps1",
        "scripts/diagnostics/hermes_mcp_probe.py",
        "scripts/youtube_publish_queue.py",
        "docs/hermes.md",
        "docs/youtube-publishing.md",
    ],
    "audio_image_studio": [
        "integrations/ace_step",
        "integrations/comfyui",
        "scripts/embed_comfy_covers.py",
        "scripts/render_vinyl_youtube_batch.py",
        "scripts/render_hamlet_top_spectrum.py",
        "scripts/build_radio_manifest.py",
        "public-site/radio",
    ],
}

SAFE_TESTS = [
    "tests/test_onboarding_copilot.py",
    "tests/test_ace_step_integration.py",
]


def _log(msg: str) -> None:
    line = f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    print(line, flush=True)


def _scan_pillar(paths: List[str]) -> Dict[str, Any]:
    files: List[str] = []
    total_loc = 0
    for rel in paths:
        p = ROOT / rel
        if p.is_file():
            files.append(rel)
            if p.suffix.lower() in {".py", ".sh", ".ps1", ".html", ".js", ".md", ".yaml", ".yml", ".json"}:
                try:
                    total_loc += len(p.read_text(encoding="utf-8", errors="ignore").splitlines())
                except OSError:
                    pass
        elif p.is_dir():
            for child in sorted(p.rglob("*")):
                if any(part in {"__pycache__", "dist", "build", ".venv", "node_modules"} for part in child.parts):
                    continue
                if child.is_file():
                    crel = str(child.relative_to(ROOT))
                    files.append(crel)
                    if child.suffix.lower() in {".py", ".sh", ".ps1", ".html", ".js", ".md", ".yaml", ".yml", ".json"}:
                        try:
                            total_loc += len(child.read_text(encoding="utf-8", errors="ignore").splitlines())
                        except OSError:
                            pass
    return {"file_count": len(files), "total_loc": total_loc, "sample_files": files[:30], "all_files": files}


def _run_targeted_tests() -> Dict[str, Any]:
    py = ROOT / ".venv" / "bin" / "python"
    exe = str(py) if py.exists() else sys.executable
    results: Dict[str, Any] = {}
    for test_rel in SAFE_TESTS:
        tp = ROOT / test_rel
        if not tp.exists():
            results[test_rel] = {"skipped": True, "reason": "file not found"}
            continue
        t0 = time.monotonic()
        proc = subprocess.run(
            [exe, "-m", "pytest", test_rel, "-q"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        dt = round(time.monotonic() - t0, 2)
        results[test_rel] = {
            "ok": proc.returncode == 0,
            "returncode": proc.returncode,
            "duration_s": dt,
            "summary": (proc.stdout or proc.stderr or "").strip().splitlines()[-1:] or [""],
        }
    return results


def _call_llm(prompt: str) -> tuple[str, str]:
    # 1. Primary: OMEN Gemma 4 26B (:8889)
    try:
        m = json.loads(urllib.request.urlopen(OMEN_GEMMA_BASE + "/v1/models", timeout=5).read())["data"][0]["id"]
        payload = json.dumps({
            "model": m,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": 1800,
            "temperature": 0.3,
            "chat_template_kwargs": {"enable_thinking": False},
            "stream": False,
        }).encode("utf-8")
        req = urllib.request.Request(
            OMEN_GEMMA_BASE + "/v1/chat/completions",
            data=payload,
            headers={"Content-Type": "application/json"},
        )
        data = json.loads(urllib.request.urlopen(req, timeout=240).read().decode("utf-8", "replace"))
        txt = str(((data.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
        if len(txt) > 80:
            return "OMEN Gemma 4 26B (:8889)", txt
    except Exception as exc:
        _log(f"[WARN] OMEN Gemma 4 unreachable ({exc}) -> fallback Mac gemma4:12b")

    # 2. Fallback: Mac Ollama gemma4:12b
    payload = json.dumps({
        "model": "gemma4:12b",
        "messages": [{"role": "user", "content": prompt}],
        "think": False,
        "stream": False,
        "options": {"num_predict": 1400, "temperature": 0.3},
    }).encode("utf-8")
    req = urllib.request.Request(MAC_OLLAMA, data=payload, headers={"Content-Type": "application/json"})
    data = json.loads(urllib.request.urlopen(req, timeout=180).read().decode("utf-8", "replace"))
    txt = str((data.get("message") or {}).get("content") or "").strip()
    return "Mac Ollama gemma4:12b (:11434)", txt


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    _log("=== AVVIO V1.06 OVERNIGHT CONSOLIDATION R&D ===")

    metrics: Dict[str, Any] = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "pillars": {},
        "tests": {},
    }
    keep_manifest: Dict[str, List[str]] = {}
    for name, paths in PILLARS.items():
        info = _scan_pillar(paths)
        keep_manifest[name] = info.pop("all_files")
        metrics["pillars"][name] = info
        _log(f"[AUDIT] {name}: {info['file_count']} file, {info['total_loc']} righe")

    metrics["tests"] = _run_targeted_tests()
    for tname, tres in metrics["tests"].items():
        _log(f"[TEST] {tname}: ok={tres.get('ok')} ({tres.get('duration_s')}s) {tres.get('summary')}")

    (OUT_DIR / "v106_audit_metrics.json").write_text(json.dumps(metrics, indent=2, ensure_ascii=False), encoding="utf-8")
    (OUT_DIR / "keep_manifest.json").write_text(json.dumps(keep_manifest, indent=2, ensure_ascii=False), encoding="utf-8")

    # Synthesize 5 focused engineering sections into V106_CONSOLIDATION_REPORT.md
    sections: List[str] = [
        "# HyperSpace v1.06 — Report di Consolidamento Notturno\n",
        f"- **Generato il:** `{metrics['generated_at']}`\n",
        "- **Metriche verificate:** [v106_audit_metrics.json](v106_audit_metrics.json)\n",
        "- **Manifest file da portare in v1.06:** [keep_manifest.json](keep_manifest.json)\n",
        "\n## Risultati Test Mirati\n",
    ]
    for tname, tres in metrics["tests"].items():
        sections.append(f"- `{tname}`: `ok={tres.get('ok')}` ({tres.get('duration_s')}s) — `{tres.get('summary')}`\n")

    prompts = [
        (
            "1. Onboarding Nativo, Micro-LLM Copilot & Packaging (.dmg / .exe)",
            "Analizza questo blocco di HyperSpace v1.06 (Onboarding dockerless + node_copilot.py + ticket redatti + Gemma 4 E2B + build-dmg.sh / build-exe.ps1). "
            "Produci in italiano una scheda operativa concisa con: (a) cosa è già pronto e verificato, (b) 3 gap tecnici concreti da chiudere per la v1.06 pubblica, (c) criteri di accettazione misurabili.\n"
            f"DATI REALI:\n{json.dumps(metrics['pillars']['onboarding_native'], indent=2, ensure_ascii=False)}",
        ),
        (
            "2. Office Tools (officecli, documenti, fogli, presentazioni)",
            "Analizza il pilastro Office Tools per HyperSpace v1.06. Produci in italiano: (a) perimetro minimo pulito da portare nel nuovo repo, (b) 3 gap tecnici o di UX per utenti ufficio, (c) test smoke da includere.\n"
            f"DATI REALI:\n{json.dumps(metrics['pillars']['office_tools'], indent=2, ensure_ascii=False)}",
        ),
        (
            "3. Connettori (MCP, Hermes, YouTube, canali esterni)",
            "Analizza il pilastro Connettori per HyperSpace v1.06. Produci in italiano: (a) contratto unico di configurazione/segreti (zero token nel repo), (b) 3 priorità tecniche per renderli plug-and-play dall'onboarding, (c) checklist di sicurezza.\n"
            f"DATI REALI:\n{json.dumps(metrics['pillars']['connectors'], indent=2, ensure_ascii=False)}",
        ),
        (
            "4. Audio & Image Studio (ACE Music/ACE-Step PyTorch CUDA + ComfyUI + Radio)",
            "Analizza il pilastro Audio & Image Studio per HyperSpace v1.06. Produci in italiano: (a) pipeline pulita testo -> audio -> mastering anti-metallico -> cover ComfyUI -> video/radio/YouTube, (b) 3 miglioramenti concreti (incluso auto-switch CUDA vs CPU), (c) criteri di qualità.\n"
            f"DATI REALI:\n{json.dumps(metrics['pillars']['audio_image_studio'], indent=2, ensure_ascii=False)}",
        ),
        (
            "5. Blueprint Migrazione Pulita a `hyperspace-agi-1.06` (Piano Day-1)",
            "Scrivi in italiano il piano operativo Day-1 per aprire il repository pulito `hyperspace-agi-1.06` archiviando 1.04/1.05: "
            "(a) struttura directory essenziale consigliata, (b) ordine esatto dei primi 5 passi, (c) cosa NON portare assolutamente in v1.06 per evitare rami morti e debito tecnico.\n"
            f"METRICHE TOTALI:\n{json.dumps(metrics['pillars'], indent=2, ensure_ascii=False)}",
        ),
    ]

    for heading, prompt in prompts:
        _log(f"[SYNTH] Elaboro: {heading}...")
        src, body = _call_llm(prompt)
        sections.append(f"\n---\n\n## {heading}\n\n> *Modello: {src}*\n\n{body}\n")
        _log(f"[OK] Sezione completata via {src} ({len(body)} caratteri)")

    report_path = OUT_DIR / "V106_CONSOLIDATION_REPORT.md"
    report_path.write_text("\n".join(sections), encoding="utf-8")
    _log(f"=== REPORT COMPLETO SALVATO: {report_path} ===")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
