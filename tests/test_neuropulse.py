# SPDX-License-Identifier: Apache-2.0
"""Tests for the NeuroPulse closed-loop bio-sensing and neuro-stimulation stack."""
from __future__ import annotations

import json
import math
import threading
import unittest
import urllib.request

from integrations.neuropulse import (
    NeuroPulseEngine,
    SafetySupervisor,
    compute_eeg_features,
    compute_hrv_metrics,
    decode_np01_frame,
    decode_osc_packet,
    encode_np01_frame,
    encode_osc_message,
    pack_muse2_eeg_packet,
    parse_ble_heart_rate_packet,
    unpack_muse2_eeg_packet,
)
from integrations.neuropulse.dsp import LayaNeuroArbiter, denoise_eeg_channel
from scripts.neuropulse_service import create_http_server


class TestMuseAndSmartwatchDecoders(unittest.TestCase):
    def test_muse2_12bit_pack_unpack_roundtrip(self) -> None:
        samples = [-250.0, -100.5, -12.25, 0.0, 15.6, 42.0, 88.8, 120.0, 210.5, -310.0, 5.0, 19.2]
        pkt = pack_muse2_eeg_packet(1234, samples)
        self.assertEqual(len(pkt), 20)
        idx, decoded = unpack_muse2_eeg_packet(pkt)
        self.assertEqual(idx, 1234)
        self.assertEqual(len(decoded), 12)
        for orig, rec in zip(samples, decoded):
            self.assertAlmostEqual(orig, rec, delta=0.5)

    def test_ble_heart_rate_packet_and_hrv(self) -> None:
        # Flags: 0x16 -> 8-bit HR, contact detected (bits 1-2 = 3), RR intervals present (bit 4 = 1)
        # HR = 68 bpm, RR1 = 912 (1/1024 s = 890.625 ms), RR2 = 940 (= 917.969 ms)
        payload = bytes.fromhex("16449003ac03")
        parsed = parse_ble_heart_rate_packet(payload)
        self.assertEqual(parsed["hr_bpm"], 68.0)
        self.assertEqual(parsed["sensor_contact"], "contact_detected")
        self.assertEqual(len(parsed["rr_intervals_ms"]), 2)
        self.assertAlmostEqual(parsed["rr_intervals_ms"][0], 912 * 1000.0 / 1024.0, places=2)

        hrv = compute_hrv_metrics([890.0, 918.0, 875.0, 932.0, 905.0])
        self.assertGreater(hrv["rmssd_ms"], 15.0)
        self.assertGreater(hrv["sdnn_ms"], 10.0)
        self.assertGreaterEqual(hrv["vagal_tone_index"], 0.0)
        self.assertLessEqual(hrv["vagal_tone_index"], 1.0)


class TestOscCodec(unittest.TestCase):
    def test_osc_message_and_bundle_roundtrip(self) -> None:
        msg1 = encode_osc_message("/neuropulse/state", [0.75, 0.25, True, False, 10, "ok"])
        decoded = decode_osc_packet(msg1)
        self.assertEqual(len(decoded), 1)
        addr, args = decoded[0]
        self.assertEqual(addr, "/neuropulse/state")
        self.assertAlmostEqual(args[0], 0.75, places=4)
        self.assertAlmostEqual(args[1], 0.25, places=4)
        self.assertEqual(args[2], True)
        self.assertEqual(args[3], False)
        self.assertEqual(args[4], 10)
        self.assertEqual(args[5], "ok")


