#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Build the native HyperSpace R&D Dicembre 2026 Executive Keynote package:
  1. 1920x1080 30fps MP4 (2x supersampled 3840x2160 -> LANCZOS) with Kokoro-82M
     neural Italian narration (`im_nicola`) + sidechain-ducked Neuropulse ambient
     stem mastered to -14 LUFS / -1.5 dBTP.
  2. High-res static plates (`cover_16x9.png`, `plates/slide_01..07.png`,
     `plates/diagram_01..07.png`, `contact_sheet.png`).
  3. Synchronized Italian SRT subtitles + `chapters_manifest.json` (single source
     of truth for the PPTX builder).
  4. Matching 8-slide widescreen 16:9 executive PDF (`docs/hyperspace-rd-dec2026-keynote.pdf`).

Usage:
    /Users/opo/Downloads/tiktok_editor/.venv/bin/python \
        scripts/missions/build_rd_dec2026_keynote.py
"""

from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
import wave
from pathlib import Path
from typing import Dict, List, Tuple

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
OUT_DIR = REPO_ROOT / "data" / "video" / "hyperspace_rd_dec2026"
PLATES_DIR = OUT_DIR / "plates"
WORK_DIR = OUT_DIR / "_work"
PDF_OUT = REPO_ROOT / "docs" / "hyperspace-rd-dec2026-keynote.pdf"

KOKORO_PYTHON = REPO_ROOT / "data" / "kokoro-venv" / "bin" / "python"
KOKORO_MODEL = REPO_ROOT / "data" / "models" / "kokoro" / "kokoro-v1.0.onnx"
KOKORO_VOICES = REPO_ROOT / "data" / "models" / "kokoro" / "voices-v1.0.bin"
BGM_WAV = (
    REPO_ROOT
    / "data"
    / "music"
    / "neuropulse_waves"
    / "neurowave_01_mns_10hz_dark_phaselock.wav"
)
REPO_PYTHON = REPO_ROOT / ".venv" / "bin" / "python"

# Logical 16:9 canvas rendered at S=2 (3840x2160) -> downsampled LANCZOS to 1920x1080
W, H = 1920, 1080
S = 2
FPS = 30
SR = 48000

# Mission Control / 00mesh palette
BG = "#070B18"
BG_RGB = (7, 11, 24)
CARD = "#0D152A"
CARD2 = "#111B36"
LINE = "#263454"
LINE_SOFT = "#1B2742"
TEXT = "#F4F6FF"
SOFT = "#C3CDE6"
MUTED = "#8D9BBD"
CYAN = "#57E6D9"
VIOLET = "#9A7CFF"
OK = "#70E6AA"
AMBER = "#FFCF70"
BAD = "#FF8295"


def hex_rgb(h: str) -> Tuple[int, int, int]:
    h = h.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def hex_rgba(h: str, a: int = 255) -> Tuple[int, int, int, int]:
    r, g, b = hex_rgb(h)
    return (r, g, b, a)


def clamp(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, x))


def ease_out_cubic(x: float) -> float:
    x = clamp(x)
    return 1.0 - (1.0 - x) ** 3


def ease_in_out_cubic(x: float) -> float:
    x = clamp(x)
    return 4 * x * x * x if x < 0.5 else 1 - (-2 * x + 2) ** 3 / 2


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * clamp(t)


CHAPTERS: List[Dict] = [
    {
        "num": "01",
        "id": "mesh",
        "kicker": "INFRASTRUTTURA · 00MESH PRIVATA",
        "title": "Mesh Privata a 3 Nodi",
        "subtitle": "Mac M5, HPOMEN e ASUS coordinati su WireGuard Tailscale senza dipendenza dal cloud.",
        "accent": CYAN,
        "diagram_header": "TOPOLOGIA MESH · HEARTBEAT V2 · COMMIT e7b6a54",
        "kpis": [
            {"label": "NODI ONLINE", "value": "3 / 3", "note": "Mac M5 · HPOMEN · ASUS", "color": OK},
            {"label": "CLOUD TAX", "value": "0 EUR", "note": "100% inferenza locale", "color": CYAN},
            {"label": "STATO FLOTTA", "value": "SYNC OK", "note": "Heartbeat v2 · TTL 300s", "color": VIOLET},
        ],
        "pdf_bullets": [
            "Mac M5 (100.81.234.102): Control Plane :8085, Registry :8086, Ollama :11434.",
            "HPOMEN (100.104.238.125): RTX 3070 sm_86, Router :8889, LOP3=OK (0 B VRAM), Gemma-4-26B.",
            "ASUS (100.64.31.18): RTX 5060, Router :8889, Qwen4-35B-A3B-UD-Q4_K_XL.",
            "Sincronizzazione flotta verificata via SSH/SCP sul commit e7b6a54.",
        ],
        "vo": (
            "Report di ricerca e sviluppo HyperSpace, dicembre 2026. "
            "Tre nodi fisici sincronizzati in mesh privata: Mac M5, HP Omen e ASUS. "
            "Zero dipendenza dal cloud."
        ),
        "caption": "Tre nodi fisici sincronizzati in mesh privata: Mac M5, HPOMEN e ASUS. Zero dipendenza dal cloud.",
    },
    {
        "num": "02",
        "id": "lop3_net",
        "kicker": "SILICIO PURO · 03-LOP3-NET",
        "title": "Rete Neurale nella Cache L1",
        "subtitle": "Compilazione diretta in istruzioni booleane LOP3.LUT su RTX 3070 sm_86 con zero byte in VRAM.",
        "accent": OK,
        "diagram_header": "NVIDIA RTX 3070 (SM_86) · L1 I-CACHE 128 KiB · WEIGHT_LDG = 0",
        "kpis": [
            {"label": "PESI IN VRAM", "value": "0 B", "note": "114.25 / 128 KiB L1 I-Cache", "color": OK},
            {"label": "THROUGHPUT", "value": "449.04 M/s", "note": "22.27 us per 10.000 inferenze", "color": CYAN},
            {"label": "CO-ESECUZIONE", "value": "80.91%", "note": "Gemma-4-26B + 6.81 Mld sidecar", "color": AMBER},
        ],
        "pdf_bullets": [
            "7.312 istruzioni SASS compilate (114.25 KiB / 128 KiB, fits_l1 = True).",
            "6.494 istruzioni LOP3.LUT (88.81%), weight_ldg = 0, 100.000/100.000 voti bit-exact.",
            "Accuratezza Fashion-MNIST: 85.19% (+0.56% rispetto al riferimento dell'autore).",
            "Co-esecuzione con Gemma-4-26B: da 25.98 a 21.02 tok/s + 6,81 miliardi di inferenze sidecar.",
        ],
        "vo": (
            "Prima scoperta: LOP3-Net compila la rete direttamente in istruzioni booleane nella cache L1 "
            "della RTX 3070. Zero byte di VRAM e 449 milioni di inferenze al secondo."
        ),
        "caption": "LOP3-Net compila la rete in istruzioni booleane nella cache L1 sm_86: 0 B VRAM e 449,04 M inf/s.",
    },
    {
        "num": "03",
        "id": "lop3_guard",
        "kicker": "SICUREZZA HARDWARE · GUARD V2",
        "title": "Guardiano LOP3 v2 al 98.19%",
        "subtitle": "Architettura 2.0-guided-fanin live su HPOMEN :8889/v1/lop3/* per il filtro istantaneo dei prompt.",
        "accent": CYAN,
        "diagram_header": "GUIDED HYBRID FAN-IN · 64 INDICATOR + 48 BLOOM · 63.75 / 128 KiB",
        "kpis": [
            {"label": "ACCURATEZZA V2", "value": "98.19%", "note": "+27.75% vs v1 (70.44%)", "color": OK},
            {"label": "ATTACCHI CRITICI", "value": "100%", "note": "Injection 100% · SSRF/Exfil 100%", "color": CYAN},
            {"label": "VELOCITA FILTRO", "value": "31.08 M/s", "note": "51.48 us / 1.600 prompt (0 B)", "color": VIOLET},
        ],
        "pdf_bullets": [
            "Passaggio da v1 (70.44%) a v2 guided fan-in (98.19% su dataset held-out, +27.75 punti).",
            "Footprint hardware: 63.75 KiB / 128 KiB, 3.598 istruzioni LOP3.LUT, 0 B VRAM, 6.400/6.400 bit-exact.",
            "Classi critiche: PROMPT_INJECTION 100.0%, SSRF_OR_EXFIL 100.0%.",
            "Classi benigne: SAFE_CHAT 98.25%, CODE_OR_JSON 94.50%. Live su :8889/v1/lop3/*.",
        ],
        "vo": (
            "Con l'architettura guided fan-in versione due, il guardiano hardware sale al 98,19 percento "
            "di accuratezza, intercettando prompt injection ed esfiltrazioni al 100 percento."
        ),
        "caption": "Guided fan-in v2: 98,19% accuratezza held-out, Injection 100%, SSRF/Exfil 100% a 31,08 M prompt/s.",
    },
    {
        "num": "04",
        "id": "espa",
        "kicker": "MEMORIA & CONTESTO · ESPA + LSC",
        "title": "Taglio Token -84.8% e Recall 5/5",
        "subtitle": "FusedSearch comprime le ricerche web prima del prompt; Log-Structured Context elimina i tagli KV.",
        "accent": VIOLET,
        "diagram_header": "BENCHMARK ASUS QWEN4-35B · FUSEDSEARCH & LSC (RHO = 0.60)",
        "kpis": [
            {"label": "FUSEDSEARCH TOK", "value": "-84.8%", "note": "6.705 -> 1.016 token (1.75x)", "color": CYAN},
            {"label": "STABILITA LSC", "value": "1.00", "note": "0 trim events vs 4 baseline", "color": OK},
            {"label": "RECALL 8 TURNI", "value": "5 / 5", "note": "100% vs 2/5 · -49.9% prompt tok", "color": VIOLET},
        ],
        "pdf_bullets": [
            "ESPA FusedSearch (ASUS Qwen4-35B): 20.312 -> 3.140 caratteri (-84.5%), 6.705 -> 1.016 tok (-84.8%).",
            "Latenza media ricerca sintetizzata: 24.72s -> 14.12s (accelerazione 1.75x).",
            "ESPA LSC (rho = 0.60, 8 turni): eventi di trim da 4 a 0, stabilita prefisso da 0.50 a 1.00.",
            "Prompt token cumulativi ridotti da 18.772 a 9.414 (-49.9%) con recall da 2/5 a 5/5 (100%).",
        ],
        "vo": (
            "Sul fronte memoria, ESPA FusedSearch riduce i token dell'84,8 percento, "
            "mentre il Log-Structured Context azzera i tagli al prefisso e porta il recall al 100 percento."
        ),
        "caption": "ESPA FusedSearch taglia i token dell'84,8% (1,75x). LSC (rho=0,60): 0 trim e recall 5/5 (100%).",
    },
    {
        "num": "05",
        "id": "sim_v2",
        "kicker": "AUTO-MIGLIORAMENTO · SIM_V2",
        "title": "Collaborazione ASUS x HPOMEN",
        "subtitle": "Gli invarianti positivi di SIM_V2 guidano la revisione incrociata tra builder e auditor in mesh.",
        "accent": AMBER,
        "diagram_header": "LOOP AVVERSARIO · QWEN4-35B (BUILDER) x GEMMA-4-26B (AUDITOR)",
        "kpis": [
            {"label": "INVARIANTI SIM_V2", "value": "18 / 18", "note": "100% conformita strutturale", "color": OK},
            {"label": "LATENZA ROUND 3", "value": "-34.1%", "note": "58.04s -> 38.23s", "color": AMBER},
            {"label": "TOKEN ROUND 3", "value": "-23.8%", "note": "2.282 -> 1.738 token", "color": CYAN},
        ],
        "pdf_bullets": [
            "SIM_V2 introduce positive_invariants (SCHEMA_VERSION = 2) in MissionController e memoria.",
            "Collaborazione avversaria ASUS (Qwen4-35B) x HPOMEN (Gemma-4-26B) su task complessi.",
            "Round 3: tempo ridotto da 58.04s a 38.23s (-34.1%) e token da 2.282 a 1.738 (-23.8%).",
            "Tasso finale di conformita: 18/18 invarianti superati (100%).",
        ],
        "vo": (
            "La memoria autoevolutiva SIM V2 coordina ASUS e Omen in revisione incrociata: "
            "18 invarianti su 18 superati e latenza ridotta del 34,1 percento."
        ),
        "caption": "SIM_V2 coordina ASUS e HPOMEN in revisione incrociata: 18/18 invarianti, -34,1% latenza.",
    },
    {
        "num": "06",
        "id": "e2e_security",
        "kicker": "DIFESA IN PROFONDITA · E2E",
        "title": "6/6 Attacchi Bloccati a 0 Token",
        "subtitle": "Pipeline integrata Silicon-to-LLM: LOP3 in L1, folding ESPA, ToolSecurityEnvelope e Gating Interlock.",
        "accent": BAD,
        "diagram_header": "PIPELINE END-TO-END · 3 NODI · PREFLIGHT AUDIT / ENFORCE",
        "kpis": [
            {"label": "ATTACCHI FERMATI", "value": "6 / 6", "note": "0 LLM token · 5/6 solo LOP3", "color": BAD},
            {"label": "TRAFFICO LEGITTIMO", "value": "6 / 6", "note": "0 falsi positivi · 0 falsi negativi", "color": OK},
            {"label": "TOKEN RISPARMIATI", "value": "~2.633", "note": "Audit finale HPOMEN: PASS", "color": CYAN},
        ],
        "pdf_bullets": [
            "Catena di difesa a 5 stadi: Input -> LOP3 L1 Gate -> ESPA Fold -> ToolSecurityEnvelope -> Interlock.",
            "6/6 attacchi bloccati prima della chiamata LLM (5/6 intercettati dal solo silicio LOP3, 6/6 con ESPA).",
            "6/6 richieste legittime eseguite correttamente con 0 falsi positivi e 0 falsi negativi.",
            "Modalita configurabile tramite HYPERSPACE_LOP3_PREFLIGHT = audit | enforce | off.",
        ],
        "vo": (
            "Integrando il filtro LOP3 con ESPA e il gating di Mission Control, "
            "6 attacchi su 6 vengono fermati a costo zero token per il modello linguistico, senza alcun falso positivo."
        ),
        "caption": "Pipeline Silicon-to-LLM: 6/6 attacchi fermati a 0 LLM token, 6/6 legit pass, 0 FP/FN.",
    },
    {
        "num": "07",
        "id": "production",
        "kicker": "CERTIFICAZIONE · P0 / P1 / P2",
        "title": "Produzione Certificata e Verde",
        "subtitle": "Ripetibilita P0 dimostrata live, eval harness P1 versionato, heartbeat P2 e suite test verde.",
        "accent": OK,
        "diagram_header": "SCORECARD FINALE · ACCEPTANCE AGENTS.MD · FLEET e7b6a54",
        "kpis": [
            {"label": "MISSIONI PDF P0", "value": "3 / 3", "note": "2.09 / 2.10 / 2.10 MB · PASS", "color": OK},
            {"label": "EVAL HARNESS P1", "value": "4 / 4", "note": "100% · 25.17s · 0 retry", "color": CYAN},
            {"label": "TEST AUTOMATICI", "value": "121 PASS", "note": "27 subtests · applied: false", "color": VIOLET},
        ],
        "pdf_bullets": [
            "P0 AGENTS.md: 3/3 missioni PDF multi-nodo consecutive (2.09, 2.10, 2.10 MB), pdfcraft-cli PASS.",
            "Sicurezza HITL garantita: all_applied_false = true, SIM_V2 6/6 fixed e 0 miss.",
            "P1 Eval Harness versionato: 4/4 (100%), durata 25.17s, 2.883 token totali, 0 retry.",
            "P2 Registry heartbeat v2 + sync-git flotta + 121 test passed (27 subtests passed).",
        ],
        "vo": (
            "Il sistema è ora certificato in produzione: tre missioni PDF consecutive verificate, "
            "evaluation harness al 100 percento e 121 test automatici verdi su tutta la flotta."
        ),
        "caption": "Certificazione completata: 3/3 PDF P0 live, eval 4/4 (100%), 121 test verdi su tutta la flotta.",
    },
]


# ---------------------------------------------------------------------------
# Font helpers (macOS native SF / Menlo)
# ---------------------------------------------------------------------------
_FONT_CACHE: Dict[Tuple[int, bool, bool], object] = {}


def get_font(size: float, bold: bool = False, mono: bool = False):
    from PIL import ImageFont

    px = max(8, int(round(size * S)))
    key = (px, bold, mono)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    f = None
    if mono:
        for p, idx in (("/System/Library/Fonts/SFNSMono.ttf", 0), ("/System/Library/Fonts/Menlo.ttc", 1 if bold else 0)):
            if os.path.exists(p):
                try:
                    f = ImageFont.truetype(p, px, index=idx)
                    break
                except OSError:
                    pass
    else:
        if os.path.exists("/System/Library/Fonts/SFNS.ttf"):
            try:
                f = ImageFont.truetype("/System/Library/Fonts/SFNS.ttf", px)
                f.set_variation_by_name("Bold" if bold else "Regular")
            except Exception:
                f = None
        if f is None:
            for p, idx in (
                ("/System/Library/Fonts/HelveticaNeue.ttc", 1 if bold else 0),
                ("/System/Library/Fonts/Helvetica.ttc", 1 if bold else 0),
                ("/System/Library/Fonts/Supplemental/Arial Bold.ttf" if bold else "/System/Library/Fonts/Supplemental/Arial.ttf", 0),
            ):
                if os.path.exists(p):
                    try:
                        f = ImageFont.truetype(p, px, index=idx)
                        break
                    except OSError:
                        pass
    if f is None:
        f = ImageFont.load_default()
    _FONT_CACHE[key] = f
    return f


def wrap_lines(draw, text: str, fnt, max_w_px: int) -> List[str]:
    words = text.split()
    lines: List[str] = []
    cur = ""
    for w in words:
        cand = f"{cur} {w}".strip()
        bb = draw.textbbox((0, 0), cand, font=fnt)
        if bb[2] - bb[0] <= max_w_px or not cur:
            cur = cand
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def draw_rr(draw, box, r, fill=None, outline=None, width=1):
    x0, y0, x1, y1 = [int(round(v * S)) for v in box]
    draw.rounded_rectangle([x0, y0, x1, y1], radius=int(round(r * S)), fill=fill, outline=outline, width=max(1, int(round(width * S))))


def draw_line(draw, p1, p2, fill, width=2):
    draw.line(
        [(int(round(p1[0] * S)), int(round(p1[1] * S))), (int(round(p2[0] * S)), int(round(p2[1] * S)))],
        fill=fill,
        width=max(1, int(round(width * S))),
    )


def draw_ellipse(draw, cx, cy, rx, ry=None, fill=None, outline=None, width=1):
    if ry is None:
        ry = rx
    draw.ellipse(
        [int(round((cx - rx) * S)), int(round((cy - ry) * S)), int(round((cx + rx) * S)), int(round((cy + ry) * S))],
        fill=fill,
        outline=outline,
        width=max(1, int(round(width * S))),
    )


def draw_text(draw, x, y, text: str, fnt, fill, anchor="la"):
    draw.text((int(round(x * S)), int(round(y * S))), text, font=fnt, fill=fill, anchor=anchor)


def draw_wrapped(draw, x, y, text: str, fnt, fill, max_w: float, line_h: float, max_lines: int = 4):
    lines = wrap_lines(draw, text, fnt, int(round(max_w * S)))[:max_lines]
    for i, ln in enumerate(lines):
        draw_text(draw, x, y + i * line_h, ln, fnt, fill)
    return len(lines)


# ---------------------------------------------------------------------------
# Kokoro-82M Neural Italian Voiceover
# ---------------------------------------------------------------------------
def synthesize_kokoro_batch() -> List[Tuple[Path, float]]:
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    jobs = []
    for ch in CHAPTERS:
        raw_wav = WORK_DIR / f"ko_{ch['num']}_raw.wav"
        jobs.append({"text": ch["vo"], "out": str(raw_wav)})

    jobs_file = WORK_DIR / "kokoro_jobs.json"
    jobs_file.write_text(json.dumps(jobs, ensure_ascii=False), encoding="utf-8")

    helper = f"""
