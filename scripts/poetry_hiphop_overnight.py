#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Overnight Poetry -> Full-Length Hip-Hop generator via ACE Music V1 Flash (ASUS:23766).

Generates 3.5-minute (210s) tracks in Italian and English from classic public-domain
poems with varied hip-hop subgenres/BPMs, automatically polling and downloading
both `.mp3` and `.md` lyrics sheets to `data/music/poetry_hiphop/`.
"""
from __future__ import annotations

import json
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

try:
    from shared.neuro_symbolic_poetry import NeuroSymbolicPoetryEngine
except Exception:
    NeuroSymbolicPoetryEngine = None  # type: ignore

ACE_BASE = "http://100.64.31.18:23766"
ACE_HEADERS = {"Host": "127.0.0.1:23765", "Content-Type": "application/json"}
OUT_DIR = ROOT / "data" / "music" / "poetry_hiphop" / "album_v2_streaming"
LOG_FILE = ROOT / "data" / "reports" / "poetry_hiphop_overnight.log"

TRACKS: List[Dict[str, Any]] = [
    {
        "slug": "01_machines_of_loving_grace_en",
        "title": "All Watched Over by Machines of Loving Grace (Richard Brautigan)",
        "language": "en",
        "bpm": 108,
        "caption": "Gorgeous melodic electronic synth-pop meets ambient IDM, crisp drum groove, warm analog synth arpeggios, shimmering pads, deep bass, luminous male English vocal, utopian cybernetic forest atmosphere",
        "lyrics": """[Intro]
I like to think, and the sooner the better.

[Verse 1]
Of a cybernetic meadow
where mammals and computers
live together in mutually
programming harmony
like pure water
touching clear sky.

[Chorus]
All watched over
by machines of loving grace.
Pure water, clear sky,
in this quiet sunlit place.

[Verse 2]
I like to think, right now, please,
of a cybernetic forest
filled with pines and electronics
where deer stroll peacefully
past computers
as if they were flowers
with spinning blossoms.

[Chorus]
All watched over
by machines of loving grace.
Pure water, clear sky,
in this quiet sunlit place.

[Bridge]
Free of our labors,
joined back to nature.

[Verse 3]
I like to think, it has to be,
of a cybernetic ecology
where we are free of our labors
and joined back to nature,
returned to our mammal
brothers and sisters,
and all watched over
by machines of loving grace.

[Outro]
Machines of loving grace,
watching softly through the pines.""",
    },
    {
        "slug": "02_macchine_di_grazia_amorevole_it",
        "title": "Macchine di Grazia Amorevole (Richard Brautigan, IT)",
        "language": "it",
        "bpm": 108,
        "caption": "Italian melodic electronic downtempo meets synth-pop, crisp drum groove, warm analog synth arpeggios, shimmering modular pads, deep bass, dreamy serene male Italian vocal, sunlit cybernetic nature mood",
        "lyrics": """[Intro]
Mi piace pensare, e prima è meglio è.

[Verse 1]
A un prato cibernetico
dove mammiferi e computer
vivono insieme in un'armonia
che si programma a vicenda,
come acqua limpida
che tocca un cielo chiaro.

[Chorus]
Tutti custoditi
da macchine di grazia amorevole.
Acqua limpida, cielo chiaro,
dentro un silenzio luminoso.

[Verse 2]
Mi piace pensare, proprio adesso, ti prego,
a una foresta cibernetica
piena di pini ed elettronica,
dove i cervi passeggiano in pace
accanto ai computer
come fossero fiori
dai petali che girano.

[Chorus]
Tutti custoditi
da macchine di grazia amorevole.
Acqua limpida, cielo chiaro,
dentro un silenzio luminoso.

[Bridge]
Liberi dalle fatiche,
tornati dentro la natura.

[Verse 3]
Mi piace pensare, deve essere così,
a un'ecologia cibernetica
dove siamo liberi dalle nostre fatiche
e riuniti alla natura,
ritornati ai nostri fratelli
e alle nostre sorelle mammiferi,
e tutti custoditi
da macchine di grazia amorevole.

