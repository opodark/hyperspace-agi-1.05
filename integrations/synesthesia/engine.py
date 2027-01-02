# SPDX-License-Identifier: Apache-2.0
"""Synesthesia Engine — maps real audio stems/tracks to chromesthetic visual curves & harmonic sonic beds.

Zero external AI API cost. Uses FFmpeg PCM decoding + pure stdlib math/struct/wave
so it runs identically inside the repository `.venv` (no numpy/librosa required!).

Mappings (inspired by the 2027-01-02 ACID.md trip "The Electric Heartbeat in the Grain"):
  - Sub-bass (low band)  -> radial gravity / copper-wire pulse / warm amber glow
  - Mids (harmonic band) -> oak-grain wave displacement / chromesthesia hue shift
  - Highs (spark band)   -> crystalline dust shimmer / sharp click transients
  - Slow LFO (BPM-sync)  -> subtle stereo sonic halo bed mixed gently under the master
"""
from __future__ import annotations

import json
import math
import struct
import subprocess
import wave
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

FFMPEG = "/opt/homebrew/bin/ffmpeg"


@dataclass(frozen=True)
class SynesthesiaFrame:
    t_s: float
    energy: float
    low_pulse: float
    mid_wave: float
    high_shimmer: float
    hue_deg: float
    grain_warp: float
    bloom: float


@dataclass(frozen=True)
class SynesthesiaProfile:
    source_file: str
    bpm: float
    fps: float
    duration_s: float
    palette: str
    frames: List[SynesthesiaFrame]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "source_file": self.source_file,
            "bpm": self.bpm,
            "fps": self.fps,
            "duration_s": round(self.duration_s, 3),
            "palette": self.palette,
            "frame_count": len(self.frames),
            "frames": [asdict(f) for f in self.frames],
        }

    def save_json(self, dest: Path) -> Path:
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(json.dumps(self.to_dict(), indent=2), encoding="utf-8")
        return dest


def _clamp01(v: float) -> float:
    return 0.0 if v < 0.0 else (1.0 if v > 1.0 else v)


def _decode_mono_rms_bands(audio_path: Path, sample_rate: int = 8000, fps: float = 10.0) -> List[tuple[float, float, float]]:
    """Decode audio via FFmpeg into lightweight mono float PCM and compute smoothed low/mid/high band energies."""
    cmd = [
        FFMPEG, "-v", "error", "-i", str(audio_path),
        "-ac", "1", "-ar", str(sample_rate),
        "-f", "s16le", "-",
    ]
    proc = subprocess.run(cmd, capture_output=True, check=True)
    raw = proc.stdout
    n_samples = len(raw) // 2
    if n_samples == 0:
        return []
    samples = struct.unpack(f"<{n_samples}h", raw[: n_samples * 2])
    hop = max(1, int(sample_rate / fps))

    # One-pole low-pass and band-split approximations (ultra fast in pure Python)
    lp_low = 0.0
    lp_mid = 0.0
    a_low = 0.09   # ~120 Hz emphasis at 8 kHz
    a_mid = 0.45   # ~900 Hz split

    bands: List[tuple[float, float, float]] = []
    for start in range(0, n_samples, hop):
        chunk = samples[start : start + hop]
        if not chunk:
            break
        s_low = s_mid = s_high = 0.0
        for x_i in chunk:
            x = x_i / 32768.0
            lp_low += a_low * (x - lp_low)
            lp_mid += a_mid * (x - lp_mid)
            mid = lp_mid - lp_low
            high = x - lp_mid
            s_low += lp_low * lp_low
            s_mid += mid * mid
            s_high += high * high
        inv = 1.0 / len(chunk)
        bands.append((math.sqrt(s_low * inv), math.sqrt(s_mid * inv), math.sqrt(s_high * inv)))
    return bands


def analyze_audio_synesthesia(
    audio_path: Path,
    *,
    bpm: float = 74.0,
    fps: float = 10.0,
    palette: str = "copper_oak_dub",
) -> SynesthesiaProfile:
    """Analyze an audio track into normalized chromesthetic synesthesia frames."""
    bands = _decode_mono_rms_bands(audio_path, sample_rate=8000, fps=fps)
    if not bands:
        return SynesthesiaProfile(str(audio_path), bpm, fps, 0.0, palette, [])

    max_l = max(b[0] for b in bands) or 1e-6
    max_m = max(b[1] for b in bands) or 1e-6
    max_h = max(b[2] for b in bands) or 1e-6

    frames: List[SynesthesiaFrame] = []
    for idx, (bl, bm, bh) in enumerate(bands):
        t = idx / fps
        low_n = _clamp01(bl / max_l)
        mid_n = _clamp01(bm / max_m)
        high_n = _clamp01(bh / max_h)
        energy = _clamp01(0.5 * low_n + 0.35 * mid_n + 0.15 * high_n)

        # Hue drifts smoothly across warm copper (28°) -> gold (48°) -> deep forest-teal (155°) -> violet (275°)
        beat_phase = (t * bpm / 60.0) * 2.0 * math.pi
        hue = (28.0 + 110.0 * mid_n + 65.0 * high_n + 18.0 * math.sin(beat_phase * 0.25)) % 360.0
        grain_warp = round(_clamp01(0.65 * mid_n + 0.35 * high_n), 4)
        bloom = round(_clamp01(0.75 * low_n + 0.25 * energy), 4)

        frames.append(
            SynesthesiaFrame(
                t_s=round(t, 3),
                energy=round(energy, 4),
                low_pulse=round(low_n, 4),
                mid_wave=round(mid_n, 4),
                high_shimmer=round(high_n, 4),
                hue_deg=round(hue, 2),
                grain_warp=grain_warp,
                bloom=bloom,
            )
        )

    return SynesthesiaProfile(
        source_file=str(audio_path),
        bpm=float(bpm),
        fps=float(fps),
        duration_s=len(frames) / fps,
        palette=palette,
        frames=frames,
    )