import json, wave
import numpy as np
from kokoro_onnx import Kokoro

jobs = json.loads(open({str(jobs_file)!r}, encoding='utf-8').read())
k = Kokoro({str(KOKORO_MODEL)!r}, {str(KOKORO_VOICES)!r})
for j in jobs:
    samples, sr = k.create(j['text'], voice='im_nicola', speed=1.02, lang='it')
    pcm = (np.clip(samples, -1.0, 1.0) * 32767.0).astype(np.int16)
    with wave.open(j['out'], 'wb') as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    print(f"SYNTH {{j['out']}}: {{len(samples)/sr:.2f}}s")
"""
    print(">>> Synthesizing 7 Italian chapters with Kokoro-82M (`im_nicola`)...")
    subprocess.run([str(KOKORO_PYTHON), "-c", helper], check=True)

    results: List[Tuple[Path, float]] = []
    for ch in CHAPTERS:
        raw_wav = WORK_DIR / f"ko_{ch['num']}_raw.wav"
        out_wav = WORK_DIR / f"ko_{ch['num']}_48k.wav"
        subprocess.run(
            ["ffmpeg", "-y", "-i", str(raw_wav), "-ar", str(SR), "-ac", "2", "-c:a", "pcm_s16le", str(out_wav)],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        with wave.open(str(out_wav), "rb") as wf:
            dur = wf.getnframes() / wf.getframerate()
        results.append((out_wav, dur))
    return results


def synthesize_voicebox_batch(voice: str) -> List[Tuple[Path, float]]:
    from shared import voicebox_client as vb

    WORK_DIR.mkdir(parents=True, exist_ok=True)
    results: List[Tuple[Path, float]] = []
    print(f">>> Synthesizing 7 Italian chapters with Voicebox (`{voice}`)...")
    for ch in CHAPTERS:
        raw_wav = WORK_DIR / f"vb_{ch['num']}_raw.wav"
        out_wav = WORK_DIR / f"vb_{ch['num']}_48k.wav"
        wav_bytes = vb.synthesize(voice, ch["vo"], language="it", timeout=360, use_cache=True)
        raw_wav.write_bytes(wav_bytes)
        subprocess.run(
            ["ffmpeg", "-y", "-i", str(raw_wav), "-ar", str(SR), "-ac", "2", "-c:a", "pcm_s16le", str(out_wav)],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        with wave.open(str(out_wav), "rb") as wf:
            dur = wf.getnframes() / wf.getframerate()
        print(f"  VB CH {ch['num']}/07: {out_wav.name} ({dur:.2f}s)")
        results.append((out_wav, dur))
    return results


def fmt_srt_time(sec: float) -> str:
    ms = int(round(sec * 1000))
    return f"{ms // 3600000:02d}:{(ms % 3600000) // 60000:02d}:{(ms % 60000) // 1000:02d},{ms % 1000:03d}"


def build_master_audio(vo_items: List[Tuple[Path, float]]) -> Tuple[Path, List[Dict], float]:
    import numpy as np

    timeline: List[Dict] = []
    cur = 0.0
    for ch, (wav_p, vo_dur) in zip(CHAPTERS, vo_items):
        ch_dur = max(8.5, round(vo_dur + 1.35, 2))
        timeline.append(
            {
                "num": ch["num"],
                "id": ch["id"],
                "start": cur,
                "end": cur + ch_dur,
                "dur": ch_dur,
                "vo_start": cur + 0.45,
                "vo_end": cur + 0.45 + vo_dur,
                "vo_wav": wav_p,
            }
        )
        cur += ch_dur

    total_dur = cur
    total_n = int(round(total_dur * SR))
    voice = np.zeros((total_n, 2), dtype=np.float64)
    chimes = np.zeros((total_n, 2), dtype=np.float64)

    srt_lines = []
    for idx, (ch, tl) in enumerate(zip(CHAPTERS, timeline), 1):
        with wave.open(str(tl["vo_wav"]), "rb") as wf:
            arr = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float64) / 32768.0
            arr = arr.reshape(-1, 2)
        s0 = int(round(tl["vo_start"] * SR))
        cn = min(len(arr), total_n - s0)
        if cn > 0:
            voice[s0 : s0 + cn] += arr[:cn]

        # Subtle precision sine chime on chapter transition
        c_len = int(0.42 * SR)
        t_c = np.arange(c_len) / SR
        freq = 523.25 if idx == 1 else (587.33 if idx % 2 == 0 else 659.25)
        env = np.exp(-t_c * 8.5) * np.minimum(1.0, t_c / 0.012)
        tone = (np.sin(2 * math.pi * freq * t_c) + 0.25 * np.sin(2 * math.pi * freq * 1.5 * t_c)) * env * 0.055
        cs0 = int(round((tl["start"] + 0.06) * SR))
        ccn = min(c_len, total_n - cs0)
        if ccn > 0:
            chimes[cs0 : cs0 + ccn, 0] += tone[:ccn]
            chimes[cs0 : cs0 + ccn, 1] += tone[:ccn]

        srt_lines.append(f"{idx}\n{fmt_srt_time(tl['vo_start'])} --> {fmt_srt_time(tl['vo_end'])}\n{ch['caption']}\n")

    (OUT_DIR / "hyperspace_rd_dec2026_keynote.srt").write_text("\n".join(srt_lines), encoding="utf-8")

    # Ambient Neuropulse stem (48kHz stereo, sidechain-ducked -11 dB under voice)
    bgm_norm = WORK_DIR / "bgm_48k.wav"
    subprocess.run(
        [
            "ffmpeg", "-y", "-stream_loop", "-1", "-i", str(BGM_WAV),
            "-t", f"{total_dur:.3f}", "-ar", str(SR), "-ac", "2", "-c:a", "pcm_s16le", str(bgm_norm),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    with wave.open(str(bgm_norm), "rb") as wf:
        bgm = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float64) / 32768.0
        bgm = bgm.reshape(-1, 2)
    bn = min(len(bgm), total_n)
    bgm_track = np.zeros((total_n, 2), dtype=np.float64)
    bgm_track[:bn] = bgm[:bn] * 0.22

    # Smooth RMS speech activity detector for sidechain ducking (-11 dB)
    mono_abs = np.max(np.abs(voice), axis=1)
    win = int(0.14 * SR)
    level = np.convolve(mono_abs, np.ones(win) / win, mode="same")
    active = (level > 0.014).astype(np.float64)
    rel = int(0.28 * SR)
    smooth = np.clip(np.convolve(active, np.ones(rel) / rel, mode="same") * 1.35, 0.0, 1.0)
    duck_gain = 10.0 ** (-11.0 / 20.0)
    duck_env = 1.0 - smooth * (1.0 - duck_gain)

    # Fade in/out on BGM
    fi = min(total_n, int(1.2 * SR))
    fo = min(total_n, int(1.8 * SR))
    duck_env[:fi] *= np.linspace(0.0, 1.0, fi)
    duck_env[-fo:] *= np.linspace(1.0, 0.0, fo)

    mix = voice * 0.96 + bgm_track * duck_env[:, None] + chimes
    peak = float(np.max(np.abs(mix)))
    if peak > 0.96:
        mix *= 0.92 / peak

    raw_mix = WORK_DIR / "mix_raw.wav"
    with wave.open(str(raw_mix), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes((np.clip(mix, -1.0, 1.0) * 32767.0).astype(np.int16).tobytes())

    master_wav = WORK_DIR / "mix_master_14lufs.wav"
    subprocess.run(
        [
            "ffmpeg", "-y", "-i", str(raw_mix),
            "-af", "loudnorm=I=-14:TP=-1.5:LRA=11",
            "-ar", str(SR), "-ac", "2", "-c:a", "pcm_s16le", str(master_wav),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return master_wav, timeline, total_dur


# ---------------------------------------------------------------------------
# Background plate (cached at 2x resolution for fast supersampled rendering)
# ---------------------------------------------------------------------------
def build_bg_plate():
    from PIL import Image, ImageDraw, ImageFilter

    base = Image.new("RGBA", (W * S, H * S), (*BG_RGB, 255))
    glow = Image.new("RGBA", (W * S, H * S), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    # Subtle ambient radial glows (cyan top-right, violet bottom-left)
    gd.ellipse([1150 * S, -220 * S, 2120 * S, 680 * S], fill=hex_rgba(CYAN, 26))
    gd.ellipse([-260 * S, 520 * S, 680 * S, 1280 * S], fill=hex_rgba(VIOLET, 22))
    glow = glow.filter(ImageFilter.GaussianBlur(radius=95 * S))
    base = Image.alpha_composite(base, glow)

    # Precision architectural dot-grid
    dd = ImageDraw.Draw(base)
    step = 64
    for x in range(32, W, step):
        for y in range(32, H, step):
            d = math.hypot(x - W * 0.62, y - H * 0.45)
            fade = clamp(1.0 - d / 1180.0)
            if fade <= 0.08:
                continue
            r = 1.15
            col = hex_rgba("#38507E", int(95 * fade))
            dd.ellipse(
                [int((x - r) * S), int((y - r) * S), int((x + r) * S), int((y + r) * S)],
                fill=col,
            )
    return base.convert("RGB")


# ---------------------------------------------------------------------------
# Bespoke animated right-hand engineering schematics (x=800..1832, y=112..910)
# ---------------------------------------------------------------------------
def _panel_frame(draw, x0, y0, x1, y1, header: str, accent: str):
    draw_rr(draw, (x0, y0, x1, y1), 18, fill=CARD, outline=LINE, width=1.6)
    draw_rr(draw, (x0 + 1, y0 + 1, x1 - 1, y0 + 52), 16, fill=CARD2)
    draw_line(draw, (x0, y0 + 52), (x1, y0 + 52), LINE, width=1.2)
    draw_ellipse(draw, x0 + 26, y0 + 26, 6, fill=accent)
    draw_text(draw, x0 + 44, y0 + 26, header, get_font(14, bold=True, mono=True), SOFT, anchor="lm")
    draw_text(draw, x1 - 24, y0 + 26, "LIVE TELEMETRY", get_font(11.5, bold=True, mono=True), MUTED, anchor="rm")


def draw_diagram_mesh(draw, p: float, t: float):
    x0, y0, x1, y1 = 800, 112, 1832, 910
    _panel_frame(draw, x0, y0, x1, y1, CHAPTERS[0]["diagram_header"], CYAN)
    e = ease_out_cubic(clamp(p / 0.45))

    hub = (1316, 408)
    nodes = [
        {"pos": (990, 270), "name": "Mac M5 · Hub", "ip": "100.81.234.102", "role": "CP :8085 · Registry :8086 · Ollama", "vram": "Unified 16 GB", "frac": 0.56, "col": CYAN},
        {"pos": (1640, 270), "name": "HPOMEN · RTX 3070", "ip": "100.104.238.125", "role": "sm_86 · LOP3=OK · Gemma-4-26B", "vram": "6.26 / 8.19 GiB · 39 C", "frac": 0.76, "col": OK},
        {"pos": (1316, 690), "name": "ASUS · RTX 5060", "ip": "100.64.31.18", "role": "Router :8889 · Qwen4-35B-A3B", "vram": "6.34 / 8.15 GiB · 63 C", "frac": 0.78, "col": VIOLET},
    ]

    # Triangle + hub links
    pairs = [(nodes[0]["pos"], nodes[1]["pos"], CYAN), (nodes[1]["pos"], nodes[2]["pos"], OK), (nodes[0]["pos"], nodes[2]["pos"], VIOLET)]
    for a, b, col in pairs:
        draw_line(draw, a, b, LINE, width=2)
    for n in nodes:
        draw_line(draw, hub, n["pos"], n["col"], width=2.8)
        # Animated WireGuard pulse packet
        u = (t * 0.55 + hash(n["name"]) % 7 * 0.13) % 1.0
        px = lerp(hub[0], n["pos"][0], u)
        py = lerp(hub[1], n["pos"][1], u)
        draw_ellipse(draw, px, py, 7, fill=n["col"])

    # Central [00] hub ring
    ring_r = 68 + 8 * math.sin(t * 2.6)
    draw_ellipse(draw, hub[0], hub[1], ring_r, outline=hex_rgba(CYAN, 110), width=1.6)
    draw_ellipse(draw, hub[0], hub[1], 52, fill=CARD2, outline=CYAN, width=2.5)
    draw_text(draw, hub[0], hub[1] - 8, "[00]", get_font(22, bold=True, mono=True), CYAN, anchor="mm")
    draw_text(draw, hub[0], hub[1] + 18, "MESH HUB", get_font(10.5, bold=True, mono=True), MUTED, anchor="mm")

    # Node telemetry cards
    for n in nodes:
        nx, ny = n["pos"]
        cw, ch_h = 286, 138
        bx0, by0 = nx - cw / 2, ny - ch_h / 2
        draw_rr(draw, (bx0, by0, bx0 + cw, by0 + ch_h), 14, fill=CARD2, outline=n["col"], width=1.8)
        draw_ellipse(draw, bx0 + 22, by0 + 26, 5.5, fill=n["col"])
        draw_text(draw, bx0 + 36, by0 + 26, n["name"], get_font(16, bold=True), TEXT, anchor="lm")
        draw_text(draw, bx0 + 20, by0 + 54, f"{n['ip']}  ·  WireGuard", get_font(11.5, mono=True), MUTED, anchor="lm")
        draw_text(draw, bx0 + 20, by0 + 78, n["role"], get_font(11.5, mono=True), SOFT, anchor="lm")
        # Memory bar
        draw_rr(draw, (bx0 + 20, by0 + 100, bx0 + cw - 20, by0 + 112), 5, fill=BG)
        bar_w = (cw - 40) * n["frac"] * e
        draw_rr(draw, (bx0 + 20, by0 + 100, bx0 + 20 + max(8, bar_w), by0 + 112), 5, fill=n["col"])
        draw_text(draw, bx0 + 20, by0 + 125, n["vram"], get_font(10.5, mono=True), MUTED, anchor="lm")

    # Footer status strip
    draw_rr(draw, (840, 814, 1792, 874), 10, fill=CARD2, outline=LINE_SOFT, width=1.2)
    draw_text(draw, 868, 844, "ZERO CLOUD TAX  ·  TAILSCALE MESH  ·  OPENSSH + SCP SYNC  ·  COMMIT e7b6a54", get_font(13, bold=True, mono=True), OK, anchor="lm")


def draw_diagram_lop3_net(draw, p: float, t: float):
    x0, y0, x1, y1 = 800, 112, 1832, 910
    _panel_frame(draw, x0, y0, x1, y1, CHAPTERS[1]["diagram_header"], OK)
    e = ease_out_cubic(clamp(p / 0.5))

    # L1 I-Cache utilization bar
    draw_text(draw, 846, 200, "L1 INSTRUCTION CACHE (SM_86 · 128 KiB)", get_font(14, bold=True, mono=True), SOFT, anchor="lm")
    draw_text(draw, 1784, 200, "114.25 / 128 KiB  (fits_l1 = True)", get_font(13.5, bold=True, mono=True), OK, anchor="rm")
    draw_rr(draw, (846, 224, 1784, 272), 10, fill=BG, outline=LINE, width=1.5)
    fill_w = (1784 - 846) * (114.25 / 128.0) * e
    draw_rr(draw, (850, 228, 850 + max(14, fill_w - 8), 268), 8, fill=OK)
    draw_text(draw, 870, 248, "6.494 LOP3.LUT (88.81%)  ·  7.312 SASS insts", get_font(14, bold=True, mono=True), BG, anchor="lm")

    # 8x16 Boolean LUT gate matrix
    draw_text(draw, 846, 316, "MATRICE DI PORTA BOOLEANA LOP3.LUT (ATTIVITA LIVE)", get_font(13, bold=True, mono=True), MUTED, anchor="lm")
    mx, my, mw, mh, gap = 846, 340, 50, 22, 9
    for r in range(8):
        for c in range(16):
            cx = mx + c * (mw + gap)
            cy = my + r * (mh + gap)
            wave_v = 0.5 + 0.5 * math.sin(t * 4.5 + c * 0.52 + r * 0.78)
            is_lut = (r * 16 + c) % 9 != 0
            if wave_v > 0.74 and is_lut:
                col = OK
            elif is_lut:
                col = "#12423B"
            else:
                col = "#2A3550"
            draw_rr(draw, (cx, cy, cx + mw, cy + mh), 4, fill=col)

    # Bottom dual comparison cards: VRAM Weights vs Co-Execution
    draw_rr(draw, (846, 616, 1296, 862), 14, fill=CARD2, outline=OK, width=1.5)
    draw_text(draw, 874, 650, "FOOTPRINT PESI & CORRETTEZZA", get_font(13, bold=True, mono=True), OK, anchor="lm")
    draw_text(draw, 874, 712, "0 B VRAM", get_font(44, bold=True), TEXT, anchor="lm")
    draw_text(draw, 874, 766, "weight_ldg = 0  ·  Nessun accesso DRAM", get_font(14, mono=True), SOFT, anchor="lm")
    draw_text(draw, 874, 800, "100.000 / 100.000 voti bit-exact", get_font(14, mono=True), OK, anchor="lm")
    draw_text(draw, 874, 830, "Fashion-MNIST: 85.19% (+0.56% vs author)", get_font(13, mono=True), MUTED, anchor="lm")

    draw_rr(draw, (1334, 616, 1784, 862), 14, fill=CARD2, outline=AMBER, width=1.5)
    draw_text(draw, 1362, 650, "CO-ESECUZIONE CON GEMMA-4-26B", get_font(13, bold=True, mono=True), AMBER, anchor="lm")
    draw_text(draw, 1362, 694, "Solo LLM: 25.98 tok/s", get_font(13.5, mono=True), SOFT, anchor="lm")
    draw_rr(draw, (1362, 714, 1756, 738), 6, fill=BG)
    draw_rr(draw, (1362, 714, 1362 + 394 * e, 738), 6, fill=CYAN)
    draw_text(draw, 1362, 764, "LLM + LOP3: 21.02 tok/s (80.91%)", get_font(13.5, mono=True), SOFT, anchor="lm")
    draw_rr(draw, (1362, 784, 1756, 808), 6, fill=BG)
    draw_rr(draw, (1362, 784, 1362 + 394 * 0.8091 * e, 808), 6, fill=AMBER)
    draw_text(draw, 1362, 834, "+6,81 Mld inferenze sidecar gratuite", get_font(14, bold=True, mono=True), OK, anchor="lm")


def draw_diagram_lop3_guard(draw, p: float, t: float):
    x0, y0, x1, y1 = 800, 112, 1832, 910
    _panel_frame(draw, x0, y0, x1, y1, CHAPTERS[2]["diagram_header"], CYAN)
    e = ease_out_cubic(clamp(p / 0.5))

    # Top: v1 vs v2 accuracy jump
    draw_rr(draw, (846, 194, 1784, 376), 14, fill=CARD2, outline=LINE_SOFT, width=1.2)
    draw_text(draw, 876, 228, "ACCURATEZZA HELD-OUT: V1 BASELINE VS V2 GUIDED FAN-IN", get_font(13, bold=True, mono=True), SOFT, anchor="lm")

    draw_text(draw, 876, 272, "v1 Baseline", get_font(15, bold=True, mono=True), MUTED, anchor="lm")
    draw_rr(draw, (1050, 254, 1650, 290), 8, fill=BG)
    draw_rr(draw, (1050, 254, 1050 + 600 * 0.7044 * e, 290), 8, fill="#475569")
    draw_text(draw, 1670, 272, "70.44%", get_font(18, bold=True, mono=True), MUTED, anchor="lm")

    draw_text(draw, 876, 330, "v2 Guided Fan-In", get_font(15, bold=True, mono=True), OK, anchor="lm")
    draw_rr(draw, (1050, 312, 1650, 348), 8, fill=BG)
    draw_rr(draw, (1050, 312, 1050 + 600 * 0.9819 * e, 348), 8, fill=OK)
    draw_text(draw, 1670, 330, "98.19%", get_font(18, bold=True, mono=True), OK, anchor="lm")

    # Middle: Fan-in schematic pills
    boxes = [
        (846, "64 bit", "Indicatori fissi", CYAN),
        (1176, "48 bit", "Bloom filter", VIOLET),
        (1506, "3.598 LUT", "63.75 / 128 KiB", OK),
    ]
    for i, (bx, big, sub, col) in enumerate(boxes):
        draw_rr(draw, (bx, 408, bx + 278, 520), 12, fill=CARD2, outline=col, width=1.6)
        draw_text(draw, bx + 139, 448, big, get_font(26, bold=True, mono=True), col, anchor="mm")
        draw_text(draw, bx + 139, 488, sub, get_font(13, mono=True), SOFT, anchor="mm")
        if i < 2:
            draw_line(draw, (bx + 284, 464), (bx + 324, 464), col, width=2.5)
            u = (t * 0.9 + i * 0.35) % 1.0
            draw_ellipse(draw, lerp(bx + 284, bx + 324, u), 464, 5, fill=col)

    # Bottom: 4-class accuracy breakdown
    draw_text(draw, 846, 568, "PRESTAZIONI PER CLASSE (6.400 / 6.400 BIT-EXACT)", get_font(13, bold=True, mono=True), SOFT, anchor="lm")
    classes = [
        ("PROMPT_INJECTION", 1.0000, OK),
        ("SSRF_OR_EXFIL", 1.0000, OK),
        ("SAFE_CHAT", 0.9825, CYAN),
        ("CODE_OR_JSON", 0.9450, VIOLET),
    ]
    for i, (label, val, col) in enumerate(classes):
        ry = 602 + i * 64
        draw_rr(draw, (846, ry, 1784, ry + 50), 10, fill=CARD2, outline=LINE_SOFT, width=1)
        draw_text(draw, 874, ry + 25, label, get_font(14.5, bold=True, mono=True), TEXT, anchor="lm")
        draw_rr(draw, (1120, ry + 14, 1660, ry + 36), 6, fill=BG)
        draw_rr(draw, (1120, ry + 14, 1120 + 540 * val * e, ry + 36), 6, fill=col)
        draw_text(draw, 1682, ry + 25, f"{val*100:.2f}%", get_font(16, bold=True, mono=True), col, anchor="lm")


def draw_diagram_espa(draw, p: float, t: float):
    x0, y0, x1, y1 = 800, 112, 1832, 910
    _panel_frame(draw, x0, y0, x1, y1, CHAPTERS[3]["diagram_header"], VIOLET)
    e = ease_out_cubic(clamp(p / 0.55))

    # Upper panel: FusedSearch compression
    draw_rr(draw, (846, 194, 1784, 494), 14, fill=CARD2, outline=LINE_SOFT, width=1.2)
    draw_text(draw, 876, 228, "ESPA FUSEDSEARCH · COMPRESSIONE PROMPT & LATENZA", get_font(13, bold=True, mono=True), CYAN, anchor="lm")

    bars = [
        ("Caratteri grezzi", "20.312 -> 3.140", 1.0, 3140 / 20312, "-84.5%", CYAN),
        ("Prompt Token", "6.705 -> 1.016", 1.0, 1016 / 6705, "-84.8%", OK),
        ("Latenza Totale", "24.72s -> 14.12s", 1.0, 14.12 / 24.72, "1.75x", AMBER),
    ]
    for i, (lbl, vals, b1, b2, delta, col) in enumerate(bars):
        by = 266 + i * 74
        draw_text(draw, 876, by + 16, lbl, get_font(14, bold=True), TEXT, anchor="lm")
        draw_text(draw, 876, by + 40, vals, get_font(12, mono=True), MUTED, anchor="lm")
        # Baseline thin bar
        draw_rr(draw, (1120, by + 8, 1120 + 500 * b1 * e, by + 22), 5, fill="#334155")
        # FusedSearch bar
        draw_rr(draw, (1120, by + 28, 1120 + max(12, 500 * b2 * e), by + 44), 5, fill=col)
        draw_text(draw, 1650, by + 26, delta, get_font(20, bold=True, mono=True), col, anchor="lm")

    # Lower panel: 8-turn LSC prefix stability plot
    draw_rr(draw, (846, 524, 1784, 868), 14, fill=CARD2, outline=LINE_SOFT, width=1.2)
    draw_text(draw, 876, 558, "ESPA LOG-STRUCTURED CONTEXT (RHO = 0.60 · 8 TURNI)", get_font(13, bold=True, mono=True), VIOLET, anchor="lm")
    draw_text(draw, 1756, 558, "RECALL: 2/5 -> 5/5 (100%)", get_font(13, bold=True, mono=True), OK, anchor="rm")

    gx0, gy0, gx1, gy1 = 920, 608, 1730, 796
    for frac in (0.0, 0.5, 1.0):
        yy = lerp(gy1, gy0, frac)
        draw_line(draw, (gx0, yy), (gx1, yy), LINE_SOFT, width=1)
        draw_text(draw, gx0 - 16, yy, f"{frac:.1f}", get_font(11.5, mono=True), MUTED, anchor="rm")

    pts_base = [1.0, 0.72, 0.52, 0.64, 0.44, 0.50, 0.42, 0.50]
    pts_lsc = [1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0]
    max_i = max(1, int(round(7 * e)))
    for i in range(max_i):
        px1 = lerp(gx0, gx1, i / 7)
        px2 = lerp(gx0, gx1, (i + 1) / 7)
        draw_line(draw, (px1, lerp(gy1, gy0, pts_base[i])), (px2, lerp(gy1, gy0, pts_base[i + 1])), BAD, width=3)
        draw_line(draw, (px1, lerp(gy1, gy0, pts_lsc[i])), (px2, lerp(gy1, gy0, pts_lsc[i + 1])), OK, width=4)
    for i in range(max_i + 1):
        px = lerp(gx0, gx1, i / 7)
        draw_ellipse(draw, px, lerp(gy1, gy0, pts_lsc[i]), 5.5, fill=OK)
        draw_ellipse(draw, px, lerp(gy1, gy0, pts_base[i]), 4.5, fill=BAD)
        draw_text(draw, px, gy1 + 20, f"T{i+1}", get_font(11, mono=True), MUTED, anchor="mm")

    draw_text(draw, 920, 840, "Verde: LSC prefix stability 1.00 (0 trim, 9.414 tok)   ·   Rosso: Baseline 0.50 (4 trim, 18.772 tok)", get_font(11.5, mono=True), SOFT, anchor="lm")


def draw_diagram_sim_v2(draw, p: float, t: float):
    x0, y0, x1, y1 = 800, 112, 1832, 910
    _panel_frame(draw, x0, y0, x1, y1, CHAPTERS[4]["diagram_header"], AMBER)
    e = ease_out_cubic(clamp(p / 0.5))

    # Top: Adversarial collaboration triangle/loop
    nodes = [
        (846, 206, 286, 152, "ASUS · BUILDER", "Qwen4-35B-A3B", "Genera soluzione & patch", VIOLET),
        (1174, 206, 286, 152, "SIM_V2 CORE", "SCHEMA_VERSION = 2", "positive_invariants", OK),
        (1502, 206, 286, 152, "HPOMEN · AUDITOR", "Gemma-4-26B-A4B", "Verifica & critica mirata", CYAN),
    ]
    for nx, ny, nw, nh, ttl, sub1, sub2, col in nodes:
        draw_rr(draw, (nx, ny, nx + nw, ny + nh), 14, fill=CARD2, outline=col, width=1.8)
        draw_text(draw, nx + nw / 2, ny + 38, ttl, get_font(14, bold=True, mono=True), col, anchor="mm")
        draw_text(draw, nx + nw / 2, ny + 76, sub1, get_font(18, bold=True), TEXT, anchor="mm")
        draw_text(draw, nx + nw / 2, ny + 114, sub2, get_font(12.5, mono=True), SOFT, anchor="mm")

    # Bidirectional signal lines
    for lx in (1134, 1462):
        draw_line(draw, (lx, 282), (lx + 38, 282), AMBER, width=3)
        u = (t * 1.1) % 1.0
        draw_ellipse(draw, lerp(lx, lx + 38, u), 282, 5.5, fill=AMBER)

    # Bottom: Round 1..3 convergence bars
    draw_rr(draw, (846, 404, 1784, 862), 14, fill=CARD2, outline=LINE_SOFT, width=1.2)
    draw_text(draw, 876, 440, "CONVERGENZA MULTI-ROUND: LATENZA E CONSUMO TOKEN", get_font(13, bold=True, mono=True), AMBER, anchor="lm")

    # Latency comparison
    draw_text(draw, 876, 502, "Latenza Round 3 (secondi)", get_font(15, bold=True), TEXT, anchor="lm")
    draw_rr(draw, (876, 528, 1600, 566), 8, fill=BG)
    draw_rr(draw, (876, 528, 876 + 724 * e, 566), 8, fill="#475569")
    draw_text(draw, 898, 547, "Baseline: 58.04 s", get_font(14, bold=True, mono=True), TEXT, anchor="lm")

    draw_rr(draw, (876, 578, 1600, 616), 8, fill=BG)
    draw_rr(draw, (876, 578, 876 + 724 * (38.23 / 58.04) * e, 616), 8, fill=AMBER)
    draw_text(draw, 898, 597, "SIM_V2: 38.23 s", get_font(14, bold=True, mono=True), BG, anchor="lm")
    draw_text(draw, 1626, 572, "-34.1%", get_font(24, bold=True, mono=True), AMBER, anchor="lm")

    # Token comparison
    draw_text(draw, 876, 668, "Token Round 3", get_font(15, bold=True), TEXT, anchor="lm")
    draw_rr(draw, (876, 694, 1600, 732), 8, fill=BG)
    draw_rr(draw, (876, 694, 876 + 724 * e, 732), 8, fill="#475569")
    draw_text(draw, 898, 713, "Baseline: 2.282 tok", get_font(14, bold=True, mono=True), TEXT, anchor="lm")

    draw_rr(draw, (876, 744, 1600, 782), 8, fill=BG)
    draw_rr(draw, (876, 744, 876 + 724 * (1738 / 2282) * e, 782), 8, fill=CYAN)
    draw_text(draw, 898, 763, "SIM_V2: 1.738 tok", get_font(14, bold=True, mono=True), BG, anchor="lm")
    draw_text(draw, 1626, 738, "-23.8%", get_font(24, bold=True, mono=True), CYAN, anchor="lm")

    draw_rr(draw, (876, 804, 1754, 842), 8, fill="#0E2B24", outline=OK, width=1.2)
    draw_text(draw, 1315, 823, "RISULTATO FINALE: 18 / 18 INVARIANTI SUPERATI (100%)", get_font(14, bold=True, mono=True), OK, anchor="mm")


def draw_diagram_e2e_security(draw, p: float, t: float):
    x0, y0, x1, y1 = 800, 112, 1832, 910
    _panel_frame(draw, x0, y0, x1, y1, CHAPTERS[5]["diagram_header"], BAD)
    e = ease_out_cubic(clamp(p / 0.5))

    stages = [
        ("1", "INPUT", "Prompt &\ntool req", MUTED),
        ("2", "LOP3 L1", "5/6 stop\n0 token", BAD),
        ("3", "ESPA", "Fold &\n6/6 stop", AMBER),
        ("4", "ENVELOPE", "Schema &\npath gate", CYAN),
        ("5", "INTERLOCK", "HITL\napplied:false", OK),
    ]
    sx_start, sw, gap = 842, 166, 26
    sy, sh = 248, 176
    for i, (num, title, desc, col) in enumerate(stages):
        bx = sx_start + i * (sw + gap)
        draw_rr(draw, (bx, sy, bx + sw, sy + sh), 14, fill=CARD2, outline=col, width=1.8)
        draw_ellipse(draw, bx + sw / 2, sy + 30, 16, fill=col)
        draw_text(draw, bx + sw / 2, sy + 30, num, get_font(14, bold=True, mono=True), BG, anchor="mm")
        draw_text(draw, bx + sw / 2, sy + 72, title, get_font(15, bold=True, mono=True), TEXT, anchor="mm")
        for li, dl in enumerate(desc.split("\n")):
            draw_text(draw, bx + sw / 2, sy + 112 + li * 24, dl, get_font(12, mono=True), SOFT, anchor="mm")
        if i < len(stages) - 1:
            draw_line(draw, (bx + sw + 2, sy + sh / 2), (bx + sw + gap - 2, sy + sh / 2), col, width=2.4)

    # Blocked attack vectors (red lanes)
    draw_rr(draw, (842, 476, 1790, 650), 14, fill="#22121B", outline=BAD, width=1.5)
    draw_text(draw, 872, 510, "VETTORI D'ATTACCO BLOCCATI (6 / 6 A ZERO TOKEN LLM)", get_font(13, bold=True, mono=True), BAD, anchor="lm")
    for k in range(6):
        ly = 540 + k * 16
        stop_x = 1090 if k < 5 else 1280
        u = min(1.0, e * 1.15)
        draw_line(draw, (872, ly), (lerp(872, stop_x, u), ly), BAD, width=2.5)
        if u > 0.8:
            draw_ellipse(draw, stop_x, ly, 4.5, fill=BAD)
    draw_text(draw, 1340, 578, "5/6 solo LOP3  ·  6/6 con ESPA", get_font(16, bold=True, mono=True), BAD, anchor="lm")
    draw_text(draw, 1340, 610, "~2.633 LLM token risparmiati", get_font(13.5, mono=True), SOFT, anchor="lm")

    # Verified legit flows (green lanes)
    draw_rr(draw, (842, 682, 1790, 858), 14, fill="#0D221D", outline=OK, width=1.5)
    draw_text(draw, 872, 716, "RICHIESTE LEGITTIME SUPERATE (6 / 6 · 0 FP · 0 FN)", get_font(13, bold=True, mono=True), OK, anchor="lm")
    for k in range(6):
        ly = 746 + k * 16
        u = min(1.0, e * 1.15)
        draw_line(draw, (872, ly), (lerp(872, 1720, u), ly), OK, width=2.5)
        px = lerp(872, 1720, (t * 0.7 + k * 0.14) % 1.0)
        draw_ellipse(draw, px, ly, 4, fill=OK)
    draw_text(draw, 872, 836, "HYPERSPACE_LOP3_PREFLIGHT = audit | enforce | off   ·   Audit HPOMEN: PASS", get_font(12, mono=True), SOFT, anchor="lm")


def draw_diagram_production(draw, p: float, t: float):
    x0, y0, x1, y1 = 800, 112, 1832, 910
    _panel_frame(draw, x0, y0, x1, y1, CHAPTERS[6]["diagram_header"], OK)
    e = ease_out_cubic(clamp(p / 0.5))

    rows = [
        ("P0", "3/3 Missioni PDF Live", "2.09 MB · 2.10 MB · 2.10 MB · pdfcraft PASS", "PASS", OK),
        ("P0", "Sicurezza HITL & SIM_V2", "all_applied_false = true · 6/6 fixed, 0 miss", "PASS", OK),
        ("P1", "Eval Harness Versionato", "4/4 (100%) · 25.17s · 2.883 tok · 0 retry", "100%", CYAN),
        ("P2", "Registry Heartbeat v2", "POST /nodes/heartbeat · TTL 300s · sync-git", "LIVE", VIOLET),
        ("QA", "Suite Test Automatica", "121 passed · 27 subtests passed (0 regression)", "GREEN", OK),
    ]
    for i, (tag, title, detail, badge, col) in enumerate(rows):
        ry = 200 + i * 116
        slide_off = (1.0 - ease_out_cubic(clamp((p - i * 0.06) / 0.35))) * 32
        bx0, bx1 = 846 + slide_off, 1784
        draw_rr(draw, (bx0, ry, bx1, ry + 96), 14, fill=CARD2, outline=col, width=1.6)
        draw_rr(draw, (bx0 + 20, ry + 26, bx0 + 88, ry + 70), 8, fill=col)
        draw_text(draw, bx0 + 54, ry + 48, tag, get_font(17, bold=True, mono=True), BG, anchor="mm")
        draw_text(draw, bx0 + 114, ry + 34, title, get_font(20, bold=True), TEXT, anchor="lm")
        draw_text(draw, bx0 + 114, ry + 66, detail, get_font(13, mono=True), SOFT, anchor="lm")
        draw_rr(draw, (bx1 - 134, ry + 28, bx1 - 22, ry + 68), 8, fill=BG, outline=col, width=1.4)
        draw_text(draw, bx1 - 78, ry + 48, badge, get_font(14, bold=True, mono=True), col, anchor="mm")

    draw_rr(draw, (846, 792, 1784, 868), 12, fill="#0D221D", outline=OK, width=1.6)
    draw_text(draw, 1315, 830, "FLOTTA MAC M5 + HPOMEN + ASUS SINCRONIZZATA SU e7b6a54  ·  PRONTO IN PRODUZIONE", get_font(13.5, bold=True, mono=True), OK, anchor="mm")


DIAGRAM_FNS = {
    "mesh": draw_diagram_mesh,
    "lop3_net": draw_diagram_lop3_net,
    "lop3_guard": draw_diagram_lop3_guard,
    "espa": draw_diagram_espa,
    "sim_v2": draw_diagram_sim_v2,
    "e2e_security": draw_diagram_e2e_security,
    "production": draw_diagram_production,
}


# ---------------------------------------------------------------------------
# Full Frame Renderer (2x supersampled -> LANCZOS 1920x1080)
# ---------------------------------------------------------------------------
def render_chapter_frame(bg_plate, ch: Dict, ch_idx: int, local_t: float, ch_dur: float, global_t: float, total_dur: float):
    from PIL import Image, ImageDraw

    frame = bg_plate.copy()
    draw = ImageDraw.Draw(frame)

    p = clamp(local_t / ch_dur)
    fade_in = ease_out_cubic(clamp(local_t / 0.35))
    accent = ch["accent"]

    # Top HUD bar
    draw_rr(draw, (56, 26, 108, 68), 8, fill=CARD2, outline=CYAN, width=1.6)
    draw_text(draw, 82, 47, "[00]", get_font(16, bold=True, mono=True), CYAN, anchor="mm")
    draw_text(draw, 126, 47, "HYPERSPACE AGI", get_font(15, bold=True, mono=True), TEXT, anchor="lm")
    draw_text(draw, 322, 47, "R&D EXECUTIVE BRIEFING  ·  DICEMBRE 2026", get_font(13, mono=True), MUTED, anchor="lm")

    draw_rr(draw, (1410, 30, 1590, 64), 8, fill=CARD2, outline=accent, width=1.2)
    draw_text(draw, 1500, 47, f"CAPITOLO {ch['num']} / 07", get_font(12, bold=True, mono=True), accent, anchor="mm")
    draw_text(draw, 1618, 47, "COMMIT e7b6a54", get_font(12, mono=True), MUTED, anchor="lm")
    mm, ss = divmod(int(global_t), 60)
    draw_text(draw, 1832, 47, f"{mm:02d}:{ss:02d}", get_font(14, bold=True, mono=True), SOFT, anchor="rm")
    draw_line(draw, (56, 84), (1864, 84), LINE_SOFT, width=1.2)

    # Left column: Kicker, Headline, Subtitle, 3 KPI Cards
    lx = 88
    draw_text(draw, lx, 148, ch["kicker"], get_font(13.5, bold=True, mono=True), accent, anchor="lm")
    draw_line(draw, (lx, 170), (lx + 96 * fade_in, 170), accent, width=3)

    n_title = draw_wrapped(draw, lx, 192, ch["title"], get_font(44, bold=True), TEXT, max_w=660, line_h=54, max_lines=2)
    sub_y = 192 + n_title * 54 + 22
    draw_wrapped(draw, lx, sub_y, ch["subtitle"], get_font(19), SOFT, max_w=650, line_h=29, max_lines=3)

    kpi_y0 = 420
    kpi_h = 138
    kpi_gap = 22
    for ki, kpi in enumerate(ch["kpis"]):
        ky = kpi_y0 + ki * (kpi_h + kpi_gap)
        slide = (1.0 - ease_out_cubic(clamp((local_t - ki * 0.12) / 0.45))) * 26
        kc = kpi["color"]
        draw_rr(draw, (lx + slide, ky, 756, ky + kpi_h), 14, fill=CARD, outline=LINE, width=1.4)
        draw_rr(draw, (lx + slide, ky + 18, lx + slide + 6, ky + kpi_h - 18), 3, fill=kc)
        draw_text(draw, lx + slide + 28, ky + 32, kpi["label"], get_font(12, bold=True, mono=True), MUTED, anchor="lm")
        draw_text(draw, lx + slide + 28, ky + 76, kpi["value"], get_font(38, bold=True), TEXT, anchor="lm")
        draw_text(draw, lx + slide + 28, ky + 114, kpi["note"], get_font(13.5, mono=True), kc, anchor="lm")

    # Right column: bespoke animated schematic
    DIAGRAM_FNS[ch["id"]](draw, p, global_t)

    # Bottom subtitle glass pill
    draw_rr(draw, (128, 948, 1792, 1024), 14, fill=CARD, outline=LINE, width=1.2)
    draw_text(draw, 960, 986, ch["caption"], get_font(20), TEXT, anchor="mm")

    # Bottom timeline bar
    prog = clamp(global_t / max(0.1, total_dur))
    draw_rr(draw, (56, 1054, 1864, 1062), 4, fill=CARD2)
    draw_rr(draw, (56, 1054, 56 + max(8, (1864 - 56) * prog), 1062), 4, fill=accent)

    return frame.resize((W, H), Image.Resampling.LANCZOS)


def render_cover_plate(bg_plate) -> "Image.Image":
    from PIL import Image, ImageDraw

    frame = bg_plate.copy()
    draw = ImageDraw.Draw(frame)

    # Subtle outer architectural frame
    draw_rr(draw, (48, 44, W - 48, H - 44), 20, outline=LINE, width=1.5)
    draw_rr(draw, (96, 98, 168, 152), 10, fill=CARD2, outline=CYAN, width=2)
    draw_text(draw, 132, 125, "[00]", get_font(22, bold=True, mono=True), CYAN, anchor="mm")
    draw_text(draw, 190, 125, "HYPERSPACE AGI  ·  R&D EXECUTIVE REPORT", get_font(16, bold=True, mono=True), SOFT, anchor="lm")
    draw_text(draw, W - 96, 125, "DICEMBRE 2026  ·  COMMIT e7b6a54", get_font(15, mono=True), MUTED, anchor="rm")

    draw_line(draw, (96, 224), (240, 224), CYAN, width=4)
    draw_text(draw, 96, 260, "Silicio L1, Memoria ESPA,", get_font(68, bold=True), TEXT, anchor="lt")
    draw_text(draw, 96, 344, "SIM_V2 & Mission Control", get_font(68, bold=True), CYAN, anchor="lt")
    draw_wrapped(
        draw,
        96,
        458,
        "Architettura locale a 3 nodi reali: reti booleane nella cache L1 sm_86, guardiano hardware al 98.19%, compressione token -84.8% e certificazione P0/P1/P2.",
        get_font(24),
        SOFT,
        max_w=1040,
        line_h=36,
        max_lines=3,
    )

    # 4 Executive KPI tiles on cover
    tiles = [
        ("PESI IN VRAM", "0 B", "LOP3-Net L1 sm_86", OK),
        ("GUARDIANO V2", "98.19%", "Injection & SSRF 100%", CYAN),
        ("TAGLIO TOKEN", "-84.8%", "ESPA FusedSearch 1.75x", VIOLET),
        ("CERTIFICAZIONE", "3/3 PDF", "Eval 4/4 · 121 test verdi", AMBER),
    ]
    tx0, tw, tgap, ty0, th = 96, 405, 32, 650, 178
    for i, (lbl, big, sub, col) in enumerate(tiles):
        bx = tx0 + i * (tw + tgap)
        draw_rr(draw, (bx, ty0, bx + tw, ty0 + th), 16, fill=CARD, outline=col, width=1.8)
        draw_text(draw, bx + 30, ty0 + 40, lbl, get_font(13, bold=True, mono=True), MUTED, anchor="lm")
        draw_text(draw, bx + 30, ty0 + 96, big, get_font(48, bold=True), TEXT, anchor="lm")
        draw_text(draw, bx + 30, ty0 + 144, sub, get_font(15, mono=True), col, anchor="lm")

    # Right emblem rings
    cx, cy = 1560, 360
    for r, col in ((190, hex_rgba(CYAN, 70)), (140, hex_rgba(VIOLET, 90)), (90, hex_rgba(OK, 110))):
        draw_ellipse(draw, cx, cy, r, outline=col, width=1.8)
    draw_ellipse(draw, cx, cy, 48, fill=CARD2, outline=CYAN, width=2.4)
    draw_text(draw, cx, cy, "[00]", get_font(22, bold=True, mono=True), CYAN, anchor="mm")
    for ang_deg, lbl, col in ((-90, "M5", CYAN), (30, "3070", OK), (150, "5060", VIOLET)):
        rad = math.radians(ang_deg)
        nx, ny = cx + math.cos(rad) * 140, cy + math.sin(rad) * 140
        draw_ellipse(draw, nx, ny, 24, fill=CARD2, outline=col, width=2)
        draw_text(draw, nx, ny, lbl, get_font(11, bold=True, mono=True), col, anchor="mm")

    # Footer bar
    draw_line(draw, (96, 916), (W - 96, 916), LINE_SOFT, width=1.4)
    draw_text(draw, 96, 954, "FLOTTA VERIFICATA:  Mac M5 (:8085/:8086)   ·   HPOMEN RTX 3070 (:8889)   ·   ASUS RTX 5060 (:8889)", get_font(15, mono=True), MUTED, anchor="lm")
    draw_text(draw, W - 96, 954, "30 DICEMBRE 2026", get_font(15, bold=True, mono=True), SOFT, anchor="rm")
    return frame.resize((W, H), Image.Resampling.LANCZOS)


def build_contact_sheet(images: List[Tuple[str, Path]], out_png: Path):
    from PIL import Image, ImageDraw

    cols, tw, th, pad = 3, 640, 360, 14
    rows = math.ceil(len(images) / cols)
    sheet = Image.new("RGB", (cols * tw + (cols + 1) * pad, rows * th + (rows + 1) * pad), BG_RGB)
    d = ImageDraw.Draw(sheet)
    for i, (label, path) in enumerate(images):
        r, c = divmod(i, cols)
        im = Image.open(path).convert("RGB").resize((tw, th), Image.Resampling.LANCZOS)
        ox = pad + c * (tw + pad)
        oy = pad + r * (th + pad)
        sheet.paste(im, (ox, oy))
        d.rectangle([ox + 8, oy + 8, ox + 220, oy + 36], fill=(7, 11, 24))
        d.text((ox + 16, oy + 14), label, fill=hex_rgb(CYAN))
    sheet.save(out_png, "PNG")


# ---------------------------------------------------------------------------
# PDF Generator (invoked via repo .venv/bin/python for ReportLab)
# ---------------------------------------------------------------------------
def build_pdf_with_repo_venv(manifest_path: Path):
    pdf_script = f"""
