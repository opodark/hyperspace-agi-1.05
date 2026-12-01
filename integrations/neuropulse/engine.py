# SPDX-License-Identifier: Apache-2.0
"""Closed-loop NeuroPulse Bio-Sensing & Modular Neuro-Stimulation Coordinator.

Connects:
- Sensing: BioSignalSimulator, Muse 2 OSC UDP (:5000), Muse 2 BLE Scanner, Smartwatch Webhook / BLE 0x2A37
- Processing: DSP Band Powers, Mu/Alpha Entrainment, Motor Urge Index, HRV Autonomic Balance
- Actuation: Closed-Loop Policy -> SafetySupervisor -> NP01 Binary Frame & TouchDesigner OSC (:9000)
"""
from __future__ import annotations

import collections
import math
import threading
import time
from typing import Any, Mapping

from integrations.neuropulse.dsp import EEG_BANDS, LayaNeuroArbiter, compute_eeg_features
from integrations.neuropulse.osc import OscUdpClient, OscUdpServer
from integrations.neuropulse.sensors import (
    MUSE_CHANNELS,
    BioSignalSimulator,
    Muse2BleScanner,
    compute_hrv_metrics,
    parse_ble_heart_rate_packet,
)
from integrations.neuropulse.stimulator import (
    STIM_PRESETS,
    SafetySupervisor,
    decode_np01_frame,
    encode_np01_frame,
)

CONTROL_MODES = ("closed_loop_auto", "open_loop_preset", "manual")
INPUT_SOURCES = ("simulator", "muse_osc", "muse_ble", "webhook")