def generate_sonic_texture_wav(
    dest_wav: Path,
    *,
    duration_s: float = 12.0,
    bpm: float = 74.0,
    root_hz: float = 108.0,
    sample_rate: int = 48000,
    amplitude: float = 0.18,
    binaural_hz: float = 4.0,
) -> Path:
    """Synthesize a gentle stereo sonic synesthesia bed (48 kHz 16-bit WAV).

    Combines:
      - Integer-locked warm copper drone (root_hz L / root_hz + binaural_hz R)
      - Subtle off-beat micro-clicks on dark oak (BPM-locked one-drop feel)
      - Slow breathing harmonic halo
    """
    n_frames = max(1, int(duration_s * sample_rate))
    beat_s = 60.0 / max(20.0, float(bpm))
    dest_wav.parent.mkdir(parents=True, exist_ok=True)

    with wave.open(str(dest_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)

        buf = bytearray()
        two_pi = 2.0 * math.pi
        for i in range(n_frames):
            t = i / sample_rate
            # Slow fade-in/out envelope (0.5s edges)
            env_edge = min(1.0, t / 0.5, (duration_s - t) / 0.5)
            breath = 0.65 + 0.35 * math.sin(two_pi * (t / (beat_s * 8.0)))

            # Warm integer-locked copper wire stereo drone
            l_drone = math.sin(two_pi * root_hz * t) + 0.32 * math.sin(two_pi * root_hz * 2.0 * t)
            r_drone = math.sin(two_pi * (root_hz + binaural_hz) * t) + 0.32 * math.sin(two_pi * (root_hz * 2.0 + binaural_hz) * t)

            # Soft rhythmic micro-click on off-beat (simulates 0.5mm copper wire clicking against dark oak)
            beat_pos = (t % beat_s) / beat_s
            click_env = math.exp(-((beat_pos - 0.5) * 42.0) ** 2) if 0.42 < beat_pos < 0.58 else 0.0
            click_sig = 0.22 * click_env * math.sin(two_pi * 1680.0 * t)

            gain = amplitude * env_edge * breath
            sl = max(-0.98, min(0.98, (l_drone * 0.55 + click_sig) * gain))
            sr = max(-0.98, min(0.98, (r_drone * 0.55 + click_sig * 0.85) * gain))
            buf.extend(struct.pack("<hh", int(sl * 32767), int(sr * 32767)))
            if len(buf) >= 65536:
                wf.writeframes(buf)
                buf.clear()
        if buf:
            wf.writeframes(buf)
    return dest_wav


def blend_sonic_bed_ffmpeg(
    main_audio: Path,
    texture_wav: Path,
    output_audio: Path,
    *,
    bed_volume: float = 0.16,
    sample_rate: int = 48000,
) -> Path:
    """Mix a subtle synesthesia sonic texture bed underneath a mastered track."""
    output_audio.parent.mkdir(parents=True, exist_ok=True)
    filter_complex = (
        f"[1:a]aloop=loop=-1:size=2e+09,volume={bed_volume:.3f}[bed];"
        f"[0:a][bed]amix=inputs=2:duration=first:dropout_transition=2,alimiter=limit=0.891[out]"
    )
    codec_args = (
        ["-ar", str(sample_rate), "-sample_fmt", "s32", "-bits_per_raw_sample", "24", "-c:a", "flac"]
        if output_audio.suffix.lower() == ".flac"
        else ["-ar", str(sample_rate), "-c:a", "libmp3lame", "-b:a", "320k"]
    )
    subprocess.run(
        [
            FFMPEG, "-y", "-v", "error",
            "-i", str(main_audio),
            "-i", str(texture_wav),
            "-filter_complex", filter_complex,
            "-map", "[out]",
            *codec_args,
            str(output_audio),
        ],
        check=True,
    )
    return output_audio
