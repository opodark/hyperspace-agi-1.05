# SPDX-License-Identifier: Apache-2.0
"""Self-Improvement Memory (SIM) e ExecutionGatingInterlock per HyperSpace.

Prototipo minimale ispirato a:
- Yu et al. (2026), "Self-Improvement Memory Enables Continual Recursive
  Self-Improvement" (arXiv:2611.18856v2, Sez. 3.2-3.3, Appendice D.3 e F.2).

Scopo:
- Conservare la memoria del *processo di ottimizzazione dell'harness*
  (non del singolo task), raggruppando ogni tentativo per root-cause.
- Pre-registrare le predizioni (`predicted`) prima della valutazione e
  calcolare in modo deterministico `fixed` e `missed` dagli esiti osservati.
- Mantenere `aliases`, `carried_from` e provenienza (`domain`, `benchmark`,
  `policy`, `round`) durante transizioni cross-dataset o cross-model.
- Fornire `ExecutionGatingInterlock`: state machine cross-turn a rifiuto
  limitato (`max_rejections`) contro chiusure premature senza evidenza
  di esecuzione, con avviso opzionale feasibility vs optimality.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple


SCHEMA_VERSION = 2

_OPTIMIZATION_FEASIBILITY_PATTERNS: Tuple[re.Pattern[str], ...] = (
    re.compile(
        r"(?:ALL CHECKS PASSED|ASSERTIONS PASSED|CONSTRAINTS? SATISFIED).*?"
        r"(?:score|cost|loss|metric)\s*[:=]\s*[-+]?\d+",
        re.IGNORECASE | re.DOTALL,
    ),
)

_TERMINAL_ERROR_PATTERNS: Tuple[re.Pattern[str], ...] = (
    re.compile(r"\bTraceback \(most recent call last\):"),
    re.compile(r"\bAssertionError\b"),
    re.compile(r"\bHTTP\s+(?:404|500|502|503)\b"),
    re.compile(r"\"route_feasible\"\s*:\s*false", re.IGNORECASE),
    re.compile(r"\bFAILED\b.*?(?:\bpassed\b|\berror\b)", re.IGNORECASE),
)


def _normalize_root_cause(text: str) -> str:
    """Normalizza il testo di una root-cause per il merge deterministico."""
    return " ".join((text or "").strip().lower().split())


def _canonical_sha256(payload: Any) -> str:
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode(
        "utf-8"
    )
    return hashlib.sha256(raw).hexdigest()


@dataclass
class AttemptRecord:
    """Singolo tentativo di modifica dell'harness legato a una root-cause."""

    round: int
    sample: str
    accepted: bool
    what: str
    files: List[str] = field(default_factory=list)
    predicted: List[str] = field(default_factory=list)
    fixed: List[str] = field(default_factory=list)
    missed: List[str] = field(default_factory=list)
    passed: int = 0
    total: int = 0
    domain: str = ""
    benchmark: str = ""
    policy: str = ""
    positive_invariants: List[str] = field(default_factory=list)
    backfilled: bool = False
    evidence_sha256: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "AttemptRecord":
        return cls(
            round=int(data.get("round", 0)),
            sample=str(data.get("sample", "")),
            accepted=bool(data.get("accepted", False)),
            what=str(data.get("what", "")),
            files=list(data.get("files", [])),
            predicted=list(data.get("predicted", [])),
            fixed=list(data.get("fixed", [])),
            missed=list(data.get("missed", [])),
            passed=int(data.get("passed", 0)),
            total=int(data.get("total", 0)),
            domain=str(data.get("domain", "")),
            benchmark=str(data.get("benchmark", "")),
            policy=str(data.get("policy", "")),
            positive_invariants=[str(x) for x in data.get("positive_invariants", []) if str(x).strip()],
            backfilled=bool(data.get("backfilled", False)),
            evidence_sha256=str(data.get("evidence_sha256", "")),
        )


@dataclass
class ProblemEntry:
    """Gruppo di tentativi riferiti alla stessa ipotesi di root-cause."""

    id: str
    name: str
    opened_round: int
    attempts: List[AttemptRecord] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "opened_round": self.opened_round,
            "attempts": [a.to_dict() for a in self.attempts],
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ProblemEntry":
        return cls(
            id=str(data["id"]),
            name=str(data["name"]),
            opened_round=int(data.get("opened_round", 0)),
            attempts=[AttemptRecord.from_dict(a) for a in data.get("attempts", [])],
        )


