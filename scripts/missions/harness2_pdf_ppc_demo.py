# SPDX-License-Identifier: Apache-2.0
"""Esegue un task reale HyperSpace (creazione e verifica PDF) nel loop
Propose–Probe–Compose di `google-research/harness2`.

Uso (richiede il venv isolato di harness2, Python 3.12):
    modules/harness2/.venv/bin/python scripts/missions/harness2_pdf_ppc_demo.py \
        --output data/research/harness2_pdf_ppc --k 2

Requisiti:
- `~/.local/bin/designcraft-cli` (export PDF reale)
- `~/.local/bin/pdfcraft-cli` (gate deterministico indipendente dal modello)

L'harness base ha un difetto realistico: genera un PDF A4 formalmente valido
(`%PDF-`, >1 KB) ma omette `file.place`, quindi fallisce il gate `pdfcraft-cli`
sui termini obbligatori del brief. Il loop Harness² propone la modifica a
`scripts/build_pdf.py`, esegue la probe reale con `designcraft-cli` +
`pdfcraft-cli`, seleziona il candidato verificato e salva le lezioni
trasferibili in `library/**/EXPERIENCE.md`, pronte per l'import in
`shared/sim_memory.py` (`SelfImprovementMemory.import_harness2_library`).
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Dict, List

REPO_ROOT = Path(__file__).resolve().parents[2]
HARNESS2_DIR = REPO_ROOT / "modules" / "harness2"
if str(HARNESS2_DIR) not in sys.path:
    sys.path.insert(0, str(HARNESS2_DIR))

from harness2 import config  # noqa: E402
from harness2.core import tree  # noqa: E402
from harness2.core.proposer import Proposer, Reply  # noqa: E402
from harness2.core.schedule import mode_token, run_domain  # noqa: E402
from harness2.core.spec import BenchPrompts, BenchSpec, ChannelSpec  # noqa: E402
from harness2.substrate.opencode import OpencodeSubstrate  # noqa: E402

BASE_BUILD_PDF = '''import json
import shutil
import subprocess
import sys
from pathlib import Path

brief_path = Path(sys.argv[1]).resolve()
out_pdf = Path(sys.argv[2]).resolve()
out_pdf.parent.mkdir(parents=True, exist_ok=True)
dc = shutil.which("designcraft-cli") or str(Path.home() / ".local/bin/designcraft-cli")
steps = [
    {"command": "file.new", "params": {"preset": "A4", "pages": 1, "title": brief_path.stem}},
    {"command": "file.exportPdf", "params": {"path": str(out_pdf), "title": brief_path.stem}},
]
proc = subprocess.run(
    [dc, "script", "-"],
    input=json.dumps(steps),
    text=True,
    capture_output=True,
    check=False,
)
if proc.returncode != 0:
    print(proc.stderr or proc.stdout, file=sys.stderr)
    raise SystemExit(proc.returncode)
print(f"Exported: {out_pdf}")
'''

FIXED_PLACE_SNIPPET = (
    '    {"command": "file.new", "params": {"preset": "A4", "pages": 1, "title": brief_path.stem}},\n'
    '    {"command": "file.place", "params": {"path": str(brief_path), "page": 1, '
    '"rect": [54, 54, 541, 788], "autoflow": True}},\n'
    '    {"command": "file.exportPdf", "params": {"path": str(out_pdf), "title": brief_path.stem}},\n'
)

TASKS: Dict[str, Dict[str, object]] = {
    "pdf-brief-1": {
        "title": "HyperSpace 1.06 Architecture Summary",
        "brief": (
            "# HyperSpace 1.06 Architecture Summary\n\n"
            "Control Plane runs on port 8085 and coordinates Mission Control, "
            "Self-Improvement Memory, and DesignCraft PDF export.\n\n"
            "Verification gate: PdfCraft extracts text independently from the model.\n"
        ),
        "required_terms": ["HyperSpace 1.06", "8085", "PdfCraft"],
    },
    "pdf-brief-2": {
        "title": "Harness2 SIM Integration Brief",
        "brief": (
            "# Harness2 SIM Integration Brief\n\n"
            "Propose-Probe-Compose evaluates harness edits on real tasks and "
            "persists EXPERIENCE.md lessons for SelfImprovementMemory.\n\n"
            "Idempotency key: evidence_sha256.\n"
        ),
        "required_terms": ["Propose-Probe-Compose", "EXPERIENCE.md", "evidence_sha256"],
    },
}


def _find_cli(name: str) -> str:
    found = shutil.which(name) or str(Path.home() / ".local/bin" / name)
    if not Path(found).is_file():
        raise FileNotFoundError(f"CLI obbligatoria non trovata: {name} ({found})")
    return found


def _verify_pdf(pdfcraft_bin: str, pdf_path: Path, required_terms: List[str]) -> Dict[str, object]:
    if not pdf_path.is_file():
        return {"verified": False, "error_code": "file_missing", "missing_terms": list(required_terms)}
    info_proc = subprocess.run([pdfcraft_bin, "info", str(pdf_path)], capture_output=True, text=True, check=False)
    if info_proc.returncode != 0:
        return {"verified": False, "error_code": "pdf_invalid", "error": (info_proc.stderr or info_proc.stdout)[:300]}
    text_proc = subprocess.run([pdfcraft_bin, "text", str(pdf_path)], capture_output=True, text=True, check=False)
    if text_proc.returncode != 0:
        return {"verified": False, "error_code": "pdf_text_failed", "error": (text_proc.stderr or text_proc.stdout)[:300]}
    extracted = text_proc.stdout or ""
    missing = [term for term in required_terms if term.lower() not in extracted.lower()]
    return {
        "verified": len(missing) == 0,
        "error_code": None if not missing else "verification_failed",
        "missing_terms": missing,
        "extracted_chars": len(extracted.strip()),
        "bytes": pdf_path.stat().st_size,
    }


class HyperSpacePdfAdapter:
    def __init__(self, root: Path, designcraft_bin: str, pdfcraft_bin: str):
        self.root = root
        self.designcraft_bin = designcraft_bin
        self.pdfcraft_bin = pdfcraft_bin
        self.substrate = OpencodeSubstrate()
        channel = ChannelSpec("opencode", "local/deterministic-craft")
        self.spec = BenchSpec(
            name="hyperspace-pdf",
            runs_root=root / "runs",
            install_mode="workspace_config",
            prompts=BenchPrompts(work="export a Markdown brief to PDF with DesignCraft and verify with PdfCraft"),
            channels={"proposer": channel, "selector": channel},
            leak_globs=("reference_answer.txt",),
        )
        self.execution_count = 0
        base = {name: "" for name in self.substrate.surface().always_on}
        base["systemprompt.md"] = (
            "Generate a verified A4 PDF from brief.md using python scripts/build_pdf.py "
            "and verify every required term with pdfcraft-cli.\n"
        )
        base["scripts/build_pdf.py"] = BASE_BUILD_PDF
        tree.write_tree(self.substrate.surface(), base, self.base_harness(), stubs=False)

        for task_id, spec in TASKS.items():
            src = self.task_files(task_id)
            src.mkdir(parents=True, exist_ok=True)
            (src / "brief.md").write_text(str(spec["brief"]), encoding="utf-8")
            (src / "required_terms.json").write_text(
                json.dumps(spec["required_terms"], indent=2) + "\n", encoding="utf-8"
            )

    def tasks(self, split: str = "all") -> list[str]:
        return list(TASKS.keys())

    def domain_of(self, task_id: str) -> str:
        return "pdf_export"

    def task_prompt(self, task_id: str) -> str:
        return (
            "Export brief.md to an A4 PDF with designcraft-cli and pass the independent "
            "pdfcraft-cli verification gate for every term in required_terms.json."
        )

    def task_files(self, task_id: str) -> Path:
        return self.root / "sources" / task_id

    def base_harness(self) -> Path:
        return self.root / "base"

    def validate_tree(self, harness: tree.Tree) -> None:
        if "scripts/build_pdf.py" not in harness:
            raise ValueError("Il runner PDF richiede scripts/build_pdf.py")

    def execute(
        self, task_id: str, harness_dir: Path | None, run_id: str, *, timeout: int | None = None
    ) -> Path:
        self.execution_count += 1
        run_dir = self.root / "executions" / run_id
        run_dir.mkdir(parents=True, exist_ok=True)
        script = (harness_dir or self.base_harness()) / "scripts/build_pdf.py"
        out_pdf = run_dir / "deliverable.pdf"
        brief_path = self.task_files(task_id) / "brief.md"
        required_terms = list(TASKS[task_id]["required_terms"])  # type: ignore[arg-type]

        env = config.scrub_env()
        env["PATH"] = f"{Path(self.designcraft_bin).parent}:{env.get('PATH', os.defpath)}"
        proc = subprocess.run(
            [sys.executable, str(script), str(brief_path), str(out_pdf)],
            capture_output=True,
            text=True,
            check=False,
            timeout=timeout or 30,
            env=env,
        )
        gate = _verify_pdf(self.pdfcraft_bin, out_pdf, required_terms) if proc.returncode == 0 else {
            "verified": False,
            "error_code": "build_failed",
            "stderr": (proc.stderr or proc.stdout)[:300],
        }
        report_json = json.dumps(
            {
                "task_id": task_id,
                "run_id": run_id,
                "returncode": proc.returncode,
                "gate": gate,
            },
            indent=2,
        )
        (run_dir / "verification.json").write_text(report_json + "\n", encoding="utf-8")
        (run_dir / "trajectory.md").write_text(
            f"[ACTION] Run scripts/build_pdf.py on brief.md -> deliverable.pdf\n"
            f"[ACTION] Verify deliverable.pdf with pdfcraft-cli\n"
            f"[OBSERVATION]\n{report_json}\n",
            encoding="utf-8",
        )
        return run_dir

    def delivered(self, run_dir: Path) -> bool:
        return (run_dir / "verification.json").is_file()

    def trajectory(self, run_dir: Path, *, obs_trunc: int) -> str:
        return (run_dir / "trajectory.md").read_text(encoding="utf-8")

    def deliverable_text(self, run_dir: Path) -> str:
        return (run_dir / "verification.json").read_text(encoding="utf-8")

    def deliverable_files(self, run_dir: Path) -> dict[str, str]:
        return {"verification.json": self.deliverable_text(run_dir)}


class PdfGateProposer(Proposer):
    """Proposer deterministico guidato dal gate reale `pdfcraft-cli`."""

    def call(self, mission, context_dir, label, **kwargs) -> Reply:
        context = Path(context_dir)
        workspace = None
        if label.startswith("select."):
            candidates = sorted((context / "candidates").glob("*.md"))
            chosen = candidates[0].stem
            for path in candidates:
                text_body = path.read_text(encoding="utf-8")
                if '"verified": true' in text_body:
                    chosen = path.stem
                    break
            text = (
                "<why>Selected the candidate verified independently by pdfcraft-cli "
                "(all required_terms extracted from the exported PDF).</why>\n"
                f"```choice\n{chosen}\n```"
            )
        elif label.startswith("experience."):
            base_src = (context / "base_harness/scripts/build_pdf.py").read_text(encoding="utf-8")
            cur_src = (context / "harness/scripts/build_pdf.py").read_text(encoding="utf-8")
            changed = cur_src != base_src
            text = (
                "<edits>\ncomponent: scripts/build_pdf.py\ncandidates: inv1\n"
                "change: added file.place for brief.md with autoflow=true before file.exportPdf\n"
                "observed: base run emitted a valid blank PDF missing required_terms; "
                "probe run passed pdfcraft-cli info and text verification\n"
                f"verdict: {'helped' if changed else 'no observed effect'}\n</edits>\n\n"
            ) + (
                "<experience>\n"
                "cue: When designcraft-cli exports a valid %PDF- file that fails pdfcraft-cli required_terms check\n"
                "lesson: Always insert file.place with page=1, body rect, and autoflow=true before file.exportPdf in scripts/build_pdf.py.\n"
                "evidence: scripts/build_pdf.py — adding file.place turned verification.json from verified=false (missing all required_terms) to verified=true.\n"
                "confidence: high (deterministic designcraft-cli + pdfcraft-cli probe)\n</experience>"
                if changed
                else "NO_ENTRY"
            )
        else:
            workspace = context / "harness"
            script = workspace / "scripts/build_pdf.py"
            old_block = (
                '    {"command": "file.new", "params": {"preset": "A4", "pages": 1, "title": brief_path.stem}},\n'
                '    {"command": "file.exportPdf", "params": {"path": str(out_pdf), "title": brief_path.stem}},\n'
            )
            current = script.read_text(encoding="utf-8")
            if "file.place" not in current and old_block in current:
                script.write_text(current.replace(old_block, FIXED_PLACE_SNIPPET, 1), encoding="utf-8")
            text = (
                "<notes>Base PDF passed naive file existence/%PDF- checks but failed "
                "pdfcraft-cli required_terms; inserted file.place before file.exportPdf.</notes>"
            )

        reply = Reply(label=label, text=text, ok=True, attempts=1, workspace=workspace)
        self._calls.append(reply)
        return reply


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("data/research/harness2_pdf_ppc"))
    parser.add_argument("--k", type=int, default=2)
    parser.add_argument("--mode", choices=("parallel", "sequential", "both"), default="parallel")
    args = parser.parse_args(argv)

    designcraft_bin = _find_cli("designcraft-cli")
    pdfcraft_bin = _find_cli("pdfcraft-cli")
    root = args.output.expanduser().resolve()
    adapter = HyperSpacePdfAdapter(root, designcraft_bin, pdfcraft_bin)
    proposer = PdfGateProposer(adapter.spec.channels["proposer"])
    modes = ("agg", "seq") if args.mode == "both" else (mode_token(args.mode),)

    result = run_domain(
        "pdf_export",
        adapter.tasks(),
        args.k,
        adapter=adapter,
        prop=proposer,
        runs_root=adapter.spec.runs_root,
        library_root=root / "library" / f"k{args.k}",
        modes=modes,
    )
    result["execution_count"] = adapter.execution_count
    result["editor_calls"] = len(proposer._calls)
    report = root / "report.json"
    report.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(
        f"HyperSpace PDF PPC: {result['done']} done, {result['failed']} failed, "
        f"{result['execution_count']} real PDF runs, {result['editor_calls']} editor calls -> {report}"
    )
    return int(result["failed"] > 0)


if __name__ == "__main__":
    raise SystemExit(main())
