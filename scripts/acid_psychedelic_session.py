#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Acid Psychedelic Vol. 1 — Autonomous Hi-Res (48 kHz / 24-bit FLAC + 320k MP3 + Synesthesia Blend) Session.

- Track 01 starts IMMEDIATELY on ASUS ACE Music (:23766) with handcrafted ACID.md psychedelic lyrics.
- Tracks 02..N use OMEN Gemma 4 26B (:8889, fallback Mac Ollama gemma4:12b) with ACID.md Mode-3
  seeded micro-trip prompts to craft vivid, singable psychedelic poetry (EN & smooth IT).
- Every track gets:
    1) Native 48 kHz / 24-bit FLAC + 320k MP3 warm psychedelic mastering
    2) Synesthesia analysis JSON (*_synesthesia_map.json)
    3) Subtle binaural copper-wire sonic halo blend (*_acid_blend.flac & *_acid_blend.mp3)
    4) Automatic live rebuild of public-site/radio/manifest.json
- Respects `data/music/acid_psychedelic_vol1/PAUSE` sentinel file between tracks.
- Safe for ASUS 8 GB VRAM: uses extra={"num_inference_steps": 24, "sampler_mode": "ab3"} (no style_slot).
"""
from __future__ import annotations

import argparse
import json
import random
import re
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from integrations.ace_step import AceMusicClient, MusicRequest
from integrations.synesthesia.engine import (
    analyze_audio_synesthesia,
    blend_sonic_bed_ffmpeg,
    generate_sonic_texture_wav,
)

ASUS_ACE_URL = "http://100.64.31.18:23766"
OMEN_URL = "http://100.104.238.125:8889"
OMEN_MODEL = "unsloth/gemma-4-26B-A4B-it-GGUF"
MAC_OLLAMA_URL = "http://127.0.0.1:11434"
MAC_MODEL = "gemma4:12b"

OUT_DIR = ROOT / "data" / "music" / "acid_psychedelic_vol1"
LOG_FILE = OUT_DIR / "session.log"
PAUSE_FILE = OUT_DIR / "PAUSE"
FFMPEG = "/opt/homebrew/bin/ffmpeg"

PSYCH_STYLES: List[Dict[str, Any]] = [
    {
        "key": "acid_kingston_spring_dub",
        "bpm": 74,
        "binaural_hz": 4.0,
        "caption": (
            "Psychedelic deep Kingston roots dub reggae, 74 BPM slow hypnotic one-drop groove, "
            "enormous warm round sub-bass, shimmering metallic spring reverb tails on crisp rimshots, "
            "swirling analog phaser on off-beat guitar skank, cavernous tape delay echoes, misty crystalline pads. "
            "Smooth dreamy hazy vocal delivery, intimate and expansive, zero harshness."
        ),
    },
    {
        "key": "pink_cosmos_space_dub",
        "bpm": 72,
        "binaural_hz": 4.0,
        "caption": (
            "Pink-Floydian cosmic space dub, 72 BPM floating hypnotic pulse, soaring warm tape-delay electric guitar swells, "
            "lush Mellotron choir pads, warm Hammond B3 organ chords, deep round sub-bass and spacious analog reverb. "
            "Dreamy whisper-smooth meditative vocals drifting through starlight, warm analog tape saturation."
        ),
    },
    {
        "key": "liquid_doors_organ_psych",
        "bpm": 78,
        "binaural_hz": 6.0,
        "caption": (
            "Warm late-1960s psychedelic liquid groove, 78 BPM hypnotic vintage drum pocket, "
            "swirling Vox Continental and Fender Rhodes electric organ chords, elastic warm bassline, "
            "subtle rotary speaker shimmer and analog spring echo. Intimate poetic baritone vocal delivery, rich vinyl warmth."
        ),
    },
    {
        "key": "mystic_sitar_raga_dub",
        "bpm": 75,
        "binaural_hz": 4.0,
        "caption": (
            "Mystical psychedelic sitar raga dub, 75 BPM deep slow one-drop pocket, "
            "resonant acoustic sitar phrases echoing in analog tape delay, warm tanpura harmonic drone, "
            "gentle tabla hand percussion fused with heavy round Kingston sub-bass. Smooth trance-like vocals, zero harshness."
        ),
    },
    {
        "key": "kraut_motorik_phaser_chill",
        "bpm": 90,
        "binaural_hz": 10.0,
        "caption": (
            "Hypnotic warm krautrock motorik chill dub, 90 BPM steady trance-like analog drums, "
            "soft tape-saturated modular synth arpeggios through liquid phaser, warm rounded bassline, "
            "vast cavernous analog reverb space. Calm dreamy detached poetic vocals, analog warmth."
        ),
    },
    {
        "key": "psybient_forest_shimmer",
        "bpm": 80,
        "binaural_hz": 6.0,
        "caption": (
            "Organic psybient forest dub, 80 BPM gentle hypnotic downtempo groove, "
            "soft wooden clicks, warm copper wind chimes, lush evolving ambient synth pads, "
            "deep round fretless sub-bass and echoing dub delays. Tender airy hypnotic vocal delivery, silky warm mix."
        ),
    },
]

ACID_SEEDS: List[Tuple[str, str, str]] = [
    ("Liquid Mirrors on the Sacred River", "en", "prism light splitting across dark cedar water ripples at twilight"),
    ("Vacuum Tubes Breathing Honey", "en", "warm amber glow inside glass triode valves humming at 60 Hz"),
    ("Mycelium Beneath the Old Oak", "en", "thin white root threads passing tiny electrical pulses through damp soil"),
    ("Riflessi di Mercurio sul Lago", "it", "gocce di luce argentea che rimbalzano lente su un lago calmo di notte"),
    ("Sitar Overtones in Copper Fog", "en", "a brass sitar string vibrating sideways until one note splits into five"),
    ("Desert Starlight on Obsidian", "en", "cold black volcanic glass holding the heat of a vanished afternoon sun"),
    ("Orologi Liquidi nel Vento Caldo", "it", "lancette sottili che si piegano dentro una brezza calda di sera"),
    ("Ice Caves and Tape Saturation", "en", "frost needles growing outward on a steel spring inside a quiet cave"),
    ("Lanterns of the Midnight Reef", "en", "slow bioluminescent waves pulsing in sync with a deep distant heartbeat"),
    ("Vetro Ambrato e Fumo di Cedro", "it", "fumo lento che disegna spirali dorate davanti a una finestra accesa"),
    ("Saturn Rings in Analog Echo", "en", "tiny ice pebbles drifting in concentric rings around a quiet giant"),
    ("The Half-Second Before the Echo", "en", "the still silence between a wooden rimshot and its first steel reflection"),
]

TRACK_01_LYRICS = """[Intro]
Close your eyes... watch the water bend...
A prism opens where the dark roots end...

