#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# scripts/omen_allnight_sovereign.py
"""Motore Notturno Sovrano per HP OMEN 16 & Mesh HyperSpace AGI 1.05.

Esegue per tutta la notte una pipeline autonoma e continua che copre l'intero
spettro operativo del sistema:
1. [QA, Test & Audit]: Suite di test invarianti, controlli di integrità e watchdog hardware.
2. [Sviluppo Autonomo & CoT]: Distillazione neurale CoT (Qwen3.5-Coder 9B / LFM 24B / Granite),
   validazione AST Python, generazione dataset sintetico e riflessione Harness².
3. [Sogni Notturni & Memoria]: Trigger riflessione identità di Anna (POST /persona/dream),
   sintesi scene oniriche (shared/dream_visual) e consolidamento memorie in Hermes FTS5.
4. [Generazione Immagini]: Workflow ComfyUI (ChickMixFlat SD1.5 / SDXL Turbo) per i ritratti
   di Anna e paesaggi cyberpunk della mesh, con salvataggio automatico dei render.
5. [Resumable State Machine WAL (RFC-0044)]: Transizioni atomiche e ripresa garantita
   senza duplicazione di lavoro.
6. [Guardia Termica & Risorse]: Monitoraggio continuo VRAM e temperatura GPU (>80°C = cooldown).

Uso:
    .venv/bin/python scripts/omen_allnight_sovereign.py --once
    .venv/bin/python scripts/omen_allnight_sovereign.py --daemon --interval 300
    .venv/bin/python scripts/omen_allnight_sovereign.py --status
"""

from __future__ import annotations

import argparse
import ast
import concurrent.futures
import datetime
import json
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
import threading
import time
from typing import Any, Callable, Dict, List, Optional
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _bootstrap_runtime_env() -> Path:
    """Load the selected env profile before endpoint/model constants are read.

    ``--env-file`` is pre-scanned because module-level routing configuration is
    initialized before ``main()`` parses argparse. Explicit process variables
    always win over the file, matching dotenv's non-overriding behavior.
    """
    selected = os.getenv("ALLNIGHT_ENV_FILE", "")
    argv = sys.argv[1:]
    for index, value in enumerate(argv):
        if value.startswith("--env-file="):
            selected = value.split("=", 1)[1]
            break
        if value == "--env-file" and index + 1 < len(argv):
            selected = argv[index + 1]
            break
    path = Path(selected) if selected else ROOT / ".env"
    if not path.is_absolute():
        path = ROOT / path
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        lines = []
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.split(" #", 1)[0].strip().strip('"').strip("'")
        if key:
            os.environ.setdefault(key, value)
    os.environ.setdefault("ALLNIGHT_ENV_FILE", str(path))
    return path


_RUNTIME_ENV_FILE = _bootstrap_runtime_env()

from shared.identity import generate_or_load_identity, make_request_headers
from shared.universal_model_parser import CavemanEngine, UniversalModelParser
from shared.codebase_journal import CodebaseJournal
from shared.harness_reflector import HarnessReflector
from shared.dream_visual import build_dream_prompt, parse_dream, filtra_dream
from shared.image_jobs import nuovo_job, workflow
from shared.cp_failover import ControlPlaneFailoverPool, parse_cp_urls
from shared.resumable_state_machine import (
    CheckpointStore,
    ResumableStateMachine,
    RunState,
    ExecutionStatus,
)

# Configurazione endpoint
OMEN_NODE_URL = os.getenv("OMEN_NODE_URL", "http://100.104.238.125:8081").rstrip("/")
OMEN_CP_URL = os.getenv("OMEN_CP_URL", "http://100.104.238.125:8085").rstrip("/")
ASUS_OLLAMA_URL = os.getenv("ASUS_OLLAMA_URL", "http://100.64.31.18:11434").rstrip("/")
LOCAL_CP_URL = os.getenv("LOCAL_CP_URL", "http://127.0.0.1:8085").rstrip("/")
COMFYUI_URL = os.getenv("COMFYUI_URL", "http://127.0.0.1:8188").rstrip("/")

DATA_DIR = ROOT / "data"
NIGHTLY_DIR = DATA_DIR / "nightly"
NIGHTLY_DIR.mkdir(parents=True, exist_ok=True)

STATE_FILE = NIGHTLY_DIR / "omen_allnight_state.json"
AUDIT_LOG = NIGHTLY_DIR / "omen_audit.jsonl"
COT_DATASET = DATA_DIR / "synthetic_cot_dataset.jsonl"
DREAM_LOG = NIGHTLY_DIR / "omen_dreams.jsonl"
IMAGE_LOG = NIGHTLY_DIR / "omen_images.jsonl"
NODE_STREAM_LOG = NIGHTLY_DIR / "node_stream.jsonl"
THERMAL_FLAG = DATA_DIR / "thermal_pause.flag"
OUTPUT_DIR = ROOT / "output" / "nightly_renders"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# Toggle generazione immagini (disabilitato su richiesta per evitare allucinazioni veloci a 8 passi e concentrare 100% risorse su 40B/24B)
ENABLE_IMAGE_GENERATION = os.getenv("ENABLE_IMAGE_GENERATION", "false").lower() == "true"

# Modelli campioni HyperSpace (Strata Qwen4 35B + Ollama Flint 1.1 & Qwen4 35B Heretic)
CODE_MODELS = [
    "qwen4-35b",  # Qwen4 35B A3B MoE (Strata Primary Engine)
    "flint-1.1:latest",  # Flint 1.1 Deep Reasoning Engine (Ollama Champion)
    "hf.co/synthetic0x/Qwen4-35B-A3B-Heretic-GGUF:Q4_K_M",  # Qwen4 35B Heretic Q4_K_M (Ollama Champion)
]

# Ruolo di ASUS (ALLNIGHT_USE_ASUS): "true" = primario per i modelli pesanti (default),
# "fallback" = tutto parte dall'OMEN e ASUS interviene solo se l'OMEN non risponde
# (es. ASUS a batteria), "false" = mai. ALLNIGHT_CODE_MODELS sostituisce la rotazione (virgole);
# ALLNIGHT_DEV_TIMEOUT alza il timeout della fase dev (il primo caricamento a freddo
# di un modello sull'OMEN supera spesso i 90 s).
ASUS_MODE = os.getenv("ALLNIGHT_USE_ASUS", "true").strip().lower()
USE_ASUS = ASUS_MODE != "false"
ASUS_PRIMARY = ASUS_MODE not in ("false", "fallback")
if os.getenv("ALLNIGHT_CODE_MODELS", "").strip():
    CODE_MODELS = [m.strip() for m in os.getenv("ALLNIGHT_CODE_MODELS", "").split(",") if m.strip()]
DEV_TIMEOUT = int(os.getenv("ALLNIGHT_DEV_TIMEOUT", "90"))
# Pilastro di ricerca forzato per il turno notturno; vuoto (default) = rotazione automatica
# via AGIResearchEngine.pick_pillar(), che pesa i filoni non ancora verificati/promossi.
# Senza questo default, il motore restava bloccato a rigenerare "fast_decision_models" anche
# dopo che FastDecisionEngine era gia' stato promosso in shared/fast_decision_model.py.
ALLNIGHT_RESEARCH_PILLAR = os.getenv("ALLNIGHT_RESEARCH_PILLAR", "").strip()
# Finestra di pausa "HH-HH" (ora locale, anche a cavallo della mezzanotte) in cui il demone non
# avvia cicli: serve al turno speciale (test duri sui nodi), che non deve contendere Flint/LFM.
ALLNIGHT_PAUSE_WINDOW = os.getenv("ALLNIGHT_PAUSE_WINDOW", "").strip()


def in_pause_window(now: Optional[datetime.datetime] = None, window: Optional[str] = None) -> bool:
    """True se `now` cade nella finestra di pausa; finestra assente o malformata = mai in pausa."""
    window = ALLNIGHT_PAUSE_WINDOW if window is None else window.strip()
    try:
        start_s, end_s = window.split("-")
        start, end = int(start_s), int(end_s)
    except ValueError:
        return False
    if not (0 <= start <= 23 and 0 <= end <= 23) or start == end:
        return False
    hour = (now or datetime.datetime.now()).hour
    return start <= hour < end if start < end else hour >= start or hour < end

IMAGE_SCENARIOS = [
    {
        "title": "Anna nella sala nodi sovrana",
        "prompt": "Masterpiece portrait of Anna, dark navy hair, gentle smile, modern tech jacket, glowing cybernetic terminal background, cinematic soft lighting, 8k resolution, best quality",
        "family": "sd15",
    },
    {
        "title": "Anna all'alba sul balcone",
        "prompt": "Cinematic portrait of Anna looking at the dawn skyline, morning golden hour light, soft breeze, detailed facial features, realistic anime style, chickmix aesthetic",
        "family": "sd15",
    },
    {
        "title": "Router Quantico HyperSpace",
        "prompt": "Concept art of HyperSpace sovereign mesh hardware router node, glowing copper heat pipes, crystalline neural core, cinematic octane render, 4k",
        "family": "sd15",
    },
    {
        "title": "Anna riflessione notturna",
        "prompt": "Anna contemplating under starry holographic ceiling in sovereign datacenter, ambient blue and teal reflections, hyperdetailed, peaceful expression",
        "family": "sd15",
    },
]

