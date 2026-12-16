#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Map Italian verse annotations to a deterministic ComfyUI image brief.

This module does not generate poetry, claim a full Italian metrical scan, or
submit image jobs. Syllable counts and rhyme tails inferred from plain text are
explicitly heuristic. Callers with a linguistic analyzer can pass stress
positions and rhyme keys to avoid those estimates.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Sequence

from shared.image_jobs import nuovo_job


_VOWELS = "aeiouàèéìòù"
_VOWEL_GROUP = re.compile(r"[aeiouàèéìòù]+", re.IGNORECASE)
_WORD = re.compile(r"[\wÀ-ÖØ-öø-ÿ']+", re.UNICODE)
_TOKEN = re.compile(r"[^\w]+", re.UNICODE)

# Curated visual motifs. Order is stable so identical input produces identical
# prompts and palettes; mappings are deliberately modest and do not infer mood.
_MOTIFS: tuple[tuple[str, str, tuple[int, int, int]], ...] = (
    ("alba", "dawn", (245, 190, 130)),
    ("aurora", "aurora", (230, 150, 210)),
    ("cielo", "open sky", (105, 155, 220)),
    ("fiore", "wildflowers", (225, 145, 165)),
    ("fuoco", "warm ember light", (225, 105, 65)),
    ("luna", "moonlight", (195, 205, 225)),
    ("mare", "still sea", (65, 135, 185)),
    ("notte", "deep night", (45, 50, 90)),
    ("ombra", "soft shadows", (90, 85, 105)),
    ("oro", "muted gold", (205, 170, 80)),
    ("pioggia", "fine rain", (115, 145, 165)),
    ("radice", "delicate roots", (135, 110, 80)),
    ("silenzio", "quiet negative space", (210, 205, 195)),
    ("terra", "earth tones", (145, 115, 85)),
    ("vento", "wind-swept lines", (155, 190, 195)),
)


@dataclass(frozen=True)
class VerseMeasure:
    """One verse with approximate syllable count and optional trusted analysis."""

    text: str
    estimated_syllables: int
    stress_positions: tuple[int, ...]
    rhyme_key: str
    rhyme_is_heuristic: bool


@dataclass(frozen=True)
class ProsodyVisualSpec:
    """Stable, ComfyUI-ready visual brief plus auditable analysis metadata."""

    prompt_comfyui: str
    palette_rgb: tuple[tuple[int, int, int], ...]
    typography: str
    measures: tuple[VerseMeasure, ...]
    rhyme_groups: tuple[str, ...]
    syllable_source: str

    def as_job(self, **job_options) -> dict:
        """Create a normal validated image job; no ComfyUI/network call occurs."""
        return nuovo_job(self.prompt_comfyui, **job_options)


