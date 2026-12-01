# SPDX-License-Identifier: Apache-2.0
"""Modular Neuro-Stimulation Pulse Compiler, Safety Supervisor, and NP01 Hardware Codec.

Implements Neupulse-style biphasic charge-balanced Median Nerve Stimulation (MNS)
and modular neuro-entrainment pulse trains with non-negotiable electrical safety gates
and deterministic 18-byte NP01 binary frames for ESP32 / nRF52 BLE / Serial devices.
"""
from __future__ import annotations

import struct
import time
from dataclasses import asdict, dataclass
from typing import Any, Mapping

NP01_MAGIC = b"NP01"
NP01_VERSION = 1
NP01_STRUCT = struct.Struct(">4sBBHHHHHH")  # 18 bytes total


@dataclass(frozen=True)
class PulseTrainSpec:
    """Declarative specification of a modular neuro-stimulation pulse train."""

    preset_id: str
    name: str
    description: str
    frequency_hz: float
    pulse_width_us: int
    interphase_gap_us: int
    default_current_ma: float
    burst_on_s: float
    burst_off_s: float
    waveform: str = "biphasic_symmetric"
    envelope: str = "rectangular"
    biphasic_charge_balanced: bool = True

    @property
    def duty_cycle(self) -> float:
        total = self.burst_on_s + self.burst_off_s
        if total <= 0:
            return 1.0
        return round(max(0.0, min(1.0, self.burst_on_s / total)), 4)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["duty_cycle"] = self.duty_cycle
        return data


STIM_PRESETS: dict[str, PulseTrainSpec] = {
    "neupulse_mns_10hz": PulseTrainSpec(
        preset_id="neupulse_mns_10hz",
        name="Neupulse MNS 10 Hz",
        description="Rhythmic Median Nerve Stimulation at 10 Hz (200 us biphasic) to entrain sensorimotor Mu rhythms and reduce motor urges.",
        frequency_hz=10.0,
        pulse_width_us=200,
        interphase_gap_us=100,
        default_current_ma=6.5,
        burst_on_s=5.0,
        burst_off_s=2.0,
        waveform="biphasic_symmetric",
        envelope="rectangular",
    ),
    "smr_stabilizer_12hz": PulseTrainSpec(
        preset_id="smr_stabilizer_12hz",
        name="SMR Stabilizer 12.5 Hz",
        description="Sensorimotor Rhythm (12.5 Hz) pulsed burst to reinforce motor inhibition and calm steady attention.",
        frequency_hz=12.5,
        pulse_width_us=180,
        interphase_gap_us=100,
        default_current_ma=5.5,
        burst_on_s=4.0,
        burst_off_s=1.5,
        waveform="biphasic_symmetric",
        envelope="rectangular",
    ),
    "vagal_calm_alpha_8hz": PulseTrainSpec(
        preset_id="vagal_calm_alpha_8hz",
        name="Vagal Calm Alpha 8.5 Hz",
        description="Gentle 8.5 Hz sinusoidal-envelope pulse train oriented toward parasympathetic relaxation and alpha dominance.",
        frequency_hz=8.5,
        pulse_width_us=220,
        interphase_gap_us=120,
        default_current_ma=4.5,
        burst_on_s=10.0,
        burst_off_s=0.0,
        waveform="biphasic_symmetric",
        envelope="sinusoidal",
    ),
    "gamma_focus_40hz": PulseTrainSpec(
        preset_id="gamma_focus_40hz",
        name="Gamma Focus 40 Hz",
        description="Short 40 Hz cognitive gamma micro-bursts for sustained executive engagement.",
        frequency_hz=40.0,
        pulse_width_us=120,
        interphase_gap_us=80,
        default_current_ma=4.0,
        burst_on_s=3.0,
        burst_off_s=2.0,
        waveform="biphasic_symmetric",
        envelope="rectangular",
    ),
    "adaptive_iaf_lock": PulseTrainSpec(
        preset_id="adaptive_iaf_lock",
        name="Adaptive IAF Lock",
        description="Closed-loop phase/frequency lock tracking the user's live Individual Alpha Frequency (8.0-12.5 Hz).",
        frequency_hz=10.0,
        pulse_width_us=200,
        interphase_gap_us=100,
        default_current_ma=6.0,
        burst_on_s=5.0,
        burst_off_s=1.5,
        waveform="biphasic_symmetric",
        envelope="rectangular",
    ),
}