class SelfImprovementMemory:
    """Ledger JSON di memoria per Continual Recursive Self-Improvement (CRSI)."""

    def __init__(
        self,
        *,
        next_id: int = 1,
        carried_from: Optional[Dict[str, str]] = None,
        aliases: Optional[Dict[str, str]] = None,
        problems: Optional[List[ProblemEntry]] = None,
    ) -> None:
        self.next_id: int = max(1, int(next_id))
        self.carried_from: Optional[Dict[str, str]] = dict(carried_from) if carried_from else None
        self.aliases: Dict[str, str] = dict(aliases) if aliases else {}
        self.problems: List[ProblemEntry] = list(problems) if problems else []

    def _resolve_id(self, problem_id: str) -> str:
        """Segue la catena di alias (es. P6 -> P5) fino all'ID canonico."""
        seen = set()
        current = problem_id
        while current in self.aliases and current not in seen:
            seen.add(current)
            current = self.aliases[current]
        return current

    def get_problem(self, problem_id: str) -> Optional[ProblemEntry]:
        canonical = self._resolve_id(problem_id)
        for entry in self.problems:
            if entry.id == canonical:
                return entry
        return None

    def find_by_root_cause(self, name: str) -> Optional[ProblemEntry]:
        norm = _normalize_root_cause(name)
        if not norm:
            return None
        for entry in self.problems:
            if _normalize_root_cause(entry.name) == norm:
                return entry
        return None

    def open_or_get_problem(self, name: str, opened_round: int, problem_id: Optional[str] = None) -> ProblemEntry:
        """Recupera un problema esistente (per ID o root-cause identica) o ne apre uno nuovo."""
        if problem_id:
            existing_by_id = self.get_problem(problem_id)
            if existing_by_id is not None:
                return existing_by_id

        existing_by_name = self.find_by_root_cause(name)
        if existing_by_name is not None:
            return existing_by_name

        new_id = f"P{self.next_id}"
        self.next_id += 1
        entry = ProblemEntry(id=new_id, name=name.strip(), opened_round=int(opened_round))
        self.problems.append(entry)
        return entry

    def merge_identical_problems(self) -> List[Tuple[str, str]]:
        """Unisce deterministicamente le entry con root-cause identica preservando la storia."""
        by_norm: Dict[str, ProblemEntry] = {}
        kept: List[ProblemEntry] = []
        merged_pairs: List[Tuple[str, str]] = []

        for entry in self.problems:
            norm = _normalize_root_cause(entry.name)
            if norm and norm in by_norm:
                target = by_norm[norm]
                target.opened_round = min(target.opened_round, entry.opened_round)
                target.attempts.extend(entry.attempts)
                self.aliases[entry.id] = target.id
                merged_pairs.append((entry.id, target.id))
            else:
                if norm:
                    by_norm[norm] = entry
                kept.append(entry)

        self.problems = kept
        return merged_pairs

    def record_attempt(
        self,
        *,
        root_cause: str,
        round_num: int,
        sample: str,
        accepted: bool,
        what: str,
        files: Sequence[str],
        predicted: Sequence[str],
        observed_outcomes: Mapping[str, bool],
        passed: int,
        total: int,
        domain: str = "",
        benchmark: str = "",
        policy: str = "",
        positive_invariants: Sequence[str] = (),
        problem_id: Optional[str] = None,
        backfilled: bool = False,
    ) -> Tuple[ProblemEntry, AttemptRecord]:
        """Registra un tentativo calcolando `fixed` e `missed` dagli esiti reali.

        Nota: in linea con arXiv:2611.18856v2 §3.2, `accepted=True` viene registrato
        anche quando alcuni task predetti non vengono risolti (`missed` non vuoto),
        così le iterazioni successive vedono sia i successi che le predizioni irrisolte.
        """
        entry = self.open_or_get_problem(root_cause, opened_round=round_num, problem_id=problem_id)

        pred_list = list(dict.fromkeys(str(t) for t in predicted if str(t).strip()))
        pos_list = list(dict.fromkeys(str(x).strip() for x in positive_invariants if str(x).strip()))
        fixed = [t for t in pred_list if bool(observed_outcomes.get(t, False))]
        missed = [t for t in pred_list if not bool(observed_outcomes.get(t, False))]

        digest_source = {
            "problem_id": entry.id,
            "round": int(round_num),
            "sample": str(sample),
            "accepted": bool(accepted),
            "what": str(what),
            "files": sorted(str(f) for f in files),
            "predicted": pred_list,
            "fixed": fixed,
            "missed": missed,
            "passed": int(passed),
            "total": int(total),
            "domain": str(domain),
            "benchmark": str(benchmark),
            "policy": str(policy),
        }
        if pos_list:
            digest_source["positive_invariants"] = pos_list

        attempt = AttemptRecord(
            round=int(round_num),
            sample=str(sample),
            accepted=bool(accepted),
            what=str(what),
            files=[str(f) for f in files],
            predicted=pred_list,
            fixed=fixed,
            missed=missed,
            passed=int(passed),
            total=int(total),
            domain=str(domain),
            benchmark=str(benchmark),
            policy=str(policy),
            positive_invariants=pos_list,
            backfilled=bool(backfilled),
            evidence_sha256=_canonical_sha256(digest_source),
        )
        entry.attempts.append(attempt)
        return entry, attempt

    def carry_over(self, *, source_run: str, source_domain: str, target_run: str) -> "SelfImprovementMemory":
        """Crea una copia pronta per una nuova run target preservando tutta la storia."""
        cloned_problems = [ProblemEntry.from_dict(p.to_dict()) for p in self.problems]
        return SelfImprovementMemory(
            next_id=self.next_id,
            carried_from={
                "arm": str(source_run),
                "domain": str(source_domain),
                "into": str(target_run),
            },
            aliases=dict(self.aliases),
            problems=cloned_problems,
        )

    def stats(self) -> Dict[str, int]:
        attempts = [a for p in self.problems for a in p.attempts]
        return {
            "problems": len(self.problems),
            "attempts": len(attempts),
            "accepted": sum(1 for a in attempts if a.accepted),
            "predicted_total": sum(len(a.predicted) for a in attempts),
            "fixed_total": sum(len(a.fixed) for a in attempts),
            "missed_total": sum(len(a.missed) for a in attempts),
            "aliases": len(self.aliases),
        }

    def render_for_prompt(self, *, problem_only: bool = False) -> str:
        """Formatta l'intero record SIM per il prompt del proposer/selector (senza troncamenti)."""
        lines: List[str] = ["## Self-Improvement Memory (SIM)"]
        if self.carried_from:
            lines.append(
                f"Carried from `{self.carried_from.get('arm', '')}` "
                f"({self.carried_from.get('domain', '')}) into `{self.carried_from.get('into', '')}`."
            )
        if not self.problems:
            lines.append("(empty)")
            return "\n".join(lines)

        for p in self.problems:
            lines.append(f"\n### {p.id} (opened round {p.opened_round}): {p.name}")
            if problem_only:
                continue
            for a in p.attempts:
                status = "ACCEPTED" if a.accepted else "REJECTED"
                prov = ", ".join(x for x in (a.domain, a.benchmark, a.policy) if x) or "unspecified"
                files_str = ", ".join(a.files) if a.files else "-"
                lines.append(
                    f"- r{a.round} [{a.sample}] {status} ({prov}) | "
                    f"score {a.passed}/{a.total} | files: {files_str}"
                )
                lines.append(f"  what: {a.what}")
                if a.predicted:
                    lines.append(
                        f"  predicted: {a.predicted} -> fixed: {a.fixed} | missed: {a.missed}"
                    )
                if a.positive_invariants:
                    lines.append(f"  preserve: {'; '.join(a.positive_invariants)}")
        return "\n".join(lines)

    def to_dict(self) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "schema_version": SCHEMA_VERSION,
            "next_id": self.next_id,
            "carried_from": self.carried_from,
            "aliases": self.aliases,
            "problems": [p.to_dict() for p in self.problems],
        }
        return payload

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "SelfImprovementMemory":
        problems = [ProblemEntry.from_dict(p) for p in data.get("problems", [])]
        max_num = 0
        for p in problems:
            m = re.match(r"^P(\d+)$", p.id)
            if m:
                max_num = max(max_num, int(m.group(1)))
        next_id = max(int(data.get("next_id", 1)), max_num + 1)
        return cls(
            next_id=next_id,
            carried_from=data.get("carried_from"),
            aliases=dict(data.get("aliases", {})),
            problems=problems,
        )

    def save(self, path: Path | str) -> Path:
        """Scrittura atomica su disco tramite file temporaneo + os.replace."""
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        raw = json.dumps(self.to_dict(), indent=2, ensure_ascii=False) + "\n"
        fd, tmp_name = tempfile.mkstemp(prefix=".sim_", suffix=".tmp", dir=str(target.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(raw)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp_name, target)
        except Exception:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)
            raise
        return target

    @classmethod
    def load(cls, path: Path | str) -> "SelfImprovementMemory":
        target = Path(path)
        data = json.loads(target.read_text(encoding="utf-8"))
        return cls.from_dict(data)

    def import_harness2_library(
        self,
        library_root: Path | str,
        *,
        domain: str = "harness2",
        benchmark: str = "",
        policy: str = "harness2",
        round_start: int = 1,
    ) -> List[Tuple[ProblemEntry, AttemptRecord]]:
        """Importa in modo idempotente le `EXPERIENCE.md` di google-research/harness2.

        Supporta sia una singola cartella di dominio (es. `.../k2/agg/accounting`)
        sia una radice `library/` contenente più mode/domini (`rglob("EXPERIENCE.md")`).
        Salta automaticamente gli attempt già importati con lo stesso `evidence_sha256`.
        """
        root = Path(library_root)
        if not root.is_dir():
            return []

        existing_hashes = {a.evidence_sha256 for p in self.problems for a in p.attempts if a.evidence_sha256}
        imported: List[Tuple[ProblemEntry, AttemptRecord]] = []
        exp_files = sorted(root.rglob("EXPERIENCE.md"))

        for idx, exp_path in enumerate(exp_files):
            parsed = parse_harness2_experience(
                exp_path.read_text(encoding="utf-8", errors="replace"),
                fallback_task=exp_path.parent.name,
            )
            task_id = parsed["task_id"] or exp_path.parent.name
            rel_parts = exp_path.relative_to(root).parts
            inferred_domain = "/".join(rel_parts[:-3]) if len(rel_parts) >= 4 else domain
            inferred_bench = benchmark or (rel_parts[-4] if len(rel_parts) >= 4 else "")

            root_cause = parsed["cue"] or parsed["component"] or f"harness2:{task_id}"
            verdict_ok = parsed["verdict"].lower() in {"helped", "improved", "pass", "passed", "accepted"}
            what_parts = []
            if parsed["change"]:
                what_parts.append(parsed["change"])
            if parsed["lesson"]:
                what_parts.append(f"lesson: {parsed['lesson']}")
            if parsed["observed"]:
                what_parts.append(f"observed: {parsed['observed']}")
            what = " | ".join(what_parts) or parsed["why"] or f"Harness2 adopted {parsed['adopted']}"
            sample = parsed["adopted"] or f"h2-{idx + 1}"
            files = [parsed["component"]] if parsed["component"] else []
            round_num = int(round_start) + idx

            entry_cand = self.find_by_root_cause(root_cause)
            cand_id = entry_cand.id if entry_cand else f"P{self.next_id}"
            pred_list = [task_id]
            fixed = pred_list if verdict_ok else []
            missed = [] if verdict_ok else pred_list
            digest = _canonical_sha256(
                {
                    "problem_id": cand_id,
                    "round": round_num,
                    "sample": sample,
                    "accepted": verdict_ok,
                    "what": what,
                    "files": sorted(files),
                    "predicted": pred_list,
                    "fixed": fixed,
                    "missed": missed,
                    "passed": 1 if verdict_ok else 0,
                    "total": 1,
                    "domain": inferred_domain,
                    "benchmark": inferred_bench,
                    "policy": policy,
                }
            )
            if digest in existing_hashes:
                continue

            entry, attempt = self.record_attempt(
                root_cause=root_cause,
                round_num=round_num,
                sample=sample,
                accepted=verdict_ok,
                what=what,
                files=files,
                predicted=pred_list,
                observed_outcomes={task_id: verdict_ok},
                passed=1 if verdict_ok else 0,
                total=1,
                domain=inferred_domain,
                benchmark=inferred_bench,
                policy=policy,
                backfilled=True,
            )
            existing_hashes.add(attempt.evidence_sha256)
            imported.append((entry, attempt))

        return imported


