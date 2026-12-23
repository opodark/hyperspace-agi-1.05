#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Hamlet v3 — Faithful Dark Trap & Angry Gangsta Rap (IT + EN).

Maximum dramatic emphasis on:
"Perché chi sopporterebbe le frustate e gli scherni del tempo, il torto dell'oppressore,
l'ingiuria dell'uomo superbo, gli spasimi dell'amore disprezzato, il ritardo della legge,
l'insolenza delle cariche ufficiali, e il disprezzo che il merito paziente riceve dagli indegni,
quando egli stesso potrebbe darsi quietanza con un semplice stiletto?"
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from integrations.ace_step import AceMusicClient, MusicRequest

ASUS_ACE_URL = "http://100.64.31.18:23766"
OUT_DIR = ROOT / "data" / "music" / "poetry_hiphop" / "hamlet_v3_trap_gangsta"
FFMPEG = "/opt/homebrew/bin/ffmpeg"

TRACKS: List[Dict[str, Any]] = [
    {
        "slug": "hamlet_v3_trap_gangsta_it",
        "title": "Amleto v3 — Dark Trap & Gangsta Rap (IT, Fedele)",
        "language": "it",
        "bpm": 138,
        "caption": (
            "Dark aggressive modern trap and gangsta rap, 138 BPM heavy 808 sub bass, "
            "hard rolling trap hi-hats, ominous minor piano chords, deep punchy snare. "
            "Fierce commanding raw Italian male rap vocal, intense anger and dramatic emphasis "
            "on every phrase, close-mic dry vocal presence, clean heavy studio mix, smooth ending"
        ),
        "lyrics": (
            "[Intro]\n"
            "Essere, o non essere — questo è il dilemma.\n"
            "Se sia più nobile nella mente soffrire\n"
            "colpi di fionda e dardi d'atroce fortuna,\n"
            "o prender armi contro un mare d'affanni, e finirli.\n\n"
            "[Verse 1]\n"
            "Morire, dormire — nient'altro.\n"
            "Con un sonno dire che chiudiamo il dolore del cuore\n"
            "e i mille tumulti naturali di cui è erede la carne.\n"
            "Dormire, forse sognare — sì, qui è l'ostacolo!\n"
            "Quali sogni arrivano in quel sonno di morte,\n"
            "dopo che ci siamo cavati di dosso questo groviglio mortale?\n"
            "È questo lo scrupolo che dà alla sventura una vita così lunga.\n\n"
            "[Chorus]\n"
            "Perché chi sopporterebbe le frustate e gli scherni del tempo?!\n"
            "Il torto dell'oppressore, l'ingiuria dell'uomo superbo!\n"
            "Gli spasimi dell'amore disprezzato, il ritardo della legge!\n"
            "L'insolenza delle cariche ufficiali,\n"
            "e il disprezzo che il merito paziente riceve dagli indegni —\n"
            "quando potrebbe darsi quietanza con un semplice stiletto!\n\n"
            "[Verse 2]\n"
            "Chi porterebbe fardelli, grugnendo e sudando\n"
            "sotto il peso di una vita faticosa,\n"
            "se non fosse il terrore di qualcosa dopo la morte?\n"
            "Il paese inesplorato dalla cui frontiera nessun viaggiatore ritorna,\n"
            "sconcerta la volontà — e ci fa sopportare i mali che abbiamo\n"
            "piuttosto che correre verso altri che ci sono ignoti.\n\n"
            "[Chorus]\n"
            "Perché chi sopporterebbe le frustate e gli scherni del tempo?!\n"
            "Il torto dell'oppressore, l'ingiuria dell'uomo superbo!\n"
            "Gli spasimi dell'amore disprezzato, il ritardo della legge!\n"
            "L'insolenza delle cariche ufficiali,\n"
            "e il disprezzo che il merito paziente riceve dagli indegni —\n"
            "quando potrebbe darsi quietanza con un semplice stiletto!\n\n"
            "[Outro]\n"
            "Così la coscienza ci rende tutti codardi.\n"
            "La pallida cera del pensiero devia il corso\n"
            "e le grandi imprese perdono il nome di azione."
        ),
    },
    {
        "slug": "hamlet_v3_trap_gangsta_en",
        "title": "Hamlet v3 — Dark Trap & Gangsta Rap (EN, Faithful)",
        "language": "en",
        "bpm": 140,
        "caption": (
            "Dark aggressive West Coast gangsta rap meets heavy modern trap, 140 BPM booming 808 sub bass, "
            "tight rapid hi-hats, brooding minor grand piano motif, hard-hitting snare. "
            "Fierce gravelly authoritative English male rap vocal, raw defiance and explosive dramatic emphasis, "
            "close-mic dry vocal presence, heavy clean studio mix, smooth ending"
        ),
        "lyrics": (
            "[Intro]\n"
            "To be, or not to be — that is the question.\n"
            "Whether 'tis nobler in the mind to suffer\n"
            "the slings and arrows of outrageous fortune,\n"
            "or to take arms against a sea of troubles, and end them.\n\n"
            "[Verse 1]\n"
            "To die, to sleep — no more.\n"
            "By a sleep to say we end the heart-ache\n"
            "and the thousand natural shocks that flesh is heir to.\n"
            "To sleep, perchance to dream — ay, there's the rub!\n"
            "For in that sleep of death, what dreams may come\n"
            "when we have shuffled off this mortal coil?\n"
            "There's the respect that makes calamity of so long life.\n\n"
            "[Chorus]\n"
            "For who would bear the whips and scorns of time?!\n"
            "The oppressor's wrong, the proud man's contumely!\n"
            "The pangs of despised love, the law's delay!\n"
            "The insolence of office,\n"
            "and the spurns that patient merit of the unworthy takes —\n"
            "when he himself might his quietus make with a bare bodkin!\n\n"
            "[Verse 2]\n"
            "Who would fardels bear, to grunt and sweat under a weary life,\n"
            "but that the dread of something after death,\n"
            "the undiscovered country from whose bourn no traveler returns,\n"
            "puzzles the will — and makes us rather bear those ills we have\n"
            "than fly to others that we know not of.\n\n"
            "[Chorus]\n"
            "For who would bear the whips and scorns of time?!\n"
            "The oppressor's wrong, the proud man's contumely!\n"
            "The pangs of despised love, the law's delay!\n"
            "The insolence of office,\n"
            "and the spurns that patient merit of the unworthy takes —\n"
            "when he himself might his quietus make with a bare bodkin!\n\n"
            "[Outro]\n"
            "Thus conscience does make cowards of us all.\n"
            "The pale cast of thought turns currents awry,\n"
            "and enterprises lose the name of action."
        ),
    },
]