class ProsodyComfyBridge:
    """Build visual prompts from verses and optional linguistic annotations.

    ``stress_positions`` is a sequence of 1-based syllable positions per verse.
    ``rhyme_keys`` supplies normalized keys that identify actual rhyme classes;
    when omitted, the final vowel-tail heuristic is used and marked as such.
    Syllable counts always remain estimates unless supplied by the caller.
    """

    def analyze(
        self,
        verses: Sequence[str],
        *,
        syllable_counts: Sequence[int] | None = None,
        stress_positions: Sequence[Sequence[int]] | None = None,
        rhyme_keys: Sequence[str] | None = None,
    ) -> tuple[VerseMeasure, ...]:
        lines = self._normalize_verses(verses)
        self._check_parallel("syllable_counts", syllable_counts, len(lines))
        self._check_parallel("stress_positions", stress_positions, len(lines))
        self._check_parallel("rhyme_keys", rhyme_keys, len(lines))

        measures: list[VerseMeasure] = []
        for i, line in enumerate(lines):
            syllables = self._syllable_estimate(line) if syllable_counts is None else syllable_counts[i]
            if isinstance(syllables, bool) or not isinstance(syllables, int) or syllables < 1:
                raise ValueError(f"syllable_counts[{i}] deve essere un intero positivo")

            stresses = () if stress_positions is None else tuple(stress_positions[i])
            if any(isinstance(p, bool) or not isinstance(p, int) or not 1 <= p <= syllables
                   for p in stresses):
                raise ValueError(f"stress_positions[{i}] deve contenere posizioni sillabiche 1..{syllables}")
            if len(set(stresses)) != len(stresses):
                raise ValueError(f"stress_positions[{i}] contiene duplicati")

            supplied_rhyme = rhyme_keys is not None
            rhyme = self._normalize_key(rhyme_keys[i]) if supplied_rhyme else self._rhyme_tail(line)
            if not rhyme:
                raise ValueError(f"rhyme_keys[{i}] non può essere vuota" if supplied_rhyme
                                 else f"non riesco a stimare la rima del verso {i + 1}")
            measures.append(VerseMeasure(line, syllables, tuple(sorted(stresses)), rhyme,
                                         rhyme_is_heuristic=not supplied_rhyme))
        return tuple(measures)

    def build(
        self,
        verses: Sequence[str],
        *,
        syllable_counts: Sequence[int] | None = None,
        stress_positions: Sequence[Sequence[int]] | None = None,
        rhyme_keys: Sequence[str] | None = None,
    ) -> ProsodyVisualSpec:
        measures = self.analyze(
            verses, syllable_counts=syllable_counts,
            stress_positions=stress_positions, rhyme_keys=rhyme_keys,
        )
        normalized_text = " ".join(self._fold(m.text) for m in measures)
        motifs = [(label, color) for word, label, color in _MOTIFS
                  if re.search(rf"(?<!\w){re.escape(word)}(?:\w*)?(?!\w)", normalized_text)]
        if not motifs:
            motifs = [("dreamlike atmosphere", (150, 145, 165))]

        labels: dict[str, str] = {}
        groups = tuple(labels.setdefault(m.rhyme_key, chr(65 + len(labels))) for m in measures)
        scheme = "".join(groups)
        has_scansion = any(m.stress_positions for m in measures)
        stress_note = "accent pattern annotated" if has_scansion else "unscanned natural rhythm"
        palette = tuple(dict.fromkeys(color for _, color in motifs))
        motif_text = ", ".join(label for label, _ in motifs)
        typography = "light editorial serif, generous negative space"
        if len(measures) >= 4 and len(set(groups)) <= 2:
            typography = "light editorial serif, stanza-aware layout, generous negative space"
        palette_text = ", ".join("#%02X%02X%02X" % color for color in palette)
        prompt = (
            "poetic ink-and-wash illustration, " + motif_text
            + f", {stress_note}, rhyme grouping {scheme}, "
            f"palette {palette_text}, {typography}, no invented lettering"
        )
        return ProsodyVisualSpec(
            prompt_comfyui=prompt,
            palette_rgb=palette,
            typography=typography,
            measures=measures,
            rhyme_groups=groups,
            syllable_source="provided" if syllable_counts is not None else "heuristic",
        )

    @staticmethod
    def _normalize_verses(verses: Sequence[str]) -> tuple[str, ...]:
        if isinstance(verses, (str, bytes)):
            raise TypeError("verses deve essere una sequenza di versi, non una singola stringa")
        lines = tuple(" ".join(str(line or "").split()) for line in verses)
        if not 1 <= len(lines) <= 16:
            raise ValueError("sono richiesti da 1 a 16 versi")
        if any(not line for line in lines):
            raise ValueError("i versi non possono essere vuoti")
        if any(len(line) > 500 for line in lines):
            raise ValueError("ogni verso deve contenere al massimo 500 caratteri")
        return lines

    @staticmethod
    def _check_parallel(name: str, values: Sequence | None, expected: int) -> None:
        if values is not None and len(values) != expected:
            raise ValueError(f"{name} deve avere {expected} elementi")

    @staticmethod
    def _fold(text: str) -> str:
        decomposed = unicodedata.normalize("NFKD", text.casefold())
        return "".join(c for c in decomposed if not unicodedata.combining(c))

    @classmethod
    def _normalize_key(cls, key: str) -> str:
        if not isinstance(key, str):
            raise TypeError("le rhyme_keys devono essere stringhe")
        return _TOKEN.sub("", cls._fold(key.strip()))

    @classmethod
    def _syllable_estimate(cls, line: str) -> int:
        """Count vowel nuclei and estimate sinalefe between adjacent words."""
        words = _WORD.findall(cls._fold(line))
        if not words:
            return 0
        nuclei = [len(_VOWEL_GROUP.findall(word)) for word in words]
        count = sum(max(1, n) for n in nuclei)
        # A rough sinalefe adjustment only; hiatus, synizesis, elision and
        # stress-dependent Italian metrical rules require a language analyzer.
        for left, right in zip(words, words[1:]):
            if left[-1:] in _VOWELS and right[:1] in _VOWELS:
                count -= 1
        return max(1, count)

    @classmethod
    def _rhyme_tail(cls, line: str) -> str:
        words = _WORD.findall(cls._fold(line))
        if not words:
            return ""
        last = words[-1]
        vowel_positions = [i for i, char in enumerate(last) if char in _VOWELS]
        return last[vowel_positions[-1]:] if vowel_positions else ""


__all__ = ["ProsodyComfyBridge", "ProsodyVisualSpec", "VerseMeasure"]