def parse_harness2_experience(md_text: str, *, fallback_task: str = "") -> Dict[str, str]:
    """Estrae i campi strutturati da un file `EXPERIENCE.md` di Harness²."""
    out: Dict[str, str] = {
        "task_id": fallback_task,
        "adopted": "",
        "why": "",
        "component": "",
        "change": "",
        "observed": "",
        "verdict": "",
        "cue": "",
        "lesson": "",
        "evidence": "",
        "confidence": "",
    }
    section = ""
    why_lines: List[str] = []

    for raw_line in (md_text or "").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("# ") and not line.startswith("## "):
            out["task_id"] = line[2:].strip()
            continue
        if line.startswith("## "):
            section = line[3:].strip().lower()
            continue
        if line.startswith("- adopted:"):
            m = re.search(r"`([^`]+)`", line)
            out["adopted"] = m.group(1).strip() if m else line.split(":", 1)[1].strip()
            continue
        if section == "why this was chosen":
            why_lines.append(line)
            continue
        m_kv = re.match(r"^(?:-\s*\*\*([a-z_ ]+)\*\*|([a-z_ ]+))\s*:\s*(.+)$", line, re.IGNORECASE)
        if m_kv:
            key = (m_kv.group(1) or m_kv.group(2)).strip().lower()
            val = m_kv.group(3).strip()
            if key in out:
                out[key] = val

    out["why"] = " ".join(why_lines).strip()
    return out


