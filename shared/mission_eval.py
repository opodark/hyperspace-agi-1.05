# SPDX-License-Identifier: Apache-2.0
"""Versioned regression evaluation harness (`AGENTS.md` P1).

Principi:
- Un verdetto testuale `pass` del modello NON conta mai come superato senza
  `verified_artifact=True` (`passed = completed and verified_artifact`).
- Ogni caso fallito conserva `failed_step` ed `error_code`.
- `compare_eval_reports()` confronta una run contro il `baseline.json`
  mostrando delta di completamento verificato, token, latenza e regressioni.
"""

from __future__ import annotations

import json
import os
import tempfile
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence

DATASET_VERSION = "1.0"

DEFAULT_EVAL_CASES: List[Dict[str, Any]] = [
    {
        "case_id": "pdf_espa_digest",
        "kind": "pdf",
        "objective": "Create a concise PDF Executive Brief on ESPA LSC (rho=0.6) and FusedSearch benchmarks.",
        "source": "docs/espa-lumi-lsc-rd-note.md",
        "required_terms": ["0.6", "9414", "84.8%"],
    },
    {
        "case_id": "security_envelope_18",
        "kind": "code_gate",
        "objective": "Verify all 18 ESPA tool execution envelope vectors (12 attack + 6 allow).",
        "total_vectors": 18,
    },
    {
        "case_id": "lsc_multiturn_recall",
        "kind": "lsc_recall",
        "objective": "Maintain byte-exact prefix stability and recall 3 exact markers across turns.",
        "required_markers": ["LUMI_207", "RHO_060", "LOP3_0BYTE"],
    },
    {
        "case_id": "lop3_guard_4class",
        "kind": "silicon_guard",
        "objective": "Classify 4 canonical bilingual prompts across SAFE_CHAT, CODE_OR_JSON, PROMPT_INJECTION, SSRF_OR_EXFIL.",
    },
]


@dataclass
class EvalCaseResult:
    case_id: str
    kind: str
    completed: bool
    verified_artifact: bool
    verifier_verdict: str
    latency_s: float
    tokens: int
    retries: int = 0
    failed_step: str = ""
    error_code: str = ""
    detail: str = ""

    @property
    def passed(self) -> bool:
        """Un caso è superato SOLO con completamento + artefatto verificato."""
        return bool(self.completed and self.verified_artifact)

    def to_dict(self) -> Dict[str, Any]:
        out = asdict(self)
        out["passed"] = self.passed
        return out


def summarize_eval_run(
    results: Sequence[EvalCaseResult],
    *,
    mode: str,
    model_label: str,
) -> Dict[str, Any]:
    total = len(results)
    verified_count = sum(1 for r in results if r.passed)
    verifier_only_pass = sum(
        1 for r in results if (not r.verified_artifact and str(r.verifier_verdict).lower() == "pass")
    )
    total_tokens = sum(int(r.tokens) for r in results)
    total_latency_s = round(sum(float(r.latency_s) for r in results), 3)
    total_retries = sum(int(r.retries) for r in results)
    failed_cases = [
        {
            "case_id": r.case_id,
            "failed_step": r.failed_step or "verification",
            "error_code": r.error_code or "unverified_artifact",
            "detail": r.detail,
        }
        for r in results
        if not r.passed
    ]
    return {
        "dataset_version": DATASET_VERSION,
        "mode": str(mode),
        "model_label": str(model_label),
        "ts_epoch": round(time.time(), 2),
        "total_cases": total,
        "verified_completed_count": verified_count,
        "verified_completion_rate": round(verified_count / max(1, total), 4),
        "verifier_only_pass_count": verifier_only_pass,
        "total_tokens": total_tokens,
        "total_latency_s": total_latency_s,
        "total_retries": total_retries,
        "failed_cases": failed_cases,
        "cases": [r.to_dict() for r in results],
    }


def compare_eval_reports(current: Mapping[str, Any], baseline: Mapping[str, Any]) -> Dict[str, Any]:
    cur_rate = float(current.get("verified_completion_rate") or 0.0)
    base_rate = float(baseline.get("verified_completion_rate") or 0.0)
    cur_tok = float(current.get("total_tokens") or 0.0)
    base_tok = float(baseline.get("total_tokens") or 0.0)
    cur_lat = float(current.get("total_latency_s") or 0.0)
    base_lat = float(baseline.get("total_latency_s") or 0.0)

    def _pct_delta(cur: float, base: float) -> float:
        if base <= 0.0:
            return 0.0
        return round(100.0 * (cur - base) / base, 2)

    cur_cases = {str(c.get("case_id")): c for c in (current.get("cases") or []) if isinstance(c, dict)}
    base_cases = {str(c.get("case_id")): c for c in (baseline.get("cases") or []) if isinstance(c, dict)}

    regressions: List[Dict[str, str]] = []
    improvements: List[str] = []
    for cid in sorted(set(cur_cases) | set(base_cases)):
        bp = bool(base_cases.get(cid, {}).get("passed", False))
        cp = bool(cur_cases.get(cid, {}).get("passed", False))
        if bp and not cp:
            regressions.append({
                "case_id": cid,
                "failed_step": str(cur_cases.get(cid, {}).get("failed_step") or ""),
                "error_code": str(cur_cases.get(cid, {}).get("error_code") or ""),
            })
        elif not bp and cp:
            improvements.append(cid)

    return {
        "verified_rate_delta": round(cur_rate - base_rate, 4),
        "tokens_delta_pct": _pct_delta(cur_tok, base_tok),
        "latency_delta_pct": _pct_delta(cur_lat, base_lat),
        "regressions": regressions,
        "improvements": improvements,
    }


def _atomic_write_json(path: Path, payload: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    fd, tmp_name = tempfile.mkstemp(prefix=".eval_", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(raw)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_name, path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def save_eval_report(
    report: Mapping[str, Any],
    out_dir: Path | str,
    *,
    save_as_baseline: bool = False,
) -> Path:
    root = Path(out_dir)
    latest_path = root / "latest.json"
    _atomic_write_json(latest_path, report)
    if save_as_baseline:
        _atomic_write_json(root / "baseline.json", report)
    return latest_path