class TestDspAndClosedLoopEntrainment(unittest.TestCase):
    def test_dsp_band_power_accuracy_10hz_vs_25hz(self) -> None:
        fs = 256.0
        n = 256
        sine_10hz = [30.0 * math.sin(2.0 * math.pi * 10.0 * i / fs) for i in range(n)]
        feat_10 = compute_eeg_features({"TP9": sine_10hz, "AF7": sine_10hz, "AF8": sine_10hz, "TP10": sine_10hz}, fs=fs)
        rel_10 = feat_10["bands_rel"]
        self.assertGreater(rel_10["alpha_mu"], rel_10["high_beta"])
        self.assertGreater(rel_10["alpha_mu"], rel_10["theta"])
        self.assertAlmostEqual(feat_10["individual_alpha_freq_hz"], 10.0, delta=0.6)

        sine_25hz = [30.0 * math.sin(2.0 * math.pi * 25.0 * i / fs) for i in range(n)]
        feat_25 = compute_eeg_features({"TP9": sine_25hz, "AF7": sine_25hz, "AF8": sine_25hz, "TP10": sine_25hz}, fs=fs)
        rel_25 = feat_25["bands_rel"]
        self.assertGreater(rel_25["high_beta"], rel_25["alpha_mu"])
        self.assertGreater(feat_25["motor_urge_index"], feat_10["motor_urge_index"])

    def test_closed_loop_10hz_mns_reduces_motor_urge_and_entrains_mu(self) -> None:
        # Baseline without stimulation
        baseline_engine = NeuroPulseEngine(td_osc_enabled=False, start_osc_server=False)
        baseline_engine.set_mode(simulator_state="tic_motor_urge", control_mode="closed_loop_auto")
        baseline_engine.configure_stim({"enabled": False})
        for _ in range(80):
            base_snap = baseline_engine.step(dt=0.05, emit_osc=False)

        # Active Neupulse 10 Hz MNS closed-loop stimulation
        active_engine = NeuroPulseEngine(td_osc_enabled=False, start_osc_server=False)
        active_engine.set_mode(
            simulator_state="tic_motor_urge",
            control_mode="open_loop_preset",
            preset="neupulse_mns_10hz",
        )
        active_engine.configure_stim({"enabled": True, "target_current_ma": 7.5})
        for _ in range(80):
            active_snap = active_engine.step(dt=0.05, emit_osc=False)

        self.assertGreater(
            active_snap["eeg_features"]["mu_alpha_entrainment"],
            base_snap["eeg_features"]["mu_alpha_entrainment"] + 0.15,
        )
        self.assertLess(
            active_snap["eeg_features"]["motor_urge_index"],
            base_snap["eeg_features"]["motor_urge_index"] - 0.15,
        )
        baseline_engine.stop()
        active_engine.stop()


class TestSafetySupervisorAndNp01Codec(unittest.TestCase):
    def test_safety_clamping_charge_density_and_estop(self) -> None:
        sup = SafetySupervisor(max_current_ma=12.0)
        # Request unsafe high current + wide pulse + unbalanced biphasic=False
        out = sup.sanitize_and_step(
            enabled=True,
            target_current_ma=25.0,
            frequency_hz=250.0,
            pulse_width_us=600,
            biphasic_charge_balanced=False,
            dt=0.2,
        )
        self.assertTrue(out["biphasic_charge_balanced"])
        self.assertEqual(out["net_charge_uc"], 0.0)
        self.assertEqual(out["frequency_hz"], SafetySupervisor.MAX_FREQ_HZ)
        self.assertEqual(out["pulse_width_us"], SafetySupervisor.MAX_PULSE_WIDTH_US)
        self.assertLessEqual(out["target_current_ma"], 12.0)
        # Charge per phase ceiling: 4.8 uC at 400 us => target_current_ma <= 12.0 mA
        self.assertLessEqual(out["charge_per_phase_uc"], SafetySupervisor.MAX_CHARGE_PER_PHASE_UC + 1e-4)
        # Soft-start ramp ensures current does not jump instantaneously
        self.assertLess(out["current_ma"], out["target_current_ma"])

        # Engage E-Stop -> output drops immediately to 0
        sup.trigger_estop("test_fault")
        estop_out = sup.sanitize_and_step(
            enabled=True,
            target_current_ma=8.0,
            frequency_hz=10.0,
            pulse_width_us=200,
            dt=0.05,
        )
        self.assertTrue(estop_out["estop_active"])
        self.assertFalse(estop_out["enabled"])
        self.assertEqual(estop_out["current_ma"], 0.0)

        sup.clear_estop()
        self.assertFalse(sup.estop_active)

    def test_np01_frame_crc16_roundtrip_and_tamper_detection(self) -> None:
        frame = encode_np01_frame(
            {
                "enabled": True,
                "biphasic_charge_balanced": True,
                "estop_active": False,
                "burst_gate_open": True,
                "frequency_hz": 10.0,
                "pulse_width_us": 200,
                "current_ma": 6.5,
                "duty_cycle": 0.714,
            },
            seq=42,
        )
        self.assertEqual(len(frame), 18)
        self.assertTrue(frame.startswith(b"NP01"))
        decoded = decode_np01_frame(frame)
        self.assertTrue(decoded["enabled"])
        self.assertTrue(decoded["biphasic_charge_balanced"])
        self.assertFalse(decoded["estop_active"])
        self.assertTrue(decoded["burst_gate_open"])
        self.assertEqual(decoded["seq"], 42)
        self.assertAlmostEqual(decoded["frequency_hz"], 10.0, places=2)
        self.assertEqual(decoded["pulse_width_us"], 200)
        self.assertAlmostEqual(decoded["current_ma"], 6.5, places=3)

        # Flip one payload bit -> CRC must fail
        corrupted = bytearray(frame)
        corrupted[10] ^= 0xFF
        with self.assertRaises(ValueError):
            decode_np01_frame(bytes(corrupted))