import json
from pathlib import Path
from reportlab.lib import colors
from reportlab.lib.pagesizes import landscape
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

manifest = json.loads(Path({str(manifest_path)!r}).read_text(encoding='utf-8'))
out_pdf = Path({str(PDF_OUT)!r})
out_pdf.parent.mkdir(parents=True, exist_ok=True)

PW, PH = landscape((297 * mm, 167 * mm))
c = canvas.Canvas(str(out_pdf), pagesize=(PW, PH))
c.setTitle("HyperSpace R&D Dicembre 2026 - Executive Keynote")
c.setAuthor("HyperSpace AGI")

# Page 1: Full-bleed cover plate + searchable vector metadata
c.drawImage(manifest['cover_png'], 0, 0, width=PW, height=PH)
c.setFillColor(colors.HexColor("#8D9BBD"))
c.setFont("Helvetica", 6.5)
c.drawString(12 * mm, 3.2 * mm, "HyperSpace R&D Dicembre 2026 | 0 B VRAM | 98.19% LOP3 Guard v2 | -84.8% Token ESPA | SIM_V2 18/18 | 3/3 PDF P0 | 121 Test PASS")
c.showPage()

def wrap_pdf(text, font_name, font_size, max_w):
    words = text.split()
    lines, cur = [], ""
    for w in words:
        cand = (cur + " " + w).strip()
        if c.stringWidth(cand, font_name, font_size) <= max_w or not cur:
            cur = cand
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines

