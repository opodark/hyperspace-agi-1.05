# SPDX-License-Identifier: Apache-2.0
"""Biomedical sensor decoders, HRV analytics, BLE helpers, and closed-loop BioSignalSimulator.

Supports:
- Muse 2 BLE GATT 12-bit 256 Hz EEG packet unpacking/packing
- Standard BLE Heart Rate Service (0x180D / 0x2A37) + RR-interval HRV computation
- Responsive closed-loop BioSignalSimulator with physiological neural entrainment
"""
from __future__ import annotations

import math
import random
import struct
from dataclasses import dataclass, field
from typing import Any

MUSE_SERVICE_UUID = "0000fe8d-0000-1000-8000-00805f9b34fb"
MUSE_GATT_CTRL = "273e0001-4c4d-454d-96be-f03bac821358"
MUSE_GATT_EEG = {
    "TP9": "273e0003-4c4d-454d-96be-f03bac821358",
    "AF7": "273e0004-4c4d-454d-96be-f03bac821358",
    "AF8": "273e0005-4c4d-454d-96be-f03bac821358",
    "TP10": "273e0006-4c4d-454d-96be-f03bac821358",
    "AUX": "273e0007-4c4d-454d-96be-f03bac821358",
}
MUSE_CHANNELS = ("TP9", "AF7", "AF8", "TP10")
MUSE_UV_SCALE = 0.48828125  # 1000 / 2048 uV per 12-bit step

BLE_HEART_RATE_SERVICE_UUID = "0000180d-0000-1000-8000-00805f9b34fb"
BLE_HEART_RATE_MEASUREMENT_UUID = "00002a37-0000-1000-8000-00805f9b34fb"

SIMULATOR_STATES = (
    "tic_motor_urge",
    "stressed_high_beta",
    "calm_alpha",
    "focused_beta",
    "deep_theta",
    "drowsy_delta",
)


def unpack_muse2_eeg_packet(payload: bytes) -> tuple[int, list[float]]:
    """Decode a 20-byte Muse 2 BLE GATT EEG packet into (packet_index, 12 samples in uV)."""
    if len(payload) != 20:
        raise ValueError(f"Expected 20-byte Muse 2 packet, got {len(payload)} bytes")
    (packet_index,) = struct.unpack_from(">H", payload, 0)
    samples: list[float] = []
    for offset in range(2, 20, 3):
        b0, b1, b2 = payload[offset], payload[offset + 1], payload[offset + 2]
        raw0 = (b0 << 4) | (b1 >> 4)
        raw1 = ((b1 & 0x0F) << 8) | b2
        samples.append(MUSE_UV_SCALE * (raw0 - 2048))
        samples.append(MUSE_UV_SCALE * (raw1 - 2048))
    return packet_index, samples


def pack_muse2_eeg_packet(index: int, samples_uv: list[float]) -> bytes:
    """Encode packet index + 12 EEG uV samples into a 20-byte Muse 2 BLE GATT frame."""
    if len(samples_uv) != 12:
        raise ValueError(f"Expected 12 EEG samples, got {len(samples_uv)}")
    out = bytearray(struct.pack(">H", int(index) & 0xFFFF))
    raw_vals = [
        max(0, min(4095, int(round((float(uv) / MUSE_UV_SCALE) + 2048))))
        for uv in samples_uv
    ]
    for i in range(0, 12, 2):
        r0, r1 = raw_vals[i], raw_vals[i + 1]
        b0 = (r0 >> 4) & 0xFF
        b1 = ((r0 & 0x0F) << 4) | ((r1 >> 8) & 0x0F)
        b2 = r1 & 0xFF
        out.extend((b0, b1, b2))
    return bytes(out)


def parse_ble_heart_rate_packet(payload: bytes) -> dict[str, Any]:
    """Parse a standard BLE GATT 0x2A37 Heart Rate Measurement notification."""
    if len(payload) < 2:
        raise ValueError("BLE Heart Rate packet too short")
    flags = payload[0]
    hr_is_uint16 = bool(flags & 0x01)
    contact_bits = (flags >> 1) & 0x03
    energy_present = bool(flags & 0x08)
    rr_present = bool(flags & 0x10)

    offset = 1
    if hr_is_uint16:
        if offset + 2 > len(payload):
            raise ValueError("Truncated uint16 heart rate value")
        (hr_bpm,) = struct.unpack_from("<H", payload, offset)
        offset += 2
    else:
        hr_bpm = int(payload[offset])
        offset += 1

    energy_kj: int | None = None
    if energy_present:
        if offset + 2 > len(payload):
            raise ValueError("Truncated energy expended field")
        (energy_kj,) = struct.unpack_from("<H", payload, offset)
        offset += 2

    rr_intervals_ms: list[float] = []
    if rr_present:
        while offset + 2 <= len(payload):
            (rr_raw,) = struct.unpack_from("<H", payload, offset)
            offset += 2
            rr_intervals_ms.append(round(rr_raw * (1000.0 / 1024.0), 3))

    contact_status = {
        0: "unsupported",
        1: "unsupported",
        2: "no_contact",
        3: "contact_detected",
    }[contact_bits]

    return {
        "hr_bpm": float(hr_bpm),
        "sensor_contact": contact_status,
        "energy_expended_kj": energy_kj,
        "rr_intervals_ms": rr_intervals_ms,
    }


