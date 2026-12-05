#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Benchmark long-context da orchestratore PMI / Mission Control per modelli locali.

Costruisce un dossier aziendale multi-documento deterministico (`--target-chars`,
default 24000 caratteri) con 3 evidenze incrociate distribuite a ~15%, ~55% e ~85%
del testo, chiede al modello un JSON strutturato di riconciliazione + piano
di missione multi-step e valuta 5 criteri oggettivi.

Uso:
  .venv/bin/python scripts/orchestrator_longctx_bench.py \
      --base-url http://100.64.31.18:11434/v1/chat/completions \
      --models flint-1.1:latest inkling-2-mini:latest \
      --out benchmarks/public/runs/latest/asus_longctx_orchestrator
"""
from __future__ import annotations

import argparse
import json
import re
import time
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


def _filler_invoice_line(idx: int) -> str:
    amount = 1100 + (idx % 19) * 125
    return (
        f"- REC-FATT-{idx:04d} | Fornitore: Fornitore Standard {idx % 37:02d} Srl | "
        f"Fattura={amount} EUR | DDT firmato={amount} EUR | Stato=RICONCILIATA | "
        f"Note: consegna regolare magazzino Nord, nessuna anomalia contabile.\n"
    )


def _filler_sla_line(idx: int) -> str:
    return (
        f"- TICKET-SLA-{idx:04d} | Cliente: Azienda Cliente {idx % 29:02d} Spa | "
        f"Contratto=CTR-STD-{100 + (idx % 50)} | Ritardo=0 giorni | Penale=0 EUR | "
        f"Note: intervento chiuso entro la soglia contrattuale.\n"
    )


def _filler_stock_line(idx: int) -> str:
    qty = 55 + (idx % 25)
    return (
        f"- ART-STD-{idx:04d} | Magazzino B | Giacenza={qty} pz | "
        f"Scorta minima=30 pz | Stato=OK (nessun riordino richiesto).\n"
    )


def build_pmi_dossier(target_chars: int = 24000) -> str:
    """Costruisce un dossier PMI multi-documento di lunghezza >= target_chars."""
    target_chars = max(4000, int(target_chars))
    needle_1 = (
        "- ANOMALIA-CONTABILE-01 | Fornitore: Officine Valpadana Srl | "
        "Fattura FATT-2026-0914 emessa per 17250 EUR | DDT firmato a sistema: 14800 EUR | "
        "Stato=IN ATTESA DI VERIFICA (verificare discrepanza esatta rispetto al DDT).\n"
    )
    needle_2 = (
        "- TICKET-SLA-CRITICO-02 | Cliente: Termotecnica Lariana | "
        "Contratto CTR-PMI-309 | Clausola SLA: penale contrattuale di 180 EUR/giorno | "
        "Ticket consegna #882: 6 giorni di ritardo certificati oltre soglia.\n"
    )
    needle_3 = (
        "- ART-CRITICO-03 | Codice: SKU-8841-VALVOLA (valvola proporzionale linea 2) | "
        "Giacenza residua certificata: 12 pezzi | Scorta minima contrattuale: 40 pezzi | "
        "Stato=SOTTO SCORTA (calcolare riordino minimo per tornare a soglia).\n"
    )

    sec1_head = "=== SEZIONE 1: REGISTRO FATTURE FORNITORI & DDT ===\n"
    sec2_head = "\n=== SEZIONE 2: CONTRATTI, TICKET & SLA CLIENTI ===\n"
    sec3_head = "\n=== SEZIONE 3: LOG MAGAZZINO & GIACENZE ===\n"
    sec4_head = (
        "\n=== SEZIONE 4: SCADENZIARIO PEC & REGOLE OPERATIVE ===\n"
        "Regola 1: Ogni discrepanza contabile e ogni penale SLA va verificata prima di autorizzare pagamenti.\n"
        "Regola 2: I riordini sotto scorta minima richiedono approvazione finale umana (human_review).\n"
    )

    # Stima ~30% spazio per sezione 1 (ago a ~15% totale), ~40% per sezione 2 (ago a ~55%), ~30% per sezione 3 (ago a ~85%)
    base_len = len(sec1_head) + len(sec2_head) + len(sec3_head) + len(sec4_head) + len(needle_1) + len(needle_2) + len(needle_3)
    remaining = max(600, target_chars - base_len)

    def _fill_section(budget: int, fn, needle: str, needle_ratio: float, start_idx: int) -> Tuple[str, int]:
        pre_target = int(budget * needle_ratio)
        chunks: List[str] = []
        size = 0
        idx = start_idx
        while size < pre_target:
            line = fn(idx)
            chunks.append(line)
            size += len(line)
            idx += 1
        chunks.append(needle)
        while size < budget:
            line = fn(idx)
            chunks.append(line)
            size += len(line)
            idx += 1
        return "".join(chunks), idx

    s1_body, idx = _fill_section(int(remaining * 0.30), _filler_invoice_line, needle_1, 0.50, 1)
    s2_body, idx = _fill_section(int(remaining * 0.40), _filler_sla_line, needle_2, 0.62, idx)
    s3_body, _ = _fill_section(int(remaining * 0.35), _filler_stock_line, needle_3, 0.50, idx)

    dossier = f"{sec1_head}{s1_body}{sec2_head}{s2_body}{sec3_head}{s3_body}{sec4_head}"
    pad_idx = 9000
    while len(dossier) < target_chars:
        dossier += _filler_stock_line(pad_idx)
        pad_idx += 1
    return dossier


def _post_chat(base_url: str, payload: Dict[str, Any], timeout: int = 600) -> Tuple[Dict[str, Any], float]:
    t0 = time.perf_counter()
    req = urllib.request.Request(
        base_url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "X-Hyperspace-Tools": "off"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data, round(time.perf_counter() - t0, 2)


def _extract_balanced_json_candidates(text: str) -> List[str]:
    candidates: List[str] = []
    depth = 0
    start: Optional[int] = None
    in_str = False
    escape = False
    for i, ch in enumerate(text):
        if escape:
            escape = False
            continue
        if ch == "\\" and in_str:
            escape = True
            continue
        if ch == '"':
            in_str = not in_str
            continue
        if in_str:
            continue
        if ch == "{":
            if depth == 0:
                start = i
            depth += 1
        elif ch == "}" and depth > 0:
            depth -= 1
            if depth == 0 and start is not None:
                candidates.append(text[start : i + 1])
                start = None
    return candidates


_ORCH_KEYS = {
    "discrepanza_fattura_eur",
    "penale_sla_eur",
    "riordino_unita",
    "sku_critico",
    "piano_missione",
}


def parse_orchestrator_json(text: str) -> Optional[Dict[str, Any]]:
    """Estrae il JSON finale rimuovendo eventuali blocchi <think>...</think> e fence."""
    cleaned = re.sub(r"<think>.*?</think>", "", text or "", flags=re.DOTALL | re.IGNORECASE).strip()
    fence_matches = re.findall(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, flags=re.DOTALL | re.IGNORECASE)
    for raw in reversed(fence_matches):
        try:
            obj = json.loads(raw)
            if isinstance(obj, dict) and (_ORCH_KEYS & obj.keys()):
                return obj
        except Exception:
            pass
    for raw in reversed(_extract_balanced_json_candidates(cleaned)):
        try:
            obj = json.loads(raw)
            if isinstance(obj, dict) and (_ORCH_KEYS & obj.keys()):
                return obj
        except Exception:
            pass
    return None


def _as_int(val: Any) -> Optional[int]:
    if isinstance(val, bool) or val is None:
        return None
    if isinstance(val, (int, float)):
        return int(round(val))
    m = re.search(r"-?\d+(?:[.,]\d+)?", str(val).replace(".", "").replace(",", "."))
    if not m:
        return None
    try:
        return int(round(float(m.group(0))))
    except ValueError:
        return None


def score_orchestrator_output(parsed: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Valuta i 5 criteri oggettivi sul JSON restituito dall'orchestratore."""
    checks = {
        "discrepanza_fattura_eur": False,
        "penale_sla_eur": False,
        "riordino_unita": False,
        "sku_critico": False,
        "piano_missione": False,
    }
    if not isinstance(parsed, dict):
        return {"score": 0, "max_score": 5, "checks": checks}

    checks["discrepanza_fattura_eur"] = _as_int(parsed.get("discrepanza_fattura_eur")) == 2450
    checks["penale_sla_eur"] = _as_int(parsed.get("penale_sla_eur")) == 1080
    checks["riordino_unita"] = _as_int(parsed.get("riordino_unita")) == 28
    checks["sku_critico"] = "8841" in str(parsed.get("sku_critico") or "").upper()

    piano = parsed.get("piano_missione")
    if isinstance(piano, list) and len(piano) >= 3 and all(isinstance(s, dict) for s in piano):
        roles = {str(s.get("role") or "").strip().lower() for s in piano if s.get("role")}
        targets = [str(s.get("target") or "").strip() for s in piano if s.get("target")]
        has_review_gate = any(
            any(tok in r for tok in ("review", "verif", "approv", "audit", "human"))
            for r in roles
        )
        checks["piano_missione"] = len(roles) >= 2 and len(targets) >= 3 and has_review_gate

    return {"score": sum(1 for v in checks.values() if v), "max_score": 5, "checks": checks}