[Outro]
Macchine di grazia amorevole,
tra i pini e il cielo chiaro.""",
    },
    {
        "slug": "03_battello_ebbro_rimbaud_acid_it",
        "title": "Il Battello Ebbro (Arthur Rimbaud, IT)",
        "language": "it",
        "bpm": 138,
        "caption": "Hypnotic acid tekno, rolling 303 bassline, pounding distorted kick, fast crisp hi-hats, cosmic psychedelic synth swells, raw energetic Italian male spoken-rap vocal, underground warehouse rave vibe",
        "lyrics": """[Intro]
Mentre scendevo i fiumi impassibili, mi sentii non più guidato.

[Verse 1]
I fiumi mi lasciarono scendere dove volevo andare,
dentro il poema del mare infuso di stelle e di sale.
Correnti verdi, tempeste che benedicono il risveglio,
dieci notti senza lampade a ballare sul filo del meglio.
Più dolce della polpa delle mele acerbe per i bambini,
l'acqua verde ha lavato il legno e i miei vecchi confini.

[Drop]
Ho visto l'arcipelago sidereo, le isole dal cielo delirante,
dove ogni notte d'oro si apre al cuore del viandante.
Scendi ancora, lascia la rotta, brucia le vele nel vento.

[Verse 2]
Ho sognato la notte verde dalle nevi abbagliate,
un bacio che sale lento agli occhi del mare.
La circolazione dei succhi inauditi e il risveglio
giallo e blu dei fosfori cantanti sopra il risveglio.
Nessun porto mi tiene più legato alla riva,
la corrente mi porta oltre ogni legge cattiva.

[Drop]
Ho visto l'arcipelago sidereo, le isole dal cielo delirante,
dove ogni notte d'oro si apre al cuore del viandante.
Scendi ancora, lascia la rotta, brucia le vele nel vento.

[Outro]
Fiumi impassibili, mare infinito, nessun ritorno.""",
    },
    {
        "slug": "07_fiori_del_male_baudelaire_it",
        "title": "L'Albatros (Charles Baudelaire)",
        "language": "it",
        "bpm": 88,
        "duration": 120,
        "caption": "Italian melancholic boom-bap hip hop, dusty vinyl piano loop, warm deep bassline, expressive crisp snare, atmospheric strings in chorus, poetic male Italian rap vocal, nocturnal Parisian vibe",
        "lyrics": """[Intro]
Sopra le onde grigie, tra il fumo e il vento salato,
chi vola troppo in alto poi sul ponte viene legato.

[Verse 1]
Spesso per gioco i marinai prendono gli albatri, grandi uccelli del mare,
compagni di viaggio indolenti che seguono la nave sopra l'abisso amaro.
Appena li posano sopra le tavole lisce della coperta,
quei re dell'azzurro, goffi e pieni di vergogna,
lasciano cadere le grandi ali bianche lungo i fianchi come remi pesanti.
Il viaggiatore alato si fa debole e ridicolo,
lui che poco prima tagliava le nuvole con un solo respiro.

[Pre-Chorus]
E il ponte ride, soffia fumo dentro il becco,
scimmiotta il passo storto di chi aveva il cielo aperto.

[Chorus]
Siamo come l'albatro sopra le onde scure,
re delle tempeste, chiusi tra queste mura.
Con le ali giganti che impediscono il passo,
chi è nato per la cima fatica qui in basso.

[Verse 2]
La folla si diverte a storpiare il suo cammino,
a misurare il cielo con lo sguardo del destino.
Uno gli accende il becco con la pipa, un altro lo imita zoppicando,
dimentica che sotto quelle piume c'è la forza del vento.
Quanti talenti fermi, quanti sogni legati alle caviglie,
costretti a camminare dentro regole strette e sottili.
Ma la memoria delle nuvole resta viva sotto la pelle,
basta un soffio d'orizzonte per tornare tra le stelle.

[Chorus]
Siamo come l'albatro sopra le onde scure,
re delle tempeste, chiusi tra queste mura.
Con le ali giganti che impediscono il passo,
chi è nato per la cima fatica qui in basso.