def compute_hrv_metrics(rr_intervals_ms: list[float], fallback_hr_bpm: float | None = None) -> dict[str, float]:
    """Compute time-domain HRV indices and autonomic balance scores from RR intervals."""
    clean = [float(rr) for rr in rr_intervals_ms if 300.0 <= float(rr) <= 2000.0]
    if not clean:
        hr = float(fallback_hr_bpm) if fallback_hr_bpm and fallback_hr_bpm > 0 else 70.0
        return {
            "hr_bpm": round(hr, 2),
            "mean_rr_ms": round(60000.0 / hr, 2),
            "rmssd_ms": 0.0,
            "sdnn_ms": 0.0,
            "pnn50_pct": 0.0,
            "vagal_tone_index": 0.5,
            "sympathetic_stress_index": 0.5,
            "sample_count": 0,
        }

    n = len(clean)
    mean_rr = sum(clean) / n
    computed_hr = 60000.0 / mean_rr if mean_rr > 0 else 70.0

    # If authoritative fallback HR is provided from a live sensor, prioritize it for the primary HR metric
    # while using clean RR intervals for HRV variance (RMSSD / SDNN)
    if fallback_hr_bpm is not None and float(fallback_hr_bpm) > 0.0:
        hr_bpm = float(fallback_hr_bpm)
    else:
        hr_bpm = computed_hr

    if n >= 2:
        diffs = [clean[i + 1] - clean[i] for i in range(n - 1)]
        rmssd = math.sqrt(sum(d * d for d in diffs) / len(diffs))
        sdnn = math.sqrt(sum((rr - mean_rr) ** 2 for rr in clean) / n)
        nn50 = sum(1 for d in diffs if abs(d) > 50.0)
        pnn50 = (nn50 / len(diffs)) * 100.0
    else:
        rmssd = 0.0
        sdnn = 0.0
        pnn50 = 0.0

    # Log-scaled RMSSD normalization: ~15 ms -> low vagal, ~75 ms -> high vagal
    vagal_tone = max(0.0, min(1.0, (rmssd - 10.0) / 65.0))
    hr_pressure = max(0.0, min(1.0, (hr_bpm - 58.0) / 48.0))
    sympathetic_stress = max(0.0, min(1.0, 0.65 * (1.0 - vagal_tone) + 0.35 * hr_pressure))

    return {
        "hr_bpm": round(hr_bpm, 2),
        "mean_rr_ms": round(mean_rr, 2),
        "rmssd_ms": round(rmssd, 2),
        "sdnn_ms": round(sdnn, 2),
        "pnn50_pct": round(pnn50, 2),
        "vagal_tone_index": round(vagal_tone, 4),
        "sympathetic_stress_index": round(sympathetic_stress, 4),
        "sample_count": n,
    }


