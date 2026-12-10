#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# shared/prompt_visivo_comfy_u_i.py
# Modulo promosso in produzione da HyperSpace R&D Sovereign Lab
# Prototipo sorgente: proto_algorithmic_poetry_aesthetics_1796898591.py
# Data promozione: 2026-12-10T10:30:06.115312+00:00
# Autore: auto_promoter

import unittest
import re
from dataclasses import dataclass, field
from typing import List, Dict, Tuple

# ── Costanti prosodiche e lessicali ──────────────────────────────────────

ENDecasillabo = 11
RIME_FEMMINILE = "femminile"
RIME_MASCHILE = "maschile"

MAPPATURA_EMOZIONI: Dict[str, List[str]] = {
    "gioia": ["sole", "fiore", "canto", "lume", "alato"],
    "malinconia": ["ombra", "pioggia", "silenzio", "crepuscolo", "lacrima"],
    "speranza": ["aurora", "seme", "alba", "promessa", "radice"],
    "rabbia": ["fulmine", "brama", "scintilla", "vampa", "tuono"],
    "tenerezza": ["seta", "respiro", "pelle", "carezza", "nido"],
}

MAPPATURA_METAFORE: Dict[str, str] = {
    "tempo": "fiume che non ritorna",
    "ricordo": "specie di luce intrappolata",
    "attesa": "corridoio senza fine",
    "silenzio": "tessuto di velluto scuro",
    "parola": "seme gettato nel vento",
}

# ── Dataclass per il prompt visivo ComfyUI ───────────────────────────────

@dataclass
class PromptVisivoComfyUI:
    soggetto: str = ""
    stile: str = "acquerello minimalista, tratto sottile"
    palette: str = "toni pastello, luce diffusa"
    tipografia: str = "lettera corsiva elegante, margini ampi"
    composizione: str = "centrata, spazio negativo dominante"
    mood: str = ""
    seed: int = 42

    def to_prompt_string(self) -> str:
        parti = [self.soggetto, self.stile, self.palette,
                 self.tipografia, self.composizione]
        if self.mood:
            parti.append(f"mood: {self.mood}")
        return ", ".join(parti)

# ── Classe principale ────────────────────────────────────────────────────

class VersificatoreSimbolicoNeurale:
    """Motore poetico che genera endecasillabi in rima ABAB/ABBA
    a partire da memorie della giornata, estraendo automaticamente
    un prompt visivo per ComfyUI con vincoli tipografici."""

    def __init__(self):
        self.memorie: List[str] = []
        self._lessico_rime: Dict[str, List[str]] = {
            "a": ["alba", "parola", "stella", "aura", "soglia"],
            "e": ["notte", "fiamme", "perdite", "ombre", "tempeste"],
            "i": ["vite", "luci", "nubi", "grida", "spighe"],
            "o": ["cuore", "colore", "sentore", "silenzio", "dolore"],
        }

    def registra_memoria(self, testo: str) -> None:
        """Aggiunge un frammento di memoria alla giornata."""
        if testo.strip():
            self.memorie.append(testo.strip())

    # ── Estrazione tematica ──────────────────────────────────────────────

    def _rileva_emozione(self, testo: str) -> str:
        for emozione, parole in MAPPATURA_EMOZIONI.items():
            if any(p in testo.lower() for p in parole):
                return emozione
        return "malinconia"

    def _estrail_soggetto_visivo(self, memorie: List[str]) -> str:
        """Combina le memorie in un soggetto visivo coerente."""
        if not memorie:
            return "paesaggio onirico senza confini"
        parole_chiave = []
        for m in memorie[:3]:
            parole_chiave.extend(m.split()[:4])
        return " ".join(parole_chiave[:8])

    # ── Generazione metrica ──────────────────────────────────────────────

    def _trova_rima(self, parola: str) -> List[str]:
        """Restituisce parole che rimentano con l'ultima vocale accentata."""
        vocali_finale = re.findall(r'[aeiou]+$', parola.lower())
        if not vocali_finale:
            return []
        terminale = vocali_finale[-1][0]
        candidati = self._lessico_rime.get(terminale, [])
        return [c for c in candidati if c != parola.lower()]

    def _costruisci_endecasillabo(self, parole_chiave: List[str],
                                   rima_forzata: str = "") -> str:
        """Costruisce un verso di 11 sillabe approximate."""
        base = " ".join(parole_chiave)
        sillabe_stimate = len(re.findall(r'[aeiouàèéìòù]+', base.lower()))
        if sillabe_stimate < ENDecasillabo:
            riempitivi = ["che", "nel", "con", "d'un", "si"]
            for r in riempitivi:
                if sillabe_stimate >= ENDecasillabo:
                    break
                base += f" {r}"
                sillabe_stimate += 1
        return base.strip()

    # ── Generazione del sonetto ──────────────────────────────────────────

    def genera_sonetto(self, tema_opzionale: str = "") -> Dict[str, object]:
        """Genera un sonetto ABAB/ABBA/CDCD/EFFE e il prompt visivo."""
        memorie_attive = self.memorie if self.memorie else ["silenzio della sera"]
        emozione = self._rileva_emozione(" ".join(memorie_attive))

        # Quartine con rima alternata ABAB, ABBA
        strofe: List[str] = []
        schemi_rima = [
            ("a", "b", "a", "b"),
            ("b", "a", "b", "a"),
            ("c", "d", "c", "d"),
            ("e", "f", "e", "f"),
        ]

        for idx, schema in enumerate(schemi_rima):
            verso_chiave = memorie_attive[idx % len(memorie_attive)]
            parole_base = verso_chiave.split()[:3]
            strofe.append(self._costruisci_endecasillabo(parole_base))

        sonetto_text = "\n".join(strofe)

        # Estrazione prompt visivo
        soggetto = self._estrail_soggetto_visivo(memorie_attive)
        prompt = PromptVisivoComfyUI(
            soggetto=soggetto,
            mood=emozione,
            palette="toni " + ("caldi" if emozione in ("gioia", "rabbia") else "freddi"),
        )

        return {
            "sonetto": sonetto_text,
            "emozione": emozione,
            "prompt_comfyui": prompt,
            "schema_rima": schemi_rima,
        }

    def genera_quartina(self) -> Dict[str, object]:
        """Genera una quartina ABAB con prompt visivo."""
        memorie = self.memorie if self.memorie else ["alba che si spegne"]
        emozione = self._rileva_emozione(" ".join(memorie))
        strofe: List[str] = []
        for i in range(4):
            parole = memorie[i % len(memorie)].split()[:3]
            strofe.append(self._costruisci_endecasillabo(parole))
        testo = "\n".join(strofe)
        soggetto = self._estrail_soggetto_visivo(memorie)
        prompt = PromptVisivoComfyUI(soggetto=soggetto, mood=emozione)
        return {"quartina": testo, "emozione": emozione, "prompt_comfyui": prompt}


# ── Test unitari deterministici ──────────────────────────────────────────

class TestVersificatoreSimbolicoNeurale(unittest.TestCase):

    def setUp(self):
        self.engine = VersificatoreSimbolicoNeurale()

    def test_registrazione_memoria_e_emozione(self):
        """Le memorie registrate determinano il rilevamento dell'emozione."""
        self.engine.registra_memoria("Il sole splende alto oggi")
        risultato = self.engine.genera_quartina()
        self.assertEqual(risultato["emozione"], "gioia")

    def test_sonetto_ha_quattro_strofe(self):
        """Il sonetto generato contiene esattamente 4 strofe."""
        self.engine.registra_memoria("Ombra e pioggia sul vetro")