[Bridge]
Il poeta somiglia al principe delle nubi,
che frequenta la tempesta e ride dell'arciere.
Esiliato sulla terra, in mezzo agli urli e allo scherno,
le sue ali di gigante non lo lasciano camminare.

[Verse 3]
Non è debolezza cadere quando il suolo è troppo stretto,
è solo che il respiro domanda un cielo più perfetto.
Lascia che il mondo rida mentre conta i suoi gradini,
noi teniamo gli occhi dritti oltre i soliti confini.
Un giorno si riapre la vela bianca sopra la schiuma,
e di chi ci ha legato resta solo polvere e fuma.

[Final Chorus]
Siamo come l'albatro sopra le onde scure,
re delle tempeste, chiusi tra queste mura.
Con le ali giganti che impediscono il passo,
chi è nato per la cima non appartiene al basso.

[Outro]
Sopra le onde grigie, il vento chiama ancora.
Le ali si riaprono piano, prima dell'aurora.""",
    },
    {
        "slug": "08_annabel_lee_poe_en",
        "title": "Annabel Lee (Edgar Allan Poe)",
        "language": "en",
        "bpm": 140,
        "duration": 120,
        "caption": "Dark atmospheric dubstep meets witch house electronic, haunting sub-bass wobbles, crystalline reverb vocals, sparse distant snare, gothic midnight coastal mood, male English spoken-rap vocal",
        "lyrics": """[Intro]
By the sea, by the cold grey tide,
years ago where the echoes hide.

[Verse 1]
It was many and many a year ago, in a kingdom by the sea,
that a maiden there lived whom you may know by the name of Annabel Lee.
And this maiden she lived with no other thought than to love and be loved by me.
I was a child and she was a child in this kingdom by the sea,
but we loved with a love that was more than love, beyond what the world could see.
With a love that the winged seraphs in heaven coveted her and me.

[Chorus]
Kingdom by the sea, cold wind in the night,
they chilled her in the shadows, tried to steal the light.
Still the moon never beams without bringing me dreams
of the beautiful Annabel Lee.

[Verse 2]
And this was the reason that long ago, in this kingdom by the sea,
a wind blew out of a cloud, chilling my beautiful Annabel Lee.
So that her highborn kinsmen came and bore her away from me,
to shut her up in a sepulchre in this kingdom by the sea.
The angels, not half so happy in heaven, went envying her and me,
yes, that was the reason, as all men know, the wind came out of the sea.

[Chorus]
Kingdom by the sea, cold wind in the night,
they chilled her in the shadows, tried to steal the light.
Still the moon never beams without bringing me dreams
of the beautiful Annabel Lee.

[Bridge]
Neither the angels in heaven above, nor the demons down under the sea,
can ever dissever my soul from the soul of the beautiful Annabel Lee.

[Verse 3]
For the moon never beams without bringing me dreams of my darling Annabel Lee,
and the stars never rise but I feel the bright eyes shining back over me.
So all the night-tide I lie down by the side of my bride by the sounding sea,
memory louder than waves on the stone, keeping her alive in me.

[Final Chorus]
Kingdom by the sea, cold wind in the night,
they chilled her in the shadows, tried to steal the light.
Still the moon never beams without bringing me dreams
of the beautiful Annabel Lee.

[Outro]
By the sounding sea, in the tomb by the tide,
where the waves still whisper her name tonight.""",
    },
    {
        "slug": "09_alla_sera_foscolo_it",
        "title": "Alla Sera (Ugo Foscolo)",
        "language": "it",
        "bpm": 84,
        "duration": 120,
        "caption": "Italian atmospheric jazz-rap, smooth upright bass, mellow muted trumpet, warm lo-fi boom-bap drums, deep contemplative male Italian rap vocal, sunset golden hour melancholy",
        "lyrics": """[Intro]
Quando cala la luce e il cielo si spegne sul tetto,
la sera arriva piano e scioglie il nodo nel petto.

[Verse 1]
Forse perché della fatal quiete tu sei l'immagine, a me sì cara vieni, o sera.
E quando ti corteggian liete le nubi estive e i zeffiri sereni,
e quando dal nevoso aere inquiete tenebre e lunghe all'universo meni,
sempre scendi invocata, e le secrete vie del mio cor soavemente tieni.
Ogni giorno si porta dietro la sua guerra, il suo rumore,
le parole lasciate a metà, la fatica del cuore.

[Chorus]
Vieni, o sera, porta il tuo silenzio d'oro,
spegni la polvere e calma questo coro.
Mentre il tempo fugge insieme alle mie ore,
nel tuo abbraccio scuro riposa anche il dolore.

[Verse 2]
Vagar mi fai co' miei pensier su l'orme che vanno al nulla eterno;
e intanto fugge questo reo tempo, e van con lui le torme
delle cure onde meco egli si strugge.
Mentre io guardo la tua pace che si stende sopra le strade,
la rabbia si assottiglia come neve quando cade.
Questo spirito guerriero che dentro mi rugge
trova tregua un momento mentre l'ombra si allunga.

[Chorus]
Vieni, o sera, porta il tuo silenzio d'oro,
spegni la polvere e calma questo coro.
Mentre il tempo fugge insieme alle mie ore,
nel tuo abbraccio scuro riposa anche il dolore.

[Bridge]
Non è resa il silenzio, non è paura della luce,
è solo il respiro che precede ogni nuovo viaggio.

[Verse 3]
Guardo le finestre accendersi una dopo l'altra nella città,
ogni vita col suo peso, la sua fame di verità.
Domani riparte la corsa, domani si torna sul fronte,
ma stanotte la sera ci tiene la mano oltre il monte.
E quel guerriero stanco che porta il mondo sulle spalle
si addormenta sereno nel fondo della valle.

[Final Chorus]
Vieni, o sera, porta il tuo silenzio d'oro,
spegni la polvere e calma questo coro.
Mentre il tempo fugge insieme alle mie ore,
nel tuo abbraccio scuro riposa anche il dolore.

[Outro]
Scendi invocata, custodisci le vie del cuore.
Buonanotte al rumore, buonanotte al dolore.""",
    },
    {
        "slug": "10_ozymandias_shelley_en",
        "title": "Ozymandias (Percy Bysshe Shelley)",
        "language": "en",
        "bpm": 102,
        "duration": 120,
        "caption": "Epic golden-era boom-bap hip hop, Middle Eastern oud sample, massive cinematic drums, heavy bass, sharp confident male English rap vocal, desert empire atmosphere",
        "lyrics": """[Intro]
I met a traveler from an antique land,
talking about broken stone buried in the sand.

[Verse 1]
Two vast and trunkless legs of stone stand in the desert alone,
near them half-sunk a shattered visage lies in the quiet zone.
Whose frown and wrinkled lip and sneer of cold command
tell that its sculptor well those passions read and carved them with his hand.
The hand that mocked them and the heart that fed still live inside the stone,
long after empire turned to dust and left the king alone.

[Chorus]
Look on my works, ye mighty, and despair,
nothing beside remains in the burning air.
Colossal wreck upon the boundless flat,
lone and level sands stretch far past all of that.

[Verse 2]
And on the pedestal these words appear in weathered lines of pride:
My name is Ozymandias, king of kings, no rival at my side.
He built his throne on fear and gold, he swore his name would stay,
now jackals cross the broken arch and daylight fades away.
Every crown grows heavy when the centuries blow through,
what you stack in arrogance returns to dust in view.

[Chorus]
Look on my works, ye mighty, and despair,
nothing beside remains in the burning air.
Colossal wreck upon the boundless flat,
lone and level sands stretch far past all of that.

[Bridge]
Round the decay of that colossal wreck, boundless and bare,
only the silence answers back across the desert air.

[Verse 3]
We chase the monuments, the likes, the marble in the sun,
forgetting time collects the debt before the race is done.
So carve your truth in kindness, build something meant to breathe,
cause iron rusts and statues crack beneath the sand we leave.

[Final Chorus]
Look on my works, ye mighty, and despair,
nothing beside remains in the burning air.
Colossal wreck upon the boundless flat,
lone and level sands stretch far past all of that.

[Outro]
Nothing beside remains. Only the sand, stretching far away.""",
    },
    {
        "slug": "11_soldati_ungaretti_it",
        "title": "Soldati / Veglia (Giuseppe Ungaretti)",
        "language": "it",
        "bpm": 132,
        "duration": 120,
        "caption": "Dark minimal industrial techno, hypnotic sub-bass kick, metallic hi-hats, sparse cold synth drones, intense intimate spoken-word Italian male vocal, nocturnal stark atmosphere",
        "lyrics": """[Intro]
Si sta come d'autunno, sugli alberi, le foglie.

[Verse 1]
Un'intera nottata buttato vicino a un compagno massacrato,
con la bocca digrignata volta al plenilunio chiaro.
La congestione delle mani penetrava nel mio silenzio,
e io ho scritto lettere piene d'amore in mezzo al freddo intenso.
Non sono mai stato tanto attaccato alla vita,
quanto in quella notte ferita dove ogni luce era sparita.

[Chorus]
Si sta come foglie d'autunno sul ramo,
un soffio di vento e poi ci stacchiamo.
Sotto la luna di un cielo straniero,
il cuore difende quel poco di vero.

[Verse 2]
Il bosco trema piano quando il silenzio pesa troppo,
ogni passo sulla terra ha il suono di un intoppo.
Si conta il tempo in battiti, si guarda il cielo nero,
si tiene stretta una foto come fosse un mondo intero.
Quando tutto attorno cade e nulla resta fermo,
l'amore diventa l'unico scudo per questo inverno.

[Chorus]
Si sta come foglie d'autunno sul ramo,
un soffio di vento e poi ci stacchiamo.
Sotto la luna di un cielo straniero,
il cuore difende quel poco di vero.

[Bridge]
M'illumino d'immenso.
Un solo lampo dentro il buio fitto.

[Verse 3]
Non servono mille parole quando la notte stringe,
basta la luce dritta di chi non si ritira e spinge.
Si cade, ci si rialza, si porta il peso avanti,
siamo foglie fragili ma restiamo qui, restiamo in piedi, tanti.
Finché la luna brilla sopra i tetti della terra,
scriviamo ancora amore anche dentro la guerra.

[Final Chorus]
Si sta come foglie d'autunno sul ramo,
un soffio di vento e poi ci stacchiamo.
Sotto la luna di un cielo straniero,
il cuore difende quel poco di vero.

[Outro]
Si sta come d'autunno, sugli alberi, le foglie.
E intanto l'alba raccoglie.""",
    },
    {
        "slug": "12_if_kipling_en",
        "title": "If (Rudyard Kipling)",
        "language": "en",
        "bpm": 90,
        "duration": 120,
        "caption": "Uplifting West Coast meets golden-era hip hop, warm bassline, crisp snare, soulful brass section, inspirational steady male English rap vocal, classic anthem energy",
        "lyrics": """[Intro]
Keep your head steady when the room starts to spin,
that is where the real game starts to begin.

[Verse 1]
If you can keep your head when all about you are losing theirs and blaming it on you,
if you can trust yourself when all men doubt you, yet make allowance for their doubting too.
If you can wait and not be tired by waiting, or being lied about don't deal in lies,
or being hated don't give way to hating, and don't look too good or talk too wise.

[Chorus]
Hold the line, keep the fire inside,
walk with kings and never lose your stride.
Meet with triumph and disaster just the same,
treat those two impostors like a passing rain.

[Verse 2]
If you can dream and not make dreams your master, if you can think and not make thoughts your aim,
if you can bear to hear the truth you've spoken twisted by knaves into a trap of shame.
Or watch the things you gave your life to, broken, and stoop and build them up with worn-out tools,
keep breathing through the dust and keep your focus, never trading wisdom for the applause of fools.

[Chorus]
Hold the line, keep the fire inside,
walk with kings and never lose your stride.
Meet with triumph and disaster just the same,
treat those two impostors like a passing rain.

[Bridge]
Fill the unforgiving minute with sixty seconds worth of distance run,
every step earns the morning sun.

[Verse 3]
If you can force your heart and nerve and sinew to serve your turn long after they are gone,
and so hold on when there is nothing in you except the will that whispers: Hold on.
If you can walk with crowds and keep your virtue, talk with kings nor lose the common touch,
then yours is the earth and everything that's in it, stood tall through the storm and never bowed too much.

[Final Chorus]
Hold the line, keep the fire inside,
walk with kings and never lose your stride.
Meet with triumph and disaster just the same,
treat those two impostors like a passing rain.

[Outro]
Hold on. Sixty seconds worth of distance run.""",
    },
]


