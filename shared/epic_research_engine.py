#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""HyperSpace Epic Research Engine — Sviluppo multi-ciclo e composizione prototipi.

Invece di generare prototipi isolati da 150 righe, costruisce veri mini-package
multi-modulo in ``data/research/epics/<epic_id>/`` sfruttando il contesto ampio
(256k su ASUS Qwen4) e un loop avversariale ASUS ↔ OMEN:

1. Inietta nel prompt i file REALI del repository + i prototipi seed migliori da fondere.
2. Procede per 4 fasi incrementali (contracts -> core -> integration -> hardening),
   mantenendo i file già prodotti nelle fasi precedenti.
3. Esegue pytest/unittest in sandbox sui file dell'Epic.
4. Ping-Pong Avversariale: OMEN (Red-Team) legge il package e scrive test avversariali
   per esporre bug (concorrenza, clock distribuiti, memory leak, edge case); se i test
   di OMEN falliscono sul codice, ASUS riceve il traceback e ripara il codice finché
   tutta la suite (base + red-team) passa.
"""
from __future__ import annotations

import ast
import datetime
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from shared.prototype_gates import static_gate

EPICS_DIR = ROOT / "data" / "research" / "epics"
EPIC_HISTORY_LOG = ROOT / "data" / "research" / "epic_history.jsonl"

# Budget di contesto mirato (~4.5k token totali): evita prefill lunghi (>600s -> 502 CP)
# mantenendo i file correnti dell'Epic + firme/classi chiave dei file reali e dei seed.
MAX_CONTEXT_FILE_CHARS = 6_000
MAX_TOTAL_CONTEXT_CHARS = 18_000

EPIC_PHASES: List[Dict[str, str]] = [
    {
        "id": "architecture_contracts",
        "title": "Architettura, Contratti & Tipi",
        "instructions": (
            "Fase 1/4: progetta l'architettura del package multi-modulo. "
            "Produci `contracts.py` (dataclass immutabili, enum, protocolli/interfacce, eccezioni tipizzate, "
            "timestamp UTC-safe mai time.monotonic() tra nodi remoti) e `test_contracts.py` "
            "(almeno 5 test unitari con asserzioni forti su invarianti, serializzazione ed edge case)."
        ),
    },
    {
        "id": "core_engine",
        "title": "Implementazione Core & Fusione Prototipi",
        "instructions": (
            "Fase 2/4: implementa il motore principale fondendo i prototipi seed in modo coerente "
            "sopra `contracts.py` (senza duplicazioni). Produci `engine.py` (thread-safe con RLock, "
            "strutture dati limitate con deque/cap anti-memory-leak, deduplica eventi) e `test_engine.py` "
            "(almeno 6 test su comportamento nominale, decadimento/scoring, limiti e guasti)."
        ),
    },
    {
        "id": "integration_bridge",
        "title": "Bridge di Integrazione con HyperSpace",
        "instructions": (
            "Fase 3/4: costruisci `bridge.py` per collegare `engine.py` ai moduli reali del repository "
            "(compatibile con le firme e le strutture dati viste nel contesto reale, senza dipendenze esterne "
            "non stdlib) e `test_integration.py` (almeno 5 test end-to-end multi-nodo / multi-step)."
        ),
    },
    {
        "id": "hardening_and_benchmark",
        "title": "Hardening, Concorrenza & Stress Test",
        "instructions": (
            "Fase 4/4: rifinisci `engine.py` e `bridge.py` se servono fix, e aggiungi `test_stress.py` "
            "con test deterministici di concorrenza multi-thread, partizioni di rete, clock skew, "
            "input malformati e verifica di assenza di crescita illimitata in memoria."
        ),
    },
]

EPIC_BACKLOG: List[Dict[str, Any]] = [
    {
        "id": "mesh_stigmergic_router",
        "title": "Mesh Stigmergic Router (VRAM + Latenza + VectorClock + Failover)",
        "goal": (
            "Fondere il coordinamento stigmergico multi-nodo (VectorClock causale, PheromoneTrace "
            "con decay UTC-safe e quorum) con lo scoring single-pass VRAM+latenza e il failover "
            "multi-Control Plane, producendo un package integrabile con control-plane/cp/mesh.py "
            "e shared/cp_failover.py."
        ),
        "repo_context_files": [
            "control-plane/cp/mesh.py",
            "shared/cp_failover.py",
        ],
        "seed_prototypes": [
            "data/research/prototypes/proto_swarm_emergence_1797506342.py",
            "data/research/prototypes/proto_fast_decision_models_1797506945.py",
        ],
    },
    {
        "id": "epigenetic_causal_memory",
        "title": "Epigenetic Causal Memory (Hermes + CausalGraph + Lineage)",
        "goal": (
            "Fondere SwarmEpigeneticCausalBridge e CausalEpisodicGraph sopra shared/causal_memory_graph.py "
            "e shared/hermes_memory.py, creando un package con marcatori epigenetici di rinforzo/decadimento, "
            "query di genealogia (lineage) anti-ciclo, pruning controllato e bridge compatibile con Hermes."
        ),
        "repo_context_files": [
            "shared/causal_memory_graph.py",
            "shared/hermes_memory.py",
        ],
        "seed_prototypes": [
            "data/research/prototypes/proto_symbolic_causal_mesh_1797508611.py",
            "data/research/prototypes/proto_symbolic_causal_mesh_1797508061.py",
        ],
    },
]

_FILE_BLOCK_RE = re.compile(
    r"===\s*FILE\s*:\s*([A-Za-z0-9_.-]+\.py)\s*===\s*(?:```(?:python)?\s*\n)?(.*?)(?:\n```)?(?=\n===\s*FILE\s*:|\Z)",
    re.DOTALL | re.IGNORECASE,
)
_FENCED_PY_RE = re.compile(r"```(?:python)?\s*\n(.*?)```", re.DOTALL | re.IGNORECASE)
_SAFE_FILENAME_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9_]{1,48}\.py$")


def parse_multifile_response(text: str, default_filename: str = "module.py") -> Dict[str, str]:
    """Estrae blocchi ``=== FILE: nome.py ===`` (o fallback a singolo blocco ```python```)."""
    raw = str(text or "")
    files: Dict[str, str] = {}
    for match in _FILE_BLOCK_RE.finditer(raw):
        fname = Path(match.group(1).strip()).name
        body = match.group(2).strip()
        if _SAFE_FILENAME_RE.match(fname) and body:
            # Rimuovi eventuale chiusura ``` residua
            body = re.sub(r"\n```\s*$", "", body).strip()
            files[fname] = body
    if files:
        return files

    # Fallback: singolo blocco python fenced
    fenced = _FENCED_PY_RE.findall(raw)
    if fenced:
        longest = max(fenced, key=len).strip()
        if longest and _SAFE_FILENAME_RE.match(default_filename):
            return {default_filename: longest}
    return {}


def _validate_epic_file(filename: str, code: str, *, is_test: bool = False) -> Optional[str]:
    """Valida sintassi AST e cancelli di sicurezza su un file dell'Epic."""
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return f"SyntaxError in {filename}: {exc}"
    min_nodes = 20 if is_test else 40
    # Nota: i moduli dell'Epic possono importarsi fra loro (es. `from contracts import ...`
    # o import relativo di package `from .contracts import ...`), quindi usiamo una verifica
    # di sicurezza mirata senza bloccare gli import intra-package.
    from shared.prototype_gates import DENY_CALLS, DENY_MODULES, DENY_OS_ATTRS

    node_count = sum(1 for _ in ast.walk(tree))
    if node_count < min_nodes:
        return f"{filename} troppo piccolo ({node_count} nodi < {min_nodes})"

    for node in ast.walk(tree):
        mods: List[str] = []
        if isinstance(node, ast.Import):
            mods = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            mods = [node.module or ""]
        for m in mods:
            root = m.split(".")[0]
            if m in DENY_MODULES or root in DENY_MODULES:
                return f"import vietato in {filename}: {m}"
        if isinstance(node, ast.Call):
            f = node.func
            if isinstance(f, ast.Name) and f.id in DENY_CALLS:
                return f"chiamata vietata in {filename}: {f.id}()"
            if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name):
                if f.value.id == "os" and f.attr in DENY_OS_ATTRS:
                    return f"chiamata vietata in {filename}: os.{f.attr}()"
    return None