AUTONOMOUS_DEV_TASKS = [
    {
        "topic": "Work-Stealing Deque Lock-Free",
        "prompt": "Implementa in Python una coda concorrente `WorkStealingPriorityDeque` basata sull'algoritmo Chase-Lev, con metodi `push_bottom(task)`, `pop_bottom()`, e `steal_top()`. Mostra prima il tuo ragionamento dettagliato dentro il tag <think>, poi restituisci il codice completo con annotazioni di tipo e docstrings.",
    },
    {
        "topic": "Resilient Mesh Heartbeat with Vector Clocks",
        "prompt": "Scrivi una classe Python `MeshVectorClockGovernor` per sincronizzare lo stato dei nodi in un cluster P2P senza server centrale, gestendo conflitti e partizioni di rete. Mostra prima il ragionamento in <think> poi il codice.",
    },
    {
        "topic": "AST Sanitizer & Sandbox Security Gate",
        "prompt": "Crea una funzione Python `verify_safe_ast_execution(code_str, allowed_modules)` che analizza l'albero sintattico astratto (AST) ed intercetta `os.system`, `subprocess`, e `eval`, restituendo (is_safe, violations). Mostra prima il ragionamento in <think> poi il codice.",
    },
    {
        "topic": "Adaptive Inference Latency PID Controller",
        "prompt": "Implementa un controller PID discreto `InferenceConcurrencyGovernor` in Python che adatta dinamicamente il limite di richieste concorrenti per mantenere la latenza GPU sotto i 250ms. Mostra prima il ragionamento in <think> poi il codice.",
    },
    {
        "topic": "Fast Decision Router & Categorical Dispatch (Laya/Jev style)",
        "prompt": "Implementa in Python una classe `FastDecisionRouter` non-autoregressiva che valuta opzioni d'instradamento per task eterogenei del cluster (GPU, RAM, VRAM, latenza) in un singolo passaggio senza generazione testo. Calcola probabilità softmax calibrate con vincoli di capacità e genera test unitari deterministici con unittest.TestCase. Mostra prima il tuo ragionamento dettagliato in <think>, poi restituisci il codice completo.",
    },
    {
        "topic": "JEPA Latent Energy Action Evaluator",
        "prompt": "Implementa in Python un valutatore energetico latente `JEPALatentWorldJudge` basato sul paradigma JEPA di LeCun. Dati lo stato corrente, l'azione proposta e l'obiettivo, calcola l'energia di compatibilità nello spazio di embedding sparso/denso, verificando che le transizioni ammissibili minimizzino l'energia verso lo scopo. Includi test unitari con unittest.TestCase. Mostra prima il ragionamento in <think> poi il codice.",
    },
    {
        "topic": "Deterministic Action Safety Guardrail & Invariant Engine",
        "prompt": "Crea un motore di sicurezza deterministico System-1 `ActionSafetyGuardrail` che valida payload di comando, path filesystem e chiamate API contro una serie di invarianti rigidi prima dell'esecuzione nello swarm. Blocca tentativi di path traversal, leakage credenziali e comandi distruttivi in <1ms con scoring continuo. Includi test unitari completi con unittest.TestCase. Mostra prima il ragionamento in <think> poi il codice.",
    },
]