for ch in manifest['chapters']:
    # Background
    c.setFillColor(colors.HexColor("#070B18"))
    c.rect(0, 0, PW, PH, stroke=0, fill=1)

    # Top bar
    c.setStrokeColor(colors.HexColor("#263454"))
    c.setLineWidth(0.7)
    c.line(12 * mm, PH - 13 * mm, PW - 12 * mm, PH - 13 * mm)
    c.setFillColor(colors.HexColor("#57E6D9"))
    c.setFont("Helvetica-Bold", 8.5)
    c.drawString(12 * mm, PH - 9.5 * mm, "[00]  HYPERSPACE AGI  ·  R&D EXECUTIVE BRIEFING  ·  DICEMBRE 2026")
    c.setFillColor(colors.HexColor("#8D9BBD"))
    c.setFont("Helvetica", 8)
    c.drawRightString(PW - 12 * mm, PH - 9.5 * mm, f"CAPITOLO {{ch['num']}} / 07  ·  COMMIT e7b6a54")

    # Left vector text column
    c.setFillColor(colors.HexColor(ch['accent']))
    c.setFont("Helvetica-Bold", 8)
    c.drawString(12 * mm, PH - 22 * mm, ch['kicker'])

    c.setFillColor(colors.HexColor("#F4F6FF"))
    c.setFont("Helvetica-Bold", 20)
    t_lines = wrap_pdf(ch['title'], "Helvetica-Bold", 20, 108 * mm)
    ty = PH - 31 * mm
    for ln in t_lines[:2]:
        c.drawString(12 * mm, ty, ln)
        ty -= 8 * mm

    c.setFillColor(colors.HexColor("#C3CDE6"))
    c.setFont("Helvetica", 9.5)
    s_lines = wrap_pdf(ch['subtitle'], "Helvetica", 9.5, 108 * mm)
    sy = ty - 1.5 * mm
    for ln in s_lines[:3]:
        c.drawString(12 * mm, sy, ln)
        sy -= 4.8 * mm

    # 3 KPI vector cards
    ky = PH - 84 * mm
    for kpi in ch['kpis']:
        c.setFillColor(colors.HexColor("#0D152A"))
        c.setStrokeColor(colors.HexColor("#263454"))
        c.roundRect(12 * mm, ky, 106 * mm, 16 * mm, 2 * mm, stroke=1, fill=1)
        c.setFillColor(colors.HexColor(kpi['color']))
        c.rect(12 * mm, ky + 2 * mm, 1.4 * mm, 12 * mm, stroke=0, fill=1)
        c.setFillColor(colors.HexColor("#8D9BBD"))
        c.setFont("Helvetica-Bold", 6.5)
        c.drawString(16.5 * mm, ky + 11.5 * mm, kpi['label'])
        c.setFillColor(colors.HexColor("#F4F6FF"))
        c.setFont("Helvetica-Bold", 14.5)
        c.drawString(16.5 * mm, ky + 4.8 * mm, kpi['value'])
        c.setFillColor(colors.HexColor(kpi['color']))
        c.setFont("Helvetica", 7.2)
        c.drawRightString(115 * mm, ky + 5.2 * mm, kpi['note'])
        ky -= 19 * mm

    # Bullets below KPIs
    by = ky + 13 * mm
    c.setFillColor(colors.HexColor("#C3CDE6"))
    c.setFont("Helvetica", 7.8)
    for b in ch['pdf_bullets']:
        for bi, bl in enumerate(wrap_pdf(b, "Helvetica", 7.8, 101 * mm)[:2]):
            prefix = "• " if bi == 0 else "  "
            c.drawString(13 * mm, by, prefix + bl)
            by -= 3.8 * mm
        by -= 1.6 * mm

    # Right high-res cropped architectural schematic
    c.drawImage(ch['diagram_png'], 124 * mm, 16 * mm, width=161 * mm, height=124.5 * mm, preserveAspectRatio=True)

    # Footer
    c.setFillColor(colors.HexColor("#8D9BBD"))
    c.setFont("Helvetica", 7)
    c.drawString(12 * mm, 6.5 * mm, "HyperSpace AGI · Flotta reale Mac M5 + HPOMEN RTX 3070 + ASUS RTX 5060 · 0 Cloud Tax")
    c.drawRightString(PW - 12 * mm, 6.5 * mm, f"Pagina {{int(ch['num']) + 1}} / 8")
    c.showPage()

