# SPDX-License-Identifier: Apache-2.0
"""Smart Fleet Tool Router — Zero-Oracle Multi-Node Tool-Calling Orchestrator.

Trasforma la diversità architetturale della flotta locale HyperSpace
(es. HP OMEN Gemma-4-26B + Mac M5 Ornith-1.5-9B + ASUS Qwen4-35B) in
un'accuratezza reale superiore a ogni singolo nodo, a costo API = $0:

1. Stage 0 (Schema/Type Gate deterministico, <1 ms):
   Valida ogni proposta di tool_calls contro lo schema OpenAI `tools`
   (JSON valido, nome funzione esistente, campi `required`, tipi base, `enum`).
2. Stage 1 (Dual-Node Parallel Quorum):
   Interroga in parallelo il nodo primario (A) e il nodo complementare (B).
   - Se entrambi sono sani e concordano sulla firma canonica -> ritorno immediato.
   - Se uno è schema-clean e l'altro ha violazioni di schema (non crash infra) ->
     ritorna il candidato schema-clean.
3. Stage 2 (Failover & Active Judge Arbitration, solo sui disaccordi):
   - Se un nodo crasha/va in timeout (`infra_error`), il 3° nodo (C) subentra.
   - Se A e B sono entrambi sani ma in disaccordo, il 3° nodo indipendente (C)
     agisce da Active Judge: riceve richiesta utente, schemi tool, Candidato A,
     Candidato B e diagnostica Schema Gate, e seleziona il vincitore (`A` o `B`)
     con fallback deterministico a voto di maggioranza / nodo primario.
"""
from __future__ import annotations

import concurrent.futures
import json
import re
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from shared.fast_weight_memory import FalconFastWeightMemory


INFRA_ERROR_MARKERS = (
    "http_500",
    "http_502",
    "http_503",
    "http_504",
    "request_error",
    "timed out",
    "timeout",
    "invalid_json_args",
    "connection refused",
)

TOOL_EXEC_ERROR_MARKERS = (
    "error",
    "exception",
    "traceback",
    "not found",
    "does not exist",
    "invalid",
    "failed",
    "cannot ",
    "no such file",
    "permission denied",
    "unauthorized",
    "missing required",
)


def _detect_multi_turn_state(messages: Sequence[Dict[str, Any]]) -> Tuple[bool, bool]:
    """Rileva (is_multi_turn, last_tool_had_error) dai messaggi OpenAI."""
    has_tool_history = False
    last_tool_err = False
    for msg in messages or []:
        if not isinstance(msg, dict):
            continue
        if msg.get("role") == "tool":
            has_tool_history = True
            content = str(msg.get("content") or "").lower()
            last_tool_err = any(m in content for m in TOOL_EXEC_ERROR_MARKERS)
        elif msg.get("role") == "user":
            # Nuovo turno utente: azzera il flag di errore del turno precedente
            last_tool_err = False
    return has_tool_history, last_tool_err


@dataclass(frozen=True)
class FleetNode:
    """Endpoint OpenAI-compatible di un nodo della flotta."""

    name: str
    base_url: str
    model: str
    timeout_s: float = 120.0
    headers: Dict[str, str] = field(default_factory=dict)


@dataclass
class CandidateResponse:
    """Risposta normalizzata di un singolo nodo per una chiamata tool-calling."""

    node_name: str
    tool_calls: List[Dict[str, Dict[str, Any]]] = field(default_factory=list)
    raw_content: str = ""
    error: Optional[str] = None
    elapsed_ms: float = 0.0
    schema_violations: int = 0
    violation_details: List[str] = field(default_factory=list)

    @property
    def is_infra_error(self) -> bool:
        if not self.error:
            return False
        low = self.error.lower()
        return any(m in low for m in INFRA_ERROR_MARKERS)


@dataclass
class RoutingDecision:
    """Esito completo e tracciabile della decisione del router."""

    chosen: CandidateResponse
    strategy: str  # quorum_agree | schema_gate_win | infra_failover | active_judge | majority_vote | primary_fallback
    calls_made: int
    candidates: Dict[str, CandidateResponse] = field(default_factory=dict)
    judge_winner: Optional[str] = None
    judge_reason: str = ""
    total_elapsed_ms: float = 0.0