class TestHttpServiceEndpoints(unittest.TestCase):
    def test_http_endpoints_end_to_end(self) -> None:
        engine = NeuroPulseEngine(td_osc_enabled=False, start_osc_server=False)
        server = create_http_server(engine, host="127.0.0.1", port=0)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{port}"

        try:
            with urllib.request.urlopen(f"{base}/") as resp:
                self.assertEqual(resp.status, 200)
                html = resp.read().decode("utf-8")
                self.assertIn("NeuroPulse", html)

            with urllib.request.urlopen(f"{base}/api/status") as resp:
                self.assertEqual(resp.status, 200)
                status = json.loads(resp.read().decode("utf-8"))
                self.assertIn("eeg_features", status)
                self.assertIn("stimulator", status)
                self.assertEqual(len(bytes.fromhex(status["np01_frame_hex"].replace(" ", ""))), 18)

            def post(path: str, data: dict) -> dict:
                req = urllib.request.Request(
                    f"{base}{path}",
                    data=json.dumps(data).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req) as r:
                    self.assertEqual(r.status, 200)
                    return json.loads(r.read().decode("utf-8"))

            s_mode = post("/api/mode", {"simulator_state": "calm_alpha", "preset": "adaptive_iaf_lock"})
            self.assertEqual(s_mode["simulator_state"], "calm_alpha")
            self.assertEqual(s_mode["active_preset"], "adaptive_iaf_lock")

            s_watch = post("/api/webhook/biometrics", {"ble_hr_packet_hex": "16448e039203", "eda_us": 1.8})
            self.assertEqual(s_watch["biometrics"]["hr_bpm"], 68.0)

            s_estop = post("/api/stim/estop", {"active": True, "reason": "test_button"})
            self.assertTrue(s_estop["stimulator"]["estop_active"])
            self.assertEqual(s_estop["stimulator"]["current_ma"], 0.0)

            s_clear = post("/api/stim/estop", {"active": False})
            self.assertFalse(s_clear["stimulator"]["estop_active"])
            self.assertFalse(s_clear["stim_armed"])
        finally:
            server.shutdown()
            server.server_close()
            engine.stop()

    def test_denoise_and_laya_artifact_gate(self) -> None:
        fs = 256.0
        # 10 Hz physiological wave + DC offset + huge EMG/motion spikes
        noisy = [
            120.0 + 25.0 * math.sin(2.0 * math.pi * 10.0 * (i / fs)) + (750.0 if i % 19 == 0 else 0.0)
            for i in range(256)
        ]
        cleaned = denoise_eeg_channel(noisy, fs=fs)
        self.assertEqual(len(cleaned), 256)
        self.assertLess(max(abs(v) for v in cleaned), 230.0)

        clean_wave = [28.0 * math.sin(2.0 * math.pi * 10.0 * (i / fs)) for i in range(256)]
        clean_feats = compute_eeg_features(
            {"TP9": clean_wave, "AF7": clean_wave, "AF8": clean_wave, "TP10": clean_wave},
            fs=fs,
            hrv={"sympathetic_stress_index": 0.25, "vagal_tone_index": 0.72, "hr_bpm": 66.0},
            horseshoe=[1.0, 1.0, 1.0, 1.0],
        )
        self.assertIn("laya_decision", clean_feats)
        self.assertNotEqual(clean_feats["laya_decision"]["verdict"], "artifact_noise")
        self.assertGreater(clean_feats["laya_decision"]["p_valid_signal"], 0.6)

        # Noisy saturating signal must trip Laya System 1 Noise Gate & hold 0.0 mA in muse_osc mode
        engine = NeuroPulseEngine(start_osc_server=False, td_osc_enabled=False)
        engine.set_mode(input_source="muse_osc", control_mode="closed_loop_auto")
        engine.stim_armed = True
        huge_emg = [
            480.0 * math.sin(2.0 * math.pi * 65.0 * (i / fs)) + (900.0 if i % 7 == 0 else -400.0)
            for i in range(256)
        ]
        snap = engine.ingest_biometrics(
            {
                "eeg_samples": {"TP9": huge_emg, "AF7": huge_emg, "AF8": huge_emg, "TP10": huge_emg},
                "horseshoe": [4.0, 4.0, 4.0, 4.0],
            }
        )
        # Mark OSC timestamp fresh so muse_osc step evaluates the ingested artifact buffers
        engine._external_biometrics["last_osc_rx_ts"] = engine._external_biometrics["last_webhook_ts"]
        snap = engine.step(dt=0.05, emit_osc=False)
        self.assertEqual(snap["eeg_features"]["laya_decision"]["verdict"], "artifact_noise")
        self.assertEqual(snap["stimulator"]["target_current_ma"], 0.0)
        self.assertIn("Laya System 1 Noise Gate", snap["policy_reason"])

    def test_watch_only_autonomic_features_and_waveform_synthesis(self) -> None:
        engine = NeuroPulseEngine(start_osc_server=False, td_osc_enabled=False)
        snap = engine.ingest_biometrics(
            {
                "hr_bpm": 92.0,
                "rr_ms": [640.0, 690.0, 620.0, 675.0],
                "eda_us": 4.8,
                "imu": {"acc": [0.45, -0.15, 9.81], "gyro": [0.02, -0.01, 0.03]},
            }
        )
        self.assertEqual(snap["input_source"], "webhook")
        step_snap = engine.step(dt=0.05, emit_osc=False)
        feat = step_snap["eeg_features"]
        self.assertGreater(feat["signal_quality"], 0.8)
        self.assertFalse(feat["laya_decision"]["abstention"])
        self.assertIn(feat["laya_decision"]["verdict"], ("autonomic_anxiety", "motor_urge_tic", "entrained_calm"))
        self.assertTrue(any(abs(v) > 1e-6 for v in step_snap["waveform_preview"]["TP9"]))
        self.assertGreater(step_snap["stimulator"]["target_current_ma"], 0.0)
        self.assertEqual(step_snap["imu"]["acc"][0], 0.45)

        # Fresh watch biometrics survive mode refresh
        refreshed = engine.set_mode(input_source="muse_osc")
        self.assertGreater(refreshed["hrv"]["hr_bpm"], 88.0)
        self.assertEqual(refreshed["hrv"]["hr_bpm"], step_snap["hrv"]["hr_bpm"])
        engine.stop()


if __name__ == "__main__":
    unittest.main()