[Verse 1]
Drop of silver falling on the sacred river bend,
Every ripple turns into a rainbow without end,
Cedar shadows breathing slow beside the mossy stone,
Copper wire humming low in a frequency our own.

[Hook]
Liquid mirrors on the sacred river tonight,
Colors drifting sideways in the warm spring light,
Sub-bass rolling gently through the quiet midnight air,
Every echo blooming like a flower everywhere.

[Verse 2]
Watch the amber filament glow soft inside the glass,
Counting all the centuries that drift away and pass,
Nothing lost inside the tape, nothing out of tune,
Just a slow magnetic tide beneath a violet moon.

[Outro]
Liquid mirrors... sacred river...
Watch the echo bend... and float away..."""


def _log(msg: str) -> None:
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    print(line, flush=True)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def _tcp_alive(url: str, timeout: float = 3.0) -> bool:
    try:
        m = re.match(r"https?://([^:/]+)(?::(\d+))?", url)
        if not m:
            return False
        host = m.group(1)
        port = int(m.group(2) or (443 if url.startswith("https") else 80))
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except Exception:
        return False


def _sanitize_lyrics(text: str) -> str:
    # Remove markdown code fences and inline parenthetical stage directions like (echo), (whisper), (bass drop)
    cleaned = re.sub(r"```[a-zA-Z]*", "", text).replace("```", "")
    lines: List[str] = []
    for raw in cleaned.splitlines():
        ln = raw.strip()
        if not ln:
            lines.append("")
            continue
        if ln.startswith(("#", "---", "Note:", "Here are")):
            continue
        # Preserve section tags [Intro], [Verse 1], [Hook], [Bridge], [Outro]
        if re.match(r"^\[[A-Za-z0-9\s-]+\]$", ln):
            lines.append(ln)
            continue
        ln = re.sub(r"\((?:echo|delay|reverb|bass|whisper|soft|fade|drum|guitar|sitar|organ|fx|pause|silence)[^)]*\)", "", ln, flags=re.I)
        ln = re.sub(r"\s{2,}", " ", ln).strip()
        if ln:
            lines.append(ln)
    out = "\n".join(lines).strip()
    out = re.sub(r"\n{3,}", "\n\n", out)
    return out


def _chat_llm(prompt: str) -> Optional[str]:
    # 1. Try OMEN Gemma 4 26B (:8889)
    if _tcp_alive(OMEN_URL, timeout=2.5):
        try:
            body = json.dumps({
                "model": OMEN_MODEL,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.92,
                "max_tokens": 520,
            }).encode("utf-8")
            req = urllib.request.Request(
                f"{OMEN_URL}/v1/chat/completions",
                data=body,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=180.0) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                txt = data["choices"][0]["message"]["content"]
                if txt and len(txt.strip()) > 80:
                    _log(f"[LLM] OMEN {OMEN_MODEL} OK ({len(txt)} chars)")
                    return txt
        except Exception as exc:
            _log(f"[LLM-WARN] OMEN fallback -> Mac Ollama ({exc})")

    # 2. Fallback: Mac Ollama gemma4:12b
    if _tcp_alive(MAC_OLLAMA_URL, timeout=2.0):
        try:
            body = json.dumps({
                "model": MAC_MODEL,
                "prompt": prompt,
                "stream": False,
                "options": {"temperature": 0.9, "num_predict": 520},
            }).encode("utf-8")
            req = urllib.request.Request(
                f"{MAC_OLLAMA_URL}/api/generate",
                data=body,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=180.0) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                txt = data.get("response", "")
                if txt and len(txt.strip()) > 80:
                    _log(f"[LLM] Mac Ollama {MAC_MODEL} OK ({len(txt)} chars)")
                    return txt
        except Exception as exc:
            _log(f"[LLM-WARN] Mac Ollama failed ({exc})")
    return None


def _craft_acid_lyrics(title: str, lang: str, seed_obj: str, style_key: str) -> str:
    lang_note = (
        "Scrivi in ITALIANO morbido, musicale, ricco di vocali aperte e immagini sensoriali ipnotiche."
        if lang == "it"
        else "Write in warm, hypnotic, musical ENGLISH with smooth vowels and vivid literal imagery."
    )
    prompt = (
        f"You are writing singable psychedelic dub lyrics inspired by the ACID.md method: "
        f"zoom closely into ONE literal sensory object until it holds the whole sky, then shrink gently back.\n"
        f"Title: {title}\n"
        f"Focus object: {seed_obj}\n"
        f"Musical style: {style_key}\n"
        f"{lang_note}\n"
        f"Structure strictly using ONLY these exact section tags:\n"
        f"[Intro]\n[Verse 1]\n[Hook]\n[Verse 2]\n[Outro]\n"
        f"Rules: 2-4 concise singable lines per section. NO stage directions, NO parentheses like (echo) or (whisper), NO markdown commentary, NO title line. Output lyrics only."
    )
    raw = _chat_llm(prompt)
    if raw:
        cleaned = _sanitize_lyrics(raw)
        if len(cleaned) >= 120 and "[Verse" in cleaned:
            return cleaned
    # Safe poetic fallback
    return TRACK_01_LYRICS


def _master_psych_dub(raw_audio: Path, out_flac: Path, out_mp3: Path) -> None:
    """Warm psychedelic dub mastering chain preserving native 48 kHz / 24-bit FLAC + 320k MP3."""
    af = (
        "highpass=f=28,"
        "equalizer=f=70:t=q:w=1.1:g=2.4,"
        "equalizer=f=120:t=q:w=1.0:g=1.6,"
        "equalizer=f=4200:t=q:w=2.0:g=-2.5,"
        "highshelf=f=13000:t=q:w=0.7:g=-2.8,"
        "acompressor=threshold=-18dB:ratio=2.0:attack=24:release=240:makeup=1.5,"
        "loudnorm=I=-14:TP=-1.5:LRA=11"
    )
    subprocess.run(
        [
            FFMPEG, "-y", "-v", "error", "-i", str(raw_audio),
            "-af", af,
            "-ar", "48000", "-ac", "2", "-sample_fmt", "s32", "-bits_per_raw_sample", "24",
            "-c:a", "flac", "-compression_level", "8",
            str(out_flac),
        ],
        check=True,
    )
    subprocess.run(
        [FFMPEG, "-y", "-v", "error", "-i", str(out_flac), "-c:a", "libmp3lame", "-b:a", "320k", str(out_mp3)],
        check=True,
    )


def _slugify(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")[:40]


def _wait_asus_ready() -> bool:
    for attempt in range(1, 20):
        try:
            req = urllib.request.Request(f"{ASUS_ACE_URL}/api/info", headers={"Host": "127.0.0.1:23765"})
            with urllib.request.urlopen(req, timeout=5.0) as resp:
                info = json.loads(resp.read().decode("utf-8"))
                if info.get("readiness") == "ready":
                    _log(f"[ASUS] READY! device={info.get('audio_device')} precision={info.get('flash_precision')}")
                    return True
                _log(f"[ASUS] readiness={info.get('readiness')} (attempt {attempt})")
        except Exception as exc:
            _log(f"[ASUS] wait ({exc}) attempt {attempt}")
        time.sleep(6)
    return False


def main() -> int:
    parser = argparse.ArgumentParser(description="Acid Psychedelic Vol. 1 Generator")
    parser.add_argument("--max-tracks", type=int, default=12, help="Numero massimo di tracce da generare")
    parser.add_argument("--no-radio-rebuild", action="store_true", help="Non aggiornare manifest.json dopo ogni traccia")
    args = parser.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    _log(f"=== ACID PSYCHEDELIC VOL. 1 — START (max_tracks={args.max_tracks}, 48kHz/24-bit FLAC + Synesthesia Blend) ===")

    if not _wait_asus_ready():
        _log("[FATAL] ASUS ACE Music non raggiungibile su 100.64.31.18:23766")
        return 1

    client = AceMusicClient(base_url=ASUS_ACE_URL, backend="v1_flash", timeout=60)
    existing = len(list(OUT_DIR.glob("acid_*_mastered.flac")))
    start_num = existing + 1

    for idx in range(start_num, start_num + args.max_tracks):
        if PAUSE_FILE.exists():
            _log(f"[PAUSE] Trovato {PAUSE_FILE} — sospensione pulita dopo {idx - start_num} nuove tracce.")
            break

        seed_title, lang, seed_obj = ACID_SEEDS[(idx - 1) % len(ACID_SEEDS)]
        style = PSYCH_STYLES[(idx - 1) % len(PSYCH_STYLES)]
        slug = _slugify(seed_title)
        prefix = f"acid_{idx:03d}_{time.strftime('%H%M%S')}_{slug}_{style['key']}"

        if idx == 1:
            lyrics = TRACK_01_LYRICS
            _log(f"[TRACK {idx:03d}] Handcrafted ACID.md Track 01: '{seed_title}' ({style['key']}, {style['bpm']} BPM)")
        else:
            _log(f"[TRACK {idx:03d}] Generazione testo ACID.md per '{seed_title}' ({lang}, {style['key']})...")
            lyrics = _craft_acid_lyrics(seed_title, lang, seed_obj, style["key"])

        raw_flac = OUT_DIR / f"{prefix}_raw.flac"
        out_flac = OUT_DIR / f"{prefix}_mastered.flac"
        out_mp3 = OUT_DIR / f"{prefix}_mastered.mp3"
        blend_flac = OUT_DIR / f"{prefix}_acid_blend.flac"
        blend_mp3 = OUT_DIR / f"{prefix}_acid_blend.mp3"
        bed_wav = OUT_DIR / f"{prefix}_bed.wav"
        syn_json = OUT_DIR / f"{prefix}_synesthesia_map.json"
        md_file = OUT_DIR / f"{prefix}.md"

        md_file.write_text(
            f"# {seed_title} ({style['key'].replace('_', ' ').title()})\n\n"
            f"- **Autore**: `00MESH · Acid Lab`\n"
            f"- **Genere**: `acid`\n"
            f"- **Lingua**: `{lang}` · **BPM**: `{style['bpm']}`\n"
            f"- **Focus ACID.md**: `{seed_obj}`\n"
            f"- **Caption**: `{style['caption']}`\n\n"
            f"## Testo\n\n{lyrics}\n",
            encoding="utf-8",
        )

        t0 = time.time()
        _log(f"[TRACK {idx:03d}] Invio ad ASUS ACE Music ({style['bpm']} BPM, 48k/24b FLAC, no style_slot)...")
        try:
            req = MusicRequest(
                caption=style["caption"],
                lyrics=lyrics,
                language=lang,
                bpm=style["bpm"],
                duration=None,
                streaming=True,
                workspace="default",
                extra={"num_inference_steps": 24, "sampler_mode": "ab3"},
            )
            res = client.generate_and_download(req, raw_flac, poll_interval_s=4.0, max_wait_s=600.0)
            actual_raw = Path(res.audio_path) if res.audio_path else raw_flac
            if res.status != "complete" or not actual_raw.exists():
                _log(f"[TRACK {idx:03d}] [ERR] status={res.status} err={res.error}")
                md_file.unlink(missing_ok=True)
                continue

            _master_psych_dub(actual_raw, out_flac, out_mp3)

            # Synesthesia analysis + subtle binaural copper halo blend
            profile = analyze_audio_synesthesia(out_flac, bpm=float(style["bpm"]), fps=10.0, palette="acid_psych_dub")
            profile.save_json(syn_json)
            generate_sonic_texture_wav(bed_wav, duration_s=12.0, bpm=float(style["bpm"]), root_hz=108.0, binaural_hz=style["binaural_hz"])
            blend_sonic_bed_ffmpeg(out_flac, bed_wav, blend_flac, bed_volume=0.15)
            blend_sonic_bed_ffmpeg(out_flac, bed_wav, blend_mp3, bed_volume=0.15)
            bed_wav.unlink(missing_ok=True)

            dt = time.time() - t0
            _log(
                f"[TRACK {idx:03d}] [OK] ✓ {out_flac.name} ({out_flac.stat().st_size / 1e6:.2f} MB FLAC) "
                f"+ {blend_mp3.name} ({blend_mp3.stat().st_size / 1e6:.2f} MB MP3) in {dt:.1f}s"
            )

            if not args.no_radio_rebuild:
                subprocess.run([sys.executable, str(ROOT / "scripts" / "build_radio_manifest.py")], check=False)
        except Exception as exc:
            _log(f"[TRACK {idx:03d}] [ERR] {exc}")
            md_file.unlink(missing_ok=True)

        time.sleep(3)

    _log("=== ACID PSYCHEDELIC VOL. 1 — TERMINATO ===")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
