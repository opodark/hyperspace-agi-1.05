# SPDX-License-Identifier: Apache-2.0
"""Unit test per shared/pdfcraft_bridge.py."""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from shared.pdfcraft_bridge import PdfCraftBridge


def test_verify_pdf_missing_and_bad_signature(tmp_path: Path):
    bridge = PdfCraftBridge(cli_path=None)
    missing = bridge.verify_pdf_artifact(tmp_path / "nope.pdf")
    assert not missing["verified"]
    assert missing["error_code"] == "file_missing"

    fake = tmp_path / "fake.pdf"
    fake.write_bytes(b"NOT_A_PDF" + b"0" * 100)
    bad = bridge.verify_pdf_artifact(fake)
    assert not bad["verified"]
    assert bad["error_code"] == "bad_signature"


def test_verify_pdf_with_mocked_cli(tmp_path: Path):
    pdf = tmp_path / "ok.pdf"
    pdf.write_bytes(b"%PDF-1.7\n" + b"0" * 100)
    bridge = PdfCraftBridge(cli_path=None)
    bridge.cli_path = "/fake/pdfcraft-cli"

    class _Proc:
        def __init__(self, returncode: int, stdout: str, stderr: str = ""):
            self.returncode = returncode
            self.stdout = stdout
            self.stderr = stderr

    def _fake_run(args, timeout_s=None):
        if args[0] == "info":
            return _Proc(0, '{"pages": 2}')
        if args[0] == "text":
            return _Proc(0, "HyperSpace v1.06 Sovereign Mesh Report")
        return _Proc(1, "", "unexpected")

    with patch.object(bridge, "_run", side_effect=_fake_run):
        res_ok = bridge.verify_pdf_artifact(pdf, required_terms=["HyperSpace", "Sovereign"])
        assert res_ok["verified"] is True
        assert res_ok["pdfcraft_used"] is True
        assert res_ok["info"] == {"pages": 2}

        res_miss = bridge.verify_pdf_artifact(pdf, required_terms=["QuantumBanana"])
        assert res_miss["verified"] is False
        assert res_miss["error_code"] == "verification_failed"
        assert res_miss["missing_terms"] == ["QuantumBanana"]