class SafetySupervisor:
    """Enforces electrical neuro-stimulation safety invariants, soft-start ramps, and E-Stop."""

    MAX_SAFE_CURRENT_MA = 12.0
    ABSOLUTE_HARDWARE_LIMIT_MA = 15.0
    MIN_PULSE_WIDTH_US = 50
    MAX_PULSE_WIDTH_US = 400
    MIN_FREQ_HZ = 0.5
    MAX_FREQ_HZ = 100.0
    MAX_CHARGE_PER_PHASE_UC = 4.8
    MIN_RAMP_UP_S = 1.5
    WATCHDOG_TIMEOUT_S = 10.0

    def __init__(self, max_current_ma: float = MAX_SAFE_CURRENT_MA) -> None:
        self.max_current_ma = min(self.ABSOLUTE_HARDWARE_LIMIT_MA, max(0.0, float(max_current_ma)))
        self.estop_active: bool = False
        self.estop_reason: str | None = None
        self.current_ma: float = 0.0
        self.last_watchdog_ts: float = time.monotonic()
        self.burst_elapsed_s: float = 0.0
        self.clamps_applied: list[str] = []

    def feed_watchdog(self, now: float | None = None) -> None:
        self.last_watchdog_ts = time.monotonic() if now is None else float(now)

    def trigger_estop(self, reason: str = "operator_estop") -> None:
        self.estop_active = True
        self.estop_reason = reason
        self.current_ma = 0.0
        self.clamps_applied = ["estop_engaged"]

    def clear_estop(self) -> None:
        self.estop_active = False
        self.estop_reason = None
        self.current_ma = 0.0
        self.burst_elapsed_s = 0.0
        self.feed_watchdog()

    def sanitize_and_step(
        self,
        *,
        enabled: bool,
        target_current_ma: float,
        frequency_hz: float,
        pulse_width_us: int,
        interphase_gap_us: int = 100,
        burst_on_s: float = 5.0,
        burst_off_s: float = 2.0,
        ramp_up_s: float = MIN_RAMP_UP_S,
        biphasic_charge_balanced: bool = True,
        dt: float = 0.05,
        now: float | None = None,
    ) -> dict[str, Any]:
        """Validate/clamp pulse parameters and advance the soft-start ramp envelope."""
        now_ts = time.monotonic() if now is None else float(now)
        dt_clamped = max(0.0, min(1.0, float(dt)))
        clamps: list[str] = []

        # Mandatory biphasic charge balance invariant
        if not biphasic_charge_balanced:
            clamps.append("forced_biphasic_charge_balanced")
        charge_balanced = True

        # Frequency clamping
        req_freq = float(frequency_hz)
        safe_freq = max(self.MIN_FREQ_HZ, min(self.MAX_FREQ_HZ, req_freq))
        if abs(safe_freq - req_freq) > 1e-6:
            clamps.append(f"freq_clamped:{safe_freq:.2f}Hz")

        # Pulse width clamping
        req_pw = int(round(pulse_width_us))
        safe_pw = max(self.MIN_PULSE_WIDTH_US, min(self.MAX_PULSE_WIDTH_US, req_pw))
        if safe_pw != req_pw:
            clamps.append(f"pulse_width_clamped:{safe_pw}us")

        # Interphase gap clamping (40..500 us)
        safe_gap = max(40, min(500, int(round(interphase_gap_us))))

        # Current ceiling + charge-per-phase invariant (Q = I_mA * t_us / 1000 <= 4.8 uC)
        req_ma = max(0.0, float(target_current_ma))
        charge_limit_ma = (self.MAX_CHARGE_PER_PHASE_UC * 1000.0) / float(safe_pw)
        effective_ceiling = min(self.max_current_ma, self.ABSOLUTE_HARDWARE_LIMIT_MA, charge_limit_ma)
        safe_target_ma = min(req_ma, effective_ceiling)
        if safe_target_ma + 1e-6 < req_ma:
            clamps.append(f"current_clamped:{safe_target_ma:.2f}mA")

        # Ramp-up rate limiting (minimum soft-start ramp duration)
        safe_ramp_s = max(self.MIN_RAMP_UP_S, float(ramp_up_s))
        watchdog_ok = (now_ts - self.last_watchdog_ts) <= self.WATCHDOG_TIMEOUT_S

        # Burst gating calculation
        b_on = max(0.2, float(burst_on_s))
        b_off = max(0.0, float(burst_off_s))
        cycle_s = b_on + b_off
        if enabled and not self.estop_active and watchdog_ok:
            self.burst_elapsed_s = (self.burst_elapsed_s + dt_clamped) % cycle_s if cycle_s > 0 else 0.0
            burst_gate_open = True if b_off <= 0 else (self.burst_elapsed_s <= b_on)
        else:
            self.burst_elapsed_s = 0.0
            burst_gate_open = False

        if self.estop_active:
            self.current_ma = 0.0
            clamps.append("estop_active")
            effective_enabled = False
        elif not watchdog_ok:
            self.current_ma = 0.0
            clamps.append("watchdog_timeout")
            effective_enabled = False
        elif not enabled:
            # Smoothly discharge ramp down
            down_step = (self.max_current_ma / 0.5) * dt_clamped
            self.current_ma = max(0.0, self.current_ma - down_step)
            effective_enabled = False
        else:
            effective_enabled = True
            goal_ma = safe_target_ma if burst_gate_open else 0.0
            max_up_step = (max(effective_ceiling, 1.0) / safe_ramp_s) * dt_clamped
            max_down_step = (max(effective_ceiling, 1.0) / 0.4) * dt_clamped
            if goal_ma > self.current_ma:
                self.current_ma = min(goal_ma, self.current_ma + max_up_step)
            else:
                self.current_ma = max(goal_ma, self.current_ma - max_down_step)

        charge_per_phase_uc = (self.current_ma * safe_pw) / 1000.0
        duty_cycle = b_on / cycle_s if cycle_s > 0 else 1.0
        self.clamps_applied = clamps

        return {
            "enabled": effective_enabled,
            "estop_active": self.estop_active,
            "estop_reason": self.estop_reason,
            "watchdog_ok": watchdog_ok,
            "biphasic_charge_balanced": charge_balanced,
            "net_charge_uc": 0.0,
            "frequency_hz": round(safe_freq, 2),
            "pulse_width_us": safe_pw,
            "interphase_gap_us": safe_gap,
            "target_current_ma": round(safe_target_ma, 3),
            "current_ma": round(self.current_ma, 3),
            "max_safe_current_ma": round(effective_ceiling, 3),
            "charge_per_phase_uc": round(charge_per_phase_uc, 4),
            "duty_cycle": round(duty_cycle, 4),
            "burst_on_s": round(b_on, 2),
            "burst_off_s": round(b_off, 2),
            "burst_gate_open": burst_gate_open,
            "ramp_up_s": round(safe_ramp_s, 2),
            "clamps_applied": clamps,
        }


