# SPDX-License-Identifier: Apache-2.0
"""Unit tests for integrations.synesthesia.engine."""
from __future__ import annotations

import json
from pathlib import Path

from integrations.synesthesia import (
    analyze_audio_synesthesia,
    blend_sonic_bed_ffmpeg,
    generate_sonic_texture_wav,
)


def test_synesthesia_generate_analyze_and_blend(tmp_path: Path) -> None:
    bed = generate_sonic_texture_wav(
        tmp_path / "copper_bed.wav",
        duration_s=2.0,
        bpm=74.0,
        root_hz=108.0,
        binaural_hz=4.0,
    )
    assert bed.exists() and bed.stat().st_size > 100_000

    profile = analyze_audio_synesthesia(bed, bpm=74.0, fps=5.0)
    assert profile.frame_count if hasattr(profile, "frame_count") else len(profile.frames) >= 9
    assert all(0.0 <= f.energy <= 1.0 for f in profile.frames)
    assert all(0.0 <= f.hue_deg < 360.0 for f in profile.frames)

    out_json = profile.save_json(tmp_path / "synesthesia_map.json")
    data = json.loads(out_json.read_text(encoding="utf-8"))
    assert data["bpm"] == 74.0
    assert data["palette"] == "copper_oak_dub"

    blended = blend_sonic_bed_ffmpeg(bed, bed, tmp_path / "blended.flac", bed_volume=0.15)
    assert blended.exists() and blended.stat().st_size > 10_000