def _master_punchy_clean(raw_mp3: Path, mastered_mp3: Path) -> None:
    """Punchy trap mastering while smoothing metallic/robotic neural vocoder ringing."""
    af = (
        "highpass=f=30,"
        "equalizer=f=65:t=q:w=1.0:g=2.0,"
        "equalizer=f=4300:t=q:w=2.1:g=-2.4,"
        "equalizer=f=6900:t=q:w=2.2:g=-1.8,"
        "highshelf=f=14000:t=q:w=0.7:g=-2.5,"
        "acompressor=threshold=-16dB:ratio=2.8:attack=12:release=140:makeup=2.0,"
        "loudnorm=I=-13:TP=-1.0:LRA=9"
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
    print("=== AVVIO HAMLET V3 TRAP & GANGSTA RAP (IT + EN) ===", flush=True)

    for idx, t in enumerate(TRACKS, 1):
        raw_mp3 = OUT_DIR / f"{t['slug']}_raw.mp3"
        mastered_mp3 = OUT_DIR / f"{t['slug']}_mastered.mp3"
        md_file = OUT_DIR / f"{t['slug']}.md"
        md_file.write_text(
            f"# {t['title']}\n\n"
            f"- **BPM**: `{t['bpm']}` · **Lingua**: `{t['language']}`\n"
            f"- **Caption**: `{t['caption']}`\n\n"
            f"## Testo\n\n{t['lyrics']}\n",
            encoding="utf-8",
        )
        print(f"[{idx}/2] Invio {t['slug']} ({t['bpm']} BPM)...", flush=True)
        req = MusicRequest(
            caption=t["caption"],
            lyrics=t["lyrics"],
            language=t["language"],
            bpm=t["bpm"],
            duration=None,
            streaming=True,
            workspace="default",
        )
        res = client.generate_and_download(req, raw_mp3, poll_interval_s=6.0, max_wait_s=600.0)
        if res.status == "complete" and raw_mp3.exists():
            mb = raw_mp3.stat().st_size / 1_000_000
            print(f"[{idx}/2] [OK] Raw: {raw_mp3.name} ({mb:.2f} MB) -> mastering...", flush=True)
            _master_punchy_clean(raw_mp3, mastered_mp3)
            print(f"[{idx}/2] [DONE] Mastered: {mastered_mp3.name} ({mastered_mp3.stat().st_size/1_000_000:.2f} MB)", flush=True)
        else:
            print(f"[{idx}/2] [ERR] {t['slug']}: status={res.status} err={res.error}", flush=True)

    print("=== HAMLET V3 COMPLETATO ===", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
