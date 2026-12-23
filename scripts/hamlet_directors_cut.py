#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Hamlet — Director's Cut (Seed 1719025558) inspired by LinkedIn listener's sonic vision.

Arc:
- Intro: open raspy gospel-tinged soul vocal, deep muffled heartbeat sub-kick,
  doubled low + airy high echo (heartbeat & rushing blood flow texture).
- Mid/Main (from ~1:00): vocal steps into bright open light, effortless nonchalant
  swagger, liquid wave-like legato phrasing, heavy breathy gravity on lived-in words.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from integrations.ace_step import AceMusicClient, MusicRequest

ASUS_ACE_URL = "http://100.64.31.18:23766"
OUT_DIR = ROOT / "data" / "music" / "poetry_hiphop" / "hamlet_directors_cut"
FFMPEG = "/opt/homebrew/bin/ffmpeg"
SEED = 1719025558

CAPTION = (
    "Cinematic atmospheric soul hip hop, 88 BPM unhurried deep pulse. "
    "Intro opens with a raw raspy open gospel soul vocal over a deep muffled low-passed heartbeat kick "
    "and warm sub-bass, splitting into low sub and high airy ghostly vocal echo like rushing blood. "
    "Then the mix opens into bright warm light with a relaxed effortless nonchalant male vocal, "
    "liquid wave-like connected phrasing, gentle audible breath adding heavy gravity on meaningful words. "
    "Minimal spacious warm Fender Rhodes and deep round bass, natural human dynamics, "
    "warm analog studio recording, silky highs, smooth fade-out ending"
)

LYRICS = """[Intro]
Yeah... to be, or not to be.
Oh, listen to the pulse beneath the dark...
Just one slow beat, and the question starts.

[Verse 1]
Whether it is nobler in the quiet mind to suffer
the slings and arrows of an outrageous fortune—
or rise up against a whole sea of troubles
and by opposing, let the tide just end them.
To die... to sleep... no more, just stillness.
To say one sleep can close the heart-ache
and the thousand natural shocks this flesh is heir to—
yeah, that's a consummation you could almost wish for.

[Chorus]
To die, to sleep... perchance to dream—
ay, there's the rub, the breath between.
For in that sleep of death, what dreams may come
when we have shuffled off this mortal coil?
Makes you pause... lets the silence linger on,
that's the weight that makes calamity live so long.

[Verse 2]
For who would bear the whips and scorns of time,
the oppressor's wrong, the proud man's quiet contempt,
the pangs of despised love, the law's slow delay,
the insolence of office—and the cold disdain
that patient merit from the unworthy takes—
when he himself could sign his own release
with nothing more than a bare blade in the dark?
Who would carry burdens, grunting, sweating under a weary life...

[Bridge]
...but for the dread of something after death,
the undiscovered country from whose border no traveler returns.
It puzzles the will—makes us bear the ills we know
rather than fly toward others we can't see.

[Chorus]
To die, to sleep... perchance to dream—
ay, there's the rub, the breath between.
For in that sleep of death, what dreams may come
when we have shuffled off this mortal coil?

[Outro]
Conscience makes cowards of us all.
The native hue of resolution fades beneath pale thought...
and great enterprises lose the name of action.
"""


def _master_warm_analog(raw_mp3: Path, mastered_mp3: Path) -> None:
    af = (
        "highpass=f=30,"
        "equalizer=f=135:t=q:w=1.0:g=1.8,"
        "equalizer=f=4200:t=q:w=2.0:g=-2.6,"
        "equalizer=f=6800:t=q:w=2.2:g=-2.0,"
        "highshelf=f=13500:t=q:w=0.7:g=-3.0,"
        "acompressor=threshold=-18dB:ratio=2.1:attack=20:release=200:makeup=1.5,"
        "loudnorm=I=-14:TP=-1.5:LRA=12"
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
    slug = "hamlet_directors_cut_seed1719025558"
    raw_mp3 = OUT_DIR / f"{slug}_raw.mp3"
    mastered_mp3 = OUT_DIR / f"{slug}_mastered.mp3"
    md_file = OUT_DIR / f"{slug}.md"
    md_file.write_text(
        f"# Hamlet — Director's Cut (Seed {SEED})\n\n"
        f"- **Seed**: `{SEED}` · **BPM**: `88` · **Lingua**: `en`\n"
        f"- **Caption**: `{CAPTION}`\n\n"
        f"## Testo\n\n{LYRICS}\n",
        encoding="utf-8",
    )

    client = AceMusicClient(base_url=ASUS_ACE_URL, backend="v1_flash", timeout=60)
    print(f"[1/2] Invio {slug} (seed={SEED}, 88 BPM) ad ASUS V1 Flash...", flush=True)
    req = MusicRequest(
        caption=CAPTION,
        lyrics=LYRICS,
        language="en",
        bpm=88,
        seed=SEED,
        duration=None,
        streaming=True,
        workspace="default",
        extra={"seed": SEED},
    )
    res = client.generate_and_download(req, raw_mp3, poll_interval_s=6.0, max_wait_s=600.0)
    if res.status == "complete" and raw_mp3.exists():
        mb = raw_mp3.stat().st_size / 1_000_000
        print(f"[OK] Raw salvato: {raw_mp3.name} ({mb:.2f} MB) -> applico mastering...", flush=True)
        _master_warm_analog(raw_mp3, mastered_mp3)
        print(f"[2/2] [DONE] Mastered salvato: {mastered_mp3.name} ({mastered_mp3.stat().st_size/1_000_000:.2f} MB)", flush=True)
        return 0
    print(f"[ERR] {slug}: status={res.status} err={res.error}", flush=True)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
