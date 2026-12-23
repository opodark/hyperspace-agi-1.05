#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Shakespeare CUDA Vol. 1 — 5 English Hip-Hop tracks on ACE Music PyTorch + CUDA.

Tracks:
1. Othello (Act III, Sc. 3) — The Green-Eyed Monster (jealousy)
2. Macbeth (Act V, Sc. 5) — Tomorrow, and Tomorrow, and Tomorrow
3. Sonnet 18 — Shall I Compare Thee to a Summer's Day
4. The Tempest (Act IV, Sc. 1) — We Are Such Stuff as Dreams Are Made On
5. King Lear (Act III, Sc. 2) — Blow, Winds, and Crack Your Cheeks
"""
from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from integrations.ace_step import AceMusicClient, MusicRequest

ASUS_ACE_URL = "http://100.64.31.18:23766"
OUT_DIR = ROOT / "data" / "music" / "poetry_hiphop" / "shakespeare_cuda_vol1"
FFMPEG = "/opt/homebrew/bin/ffmpeg"

TRACKS: List[Dict[str, Any]] = [
    {
        "slug": "shake_01_othello_green_eyed_monster_en",
        "title": "The Green-Eyed Monster (Othello, Act III)",
        "bpm": 88,
        "caption": (
            "Dark atmospheric 90s boom-bap hip hop, 88 BPM unhurried heavy groove, "
            "minimal spacious arrangement with brooding upright bass, warm minor Rhodes chords, "
            "soft organic acoustic drums, subtle muted cello drone. "
            "Intimate sly authoritative male English rap vocal, close-mic dry studio presence, "
            "deliberate breath and hypnotic menace, warm analog recording, silky highs, smooth fade-out"
        ),
        "lyrics": (
            "[Intro]\n"
            "Listen close, my lord...\n"
            "Good name in man and woman is the immediate jewel of their souls.\n\n"
            "[Verse 1]\n"
            "Who steals my purse steals trash — 'tis something, nothing.\n"
            "'Twas mine, 'tis his, and has been slave to thousands.\n"
            "But he that filches from me my good name\n"
            "robs me of that which not enriches him,\n"
            "and makes me poor indeed.\n"
            "Watch the shadow creep across the quiet room.\n\n"
            "[Chorus]\n"
            "O, beware, my lord, of jealousy!\n"
            "It is the green-eyed monster which doth mock\n"
            "the meat it feeds on.\n"
            "Trifles light as air are to the jealous\n"
            "confirmations strong as proofs of holy writ.\n\n"
            "[Verse 2]\n"
            "That cuckold lives in bliss who, certain of his fate,\n"
            "loves not his wronger — but O, what damned minutes tells he o'er\n"
            "who dotes, yet doubts; suspects, yet fondly loves!\n"
            "Dangerous conceits are in their natures poisons,\n"
            "which at the first are scarce found to distaste,\n"
            "but with a little act upon the blood burn like the mines of sulphur.\n\n"
            "[Chorus]\n"
            "O, beware, my lord, of jealousy!\n"
            "It is the green-eyed monster which doth mock\n"
            "the meat it feeds on.\n\n"
            "[Outro]\n"
            "Not poppy, nor mandragora,\n"
            "shall ever medicine thee to that sweet sleep\n"
            "which thou owedst yesterday."
        ),
    },
    {
        "slug": "shake_02_macbeth_tomorrow_en",
        "title": "Tomorrow, and Tomorrow (Macbeth, Act V)",
        "bpm": 84,
        "caption": (
            "Deep melancholic 90s jazz-hop boom-bap, 84 BPM slow reflective pulse, "
            "minimal spacious arrangement with warm grand piano, deep round upright bass, "
            "soft brushed acoustic drums. "
            "Weary resonant baritone male English vocal, effortless nonchalant gravity, "
            "audible breath on heavy words, warm analog tube mic recording, silky highs, smooth fade-out"
        ),
        "lyrics": (
            "[Intro]\n"
            "She should have died hereafter...\n"
            "There would have been a time for such a word.\n\n"
            "[Verse 1]\n"
            "Tomorrow, and tomorrow, and tomorrow,\n"
            "creeps in this petty pace from day to day,\n"
            "to the last syllable of recorded time.\n"
            "And all our yesterdays have lighted fools\n"
            "the way to dusty death.\n\n"
            "[Chorus]\n"
            "Out, out, brief candle!\n"
            "Life's but a walking shadow, a poor player\n"
            "that struts and frets his hour upon the stage,\n"
            "and then is heard no more.\n\n"
            "[Verse 2]\n"
            "It is a tale told by an idiot,\n"
            "full of sound and fury,\n"
            "signifying nothing.\n"
            "Time turns the crown to ash,\n"
            "the echoes fade into the cold stone floor,\n"
            "and silence keeps the final score.\n\n"
            "[Chorus]\n"
            "Out, out, brief candle!\n"
            "Life's but a walking shadow, a poor player\n"
            "that struts and frets his hour upon the stage,\n"
            "and then is heard no more.\n\n"
            "[Outro]\n"
            "Signifying nothing...\n"
            "just smoke fading into dawn."
        ),
    },
    {
        "slug": "shake_03_sonnet18_summers_day_en",
        "title": "Summer's Day (Sonnet 18)",
        "bpm": 90,
        "caption": (
            "Warm soulful golden-era 90s boom-bap hip hop, 90 BPM relaxed head-nod groove, "
            "minimal spacious arrangement with silky Fender Rhodes, warm electric bass, "
            "gentle swung acoustic drums, occasional muted trumpet phrase. "
            "Smooth warm intimate male English vocal, romantic unhurried liquid flow, "
            "warm analog studio mix, silky treble, smooth fade-out ending"
        ),
        "lyrics": (
            "[Intro]\n"
            "Shall I compare thee to a summer's day?\n"
            "Thou art more lovely and more temperate.\n\n"
            "[Verse 1]\n"
            "Rough winds do shake the darling buds of May,\n"
            "and summer's lease hath all too short a date.\n"
            "Sometime too hot the eye of heaven shines,\n"
            "and often is his gold complexion dimmed.\n"
            "And every fair from fair sometime declines,\n"
            "by chance, or nature's changing course untrimmed.\n\n"
            "[Chorus]\n"
            "But thy eternal summer shall not fade,\n"
            "nor lose possession of that fair thou owest.\n"
            "Nor shall death brag thou wanderest in his shade,\n"
            "when in eternal lines to time thou growest.\n\n"
            "[Verse 2]\n"
            "So long as men can breathe or eyes can see,\n"
            "so long lives this, and this gives life to thee.\n"
            "Seasons fall quiet while the ink stays bright,\n"
            "holding one golden hour against the night.\n\n"
            "[Outro]\n"
            "So long as men can breathe...\n"
            "this gives life to thee."
        ),
    },
    {
        "slug": "shake_04_tempest_stuff_of_dreams_en",
        "title": "Such Stuff as Dreams Are Made On (The Tempest)",
        "bpm": 86,
        "caption": (
            "Dreamy nocturnal soul hip hop, 86 BPM hypnotic floating groove, "
            "minimal spacious arrangement with warm electric piano, deep sub-bass pulse, "
            "soft swung drums, subtle airy pad echo. "
            "Poised serene male English vocal, luminous open tone, liquid connected phrasing, "
            "warm analog studio recording, silky highs, gentle fade-out ending"
        ),
        "lyrics": (
            "[Intro]\n"
            "Our revels now are ended...\n"
            "These our actors were all spirits, and are melted into air.\n\n"
            "[Verse 1]\n"
            "Into thin air—and like the baseless fabric of this vision,\n"
            "the cloud-capped towers, the gorgeous palaces,\n"
            "the solemn temples, the great globe itself,\n"
            "yea, all which it inherit, shall dissolve,\n"
            "and like this insubstantial pageant faded, leave not a rack behind.\n\n"
            "[Chorus]\n"
            "We are such stuff as dreams are made on,\n"
            "and our little life is rounded with a sleep.\n"
            "Bear with my weakness; my old brain is troubled.\n"
            "Be not disturbed with my infirmity.\n\n"
            "[Verse 2]\n"
            "If you be pleased, retire into my cell\n"
            "and there repose: a turn or two I'll walk,\n"
            "to still my beating mind.\n"
            "The tide pulls back beneath the silver moon,\n"
            "leaving the shore in quiet harmony.\n\n"
            "[Outro]\n"
            "Such stuff as dreams are made on...\n"
            "rounded with a sleep."
        ),
    },
    {
        "slug": "shake_05_king_lear_storm_en",
        "title": "Blow, Winds (King Lear, Act III)",
        "bpm": 92,
        "caption": (
            "Dramatic cinematic 90s boom-bap hip hop, 92 BPM heavy deep kick and snare, "
            "minimal spacious arrangement with brooding grand piano, deep round bass, "
            "low mournful cello notes. "
            "Open raspy gospel-tinged commanding male English vocal, raw chest emotion, "
            "dry close-mic presence, warm analog studio recording, silky highs, smooth fade-out"
        ),
        "lyrics": (
            "[Intro]\n"
            "Blow, winds, and crack your cheeks! Rage, blow!\n"
            "Let the dark sky break open tonight.\n\n"
            "[Verse 1]\n"
            "You cataracts and hurricanoes, spout\n"
            "till you have drenched our steeples, drowned the cocks!\n"
            "You sulphurous and thought-executing fires,\n"
            "vaunt-couriers of oak-cleaving thunderbolts,\n"
            "singe my white head!\n\n"
            "[Chorus]\n"
            "Rumble thy bellyful! Spit, fire! Spout, rain!\n"
            "Nor rain, wind, thunder, fire are my daughters.\n"
            "I tax not you, you elements, with unkindness—\n"
            "here I stand, your slave, a poor, infirm, weak, and despised old man.\n\n"
            "[Verse 2]\n"
            "Poor naked wretches, wheresoe'er you are,\n"
            "that bide the pelting of this pitiless storm,\n"
            "how shall your houseless heads and unfed sides\n"
            "defend you from seasons such as these?\n"
            "Expose thyself to feel what wretches feel.\n\n"
            "[Outro]\n"
            "Let the thunder roll past the quiet hills...\n"
            "and learn to shake the superflux."
        ),
    },
]


def _master_warm_analog(raw_mp3: Path, mastered_mp3: Path) -> None:
    af = (
        "highpass=f=30,"
        "equalizer=f=135:t=q:w=1.0:g=1.6,"
        "equalizer=f=4200:t=q:w=2.0:g=-2.5,"
        "equalizer=f=6800:t=q:w=2.2:g=-1.9,"
        "highshelf=f=13500:t=q:w=0.7:g=-2.8,"
        "acompressor=threshold=-18dB:ratio=2.1:attack=20:release=200:makeup=1.5,"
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
    client = AceMusicClient(base_url=ASUS_ACE_URL, backend="v1_flash", timeout=60)
    print("=== AVVIO SHAKESPEARE CUDA VOL. 1 (5 tracce EN Hip-Hop) ===", flush=True)

    for idx, t in enumerate(TRACKS, 1):
        raw_mp3 = OUT_DIR / f"{t['slug']}_raw.mp3"
        mastered_mp3 = OUT_DIR / f"{t['slug']}_mastered.mp3"
        md_file = OUT_DIR / f"{t['slug']}.md"
        md_file.write_text(
            f"# {t['title']}\n\n"
            f"- **Autore**: `William Shakespeare`\n"
            f"- **BPM**: `{t['bpm']}` · **Lingua**: `en`\n"
            f"- **Caption**: `{t['caption']}`\n\n"
            f"## Testo\n\n{t['lyrics']}\n",
            encoding="utf-8",
        )
        t0 = time.time()
        print(f"[{idx}/5] Invio {t['slug']} ({t['bpm']} BPM, CUDA)...", flush=True)
        req = MusicRequest(
            caption=t["caption"],
            lyrics=t["lyrics"],
            language="en",
            bpm=t["bpm"],
            duration=None,
            streaming=True,
            workspace="default",
            extra={"num_inference_steps": 24, "sampler_mode": "ab3"},
        )
        res = client.generate_and_download(req, raw_mp3, poll_interval_s=4.0, max_wait_s=600.0)
        dt = time.time() - t0
        if res.status == "complete" and raw_mp3.exists():
            print(f"[{idx}/5] [OK] Raw ({dt:.1f}s): {raw_mp3.name} ({raw_mp3.stat().st_size/1_000_000:.2f} MB) -> mastering...", flush=True)
            _master_warm_analog(raw_mp3, mastered_mp3)
            print(f"[{idx}/5] [DONE] Mastered: {mastered_mp3.name} ({mastered_mp3.stat().st_size/1_000_000:.2f} MB)", flush=True)
        else:
            print(f"[{idx}/5] [ERR] {t['slug']} ({dt:.1f}s): status={res.status} err={res.error}", flush=True)

    print("=== SHAKESPEARE CUDA VOL. 1 COMPLETATO ===", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
