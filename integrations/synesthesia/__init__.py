# SPDX-License-Identifier: Apache-2.0
"""HyperSpace 00MESH Synesthesia Engine — audio-driven visual & sonic hallucination mapping."""

from .engine import (
    SynesthesiaFrame,
    SynesthesiaProfile,
    analyze_audio_synesthesia,
    blend_sonic_bed_ffmpeg,
    generate_sonic_texture_wav,
)

__all__ = [
    "SynesthesiaFrame",
    "SynesthesiaProfile",
    "analyze_audio_synesthesia",
    "blend_sonic_bed_ffmpeg",
    "generate_sonic_texture_wav",
]
