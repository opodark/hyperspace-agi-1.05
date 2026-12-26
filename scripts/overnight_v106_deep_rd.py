#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""HyperSpace v1.06 Deep Overnight R&D — Tri-Node Synthesis (ASUS Qwen4 + OMEN Gemma4 + Mac fallback).

Produces 6 concrete, immediately usable deliverables in `data/reports/v106_overnight_deep_rd/`:
  1. 01_micro_llm_support_qa_it.md     — Q&A & ticket-triage eval set for Gemma 4 E2B Setup Copilot
  2. 02_officecli_v106_spec.md         — Clean v1.06 Office Tools API & smoke-test contract
  3. 03_dynamic_mesh_router_v2_spec.md — Router v2 spec (auth env, heartbeat announce to :8086, Windows service)
  4. 04_audio_studio_v106_pipeline.md  — Unified Audio/Image/Video/Radio pipeline specification
  5. 05_site_v106_qa_audit.md          — Real frontend QA & accessibility audit of public-site/v106/
  6. MORNING_DIGEST.md                 — Single crisp morning executive summary

Read-only toward existing source code. Zero secrets. Zero git mutations.
"""
from __future__ import annotations

import json
import sys
import time
import urllib.request
from pathlib import Path
from typing import List, Tuple

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from shared.sim_memory import ExecutionGatingInterlock, SelfImprovementMemory

OUT_DIR = ROOT / "data" / "reports" / "v106_overnight_deep_rd"
LOG_FILE = OUT_DIR / "run.log"
SIM_FILE = OUT_DIR / "sim_memory.json"

ASUS_STRATA = "http://100.64.31.18:47832"
OMEN_GEMMA = "http://100.104.238.125:8889"
MAC_OLLAMA = "http://127.0.0.1:11434/api/chat"


def _log(msg: str) -> None:
    line = f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    print(line, flush=True)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def _call_openai(base: str, prompt: str, *, max_tokens: int = 3000, temp: float = 0.35, timeout: int = 240) -> str:
    mid = json.loads(urllib.request.urlopen(f"{base}/v1/models", timeout=5).read())["data"][0]["id"]
    payload = json.dumps({
        "model": mid,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": max_tokens,
        "temperature": temp,
        "chat_template_kwargs": {"enable_thinking": False},
        "stream": False,
    }).encode("utf-8")
    req = urllib.request.Request(f"{base}/v1/chat/completions", data=payload, headers={"Content-Type": "application/json"})
    data = json.loads(urllib.request.urlopen(req, timeout=timeout).read().decode("utf-8", "replace"))
    return str(((data.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()


def _call_mac(prompt: str) -> str:
    payload = json.dumps({
        "model": "gemma4:12b",
        "messages": [{"role": "user", "content": prompt}],
        "think": False,
        "stream": False,
        "options": {"num_predict": 2200, "temperature": 0.35},
    }).encode("utf-8")
    req = urllib.request.Request(MAC_OLLAMA, data=payload, headers={"Content-Type": "application/json"})
    data = json.loads(urllib.request.urlopen(req, timeout=180).read().decode("utf-8", "replace"))
    return str((data.get("message") or {}).get("content") or "").strip()


def _ask(role: str, prompt: str) -> Tuple[str, str]:
    order = (
        [("ASUS Strata Qwen4-35B", ASUS_STRATA), ("OMEN Gemma 4 26B", OMEN_GEMMA)]
        if role == "code"
        else [("OMEN Gemma 4 26B", OMEN_GEMMA), ("ASUS Strata Qwen4-35B", ASUS_STRATA)]
    )
    for label, url in order:
        try:
            txt = _call_openai(url, prompt)
            if len(txt) > 120:
                return label, txt
        except Exception as exc:
            _log(f"[WARN] {label} failed ({exc}), trying next...")
    return "Mac gemma4:12b", _call_mac(prompt)


def _site_snapshot() -> str:
    site = ROOT / "public-site" / "v106"
    parts: List[str] = []
    for name in ("index.html", "download.html", "architecture.html", "radio.html", "faq.html", "style.css"):
        fp = site / name
        if fp.exists():
            txt = fp.read_text(encoding="utf-8", errors="ignore")
            parts.append(f"=== {name} ({len(txt)} chars) ===\n{txt[:2500]}")
    return "\n\n".join(parts)


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    sim = SelfImprovementMemory.load(SIM_FILE) if SIM_FILE.exists() else SelfImprovementMemory()
    run_round = max((a.round for p in sim.problems for a in p.attempts), default=0) + 1
    sim_context = sim.render_for_prompt() if sim.problems else ""
    gate = ExecutionGatingInterlock(max_rejections=3)
    _log(
        f"=== AVVIO V1.06 DEEP OVERNIGHT R&D (round={run_round}, "
        f"sim_problems={len(sim.problems)}, ASUS Qwen4 + OMEN Gemma4 + Mac fallback) ==="
    )

    tasks = [
        (
            "01_micro_llm_support_qa_it.md",
            "write",
            "Crea un dataset curato di 20 coppie Q&A + JSON ticket di supporto in italiano per addestrare/valutare "
            "il Micro-LLM Copilot (`Gemma 4 E2B`) dentro l'installer nativo HyperSpace v1.06 (`.dmg`/`.exe`). "
            "Copri casi reali: porta 8889 occupata da portproxy, strata-desktop su porta casuale, binary `.docker` Vulkan invece di CUDA, "
            "macOS Metal vs Docker, Tailscale offline, scelta modello su 8GB/16GB/32GB RAM, apertura ticket con log redatti.",
        ),
        (
            "02_officecli_v106_spec.md",
            "code",
            "Progetta la specifica tecnica pulita (in italiano + snippet Python tipizzati) del modulo `office_tools` "
            "per HyperSpace v1.06 basato su `officecli` (.docx, .xlsx, .pptx) e `anydoc`. "
            "Includi: contratto input/output JSON, validazione `officecli validate`, sandbox dei path, 5 smoke test pytest concreti.",
        ),
        (
            "03_dynamic_mesh_router_v2_spec.md",
            "code",
            "Scrivi la specifica tecnica dettagliata e il piano di implementazione per `node_v1_router.py` v2 in HyperSpace v1.06: "
            "auto-discovery per nome processo (`strata*`, `llama-server*`, `unsloth*`, `ollama*`, `lm-studio*`, `vllm*`), "
            "supporto opzionale `NODE_ROUTER_UPSTREAM_KEY` (mai in chiaro nei log), rewrite `Host` header, "
            "heartbeat automatico verso Registry `:8086` con `models`/`gpu`/`vram`/`latency_ms`, e installazione come Scheduled Task Windows / launchd Mac.",
        ),
        (
            "04_audio_studio_v106_pipeline.md",
            "write",
            "Progetta il documento definitivo della pipeline creativa HyperSpace v1.06 Audio & Image Studio: "
            "testo poetico (Gemma 4 26B) -> sintesi musicale (ACE Music PyTorch CUDA / ACE-Step 1.5 WAV) -> "
            "eventuale stem separation + UniverS3 + AudioSR Basic 48kHz -> mastering analogico anti-metallico -> "
            "copertina ComfyUI -> video vinile/spettro 1080p -> coda YouTube API (5/giorno) + Radio Live Sync.",
        ),
        (
            "05_site_v106_qa_audit.md",
            "code",
            "Esegui una revisione tecnica QA rigorosa (accessibilità, SEO, link relativi, mobile responsiveness, "
            "coerenza design system, sicurezza, performance) su questi estratti reali di `public-site/v106/`. "
            "Fornisci problemi concreti ordinati per priorità (P0/P1/P2) e patch CSS/HTML puntuali:\n\n" + _site_snapshot(),
        ),
    ]

    summary_lines = [
        "# HyperSpace v1.06 — Morning R&D Digest\n",
        f"- **Data avvio:** `{time.strftime('%Y-%m-%d %H:%M:%S')}`\n",
        "- **Deliverables generati:**\n",
    ]

    for fname, role, prompt in tasks:
        _log(f"[TASK] Avvio {fname} (role={role})...")
        full_prompt = f"{sim_context}\n\n---\n\n{prompt}" if sim_context else prompt
        t0 = time.monotonic()
        src, content = _ask(role, full_prompt)
        dt = round(time.monotonic() - t0, 1)
        out_path = OUT_DIR / fname
        out_path.write_text(f"> *Generato da: {src} ({dt}s)*\n\n{content}\n", encoding="utf-8")

        has_err = gate.detect_terminal_error(content)
        deliverable_ok = len(content) > 120 and not has_err
        gate.record_turn(executed_commands=1, had_parse_error=has_err)
        sim.record_attempt(
            root_cause=f"deliverable:{fname}",
            round_num=run_round,
            sample=role,
            accepted=deliverable_ok,
            what=f"Generate {fname} ({len(content)} chars in {dt}s)",
            files=[fname],
            predicted=[fname],
            observed_outcomes={fname: deliverable_ok},
            passed=1 if deliverable_ok else 0,
            total=1,
            domain="overnight_v106_deep_rd",
            benchmark="v106_deliverables",
            policy=src,
        )
        sim.save(SIM_FILE)

        status_tag = "OK" if deliverable_ok else "WARN"
        _log(f"[{status_tag}] {fname} ({len(content)} char in {dt}s via {src})")
        summary_lines.append(
            f"  - [{fname}]({fname}) — `{len(content)} char` in `{dt}s` via **{src}** (`{status_tag}`)\n"
        )

    st = sim.stats()
    summary_lines.append(
        f"\n- **SIM ledger:** `{SIM_FILE.name}` (round `{run_round}`, "
        f"problems=`{st['problems']}`, attempts=`{st['attempts']}`, "
        f"fixed=`{st['fixed_total']}`, missed=`{st['missed_total']}`)\n"
    )
    digest_path = OUT_DIR / "MORNING_DIGEST.md"
    digest_path.write_text("".join(summary_lines), encoding="utf-8")
    _log(f"=== DEEP OVERNIGHT R&D COMPLETATO: {digest_path} ===")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