@dataclass
class BioSignalSimulator:
    """Closed-loop responsive EEG (256 Hz, 4ch) and PPG/HRV physiological simulator."""

    fs: float = 256.0
    state: str = "tic_motor_urge"
    seed: int = 42
    t_sec: float = 0.0
    entrainment_level: float = 0.0
    stim_freq_hz: float = 10.0
    stim_current_ma: float = 0.0
    stim_enabled: bool = False
    _rng: random.Random = field(init=False, repr=False)
    _beat_accum_s: float = field(default=0.0, init=False, repr=False)
    _beat_idx: int = field(default=0, init=False, repr=False)
    _channel_offsets: dict[str, float] = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self._rng = random.Random(self.seed)
        self._channel_offsets = {
            "TP9": 0.0,
            "AF7": 0.45,
            "AF8": 0.85,
            "TP10": 1.35,
        }

    def set_state(self, state: str) -> None:
        if state not in SIMULATOR_STATES:
            raise ValueError(f"Unknown simulator state '{state}'. Expected one of {SIMULATOR_STATES}")
        self.state = state

    def apply_stimulation_feedback(
        self,
        freq_hz: float,
        current_ma: float,
        enabled: bool,
        dt: float,
    ) -> None:
        """Update neural entrainment dynamics based on active electrical/sensory stimulation."""
        self.stim_freq_hz = float(freq_hz)
        self.stim_current_ma = max(0.0, float(current_ma))
        self.stim_enabled = bool(enabled)

        if self.stim_enabled and self.stim_current_ma > 0.2:
            # Neupulse-style rhythmic MNS around 8-14 Hz produces strongest Mu/Alpha lock-in
            freq_affinity = 1.0 if 7.5 <= self.stim_freq_hz <= 14.5 else 0.7
            target = min(1.0, (self.stim_current_ma / 7.5) * freq_affinity)
            rate = dt / 1.4  # ~1.4s entrainment time constant
            self.entrainment_level += (target - self.entrainment_level) * min(1.0, rate)
        else:
            rate = dt / 3.0  # slower natural washout
            self.entrainment_level += (0.0 - self.entrainment_level) * min(1.0, rate)
        self.entrainment_level = max(0.0, min(1.0, self.entrainment_level))

    def _state_profile(self) -> dict[str, float]:
        profiles = {
            "tic_motor_urge": {
                "delta": 10.0,
                "theta": 8.0,
                "alpha_mu": 7.0,
                "smr": 5.0,
                "beta": 16.0,
                "high_beta": 24.0,
                "gamma": 8.0,
                "base_hr": 84.0,
                "base_rmssd": 22.0,
                "iaf": 10.0,
            },
            "stressed_high_beta": {
                "delta": 9.0,
                "theta": 9.0,
                "alpha_mu": 6.5,
                "smr": 5.5,
                "beta": 18.0,
                "high_beta": 27.0,
                "gamma": 9.5,
                "base_hr": 92.0,
                "base_rmssd": 17.0,
                "iaf": 10.2,
            },
            "calm_alpha": {
                "delta": 8.0,
                "theta": 10.0,
                "alpha_mu": 26.0,
                "smr": 11.0,
                "beta": 7.5,
                "high_beta": 4.0,
                "gamma": 3.5,
                "base_hr": 62.0,
                "base_rmssd": 58.0,
                "iaf": 10.0,
            },
            "focused_beta": {
                "delta": 6.0,
                "theta": 7.0,
                "alpha_mu": 11.0,
                "smr": 16.0,
                "beta": 19.0,
                "high_beta": 8.0,
                "gamma": 10.0,
                "base_hr": 71.0,
                "base_rmssd": 42.0,
                "iaf": 10.6,
            },
            "deep_theta": {
                "delta": 14.0,
                "theta": 25.0,
                "alpha_mu": 16.0,
                "smr": 7.0,
                "beta": 5.5,
                "high_beta": 3.0,
                "gamma": 2.5,
                "base_hr": 58.0,
                "base_rmssd": 68.0,
                "iaf": 9.2,
            },
            "drowsy_delta": {
                "delta": 28.0,
                "theta": 18.0,
                "alpha_mu": 9.0,
                "smr": 4.5,
                "beta": 4.5,
                "high_beta": 2.5,
                "gamma": 2.0,
                "base_hr": 56.0,
                "base_rmssd": 64.0,
                "iaf": 8.8,
            },
        }
        return profiles[self.state]

    def step(self, n_samples: int = 16) -> dict[str, Any]:
        """Advance the simulation by `n_samples` at `self.fs` Hz."""
        prof = self._state_profile()
        ent = self.entrainment_level
        dt_block = n_samples / self.fs

        # Apply physiological entrainment modulation:
        # rhythmic 10 Hz MNS boosts sensorimotor Mu/Alpha & SMR and suppresses premonitory High-Beta urges
        alpha_amp = prof["alpha_mu"] * (1.0 + 1.85 * ent) + (18.0 * ent)
        smr_amp = prof["smr"] * (1.0 + 0.65 * ent)
        high_beta_amp = prof["high_beta"] * max(0.18, 1.0 - 0.72 * ent)
        beta_amp = prof["beta"] * max(0.45, 1.0 - 0.35 * ent)
        theta_amp = prof["theta"]
        delta_amp = prof["delta"]
        gamma_amp = prof["gamma"]

        # When actively entraining near 8-15 Hz, alpha/mu frequency pulls toward stimulation frequency
        if self.stim_enabled and ent > 0.05 and 7.5 <= self.stim_freq_hz <= 14.5:
            iaf = prof["iaf"] * (1.0 - 0.7 * ent) + self.stim_freq_hz * (0.7 * ent)
        else:
            iaf = prof["iaf"]

        eeg: dict[str, list[float]] = {ch: [] for ch in MUSE_CHANNELS}
        for i in range(n_samples):
            t = self.t_sec + (i / self.fs)
            for ch_idx, ch in enumerate(MUSE_CHANNELS):
                ph = self._channel_offsets[ch]
                # Slight natural frontal/temporal asymmetry
                frontal_gain = 1.08 if ch in ("AF7", "AF8") else 0.96
                right_alpha_gain = 1.06 if ch == "AF8" else 1.0
                urge_burst = 1.0 + (0.35 * max(0.0, math.sin(2.0 * math.pi * 0.7 * t)) if self.state == "tic_motor_urge" else 0.0)
                val = (
                    delta_amp * math.sin(2.0 * math.pi * 2.2 * t + ph)
                    + theta_amp * math.sin(2.0 * math.pi * 6.0 * t + 0.5 * ph)
                    + alpha_amp * right_alpha_gain * math.sin(2.0 * math.pi * iaf * t + 0.2 * ch_idx)
                    + smr_amp * math.sin(2.0 * math.pi * 13.5 * t + 0.3 * ph)
                    + beta_amp * frontal_gain * math.sin(2.0 * math.pi * 18.0 * t + 0.7 * ph)
                    + high_beta_amp * urge_burst * math.sin(2.0 * math.pi * 25.0 * t + 1.1 * ph)
                    + gamma_amp * math.sin(2.0 * math.pi * 38.0 * t + 1.4 * ph)
                    + self._rng.gauss(0.0, 2.2)
                )
                eeg[ch].append(round(val, 3))

        self.t_sec += dt_block

        # Generate RR intervals from heart rate + respiratory sinus arrhythmia
        target_hr = prof["base_hr"] - (14.0 * ent)
        target_rmssd = prof["base_rmssd"] + (24.0 * ent)
        mean_rr_s = 60.0 / max(45.0, min(140.0, target_hr))
        self._beat_accum_s += dt_block
        rr_intervals_ms: list[float] = []
        while self._beat_accum_s >= mean_rr_s:
            self._beat_accum_s -= mean_rr_s
            self._beat_idx += 1
            rsa = (target_rmssd * 0.7) * math.sin(2.0 * math.pi * 0.22 * self.t_sec)
            jitter = self._rng.gauss(0.0, max(2.0, target_rmssd * 0.25))
            rr_ms = max(350.0, min(1500.0, (mean_rr_s * 1000.0) + rsa + jitter))
            rr_intervals_ms.append(round(rr_ms, 2))

        return {
            "eeg": eeg,
            "rr_intervals_ms": rr_intervals_ms,
            "hr_bpm": round(target_hr, 2),
            "horseshoe": [1.0, 1.0, 1.0, 1.0],
        }


