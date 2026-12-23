#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Hamlet v2 Deluxe — Elaborate Shakespearean Hip-Hop (Neffa 86-88 BPM vibe) + Anti-Metallic Mastering.

Pipeline:
1. OMEN Gemma 4 26B (:8889) crafts strictly metered English lyrics with internal multisyllabic
   rhymes, assonance, caesuras and breathing marks.
2. ASUS ACE Music V1 Flash (:23766) renders 2 spacious, minimalist, warm vocal A/B takes
   (max 3-4 instruments, zero harsh/metallic prompt triggers).
3. FFmpeg applies a targeted warm-analog / de-metallic mastering chain (taming 3.5-5.5 kHz
   neural vocoder ringing, gentle 14 kHz roll-off, warm low-end glue, -14 LUFS loudness).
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
sys.path.insert(0, str(ROOT))

from integrations.ace_step import AceMusicClient, MusicRequest

OMEN_GEMMA_BASE = "http://100.104.238.125:8889"
ASUS_ACE_URL = "http://100.64.31.18:23766"
OUT_DIR = ROOT / "data" / "music" / "poetry_hiphop" / "hamlet_v2_deluxe"
FFMPEG = "/opt/homebrew/bin/ffmpeg"

HAMLET_PROMPT = """You are a master lyricist and Shakespearean scholar writing an elaborate, deeply poetic, modern English hip-hop adaptation of Hamlet's "To be, or not to be" soliloquy.

Creative direction:
- Vibe: unhurried, hypnotic, late-night 90s boom-bap (classic Italian 86 BPM head-nod groove — warm, thoughtful, heavy gravity, zero aggression).
- Craft: keep Shakespeare's full philosophical arc (the dilemma of endurance vs. oblivion, the dread of the undiscovered country, the whips and scorns of time, conscience making cowards of us all, thought stalling action).
- Syntax & rhythm: write rich, elevated, yet completely natural spoken English. Every bar should be 12 to 15 syllables so a vocalist can ride an 86 BPM swung beat effortlessly without rushing.
- Sound devices: weave tight INTERNAL multisyllabic rhymes, assonance, consonance, and subtle alliteration inside the lines — not just predictable end-rhymes.
- Vocal phrasing: use commas, em-dashes (—), and short pauses naturally where the rapper takes a breath.
- Structure: use EXACTLY these section tags:
  [Intro] (2 sparse reflective lines)
  [Verse 1] (8 rich bars: dilemma, slings and arrows, sea of troubles, sleep and perchance to dream)
  [Chorus] (4 hypnotic memorable lines anchored on "to be, or not to be" and the mortal coil)
  [Verse 2] (8 rich bars: whips and scorns of time, proud man's contumely, bare bodkin, undiscovered country)
  [Chorus] (4 lines — same core hook, slightly deeper weight)
  [Bridge] (4 slower contemplative lines: conscience, pale cast of thought, losing the name of action)
  [Outro] (2 calm closing lines for a smooth fade-out)

Strict negative rules:
- NEVER mention BPM, beats, drums, snare, bassline, rap, hip-hop, Shakespeare, or musical terms.
- NEVER include parenthetical stage directions like (pause) or (beat drops).
- ZERO AI clichés (never use "tapestry", "not just X but Y", "echoes of", "delve", "neon").
- Output ONLY the lyrics with the section tags."""

TAKES: List[Dict[str, Any]] = [
    {
        "slug": "hamlet_v2_takeA_neffa86_baritone",
        "label": "Take A — Baritono caldo intimo (86 BPM, Rhodes minimal)",
        "bpm": 86,
        "caption": (
            "Warm relaxed 90s laid-back boom-bap hip hop, 86 BPM unhurried swung groove, "
            "minimalist spacious arrangement with warm Fender Rhodes electric piano chords, "
            "deep round electric bass, soft muted acoustic drums. "
            "Intimate dry close-mic deep baritone male vocal, calm thoughtful delivery, "
            "natural human breathing, smooth rounded diction, warm analog studio recording, "
            "silky treble, gentle fade-out ending"
        ),
    },
    {
        "slug": "hamlet_v2_takeB_neffa88_velvet",
        "label": "Take B — Voce vellutata jazz-hop (88 BPM, piano + tromba sorda)",
        "bpm": 88,
        "caption": (
            "Smooth nostalgic 90s jazz-hop boom-bap, 88 BPM mellow hypnotic groove, "
            "minimalist arrangement with warm acoustic grand piano, soft upright bass, "
            "gentle brushed drums, occasional muted trumpet phrase. "
            "Warm velvet male vocal recorded close to a tube microphone, poised unhurried phrasing, "
            "subtle emotional depth, clean warm studio mix, soft natural highs, smooth ending"
        ),
    },
]


