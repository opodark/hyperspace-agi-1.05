# SPDX-License-Identifier: Apache-2.0
"""Bridge leggero per `pdfcraft-cli` (storytold/pdfcraft, MIT OR Apache-2.0).

Fornisce un'interfaccia JSON tipizzata e confinata a directory (`--root`) per:
- verificare disponibilità e versione del binario `pdfcraft-cli`;
- ispezionare struttura/metadati di un PDF (`info`);
- estrarre il testo in ordine di lettura (`text`);
- eseguire `pdfcraft-cli run --script ... --root ... --report` per merge/split/edit;
- fornire un **gate PDF indipendente dal modello** per Mission Control
  (`verify_pdf_artifact`), che controlla file esistente, magic bytes `%PDF-`,
  struttura leggibile e testo/keyword minime.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence


DEFAULT_CLI_PATHS: tuple[str, ...] = (
    os.path.expanduser("~/.local/bin/pdfcraft-cli"),
    os.path.expanduser("~/.local/share/hyperspace-tools/pdfcraft/pdfcraft-cli"),
    "/opt/homebrew/bin/pdfcraft-cli",
    "/usr/local/bin/pdfcraft-cli",
)


def find_pdfcraft_cli(explicit_path: Optional[str] = None) -> Optional[str]:
    """Individua l'eseguibile `pdfcraft-cli` nel sistema o nella cartella strumenti."""
    candidates: List[str] = []
    if explicit_path:
        candidates.append(explicit_path)
    env_bin = os.getenv("PDFCRAFT_CLI_BIN", "").strip()
    if env_bin:
        candidates.append(env_bin)
    found_path = shutil.which("pdfcraft-cli")
    if found_path:
        candidates.append(found_path)
    candidates.extend(DEFAULT_CLI_PATHS)

    for candidate in candidates:
        p = Path(candidate)
        if p.is_file() and os.access(p, os.X_OK):
            return str(p)
    return None