class Muse2BleScanner:
    """Optional `bleak`-backed BLE scanner/status probe for Muse 2 & BLE HR wearables."""

    def __init__(self) -> None:
        self.bleak_available = self._check_bleak()
        self.last_scan: list[dict[str, str]] = []
        self.last_error: str | None = None

    @staticmethod
    def _check_bleak() -> bool:
        try:
            __import__("bleak")
            return True
        except ImportError:
            return False

    def status(self) -> dict[str, Any]:
        return {
            "bleak_available": self.bleak_available,
            "muse_service_uuid": MUSE_SERVICE_UUID,
            "hr_service_uuid": BLE_HEART_RATE_SERVICE_UUID,
            "discovered": self.last_scan,
            "last_error": self.last_error,
        }

    async def scan_async(self, timeout_s: float = 3.0) -> list[dict[str, str]]:
        if not self.bleak_available:
            self.last_error = "bleak not installed in current Python runtime; use Muse OSC (:5000) or install bleak."
            return []
        try:
            bleak = __import__("bleak")
            devices = await bleak.BleakScanner.discover(timeout=timeout_s)
            found: list[dict[str, str]] = []
            for dev in devices:
                name = getattr(dev, "name", None) or ""
                addr = getattr(dev, "address", "")
                if any(tok in name.lower() for tok in ("muse", "polar", "garmin", "watch", "hrm", "neupulse")):
                    found.append({"name": name, "address": str(addr)})
            self.last_scan = found
            self.last_error = None
            return found
        except Exception as exc:  # pragma: no cover - hardware dependent
            self.last_error = str(exc)
            return []
