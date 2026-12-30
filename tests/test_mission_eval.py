# SPDX-License-Identifier: Apache-2.0
"""Unit test per shared/mission_eval.py e scripts/diagnostics/run_mission_eval.py."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from shared.mission_eval import (
    EvalCaseResult,
    compare_eval_reports,
    save_eval_report,
    summarize_eval_run,
)


def test_verifier_pass_without_verified_artifact_does_not_pass():
    r = EvalCaseResult(
        case_id="pdf_espa_digest",
        kind="pdf",
        completed=True,
        verified_artifact=False,
        verifier_verdict="pass",
        latency_s=1.2,
        tokens=100,
        failed_step="pdf_gate",
        error_code="missing_pdf",
    )
    assert r.passed is False
    rep = summarize_eval_run([r], mode="test", model_label="fake")
    assert rep["verified_completed_count"] == 0
    assert rep["verified_completion_rate"] == 0.0
    assert rep["verifier_only_pass_count"] == 1
    assert rep["failed_cases"][0]["failed_step"] == "pdf_gate"
    assert rep["failed_cases"][0]["error_code"] == "missing_pdf"


def test_compare_eval_reports_detects_regressions_and_improvements():
    base = summarize_eval_run(
        [
            EvalCaseResult("c1", "pdf", True, True, "pass", 2.0, 200),
            EvalCaseResult("c2", "code_gate", True, False, "fail", 1.0, 100, failed_step="test", error_code="err"),
        ],
        mode="base",
        model_label="m1",
    )
    cur = summarize_eval_run(
        [
            EvalCaseResult("c1", "pdf", True, False, "fail", 3.0, 300, failed_step="pdf_gate", error_code="bad_magic"),
            EvalCaseResult("c2", "code_gate", True, True, "pass", 1.0, 100),
        ],
        mode="cur",
        model_label="m2",
    )
    cmp_res = compare_eval_reports(cur, base)
    assert cmp_res["verified_rate_delta"] == 0.0
    assert cmp_res["tokens_delta_pct"] == 33.33
    assert cmp_res["latency_delta_pct"] == 33.33
    assert cmp_res["regressions"][0]["case_id"] == "c1"
    assert cmp_res["regressions"][0]["error_code"] == "bad_magic"
    assert cmp_res["improvements"] == ["c2"]


def test_save_eval_report_and_offline_smoke(tmp_path: Path):
    spec = importlib.util.spec_from_file_location(
        "run_mission_eval", ROOT / "scripts" / "diagnostics" / "run_mission_eval.py"
    )
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["run_mission_eval"] = mod
    spec.loader.exec_module(mod)

    rep = mod.run_offline_smoke()
    assert rep["total_cases"] == 4
    assert rep["verified_completion_rate"] == 1.0
    latest = save_eval_report(rep, tmp_path, save_as_baseline=True)
    assert latest.exists()
    assert (tmp_path / "baseline.json").exists()
    loaded = json.loads(latest.read_text(encoding="utf-8"))
    assert loaded["verified_completed_count"] == 4