class PdfCraftBridge:
    """Wrapper fail-safe e sandboxed intorno a `pdfcraft-cli`."""

    def __init__(self, cli_path: Optional[str] = None, timeout_s: float = 30.0) -> None:
        self.cli_path = find_pdfcraft_cli(cli_path)
        self.timeout_s = float(timeout_s)

    def is_available(self) -> bool:
        return self.cli_path is not None

    def _run(self, args: Sequence[str], timeout_s: Optional[float] = None) -> subprocess.CompletedProcess[str]:
        if not self.cli_path:
            raise FileNotFoundError("pdfcraft-cli non trovato")
        return subprocess.run(
            [self.cli_path, *args],
            capture_output=True,
            text=True,
            timeout=timeout_s or self.timeout_s,
            check=False,
        )

    def version(self) -> Dict[str, Any]:
        if not self.cli_path:
            return {"available": False, "error": "pdfcraft-cli non installato"}
        proc = self._run(["--version"])
        return {
            "available": proc.returncode == 0,
            "path": self.cli_path,
            "version": (proc.stdout or proc.stderr).strip(),
            "exit_code": proc.returncode,
        }

    def info(self, pdf_path: Path | str) -> Dict[str, Any]:
        """Restituisce la struttura del PDF come JSON via `pdfcraft-cli info`."""
        target = Path(pdf_path)
        if not target.is_file():
            return {"ok": False, "error_code": "file_missing", "error": f"File non trovato: {target}"}
        if not self.cli_path:
            return {"ok": False, "error_code": "tool_unavailable", "error": "pdfcraft-cli non installato"}
        proc = self._run(["info", str(target)])
        if proc.returncode != 0:
            return {
                "ok": False,
                "error_code": "pdf_invalid",
                "error": (proc.stderr or proc.stdout).strip()[:400],
            }
        try:
            data = json.loads(proc.stdout)
        except json.JSONDecodeError:
            data = {"raw": proc.stdout.strip()}
        return {"ok": True, "info": data}

    def extract_text(self, pdf_path: Path | str, page: Optional[int] = None) -> Dict[str, Any]:
        """Estrae il testo in ordine di lettura (`--page` 1-indexed opzionale)."""
        target = Path(pdf_path)
        if not target.is_file():
            return {"ok": False, "error_code": "file_missing", "error": f"File non trovato: {target}"}
        if not self.cli_path:
            return {"ok": False, "error_code": "tool_unavailable", "error": "pdfcraft-cli non installato"}
        args = ["text", str(target)]
        if page is not None:
            args.extend(["--page", str(int(page))])
        proc = self._run(args)
        if proc.returncode != 0:
            return {
                "ok": False,
                "error_code": "pdf_text_failed",
                "error": (proc.stderr or proc.stdout).strip()[:400],
            }
        return {"ok": True, "text": proc.stdout}

    def run_script(
        self,
        script_path: Path | str,
        *,
        root_dir: Path | str,
        report: bool = True,
    ) -> Dict[str, Any]:
        """Esegue uno script JSON confinando tutte le letture/scritture a `root_dir` (`--root`)."""
        if not self.cli_path:
            return {"ok": False, "error_code": "tool_unavailable", "error": "pdfcraft-cli non installato"}
        script = Path(script_path)
        root = Path(root_dir).resolve()
        if not script.is_file():
            return {"ok": False, "error_code": "file_missing", "error": f"Script non trovato: {script}"}
        if not root.is_dir():
            return {"ok": False, "error_code": "path_denied", "error": f"Root dir non valida: {root}"}
        args = ["run", "--script", str(script), "--root", str(root)]
        if report:
            args.append("--report")
        proc = self._run(args)
        if proc.returncode != 0:
            return {
                "ok": False,
                "error_code": "script_failed",
                "error": (proc.stderr or proc.stdout).strip()[:400],
                "exit_code": proc.returncode,
            }
        try:
            payload = json.loads(proc.stdout)
        except json.JSONDecodeError:
            payload = {"raw": proc.stdout.strip()}
        return {"ok": True, "report": payload}

    def verify_pdf_artifact(
        self,
        pdf_path: Path | str,
        *,
        min_bytes: int = 64,
        required_terms: Optional[Sequence[str]] = None,
    ) -> Dict[str, Any]:
        """Gate PDF indipendente dal modello: esistenza, firma `%PDF-`, struttura e testo."""
        target = Path(pdf_path)
        if not target.is_file():
            return {"verified": False, "error_code": "file_missing", "reason": f"PDF mancante: {target}"}

        size = target.stat().st_size
        if size < int(min_bytes):
            return {"verified": False, "error_code": "pdf_too_small", "reason": f"PDF troppo piccolo ({size} B)"}

        with target.open("rb") as fh:
            header = fh.read(5)
        if header != b"%PDF-":
            return {"verified": False, "error_code": "bad_signature", "reason": "Header %PDF- mancante"}

        result: Dict[str, Any] = {
            "verified": True,
            "path": str(target),
            "size_bytes": size,
            "pdfcraft_used": False,
        }

        if not self.cli_path:
            if required_terms:
                return {
                    **result,
                    "verified": False,
                    "error_code": "tool_unavailable",
                    "reason": "pdfcraft-cli assente: impossibile verificare required_terms",
                }
            return result

        info_res = self.info(target)
        if not info_res.get("ok"):
            return {
                "verified": False,
                "error_code": info_res.get("error_code", "pdf_invalid"),
                "reason": info_res.get("error", "Struttura PDF non valida"),
            }
        result["pdfcraft_used"] = True
        result["info"] = info_res.get("info")

        if required_terms:
            text_res = self.extract_text(target)
            if not text_res.get("ok"):
                return {
                    "verified": False,
                    "error_code": text_res.get("error_code", "pdf_text_failed"),
                    "reason": text_res.get("error", "Estrazione testo fallita"),
                }
            haystack = text_res.get("text", "").lower()
            missing = [t for t in required_terms if t.lower() not in haystack]
            if missing:
                return {
                    **result,
                    "verified": False,
                    "error_code": "verification_failed",
                    "reason": f"Termini richiesti assenti: {missing}",
                    "missing_terms": missing,
                }

        return result