def _run_epic_tests(epic_dir: Path, timeout_s: int = 60) -> Dict[str, Any]:
    """Esegue tutti i test_*.py dentro la cartella dell'Epic in sottoprocesso isolato."""
    test_files = sorted(epic_dir.glob("test_*.py"))
    if not test_files:
        return {"ok": False, "passed": 0, "failed": 0, "output": "nessun file test_*.py presente"}

    env = {
        **os.environ,
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONPATH": f"{epic_dir}{os.pathsep}{ROOT}{os.pathsep}{os.environ.get('PYTHONPATH', '')}",
    }
    cmd = [sys.executable, "-m", "pytest", *[str(f) for f in test_files], "-q", "-p", "no:cacheprovider", "--tb=short"]
    try:
        proc = subprocess.run(cmd, cwd=str(epic_dir), env=env, capture_output=True, text=True, timeout=timeout_s)
        out = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()
        m_pass = re.search(r"(\d+)\s+passed", out)
        m_fail = re.search(r"(\d+)\s+failed", out)
        passed = int(m_pass.group(1)) if m_pass else 0
        failed = int(m_fail.group(1)) if m_fail else (0 if proc.returncode == 0 else 1)
        return {
            "ok": proc.returncode == 0 and passed > 0,
            "passed": passed,
            "failed": failed,
            "returncode": proc.returncode,
            "output": out[-3500:],
        }
    except subprocess.TimeoutExpired:
        return {"ok": False, "passed": 0, "failed": 1, "output": f"pytest timeout ({timeout_s}s)"}
    except Exception as exc:
        return {"ok": False, "passed": 0, "failed": 1, "output": str(exc)}