def _generate_lyrics() -> str:
    models = json.loads(urllib.request.urlopen(OMEN_GEMMA_BASE + "/v1/models", timeout=5).read())
    model_id = models["data"][0]["id"]
    payload = json.dumps({
        "model": model_id,
        "messages": [{"role": "user", "content": HAMLET_PROMPT}],
        "max_tokens": 1400,
        "temperature": 0.78,
        "chat_template_kwargs": {"enable_thinking": False},
        "stream": False,
    }).encode("utf-8")
    req = urllib.request.Request(
        OMEN_GEMMA_BASE + "/v1/chat/completions",
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    data = json.loads(urllib.request.urlopen(req, timeout=180).read().decode("utf-8", "replace"))
    text = str(((data.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
    cleaned = [ln for ln in text.splitlines() if not (ln.strip().startswith("(") and ln.strip().endswith(")"))]
    return "\n".join(cleaned).strip()


def _master_warm_analog(raw_mp3: Path, mastered_mp3: Path) -> None:
    """Apply a gentle de-metallic / warm-analog mastering chain via FFmpeg."""
    # 1. Remove sub-rumble below 32 Hz
    # 2. Slight warm body boost at 140 Hz (+1.5 dB)
    # 3. Surgical dip at 4.2 kHz (-2.6 dB) and 6.8 kHz (-2.0 dB) where neural vocoder metallic ringing sits
    # 4. Gentle soft roll-off above 13.5 kHz (-3 dB) to smooth digital/robotic fizz
    # 5. Subtle glue compression + EBU R128 loudness normalization (-14 LUFS)
    af = (
        "highpass=f=32,"
        "equalizer=f=140:t=q:w=1.1:g=1.5,"
        "equalizer=f=4200:t=q:w=2.0:g=-2.6,"
        "equalizer=f=6800:t=q:w=2.2:g=-2.0,"
        "highshelf=f=13500:t=q:w=0.7:g=-3.0,"
        "acompressor=threshold=-18dB:ratio=2.2:attack=18:release=180:makeup=1.5,"
        "loudnorm=I=-14:TP=-1.5:LRA=11"
    )
    subprocess.run(
        [
            FFMPEG, "-y", "-v", "error",
            "-i", str(raw_mp3),
            "-af", af,
            "-c:a", "libmp3lame", "-b:a", "320k",
            str(mastered_mp3),
        ],
        check=True,
    )


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    lyrics_file = OUT_DIR / "hamlet_v2_lyrics.txt"

    print("[1/3] Genero testo Hamlet v2 Deluxe con OMEN Gemma 4 26B (:8889)...", flush=True)
    lyrics = _generate_lyrics()
    lyrics_file.write_text(lyrics + "\n", encoding="utf-8")
    print(f"[OK] Testo salvato in {lyrics_file} ({len(lyrics.splitlines())} righe)\n", flush=True)
    print(lyrics, flush=True)
    print("\n" + "=" * 60, flush=True)

    client = AceMusicClient(base_url=ASUS_ACE_URL, backend="v1_flash", timeout=60)
    for take in TAKES:
        raw_mp3 = OUT_DIR / f"{take['slug']}_raw.mp3"
        mastered_mp3 = OUT_DIR / f"{take['slug']}_mastered.mp3"
        md_file = OUT_DIR / f"{take['slug']}.md"

        md_file.write_text(
            f"# Hamlet v2 Deluxe — {take['label']}\n\n"
            f"- **Autore**: `William Shakespeare (adapted via OMEN Gemma 4 26B)`\n"
            f"- **BPM**: `{take['bpm']}` · **Lingua**: `en`\n"
            f"- **Caption**: `{take['caption']}`\n\n"
            f"## Testo Adattato\n\n{lyrics}\n",
            encoding="utf-8",
        )

        print(f"[2/3] Invio {take['slug']} ({take['bpm']} BPM) ad ASUS V1 Flash...", flush=True)
        req = MusicRequest(
            caption=take["caption"],
            lyrics=lyrics,
            language="en",
            bpm=take["bpm"],
            duration=None,  # auto-duration prevents abrupt cutoff
            streaming=True,
            workspace="default",
        )
        res = client.generate_and_download(req, raw_mp3, poll_interval_s=6.0, max_wait_s=600.0)
        if res.status == "complete" and raw_mp3.exists():
            mb = raw_mp3.stat().st_size / 1_000_000
            print(f"[OK] Raw salvato: {raw_mp3.name} ({mb:.2f} MB) -> applico mastering anti-metallico...", flush=True)
            _master_warm_analog(raw_mp3, mastered_mp3)
            mb_m = mastered_mp3.stat().st_size / 1_000_000
            print(f"[3/3] [DONE] Mastered salvato: {mastered_mp3.name} ({mb_m:.2f} MB)", flush=True)
        else:
            print(f"[ERR] {take['slug']}: status={res.status} err={res.error}", flush=True)

    print("=== HAMLET V2 DELUXE COMPLETATO ===", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