class ExecutionGatingInterlock:
    """State machine cross-turn contro la chiusura prematura di task/missioni.

    Ispirata a Appendix F.2.1-F.2.2 di arXiv:2611.18856v2:
    - Limita i rifiuti consecutivi (`max_rejections`) per non bloccare mai un task finito.
    - Intercetta: errori terminali visibili, turni con errore di parse non seguiti da
      esecuzione reale, blocchi troncati/scartati, chiusure con <= 1 comando eseguito.
    - Espone `detect_optimization_feasibility_notice()` per distinguere feasibility
      da optimality quando l'output stampa check verdi insieme a una metrica numerica.
    """

    def __init__(self, max_rejections: int = 3) -> None:
        self.max_rejections = max(1, int(max_rejections))
        self.consecutive_rejections = 0
        self.total_executed = 0
        self.last_turn_had_error = False
        self.last_turn_discarded = False

    def record_turn(
        self,
        *,
        executed_commands: int,
        had_parse_error: bool = False,
        had_discarded_output: bool = False,
    ) -> None:
        count = max(0, int(executed_commands))
        self.total_executed += count
        self.last_turn_had_error = bool(had_parse_error)
        self.last_turn_discarded = bool(had_discarded_output)
        if count > 0 and not had_parse_error:
            self.consecutive_rejections = 0

    @staticmethod
    def detect_terminal_error(output: str) -> bool:
        tail = (output or "")[-4000:]
        return any(p.search(tail) for p in _TERMINAL_ERROR_PATTERNS)

    @staticmethod
    def detect_optimization_feasibility_notice(output: str) -> Optional[str]:
        tail = (output or "")[-4000:]
        if any(p.search(tail) for p in _OPTIMIZATION_FEASIBILITY_PATTERNS):
            return (
                "[ExecutionGatingInterlock NOTICE]: passing constraint checks only "
                "proves FEASIBILITY, NOT OPTIMALITY. Compare the current score "
                "against an achievable bound before declaring completion."
            )
        return None

    def _reject(self, code: str, reason: str) -> Tuple[bool, str]:
        self.consecutive_rejections += 1
        return True, f"[{code}] {reason}"

    def check_completion_attempt(
        self,
        *,
        commands_in_turn: int,
        output: str,
        pending: bool = False,
    ) -> Tuple[bool, str]:
        """Restituisce `(blocked, reason)`. Non blocca mai oltre `max_rejections`."""
        if self.consecutive_rejections >= self.max_rejections:
            return False, ""

        if self.detect_terminal_error(output):
            return self._reject(
                "CASE_0_TERMINAL_ERROR",
                "Visible terminal error/infeasibility detected in output.",
            )

        if pending:
            return False, ""

        ran = int(commands_in_turn) > 0
        if self.last_turn_had_error and not ran:
            return self._reject(
                "CASE_A_PREV_PARSE_ERROR",
                "Previous turn had a parse error and no command executed since.",
            )
        if self.last_turn_discarded and not ran:
            return self._reject(
                "CASE_B_DISCARDED_BLOCK",
                "Previous output was truncated/discarded with no subsequent execution.",
            )
        if self.total_executed <= 1 and not ran:
            return self._reject(
                "CASE_C_TRIVIAL_EXECUTION",
                "Completion requested after <= 1 executed command without verification.",
            )
        return False, ""
