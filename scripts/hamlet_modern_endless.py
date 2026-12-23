#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Hamlet Modern Endless Lab — Continuous Rap / Hip-Hop / Trap Remix Variations on PyTorch + CUDA.

Takes the user's viral modern English Hamlet lyrics as the canonical seed and continuously:
1. Uses OMEN Gemma 4 26B (:8889) to craft a fresh lyrical/vocal/chorus variation
   (new hook phrasing, modulated emotion, internal rhymes, ad-libs, breathing pauses).
2. Rotates through 8 clean, spacious Rap / Hip-Hop / Trap production styles (zero metallic triggers).
3. Generates on ASUS ACE Music PyTorch + CUDA (:23766, 24 steps, ab3).
4. Saves both `_raw.mp3` and warm anti-metallic `_mastered.mp3` + `.md` lyrics file.
"""
from __future__ import annotations

import json
import random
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
OUT_DIR = ROOT / "data" / "music" / "poetry_hiphop" / "hamlet_modern_endless"
FFMPEG = "/opt/homebrew/bin/ffmpeg"

GOSPEL_INTRO_LYRICS = "[Intro]\nOh, to be... or not to be...\nYeah, Lord, tell me..."
GOSPEL_INTRO_DIRECTION = (
    "Opens with a wide open raspy gritty gospel vocal with raw chest resonance "
    "over a muffled heartbeat kick and warm dark rushing sub-bass, then transitions into: "
)

BASE_LYRICS = """[Intro]
Oh, to be... or not to be...
Yeah, Lord, tell me...

[Verse 1]
To be or not to be, that's the question, yo,
Do I take the hits that fate throws, tough it out slow,
Or grab my weapons, face the whole sea of pain,
Fight it till it ends, break the chain?

To die, to sleep, nothing more, that's the deal,
One long sleep and the heartache's gone, no more to feel,
A thousand shocks this flesh was born to take,
Sounds like a finish I'd be glad to make.

[Hook]
But sleep means dreaming, and that's where I stall,
What comes after death? Man, what if it's all
Nightmares in the dark when I'm out of this skin?
That doubt's got me stuck, so I stay in the spin.

[Verse 2]
Who'd put up with the whips and the scorn of the time,
The boss on your neck, the proud man's crime,
Love that ghosts you, the courts that stall,
Big shots with power treating good people small?

When one clean blade could cut the whole thing loose,
Who'd keep grinding, sweating, taking the abuse?
But the fear of what's next, that unmapped land,
Nobody's come back, so we hold where we stand.

[Hook]
But sleep means dreaming, and that's where I stall,
What comes after death? Man, what if it's all
Nightmares in the dark when I'm out of this skin?
That doubt's got me stuck, so I stay in the spin.

