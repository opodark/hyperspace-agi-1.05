#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Rave Tekno Session — 10 tracks (>= 3 min each): 5 synth-only + 5 sparse poetic phrases."""
from __future__ import annotations

import sys
import time
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from integrations.ace_step import AceMusicClient, MusicRequest

OUT_DIR = ROOT / "data" / "music" / "poetry_hiphop" / "vol2_aesthetic_biomimesis"
ASUS_ACE_URL = "http://100.64.31.18:23766"
TARGET_DURATION_S = 200.0  # 3m 20s

TRACKS: List[Dict[str, Any]] = [
    # --- 5 SYNTH-ONLY (INSTRUMENTAL) ---
    {
        "slug": "tekno_01_spiral_tribe_acid_synth_inst",
        "title": "Spiral Tribe 303 (Synth Only)",
        "bpm": 174,
        "language": "en",
        "caption": "Instrumental free-party rave tekno, 174 BPM, distorted Roland TR-909 hard kick, squelching TB-303 acid bassline in offbeat, raw Korg Electribe hardware synth stabs, live filter resonance sweeps, tribal percussion, zero vocals",
        "lyrics": "[Instrumental]\n",
    },
    {
        "slug": "tekno_02_hardtek_warehouse_sampler_inst",
        "title": "Sound System 23 (Synth Only)",
        "bpm": 178,
        "language": "en",
        "caption": "Instrumental French free-party hardtek tribe tekno, 178 BPM, pounding distorted 909 kick drum, bouncy offbeat bass, raw hardware sampler loops, industrial metallic hits, live Eurorack modular bleeps, zero vocals",
        "lyrics": "[Instrumental]\n",
    },
    {
        "slug": "tekno_03_mental_acidcore_eurorack_inst",
        "title": "Mental Acidcore (Synth Only)",
        "bpm": 172,
        "language": "en",
        "caption": "Instrumental mental tekno and acidcore rave, 172 BPM, hypnotic modular Eurorack arpeggio, deep distorted sub-kick, resonant 303 acid line, live-tweaked delay feedback, underground sound system energy, zero vocals",
        "lyrics": "[Instrumental]\n",
    },
    {
        "slug": "tekno_04_tribe_tekno_electribe_inst",
        "title": "Tribe Electribe Live (Synth Only)",
        "bpm": 176,
        "language": "en",
        "caption": "Instrumental underground tribe tekno live hardware jam, 176 BPM, punchy distorted 909 kick, syncopated tribal tom rolls, raw analog synth lead, squelching filter modulation, rave party atmosphere, zero vocals",
        "lyrics": "[Instrumental]\n",
    },
    {
        "slug": "tekno_05_frenchcore_modular_tekno_inst",
        "title": "Modular Free-Party (Synth Only)",
        "bpm": 182,
        "language": "en",
        "caption": "Instrumental high-energy rave tekno, 182 BPM, heavy distorted kick, fast rolling offbeat acid bass, raw Buchla and Eurorack FM synth sequences, crisp hi-hat grooves, zero vocals",
        "lyrics": "[Instrumental]\n",
    },

    # --- 5 CON BREVI FRASI POETICHE ---
    {
        "slug": "tekno_06_rave_gibran_prophet_it",
        "title": "Il Profeta nel Rave (Gibran, IT)",
        "bpm": 174,
        "language": "it",
        "caption": "Underground free-party rave tekno, 174 BPM, distorted 909 hard kick, offbeat 303 acid bassline, raw hardware synth stabs, sparse hypnotic Italian spoken vocal phrases with echo",
        "lyrics": "[Intro]\nQuando l'amore chiama, seguilo.\n\n[Verse 1]\nAnche se la strada è ripida,\nla lama nascosta nelle ali ferisce.\n\n[Chorus]\nNon possiede, non è posseduto.\n\n[Outro]\nSolo il battito resta.",
    },
    {
        "slug": "tekno_07_rave_jodorowsky_psicomagia_it",
        "title": "Atto Poetico 23 (Jodorowsky, IT)",
        "bpm": 176,
        "language": "it",
        "caption": "French free-party tribe hardtek, 176 BPM, pounding distorted 909 kick, live Electribe synth modulation, tribal percussion, sparse raw Italian spoken-word phrases",
        "lyrics": "[Intro]\nTrasforma la ferita in simbolo.\n\n[Verse 1]\nSpezza la gabbia delle parole,\ncammina come un tarocco vivente.\n\n[Chorus]\nLa realtà è una danza.\n\n[Outro]\nScegli la tua luce.",
    },
    {
        "slug": "tekno_08_rave_gurdjieff_sveglio_en",
        "title": "Stop the Machine (Gurdjieff, EN)",
        "bpm": 172,
        "language": "en",
        "caption": "Mental acidcore rave tekno, 172 BPM, deep distorted kick, hypnotic Eurorack modular 303 acid line, sparse dark English spoken vocal phrases with delay",
        "lyrics": "[Intro]\nMan walks asleep in the noise.\n\n[Verse 1]\nStop the machine.\nRemember yourself in the strobe.\n\n[Chorus]\nConscious presence.\n\n[Outro]\nAwake in the rhythm.",
    },
    {
        "slug": "tekno_09_rave_rumi_light_en",
        "title": "Where the Light Enters (Rumi, EN)",
        "bpm": 178,
        "language": "en",
        "caption": "Underground rave hardtek, 178 BPM, heavy distorted 909 kick, offbeat acid bass, raw hardware sampler stabs, sparse ecstatic English vocal phrases",
        "lyrics": "[Intro]\nThe wound is where the light enters.\n\n[Verse 1]\nNot a drop in the ocean,\nthe entire ocean in a drop.\n\n[Chorus]\nBurn in the sound.\n\n[Outro]\nLight enters.",
    },
    {
        "slug": "tekno_10_rave_rimbaud_voyelles_fr",
        "title": "Bateau Ivre 180 (Rimbaud, FR)",
        "bpm": 180,
        "language": "fr",
        "caption": "High-energy free-party tekno, 180 BPM, distorted 909 kick, fast rolling acid bassline, raw analog synth arpeggios, sparse hypnotic French spoken phrases",
        "lyrics": "[Intro]\nJe me suis baigné dans le Poème.\n\n[Verse 1]\nSans gouvernail, sans chaînes,\nsur la mer électrique.\n\n[Chorus]\nLibre dans la nuit.\n\n[Outro]\nRien que le son.",
    },
]


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    client = AceMusicClient(base_url=ASUS_ACE_URL, backend="v1_flash", timeout=60)
    print(f"=== AVVIO RAVE TEKNO SESSION (10 tracce >= 3 min, 5 synth-only + 5 sparse vocal) ===", flush=True)

    for idx, t in enumerate(TRACKS, 1):
        out_mp3 = OUT_DIR / f"{t['slug']}.mp3"
        out_md = OUT_DIR / f"{t['slug']}.md"
        out_md.write_text(
            f"# {t['title']}\n\n"
            f"- **Autore**: `Rave Tekno Session`\n"
            f"- **Genere / Esperimento**: `electronic` / `rave_tekno` — {t['caption']}\n"
            f"- **Lingua**: `{t['language']}` · **BPM**: `{t['bpm']}`\n\n"
            f"## Testo Adattato\n\n{t['lyrics']}\n",
            encoding="utf-8",
        )
        print(f"[{idx}/10] Invio {t['slug']} ({t['bpm']} BPM, target {TARGET_DURATION_S:.0f}s)...", flush=True)
        req = MusicRequest(
            caption=t["caption"],
            lyrics=t["lyrics"],
            language=t["language"],
            bpm=t["bpm"],
            duration=TARGET_DURATION_S,
            streaming=True,
            workspace="default",
        )
        res = client.generate_and_download(req, out_mp3, poll_interval_s=6.0, max_wait_s=600.0)
        if res.status == "complete" and out_mp3.exists():
            mb = out_mp3.stat().st_size / 1_000_000
            print(f"[{idx}/10] [OK] ✓ Salvata {out_mp3.name} ({mb:.2f} MB)", flush=True)
        else:
            print(f"[{idx}/10] [ERR] {t['slug']}: status={res.status} err={res.error}", flush=True)

    print("=== RAVE TEKNO SESSION COMPLETATA ===", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
