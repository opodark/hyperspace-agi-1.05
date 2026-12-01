# SPDX-License-Identifier: Apache-2.0
"""Tests for the NeuroPulse macOS Apple Silicon app and WearOS smartwatch project."""
from __future__ import annotations

import json
import platform
import subprocess
import unittest
from pathlib import Path

from integrations.neuropulse import decode_np01_frame, decode_osc_packet, encode_np01_frame

ROOT = Path(__file__).resolve().parents[1]
MACOS_DIR = ROOT / "integrations" / "neuropulse" / "macos"
MACOS_BIN = MACOS_DIR / "build" / "NeuroPulseMuse.app" / "Contents" / "MacOS" / "NeuroPulseMuse"
WEAROS_DIR = ROOT / "integrations" / "neuropulse" / "wearos"
WEAR_PKG_DIR = WEAROS_DIR / "app" / "src" / "main" / "java" / "io" / "hyperspace" / "neuropulse" / "wear"


class TestMacOsAppleSiliconApp(unittest.TestCase):
    def test_macos_binary_self_test_and_wire_parity_with_python(self) -> None:
        if platform.system() != "Darwin":
            self.skipTest("macOS binary self-test requires Darwin")

        if not MACOS_BIN.exists():
            build = subprocess.run(
                ["bash", str(MACOS_DIR / "build_app.sh")],
                cwd=ROOT,
                capture_output=True,
                text=True,
                timeout=120,
            )
            self.assertEqual(build.returncode, 0, f"build_app.sh failed: {build.stderr}")

        proc = subprocess.run(
            [str(MACOS_BIN), "--self-test"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertEqual(proc.returncode, 0, f"--self-test failed: {proc.stderr}")
        payload = json.loads(proc.stdout.strip())
        self.assertTrue(payload["ok"])
        if platform.machine() == "arm64":
            self.assertEqual(payload["arch"], "arm64")
        self.assertLess(payload["muse_max_delta_uv"], 0.5)

        # Verify Swift-encoded OSC packet decodes cleanly in Python
        osc_bytes = bytes.fromhex(payload["osc_eeg_hex"])
        decoded_osc = decode_osc_packet(osc_bytes)
        self.assertEqual(len(decoded_osc), 1)
        addr, args = decoded_osc[0]
        self.assertEqual(addr, "/muse/eeg")
        self.assertEqual(len(args), 4)
        for got, exp in zip(args, [12.5, -4.25, 8.0, 19.5]):
            self.assertAlmostEqual(got, exp, places=4)

        # Verify Swift-encoded NP01 binary frame matches Python codec & CRC16 byte-for-byte
        swift_np01_bytes = bytes.fromhex(payload["np01_hex"])
        py_decoded = decode_np01_frame(swift_np01_bytes)
        self.assertTrue(py_decoded["enabled"])
        self.assertTrue(py_decoded["biphasic_charge_balanced"])
        self.assertFalse(py_decoded["estop_active"])
        self.assertTrue(py_decoded["burst_gate_open"])
        self.assertEqual(py_decoded["seq"], 42)
        self.assertAlmostEqual(py_decoded["frequency_hz"], 10.0, places=2)
        self.assertEqual(py_decoded["pulse_width_us"], 200)
        self.assertAlmostEqual(py_decoded["current_ma"], 6.5, places=3)

        py_reencoded = encode_np01_frame(py_decoded, seq=42)
        self.assertEqual(swift_np01_bytes, py_reencoded)

    def test_macos_info_plist_contains_bluetooth_and_local_network_permissions(self) -> None:
        plist = (MACOS_DIR / "Info.plist").read_text(encoding="utf-8")
        self.assertIn("NSBluetoothAlwaysUsageDescription", plist)
        self.assertIn("NSLocalNetworkUsageDescription", plist)
        self.assertIn("NSAllowsLocalNetworking", plist)
        self.assertIn("NeuroPulseMuse", plist)


class TestWearOsProject(unittest.TestCase):
    def test_wearos_manifest_and_gradle_structure(self) -> None:
        for rel in (
            "settings.gradle.kts",
            "build.gradle.kts",
            "app/build.gradle.kts",
            "app/src/main/AndroidManifest.xml",
        ):
            self.assertTrue((WEAROS_DIR / rel).exists(), f"Missing WearOS file: {rel}")

        manifest = (WEAROS_DIR / "app" / "src" / "main" / "AndroidManifest.xml").read_text(encoding="utf-8")
        for perm in (
            "android.hardware.type.watch",
            "android.permission.BODY_SENSORS",
            "android.permission.VIBRATE",
            "android.permission.BLUETOOTH_CONNECT",
            "android.permission.BLUETOOTH_SCAN",
            "android.permission.INTERNET",
            "NeuroPulseWatchFaceService",
            "NeuroPulseBiofeedbackService",
            "android.permission.FOREGROUND_SERVICE_HEALTH",
            "android.service.wallpaper.WallpaperService",
            "com.google.android.wearable.watchface.category.WATCH_FACE",
        ):
            self.assertIn(perm, manifest)

        gradle_app = (WEAROS_DIR / "app" / "build.gradle.kts").read_text(encoding="utf-8")
        self.assertIn("androidx.wear.compose:compose-material", gradle_app)
        self.assertIn("androidx.wear.watchface:watchface", gradle_app)

    def test_wearos_kotlin_modules_and_safety_invariants(self) -> None:
        expected_files = {
            "Np01Codec.kt": ("object SafetyClamps", "object Np01Codec", "MAX_SAFE_CURRENT_MA = 12.0"),
            "SensorTelemetryManager.kt": ("TYPE_HEART_RATE", "encodeBleHrPacketHex", "computeRmssd"),
            "WristPulseActuator.kt": ("VibrationEffect.createWaveform", "triggerLocalEstop", "NP01_BLE_SERVICE_UUID"),
            "NeuroPulseSyncClient.kt": ("/api/webhook/biometrics", "/api/stim/estop", "Np01Codec.fromHex"),
            "NeuroPulseRuntime.kt": ("object NeuroPulseRuntime", "getTelemetry", "getSyncClient"),
            "NeuroPulseDialRenderer.kt": ("object NeuroPulseDialRenderer", "drawDial", "drawSkeletonSwordHand"),
            "NeuroPulseChronographFace.kt": ("fun NeuroPulseChronographFace", "NeuroPulseDialRenderer.drawDial"),
            "NeuroPulseWatchFaceService.kt": ("class NeuroPulseWatchFaceService", "WatchFaceService", "Renderer.CanvasRenderer2"),
            "NeuroPulseBiofeedbackService.kt": ("class NeuroPulseBiofeedbackService", "FOREGROUND_SERVICE_TYPE_HEALTH", "/neuropulse/cmd/server_url"),
            "MainActivity.kt": ("onRotaryScrollEvent", "ScalingLazyColumn", "E-STOP"),
        }
        for filename, markers in expected_files.items():
            path = WEAR_PKG_DIR / filename
            self.assertTrue(path.exists(), f"Missing Kotlin source: {path}")
            content = path.read_text(encoding="utf-8")
            for marker in markers:
                self.assertIn(marker, content, f"{filename} missing '{marker}'")

    def test_wearos_built_apk_exists_and_has_valid_size(self) -> None:
        apk_path = WEAROS_DIR / "app" / "build" / "outputs" / "apk" / "debug" / "app-debug.apk"
        if apk_path.exists():
            self.assertGreater(apk_path.stat().st_size, 10_000_000)

    def test_android_mobile_companion_structure_and_apk(self) -> None:
        mobile_gradle = (WEAROS_DIR / "mobile" / "build.gradle.kts").read_text(encoding="utf-8")
        self.assertIn("play-services-wearable", mobile_gradle)
        self.assertIn("androidx.compose.material3", mobile_gradle)

        manifest = (WEAROS_DIR / "mobile" / "src" / "main" / "AndroidManifest.xml").read_text(encoding="utf-8")
        self.assertIn("android.permission.INTERNET", manifest)
        self.assertIn("android.permission.BLUETOOTH_CONNECT", manifest)

        mobile_pkg = WEAROS_DIR / "mobile" / "src" / "main" / "java" / "io" / "hyperspace" / "neuropulse" / "mobile"
        for name, markers in {
            "WearableBridgeManager.kt": ("Wearable.getMessageClient", "PATH_STIM_FRAME", "CapabilityClient"),
            "NeuroPulseEngineClient.kt": ("/api/webhook/biometrics", "/api/status", "/api/stim/estop"),
            "MainActivity.kt": ("NeuroPulse Companion", "CompanionAppScreen", "CockpitAction"),
        }.items():
            path = mobile_pkg / name
            self.assertTrue(path.exists(), f"Missing mobile file: {path}")
            content = path.read_text(encoding="utf-8")
            for m in markers:
                self.assertIn(m, content, f"{name} missing '{m}'")

        mobile_apk = WEAROS_DIR / "mobile" / "build" / "outputs" / "apk" / "debug" / "mobile-debug.apk"
        if mobile_apk.exists():
            self.assertGreater(mobile_apk.stat().st_size, 5_000_000)

    def test_wff_watchface_structure_and_manifest(self) -> None:
        wff_dir = WEAROS_DIR / "watchface"
        wff_gradle = (wff_dir / "build.gradle.kts").read_text(encoding="utf-8")
        self.assertIn("io.hyperspace.neuropulse.watchface", wff_gradle)
        self.assertIn("isMinifyEnabled = true", wff_gradle)

        wff_manifest = (wff_dir / "src" / "main" / "AndroidManifest.xml").read_text(encoding="utf-8")
        self.assertIn('android:hasCode="false"', wff_manifest)
        self.assertIn("com.google.wear.watchface.format.version", wff_manifest)

        wff_info = wff_dir / "src" / "main" / "res" / "xml" / "watch_face_info.xml"
        self.assertTrue(wff_info.exists(), f"Missing WFF info XML: {wff_info}")

        wff_xml_path = wff_dir / "src" / "main" / "res" / "raw" / "watchface.xml"
        self.assertTrue(wff_xml_path.exists(), f"Missing WFF scene XML: {wff_xml_path}")
        wff_xml = wff_xml_path.read_text(encoding="utf-8")
        for token in ("[HEART_RATE]", "[BATTERY_PERCENT]", "[DAY_OF_WEEK_S]", "[DAY]", "io.hyperspace.neuropulse.wear/io.hyperspace.neuropulse.wear.MainActivity"):
            self.assertIn(token, wff_xml)

    def test_spdx_headers_across_macos_and_wearos_sources(self) -> None:
        sources = (
            list(MACOS_DIR.rglob("*.swift"))
            + list(MACOS_DIR.rglob("*.sh"))
            + list(WEAROS_DIR.rglob("*.kt"))
            + list(WEAROS_DIR.rglob("*.kts"))
        )
        self.assertGreater(len(sources), 0)
        for src in sources:
            first_lines = "\n".join(src.read_text(encoding="utf-8").splitlines()[:5])
            self.assertIn("SPDX-License-Identifier: Apache-2.0", first_lines, f"Missing SPDX header in {src}")


if __name__ == "__main__":
    unittest.main()