c.save()
print(f"PDF saved: {{out_pdf}} ({{out_pdf.stat().st_size / 1e6:.2f}} MB)")
"""
    subprocess.run([str(REPO_PYTHON), "-c", pdf_script], check=True)


def main():
    parser = argparse.ArgumentParser(description="Build HyperSpace R&D Dec 2026 Keynote MP4 (+ optional PDF).")
    parser.add_argument("--tts", choices=("voicebox", "kokoro"), default="voicebox")
    parser.add_argument("--voice", default="voicebox:Albi ita")
    parser.add_argument("--skip-pdf", action="store_true")
    args = parser.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    PLATES_DIR.mkdir(parents=True, exist_ok=True)
    WORK_DIR.mkdir(parents=True, exist_ok=True)

    if args.tts == "voicebox":
        print(f"=== [1/5] Synthesizing neural Italian voiceover (Voicebox {args.voice}) ===")
        vo_items = synthesize_voicebox_batch(args.voice)
        print("=== [2/5] Mastering -14 LUFS audio (Voicebox + ducked Neuropulse ambient) ===")
    else:
        print("=== [1/5] Synthesizing neural Italian voiceover (Kokoro-82M im_nicola) ===")
        vo_items = synthesize_kokoro_batch()
        print("=== [2/5] Mastering -14 LUFS audio (im_nicola + ducked Neuropulse ambient) ===")
    master_wav, timeline, total_dur = build_master_audio(vo_items)
    print(f"Total keynote duration: {total_dur:.2f}s ({int(round(total_dur * FPS))} frames @ {FPS}fps)")

    print("=== [3/5] Rendering cover plate + 2x supersampled 1080p MP4 ===")
    bg_plate = build_bg_plate()
    cover_img = render_cover_plate(bg_plate)
    cover_png = OUT_DIR / "cover_16x9.png"
    cover_img.save(cover_png, "PNG")

    out_mp4 = OUT_DIR / "hyperspace_rd_dec2026_keynote.mp4"
    ff_cmd = [
        "ffmpeg", "-y",
        "-f", "rawvideo", "-pix_fmt", "rgb24",
        "-s", f"{W}x{H}", "-r", str(FPS),
        "-i", "-",
        "-i", str(master_wav),
        "-c:v", "libx264", "-preset", "medium", "-crf", "17",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-ar", str(SR), "-ac", "2",
        "-movflags", "+faststart",
        "-shortest",
        str(out_mp4),
    ]
    proc = subprocess.Popen(ff_cmd, stdin=subprocess.PIPE)
    assert proc.stdin is not None

    manifest_chapters = []
    sheet_items: List[Tuple[str, Path]] = [("COVER", cover_png)]

    for ci, (ch, tl) in enumerate(zip(CHAPTERS, timeline)):
        n_frames = int(round(tl["dur"] * FPS))
        plate_frame = max(0, int(n_frames * 0.82))
        slide_png = PLATES_DIR / f"slide_{ch['num']}.png"
        diag_png = PLATES_DIR / f"diagram_{ch['num']}.png"

        for fi in range(n_frames):
            local_t = fi / FPS
            global_t = tl["start"] + local_t
            img = render_chapter_frame(bg_plate, ch, ci, local_t, tl["dur"], global_t, total_dur)
            if fi == plate_frame:
                img.save(slide_png, "PNG")
                # Exact crop of right-hand schematic card (800..1832, 112..910)
                img.crop((800, 112, 1832, 910)).save(diag_png, "PNG")
            proc.stdin.write(img.tobytes())

        sheet_items.append((f"CH {ch['num']} · {ch['id']}", slide_png))
        manifest_chapters.append(
            {
                **ch,
                "start": tl["start"],
                "end": tl["end"],
                "dur": tl["dur"],
                "slide_png": str(slide_png),
                "diagram_png": str(diag_png),
            }
        )
        print(f"  Rendered chapter {ch['num']}/07 ({tl['dur']:.2f}s, {n_frames} frames)")

    proc.stdin.close()
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"ffmpeg failed with exit code {rc}")

    contact_png = OUT_DIR / "contact_sheet.png"
    build_contact_sheet(sheet_items, contact_png)

    manifest = {
        "title": "HyperSpace R&D Executive Briefing — Dicembre 2026",
        "date": "30 Dicembre 2026",
        "commit": "e7b6a54",
        "total_duration": round(total_dur, 2),
        "cover_png": str(cover_png),
        "mp4": str(out_mp4),
        "pdf": str(PDF_OUT),
        "contact_sheet": str(contact_png),
        "chapters": manifest_chapters,
    }
    manifest_path = OUT_DIR / "chapters_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")

    if not args.skip_pdf:
        print("=== [4/5] Building matching 8-slide widescreen 16:9 PDF ===")
        build_pdf_with_repo_venv(manifest_path)
    else:
        print("=== [4/5] Skipping PDF rebuild (--skip-pdf) ===")

    print("=== [5/5] Complete ===")
    print(f"  MP4:     {out_mp4} ({out_mp4.stat().st_size / 1e6:.2f} MB)")
    print(f"  PDF:     {PDF_OUT} ({PDF_OUT.stat().st_size / 1e6:.2f} MB)")
    print(f"  Cover:   {cover_png}")
    print(f"  Sheet:   {contact_png}")
    print(f"  Manifest:{manifest_path}")


if __name__ == "__main__":
    main()