def _log(tag: str, msg: str, node: str = "OMEN-16"):
    ts_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
    try:
        print(f"[{ts_str}] [{tag}] {msg}", flush=True)
    except UnicodeEncodeError:
        safe_msg = msg.encode("ascii", errors="replace").decode("ascii")
        print(f"[{ts_str}] [{tag}] {safe_msg}", flush=True)
    try:
        record = {
            "timestamp": now_iso,
            "tag": tag,
            "node": node,
            "message": msg,
        }
        with open(NODE_STREAM_LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
    except Exception:
        pass


_log_stream = _log


def is_thermal_safe() -> bool:
    """Verifica se la GPU OMEN o il sistema sono in allerta termica."""
    if THERMAL_FLAG.exists():
        _log("THERMAL", "Allerta termica attiva (>80°C). Raffreddamento hardware in corso.")
        return False
    return True


def _is_asus_available() -> bool:
    """Verifica rapida (2.5s) se il nodo ASUS Ollama è online e raggiungibile."""
    if not USE_ASUS:
        return False
    try:
        req = urllib.request.Request(f"{ASUS_OLLAMA_URL}/api/tags")
        with urllib.request.urlopen(req, timeout=2.5) as resp:
            return resp.status == 200
    except Exception:
        return False


# Stima dimensione VRAM richiesta (GB) per i modelli pesanti usati dalla pipeline di
# decompilazione; serve solo al gate LAYA sotto, non è un vincolo esatto di sizing.
MODEL_VRAM_GB_ESTIMATE: Dict[str, float] = {
    "qwen4-35b": 6.5,
    "flint-1.1:latest": 22.5,
    "hf.co/synthetic0x/Qwen4-35B-A3B-Heretic-GGUF:Q4_K_M": 33.5,
    "flint:latest": 22.0,
}


def _probe_asus_gpu_ready(model: str) -> Optional[bool]:
    """Segnale live (no model call, <2.5s): il modello è *in questo momento* caricato in
    VRAM su ASUS (`size_vram > 0` da `/api/ps`), o è caricato ma in puro CPU offload
    (batteria o VRAM insufficiente)? None se il modello non è caricato ora: nessun segnale.

    Nato dalla notte del 2026-11-05: `_is_asus_available()` segnalava ASUS "disponibile"
    solo perché Ollama rispondeva, ma ASUS era a batteria e flint:latest girava con
    `size_vram:0` (tutto CPU), saturando il nodo e facendo timeout su ogni altra richiesta
    per 6+ minuti. Un semplice ping di reachability non basta per modelli >10B.
    """
    try:
        req = urllib.request.Request(f"{ASUS_OLLAMA_URL}/api/ps")
        with urllib.request.urlopen(req, timeout=2.5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        for m in data.get("models", []):
            if m.get("model") == model or m.get("name") == model:
                return bool(m.get("size_vram", 0) > 0)
        return None
    except Exception:
        return None


def laya_choose_inference_node(model: str) -> Dict[str, Any]:
    """Gate LAYA (FastDecisionEngine, <50ms, zero chiamate a modello) per scegliere ASUS
    vs OMEN per `model`, usando segnali live reali invece del semplice reachability-ping:
    - ASUS: pronto in VRAM ora (`_probe_asus_gpu_ready`) o reachable ma di stato ignoto.
    - OMEN: `vram_gb` e `active_requests` reali da `/status`.
    Ritorna il dict di `FastDecisionEngine.route_mesh_task` (target_node/rationale/scores).
    """
    try:
        from shared.fast_decision_model import FastDecisionEngine
    except Exception as exc:
        return {"target_node": None, "confidence": 0.0, "reason": f"FastDecisionEngine non disponibile: {exc}"}

    min_vram = MODEL_VRAM_GB_ESTIMATE.get(model, 6.0)

    cluster_nodes: List[Dict[str, Any]] = []

    asus_reachable = _is_asus_available()
    if asus_reachable:
        gpu_ready = _probe_asus_gpu_ready(model)
        # VRAM stimata in base al segnale: pronto -> trattala come il nodo con più VRAM
        # della mesh; ignoto o su CPU -> trattala come insufficiente (default prudente,
        # la lezione della notte del 05/11 è di non fidarsi del solo "è raggiungibile").
        asus_vram = 48.0 if gpu_ready else 0.0
        cluster_nodes.append({
            "node_id": "ASUS_OLLAMA",
            "name": "ASUS V16",
            "has_gpu": bool(gpu_ready),
            "vram_gb": asus_vram,
            "active": True,
            "queue_length": 0,
            "priority": 7,
            "capabilities": ["ollama", "heavy_gpu"] if gpu_ready else ["ollama"],
        })

    try:
        req = urllib.request.Request(f"{OMEN_NODE_URL}/status")
        with urllib.request.urlopen(req, timeout=2.5) as resp:
            omen_status = json.loads(resp.read().decode("utf-8"))
        cluster_nodes.append({
            "node_id": "OMEN_NODE",
            "name": "HP OMEN 16",
            "has_gpu": True,
            "vram_gb": float(omen_status.get("vram_gb", 8.0)),
            "active": not omen_status.get("degraded", False),
            "queue_length": int(omen_status.get("active_requests", 0)) + int(omen_status.get("queued_requests", 0)),
            "priority": 5,
            "capabilities": ["ollama", "execute"],
        })
    except Exception:
        pass

    engine = FastDecisionEngine()
    return engine.route_mesh_task(
        task_payload={"requires_gpu": True, "min_vram_gb": min_vram, "task_type": "decompile_heavy"},
        cluster_nodes=cluster_nodes,
    )


def _local_active_model(requested: str) -> str:
    """Risolve il modello locale attivo su Strata / Control Plane quando richiesto un vecchio tag Ollama."""
    active = (os.getenv("OLLAMA_MODEL") or os.getenv("HS_MODEL_GENERAL") or "qwen4-35b").strip()
    if os.getenv("INFERENCE_BACKEND", "").strip().lower() == "strata":
        return active
    return requested or active


_CP_POOL_LOCK = threading.Lock()
_CP_POOL: Optional[ControlPlaneFailoverPool] = None


def _get_cp_pool() -> ControlPlaneFailoverPool:
    global _CP_POOL
    with _CP_POOL_LOCK:
        if _CP_POOL is None:
            urls = parse_cp_urls(LOCAL_CP_URL, env_keys=("CP_FAILOVER_URLS",))
            _CP_POOL = ControlPlaneFailoverPool(urls)
        return _CP_POOL


def _active_cp_url() -> str:
    return _get_cp_pool().active_url() or LOCAL_CP_URL


def _execute_via_local_cp(
    prompt: str,
    model: str,
    timeout: int = 240,
    num_predict: Optional[int] = None,
) -> Dict[str, Any]:
    """Esegue il prompt sul Control Plane attivo (Mac locale con failover automatico su ASUS :8085).
    Di default usa think=False (disabilita la catena reasoning_content illimitata di Qwen4
    che supera i timeout) e max_tokens=8192 (configurabili via ALLNIGHT_STRATA_THINK e
    ALLNIGHT_STRATA_MAX_TOKENS), lasciando al prompt eventuali tag <think> concisi."""
    resolved_model = _local_active_model(model)
    eff_timeout = max(timeout, int(os.getenv("ALLNIGHT_STRATA_TIMEOUT", "1200")))
    default_max_tok = int(os.getenv("ALLNIGHT_STRATA_MAX_TOKENS", "8192"))
    max_tok = min(num_predict, default_max_tok) if num_predict is not None else default_max_tok
    use_think = os.getenv("ALLNIGHT_STRATA_THINK", "false").strip().lower() in ("1", "true", "yes")
    pool = _get_cp_pool()
    candidates = pool.ordered_candidates() or [LOCAL_CP_URL]
    t0 = time.perf_counter()
    last_exc: Optional[Exception] = None
    for cp_base in candidates:
        try:
            _log_stream(
                "ROUTING",
                f"Inoltro prompt ({resolved_model}) verso Control Plane {cp_base} (timeout {eff_timeout}s, max_tokens {max_tok}, think={use_think})...",
                node="PRIMARY-BRAIN",
            )
            cp_payload = json.dumps({
                "model": resolved_model,
                "messages": [{"role": "user", "content": prompt}],
                "stream": False,
                "think": use_think,
                "max_tokens": max_tok,
                "temperature": 0.1,
            }).encode("utf-8")
            cp_req = urllib.request.Request(
                f"{cp_base}/v1/chat/completions",
                data=cp_payload,
                headers={
                    "Content-Type": "application/json",
                    "X-Hyperspace-Tools": "off",
                },
            )
            with urllib.request.urlopen(cp_req, timeout=eff_timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            pool.mark_ok(cp_base)
            msg = ((data.get("choices") or [{}])[0] or {}).get("message") or {}
            resp_str = str(msg.get("content") or "").strip()
            thinking_str = str(msg.get("reasoning_content") or msg.get("reasoning") or msg.get("thinking") or "").strip()
            if thinking_str and resp_str and "<think>" not in resp_str:
                full_resp = f"<think>\n{thinking_str}\n</think>\n\n{resp_str}"
            elif resp_str:
                full_resp = resp_str
            else:
                full_resp = f"<think>\n{thinking_str}\n</think>" if thinking_str else ""
            elapsed = round(time.perf_counter() - t0, 2)
            usage = data.get("usage") or {}
            timings = data.get("timings") or {}
            tok_s = round(float(timings.get("predicted_per_second") or 0.0), 2)
            if not tok_s and usage.get("completion_tokens") and elapsed > 0:
                tok_s = round(float(usage["completion_tokens"]) / elapsed, 2)
            return {
                "status": "ok",
                "model": resolved_model,
                "elapsed_s": elapsed,
                "response": full_resp,
                "routed_via": "LOCAL_STRATA_CP" if cp_base == LOCAL_CP_URL else f"FAILOVER_CP:{cp_base}",
                "tok_s": tok_s,
                "eval_count": usage.get("completion_tokens", 0),
                "prompt_eval_count": usage.get("prompt_tokens", 0),
            }
        except Exception as exc_cp:
            last_exc = exc_cp
            pool.mark_failed(cp_base)
            _log_stream("ROUTING", f"Control Plane {cp_base} non ha risposto ({exc_cp})", node="PRIMARY-BRAIN")
    elapsed = round(time.perf_counter() - t0, 2)
    return {
        "status": "error",
        "model": resolved_model,
        "elapsed_s": elapsed,
        "routed_via": "LOCAL_STRATA_CP",
        "error": f"LOCAL_STRATA_CP: {last_exc}",
    }


_STRATA_MODEL_CACHE_LOCK = threading.Lock()
_STRATA_MODEL_CACHE: Dict[str, tuple[float, str]] = {}
_COT_WRITE_LOCK = threading.Lock()
_PEER_CB_LOCK = threading.Lock()
_PEER_COOLDOWN_UNTIL: Dict[str, float] = {}
_DEV_TASK_LOCK = threading.Lock()
_DEV_TASK_BAG: List[Dict[str, str]] = []


def _peer_in_cooldown(base_url: str) -> bool:
    """True se il nodo peer è temporaneamente in cooldown dopo un 502/timeout/reset."""
    with _PEER_CB_LOCK:
        until = _PEER_COOLDOWN_UNTIL.get(base_url, 0.0)
    return time.monotonic() < until


def _mark_peer_failure(base_url: str, cooldown_s: Optional[float] = None) -> None:
    cd = cooldown_s if cooldown_s is not None else float(os.getenv("ALLNIGHT_PEER_COOLDOWN_S", "180"))
    with _PEER_CB_LOCK:
        _PEER_COOLDOWN_UNTIL[base_url] = time.monotonic() + cd


def _mark_peer_success(base_url: str) -> None:
    with _PEER_CB_LOCK:
        _PEER_COOLDOWN_UNTIL.pop(base_url, None)


def _pick_next_dev_task() -> Dict[str, str]:
    """Estrae un task DEV senza ripetizioni finché la lista non è esaurita (evita duplicati tra ASUS e OMEN)."""
    with _DEV_TASK_LOCK:
        if not _DEV_TASK_BAG:
            _DEV_TASK_BAG.extend(AUTONOMOUS_DEV_TASKS)
            random.shuffle(_DEV_TASK_BAG)
        return _DEV_TASK_BAG.pop()


def _reviewer_strata_url() -> str:
    """Restituisce l'URL Strata del nodo secondario/reviewer se distinto dal primario (STRATA_URL)."""
    primary = os.getenv("STRATA_URL", "").strip().rstrip("/")
    for env_key in ("MISSION_REVIEWER_URL", "ASUS_STRATA_URL", "OMEN_STRATA_URL"):
        cand = os.getenv(env_key, "").strip().rstrip("/")
        if cand and cand != primary:
            return cand
    return ""


def _reviewer_node_label(url: str = "") -> str:
    """Etichetta leggibile del nodo secondario/reviewer per i log."""
    target = (url or _reviewer_strata_url()).lower()
    if "100.104.238.125" in target:
        return "OMEN-STRATA"
    if "100.64.31.18" in target:
        return "ASUS-STRATA"
    return "PEER-STRATA"


def _resolve_strata_loaded_model(base_url: str, fallback: str = "") -> str:
    """Interroga /v1/models sul nodo Strata per ottenere il modello effettivamente caricato (cache 60s)."""
    now = time.monotonic()
    with _STRATA_MODEL_CACHE_LOCK:
        cached = _STRATA_MODEL_CACHE.get(base_url)
        if cached and (now - cached[0]) < 60.0 and cached[1]:
            return cached[1]
    resolved = fallback
    try:
        headers: Dict[str, str] = {}
        api_key = (
            os.getenv("STRATA_REVIEWER_API_KEY", "").strip()
            or os.getenv("STRATA_API_KEY", "").strip()
        )
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        req = urllib.request.Request(f"{base_url}/v1/models", headers=headers)
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        models = data.get("data") or []

        def _is_loaded(item: Any) -> bool:
            if not isinstance(item, dict) or not item.get("id"):
                return False
            st = item.get("status")
            if isinstance(st, dict):
                return str(st.get("value") or "").lower() == "loaded"
            return str(st or "").lower() == "loaded"

        loaded = [m.get("id") for m in models if _is_loaded(m)]
        if loaded:
            resolved = str(loaded[0])
        elif models and isinstance(models[0], dict) and models[0].get("id"):
            resolved = str(models[0]["id"])
    except Exception:
        pass
    if resolved:
        with _STRATA_MODEL_CACHE_LOCK:
            _STRATA_MODEL_CACHE[base_url] = (now, resolved)
    return resolved or _local_active_model(fallback)


def _dual_engine_enabled() -> bool:
    """True quando Strata è attivo e il secondo motore (ASUS) è configurato per lavoro parallelo."""
    if os.getenv("INFERENCE_BACKEND", "").strip().lower() != "strata":
        return False
    if os.getenv("ALLNIGHT_DUAL_ENGINE_PARALLEL", "1").strip().lower() not in ("1", "true", "yes"):
        return False
    return bool(_reviewer_strata_url())


def _parse_openai_response_or_sse(resp: Any) -> Dict[str, Any]:
    """Legge una risposta OpenAI-compatible sia in formato JSON classico sia in SSE (`stream: True`)."""
    raw = resp.read().decode("utf-8", errors="ignore")
    stripped = raw.lstrip()
    if stripped.startswith("{"):
        return json.loads(stripped)

    content_parts: List[str] = []
    reasoning_parts: List[str] = []
    usage: Dict[str, Any] = {}
    timings: Dict[str, Any] = {}
    for line in raw.splitlines():
        line = line.strip()
        if not line.startswith("data:"):
            continue
        payload = line[5:].strip()
        if not payload or payload == "[DONE]":
            continue
        try:
            chunk = json.loads(payload)
        except Exception:
            continue
        if isinstance(chunk.get("usage"), dict) and chunk["usage"]:
            usage = chunk["usage"]
        if isinstance(chunk.get("timings"), dict) and chunk["timings"]:
            timings = chunk["timings"]
        choices = chunk.get("choices") or []
        if not choices or not isinstance(choices[0], dict):
            continue
        delta = choices[0].get("delta") or choices[0].get("message") or {}
        if not isinstance(delta, dict):
            continue
        if delta.get("content"):
            content_parts.append(str(delta["content"]))
        r_part = delta.get("reasoning_content") or delta.get("reasoning") or delta.get("thinking")
        if r_part:
            reasoning_parts.append(str(r_part))

    return {
        "choices": [{
            "message": {
                "content": "".join(content_parts),
                "reasoning_content": "".join(reasoning_parts),
            }
        }],
        "usage": usage,
        "timings": timings,
    }


def execute_primary_strata_direct(
    prompt: str,
    model: str = "",
    timeout: int = 1200,
    num_predict: Optional[int] = None,
) -> Dict[str, Any]:
    """Invia prompt multi-file pesanti (Mega-Epic 256k) direttamente a STRATA_URL (ASUS),
    evitando il timeout a 600s del proxy HTTP intermedio, con fallback automatico sul CP pool."""
    primary_url = (
        os.getenv("STRATA_URL", "").strip()
        or os.getenv("MISSION_WORKER_URL", "").strip()
    ).rstrip("/")
    if os.getenv("INFERENCE_BACKEND", "").strip().lower() != "strata" or not primary_url:
        return execute_omen_prompt(prompt, model=model or _local_active_model(""), timeout=timeout, num_predict=num_predict)

    resolved_model = _resolve_strata_loaded_model(primary_url, fallback=_local_active_model(model))
    eff_timeout = max(timeout, int(os.getenv("ALLNIGHT_STRATA_TIMEOUT", "1200")))
    default_max_tok = int(os.getenv("ALLNIGHT_EPIC_MAX_TOKENS", os.getenv("ALLNIGHT_STRATA_MAX_TOKENS", "10240")))
    max_tok = min(num_predict, default_max_tok) if num_predict is not None else default_max_tok
    use_think = os.getenv("ALLNIGHT_STRATA_THINK", "false").strip().lower() in ("1", "true", "yes")
    t0 = time.perf_counter()
    try:
        _log_stream(
            "ROUTING-PRIMARY-DIRECT",
            f"Inoltro Mega-Epic ({resolved_model}) diretto verso {primary_url} (timeout {eff_timeout}s, max_tokens {max_tok}, think={use_think})...",
            node="ASUS-256K-DIRECT",
        )
        headers = {"Content-Type": "application/json"}
        api_key = (
            os.getenv("STRATA_WORKER_API_KEY", "").strip()
            or os.getenv("STRATA_API_KEY", "").strip()
        )
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        payload = json.dumps({
            "model": resolved_model,
            "messages": [{"role": "user", "content": prompt}],
            "stream": True,
            "think": use_think,
            "max_tokens": max_tok,
            "temperature": 0.1,
        }).encode("utf-8")
        req = urllib.request.Request(f"{primary_url}/v1/chat/completions", data=payload, headers=headers)
        with urllib.request.urlopen(req, timeout=eff_timeout) as resp:
            data = _parse_openai_response_or_sse(resp)
        msg = ((data.get("choices") or [{}])[0] or {}).get("message") or {}
        resp_str = str(msg.get("content") or "").strip()
        thinking_str = str(msg.get("reasoning_content") or msg.get("reasoning") or msg.get("thinking") or "").strip()
        if thinking_str and resp_str and "<think>" not in resp_str:
            full_resp = f"<think>\n{thinking_str}\n</think>\n\n{resp_str}"
        elif resp_str:
            full_resp = resp_str
        else:
            full_resp = f"<think>\n{thinking_str}\n</think>" if thinking_str else ""
        elapsed = round(time.perf_counter() - t0, 2)
        usage = data.get("usage") or {}
        timings = data.get("timings") or {}
        tok_s = round(float(timings.get("predicted_per_second") or 0.0), 2)
        if not tok_s and usage.get("completion_tokens") and elapsed > 0:
            tok_s = round(float(usage["completion_tokens"]) / elapsed, 2)
        return {
            "status": "ok",
            "model": resolved_model,
            "elapsed_s": elapsed,
            "response": full_resp,
            "routed_via": "PRIMARY_STRATA_DIRECT",
            "tok_s": tok_s,
            "eval_count": usage.get("completion_tokens", 0),
            "prompt_eval_count": usage.get("prompt_tokens", 0),
        }
    except Exception as exc_direct:
        _log_stream(
            "ROUTING-PRIMARY-DIRECT",
            f"Strata primario diretto ({primary_url}) errore ({exc_direct}): fallback su CP pool.",
            node="ASUS-256K-DIRECT",
        )
        return execute_omen_prompt(prompt, model=model or resolved_model, timeout=timeout, num_predict=num_predict)


def execute_reviewer_prompt(
    prompt: str,
    model: str = "",
    timeout: int = 240,
    num_predict: Optional[int] = None,
    num_ctx: Optional[int] = None,
    allow_fallback: bool = True,
) -> Dict[str, Any]:
    """Esegue un prompt sul motore Strata secondario/reviewer per validazione, promozione e lavoro parallelo.

    - Se il peer è in cooldown (dopo 502/timeout/reset) o fallisce:
      - con allow_fallback=True (es. review/promote): fa fallback su execute_omen_prompt.
      - con allow_fallback=False (es. task paralleli DEV): ritorna status='skipped_peer_cooldown'
        senza invadere lo slot single-slot del motore primario.
    """
    reviewer_url = _reviewer_strata_url()
    if os.getenv("INFERENCE_BACKEND", "").strip().lower() != "strata" or not reviewer_url:
        if not allow_fallback:
            return {"status": "error", "routed_via": "PEER_UNCONFIGURED", "error": "peer Strata non configurato"}
        return execute_omen_prompt(prompt, model=model or _local_active_model(""), timeout=timeout, num_predict=num_predict, num_ctx=num_ctx)

    node_label = _reviewer_node_label(reviewer_url)
    if _peer_in_cooldown(reviewer_url):
        _log_stream(
            f"ROUTING-{node_label}",
            f"{node_label} in cooldown dopo errore recente: salto chiamata per non rallentare il primario.",
            node=node_label,
        )
        if not allow_fallback:
            return {"status": "error", "routed_via": f"{node_label.replace('-', '_')}_COOLDOWN", "error": "peer in cooldown"}
        return execute_omen_prompt(prompt, model=model or _local_active_model(""), timeout=timeout, num_predict=num_predict, num_ctx=num_ctx)

    resolved_model = _resolve_strata_loaded_model(
        reviewer_url,
        fallback=os.getenv("MISSION_REVIEWER_MODEL", "").strip() or model,
    )
    eff_timeout = max(timeout, int(os.getenv("ALLNIGHT_STRATA_TIMEOUT", "1200")))
    default_max_tok = int(os.getenv("ALLNIGHT_STRATA_MAX_TOKENS", "8192"))
    max_tok = min(num_predict, default_max_tok) if num_predict is not None else default_max_tok
    use_think = os.getenv("ALLNIGHT_STRATA_THINK", "false").strip().lower() in ("1", "true", "yes")
    t0 = time.perf_counter()
    try:
        _log_stream(
            f"ROUTING-{node_label}",
            f"Inoltro prompt ({resolved_model}) verso {node_label} {reviewer_url} (timeout {eff_timeout}s, max_tokens {max_tok}, think={use_think})...",
            node=node_label,
        )
        headers = {"Content-Type": "application/json"}
        api_key = (
            os.getenv("STRATA_REVIEWER_API_KEY", "").strip()
            or os.getenv("STRATA_API_KEY", "").strip()
        )
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        payload = json.dumps({
            "model": resolved_model,
            "messages": [{"role": "user", "content": prompt}],
            "stream": True,
            "think": use_think,
            "max_tokens": max_tok,
            "temperature": 0.1,
        }).encode("utf-8")
        req = urllib.request.Request(
            f"{reviewer_url}/v1/chat/completions",
            data=payload,
            headers=headers,
        )
        with urllib.request.urlopen(req, timeout=eff_timeout) as resp:
            data = _parse_openai_response_or_sse(resp)
        msg = ((data.get("choices") or [{}])[0] or {}).get("message") or {}
        resp_str = str(msg.get("content") or "").strip()
        thinking_str = str(msg.get("reasoning_content") or msg.get("reasoning") or msg.get("thinking") or "").strip()
        if thinking_str and resp_str and "<think>" not in resp_str:
            full_resp = f"<think>\n{thinking_str}\n</think>\n\n{resp_str}"
        elif resp_str:
            full_resp = resp_str
        else:
            full_resp = f"<think>\n{thinking_str}\n</think>" if thinking_str else ""
        elapsed = round(time.perf_counter() - t0, 2)
        usage = data.get("usage") or {}
        timings = data.get("timings") or {}
        tok_s = round(float(timings.get("predicted_per_second") or 0.0), 2)
        if not tok_s and usage.get("completion_tokens") and elapsed > 0:
            tok_s = round(float(usage["completion_tokens"]) / elapsed, 2)
        _mark_peer_success(reviewer_url)
        return {
            "status": "ok",
            "model": resolved_model,
            "elapsed_s": elapsed,
            "response": full_resp,
            "routed_via": f"{node_label.replace('-', '_')}_DIRECT",
            "tok_s": tok_s,
            "eval_count": usage.get("completion_tokens", 0),
            "prompt_eval_count": usage.get("prompt_tokens", 0),
        }
    except Exception as exc_peer:
        _mark_peer_failure(reviewer_url)
        if not allow_fallback:
            _log_stream(
                f"ROUTING-{node_label}",
                f"{node_label} ({reviewer_url}) non ha risposto ({exc_peer}): messo in cooldown 180s senza invadere il primario.",
                node=node_label,
            )
            return {
                "status": "error",
                "model": resolved_model,
                "elapsed_s": round(time.perf_counter() - t0, 2),
                "routed_via": f"{node_label.replace('-', '_')}_DIRECT",
                "error": f"{node_label}: {exc_peer}",
            }
        _log_stream(
            f"ROUTING-{node_label}",
            f"{node_label} ({reviewer_url}) non ha risposto ({exc_peer}): messo in cooldown e fallback su CP locale.",
            node=node_label,
        )
        return execute_omen_prompt(prompt, model=model or resolved_model, timeout=timeout, num_predict=num_predict, num_ctx=num_ctx)


def execute_omen_prompt(
    prompt: str,
    model: str,
    timeout: int = 90,
    node_url: str = OMEN_NODE_URL,
    num_predict: Optional[int] = None,
    num_ctx: Optional[int] = None,
) -> Dict[str, Any]:
    """Invia un prompt al cluster sovrano con routing intelligente e fallback resiliente.
    
    - Con INFERENCE_BACKEND=strata: instrada esclusivamente sul Control Plane locale (Strata).
    - Modelli 40B (flint): tenta prioritariamente ASUS se online; se non disponibile,
      esegue direttamente su HP OMEN 16 con timeout esteso (240s) accettando offload CPU/RAM.
    - Modelli 24B/8B/9B: esegue su HP OMEN 16 con firma ECDSA crittografica; gestisce
      retry in caso di nodo temporaneamente occupato (503).
    """
    if os.getenv("INFERENCE_BACKEND", "").strip().lower() == "strata":
        return _execute_via_local_cp(prompt, model=model, timeout=timeout, num_predict=num_predict)

    is_flint = "flint" in model.lower()

    # 1. Routing prioritario su ASUS se disponibile (48GB RAM, RTX 5060, Ollama locale)
    if ASUS_PRIMARY and _is_asus_available():
        t0 = time.perf_counter()
        asus_timeout = max(timeout, 380) if is_flint else max(timeout, 180)
        num_ctx_val = num_ctx or int(os.getenv("ASUS_FLINT_CTX", "10240" if is_flint else "8192"))
        if num_predict is not None:
            num_predict_val = num_predict
        else:
            num_predict_val = 7168 if is_flint else 4608
        try:
            _log_stream("ROUTING", f"Inoltro prompt ({model}) verso ASUS Ollama (timeout {asus_timeout}s, num_ctx {num_ctx_val}, num_predict {num_predict_val})...", node="ASUS-V16")
            mesh_payload = json.dumps({
                "model": model,
                "messages": [
                    {"role": "user", "content": prompt}
                ],
                "stream": False,
                "options": {
                    "num_ctx": num_ctx_val,
                    "num_predict": num_predict_val,
                    "temperature": 0.1,
                },
            }).encode("utf-8")
            mesh_req = urllib.request.Request(
                f"{ASUS_OLLAMA_URL}/api/chat",
                data=mesh_payload,
                headers={"Content-Type": "application/json"},
            )
            with urllib.request.urlopen(mesh_req, timeout=asus_timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            msg = data.get("message", {})
            resp_str = msg.get("content", "") or data.get("response", "")
            thinking_str = msg.get("thinking", "") or data.get("thinking", "")
            if thinking_str and resp_str:
                full_resp = f"<think>\n{thinking_str}\n</think>\n\n{resp_str}"
            elif resp_str:
                full_resp = resp_str
            else:
                full_resp = f"<think>\n{thinking_str}\n</think>" if thinking_str else ""
            elapsed = round(time.perf_counter() - t0, 2)
            eval_count = data.get("eval_count", 0)
            eval_dur_ns = data.get("eval_duration", 0)
            eval_dur_s = round(eval_dur_ns / 1e9, 2)
            tok_s = round(eval_count / (eval_dur_ns / 1e9), 2) if eval_dur_ns > 0 else 0.0
            prompt_eval_count = data.get("prompt_eval_count", 0)
            prompt_eval_dur_ns = data.get("prompt_eval_duration", 0)
            prompt_tok_s = round(prompt_eval_count / (prompt_eval_dur_ns / 1e9), 1) if prompt_eval_dur_ns > 0 else 0.0

            return {
                "status": "ok",
                "model": model,
                "elapsed_s": elapsed,
                "response": full_resp,
                "routed_via": "ASUS_OLLAMA",
                "tok_s": tok_s,
                "eval_count": eval_count,
                "eval_duration_s": eval_dur_s,
                "prompt_eval_count": prompt_eval_count,
                "prompt_tok_s": prompt_tok_s,
            }
        except Exception as exc_asus:
            _log_stream("ROUTING", f"ASUS non ha risposto ({exc_asus}): failover automatico su HP OMEN 16...", node="OMEN-16")

    # 2. Esecuzione su HP OMEN 16 (via Node API :8081/execute con firma ECDSA)
    effective_timeout = max(timeout, 240) if is_flint else timeout
    if is_flint:
        _log_stream(
            "ROUTING",
            f"ASUS non disponibile: esecuzione 40B ({model}) su HP OMEN 16 (CPU/GPU offload, timeout {effective_timeout}s)...",
            node="OMEN-16",
        )

    identity = generate_or_load_identity()
    max_retries = 12
    last_exc = None
    t0 = time.perf_counter()

    for attempt in range(max_retries):
        task_id = f"omen-allnight-{int(time.time() * 1000)}-{attempt}"
        task_body: Dict[str, Any] = {"task_id": task_id, "model": model, "prompt": prompt}
        node_options = {k: v for k, v in (("num_ctx", num_ctx), ("num_predict", num_predict)) if v is not None}
        if node_options:
            task_body["options"] = node_options
        payload = json.dumps(task_body).encode("utf-8")
        hdrs = {"Content-Type": "application/json"}
        hdrs.update(
            make_request_headers(
                identity["node_id"],
                identity["public_key"],
                identity["_private_key"],
                body=payload,
            )
        )
        req = urllib.request.Request(f"{node_url}/execute", data=payload, headers=hdrs)
        try:
            with urllib.request.urlopen(req, timeout=effective_timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            resp_str = data.get("response", "")
            if resp_str.startswith("[OLLAMA ERROR]") or "Internal Server Error" in resp_str:
                raise RuntimeError(resp_str)
            elapsed = round(time.perf_counter() - t0, 2)
            return {
                "status": "ok",
                "model": model,
                "elapsed_s": elapsed,
                "response": resp_str,
                "routed_via": "OMEN_NODE",
                "prompt_eval_count": data.get("prompt_eval_count"),
                "eval_count": data.get("eval_count", 0),
            }
        except urllib.error.HTTPError as http_err:
            last_exc = http_err
            if http_err.code in (503, 502, 504) and attempt < max_retries - 1:
                # Nodo occupato da altro task o caricamento pesi 40B in corso: attesa slot libero
                _log_stream("QUEUE", f"Nodo occupato ({http_err.code}): attesa slot libero ({attempt + 1}/{max_retries})...", node="OMEN-16")
                time.sleep(8.0)
                continue
            break
        except Exception as exc:
            last_exc = exc
            break

    # 3. Fallback secondario su ASUS se non era flint ed è online
    if not is_flint and _is_asus_available():
        try:
            _log_stream("ROUTING", f"OMEN ha fallito ({str(last_exc)[:200]}): fallback secondario su ASUS Ollama per {model}...", node="ASUS-V16")
            mesh_payload = json.dumps({
                "model": model,
                "prompt": prompt,
                "stream": False,
                "options": {
                    "num_ctx": 32768,
                },
            }).encode("utf-8")
            mesh_req = urllib.request.Request(
                f"{ASUS_OLLAMA_URL}/api/generate",
                data=mesh_payload,
                headers={"Content-Type": "application/json"},
            )
            with urllib.request.urlopen(mesh_req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            elapsed = round(time.perf_counter() - t0, 2)
            return {
                "status": "ok",
                "model": model,
                "elapsed_s": elapsed,
                "response": data.get("response", ""),
                "routed_via": "ASUS_FALLBACK",
            }
        except Exception:
            pass

    elapsed = round(time.perf_counter() - t0, 2)
    return {
        "status": "error",
        "model": model,
        "elapsed_s": elapsed,
        "error": f"OMEN: {last_exc}",
    }


# =============================================================================
# FASE 1: TEST & AUDIT SUITE
# =============================================================================
def _code_fingerprint() -> str:
    """Impronta del codice rilevante (HEAD + mtime di shared/, tests/, scripts/): se invariata si salta pytest."""
    import hashlib
    h = hashlib.sha256()
    try:
        h.update(subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(ROOT), capture_output=True, text=True, timeout=5).stdout.encode())
    except Exception:
        pass
    for sub in ("shared", "tests", "scripts"):
        for f in sorted((ROOT / sub).glob("*.py")):
            h.update(f"{f.name}:{f.stat().st_mtime_ns}".encode())
    return h.hexdigest()


AUDIT_FINGERPRINT_FILE = NIGHTLY_DIR / "audit_fingerprint.json"


def _read_audit_fingerprint() -> Dict[str, Any]:
    try:
        return json.loads(AUDIT_FINGERPRINT_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _write_audit_fingerprint(fingerprint: str, passed: bool) -> None:
    try:
        AUDIT_FINGERPRINT_FILE.parent.mkdir(parents=True, exist_ok=True)
        AUDIT_FINGERPRINT_FILE.write_text(json.dumps({"fingerprint": fingerprint, "passed": passed}), encoding="utf-8")
    except Exception:
        pass


def run_test_and_audit() -> Dict[str, Any]:
    """Esegue controlli di regressione, licensing e watchdog del nodo OMEN."""
    _log("AUDIT", "Avvio audit di integrità e test di sistema...")
    t0 = time.perf_counter()

    # 1.1 Fast Pytest Run
    test_files = [
        "tests/test_task_scheduler_rfc0043.py",
        "tests/test_resumable_state_machine_rfc0044.py",
        "tests/test_devstudio_service.py",
        "tests/test_hermes_memory.py",
        "tests/test_universal_model_parser.py",
        "tests/test_codebase_journal.py",
    ]
    existing_tests = [f for f in test_files if (ROOT / f).exists()]
    pytest_res = {"passed": False, "count": 0, "output": ""}
    fingerprint = _code_fingerprint()
    last = _read_audit_fingerprint()
    if existing_tests and last and last.get("fingerprint") == fingerprint and last.get("passed"):
        pytest_res = {"passed": True, "count": 0, "output": "invariato dall'ultimo audit: pytest saltato", "skipped": True}
        existing_tests = []
    if existing_tests:
        import importlib.util
        if importlib.util.find_spec("pytest") is not None:
            cmd = [sys.executable, "-m", "pytest"] + existing_tests + ["-q"]
        else:
            unit_tests = [t for t in existing_tests if t != "tests/test_devstudio_service.py"]
            cmd = [sys.executable, "-m", "unittest"] + unit_tests
        try:
            p = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, timeout=60)
            pytest_res["passed"] = p.returncode == 0
            combined_out = ((p.stdout or "") + "\n" + (p.stderr or "")).strip()
            pytest_res["output"] = combined_out[-200:]
        except Exception as e:
            pytest_res["output"] = f"Test runner error: {e}"
        _write_audit_fingerprint(fingerprint, pytest_res["passed"])

    # 1.2 OMEN Hardware Watchdog
    node_audit = {"online": False, "ac_line": False, "battery_pct": 0, "vram_gb": 0.0, "latency_ms": 0.0}
    try:
        t_ping = time.perf_counter()
        req = urllib.request.Request(f"{OMEN_NODE_URL}/status")
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            node_audit["online"] = True
            node_audit["latency_ms"] = round((time.perf_counter() - t_ping) * 1000, 1)
            node_audit["ac_line"] = data.get("power", {}).get("ac_line", data.get("ac_line", False))
            node_audit["battery_pct"] = data.get("power", {}).get("battery_pct", data.get("battery_pct", 0))
            node_audit["vram_gb"] = data.get("vram_gb", 0.0)
    except Exception as exc:
        node_audit["error"] = str(exc)

    elapsed = round(time.perf_counter() - t0, 2)
    audit_record = {
        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "elapsed_s": elapsed,
        "pytest": pytest_res,
        "omen_node": node_audit,
    }

    with open(AUDIT_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(audit_record) + "\n")

    _log("AUDIT", f"Audit completato in {elapsed}s (Pytest: {pytest_res['passed']}, OMEN Latency: {node_audit.get('latency_ms')}ms)")
    return audit_record


# =============================================================================
# FASE 2: SVILUPPO AUTONOMO & DISTILLAZIONE CoT
# =============================================================================
def run_autonomous_dev_distillation(
    cycles: int = 1,
    executor_fn: Optional[Callable[..., Dict[str, Any]]] = None,
    label: str = "DEV",
) -> Dict[str, Any]:
    """Genera e valida codice sul motore assegnato (OMEN di default, oppure ASUS in parallelo) con verifica AST e riflessione Harness²."""
    _log(label, f"Avvio sviluppo autonomo e distillazione ({cycles} task)...")
    t0 = time.perf_counter()
    distilled = 0
    results = []
    exec_call = executor_fn or execute_omen_prompt

    for i in range(cycles):
        task_info = _pick_next_dev_task()
        model = random.choice(CODE_MODELS)
        _log(label, f"Esecuzione task '{task_info['topic']}' su modello {model}...")

        res = exec_call(task_info["prompt"], model=model, timeout=DEV_TIMEOUT)
        node = res.get("routed_via", "unknown")
        if res.get("status") == "ok":
            parsed = UniversalModelParser.parse(res["response"])
            valid_blocks = [b.code for b in parsed.code_blocks if b.is_valid_ast]

            # Validazione sintattica diretta AST
            ast_ok = False
            first_code = valid_blocks[0] if valid_blocks else ""
            if first_code:
                try:
                    ast.parse(first_code)
                    ast_ok = True
                except SyntaxError:
                    ast_ok = False

            effective_cot = (parsed.reasoning_cot or "").strip()
            if ast_ok and not effective_cot:
                # Su Strata con think=False il modello puo' produrre codice AST valido + docstring/spiegazione senza tag <think>
                prose = str(res.get("response") or "")
                if "```" in prose:
                    prose = prose.split("```", 1)[0].strip()
                if len(prose) >= 20:
                    effective_cot = prose[:1200]
                else:
                    try:
                        mod_doc = ast.get_docstring(ast.parse(first_code)) or ""
                    except Exception:
                        mod_doc = ""
                    effective_cot = mod_doc.strip() or f"Implementazione diretta AST-validata per: {task_info['topic']}"

            if ast_ok and effective_cot:
                # Triage System 1 (Laya): l'AST valido dice solo che il codice si PARSA,
                # non che affronti davvero il task (uno stub vuoto o un rifiuto passano
                # comunque il check AST). Laya giudica in ~30-50ms senza toccare lo slot
                # Ollama; se è offline o incerto non blocca mai la distillazione (fail-open).
                laya_accept, laya_note = True, ""
                try:
                    from shared.laya_client import decide_noul
                    t_laya = time.perf_counter()
                    judgment = decide_noul(
                        f"Task: {task_info['topic']}\n\nRagionamento: {effective_cot[:800]}\n\nCodice:\n{first_code[:1500]}",
                        "Il codice e il ragionamento affrontano concretamente il task richiesto, "
                        "con una logica non banale (non uno stub vuoto, un placeholder o un rifiuto)?",
                        min_confidence=0.6,
                    )
                    laya_ms = round((time.perf_counter() - t_laya) * 1000, 1)
                    if judgment and not judgment.get("abstention") and judgment.get("confidence", 0) >= 0.6:
                        laya_accept = judgment["is_yes"]
                        laya_note = f" [laya noul={judgment['noul']:.2f} conf={judgment['confidence']:.2f} {laya_ms}ms]"
                except Exception:
                    pass

                if laya_accept:
                    entry = {
                        "id": f"cot-{int(time.time() * 1000)}",
                        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                        "topic": task_info["topic"],
                        "model": model,
                        "elapsed_s": res["elapsed_s"],
                        "reasoning_cot": effective_cot,
                        "code": first_code,
                        "ast_valid": True,
                    }
                    with _COT_WRITE_LOCK:
                        with open(COT_DATASET, "a", encoding="utf-8") as f:
                            f.write(json.dumps(entry) + "\n")
                    distilled += 1
                    results.append({"topic": task_info["topic"], "model": model, "node": node, "valid": True})
                    _log(label, f"✓ Task '{task_info['topic']}' distillato e verificato AST con successo.{laya_note}", node=node)
                else:
                    results.append({"topic": task_info["topic"], "model": model, "node": node, "valid": False, "reason": f"Scartato dal triage Laya{laya_note}"})
                    _log(label, f"✗ Task '{task_info['topic']}' scartato dal triage Laya (qualità insufficiente).{laya_note}", node=node)
            else:
                results.append({"topic": task_info["topic"], "model": model, "node": node, "valid": False, "reason": "No CoT or AST invalid"})
                _log(label, f"○ Task '{task_info['topic']}' senza CoT o AST non valido (modello {model}).", node=node)
        else:
            results.append({"topic": task_info["topic"], "model": model, "node": node, "valid": False, "error": res.get("error")})
            _log(label, f"✗ Task '{task_info['topic']}' errore di rete su modello {model}: {res.get('error')}", node=node)

        time.sleep(2)

    # Riflessione Harness² per auto-miglioramento continuo
    harness_draft = None
    try:
        reflector = HarnessReflector()
        harness_draft = reflector.reflect_on_dev_cycle({
            "distilled_count": distilled,
            "timestamp": datetime.datetime.now().isoformat(),
            "results": results,
        })
        if harness_draft:
            _log("DEV", f"Generato draft inerte Forge: {harness_draft.get('id')}")
    except Exception as exc:
        _log("DEV", f"Riflessione Harness² non critica: {exc}")

    elapsed = round(time.perf_counter() - t0, 2)
    return {
        "distilled_count": distilled,
        "elapsed_s": elapsed,
        "tasks": results,
        "harness_draft": harness_draft.get("id") if harness_draft else None,
    }


def leggi_env(percorso: Path) -> dict:
    """Carica variabili chiave dal file .env del repository."""
    valori: dict[str, str] = {}
    try:
        righe = percorso.read_text(encoding="utf-8").splitlines()
    except OSError:
        return valori
    for linea in righe:
        linea = linea.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        chiave, _, valore = linea.partition("=")
        valori[chiave.strip()] = valore.split(" #", 1)[0].strip().strip('"').strip("'")
    return valori


# =============================================================================
# FASE 3: SOGNI NOTTURNI & IDENTITÀ ANNA
# =============================================================================
def run_nightly_dreams() -> Dict[str, Any]:
    """Attiva la riflessione sull'identità di Anna e la sintesi di sogni onirici."""
    _log("DREAM", "Esecuzione sogni notturni & consolidamento identità...")
    t0 = time.perf_counter()

    env_vals = leggi_env(_RUNTIME_ENV_FILE)
    network_token = env_vals.get("NETWORK_ADMIN_TOKEN", "")

    # 3.1 Trigger Sogno Identità via Control Plane (Anna Persona Dream o Nightly Tick)
    persona_res = {"triggered": False, "status": "unknown"}
    hdrs = {"Content-Type": "application/json"}
    if network_token:
        hdrs["X-Hyperspace-Network-Token"] = network_token

    try:
        cp_base = _active_cp_url()
        req = urllib.request.Request(f"{cp_base}/dreams/nightly/tick", data=b"{}", headers=hdrs, method="POST")
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            persona_res["triggered"] = True
            persona_res["report"] = data
            _log("DREAM", f"Tick sogni CP ({cp_base}): HTTP {resp.status} - {data.get('esito', data.get('motivo', 'ok'))}")
    except Exception as exc:
        persona_res["error"] = str(exc)
        _log("DREAM", f"Tick sogni CP info: {exc}")

    # 3.2 Sintesi Scena Onirica & Schizzo (shared.dream_visual)
    visual_dream = None
    try:
        dream_prompt = build_dream_prompt("Identità Anna v8: sono pronta a interagire nella stanza.")
        res = execute_omen_prompt(dream_prompt, model="qwen4-35b", timeout=90)
        if res.get("status") == "ok":
            parsed = parse_dream(res["response"])
            if parsed:
                ok, reason = filtra_dream(parsed, autore="anna")
                if ok:
                    visual_dream = {
                        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                        "author": "anna",
                        "scena": parsed["scena"],
                        "disegno": parsed["disegno"],
                    }
                    with open(DREAM_LOG, "a", encoding="utf-8") as f:
                        f.write(json.dumps(visual_dream) + "\n")
                    _log("DREAM", f"✓ Scena onirica: '{parsed['scena'][:60]}...' | Disegno: '{parsed['disegno'][:60]}...'")
    except Exception as exc:
        _log("DREAM", f"Visual dream error: {exc}")

    elapsed = round(time.perf_counter() - t0, 2)
    return {
        "elapsed_s": elapsed,
        "persona_dream": persona_res,
        "visual_dream": visual_dream,
    }


# =============================================================================
# FASE 4: GENERAZIONE IMMAGINI COMFYUI
# =============================================================================
def run_image_generation(dream_prompt_hint: Optional[str] = None) -> Dict[str, Any]:
    """Crea ed esegue un job artistico tramite ComfyUI su MPS o porta 8188."""
    _log("IMAGE", "Controllo disponibilità ComfyUI e generazione artistica...")
    t0 = time.perf_counter()

    # Verifica se ComfyUI risponde
    comfy_online = False
    try:
        req = urllib.request.Request(f"{COMFYUI_URL}/system_stats")
        with urllib.request.urlopen(req, timeout=3) as resp:
            comfy_online = resp.status == 200
    except Exception:
        pass

    if not comfy_online:
        _log("IMAGE", f"ComfyUI non attivo su {COMFYUI_URL}. Job registrato in coda per esecuzione successiva.")
        return {"executed": False, "reason": "comfyui_offline"}

    scenario = random.choice(IMAGE_SCENARIOS)
    prompt_text = dream_prompt_hint or scenario["prompt"]

    job = nuovo_job(
        prompt=prompt_text,
        richiedente="omen-nightly",
        canale="nightly",
        famiglia=scenario["family"],
        larghezza=512,
        altezza=512,
        passi=8,
        seed=random.randint(1, 999999),
    )

    try:
        # Usa euler sampler per esecuzione fluida su MPS
        wf = workflow(job, modello={"sampler": "euler", "scheduler": "normal"})
        payload = json.dumps({"prompt": wf, "client_id": "hyperspace-allnight"}).encode("utf-8")
        req = urllib.request.Request(
            f"{COMFYUI_URL}/prompt",
            data=payload,
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            p_data = json.loads(resp.read().decode("utf-8"))

        prompt_id = p_data.get("prompt_id")
        _log("IMAGE", f"Job inviato a ComfyUI (prompt_id={prompt_id}). Attesa render...")

        # Polling del risultato fino a 60 secondi
        rendered_images = []
        for _ in range(30):
            time.sleep(2)
            try:
                h_req = urllib.request.Request(f"{COMFYUI_URL}/history/{prompt_id}")
                with urllib.request.urlopen(h_req, timeout=5) as h_resp:
                    h_data = json.loads(h_resp.read().decode("utf-8"))
                    if prompt_id in h_data:
                        outputs = h_data[prompt_id].get("outputs", {})
                        for node_out in outputs.values():
                            for img_info in node_out.get("images", []):
                                fn = img_info.get("filename")
                                if fn:
                                    rendered_images.append(fn)
                        break
            except Exception:
                pass

        elapsed = round(time.perf_counter() - t0, 2)
        record = {
            "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "job_id": job["id"],
            "prompt_id": prompt_id,
            "title": scenario["title"],
            "prompt": prompt_text,
            "rendered_images": rendered_images,
            "elapsed_s": elapsed,
        }
        with open(IMAGE_LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps(record) + "\n")

        _log("IMAGE", f"✓ Generazione completata in {elapsed}s: {len(rendered_images)} immagini prodotte.")
        return {"executed": True, "job_id": job["id"], "images": rendered_images, "elapsed_s": elapsed}
    except Exception as exc:
        _log("IMAGE", f"Errore durante la generazione immagine: {exc}")
        return {"executed": False, "error": str(exc)}


# =============================================================================
# RESUMABLE STATE MACHINE CICLO NOTTURNO
# =============================================================================
def run_single_allnight_cycle() -> Dict[str, Any]:
    """Esegue un ciclo notturno completo coordinato dalla State Machine con WAL."""
    _log("NIGHTLY", "========================================================")
    _log("NIGHTLY", " INIZIO CICLO NOTTURNO SOVRANO (HP OMEN 16 & MESH)")
    _log("NIGHTLY", "========================================================")
    t0 = time.perf_counter()

    if not is_thermal_safe():
        _log("NIGHTLY", "Pausa di raffreddamento termico attiva. Ciclo rimandato.")
        return {"status": "thermal_pause"}

    # Inizializza CheckpointStore e State Machine
    wal_dir = NIGHTLY_DIR / "wal"
    store = CheckpointStore(wal_dir)
    machine = ResumableStateMachine(store)

    def _peer_dev_executor(prompt: str, model: str = "", timeout: int = 240, **kwargs: Any) -> Dict[str, Any]:
        # Nei task paralleli di bilanciamento non invadiamo mai lo slot single-slot del primario.
        return execute_reviewer_prompt(prompt, model=model, timeout=timeout, allow_fallback=False, **kwargs)

    def _run_promote_pass(tag: str = "PROMOTE") -> Dict[str, Any]:
        if os.environ.get("HYPERSPACE_AUTO_PROMOTE", "1") != "1":
            return {"skipped": "HYPERSPACE_AUTO_PROMOTE!=1"}
        peer_label = _reviewer_node_label()
        try:
            from scripts.diagnostics.auto_promote_prototypes import run_auto_promotion
            rep = run_auto_promotion(
                apply=True,
                max_promotions=3,
                max_tested=10,
                min_nodes=int(os.getenv("ALLNIGHT_PROMOTE_MIN_NODES", "350")),
                executor=execute_reviewer_prompt,
                backfill=3,
                require_review_approval=True,
                min_test_methods=int(os.getenv("ALLNIGHT_PROMOTE_MIN_TESTS", "3")),
            )
            deferred = len(rep.get("deferred_review") or [])
            _log(
                tag,
                f"Promozione automatica ({peer_label}, strict-review): {len(rep['promoted'])} promossi, "
                f"{len(rep['rolled_back'])} annullati, {deferred} rinviati, {rep['tested']} testati, "
                f"{rep['backfilled']} test recuperati in {rep['elapsed_s']}s"
                f"{' (tetto di tempo raggiunto)' if rep['time_exhausted'] else ''}",
                node=peer_label,
            )
            return rep
        except Exception as exc:
            _log(tag, f"Promozione automatica fallita (ciclo non interrotto): {exc}")
            return {"error": str(exc)}

    # Registra i 6 passi atomici della pipeline notturna (con bilanciamento parallelo primario + reviewer)
    def step_audit(state: RunState) -> Dict[str, Any]:
        return {"audit": run_test_and_audit()}

    def step_dev(state: RunState) -> Dict[str, Any]:
        if not _dual_engine_enabled():
            return {"dev": run_autonomous_dev_distillation(cycles=1)}
        peer_label = _reviewer_node_label()
        _log("PARALLEL", f"Avvio fase parallela 1: PRIMARY=Dev/Prototipazione || {peer_label}=Validazione & Promozione (+ Dev di bilanciamento se coda vuota)", node="MESH-BALANCER")

        def _peer_phase1() -> Dict[str, Any]:
            prom = _run_promote_pass(f"PROMOTE-{peer_label}")
            if isinstance(prom, dict) and not prom.get("error") and prom.get("tested", 0) == 0 and prom.get("backfilled", 0) == 0:
                if _peer_in_cooldown(_reviewer_strata_url()):
                    _log("PARALLEL", f"{peer_label} in cooldown: salto task Dev parallelo per non sovraccaricare il primario.", node=peer_label)
                else:
                    _log("PARALLEL", f"Coda promozione vuota: assegno subito task Dev/CoT parallelo a {peer_label}.", node=peer_label)
                    prom["dev_overflow"] = run_autonomous_dev_distillation(
                        cycles=1,
                        executor_fn=_peer_dev_executor,
                        label=f"DEV-{peer_label}",
                    )
            return prom

        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            fut_primary = pool.submit(run_autonomous_dev_distillation, 1)
            fut_peer = pool.submit(_peer_phase1)
            dev_res = fut_primary.result()
            promote_res = fut_peer.result()
        return {"dev": dev_res, "promote_parallel": promote_res}

    def step_research(state: RunState) -> Dict[str, Any]:
        epic_mode = os.getenv("ALLNIGHT_EPIC_MODE", "1").strip().lower() in ("1", "true", "yes")
        if epic_mode:
            from shared.epic_research_engine import EpicResearchEngine
            _log("EPIC", "Avvio step Mega-Epic multi-layer (ASUS 256k Direct Architect + OMEN Red-Team avversariale)...", node="MESH-BALANCER")
            epic_engine = EpicResearchEngine()
            epic_rec = epic_engine.execute_next_epic_step(
                primary_executor_fn=execute_primary_strata_direct,
                reviewer_executor_fn=_peer_dev_executor if _dual_engine_enabled() else None,
                log_fn=lambda msg: _log("EPIC", msg, node="PRIMARY-BRAIN"),
            )
            rt = epic_rec.get("redteam") or {}
            _log(
                "EPIC",
                f"✓ Epic `{epic_rec.get('epic_id')}` fase {epic_rec.get('phase_index', 0) + 1}/{epic_rec.get('total_phases', 4)} (`{epic_rec.get('phase')}`): "
                f"status={epic_rec.get('status')} files={epic_rec.get('files_written')} "
                f"tests={epic_rec.get('tests_passed')}/{epic_rec.get('tests_failed')} "
                f"repaired={epic_rec.get('intracyle_repaired')} rollback={epic_rec.get('rolled_back')} "
                f"advanced={epic_rec.get('advanced')} completed={epic_rec.get('completed')} "
                f"redteam={rt.get('executed', False)} in {epic_rec.get('elapsed_s')}s",
                node="PRIMARY-BRAIN",
            )
            return {"research": epic_rec, "epic": epic_rec}

        filone = ALLNIGHT_RESEARCH_PILLAR or "auto (rotazione pesata)"
        _log("RESEARCH", f"Approfondimento autonomo AGI, Coscienza Sintetica & Decision Models (filone: {filone})...")
        from shared.agi_research_engine import AGIResearchEngine

        primary_done = threading.Event()

        def _primary_research() -> Dict[str, Any]:
            try:
                engine = AGIResearchEngine()
                rec = engine.execute_study_cycle(pillar_id=ALLNIGHT_RESEARCH_PILLAR or None, omen_executor_fn=execute_omen_prompt)
                _log("RESEARCH", f"✓ Studio completato: {rec.get('domain')} (AST valid: {rec.get('ast_valid')}, tests: {rec.get('tests_passed')})")
                return rec
            finally:
                primary_done.set()

        if not _dual_engine_enabled():
            return {"research": _primary_research()}

        peer_label = _reviewer_node_label()
        _log("PARALLEL", f"Avvio fase parallela 2: PRIMARY=Ricerca AGI || {peer_label}=Distillazione CoT continua finché Ricerca è attiva", node="MESH-BALANCER")

        def _peer_continuous_dev() -> List[Dict[str, Any]]:
            runs: List[Dict[str, Any]] = []
            max_peer_tasks = int(os.getenv("ALLNIGHT_PEER_MAX_TASKS", "3"))
            while len(runs) < max_peer_tasks:
                if _peer_in_cooldown(_reviewer_strata_url()):
                    _log("PARALLEL", f"{peer_label} in cooldown: interrompo loop Dev parallelo per questo ciclo.", node=peer_label)
                    break
                res = run_autonomous_dev_distillation(
                    cycles=1,
                    executor_fn=_peer_dev_executor,
                    label=f"DEV-{peer_label}",
                )
                runs.append(res)
                if primary_done.is_set() or _peer_in_cooldown(_reviewer_strata_url()):
                    break
            return runs

        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            fut_primary = pool.submit(_primary_research)
            fut_peer = pool.submit(_peer_continuous_dev)
            record = fut_primary.result()
            dev_peer = fut_peer.result()
        return {"research": record, "dev_peer": dev_peer}

    def step_dream(state: RunState) -> Dict[str, Any]:
        return {"dream": run_nightly_dreams()}

    def step_image(state: RunState) -> Dict[str, Any]:
        if not ENABLE_IMAGE_GENERATION:
            _log("IMAGE", "Generazione immagini fermata: risorse calcolo allocate al 100% per ricerca e modelli Qwen4 35B / Flint 1.1.", node="PRIMARY-BRAIN")
            return {"image": {"executed": False, "status": "stopped_by_user", "reason": "Test fermato: risorse dedicate a Qwen4 35B / Flint 1.1"}}
        dream_hint = (state.payload.get("dream", {}).get("visual_dream") or {}).get("disegno")
        return {"image": run_image_generation(dream_prompt_hint=dream_hint)}

    machine.register_step(0, "audit", step_audit)
    machine.register_step(1, "dev", step_dev)
    machine.register_step(2, "research", step_research)
    machine.register_step(3, "dream", step_dream)

    def step_promote(state: RunState) -> Dict[str, Any]:
        return {"promote": _run_promote_pass("PROMOTE")}

    machine.register_step(4, "image", step_image)
    machine.register_step(5, "promote", step_promote)

    cycle_id = f"cycle-{int(time.time())}"
    cycle_report: Dict[str, Any] = {
        "cycle_id": cycle_id,
        "started_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "phases": {},
    }

    try:
        current_state = machine.start_or_resume(cycle_id)
        while current_state.status == ExecutionStatus.RUNNING.value and current_state.step_index < 6:
            current_state = machine.step()

        elapsed = round(time.perf_counter() - t0, 2)
        cycle_report["completed_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
        cycle_report["total_elapsed_s"] = elapsed
        cycle_report["status"] = "success"
        cycle_report["phases"] = current_state.payload

        # Salva stato aggiornato per cruscotto e API
        STATE_FILE.write_text(json.dumps(cycle_report, indent=2), encoding="utf-8")
        _log("NIGHTLY", f"================ CICLO {cycle_id} COMPLETATO IN {elapsed}s ================\n")
        return cycle_report

    except Exception as exc:
        _log("NIGHTLY", f"Errore critico durante il ciclo notturno: {exc}")
        cycle_report["status"] = "failed"
        cycle_report["error"] = str(exc)
        STATE_FILE.write_text(json.dumps(cycle_report, indent=2), encoding="utf-8")
        return cycle_report


def get_nightly_status() -> Dict[str, Any]:
    """Legge lo stato attuale, metriche aggregate e cronologia del turno notturno."""
    state_data = {}
    if STATE_FILE.exists():
        try:
            state_data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass

    # Conteggio righe log
    audit_count = sum(1 for _ in open(AUDIT_LOG, "r", encoding="utf-8")) if AUDIT_LOG.exists() else 0
    cot_count = sum(1 for _ in open(COT_DATASET, "r", encoding="utf-8")) if COT_DATASET.exists() else 0
    dream_count = sum(1 for _ in open(DREAM_LOG, "r", encoding="utf-8")) if DREAM_LOG.exists() else 0
    img_count = sum(1 for _ in open(IMAGE_LOG, "r", encoding="utf-8")) if IMAGE_LOG.exists() else 0

    from shared.agi_research_engine import AGIResearchEngine
    research_st = AGIResearchEngine().get_research_status()

    return {
        "status": "online",
        "latest_cycle": state_data,
        "research": research_st,
        "metrics": {
            "total_audit_runs": audit_count,
            "total_cot_samples": cot_count,
            "total_dreams_synthesized": dream_count,
            "total_images_rendered": img_count,
            "total_agi_research_studies": research_st.get("total_studies", 0),
            "prototypes_count": research_st.get("prototypes_count", 0),
            "thermal_safe": is_thermal_safe(),
        },
    }


def main():
    parser = argparse.ArgumentParser(description="Motore Notturno Sovrano per HP OMEN 16 & Mesh HyperSpace")
    parser.add_argument("--env-file", default=str(_RUNTIME_ENV_FILE),
                        help="Profilo env caricato prima del routing (default: .env)")
    parser.add_argument("--once", action="store_true", help="Esegui un singolo ciclo notturno completo")
    parser.add_argument("--daemon", action="store_true", help="Esegui in loop continuo per tutta la notte")
    parser.add_argument("--interval", type=int, default=300, help="Intervallo fra i cicli in secondi (default: 300s)")
    parser.add_argument("--status", action="store_true", help="Stampa lo stato e le metriche aggregate")
    args = parser.parse_args()

    if args.status:
        st = get_nightly_status()
        print(json.dumps(st, indent=2))
        return

    if args.once:
        run_single_allnight_cycle()
    elif args.daemon:
        _log("DAEMON", f"Avvio turno notturno sovrano continuo (intervallo: {args.interval}s).")
        while True:
            try:
                if in_pause_window():
                    _log("DAEMON", f"Finestra di pausa {ALLNIGHT_PAUSE_WINDOW}: nessun ciclo, ricontrollo fra 300s.")
                    time.sleep(300)
                    continue
                run_single_allnight_cycle()
                _log("DAEMON", f"Pausa di {args.interval}s prima del prossimo ciclo...")
                time.sleep(args.interval)
            except KeyboardInterrupt:
                _log("DAEMON", "Turno notturno interrotto dall'operatore.")
                break
            except Exception as exc:
                _log("ERROR", f"Eccezione loop: {exc}")
                time.sleep(30)
    else:
        run_single_allnight_cycle()


if __name__ == "__main__":
    main()