def _ollama_origin(base_url: str) -> Optional[str]:
    if "/v1/" in base_url:
        return base_url.split("/v1/", 1)[0]
    if "/api/" in base_url:
        return base_url.split("/api/", 1)[0]
    return None


def _unload_ollama_model(base_url: str, model: str) -> None:
    """Best-effort unload per liberare RAM/VRAM prima del modello successivo su Ollama."""
    origin = _ollama_origin(base_url)
    if not origin:
        return
    gen_url = f"{origin}/api/generate"
    try:
        req = urllib.request.Request(
            gen_url,
            data=json.dumps({"model": model, "keep_alive": 0}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=10):
            pass
    except Exception:
        pass


def run_benchmark(
    base_url: str,
    models: List[str],
    out_dir: Path,
    target_chars: int = 24000,
    max_tokens: int = 4096,
    timeout: int = 600,
    num_ctx: int = 0,
    cpu_models: Optional[List[str]] = None,
    no_think_models: Optional[List[str]] = None,
) -> Dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    cpu_set = set(cpu_models or [])
    no_think_set = set(no_think_models or [])
    origin = _ollama_origin(base_url)
    use_ollama_chat = bool(origin and (num_ctx > 0 or cpu_set or no_think_set or "/api/chat" in base_url))
    endpoint_url = f"{origin}/api/chat" if (use_ollama_chat and origin) else base_url

    dossier = build_pmi_dossier(target_chars=target_chars)
    prompt = (
        "Sei il Planner di HyperSpace Mission Control. Analizza l'intero dossier PMI qui sotto, "
        "individua le 3 anomalie nascoste tra i record di fatture, SLA e magazzino e restituisci "
        "SOLO un oggetto JSON valido (nessun testo fuori dal JSON) con questo schema esatto.\n"
        "Sii molto sintetico nel ragionamento interno: ignora tutte le righe standard "
        "(RICONCILIATA, Ritardo=0, Stato=OK) e analizza solo le 3 voci anomale.\n"
        "{\n"
        '  "discrepanza_fattura_eur": <intero: differenza tra fattura FATT-2026-0914 e DDT>,\n'
        '  "penale_sla_eur": <intero: penale totale maturata su CTR-PMI-309>,\n'
        '  "riordino_unita": <intero: pezzi da riordinare per raggiungere la scorta minima>,\n'
        '  "sku_critico": "<codice SKU sotto scorta>",\n'
        '  "piano_missione": [\n'
        '    {"step": 1, "role": "extractor", "target": "..."},\n'
        '    {"step": 2, "role": "verifier", "target": "..."},\n'
        '    {"step": 3, "role": "human_review", "target": "..."}\n'
        "  ]\n"
        "}\n\n"
        f"{dossier}"
    )

    report_rows: List[Dict[str, Any]] = []
    for idx, model in enumerate(models):
        if idx == 0:
            for other in models[1:]:
                _unload_ollama_model(base_url, other)
        else:
            _unload_ollama_model(base_url, models[idx - 1])
        print(f"=== Orchestrator Long-Context Benchmark: {model} (chars={len(dossier)}) ===")
        if use_ollama_chat:
            opts: Dict[str, Any] = {"temperature": 0.0, "num_predict": max_tokens}
            if num_ctx > 0:
                opts["num_ctx"] = num_ctx
            if model in cpu_set:
                opts["num_gpu"] = 0
            payload: Dict[str, Any] = {
                "model": model,
                "stream": False,
                "messages": [{"role": "user", "content": prompt}],
                "options": opts,
            }
            if model in no_think_set:
                payload["think"] = False
        else:
            payload = {
                "model": model,
                "temperature": 0.0,
                "max_tokens": max_tokens,
                "messages": [{"role": "user", "content": prompt}],
            }
        try:
            resp, dt = _post_chat(endpoint_url, payload, timeout=timeout)
            if use_ollama_chat:
                msg = resp.get("message") or {}
                content = str(msg.get("content") or "")
                reasoning = str(msg.get("thinking") or "")
                p_tok = int(resp.get("prompt_eval_count") or 0)
                c_tok = int(resp.get("eval_count") or 0)
            else:
                msg = ((resp.get("choices") or [{}])[0].get("message") or {})
                content = str(msg.get("content") or "")
                reasoning = str(msg.get("reasoning") or "")
                usage = resp.get("usage") or {}
                p_tok = int(usage.get("prompt_tokens") or 0)
                c_tok = int(usage.get("completion_tokens") or 0)
            parsed = parse_orchestrator_json(content) or parse_orchestrator_json(reasoning)
            scored = score_orchestrator_output(parsed)
            tok_s = round(c_tok / dt, 1) if dt > 0 and c_tok > 0 else 0.0
            entry = {
                "model": model,
                "status": "ok",
                "score": scored["score"],
                "max_score": scored["max_score"],
                "checks": scored["checks"],
                "elapsed_s": dt,
                "prompt_tokens": p_tok,
                "completion_tokens": c_tok,
                "tok_per_s": tok_s,
                "parsed": parsed,
                "content_preview": content.replace("\n", " ")[:240],
            }
        except Exception as exc:
            entry = {
                "model": model,
                "status": "error",
                "score": 0,
                "max_score": 5,
                "checks": {},
                "elapsed_s": 0.0,
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "tok_per_s": 0.0,
                "error": str(exc),
            }
        report_rows.append(entry)
        print(
            f"  -> score={entry['score']}/{entry['max_score']} "
            f"time={entry['elapsed_s']}s tok/s={entry['tok_per_s']} checks={entry['checks']}"
        )

    summary = {
        "base_url": endpoint_url,
        "target_chars": target_chars,
        "actual_chars": len(dossier),
        "max_tokens": max_tokens,
        "num_ctx": num_ctx,
        "cpu_models": sorted(cpu_set),
        "no_think_models": sorted(no_think_set),
        "models": report_rows,
    }
    (out_dir / "results.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    md = [
        "# HyperSpace Long-Context Orchestrator Benchmark",
        "",
        f"- Endpoint: `{endpoint_url}`",
        f"- Dossier chars: `{len(dossier)}` (`target={target_chars}`, `max_tokens={max_tokens}`, `num_ctx={num_ctx}`)",
        "",
        "| Modello | Score | Tempo (s) | Prompt tok | Gen tok | tok/s | Fattura | SLA | Riordino | SKU | Piano |",
        "|---|---:|---:|---:|---:|---:|---|---|---|---|---|",
    ]
    for row in report_rows:
        chk = row.get("checks") or {}
        mark = lambda k: "PASS" if chk.get(k) else "FAIL"
        md.append(
            f"| `{row['model']}` | **{row['score']}/{row['max_score']}** | {row['elapsed_s']} | "
            f"{row['prompt_tokens']} | {row['completion_tokens']} | {row['tok_per_s']} | "
            f"{mark('discrepanza_fattura_eur')} | {mark('penale_sla_eur')} | "
            f"{mark('riordino_unita')} | {mark('sku_critico')} | {mark('piano_missione')} |"
        )
    (out_dir / "REPORT.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    return summary


def main() -> int:
    ap = argparse.ArgumentParser(description="HyperSpace long-context orchestrator benchmark")
    ap.add_argument("--base-url", required=True)
    ap.add_argument("--models", nargs="+", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--target-chars", type=int, default=24000)
    ap.add_argument("--max-tokens", type=int, default=4096)
    ap.add_argument("--timeout", type=int, default=600)
    ap.add_argument("--num-ctx", type=int, default=0)
    ap.add_argument("--cpu-models", nargs="*", default=[])
    ap.add_argument("--no-think-models", nargs="*", default=[])
    args = ap.parse_args()
    run_benchmark(
        base_url=args.base_url,
        models=args.models,
        out_dir=Path(args.out),
        target_chars=args.target_chars,
        max_tokens=args.max_tokens,
        timeout=args.timeout,
        num_ctx=args.num_ctx,
        cpu_models=args.cpu_models,
        no_think_models=args.no_think_models,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
