# SPDX-License-Identifier: Apache-2.0
"""Test unitari per Anna Desktop Companion (privacy guardrails) e Talking-Head Reel RMS."""

from __future__ import annotations

import math
from pathlib import Path
import struct
import tempfile
import unittest
import wave

from scripts.anna_desktop_companion import (
    ScreenContext,
    explain_context_locally,
    is_context_sensitive,
)
from scripts.anna_talking_reel import compute_frame_rms_envelope
from scripts.serie_reel_hyperspace_anna import load_episodes, split_caption_chunks


class TestAnnaCompanionAndReel(unittest.TestCase):
    def test_denylist_blocca_password_manager_e_incognito(self) -> None:
        self.assertIsNotNone(is_context_sensitive("1Password", "Cassaforte"))
        self.assertIsNotNone(is_context_sensitive("Keychain Access", "login"))
        self.assertIsNotNone(is_context_sensitive("Google Chrome", "Scheda - Navigazione in incognito"))
        self.assertIsNotNone(is_context_sensitive("Code", ".env — hyperspace"))
        self.assertIsNone(is_context_sensitive("Finder", "Documenti"))

    def test_explain_context_rispetta_blocco_privacy(self) -> None:
        ctx = ScreenContext(
            platform="macos",
            app_name="1Password",
            window_title="[ESCLUSO]",
            blocked_by_privacy=True,
            reason="Applicazione protetta esclusa per privacy (1Password)",
        )
        msg = explain_context_locally(ctx, ollama_url="http://127.0.0.1:9")
        self.assertIn("privacy", msg.lower())

    def test_compute_frame_rms_envelope_su_wav_sintetico(self) -> None:
        sr = 24000
        dur = 0.5
        n_samples = int(sr * dur)
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tf:
            wav_p = Path(tf.name)
        try:
            with wave.open(str(wav_p), "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(sr)
                buf = bytearray()
                for i in range(n_samples):
                    # Prima metà parlata (tono forte), seconda metà silenzio
                    amp = 14000 if i < n_samples // 2 else 0
                    val = int(math.sin(2 * math.pi * 220 * (i / sr)) * amp)
                    buf.extend(struct.pack("<h", val))
                wf.writeframes(buf)

            levels = compute_frame_rms_envelope(wav_p, fps=20, tail_seconds=0.1)
            self.assertGreaterEqual(len(levels), 12)
            self.assertGreater(max(levels[:5]), 0.4)
            self.assertEqual(levels[-1], 0.0)
        finally:
            wav_p.unlink(missing_ok=True)

    def test_serie_reel_manifest_e_caption_chunks(self) -> None:
        manifest = load_episodes()
        episodes = manifest.get("episodes", [])
        self.assertGreaterEqual(len(episodes), 6)
        ep3_speakers = {s.get("speaker") for s in episodes[2]["scenes"]}
        self.assertIn("aurora", ep3_speakers)
        chunks = split_caption_chunks("Uno due tre quattro cinque sei sette otto nove", max_words=4)
        self.assertEqual(chunks, ["Uno due tre quattro", "cinque sei sette otto", "nove"])


if __name__ == "__main__":
    unittest.main()