class NeuroPulseEngine:
    """Thread-safe closed-loop biomedical sensing and modular neuro-stimulation engine."""

    def __init__(
        self,
        *,
        fs: float = 256.0,
        osc_listen_port: int = 5000,
        td_osc_host: str = "127.0.0.1",
        td_osc_port: int = 9000,
        td_osc_enabled: bool = True,
        start_osc_server: bool = False,
        max_safe_current_ma: float = SafetySupervisor.MAX_SAFE_CURRENT_MA,
    ) -> None:
        self._lock = threading.RLock()
        self.fs = float(fs)
        self.input_source = "simulator"
        self.control_mode = "closed_loop_auto"
        self.active_preset = "neupulse_mns_10hz"
        self.stim_armed = True

        self.simulator = BioSignalSimulator(fs=self.fs)
        self.safety = SafetySupervisor(max_current_ma=max_safe_current_ma)
        self.ble_scanner = Muse2BleScanner()
        self.laya_arbiter = LayaNeuroArbiter()

        # Rolling 1.0 s EEG buffers (256 samples) per channel
        self._eeg_buffers: dict[str, collections.deque[float]] = {
            ch: collections.deque([0.0] * 256, maxlen=256) for ch in MUSE_CHANNELS
        }
        self._watch_wave_buffers: dict[str, collections.deque[float]] = {
            ch: collections.deque([0.0] * 256, maxlen=256) for ch in MUSE_CHANNELS
        }
        self._elapsed_sec: float = 0.0
        self._watch_phase: float = 0.0
        self._rr_buffer: collections.deque[float] = collections.deque(maxlen=32)
        self._horseshoe: list[float] = [1.0, 1.0, 1.0, 1.0]
        self._imu: dict[str, list[float]] = {"acc": [0.0, 0.0, 1.0], "gyro": [0.0, 0.0, 0.0]}
        self._external_biometrics: dict[str, Any] = {
            "hr_bpm": 72.0,
            "eda_us": 2.4,
            "skin_temp_c": 33.4,
            "blink_count": 0,
            "jaw_clench_count": 0,
            "last_osc_rx_ts": None,
            "last_webhook_ts": None,
        }

        preset = STIM_PRESETS[self.active_preset]
        self._stim_request: dict[str, Any] = {
            "frequency_hz": preset.frequency_hz,
            "pulse_width_us": preset.pulse_width_us,
            "interphase_gap_us": preset.interphase_gap_us,
            "target_current_ma": preset.default_current_ma,
            "burst_on_s": preset.burst_on_s,
            "burst_off_s": preset.burst_off_s,
            "biphasic_charge_balanced": True,
        }

        self._td_client = OscUdpClient(host=td_osc_host, port=td_osc_port, enabled=td_osc_enabled)
        self._osc_server = OscUdpServer(port=osc_listen_port, on_message=self._on_osc_message)
        if start_osc_server:
            self._osc_server.start()

        self._seq = 0
        self._tick_count = 0
        self._last_features: dict[str, Any] = {}
        self._last_hrv: dict[str, Any] = compute_hrv_metrics([], fallback_hr_bpm=72.0)
        self._last_stim_state: dict[str, Any] = {}
        self._last_np01_frame: bytes = b""
        self._policy_reason = "Initializing closed-loop baseline"
        self._history: collections.deque[dict[str, Any]] = collections.deque(maxlen=90)

        self._bg_thread: threading.Thread | None = None
        self._bg_stop = threading.Event()

        # Warm up 1.0 s of simulator data so initial DSP features are immediately valid
        for _ in range(16):
            self.step(dt=1.0 / 16.0, emit_osc=False)

    def start(self, start_osc: bool = True) -> None:
        with self._lock:
            if start_osc and not self._osc_server.running:
                self._osc_server.start()
            if self._bg_thread is not None and self._bg_thread.is_alive():
                return
            self._bg_stop.clear()
            self._bg_thread = threading.Thread(target=self._run_loop, name="neuropulse-engine", daemon=True)
            self._bg_thread.start()

    def stop(self) -> None:
        self._bg_stop.set()
        if self._bg_thread is not None:
            self._bg_thread.join(timeout=1.5)
            self._bg_thread = None
        self._osc_server.stop()
        self._td_client.close()

    def _run_loop(self) -> None:
        tick_dt = 0.05  # 20 Hz closed-loop tick
        while not self._bg_stop.is_set():
            t0 = time.monotonic()
            self.step(dt=tick_dt, emit_osc=True)
            elapsed = time.monotonic() - t0
            sleep_for = max(0.005, tick_dt - elapsed)
            self._bg_stop.wait(sleep_for)

    def _on_osc_message(self, address: str, args: list[Any]) -> None:
        with self._lock:
            self._external_biometrics["last_osc_rx_ts"] = time.time()
            if address == "/muse/eeg" and len(args) >= 4:
                for ch, val in zip(MUSE_CHANNELS, args[:4]):
                    try:
                        self._eeg_buffers[ch].append(float(val))
                    except (TypeError, ValueError):
                        pass
            elif address == "/muse/elements/horseshoe" and len(args) >= 4:
                self._horseshoe = [float(x) for x in args[:4]]
            elif address == "/muse/elements/blink" and args and bool(args[0]):
                self._external_biometrics["blink_count"] += 1
            elif address == "/muse/elements/jaw_clench" and args and bool(args[0]):
                self._external_biometrics["jaw_clench_count"] += 1
            elif address == "/muse/acc" and len(args) >= 3:
                self._imu["acc"] = [round(float(x), 4) for x in args[:3]]
            elif address == "/muse/gyro" and len(args) >= 3:
                self._imu["gyro"] = [round(float(x), 4) for x in args[:3]]
            elif address == "/muse/ppg" and args:
                # Optional direct HR BPM feed from custom TouchDesigner/bridge OSC
                try:
                    val = float(args[0])
                    if 35.0 <= val <= 210.0:
                        self._external_biometrics["hr_bpm"] = val
                except (TypeError, ValueError):
                    pass

    def ingest_biometrics(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        """Ingest smartwatch / BLE / wearable / external EEG JSON payload."""
        with self._lock:
            transitioned_from_sim = "eeg_samples" not in payload and self.input_source == "simulator"
            if transitioned_from_sim:
                self.input_source = "webhook"
                self._eeg_buffers = {
                    ch: collections.deque([0.0] * 256, maxlen=256) for ch in MUSE_CHANNELS
                }
                self._horseshoe = [4.0, 4.0, 4.0, 4.0]
                self._rr_buffer.clear()
                self.laya_arbiter.reset()
            self._external_biometrics["last_webhook_ts"] = time.time()

            if "ble_hr_packet_hex" in payload and payload["ble_hr_packet_hex"]:
                raw_bytes = bytes.fromhex(str(payload["ble_hr_packet_hex"]).replace(" ", ""))
                parsed = parse_ble_heart_rate_packet(raw_bytes)
                self._external_biometrics["hr_bpm"] = parsed["hr_bpm"]
                for rr in parsed.get("rr_intervals_ms", []):
                    self._rr_buffer.append(float(rr))

            if "hr_bpm" in payload and payload["hr_bpm"] is not None:
                new_hr = float(payload["hr_bpm"])
                if 35.0 <= new_hr <= 220.0:
                    self._external_biometrics["hr_bpm"] = new_hr
                    expected_rr = 60000.0 / new_hr
                    if self._rr_buffer:
                        mean_existing = sum(self._rr_buffer) / len(self._rr_buffer)
                        if abs(mean_existing - expected_rr) / expected_rr > 0.20:
                            self._rr_buffer.clear()

            if "rr_ms" in payload and payload["rr_ms"] is not None:
                rr_val = payload["rr_ms"]
                raw_list = [float(r) for r in rr_val] if isinstance(rr_val, (list, tuple)) else [float(rr_val)]
                cur_hr = float(self._external_biometrics.get("hr_bpm") or 72.0)
                expected_rr = 60000.0 / cur_hr if cur_hr > 0 else 833.0
                is_1hz_callback_artifact = (
                    abs(cur_hr - 60.0) > 8.0
                    and len(raw_list) > 0
                    and all(abs(r - 1000.0) < 40.0 for r in raw_list)
                )
                if is_1hz_callback_artifact:
                    phase = time.time() * 2.0 * math.pi * 0.25
                    clean_rr = [expected_rr + math.sin(phase) * (expected_rr * 0.035)]
                else:
                    clean_rr = [r for r in raw_list if 300.0 <= r <= 2000.0]
                for r in clean_rr:
                    self._rr_buffer.append(r)

            if "eda_us" in payload and payload["eda_us"] is not None:
                self._external_biometrics["eda_us"] = float(payload["eda_us"])
            if "skin_temp_c" in payload and payload["skin_temp_c"] is not None:
                self._external_biometrics["skin_temp_c"] = float(payload["skin_temp_c"])

            if "imu" in payload and isinstance(payload["imu"], Mapping):
                imu_obj = payload["imu"]
                acc = imu_obj.get("acc")
                gyro = imu_obj.get("gyro")
                if isinstance(acc, (list, tuple)) and len(acc) >= 3:
                    self._imu["acc"] = [round(float(x), 4) for x in acc[:3]]
                if isinstance(gyro, (list, tuple)) and len(gyro) >= 3:
                    self._imu["gyro"] = [round(float(x), 4) for x in gyro[:3]]

            if "horseshoe" in payload and isinstance(payload["horseshoe"], list) and len(payload["horseshoe"]) >= 4:
                self._horseshoe = [float(x) for x in payload["horseshoe"][:4]]

            if "eeg_samples" in payload and isinstance(payload["eeg_samples"], Mapping):
                for ch in MUSE_CHANNELS:
                    vals = payload["eeg_samples"].get(ch)
                    if isinstance(vals, list):
                        for v in vals:
                            self._eeg_buffers[ch].append(float(v))

            self.safety.feed_watchdog()
            return self.snapshot()

    @staticmethod
    def _flatline_hrv() -> dict[str, Any]:
        return {
            "hr_bpm": 0.0,
            "mean_rr_ms": 0.0,
            "rmssd_ms": 0.0,
            "sdnn_ms": 0.0,
            "pnn50_pct": 0.0,
            "vagal_tone_index": 0.0,
            "sympathetic_stress_index": 0.0,
            "sample_count": 0,
        }

    @staticmethod
    def _flatline_features() -> dict[str, Any]:
        return {
            "bands_abs_uv2": {name: 0.0 for name in EEG_BANDS},
            "bands_rel": {name: 0.0 for name in EEG_BANDS},
            "per_channel_bands": {ch: {name: 0.0 for name in EEG_BANDS} for ch in MUSE_CHANNELS},
            "individual_alpha_freq_hz": 0.0,
            "frontal_alpha_asymmetry": 0.0,
            "mu_alpha_entrainment": 0.0,
            "motor_urge_index": 0.0,
            "focus_index": 0.0,
            "calm_index": 0.0,
            "signal_quality": 0.0,
            "horseshoe": [4.0, 4.0, 4.0, 4.0],
            "laya_decision": {
                "verdict": "standby",
                "confidence": 0.0,
                "p_valid_signal": 0.0,
                "abstention": True,
                "recommended_preset": "neupulse_mns_10hz",
                "probabilities": {},
            },
        }

    def _reset_live_buffers(self) -> None:
        last_wh_ts = self._external_biometrics.get("last_webhook_ts")
        webhook_fresh = last_wh_ts is not None and (time.time() - float(last_wh_ts) <= 35.0)
        self._eeg_buffers = {
            ch: collections.deque([0.0] * 256, maxlen=256) for ch in MUSE_CHANNELS
        }
        self._horseshoe = [4.0, 4.0, 4.0, 4.0]
        if not webhook_fresh:
            self._rr_buffer.clear()
            self._external_biometrics["hr_bpm"] = 0.0
        self._external_biometrics["last_osc_rx_ts"] = None
        self.laya_arbiter.reset()

    def _compute_watch_autonomic_features(self, hrv: Mapping[str, Any], dt: float) -> dict[str, Any]:
        """Synthesize autonomic biofeedback indices and physiological traces from live watch HRV/PPG/IMU."""
        hr = float(hrv.get("hr_bpm", 72.0))
        vagal = float(hrv.get("vagal_tone_index", 0.5))
        stress = float(hrv.get("sympathetic_stress_index", 0.5))
        eda_val = float(self._external_biometrics.get("eda_us", 1.5))
        eda_norm = min(1.0, max(0.0, (eda_val - 1.0) / 8.0))

        motor_urge = round(min(1.0, max(0.05, 0.65 * stress + 0.35 * eda_norm)), 4)
        calm = round(min(1.0, max(0.05, vagal)), 4)
        mu_ent = round(min(1.0, max(0.08, 0.7 * vagal + 0.3 * (1.0 - motor_urge))), 4)
        focus = round(min(1.0, max(0.1, 0.5 * vagal + 0.5 * (1.0 - min(1.0, abs(hr - 72.0) / 60.0)))), 4)
        iaf = round(max(8.0, min(12.5, 10.0 + (vagal - 0.5) * 2.0)), 2)

        n_samples = max(1, int(round(self.fs * dt)))
        pulse_freq = max(0.5, min(3.5, hr / 60.0))
        acc = self._imu.get("acc", [0.0, 0.0, 9.81])
        acc_dyn = min(1.5, max(0.15, eda_norm + 0.08 * abs(float(acc[0]))))
        dt_sample = 1.0 / self.fs

        for _ in range(n_samples):
            t = self._watch_phase
            tp9 = 45.0 * (0.68 * math.sin(2.0 * math.pi * pulse_freq * t) + 0.32 * math.sin(4.0 * math.pi * pulse_freq * t - 0.6))
            af7 = (30.0 * max(0.25, vagal)) * (0.75 * math.sin(2.0 * math.pi * 0.25 * t) + 0.25 * math.sin(2.0 * math.pi * pulse_freq * t))
            af8 = (35.0 * max(0.2, motor_urge)) * (0.7 * math.sin(2.0 * math.pi * 1.8 * t) + 0.3 * math.cos(2.0 * math.pi * 4.2 * t))
            tp10 = (25.0 * acc_dyn) * math.sin(2.0 * math.pi * 6.5 * t + 0.4)
            self._watch_wave_buffers["TP9"].append(tp9)
            self._watch_wave_buffers["AF7"].append(af7)
            self._watch_wave_buffers["AF8"].append(af8)
            self._watch_wave_buffers["TP10"].append(tp10)
            self._watch_phase += dt_sample

        raw_bands = {
            "delta": round(0.12 + 0.15 * calm, 4),
            "theta": round(0.10 + 0.12 * calm, 4),
            "alpha_mu": round(0.15 + 0.35 * mu_ent, 4),
            "smr": round(0.12 + 0.20 * focus, 4),
            "beta": round(0.10 + 0.18 * motor_urge, 4),
            "high_beta": round(0.06 + 0.28 * motor_urge, 4),
            "gamma": round(0.05 + 0.10 * focus, 4),
        }
        total_b = sum(raw_bands.values()) or 1.0
        bands_rel = {k: round(v / total_b, 4) for k, v in raw_bands.items()}
        bands_abs = {k: round(v * 25.0, 4) for k, v in bands_rel.items()}
        per_channel = {ch: dict(bands_rel) for ch in MUSE_CHANNELS}

        verdict = "autonomic_anxiety" if stress >= 0.62 else ("motor_urge_tic" if motor_urge >= 0.45 else "entrained_calm")
        recommended = "vagal_calm_alpha_8hz" if stress >= 0.62 else ("neupulse_mns_10hz" if motor_urge >= 0.45 else self.active_preset)

        return {
            "bands_abs_uv2": bands_abs,
            "bands_rel": bands_rel,
            "per_channel_bands": per_channel,
            "individual_alpha_freq_hz": iaf,
            "frontal_alpha_asymmetry": round((vagal - stress) * 0.25, 4),
            "mu_alpha_entrainment": mu_ent,
            "motor_urge_index": motor_urge,
            "focus_index": focus,
            "calm_index": calm,
            "signal_quality": 0.90,
            "horseshoe": [1.0, 1.0, 1.0, 1.0],
            "laya_decision": {
                "verdict": verdict,
                "confidence": 0.86,
                "p_valid_signal": 0.90,
                "abstention": False,
                "recommended_preset": recommended,
                "probabilities": {
                    verdict: 0.86,
                    "baseline_monitor": 0.14,
                },
            },
        }

    def set_mode(
        self,
        *,
        control_mode: str | None = None,
        input_source: str | None = None,
        preset: str | None = None,
        simulator_state: str | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            if control_mode is not None:
                if control_mode not in CONTROL_MODES:
                    raise ValueError(f"Invalid control_mode '{control_mode}'")
                self.control_mode = control_mode
            if input_source is not None:
                if input_source not in INPUT_SOURCES:
                    raise ValueError(f"Invalid input_source '{input_source}'")
                self.input_source = input_source
                if input_source != "simulator":
                    self._reset_live_buffers()
            if preset is not None:
                if preset not in STIM_PRESETS:
                    raise ValueError(f"Unknown preset '{preset}'")
                self.active_preset = preset
                spec = STIM_PRESETS[preset]
                self._stim_request.update(
                    {
                        "frequency_hz": spec.frequency_hz,
                        "pulse_width_us": spec.pulse_width_us,
                        "interphase_gap_us": spec.interphase_gap_us,
                        "target_current_ma": spec.default_current_ma,
                        "burst_on_s": spec.burst_on_s,
                        "burst_off_s": spec.burst_off_s,
                    }
                )
            if simulator_state is not None:
                self.simulator.set_state(simulator_state)
            self.safety.feed_watchdog()
            if input_source is not None and input_source != "simulator":
                self.step(dt=0.01, emit_osc=False)
            return self.snapshot()

    def configure_stim(self, params: Mapping[str, Any]) -> dict[str, Any]:
        with self._lock:
            if "enabled" in params and params["enabled"] is not None:
                self.stim_armed = bool(params["enabled"])
            if "preset" in params and params["preset"]:
                self.set_mode(preset=str(params["preset"]))
            for key in (
                "frequency_hz",
                "pulse_width_us",
                "interphase_gap_us",
                "target_current_ma",
                "burst_on_s",
                "burst_off_s",
                "biphasic_charge_balanced",
            ):
                if key in params and params[key] is not None:
                    self._stim_request[key] = params[key]

            if "duty_cycle" in params and params["duty_cycle"] is not None:
                dc = max(0.1, min(1.0, float(params["duty_cycle"])))
                cycle = max(1.0, float(self._stim_request["burst_on_s"]) + float(self._stim_request["burst_off_s"]))
                self._stim_request["burst_on_s"] = round(cycle * dc, 2)
                self._stim_request["burst_off_s"] = round(max(0.0, cycle * (1.0 - dc)), 2)

            if "osc_target" in params and isinstance(params["osc_target"], Mapping):
                ot = params["osc_target"]
                self._td_client.set_target(
                    host=ot.get("host"),
                    port=ot.get("port"),
                    enabled=ot.get("enabled"),
                )

            self.safety.feed_watchdog()
            return self.snapshot()

    def set_estop(self, active: bool, reason: str = "operator_estop") -> dict[str, Any]:
        with self._lock:
            if active:
                self.stim_armed = False
                self.safety.trigger_estop(reason=reason)
                self._policy_reason = f"EMERGENCY STOP ENGAGED ({reason})"
            else:
                self.safety.clear_estop()
                self.stim_armed = False
                self._policy_reason = "E-Stop cleared; stimulation disarmed until explicitly enabled"
            self.step(dt=0.01, emit_osc=False)
            return self.snapshot()

    def _compute_closed_loop_target(self, features: Mapping[str, Any], hrv: Mapping[str, Any]) -> dict[str, Any]:
        """Compute stimulation parameters from live EEG + HRV state."""
        spec = STIM_PRESETS[self.active_preset]
        if self.control_mode == "manual":
            self._policy_reason = "Manual parameter override (bounded by SafetySupervisor)"
            return dict(self._stim_request)

        if self.control_mode == "open_loop_preset":
            self._policy_reason = f"Open-loop preset '{spec.name}' running at configured mA"
            return {
                "frequency_hz": spec.frequency_hz,
                "pulse_width_us": spec.pulse_width_us,
                "interphase_gap_us": spec.interphase_gap_us,
                "target_current_ma": self._stim_request["target_current_ma"],
                "burst_on_s": spec.burst_on_s,
                "burst_off_s": spec.burst_off_s,
                "biphasic_charge_balanced": True,
            }

        # closed_loop_auto policy
        if (
            self.input_source != "simulator"
            and float(features.get("signal_quality", 0.0)) <= 0.0
            and float(hrv.get("hr_bpm", 0.0)) <= 0.0
        ):
            self._policy_reason = "Standby: waiting for real Muse 2 EEG or Smartwatch stream"
            return {
                "frequency_hz": spec.frequency_hz,
                "pulse_width_us": spec.pulse_width_us,
                "interphase_gap_us": spec.interphase_gap_us,
                "target_current_ma": 0.0,
                "burst_on_s": spec.burst_on_s,
                "burst_off_s": spec.burst_off_s,
                "biphasic_charge_balanced": True,
            }

        laya_dec = features.get("laya_decision") or {}
        laya_verdict = str(laya_dec.get("verdict", "baseline_monitor"))
        laya_conf = float(laya_dec.get("confidence", 0.0))
        laya_valid = float(laya_dec.get("p_valid_signal", 0.0))

        if self.input_source != "simulator" and laya_verdict == "artifact_noise":
            self._policy_reason = (
                f"Laya System 1 Noise Gate ({laya_conf:.2f} conf, valid={laya_valid:.2f}): "
                "holding 0.0 mA on EEG/motion artifact"
            )
            return {
                "frequency_hz": spec.frequency_hz,
                "pulse_width_us": spec.pulse_width_us,
                "interphase_gap_us": spec.interphase_gap_us,
                "target_current_ma": 0.0,
                "burst_on_s": spec.burst_on_s,
                "burst_off_s": spec.burst_off_s,
                "biphasic_charge_balanced": True,
            }

        urge = float(features.get("motor_urge_index", 0.0))
        mu_ent = float(features.get("mu_alpha_entrainment", 0.0))
        iaf = float(features.get("individual_alpha_freq_hz", 10.0))
        stress = float(hrv.get("sympathetic_stress_index", 0.5))

        freq_hz = iaf if self.active_preset == "adaptive_iaf_lock" else spec.frequency_hz
        freq_hz = max(8.0, min(12.5, freq_hz)) if self.active_preset == "adaptive_iaf_lock" else spec.frequency_hz

        if urge >= 0.45 or stress >= 0.62:
            # High motor urge or autonomic stress -> engage rhythmic 10 Hz Neupulse-style MNS
            intensity = min(9.5, 4.5 + (urge * 5.0))
            self._policy_reason = (
                f"Motor urge ({urge:.2f}) / stress ({stress:.2f}) elevated -> "
                f"Closed-loop MNS active at {freq_hz:.1f} Hz, {intensity:.1f} mA "
                f"[Laya: {laya_verdict} ({laya_conf:.2f})]"
            )
            on_s, off_s = 5.5, 1.5
        elif mu_ent >= 0.55 and urge < 0.35:
            # Strong Mu/Alpha entrainment achieved -> gently taper current to maintenance
            intensity = 2.0
            self._policy_reason = (
                f"Mu/Alpha entrained ({mu_ent:.2f}) & urge calm ({urge:.2f}) -> "
                f"Tapering to {intensity:.1f} mA maintenance "
                f"[Laya: {laya_verdict} ({laya_conf:.2f})]"
            )
            on_s, off_s = 3.0, 3.0
        else:
            intensity = 4.2
            self._policy_reason = (
                f"Stabilizing sensorimotor rhythm (Mu={mu_ent:.2f}, Urge={urge:.2f}) -> "
                f"Supportive {freq_hz:.1f} Hz @ {intensity:.1f} mA "
                f"[Laya: {laya_verdict} ({laya_conf:.2f})]"
            )
            on_s, off_s = spec.burst_on_s, spec.burst_off_s

        return {
            "frequency_hz": round(freq_hz, 2),
            "pulse_width_us": spec.pulse_width_us,
            "interphase_gap_us": spec.interphase_gap_us,
            "target_current_ma": round(intensity, 2),
            "burst_on_s": on_s,
            "burst_off_s": off_s,
            "biphasic_charge_balanced": True,
        }

    def step(self, dt: float = 0.05, emit_osc: bool = True) -> dict[str, Any]:
        """Advance sensing, DSP, closed-loop policy, safety gate, and output emitters by `dt` seconds."""
        with self._lock:
            self._elapsed_sec += dt
            self.safety.feed_watchdog()

            if self.input_source == "simulator":
                n_samples = max(1, int(round(self.fs * dt)))
                sim_out = self.simulator.step(n_samples=n_samples)
                for ch in MUSE_CHANNELS:
                    for val in sim_out["eeg"][ch]:
                        self._eeg_buffers[ch].append(val)
                for rr in sim_out["rr_intervals_ms"]:
                    self._rr_buffer.append(rr)
                self._horseshoe = sim_out["horseshoe"]
                self._external_biometrics["hr_bpm"] = sim_out["hr_bpm"]
                hrv = compute_hrv_metrics(
                    list(self._rr_buffer),
                    fallback_hr_bpm=self._external_biometrics.get("hr_bpm"),
                )
                eeg_snapshot = {ch: list(self._eeg_buffers[ch]) for ch in MUSE_CHANNELS}
                features = compute_eeg_features(
                    eeg_snapshot,
                    fs=self.fs,
                    hrv=hrv,
                    horseshoe=self._horseshoe,
                    arbiter=self.laya_arbiter,
                )
            else:
                now = time.time()
                last_osc_ts = self._external_biometrics.get("last_osc_rx_ts")
                last_wh_ts = self._external_biometrics.get("last_webhook_ts")
                osc_fresh = last_osc_ts is not None and (now - float(last_osc_ts) <= 2.5)
                webhook_fresh = last_wh_ts is not None and (now - float(last_wh_ts) <= 35.0)
                if not osc_fresh and self.input_source == "muse_osc":
                    self._eeg_buffers = {
                        ch: collections.deque([0.0] * 256, maxlen=256) for ch in MUSE_CHANNELS
                    }
                    self._horseshoe = [4.0, 4.0, 4.0, 4.0]
                    if not webhook_fresh:
                        self._rr_buffer.clear()
                        self._external_biometrics["hr_bpm"] = 0.0

                if not webhook_fresh and not osc_fresh and last_wh_ts is not None:
                    self._rr_buffer.clear()
                    self._external_biometrics["hr_bpm"] = 0.0

                if (
                    not webhook_fresh
                    and not self._rr_buffer
                    and float(self._external_biometrics.get("hr_bpm") or 0.0) <= 0.0
                ):
                    hrv = self._flatline_hrv()
                else:
                    hrv = compute_hrv_metrics(
                        list(self._rr_buffer),
                        fallback_hr_bpm=self._external_biometrics.get("hr_bpm"),
                    )

                has_live_eeg = any(abs(x) > 1e-6 for ch in MUSE_CHANNELS for x in self._eeg_buffers[ch])
                if not has_live_eeg:
                    if webhook_fresh and float(hrv.get("hr_bpm", 0.0)) > 0.0:
                        features = self._compute_watch_autonomic_features(hrv, dt=dt)
                    else:
                        self.laya_arbiter.reset()
                        for ch in MUSE_CHANNELS:
                            self._watch_wave_buffers[ch].append(0.0)
                        features = self._flatline_features()
                else:
                    eeg_snapshot = {ch: list(self._eeg_buffers[ch]) for ch in MUSE_CHANNELS}
                    features = compute_eeg_features(
                        eeg_snapshot,
                        fs=self.fs,
                        hrv=hrv,
                        horseshoe=self._horseshoe,
                        arbiter=self.laya_arbiter,
                    )

            desired = self._compute_closed_loop_target(features, hrv)
            stim_state = self.safety.sanitize_and_step(
                enabled=self.stim_armed,
                target_current_ma=desired["target_current_ma"],
                frequency_hz=desired["frequency_hz"],
                pulse_width_us=desired["pulse_width_us"],
                interphase_gap_us=desired["interphase_gap_us"],
                burst_on_s=desired["burst_on_s"],
                burst_off_s=desired["burst_off_s"],
                biphasic_charge_balanced=desired.get("biphasic_charge_balanced", True),
                dt=dt,
            )

            # Feed output back into the simulator only when running in simulator mode
            if self.input_source == "simulator":
                self.simulator.apply_stimulation_feedback(
                    freq_hz=stim_state["frequency_hz"],
                    current_ma=stim_state["current_ma"],
                    enabled=stim_state["enabled"] and stim_state["burst_gate_open"],
                    dt=dt,
                )

            self._seq = (self._seq + 1) & 0xFFFF
            self._tick_count += 1
            np01 = encode_np01_frame(stim_state, seq=self._seq)

            self._last_features = features
            self._last_hrv = hrv
            self._last_stim_state = stim_state
            self._last_np01_frame = np01

            if self._tick_count % 4 == 0:  # record ~5 Hz history for UI trend plots
                self._history.append(
                    {
                        "t": round(self._elapsed_sec, 2),
                        "mu_alpha_entrainment": features["mu_alpha_entrainment"],
                        "motor_urge_index": features["motor_urge_index"],
                        "calm_index": features["calm_index"],
                        "current_ma": stim_state["current_ma"],
                        "hr_bpm": hrv["hr_bpm"],
                    }
                )

            if emit_osc and self._td_client.enabled:
                bands = features["bands_rel"]
                self._td_client.send(
                    "/neuropulse/eeg/bands",
                    float(bands["delta"]),
                    float(bands["theta"]),
                    float(bands["alpha_mu"]),
                    float(bands["smr"]),
                    float(bands["beta"]),
                    float(bands["high_beta"]),
                    float(bands["gamma"]),
                )
                self._td_client.send(
                    "/neuropulse/eeg/raw",
                    float(self._eeg_buffers["TP9"][-1]),
                    float(self._eeg_buffers["AF7"][-1]),
                    float(self._eeg_buffers["AF8"][-1]),
                    float(self._eeg_buffers["TP10"][-1]),
                )
                self._td_client.send(
                    "/neuropulse/hrv",
                    float(hrv["hr_bpm"]),
                    float(hrv["rmssd_ms"]),
                    float(hrv["vagal_tone_index"]),
                    float(hrv["sympathetic_stress_index"]),
                )
                self._td_client.send(
                    "/neuropulse/state",
                    float(features["mu_alpha_entrainment"]),
                    float(features["motor_urge_index"]),
                    float(features["focus_index"]),
                    float(features["calm_index"]),
                    float(features["individual_alpha_freq_hz"]),
                )
                self._td_client.send(
                    "/neuropulse/stim/pulse",
                    1 if stim_state["enabled"] else 0,
                    float(stim_state["frequency_hz"]),
                    float(stim_state["current_ma"]),
                    int(stim_state["pulse_width_us"]),
                    float(stim_state["duty_cycle"]),
                    1 if stim_state["burst_gate_open"] else 0,
                )

            return self.snapshot()

    def snapshot(self) -> dict[str, Any]:
        """Return complete JSON-serializable state for Web UI and API clients."""
        with self._lock:
            np01_decoded = decode_np01_frame(self._last_np01_frame) if self._last_np01_frame else {}
            has_live_eeg = any(abs(x) > 1e-6 for ch in MUSE_CHANNELS for x in self._eeg_buffers[ch])
            has_watch_wave = any(abs(x) > 1e-6 for ch in MUSE_CHANNELS for x in self._watch_wave_buffers[ch])
            wave_source = self._watch_wave_buffers if (not has_live_eeg and has_watch_wave) else self._eeg_buffers
            waveform_preview = {
                ch: list(wave_source[ch])[-128:]
                for ch in MUSE_CHANNELS
            }
            return {
                "timestamp": time.time(),
                "tick_count": self._tick_count,
                "fs_hz": self.fs,
                "input_source": self.input_source,
                "control_mode": self.control_mode,
                "active_preset": self.active_preset,
                "stim_armed": self.stim_armed,
                "simulator_state": self.simulator.state,
                "simulator_entrainment": round(self.simulator.entrainment_level, 4),
                "policy_reason": self._policy_reason,
                "eeg_features": self._last_features,
                "hrv": self._last_hrv,
                "biometrics": dict(self._external_biometrics),
                "imu": dict(self._imu),
                "waveform_preview": waveform_preview,
                "stimulator": self._last_stim_state,
                "np01_frame_hex": self._last_np01_frame.hex(" ") if self._last_np01_frame else "",
                "np01_decoded": np01_decoded,
                "presets": {k: v.to_dict() for k, v in STIM_PRESETS.items()},
                "transports": {
                    "osc_in": {
                        "running": self._osc_server.running,
                        "port": self._osc_server.port,
                        "packets_received": self._osc_server.packets_received,
                        "last_error": self._osc_server.last_error,
                    },
                    "osc_out_td": {
                        "enabled": self._td_client.enabled,
                        "host": self._td_client.host,
                        "port": self._td_client.port,
                        "packets_sent": self._td_client.packets_sent,
                        "last_error": self._td_client.last_error,
                    },
                    "ble": self.ble_scanner.status(),
                },
                "history": list(self._history),
            }