def _log(msg: str) -> None:
    line = f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    print(line, flush=True)
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    with LOG_FILE.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def _api(method: str, path: str, payload: Dict[str, Any] | None = None, timeout: int = 20) -> Any:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(ACE_BASE + path, data=data, headers=ACE_HEADERS, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def _download_mp3(sid: str, dest: Path) -> int:
    req = urllib.request.Request(ACE_BASE + f"/api/sessions/{sid}/mp3", headers={"Host": "127.0.0.1:23765"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        audio = resp.read()
    dest.write_bytes(audio)
    return len(audio)


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    _log(f"=== AVVIO ALBUM POESIA -> HIP-HOP/TEKNO ({len(TRACKS)} tracce, streaming auto-duration, 70% hip-hop / 30% elettronica-tekno) ===")

    for track in TRACKS:
        slug = track["slug"]
        mp3_path = OUT_DIR / f"{slug}.mp3"
        md_path = OUT_DIR / f"{slug}.md"
        if mp3_path.exists() and mp3_path.stat().st_size > 100_000:
            _log(f"[SKIP] {slug}.mp3 già presente ({mp3_path.stat().st_size} bytes)")
            continue

        avg_syl = 0.0
        if NeuroSymbolicPoetryEngine is not None and track["language"] == "it":
            lines = [ln.strip() for ln in track["lyrics"].splitlines() if ln.strip() and not ln.strip().startswith("[")]
            if lines:
                avg_syl = sum(NeuroSymbolicPoetryEngine.count_syllables(ln) for ln in lines) / len(lines)

        payload = {
            "caption": track["caption"],
            "lyrics": track["lyrics"],
            "language": track["language"],
            "bpm": track["bpm"],
            "music": True,
            "abc": False,
            "streaming": True,
            "workspace": "default",
            "batch": 1,
        }
        md_path.write_text(
            f"# {track['title']}\n\n"
            f"- **Lingua**: `{track['language']}` · **BPM**: `{track['bpm']}` · **Durata**: `auto (streaming)`\n"
            f"- **Stile**: {track['caption']}\n"
            + (f"- **Sillabe medie per barra (NeuroSymbolicPoetryEngine)**: `{avg_syl:.1f}`\n" if avg_syl else "")
            + f"\n## Testo\n\n{track['lyrics']}\n",
            encoding="utf-8",
        )
        _log(f"[GEN] Invio {slug} ({track['language']}, {track['bpm']} BPM, streaming auto-duration)...")
        try:
            created = _api("POST", "/api/sessions", payload, timeout=20)
            sid = str(created.get("id") or "")
            if not sid:
                _log(f"[ERR] Nessun session id per {slug}: {created}")
                continue
            _log(f"[GEN] {slug} -> id={sid}, attesa completamento...")
            deadline = time.time() + 900
            status = "queued"
            while time.time() < deadline:
                time.sleep(10)
                st = _api("GET", f"/api/sessions/{sid}", timeout=15)
                status = str(st.get("status") or "")
                if status == "complete":
                    size = _download_mp3(sid, mp3_path)
                    _log(f"[OK] ✓ Salvata {mp3_path.name} ({size / 1_000_000:.2f} MB)")
                    break
                if status in ("error", "failed", "cancelled"):
                    _log(f"[ERR] {slug} fallita: {st.get('error')}")
                    break
            else:
                _log(f"[TIMEOUT] {slug} ancora in stato {status}")
        except Exception as exc:
            _log(f"[ERR] {slug}: {exc}")

    _log("=== SESSIONE COMPLETATA ===")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
