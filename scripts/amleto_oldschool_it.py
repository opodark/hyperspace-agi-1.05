#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Amleto — Italian Old School Hip-Hop (90 BPM golden-era boom-bap) + Warm Anti-Metallic Mastering."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from integrations.ace_step import AceMusicClient, MusicRequest

ASUS_ACE_URL = "http://100.64.31.18:23766"
OUT_DIR = ROOT / "data" / "music" / "poetry_hiphop" / "hamlet_v3_trap_gangsta"
FFMPEG = "/opt/homebrew/bin/ffmpeg"

CAPTION = (
    "Classic 1990s Italian old school boom-bap hip hop, 90 BPM warm swung groove, "
    "spacious minimalist arrangement with mellow Rhodes electric piano, deep round bassline, "
    "punchy organic acoustic drums, subtle warm jazz chord accents. "
    "Intimate authoritative Italian male rap vocal, dry close-mic delivery, "
    "natural poetic pacing and clear diction, warm analog studio recording, "
    "silky treble, gentle slowing whispered fade-out ending"
)

# Section tags normalized to [Verse]/[Chorus]/[Outro] and parenthetical stage direction removed
# so ACE never sings the stage direction literally.
LYRICS = """[Verse 1]
Essere o non essere, questa è la sbatta,
subire la sorte eterna persecuzione,
o alzarsi contro un mare di dolore e avversità,
combattere le onde o arrendersi alla fatalità?
È più nobile soffrire in silenzio e sopportare,
le frecce della sorte che continuano a colpire,
oppure impugnare le armi contro il destino avverso,
e affrontare quella tempesta che ci trascina nell'universo?

[Chorus]
Morire, dormire... e nient'altro, forse,
un sonno senza sogni, dove il dolore si dissolve.
Lasciare andare il peso di ogni afflizione,
spegnere finalmente il tormento del cuore e della ragione.
Morire, dormire... ma dimmi, cosa c'è?
Se il sonno è senza fine, che ne sarà di me?
È questa la domanda che trattiene il mio respiro:
cosa ci aspetta oltre l'ultimo sospiro?

[Verse 2]
Morire, dormire... dormire, forse sognare,
ma proprio in quel silenzio cosa potremmo incontrare?
Quali sogni ci attendono quando il corpo finirà,
quando l'ultimo respiro nel buio svanirà?
È questo il pensiero che ci tiene incatenati,
che rende i nostri giorni così lunghi e tormentati.
Se conoscessimo il destino oltre la morte,
forse sfideremmo senza paura anche la sorte.

[Verse 3]
Chi sopporterebbe ancora gli schiaffi del destino?
Gli abusi dei potenti, l'orgoglio dell'arrogante,
le umiliazioni inflitte da chi si crede importante,
l'amore non ricambiato, il disprezzo di chi mente.
Chi sopporterebbe il peso di una giustizia lenta,
la superbia di chi governa e mai si pente?
La virtù calpestata da chi non vale niente,
il merito deriso da una folla indifferente.
Chi trascinerebbe ancora questa vita senza pace,
se bastasse un solo gesto per mettere tutto a tacere?
Ma c'è qualcosa che trattiene la mano e la ragione:
la paura di ciò che viene dopo l'ultima fermata.

[Chorus]
Morire, dormire... e nient'altro, forse,
un sonno senza sogni, dove il dolore si dissolve.
Lasciare andare il peso di ogni afflizione,
spegnere finalmente il tormento del cuore e della ragione.
Morire, dormire... ma dimmi, cosa c'è?
Se il sonno è senza fine, che ne sarà di me?
È questa la domanda che trattiene il mio respiro:
cosa ci aspetta oltre l'ultimo sospiro?

[Verse 4]
Chi porterebbe addosso il peso della vita,
tra lacrime e sudore, con l'anima ferita?
Chi sopporterebbe ancora ogni umiliazione,
se non fosse l'ignoto a frenare la decisione?
Quella terra sconosciuta, oltre il confine della morte,
da cui nessun viaggiatore è tornato a raccontare la sorte.
È l'ignoto che confonde ogni nostra volontà,
e ci fa restare schiavi della nostra realtà.
Meglio il male conosciuto, anche quando fa soffrire,
che un abisso senza nome dove non sappiamo dove andare.
Così restiamo fermi, prigionieri del presente,
temendo più ciò che ignoriamo di ciò che abbiamo di fronte.

[Outro]
Questa coscienza che ci rende tutti codardi,
e il coraggio perde forza sotto il peso dei pensieri.
La naturale risolutezza si scolora nella mente,
e ogni grande impresa si dissolve lentamente.
Le azioni più importanti perdono la loro direzione,
si fermano a metà strada, soffocate dalla riflessione.
Essere...
O non essere...
Questo è il problema.
"""


def _master_warm_analog(raw_mp3: Path, mastered_mp3: Path) -> None:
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
    slug = "amleto_oldschool_90bpm_it"
    raw_mp3 = OUT_DIR / f"{slug}_raw.mp3"
    mastered_mp3 = OUT_DIR / f"{slug}_mastered.mp3"
    md_file = OUT_DIR / f"{slug}.md"
    md_file.write_text(
        f"# Amleto — Hip Hop Old School (IT, 90 BPM)\n\n"
        f"- **BPM**: `90` · **Lingua**: `it`\n"
        f"- **Caption**: `{CAPTION}`\n\n"
        f"## Testo\n\n{LYRICS}\n",
        encoding="utf-8",
    )

    client = AceMusicClient(base_url=ASUS_ACE_URL, backend="v1_flash", timeout=60)
    print(f"[1/2] Invio {slug} (90 BPM Old School) ad ASUS V1 Flash...", flush=True)
    req = MusicRequest(
        caption=CAPTION,
        lyrics=LYRICS,
        language="it",
        bpm=90,
        duration=None,
        streaming=True,
        workspace="default",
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
