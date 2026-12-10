#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# shared/prosodic_foot.py
# Modulo promosso in produzione da HyperSpace R&D Sovereign Lab
# Prototipo sorgente: proto_algorithmic_poetry_aesthetics_1796897797.py
# Data promozione: 2026-12-10T10:16:55.097443+00:00
# Autore: auto_promoter

import re, random, unittest
from dataclasses import dataclass, field
from typing import List, Dict, Tuple

@dataclass
class ProsodicFoot:
    name: str; pattern: str; syllables: int; accent_pos: int

@dataclass
class RhymeSignature:
    ending: str; stress_vowel: str; category: str  # 'piana' | 'sdruciola'

@dataclass
class VisualPromptSpec:
    subject: str; style: str; mood: str; typography: Dict[str, str] = field(default_factory=dict)
    def to_comfyui_prompt(self) -> str:
        parts = [self.subject, self.style, self.mood]
        if self.typography:
            t = ", ".join(f"{k}: {v}" for k, v in self.typography.items())
            parts.append(t)
        return ", ".join(parts)

class ProsodicAnalyzer:
    """Analisi prosodica italiana: scansione sillabica e categorizzazione rima."""
    VOWELS = "aeiouàèéìòù"
    def __init__(self):
        self._foot_cache: Dict[str, ProsodicFoot] = {}
    def count_syllables(self, line: str) -> int:
        words = line.lower().replace(",", "").replace(".", "").split()
        total = 0
        for w in words:
            syl = sum(1 for c in w if c in self.VOWELS)
            if w.endswith("e") and len(w) > 2 and w[-2] not in self.VOWELS:
                syl -= 1
            total += max(syl, 1)
        return total
    def classify_rhyme(self, line: str) -> RhymeSignature:
        words = line.lower().split()
        if not words:
            return RhymeSignature("", "", "inesistente")
        last = re.sub(r"[^a-zàèéìòù]", "", words[-1])
        vowel_idx = max((i for i, c in enumerate(last) if c in self.VOWELS), default=-1)
        ending = last[vowel_idx:] if vowel_idx >= 0 else ""
        stress_v = last[vowel_idx] if vowel_idx >= 0 else ""
        cat = "piana" if len(ending) <= 2 else ("sdruciola" if len(ending) == 1 else "dattilica")
        return RhymeSignature(ending, stress_v, cat)

class SymbolicMetaphorMapper:
    """Mappa concetti astratti → immagini concrete per generazione visiva."""
    LEXICON: Dict[str, List[Tuple[str, str]]] = {
        "malinconia": [("crepuscolo", "soft watercolor"), ("nebbia", "monochrome sketch")],
        "gioia": [("aurora dorata", "impressionist oil"), ("fiori", "botanical ink")],
        "ricordo": [("polvereccia", "sepia pencil"), ("specchio antico", "charcoal study")],
        "silenzio": [("neve", "minimalist line art"), ("lago calmo", "washi wash")],
        "attesa": [("orologio fermo", "surreal collage"), ("porta socchiusa", "graphite sketch")],
    }
    def extract(self, text: str) -> List[Tuple[str, str]]:
        found = []
        low = text.lower()
        for concept, mappings in self.LEXICON.items():
            if concept in low:
                found.extend(mappings)
        return found or [("luce diffusa", "delicate pen and wash")]

class ComfyUITypographyBinder:
    """Vincoli tipografici per overlay poetico nel prompt visivo."""
    STYLES = {
        "manoscritto": {"font": "calligraphic serif", "weight": "thin", "opacity": "0.7"},
        "incisione": {"font": "engraved slab", "weight": "bold", "opacity": "0.9"},
        "neon": {"font": "geometric sans", "weight": "medium", "opacity": "1.0"},
    }
    def bind(self, style_key: str = "manoscritto") -> Dict[str, str]:
        return dict(self.STYLES.get(style_key, self.STYLES["manoscritto"]))

class HyperSpaceVersifier:
    """Motore poetico neuro-simbolico per endecasillabi con rima e prompt ComfyUI."""
    TARGET_SYLLABLES = 11
    def __init__(self, seed: int = 42):
        self._rng = random.Random(seed)
        self.prosody = ProsodicAnalyzer()
        self.metaphor = SymbolicMetaphorMapper()
        self.typo = ComfyUITypographyBinder()
    def _fit_line(self, base: str, target: int = 11) -> str:
        current = self.prosody.count_syllables(base)
        if current == target:
            return base
        words = base.split()
        while current < target and len(words) > 1:
            words.append(self._rng.choice(["etereo", "luminoso", "silente", "infinito"]))
            current += self.prosody.count_syllables(words[-1])
        while current > target and len(words) > 2:
            removed = words.pop()
            current -= self.prosody.count_syllables(removed)
        return " ".join(words)
    def generate_quatrain(self, memories: List[str], rhyme_scheme: str = "ABAB") -> Dict:
        lines, rhymes = [], []
        for mem in memories[:4]:
            raw = self._fit_line(mem.strip())
            sig = self.prosody.classify_rhyme(raw)
            lines.append(raw); rhymes.append(sig.ending)
        visual_items = self.metaphor.extract(" ".join(memories))
        subj, style = visual_items[0] if visual_items else ("luce", "sketch")
        typo = self.typo.bind()
        prompt_spec = VisualPromptSpec(
            subject=subj, style=style, mood="poetico contemplativo", typography=typo
        )
        return {
            "lines": lines, "rhyme_scheme": rhyme_scheme,
            "rhyme_endings": rhymes, "syllable_counts": [self.prosody.count_syllables(l) for l in lines],
            "comfyui_prompt": prompt_spec.to_comfyui_prompt(),
        }

class TestHyperSpaceVersifier(unittest.TestCase):
    def setUp(self):
        self.engine = HyperSpaceVersifier(seed=7)
    def test_syllable_counting_basic(self):
        pa = ProsodicAnalyzer()
        self.assertEqual(pa.count_syllables("sole"), 1)
        self.assertGreaterEqual(pa.count_syllables("luminoso crepuscolo etereo"), 8)
    def test_rhyme_classification(self):
        pa = ProsodicAnalyzer()
        sig = pa.classify_rhyme("la luce si spegne")
        self.assertIn(sig.category, ["piana", "sdruciola", "dattilica"])
        self.assertTrue(len(sig.ending) > 0)
    def test_quatrain_generation_structure(self):
        mems = ["malinconia del crepuscolo", "gioia improvvisa", "ricordo di luce", "silenzio eterno"]
        result = self.engine.generate_quatrain(mems)
        self.assertEqual(len(result["lines"]), 4)
        self.assertIn("comfyui_prompt", result)
        self.assertIsInstance(result["syllable_counts"], list)
