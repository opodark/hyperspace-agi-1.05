# SPDX-License-Identifier: Apache-2.0
"""Test di integrita', provenienza SHA-256 e conformita' licenze per le integrazioni
selezionate da GitHub Signals (godot-mcp, Aleph, unslop-anything, gguf-radar, headroom).
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import unittest
from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parents[1]


class TestGitHubSignalsIntegrations(unittest.TestCase):
    VENDOR_BUNDLES = (
        ("godot-mcp", "https://github.com/tugcantopaloglu/godot-mcp"),
        ("aleph", "https://github.com/belluxx/Aleph"),
        ("unslop-anything", "https://github.com/erkamyaman/unslop-anything"),
        ("gguf-radar", "https://github.com/root0ne/gguf-radar"),
    )

    def _verify_vendor_manifest(self, folder: str, expected_repo: str) -> None:
        vdir = ROOT / "vendor" / folder
        self.assertTrue(vdir.is_dir(), f"manca {vdir}")
        self.assertTrue((vdir / "LICENSE").is_file(), f"manca LICENSE in {vdir}")
        mpath = vdir / "manifest.json"
        self.assertTrue(mpath.is_file(), f"manca manifest.json in {vdir}")
        manifest = json.loads(mpath.read_text(encoding="utf-8"))
        self.assertEqual(manifest.get("repository"), expected_repo)
        commit = manifest.get("commit", "")
        self.assertEqual(len(commit), 40)
        files = manifest.get("files", {})
        self.assertGreater(len(files), 0)
        for rel, expected_sha in files.items():
            fpath = vdir / rel
            self.assertTrue(fpath.is_file(), f"file mancante: {fpath}")
            actual_sha = hashlib.sha256(fpath.read_bytes()).hexdigest()
            self.assertEqual(actual_sha, expected_sha, f"SHA-256 mismatch su {fpath}")

    def test_godot_mcp_manifest_and_hashes(self) -> None:
        self._verify_vendor_manifest("godot-mcp", "https://github.com/tugcantopaloglu/godot-mcp")

    def test_aleph_manifest_and_hashes(self) -> None:
        self._verify_vendor_manifest("aleph", "https://github.com/belluxx/Aleph")
        self.assertFalse((ROOT / "vendor" / "aleph" / "resources" / "demo.webp").exists())

    def test_unslop_anything_skill_and_detector(self) -> None:
        self._verify_vendor_manifest(
            "unslop-anything", "https://github.com/erkamyaman/unslop-anything"
        )
        detector = (
            ROOT / "vendor" / "unslop-anything" / "skills" / "unslop-anything" / "scripts" / "detect.js"
        )
        self.assertTrue(detector.is_file())
        spdx_line = (ROOT / "vendor" / "unslop-anything" / "install.sh").read_text(
            encoding="utf-8"
        ).splitlines()[:5]
        self.assertTrue(any("SPDX-License-Identifier: Apache-2.0" in ln for ln in spdx_line))

    def test_gguf_radar_pure_mit_and_doctor(self) -> None:
        self._verify_vendor_manifest("gguf-radar", "https://github.com/root0ne/gguf-radar")
        # Verifica che gli asset CC-BY-4.0 non siano stati inclusi per mantenere 100% MIT
        self.assertFalse((ROOT / "vendor" / "gguf-radar" / "assets").exists())
        self.assertFalse((ROOT / "vendor" / "gguf-radar" / "rules").exists())
        res = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "diagnostics" / "scan_model_security.py"), "--doctor"],
            capture_output=True,
            text=True,
            timeout=15,
        )
        data = json.loads(res.stdout)
        self.assertTrue(data["vendor_present"])
        self.assertTrue(data["manifest_present"])

    def test_headroom_probe_doctor(self) -> None:
        res = subprocess.run(
            [
                sys.executable,
                str(ROOT / "scripts" / "diagnostics" / "headroom_compress_probe.py"),
                "--doctor",
            ],
            capture_output=True,
            text=True,
            timeout=15,
        )
        data = json.loads(res.stdout)
        self.assertEqual(data["license"], "Apache-2.0")
        self.assertEqual(data["tool"], "headroom_compress_probe")

    def test_manifests_and_third_party_notices_registered(self) -> None:
        notices = (ROOT / "THIRD-PARTY-NOTICES.md").read_text(encoding="utf-8")
        for kw in ("godot-mcp", "Aleph", "unslop-anything", "gguf-radar", "headroom-ai"):
            self.assertIn(kw, notices)
        # Nessun codice copyleft AGPL/GPL importato da worldmonitor o beamer
        self.assertFalse((ROOT / "vendor" / "worldmonitor").exists())
        self.assertFalse((ROOT / "vendor" / "beamer").exists())

        manifest_yaml = yaml.safe_load(
            (ROOT / "integrations" / "integrations.manifest.yaml").read_text(encoding="utf-8")
        )
        integ = manifest_yaml.get("integrations", {})
        for key in ("godot_mcp", "aleph_geo", "unslop_anything_skill", "gguf_radar", "headroom_ai"):
            self.assertIn(key, integ)


if __name__ == "__main__":
    unittest.main()