def crc16_ccitt(data: bytes, init: int = 0xFFFF) -> int:
    """Compute CRC-16/CCITT-FALSE checksum over `data`."""
    crc = init
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            if crc & 0x8000:
                crc = ((crc << 1) ^ 0x1021) & 0xFFFF
            else:
                crc = (crc << 1) & 0xFFFF
    return crc


def encode_np01_frame(spec: Mapping[str, Any], seq: int = 0) -> bytes:
    """Encode a safe stimulation frame into an 18-byte deterministic NP01 hardware packet."""
    enabled = bool(spec.get("enabled", False))
    balanced = bool(spec.get("biphasic_charge_balanced", True))
    estop = bool(spec.get("estop_active", False))
    gate_open = bool(spec.get("burst_gate_open", False))

    flags = (
        (0x01 if enabled else 0)
        | (0x02 if balanced else 0)
        | (0x04 if estop else 0)
        | (0x08 if gate_open else 0)
    )
    freq_centihz = max(0, min(65535, int(round(float(spec.get("frequency_hz", 10.0)) * 100.0))))
    width_us = max(0, min(65535, int(round(float(spec.get("pulse_width_us", 200))))))
    current_ua = max(0, min(65535, int(round(float(spec.get("current_ma", 0.0)) * 1000.0))))
    duty_permille = max(0, min(1000, int(round(float(spec.get("duty_cycle", 1.0)) * 1000.0))))

    body = struct.pack(
        ">4sBBHHHHH",
        NP01_MAGIC,
        NP01_VERSION,
        flags,
        int(seq) & 0xFFFF,
        freq_centihz,
        width_us,
        current_ua,
        duty_permille,
    )
    crc = crc16_ccitt(body)
    return body + struct.pack(">H", crc)


def decode_np01_frame(frame: bytes) -> dict[str, Any]:
    """Decode and CRC-verify an 18-byte NP01 hardware stimulation frame."""
    if len(frame) != NP01_STRUCT.size:
        raise ValueError(f"Expected {NP01_STRUCT.size}-byte NP01 frame, got {len(frame)} bytes")
    magic, version, flags, seq, freq_centihz, width_us, current_ua, duty_permille, crc = NP01_STRUCT.unpack(frame)
    if magic != NP01_MAGIC:
        raise ValueError(f"Invalid NP01 magic: {magic!r}")
    expected_crc = crc16_ccitt(frame[:-2])
    if crc != expected_crc:
        raise ValueError(f"NP01 CRC mismatch: got 0x{crc:04x}, expected 0x{expected_crc:04x}")

    return {
        "version": version,
        "enabled": bool(flags & 0x01),
        "biphasic_charge_balanced": bool(flags & 0x02),
        "estop_active": bool(flags & 0x04),
        "burst_gate_open": bool(flags & 0x08),
        "seq": seq,
        "frequency_hz": round(freq_centihz / 100.0, 2),
        "pulse_width_us": width_us,
        "current_ma": round(current_ua / 1000.0, 3),
        "duty_cycle": round(duty_permille / 1000.0, 3),
        "crc16": f"0x{crc:04x}",
    }