def build_tool_schema_map(tools: Sequence[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """Indicizza gli schemi OpenAI `tools` per nome funzione."""
    out: Dict[str, Dict[str, Any]] = {}
    for item in tools or []:
        if not isinstance(item, dict):
            continue
        fn = item.get("function") if isinstance(item.get("function"), dict) else item
        name = fn.get("name")
        if isinstance(name, str) and name:
            params = fn.get("parameters")
            out[name] = params if isinstance(params, dict) else {}
    return out


def validate_tool_calls_against_schema(
    tool_calls: Sequence[Dict[str, Dict[str, Any]]],
    schema_map: Dict[str, Dict[str, Any]],
    error: Optional[str] = None,
) -> Tuple[int, List[str]]:
    """Gate deterministico (<1 ms): calcola penalità e dettagli contro lo schema OpenAI."""
    if error:
        low = error.lower()
        if any(m in low for m in INFRA_ERROR_MARKERS):
            return 100, [f"infra_error:{error[:120]}"]

    score = 0
    details: List[str] = []
    for idx, call in enumerate(tool_calls or []):
        if not isinstance(call, dict) or len(call) != 1:
            score += 10
            details.append(f"call[{idx}]:malformed_entry")
            continue
        fname, fargs = next(iter(call.items()))
        if fname not in schema_map:
            score += 10
            details.append(f"call[{idx}]:unknown_function:{fname}")
            continue
        if not isinstance(fargs, dict):
            score += 10
            details.append(f"call[{idx}]:non_dict_args:{fname}")
            continue

        params = schema_map[fname]
        props = params.get("properties") if isinstance(params.get("properties"), dict) else {}
        required = params.get("required") if isinstance(params.get("required"), list) else []

        for req_key in required:
            if req_key not in fargs or fargs[req_key] is None:
                score += 3
                details.append(f"{fname}:missing_required:{req_key}")

        for arg_name, arg_val in fargs.items():
            if arg_name not in props:
                score += 1
                details.append(f"{fname}:unexpected_param:{arg_name}")
                continue
            prop_spec = props[arg_name] if isinstance(props[arg_name], dict) else {}
            expected_type = prop_spec.get("type")
            enum_vals = prop_spec.get("enum")
            if isinstance(enum_vals, list) and enum_vals and arg_val not in enum_vals:
                score += 3
                details.append(f"{fname}.{arg_name}:enum_mismatch")
            if expected_type == "integer" and (isinstance(arg_val, bool) or not isinstance(arg_val, int)):
                score += 2
                details.append(f"{fname}.{arg_name}:expected_integer")
            elif expected_type == "number" and (isinstance(arg_val, bool) or not isinstance(arg_val, (int, float))):
                score += 2
                details.append(f"{fname}.{arg_name}:expected_number")
            elif expected_type == "boolean" and not isinstance(arg_val, bool):
                score += 2
                details.append(f"{fname}.{arg_name}:expected_boolean")
            elif expected_type == "array":
                if not isinstance(arg_val, list):
                    score += 2
                    details.append(f"{fname}.{arg_name}:expected_array")
                else:
                    items_spec = prop_spec.get("items") if isinstance(prop_spec.get("items"), dict) else {}
                    item_type = items_spec.get("type")
                    if item_type:
                        for idx_it, elem in enumerate(arg_val):
                            bad_item = (
                                (item_type == "integer" and (isinstance(elem, bool) or not isinstance(elem, int)))
                                or (item_type == "number" and (isinstance(elem, bool) or not isinstance(elem, (int, float))))
                                or (item_type == "boolean" and not isinstance(elem, bool))
                                or (item_type == "string" and not isinstance(elem, str))
                                or (item_type == "object" and not isinstance(elem, dict))
                                or (item_type == "array" and not isinstance(elem, list))
                            )
                            if bad_item:
                                score += 2
                                details.append(f"{fname}.{arg_name}[{idx_it}]:expected_{item_type}")
                                break
            elif expected_type == "object" and not isinstance(arg_val, dict):
                score += 2
                details.append(f"{fname}.{arg_name}:expected_object")
            elif expected_type == "string" and not isinstance(arg_val, str):
                score += 2
                details.append(f"{fname}.{arg_name}:expected_string")

    return score, details


def _normalize_value(val: Any) -> Any:
    if isinstance(val, float) and val.is_integer():
        return int(val)
    if isinstance(val, dict):
        return {k: _normalize_value(v) for k, v in sorted(val.items())}
    if isinstance(val, list):
        return [_normalize_value(x) for x in val]
    if isinstance(val, str):
        return val.strip()
    return val


def signature_exact(tool_calls: Sequence[Dict[str, Dict[str, Any]]]) -> Tuple[Tuple[str, str], ...]:
    """Firma canonica completa `(func_name, sorted_normalized_args_json)`."""
    pairs: List[Tuple[str, str]] = []
    for call in tool_calls or []:
        if isinstance(call, dict):
            for fname, fargs in call.items():
                pairs.append((fname, json.dumps(_normalize_value(fargs), sort_keys=True, ensure_ascii=False)))
    return tuple(sorted(pairs))


def signature_fn_names(tool_calls: Sequence[Dict[str, Dict[str, Any]]]) -> Tuple[str, ...]:
    """Firma multiset dei soli nomi funzione chiamati."""
    names: List[str] = []
    for call in tool_calls or []:
        if isinstance(call, dict):
            for fname in call.keys():
                names.append(fname)
    return tuple(sorted(names))


def parse_openai_tool_calls(message: Dict[str, Any]) -> Tuple[List[Dict[str, Dict[str, Any]]], Optional[str]]:
    """Converte `message.tool_calls` OpenAI nel formato canonico `[{name: args_dict}]`."""
    raw_calls = message.get("tool_calls") or []
    parsed: List[Dict[str, Dict[str, Any]]] = []
    for item in raw_calls:
        if not isinstance(item, dict):
            return [], "invalid_json_args: malformed tool_call object"
        fn = item.get("function") or {}
        fname = fn.get("name", "")
        raw_args = fn.get("arguments", "{}")
        if isinstance(raw_args, dict):
            args_obj = raw_args
        elif isinstance(raw_args, str):
            try:
                args_obj = json.loads(raw_args) if raw_args.strip() else {}
            except Exception as exc:
                return [], f"invalid_json_args: {exc}"
        else:
            return [], "invalid_json_args: unsupported arguments type"
        if not isinstance(args_obj, dict):
            return [], "invalid_json_args: arguments must decode to JSON object"
        parsed.append({fname: args_obj})
    return parsed, None


def call_openai_node(
    node: FleetNode,
    messages: Sequence[Dict[str, Any]],
    tools: Optional[Sequence[Dict[str, Any]]] = None,
    *,
    temperature: float = 0.0,
    max_tokens: int = 1024,
) -> CandidateResponse:
    """Esegue una richiesta OpenAI-compatible su un nodo della flotta."""
    payload: Dict[str, Any] = {
        "model": node.model,
        "messages": list(messages),
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    if tools:
        payload["tools"] = list(tools)
        payload["tool_choice"] = "auto"

    headers = {"Content-Type": "application/json", **node.headers}
    req = urllib.request.Request(
        node.base_url,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=node.timeout_s) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
    except urllib.error.HTTPError as exc:
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        detail = ""
        try:
            detail = exc.read().decode("utf-8", errors="replace")[:200]
        except Exception:
            pass
        return CandidateResponse(
            node_name=node.name,
            error=f"http_{exc.code}: {detail}",
            elapsed_ms=elapsed_ms,
        )
    except Exception as exc:
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return CandidateResponse(
            node_name=node.name,
            error=f"request_error: {exc}",
            elapsed_ms=elapsed_ms,
        )

    choices = body.get("choices") or []
    if not choices:
        return CandidateResponse(node_name=node.name, error="empty_choices", elapsed_ms=elapsed_ms)
    msg = choices[0].get("message") or {}
    content = str(msg.get("content") or "")
    tool_calls, parse_err = parse_openai_tool_calls(msg)
    return CandidateResponse(
        node_name=node.name,
        tool_calls=tool_calls,
        raw_content=content,
        error=parse_err,
        elapsed_ms=elapsed_ms,
    )


def build_judge_messages(
    user_messages: Sequence[Dict[str, Any]],
    tools: Sequence[Dict[str, Any]],
    cand_a: CandidateResponse,
    cand_b: CandidateResponse,
) -> List[Dict[str, str]]:
    """Costruisce un prompt compatto e deterministico per l'Active Judge (solo su disaccordi)."""
    compact_tools = []
    for t in tools or []:
        fn = t.get("function") if isinstance(t.get("function"), dict) else t
        params = fn.get("parameters") or {}
        compact_tools.append({
            "name": fn.get("name"),
            "description": str(fn.get("description") or "")[:220],
            "required": params.get("required") or [],
            "properties": {
                k: {
                    "type": v.get("type"),
                    **({"enum": v["enum"]} if isinstance(v, dict) and v.get("enum") else {}),
                }
                for k, v in (params.get("properties") or {}).items()
                if isinstance(v, dict)
            },
        })

    user_text = "\n".join(
        f"[{m.get('role', 'user')}]: {m.get('content', '')}"
        for m in user_messages
        if m.get("content")
    )

    system_prompt = (
        "You are a strict tool-calling verifier. Compare Candidate A and Candidate B against the "
        "user request and available tool schemas.\n"
        "Check:\n"
        "1. Relevance: If NO tool can satisfy the request (or required info is missing / tool is irrelevant), "
        "an empty tool_calls list [] is CORRECT.\n"
        "2. Completeness: If the user asks for multiple items/actions, ALL required tool calls must be present.\n"
        "3. Exactness: Function names, required parameters, types, units, and values must match the request.\n"
        "4. Schema diagnostics: Prefer candidates with 0 schema violations.\n"
        'Reply ONLY with strict JSON: {"winner": "A" or "B", "reason": "one short sentence"}'
    )
    user_prompt = (
        f"USER REQUEST:\n{user_text}\n\n"
        f"AVAILABLE TOOLS:\n{json.dumps(compact_tools, ensure_ascii=False)}\n\n"
        f"CANDIDATE A (schema_violations={cand_a.schema_violations}, details={cand_a.violation_details}):\n"
        f"{json.dumps(cand_a.tool_calls, ensure_ascii=False)}\n\n"
        f"CANDIDATE B (schema_violations={cand_b.schema_violations}, details={cand_b.violation_details}):\n"
        f"{json.dumps(cand_b.tool_calls, ensure_ascii=False)}\n\n"
        'Choose the single best candidate ("A" or "B"). JSON only:'
    )
    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]


def parse_judge_verdict(text: str) -> Tuple[Optional[str], str]:
    """Estrae `winner` ('A'|'B') e `reason` dalla risposta del Judge."""
    if not text:
        return None, ""
    cleaned = text.strip()
    # Strip optional thinking tags if present
    cleaned = re.sub(r"<think>.*?</think>", "", cleaned, flags=re.DOTALL | re.IGNORECASE).strip()
    # Try JSON extraction first
    match = re.search(r"\{[^{}]*\"winner\"[^{}]*\}", cleaned, flags=re.DOTALL)
    if match:
        try:
            obj = json.loads(match.group(0))
            w = str(obj.get("winner", "")).strip().upper()
            if w in ("A", "B"):
                return w, str(obj.get("reason", ""))[:200]
        except Exception:
            pass
    # Fallback regex
    m2 = re.search(r"\bwinner\b[^AB]*\b([AB])\b", cleaned, flags=re.IGNORECASE)
    if m2:
        return m2.group(1).upper(), cleaned[:160]
    return None, cleaned[:160]


class FalconAdaptivePreRouter:
    """Pre-router online Falcon-1 (<0.1 ms post-embed) per abbattere le chiamate medie.

    Dopo `warmup_steps` esempi osservati dal quorum completo, stima
    `[p_primary_ok, p_secondary_ok, p_risk]` e sceglie se uscire al 1° colpo
    (`falcon_fast_path`) o fare escalation al Dual-Node Quorum + Active Judge.
    Se l'embedder fallisce o è offline, degrada silenziosamente al quorum (fail-open).
    """

    def __init__(
        self,
        *,
        embed_dim: int = 384,
        escalation_threshold: float = 0.35,
        warmup_steps: int = 6,
        embed_url: str = "http://127.0.0.1:11434/api/embed",
        embed_model: str = "all-minilm",
        embedder: Optional[Callable[[str], Optional[Any]]] = None,
    ) -> None:
        self._lock = threading.Lock()
        self.mem = FalconFastWeightMemory(
            embed_dim, 3, variant="falcon1", beta=0.7, ridge_lambda=0.05
        )
        self.escalation_threshold = float(escalation_threshold)
        self.warmup_steps = max(0, int(warmup_steps))
        self.embed_url = embed_url
        self.embed_model = embed_model
        self._embedder = embedder
        self.steps = 0
        self.fast_path_hits = 0
        self.escalations = 0

    @staticmethod
    def _prompt_key(messages: Sequence[Dict[str, Any]], tools: Sequence[Dict[str, Any]]) -> str:
        user_parts = [
            str(m.get("content") or "")[:300]
            for m in (messages or [])
            if isinstance(m, dict) and m.get("role") == "user" and m.get("content")
        ]
        tool_names = []
        for t in tools or []:
            if isinstance(t, dict):
                fn = t.get("function") if isinstance(t.get("function"), dict) else t
                if isinstance(fn.get("name"), str):
                    tool_names.append(fn["name"])
        return f"tools:{','.join(tool_names[:12])} | query:{' '.join(user_parts[-2:])}"

    def embed(self, messages: Sequence[Dict[str, Any]], tools: Sequence[Dict[str, Any]]) -> Optional[Any]:
        key = self._prompt_key(messages, tools)
        if self._embedder is not None:
            try:
                return self._embedder(key)
            except Exception:
                return None
        try:
            req = urllib.request.Request(
                self.embed_url,
                data=json.dumps({"model": self.embed_model, "input": [key]}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=1.5) as resp:
                body = json.loads(resp.read().decode("utf-8"))
            embs = body.get("embeddings") or []
            return embs[0] if embs else None
        except Exception:
            return None

    def advise(self, vec: Any) -> Tuple[bool, str]:
        """Restituisce `(use_fast_path, preferred_target)` ('primary' | 'secondary')."""
        if vec is None:
            return False, "primary"
        with self._lock:
            if self.steps < self.warmup_steps:
                return False, "primary"
            pred = self.mem.predict(vec)
            p_prim, p_sec, p_risk = float(pred[0]), float(pred[1]), float(pred[2])
            if p_risk < self.escalation_threshold:
                target = "secondary" if (p_sec > p_prim + 0.08) else "primary"
                return True, target
            return False, "primary"

    def observe(self, vec: Any, *, primary_clean: bool, secondary_clean: bool, disagreed: bool) -> None:
        if vec is None:
            return
        need_esc = 1.0 if (disagreed or not primary_clean) else 0.0
        target = [float(primary_clean), float(secondary_clean), need_esc]
        with self._lock:
            self.mem.update_pair(vec, target)
            self.steps += 1

    def record_outcome(self, *, fast_path: bool) -> None:
        with self._lock:
            if fast_path:
                self.fast_path_hits += 1
            else:
                self.escalations += 1

    def snapshot(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "enabled": True,
                "steps": self.steps,
                "warmup_steps": self.warmup_steps,
                "warmup_remaining": max(0, self.warmup_steps - self.steps),
                "escalation_threshold": self.escalation_threshold,
                "fast_path_hits": self.fast_path_hits,
                "escalations": self.escalations,
                "state_frobenius": round(float(sum(sum(self.mem.state * self.mem.state)) ** 0.5), 4),
            }


class SmartFleetToolRouter:
    """Router 2-stage con Schema Gate deterministico + Active Judge sui disaccordi."""

    def __init__(
        self,
        primary: FleetNode,
        secondary: FleetNode,
        judge_node: FleetNode,
        *,
        invoker: Optional[Callable[..., CandidateResponse]] = None,
        use_active_judge: bool = True,
        compare_exact_args: bool = False,
        mode: str = "auto",  # auto | quorum | fast_path
        falcon_prerouter: Optional[FalconAdaptivePreRouter] = None,
    ) -> None:
        self.primary = primary
        self.secondary = secondary
        self.judge_node = judge_node
        self._invoke = invoker or call_openai_node
        self.use_active_judge = use_active_judge
        self.compare_exact_args = compare_exact_args
        self.mode = mode if mode in ("auto", "quorum", "fast_path") else "auto"
        self.falcon_prerouter = falcon_prerouter

    def _score_candidate(
        self, cand: CandidateResponse, schema_map: Dict[str, Dict[str, Any]]
    ) -> CandidateResponse:
        v_score, v_details = validate_tool_calls_against_schema(
            cand.tool_calls, schema_map, error=cand.error
        )
        cand.schema_violations = v_score
        cand.violation_details = v_details
        return cand

    def route(
        self,
        messages: Sequence[Dict[str, Any]],
        tools: Sequence[Dict[str, Any]],
        *,
        temperature: float = 0.0,
        max_tokens: int = 1024,
    ) -> RoutingDecision:
        t0 = time.perf_counter()
        schema_map = build_tool_schema_map(tools)

        is_multi_turn, last_tool_err = _detect_multi_turn_state(messages)
        use_fast_path = (
            self.mode == "fast_path"
            or (self.mode == "auto" and is_multi_turn and not last_tool_err)
        )

        if use_fast_path:
            # Multi-Turn Fast-Path: interroga solo Primary (1 chiamata).
            # Scala al quorum solo se Primary crasha o viola lo Schema Gate.
            cand_a = self._score_candidate(
                self._invoke(
                    self.primary, messages, tools, temperature=temperature, max_tokens=max_tokens
                ),
                schema_map,
            )
            if not cand_a.is_infra_error and cand_a.schema_violations == 0:
                return RoutingDecision(
                    chosen=cand_a,
                    strategy="fast_path_primary",
                    calls_made=1,
                    candidates={self.primary.name: cand_a},
                    total_elapsed_ms=(time.perf_counter() - t0) * 1000.0,
                )
            # Escalation: Primary ha fallito schema/infra -> chiama Secondary
            cand_b = self._score_candidate(
                self._invoke(
                    self.secondary, messages, tools, temperature=temperature, max_tokens=max_tokens
                ),
                schema_map,
            )
        else:
            # Optional Falcon-1 online adaptive pre-router on single-turn / quorum
            falcon_vec = None
            if self.falcon_prerouter is not None and self.mode != "quorum":
                falcon_vec = self.falcon_prerouter.embed(messages, tools)
                fp_ok, fp_target = self.falcon_prerouter.advise(falcon_vec)
                if fp_ok:
                    chosen_node = self.secondary if fp_target == "secondary" else self.primary
                    cand_fp = self._score_candidate(
                        self._invoke(
                            chosen_node, messages, tools, temperature=temperature, max_tokens=max_tokens
                        ),
                        schema_map,
                    )
                    if not cand_fp.is_infra_error and cand_fp.schema_violations == 0:
                        self.falcon_prerouter.record_outcome(fast_path=True)
                        return RoutingDecision(
                            chosen=cand_fp,
                            strategy="falcon_fast_path",
                            calls_made=1,
                            candidates={chosen_node.name: cand_fp},
                            total_elapsed_ms=(time.perf_counter() - t0) * 1000.0,
                        )

            # Stage 1: Primary (A) + Secondary (B) in parallel
            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                fut_a = pool.submit(
                    self._invoke, self.primary, messages, tools, temperature=temperature, max_tokens=max_tokens
                )
                fut_b = pool.submit(
                    self._invoke, self.secondary, messages, tools, temperature=temperature, max_tokens=max_tokens
                )
                cand_a = self._score_candidate(fut_a.result(), schema_map)
                cand_b = self._score_candidate(fut_b.result(), schema_map)

            if self.falcon_prerouter is not None and falcon_vec is not None:
                self.falcon_prerouter.record_outcome(fast_path=False)
                sig_fn_obs = signature_exact if self.compare_exact_args else signature_fn_names
                disagreed = (
                    cand_a.is_infra_error
                    or cand_b.is_infra_error
                    or sig_fn_obs(cand_a.tool_calls) != sig_fn_obs(cand_b.tool_calls)
                )
                self.falcon_prerouter.observe(
                    falcon_vec,
                    primary_clean=(not cand_a.is_infra_error and cand_a.schema_violations == 0),
                    secondary_clean=(not cand_b.is_infra_error and cand_b.schema_violations == 0),
                    disagreed=disagreed,
                )

        candidates: Dict[str, CandidateResponse] = {
            self.primary.name: cand_a,
            self.secondary.name: cand_b,
        }
        calls_made = 2

        # Stage 1 decision if neither node suffered an infrastructure crash
        if not cand_a.is_infra_error and not cand_b.is_infra_error:
            sig_fn = signature_exact if self.compare_exact_args else signature_fn_names
            sig_a = sig_fn(cand_a.tool_calls)
            sig_b = sig_fn(cand_b.tool_calls)

            if cand_a.schema_violations == 0 and cand_b.schema_violations > 0:
                return RoutingDecision(
                    chosen=cand_a,
                    strategy="schema_gate_win",
                    calls_made=calls_made,
                    candidates=candidates,
                    total_elapsed_ms=(time.perf_counter() - t0) * 1000.0,
                )
            if cand_b.schema_violations == 0 and cand_a.schema_violations > 0:
                return RoutingDecision(
                    chosen=cand_b,
                    strategy="schema_gate_win",
                    calls_made=calls_made,
                    candidates=candidates,
                    total_elapsed_ms=(time.perf_counter() - t0) * 1000.0,
                )
            if sig_a == sig_b:
                winner = cand_a if cand_a.schema_violations <= cand_b.schema_violations else cand_b
                return RoutingDecision(
                    chosen=winner,
                    strategy="quorum_agree",
                    calls_made=calls_made,
                    candidates=candidates,
                    total_elapsed_ms=(time.perf_counter() - t0) * 1000.0,
                )

            # Both healthy, same violation tier, but DISAGREE -> Stage 2 Active Judge
            if self.use_active_judge:
                judge_msgs = build_judge_messages(messages, tools, cand_a, cand_b)
                judge_resp = self._invoke(
                    self.judge_node,
                    judge_msgs,
                    None,
                    temperature=0.0,
                    max_tokens=256,
                )
                calls_made += 1
                w_label, w_reason = parse_judge_verdict(judge_resp.raw_content)
                if w_label == "A":
                    return RoutingDecision(
                        chosen=cand_a,
                        strategy="active_judge",
                        calls_made=calls_made,
                        candidates=candidates,
                        judge_winner="A",
                        judge_reason=w_reason,
                        total_elapsed_ms=(time.perf_counter() - t0) * 1000.0,
                    )
                if w_label == "B":
                    return RoutingDecision(
                        chosen=cand_b,
                        strategy="active_judge",
                        calls_made=calls_made,
                        candidates=candidates,
                        judge_winner="B",
                        judge_reason=w_reason,
                        total_elapsed_ms=(time.perf_counter() - t0) * 1000.0,
                    )

        # Stage 2 fallback / infra failover: invoke 3rd node (C) as independent voter
        cand_c = self._score_candidate(
            self._invoke(self.judge_node, messages, tools, temperature=temperature, max_tokens=max_tokens),
            schema_map,
        )
        candidates[self.judge_node.name] = cand_c
        calls_made += 1

        all_cands = [cand_a, cand_b, cand_c]
        min_v = min(c.schema_violations for c in all_cands)
        clean = [c for c in all_cands if c.schema_violations == min_v]
        if len(clean) == 1:
            return RoutingDecision(
                chosen=clean[0],
                strategy="infra_failover" if (cand_a.is_infra_error or cand_b.is_infra_error) else "schema_gate_win",
                calls_made=calls_made,
                candidates=candidates,
                total_elapsed_ms=(time.perf_counter() - t0) * 1000.0,
            )

        # Majority vote among clean candidates (function multiset, tie -> primary > secondary > judge)
        counts: Dict[Tuple[str, ...], int] = {}
        for c in clean:
            s = signature_fn_names(c.tool_calls)
            counts[s] = counts.get(s, 0) + 1
        sig_p = signature_fn_names(cand_a.tool_calls)
        sig_s = signature_fn_names(cand_b.tool_calls)
        best_sig, best_count = max(
            counts.items(), key=lambda kv: (kv[1], kv[0] == sig_p, kv[0] == sig_s)
        )
        chosen = next(c for c in clean if signature_fn_names(c.tool_calls) == best_sig)
        return RoutingDecision(
            chosen=chosen,
            strategy="majority_vote" if best_count >= 2 else "primary_fallback",
            calls_made=calls_made,
            candidates=candidates,
            total_elapsed_ms=(time.perf_counter() - t0) * 1000.0,
        )
