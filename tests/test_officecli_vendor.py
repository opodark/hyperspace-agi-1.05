# SPDX-License-Identifier: Apache-2.0
"""Test di integrità, licenza ed esecuzione reale per `vendor/officecli` e `officecli`."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
VENDOR_DIR = ROOT / "vendor" / "officecli"
EXPECTED_COMMIT = "fecece3ee6054f419d2e8ecca899d7498142d417"
EXPECTED_SKILLS = {
    "officecli",
    "officecli-docx",
    "officecli-xlsx",
    "officecli-pptx",
    "officecli-academic-paper",
    "officecli-data-dashboard",
    "officecli-financial-model",
    "officecli-pitch-deck",
    "officecli-word-form",
    "morph-ppt",
    "morph-ppt-3d",
}


def _find_officecli_bin() -> str | None:
    env_bin = os.environ.get("OFFICECLI_BIN")
    if env_bin and Path(env_bin).is_file():
        return env_bin
    found = shutil.which("officecli")
    if found:
        return found
    fallback = Path.home() / ".npm-global" / "bin" / "officecli"
    return str(fallback) if fallback.is_file() else None


class OfficeCLIVendorTests(unittest.TestCase):
    def test_manifest_checksums_and_expected_skills(self):
        manifest_path = VENDOR_DIR / "manifest.json"
        self.assertTrue(manifest_path.is_file(), "vendor/officecli/manifest.json mancante")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.assertEqual(manifest.get("commit"), EXPECTED_COMMIT)
        self.assertEqual(manifest.get("license"), "Apache-2.0")

        recorded = manifest.get("files") or {}
        self.assertIn("LICENSE", recorded)
        self.assertIn("NOTICE", recorded)

        actual_files = {
            p.relative_to(VENDOR_DIR).as_posix()
            for p in VENDOR_DIR.rglob("*")
            if p.is_file() and p.name not in ("manifest.json", "install.sh")
        }
        self.assertEqual(set(recorded.keys()), actual_files)

        for rel, expected_sha in recorded.items():
            digest = hashlib.sha256((VENDOR_DIR / rel).read_bytes()).hexdigest()
            self.assertEqual(digest, expected_sha, f"SHA-256 non corrispondente per {rel}")

        found_skills = {
            p.parent.name
            for p in (VENDOR_DIR / "skills").glob("*/SKILL.md")
        }
        self.assertEqual(found_skills, EXPECTED_SKILLS)

    def test_registered_in_integrations_manifest_and_notices(self):
        integrations = yaml.safe_load(
            (ROOT / "integrations" / "integrations.manifest.yaml").read_text(encoding="utf-8")
        )
        entry = (integrations.get("integrations") or {}).get("officecli")
        self.assertIsNotNone(entry, "voce 'officecli' assente in integrations.manifest.yaml")
        self.assertEqual(entry.get("pinned_ref"), EXPECTED_COMMIT)
        self.assertEqual(entry.get("local_path"), "vendor/officecli")

        notices = (ROOT / "THIRD-PARTY-NOTICES.md").read_text(encoding="utf-8")
        self.assertIn("iOfficeAI/OfficeCLI", notices)
        self.assertIn(EXPECTED_COMMIT, notices)

    def test_install_script_workspace_link_and_uninstall(self):
        install_sh = VENDOR_DIR / "install.sh"
        self.assertTrue(os.access(install_sh, os.X_OK), "install.sh deve essere eseguibile")

        with tempfile.TemporaryDirectory() as tmp:
            res = subprocess.run(
                [str(install_sh), "--workspace", "--skill", "morph-ppt"],
                cwd=tmp,
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertIn("Linked:", res.stdout)
            skills_root = Path(tmp) / ".agents" / "skills"
            self.assertTrue((skills_root / "officecli" / "SKILL.md").is_file())
            self.assertTrue((skills_root / "morph-ppt" / "SKILL.md").is_file())
            self.assertFalse((skills_root / "officecli-xlsx").exists())

            subprocess.run(
                [str(install_sh), "--workspace", "--uninstall"],
                cwd=tmp,
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertFalse((skills_root / "officecli").exists())
            self.assertFalse((skills_root / "morph-ppt").exists())

    def test_officecli_binary_creates_and_validates_docx_xlsx_pptx(self):
        binary = _find_officecli_bin()
        if not binary:
            self.skipTest("binario officecli non installato in questo ambiente")

        env = {
            **os.environ,
            "OFFICECLI_NO_AUTO_RESIDENT": "1",
            "DISABLE_TELEMETRY": "1",
        }
        ver = subprocess.run([binary, "--version"], capture_output=True, text=True, env=env, check=True)
        self.assertTrue(ver.stdout.strip().startswith("1.0."))

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)

            # 1. Word (.docx)
            docx = tmp_dir / "report.docx"
            subprocess.run([binary, "create", str(docx)], env=env, check=True, capture_output=True)
            subprocess.run(
                [binary, "add", str(docx), "/body", "--type", "paragraph",
                 "--prop", "text=HyperSpace Mission Report", "--prop", "style=Heading1"],
                env=env, check=True, capture_output=True,
            )
            subprocess.run([binary, "validate", str(docx)], env=env, check=True, capture_output=True)

            # 2. Excel (.xlsx)
            xlsx = tmp_dir / "metrics.xlsx"
            subprocess.run([binary, "create", str(xlsx)], env=env, check=True, capture_output=True)
            subprocess.run(
                [binary, "set", str(xlsx), "/Sheet1/A1", "--prop", "value=Nodo", "--prop", "bold=true"],
                env=env, check=True, capture_output=True,
            )
            subprocess.run(
                [binary, "set", str(xlsx), "/Sheet1/B1", "--prop", "value=OMEN"],
                env=env, check=True, capture_output=True,
            )
            subprocess.run([binary, "validate", str(xlsx)], env=env, check=True, capture_output=True)

            # 3. PowerPoint (.pptx)
            pptx = tmp_dir / "deck.pptx"
            subprocess.run([binary, "create", str(pptx)], env=env, check=True, capture_output=True)
            subprocess.run(
                [binary, "add", str(pptx), "/", "--type", "slide",
                 "--prop", "title=HyperSpace 1.05", "--prop", "background=1A1A2E"],
                env=env, check=True, capture_output=True,
            )
            subprocess.run([binary, "validate", str(pptx)], env=env, check=True, capture_output=True)

            for path in (docx, xlsx, pptx):
                self.assertGreater(path.stat().st_size, 1000)


if __name__ == "__main__":
    unittest.main()