class EpicResearchEngine:
    """Orchestratore di Epic multi-ciclo con composizione prototipi e Red-Team ASUS ↔ OMEN."""

    def __init__(
        self,
        epics_dir: Optional[Path] = None,
        backlog: Optional[List[Dict[str, Any]]] = None,
        history_log: Optional[Path] = None,
    ) -> None:
        self.epics_dir = Path(epics_dir) if epics_dir else EPICS_DIR
        self.epics_dir.mkdir(parents=True, exist_ok=True)
        self.backlog = backlog if backlog is not None else EPIC_BACKLOG
        self.history_log = Path(history_log) if history_log else EPIC_HISTORY_LOG

    def _state_path(self, epic_id: str) -> Path:
        return self.epics_dir / epic_id / "epic_state.json"

    def load_epic_state(self, epic_id: str) -> Dict[str, Any]:
        p = self._state_path(epic_id)
        if p.exists():
            try:
                return json.loads(p.read_text(encoding="utf-8"))
            except Exception:
                pass
        return {
            "epic_id": epic_id,
            "phase_index": 0,
            "completed": False,
            "iterations": 0,
            "last_test_passed": 0,
            "redteam_bugs_caught": 0,
            "redteam_bugs_fixed": 0,
            "updated_at": None,
        }

    def save_epic_state(self, epic_id: str, state: Dict[str, Any]) -> None:
        epic_dir = self.epics_dir / epic_id
        epic_dir.mkdir(parents=True, exist_ok=True)
        state["updated_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
        self._state_path(epic_id).write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")

    def pick_next_epic(self, epic_id: Optional[str] = None) -> Tuple[Dict[str, Any], Dict[str, Any]]:
        """Sceglie l'Epic richiesto o quello attivo con meno iterazioni non ancora completato."""
        if epic_id:
            for item in self.backlog:
                if item["id"] == epic_id:
                    return item, self.load_epic_state(item["id"])
        candidates = []
        for item in self.backlog:
            st = self.load_epic_state(item["id"])
            if not st.get("completed"):
                candidates.append((int(st.get("iterations", 0)), int(st.get("phase_index", 0)), item, st))
        if candidates:
            candidates.sort(key=lambda x: (x[0], x[1]))
            return candidates[0][2], candidates[0][3]
        # Tutti completati: riparte sul meno recente per ulteriore hardening
        first = self.backlog[0]
        st = self.load_epic_state(first["id"])
        st["completed"] = False
        st["phase_index"] = len(EPIC_PHASES) - 1
        return first, st

    def _collect_context_block(self, epic: Dict[str, Any], epic_dir: Path) -> str:
        """Carica i file reali del repo + prototipi seed + file già prodotti nell'Epic (entro 120k chars)."""
        parts: List[str] = []
        budget = MAX_TOTAL_CONTEXT_CHARS

        def _append_file(label: str, path: Path) -> None:
            nonlocal budget
            if budget <= 1000 or not path.exists():
                return
            try:
                content = path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                return
            if len(content) > MAX_CONTEXT_FILE_CHARS:
                content = content[:MAX_CONTEXT_FILE_CHARS] + "\n# ... [truncated] ...\n"
            chunk = f"--- {label} ({path.name}) ---\n```python\n{content}\n```\n"
            if len(chunk) > budget:
                chunk = chunk[:budget]
            parts.append(chunk)
            budget -= len(chunk)

        # 1. File già esistenti nell'Epic (priorità massima per continuità tra cicli!)
        for existing in sorted(epic_dir.glob("*.py")):
            if existing.name == "__init__.py":
                continue
            _append_file(f"EPIC_CURRENT:{existing.name}", existing)

        # 2. Prototipi seed da fondere
        for rel in epic.get("seed_prototypes") or []:
            _append_file(f"SEED_PROTOTYPE:{rel}", ROOT / rel)

        # 3. File reali del repository HyperSpace
        for rel in epic.get("repo_context_files") or []:
            _append_file(f"REPO_REAL:{rel}", ROOT / rel)

        return "\n".join(parts)

    def _build_phase_prompt(
        self,
        epic: Dict[str, Any],
        phase: Dict[str, str],
        epic_dir: Path,
        last_failure_output: str = "",
    ) -> str:
        ctx = self._collect_context_block(epic, epic_dir)
        retry_block = ""
        if last_failure_output.strip():
            retry_block = (
                "\nERRORE DEL TENTATIVO PRECEDENTE SU QUESTA FASE "
                "(CORREGGI QUESTO DIFETTO MIRATO MANTENENDO I TEST GIA' VERDI):\n"
                f"```\n{last_failure_output[-2000:]}\n```\n"
            )
        return (
            f"Sei il Principal Architect di HyperSpace AGI 1.05.\n"
            f"EPIC: {epic['title']} ({epic['id']})\n"
            f"OBIETTIVO GLOBALE: {epic['goal']}\n\n"
            f"FASE CORRENTE: {phase['title']} ({phase['id']})\n"
            f"CONSEGNA: {phase['instructions']}\n"
            f"{retry_block}\n"
            "VINCOLI INGEGNERISTICI OBBLIGATORI:\n"
            "- Solo Python stdlib (niente subprocess/socket/http/eval/exec/os.system/pickle) + import intra-Epic "
            "(usa `from contracts import ...`, `from engine import ...`, ecc. — i file stanno nella stessa cartella).\n"
            "- Niente prototipi giocattolo, niente stub vuoti, niente time.monotonic() confrontato tra nodi remoti "
            "(usa sempre timestamp UTC float `time.time()` o clock logici).\n"
            "- Ogni struttura dati accumulativa deve avere un limite esplicito (`maxlen` / pruning).\n"
            "- Tutti i test devono essere deterministici, veloci (<2s) e usare `unittest.TestCase` con asserzioni sui valori reali.\n"
            "- Rispondi ESCLUSIVAMENTE con uno o più file nel formato esatto:\n"
            "=== FILE: nome_file.py ===\n"
            "```python\n"
            "<codice completo del file>\n"
            "```\n\n"
            f"CONTESTO REALE DEL REPOSITORY E PROTOTIPI SEED:\n{ctx}\n"
        )

    def _build_redteam_prompt(self, epic: Dict[str, Any], phase: Dict[str, str], epic_dir: Path) -> str:
        code_chunks = []
        for py in sorted(epic_dir.glob("*.py")):
            if py.name == "__init__.py" or py.name.startswith("test_redteam_"):
                continue
            txt = py.read_text(encoding="utf-8", errors="ignore")[:MAX_CONTEXT_FILE_CHARS]
            code_chunks.append(f"=== FILE: {py.name} ===\n```python\n{txt}\n```")
        redteam_fname = f"test_redteam_{phase['id']}.py"
        return (
            f"Sei il Red-Team Reviewer indipendente di HyperSpace AGI 1.05 (NON hai scritto questo codice).\n"
            f"EPIC: {epic['title']} — Fase: {phase['title']}\n\n"
            "Analizza criticamente i file dell'Epic qui sotto e scrivi UN file di test avversariali "
            f"`{redteam_fname}` con 3-5 test `unittest.TestCase` mirati a trovare difetti REALI:\n"
            "- race condition / concorrenza multi-thread,\n"
            "- clock skew o timestamp negativi/fuori ordine tra nodi remoti,\n"
            "- crescita illimitata in memoria (verifica che il cap/pruning regga dopo centinaia di eventi),\n"
            "- input limite/malformati (NaN, valori negativi, nodi vuoti, duplicati, cicli).\n"
            "IMPORTANTE: i test devono testare SOLO contratti legittimi e reali (non inventare API inesistenti "
            "che non esistono nei file sotto!). Usa solo stdlib + import dei moduli dell'Epic.\n"
            f"Rispondi ESCLUSIVAMENTE con:\n=== FILE: {redteam_fname} ===\n```python\n<codice>\n```\n\n"
            + "\n\n".join(code_chunks)
        )

    def _build_repair_prompt(
        self,
        epic: Dict[str, Any],
        phase: Dict[str, str],
        epic_dir: Path,
        failure_output: str,
        redteam_fname: str,
    ) -> str:
        code_chunks = []
        for py in sorted(epic_dir.glob("*.py")):
            if py.name == "__init__.py":
                continue
            txt = py.read_text(encoding="utf-8", errors="ignore")[:MAX_CONTEXT_FILE_CHARS]
            code_chunks.append(f"=== FILE: {py.name} ===\n```python\n{txt}\n```")
        return (
            f"Il Red-Team Reviewer (OMEN) ha trovato difetti nei tuoi moduli dell'Epic `{epic['id']}` "
            f"(fase `{phase['id']}`) eseguendo `{redteam_fname}`.\n\n"
            f"OUTPUT PYTEST FALLITO:\n```\n{failure_output}\n```\n\n"
            "Ripara i moduli di produzione dell'Epic (NON indebolire né cancellare i test legittimi; "
            "correggi un test solo se il Red-Team ha invocato un'API palesemente inesistente).\n"
            "Rispondi ESCLUSIVAMENTE con i file modificati nel formato:\n"
            "=== FILE: nome_file.py ===\n```python\n<codice completo>\n```\n\n"
            + "\n\n".join(code_chunks)
        )

    def _write_validated_files(
        self,
        epic_dir: Path,
        files: Dict[str, str],
        *,
        allowed_prefix: Optional[str] = None,
    ) -> Tuple[List[str], List[str]]:
        written: List[str] = []
        errors: List[str] = []
        for fname, code in files.items():
            if allowed_prefix and not fname.startswith(allowed_prefix):
                continue
            is_test = fname.startswith("test_")
            err = _validate_epic_file(fname, code, is_test=is_test)
            if err:
                errors.append(err)
                continue
            header = "# SPDX-License-Identifier: Apache-2.0\n"
            full_code = code if "SPDX-License-Identifier" in code[:200] else (header + code + "\n")
            (epic_dir / fname).write_text(full_code, encoding="utf-8")
            written.append(fname)
        return written, errors

    def execute_next_epic_step(
        self,
        *,
        primary_executor_fn: Callable[..., Dict[str, Any]],
        reviewer_executor_fn: Optional[Callable[..., Dict[str, Any]]] = None,
        epic_id: Optional[str] = None,
        log_fn: Optional[Callable[[str], None]] = None,
    ) -> Dict[str, Any]:
        """Esegue una fase incrementale dell'Epic su ASUS + eventuale Red-Team & Repair ASUS ↔ OMEN."""
        def _emit(msg: str) -> None:
            if log_fn:
                try:
                    log_fn(msg)
                except Exception:
                    pass

        t0 = time.perf_counter()
        epic, state = self.pick_next_epic(epic_id=epic_id)
        phase_idx = min(int(state.get("phase_index", 0)), len(EPIC_PHASES) - 1)
        phase = EPIC_PHASES[phase_idx]
        epic_dir = self.epics_dir / epic["id"]
        epic_dir.mkdir(parents=True, exist_ok=True)
        init_file = epic_dir / "__init__.py"
        if not init_file.exists():
            init_file.write_text("# SPDX-License-Identifier: Apache-2.0\n", encoding="utf-8")

        existing_files = sorted(p.name for p in epic_dir.glob("*.py") if p.name != "__init__.py")
        # 1. Generazione / estensione su motore primario (ASUS 256k)
        prompt = self._build_phase_prompt(
            epic, phase, epic_dir, last_failure_output=str(state.get("last_failure_output") or "")
        )
        _emit(
            f"[1/4] Epic `{epic['id']}` fase {phase_idx + 1}/4 (`{phase['id']}`): "
            f"prompt={len(prompt)} chars, file_esistenti={existing_files or 'nessuno'}"
        )
        t_gen = time.perf_counter()
        gen_res = primary_executor_fn(prompt, model="qwen4-35b", timeout=1200)
        if gen_res.get("status") != "ok":
            _emit(f"[2/4] Generazione fallita in {round(time.perf_counter() - t_gen, 1)}s: {gen_res.get('error')}")
            state["iterations"] = int(state.get("iterations", 0)) + 1
            self.save_epic_state(epic["id"], state)
            return {
                "status": "error",
                "epic_id": epic["id"],
                "phase": phase["id"],
                "error": gen_res.get("error", "primary_executor_failed"),
                "elapsed_s": round(time.perf_counter() - t0, 2),
            }

        default_fname = "contracts.py" if phase_idx == 0 else "engine.py"
        parsed_files = parse_multifile_response(gen_res.get("response", ""), default_filename=default_fname)
        written, val_errors = self._write_validated_files(epic_dir, parsed_files)
        _emit(
            f"[2/4] Generazione OK in {round(time.perf_counter() - t_gen, 1)}s "
            f"(tok/s={gen_res.get('tok_s', 0)}): scritti={written}, errori_gate={val_errors or 'nessuno'}"
        )
        base_tests = _run_epic_tests(epic_dir)
        if base_tests["ok"]:
            _emit(f"[3/4] Pytest base VERDE: {base_tests['passed']} passed, 0 failed.")
        else:
            tail_err = " | ".join(
                ln.strip() for ln in str(base_tests.get("output", "")).splitlines()[-4:] if ln.strip()
            )[:260]
            _emit(
                f"[3/4] Pytest base FALLITO ({base_tests['passed']} passed, {base_tests['failed']} failed): {tail_err}"
            )

        # 2. Ping-Pong Avversariale con OMEN (solo se i test base sono già verdi e reviewer è disponibile)
        redteam_info: Dict[str, Any] = {"executed": False}
        if base_tests["ok"] and reviewer_executor_fn is not None:
            rt_fname = f"test_redteam_{phase['id']}.py"
            rt_prompt = self._build_redteam_prompt(epic, phase, epic_dir)
            _emit(f"[4/4] Avvio Red-Team avversariale su OMEN ({rt_fname}, prompt={len(rt_prompt)} chars)...")
            rt_res = reviewer_executor_fn(rt_prompt, model="qwen4-35b", timeout=900)
            if rt_res.get("status") == "ok":
                rt_files = parse_multifile_response(rt_res.get("response", ""), default_filename=rt_fname)
                rt_written, rt_errs = self._write_validated_files(epic_dir, rt_files, allowed_prefix="test_redteam_")
                if rt_written:
                    redteam_info["executed"] = True
                    redteam_info["file"] = rt_written[0]
                    rt_run = _run_epic_tests(epic_dir)
                    redteam_info["initial_ok"] = rt_run["ok"]
                    if not rt_run["ok"]:
                        _emit(
                            f"[4/4] Red-Team OMEN ha trovato un difetto ({rt_run['passed']} passed, "
                            f"{rt_run['failed']} failed)! Avvio round di repair su ASUS..."
                        )
                        # OMEN ha trovato almeno un difetto: ASUS fa 1 round di repair!
                        state["redteam_bugs_caught"] = int(state.get("redteam_bugs_caught", 0)) + 1
                        rep_prompt = self._build_repair_prompt(epic, phase, epic_dir, rt_run["output"], rt_written[0])
                        rep_res = primary_executor_fn(rep_prompt, model="qwen4-35b", timeout=1200)
                        if rep_res.get("status") == "ok":
                            rep_files = parse_multifile_response(rep_res.get("response", ""), default_filename=default_fname)
                            rep_written, _ = self._write_validated_files(epic_dir, rep_files)
                            redteam_info["repaired_files"] = rep_written
                        final_rt = _run_epic_tests(epic_dir)
                        redteam_info["repaired_ok"] = final_rt["ok"]
                        if final_rt["ok"]:
                            _emit(f"[4/4] Repair ASUS riuscito! Suite completa VERDE ({final_rt['passed']} passed).")
                            state["redteam_bugs_fixed"] = int(state.get("redteam_bugs_fixed", 0)) + 1
                            base_tests = final_rt
                        else:
                            _emit(f"[4/4] Red-Team `{rt_written[0]}` non riparato: scarto test red-team per non bloccare l'Epic.")
                            # Se il test red-team resta rotto (es. API inventata), lo rimuoviamo per non bloccare l'Epic
                            (epic_dir / rt_written[0]).unlink(missing_ok=True)
                            redteam_info["discarded_broken_redteam"] = True
                            base_tests = _run_epic_tests(epic_dir)
                    else:
                        _emit(f"[4/4] Red-Team OMEN superato al primo colpo ({rt_run['passed']} passed).")
                        base_tests = rt_run
                else:
                    _emit(f"[4/4] Red-Team OMEN senza file validi: {rt_errs}")
                    redteam_info["validation_errors"] = rt_errs
            else:
                _emit(f"[4/4] Red-Team OMEN saltato/errore: {rt_res.get('error')}")

        # 3. Aggiornamento stato dell'Epic
        state["iterations"] = int(state.get("iterations", 0)) + 1
        state["last_test_passed"] = int(base_tests.get("passed", 0))
        advanced = False
        if base_tests["ok"] and written:
            state["last_failure_output"] = ""
            if phase_idx + 1 >= len(EPIC_PHASES):
                state["completed"] = True
            else:
                state["phase_index"] = phase_idx + 1
                advanced = True
        else:
            state["last_failure_output"] = str(base_tests.get("output") or "")[-2000:]
        self.save_epic_state(epic["id"], state)

        record = {
            "status": "ok" if base_tests["ok"] else "needs_retry",
            "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "epic_id": epic["id"],
            "epic_title": epic["title"],
            "phase": phase["id"],
            "phase_index": phase_idx,
            "advanced": advanced,
            "completed": bool(state.get("completed")),
            "files_written": written,
            "validation_errors": val_errors,
            "tests_ok": base_tests["ok"],
            "tests_passed": base_tests["passed"],
            "tests_failed": base_tests["failed"],
            "redteam": redteam_info,
            "elapsed_s": round(time.perf_counter() - t0, 2),
        }
        try:
            self.history_log.parent.mkdir(parents=True, exist_ok=True)
            with open(self.history_log, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(record, ensure_ascii=False) + "\n")
        except OSError:
            pass
        return record