[Outro]
Overthinking makes cowards of us all,
Bold plans turn pale and begin to stall,
Big moves lose momentum, drift off track,
And "action" is a word we never get back."""

STYLES: List[Dict[str, Any]] = [
    {
        "tag": "boombap_90s_east",
        "bpm": 90,
        "mood": "gritty reflective New York 90s storytelling",
        "caption": (
            "Classic 1990s East Coast boom-bap hip hop, 90 BPM swung punchy drums, "
            "minimal spacious arrangement with warm chopped piano chords, deep round bassline. "
            "Authoritative grounded male English rap vocal, dry close-mic presence, "
            "natural breath and confident internal rhyme cadence, warm analog studio mix, silky highs"
        ),
    },
    {
        "tag": "neffa_jazzhop_86",
        "bpm": 86,
        "mood": "laid-back nonchalant late-night philosophical swagger",
        "caption": (
            "Warm relaxed 90s jazz-hop boom-bap, 86 BPM unhurried head-nod groove, "
            "minimal spacious arrangement with mellow Fender Rhodes chords, upright bass, soft acoustic drums. "
            "Effortless nonchalant velvet male English vocal, liquid connected phrasing, "
            "warm analog tube mic recording, silky treble, gentle fade-out"
        ),
    },
    {
        "tag": "dark_trap_138",
        "bpm": 138,
        "mood": "intense moody defiant modern trap energy",
        "caption": (
            "Dark atmospheric modern trap rap, 138 BPM deep booming 808 sub bass, "
            "clean rolling hi-hats, brooding minor grand piano motif, hard-hitting snare. "
            "Intense commanding English male rap vocal with dynamic flow switches and controlled anger, "
            "dry close-mic vocal clarity, heavy clean studio mix, smooth ending"
        ),
    },
    {
        "tag": "westcoast_gfunk_94",
        "bpm": 94,
        "mood": "cool defiant smooth West Coast street wisdom",
        "caption": (
            "Smooth 1990s West Coast G-funk hip hop, 94 BPM relaxed bouncy groove, "
            "minimal spacious arrangement with warm analog bass synth, subtle smooth Rhodes, punchy snare. "
            "Cool charismatic unbothered male English rap vocal, confident relaxed swagger, "
            "warm analog studio recording, silky highs, smooth fade-out"
        ),
    },
    {
        "tag": "gospel_soul_hiphop_88",
        "bpm": 88,
        "mood": "raw emotional confession rising into soaring gospel hook",
        "caption": (
            "Cinematic soulful gospel hip hop, 88 BPM deep warm heartbeat pulse, "
            "minimal spacious arrangement with warm organ chords, deep round bass, soft organic drums, "
            "airy subtle backing choir on the hook. "
            "Open raspy emotional male English rap vocal with heartfelt gospel grit on the chorus, "
            "warm analog studio mix, silky highs, smooth fade-out"
        ),
    },
    {
        "tag": "underground_detroit_96",
        "bpm": 96,
        "mood": "sharp raw focused underground lyricist",
        "caption": (
            "Gritty minimalist underground hip hop, 96 BPM tight head-nodding drums, "
            "deep warm bass, sparse haunting piano loop. "
            "Focused raspy male English rap vocal, tight pocket delivery, heavy emphasis on key words, "
            "dry close-mic studio presence, warm analog mix, smooth ending"
        ),
    },
    {
        "tag": "melodic_trap_132",
        "bpm": 132,
        "mood": "melancholic hypnotic late-night melodic trap",
        "caption": (
            "Emotional late-night melodic trap, 132 BPM warm deep 808 glide, "
            "spacious clean ambient electric guitar chords, subtle crisp hi-hats, soft snare. "
            "Expressive half-sung half-rapped male English vocal, intimate vulnerability and smooth melody on the hook, "
            "warm analog mix, silky treble, smooth fade-out"
        ),
    },
    {
        "tag": "cinematic_boombap_92",
        "bpm": 92,
        "mood": "epic stoic theatrical monologue over heavy drums",
        "caption": (
            "Cinematic orchestral boom-bap hip hop, 92 BPM deep heavy drums, "
            "spacious arrangement with warm grand piano, deep upright bass, low cello swells. "
            "Commanding baritone male English rap vocal, deliberate pauses and rising dramatic intensity, "
            "warm analog studio mix, silky highs, smooth fade-out"
        ),
    },
]

EXPRESSION_TWISTS: List[str] = [
    "Rewrite the [Hook] to be more anthemic and memorable, add subtle short ad-libs (e.g. 'yeah', 'hold up', 'listen') and sharpen the internal rhymes in Verse 2.",
    "Make the delivery moodier, quieter, and more introspective — lengthen the pauses with commas and em-dashes, keep the hook hypnotic and haunted.",
    "Make the verses punchier and more defiant/angry toward the 'boss on your neck' and 'big shots with power', turning the hook into a bold rallying cry.",
    "Modulate the rhythm with a looser, wavy, effortless late-night cadence — add a short [Bridge] before the final Outro reflecting on overthinking.",
    "Keep the exact iconic opening ('To be or not to be, that's the question') and rework the chorus with fresh imagery of shadow, sleep, and waking up.",
]


def _log(msg: str) -> None:
    print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}", flush=True)


def _generate_variation(style: Dict[str, Any], twist: str, idx: int) -> str:
    prompt = (
        f"You are a master hip-hop songwriter creating Variation #{idx} of this viral modern English Hamlet rap track.\n"
        f"Style / Mood: {style['tag']} ({style['bpm']} BPM) — {style['mood']}.\n"
        f"Specific creative twist for this take: {twist}\n\n"
        f"BASE LYRICS:\n{BASE_LYRICS}\n\n"
        "Strict rules:\n"
        "- Preserve the core modern Shakespearean meaning (enduring fate's hits, sleep/dreaming doubt, whips/scorns/power/love/courts, bare blade, unmapped land, overthinking making cowards of us all).\n"
        "- Keep the language punchy, natural, modern spoken English — crisp internal rhymes, zero archaic stiffness.\n"
        "- Use exact section tags: [Intro], [Verse 1], [Hook], [Verse 2], [Hook], [Outro] (plus optional [Bridge]).\n"
        "- ALWAYS keep the exact [Intro] lines verbatim:\n"
        "  Oh, to be... or not to be...\n"
        "  Yeah, Lord, tell me...\n"
        "- NEVER write stage directions in parentheses like (whispered) or (beat drops) or dashes inside [Intro - ...].\n"
        "- NEVER mention BPM, beats, drums, rap, or musical genres inside the lyrics.\n"
        "- Output ONLY the lyrics with section tags, no commentary."
    )
    try:
        models = json.loads(urllib.request.urlopen(OMEN_GEMMA_BASE + "/v1/models", timeout=5).read())
        model_id = models["data"][0]["id"]
        payload = json.dumps({
            "model": model_id,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": 1300,
            "temperature": 0.85,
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
        text = "\n".join(cleaned).strip()
        if len(text) >= 200 and "[" in text:
            return text
    except Exception as exc:
        _log(f"[GEMMA-WARN] fallback to base lyrics: {exc}")
    return BASE_LYRICS


def _master_warm(raw_mp3: Path, mastered_mp3: Path, *, is_trap: bool) -> None:
    if is_trap:
        af = (
            "highpass=f=30,equalizer=f=65:t=q:w=1.0:g=1.8,"
            "equalizer=f=4300:t=q:w=2.1:g=-2.4,equalizer=f=6900:t=q:w=2.2:g=-1.8,"
            "highshelf=f=14000:t=q:w=0.7:g=-2.5,"
            "acompressor=threshold=-16dB:ratio=2.6:attack=12:release=140:makeup=1.8,"
            "loudnorm=I=-13.5:TP=-1.2:LRA=9"
        )
    else:
        af = (
            "highpass=f=30,equalizer=f=135:t=q:w=1.0:g=1.6,"
            "equalizer=f=4200:t=q:w=2.0:g=-2.5,equalizer=f=6800:t=q:w=2.2:g=-1.9,"
            "highshelf=f=13500:t=q:w=0.7:g=-2.8,"
            "acompressor=threshold=-18dB:ratio=2.1:attack=20:release=200:makeup=1.5,"
            "loudnorm=I=-14:TP=-1.5:LRA=11"
        )
    subprocess.run(
        [FFMPEG, "-y", "-v", "error", "-i", str(raw_mp3), "-af", af, "-c:a", "libmp3lame", "-b:a", "320k", str(mastered_mp3)],
        check=True,
    )


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    client = AceMusicClient(base_url=ASUS_ACE_URL, backend="v1_flash", timeout=60)
    _log("=== AVVIO HAMLET MODERN ENDLESS LAB (PyTorch + CUDA, Rap / Hip-Hop / Trap) ===")

    bag: List[Dict[str, Any]] = []
    idx = 1
    while True:
        if not bag:
            bag = list(STYLES)
            random.shuffle(bag)
        style = bag.pop()
        twist = EXPRESSION_TWISTS[(idx - 1) % len(EXPRESSION_TWISTS)]
        ts = time.strftime("%H%M%S")
        slug = f"hamlet_mod_{idx:03d}_{ts}_{style['tag']}"
        raw_mp3 = OUT_DIR / f"{slug}_raw.mp3"
        mastered_mp3 = OUT_DIR / f"{slug}_mastered.mp3"
        md_file = OUT_DIR / f"{slug}.md"

        _log(f"[#{idx}] [LYRICS] Gemma 4 26B varia testo per {style['tag']} ({style['bpm']} BPM)...")
        lyrics = _generate_variation(style, twist, idx)
        md_file.write_text(
            f"# Hamlet Modern #{idx:03d} — {style['tag']}\n\n"
            f"- **BPM**: `{style['bpm']}` · **Lingua**: `en`\n"
            f"- **Twist**: `{twist}`\n"
            f"- **Caption**: `{style['caption']}`\n\n"
            f"## Testo\n\n{lyrics}\n",
            encoding="utf-8",
        )

        t0 = time.time()
        _log(f"[#{idx}] [MUSIC] Invio {slug} su ASUS PyTorch+CUDA...")
        try:
            full_caption = GOSPEL_INTRO_DIRECTION + style["caption"]
            req = MusicRequest(
                caption=full_caption,
                lyrics=lyrics,
                language="en",
                bpm=style["bpm"],
                duration=None,
                streaming=True,
                workspace="default",
                extra={"num_inference_steps": 24, "sampler_mode": "ab3"},
            )
            res = client.generate_and_download(req, raw_mp3, poll_interval_s=4.0, max_wait_s=600.0)
            dt = time.time() - t0
            if res.status == "complete" and raw_mp3.exists():
                _master_warm(raw_mp3, mastered_mp3, is_trap=("trap" in style["tag"]))
                _log(f"[#{idx}] [OK] ✓ {mastered_mp3.name} ({mastered_mp3.stat().st_size/1_000_000:.2f} MB in {dt:.1f}s)")
            else:
                _log(f"[#{idx}] [ERR] {slug}: status={res.status} err={res.error}")
        except Exception as exc:
            _log(f"[#{idx}] [ERR] {slug}: {exc}")

        idx += 1
        time.sleep(3)


if __name__ == "__main__":
    raise SystemExit(main())
