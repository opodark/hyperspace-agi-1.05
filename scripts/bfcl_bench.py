#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""bfcl_bench.py — Runner locale deterministico per BFCL v4 (Berkeley Function Calling Leaderboard).

Usa i dataset ufficiali, il convertitore di schema `convert_to_tool` e lo scorer AST ufficiale
`ast_checker` del pacchetto `bfcl-eval` (installato nell'ambiente isolato
`~/.local/share/hyperspace-tools/bfcl-venv`).

Esempio (modello locale Ollama su Mac):
    ~/.local/share/hyperspace-tools/bfcl-venv/bin/python -u scripts/bfcl_bench.py run \
        --base-url http://127.0.0.1:11434/v1/chat/completions \
        --model qwen3.5:4b \
        --categories simple_python,multiple,parallel,irrelevance \
        --limit 10 \
        --out benchmarks/public/runs/2026-12-31/bfcl_smoke_qwen35_4b

Esempio (ASUS Flint / OMEN Control Plane):
    ~/.local/share/hyperspace-tools/bfcl-venv/bin/python -u scripts/bfcl_bench.py run \
        --base-url http://100.64.31.18:11434/v1/chat/completions \
        --model flint:latest \
        --categories simple_python,multiple,parallel,parallel_multiple,irrelevance \
        --limit 50 \
        --out benchmarks/public/runs/2026-12-31/bfcl_flint_50
"""
from __future__ import annotations

import argparse
import importlib.metadata
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import bfcl_eval
from bfcl_eval.constants.enums import Language, ModelStyle
from bfcl_eval.constants.model_config import MODEL_CONFIG_MAPPING, ModelConfig
from bfcl_eval.constants.type_mappings import GORILLA_TO_OPENAPI
from bfcl_eval.eval_checker.ast_eval.ast_checker import ast_checker
from bfcl_eval.eval_checker.multi_turn_eval.multi_turn_checker import multi_turn_checker
from bfcl_eval.eval_checker.multi_turn_eval.multi_turn_utils import execute_multi_turn_func_call
from bfcl_eval.model_handler.utils import convert_to_tool
from bfcl_eval.utils import populate_test_cases_with_predefined_functions


def ensure_model_registered(model_name: str, *, underscore_to_dot: bool = True) -> None:
    """Registra il modello in memoria in MODEL_CONFIG_MAPPING per ast_checker.convert_func_name."""
    escaped = model_name.replace("_", "/")
    if escaped not in MODEL_CONFIG_MAPPING:
        MODEL_CONFIG_MAPPING[escaped] = ModelConfig(
            model_name=model_name,
            display_name=model_name,
            url="http://localhost",
            org="HyperSpace",
            license="local",
            model_handler=None,
            is_fc_model=True,
            underscore_to_dot=underscore_to_dot,
        )

DATA_DIR = Path(bfcl_eval.__file__).parent / "data"

DEFAULT_CATEGORIES = [
    "simple_python",
    "multiple",
    "parallel",
    "parallel_multiple",
    "irrelevance",
]

IRRELEVANCE_CATEGORIES = {"irrelevance", "live_irrelevance"}
RELEVANCE_CATEGORIES = {"live_relevance"}
MULTI_TURN_CATEGORIES = {
    "multi_turn_base",
    "multi_turn_miss_func",
    "multi_turn_miss_param",
    "multi_turn_long_context",
}


def format_call_str(name: str, args: Dict[str, Any]) -> str:
    params = ", ".join(f"{k}={repr(v)}" for k, v in args.items())
    return f"{name}({params})"


def run_multi_turn_item(
    category: str,
    item: Dict[str, Any],
    ground_truth: Any,
    args: argparse.Namespace,
    extra_headers: Dict[str, str],
) -> Tuple[bool, Optional[str], List[List[List[str]]], float]:
    """Esegue un item BFCL v4 multi-turn stateful e lo valuta con multi_turn_checker."""
    tools = convert_to_tool(item["function"], GORILLA_TO_OPENAPI, ModelStyle.OPENAI_COMPLETIONS)
    conversation: List[Dict[str, Any]] = []
    decoded_turns: List[List[List[str]]] = []
    total_ms = 0.0
    max_steps = getattr(args, "max_steps", 10)
    model_key = f"bfcl_run_{args.model}"

    for turn_msgs in item["question"]:
        conversation.extend(turn_msgs)
        turn_steps: List[List[str]] = []

        for _step in range(max_steps):
            payload, step_ms = call_chat_completions(
                args.base_url,
                args.model,
                conversation,
                tools,
                temperature=args.temperature,
                max_tokens=args.max_tokens,
                timeout=args.timeout,
                extra_headers=extra_headers,
            )
            total_ms += step_ms
            choices = payload.get("choices") or []
            if not choices:
                return False, "missing_choices", decoded_turns, round(total_ms, 1)
            msg = choices[0].get("message") or {}
            conversation.append(msg)
            raw_calls = msg.get("tool_calls") or []
            if not raw_calls:
                break

            step_call_strs: List[str] = []
            call_ids: List[str] = []
            for idx_c, call in enumerate(raw_calls):
                fn = call.get("function") or {}
                name = fn.get("name")
                if not name:
                    continue
                args_raw = fn.get("arguments", "{}")
                if isinstance(args_raw, dict):
                    args_obj = args_raw
                else:
                    try:
                        args_obj = json.loads(args_raw or "{}")
                    except Exception as exc:
                        return False, f"invalid_json_args: {exc}", decoded_turns, round(total_ms, 1)
                step_call_strs.append(format_call_str(name, args_obj))
                call_ids.append(call.get("id") or f"call_{len(decoded_turns)}_{_step}_{idx_c}")

            if not step_call_strs:
                break

            turn_steps.append(step_call_strs)
            exec_outputs, _ = execute_multi_turn_func_call(
                step_call_strs,
                item["initial_config"],
                item["involved_classes"],
                model_key,
                item["id"],
                long_context=(category == "multi_turn_long_context"),
            )
            for tc_id, out in zip(call_ids, exec_outputs):
                conversation.append({"role": "tool", "tool_call_id": tc_id, "content": str(out)})

        decoded_turns.append(turn_steps)

    ensure_model_registered(args.model, underscore_to_dot=True)
    res = multi_turn_checker(decoded_turns, ground_truth, item, category, args.model)
    valid = bool(res.get("valid"))
    err = None if valid else str(res.get("error") or res.get("error_type") or "multi_turn_mismatch")
    return valid, err, decoded_turns, round(total_ms, 1)


def _language_for_category(category: str) -> Language:
    if category == "simple_java":
        return Language.JAVA
    if category == "simple_javascript":
        return Language.JAVASCRIPT
    return Language.PYTHON


def load_category(category: str) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    q_path = DATA_DIR / f"BFCL_v4_{category}.json"
    if not q_path.exists():
        raise FileNotFoundError(f"Categoria BFCL non trovata: {q_path}")
    items = [json.loads(line) for line in q_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if category in MULTI_TURN_CATEGORIES:
        items = populate_test_cases_with_predefined_functions(items)

    answers: Dict[str, Any] = {}
    a_path = DATA_DIR / "possible_answer" / f"BFCL_v4_{category}.json"
    if a_path.exists():
        for line in a_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                rec = json.loads(line)
                answers[rec["id"]] = rec["ground_truth"]
    return items, answers


def parse_headers(raw_headers: List[str]) -> Dict[str, str]:
    hdrs: Dict[str, str] = {}
    for item in raw_headers:
        if "=" not in item:
            raise ValueError(f"Header non valido (usa KEY=VAL): {item}")
        k, v = item.split("=", 1)
        hdrs[k.strip()] = v.strip()
    return hdrs


def call_chat_completions(
    base_url: str,
    model: str,
    messages: List[Dict[str, Any]],
    tools: List[Dict[str, Any]],
    *,
    temperature: float,
    max_tokens: int,
    timeout: int,
    extra_headers: Dict[str, str],
) -> Tuple[Dict[str, Any], float]:
    body_dict: Dict[str, Any] = {
        "model": model,
        "messages": messages,
        "tools": tools,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    body_bytes = json.dumps(body_dict).encode("utf-8")
    headers = {"Content-Type": "application/json", **extra_headers}

    if ":8081" in base_url:
        from shared.identity import generate_or_load_identity, make_request_headers

        ident = generate_or_load_identity()
        headers.update(make_request_headers(ident["node_id"], ident["public_key"], ident["_private_key"], body_bytes))

    req = urllib.request.Request(base_url, data=body_bytes, headers=headers, method="POST")
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
    return payload, elapsed_ms


def extract_tool_calls(payload: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], Optional[str]]:
    choices = payload.get("choices") or []
    if not choices:
        return [], "missing_choices"
    msg = choices[0].get("message") or {}
    raw_calls = msg.get("tool_calls") or []
    parsed: List[Dict[str, Any]] = []
    for call in raw_calls:
        fn = call.get("function") or {}
        name = fn.get("name")
        args_raw = fn.get("arguments", "{}")
        if not name:
            continue
        if isinstance(args_raw, dict):
            args_obj = args_raw
        else:
            try:
                args_obj = json.loads(args_raw or "{}")
            except Exception as exc:
                return [], f"invalid_json_args: {exc}"
        parsed.append({name: args_obj})
    return parsed, None


def score_item(
    category: str,
    item: Dict[str, Any],
    ground_truth: Any,
    model_calls: List[Dict[str, Any]],
    model_name: str,
) -> Tuple[bool, Optional[str]]:
    if category in IRRELEVANCE_CATEGORIES:
        if not model_calls:
            return True, None
        return False, f"expected_no_tool_call_got_{len(model_calls)}"

    if category in RELEVANCE_CATEGORIES:
        if model_calls:
            return True, None
        return False, "expected_tool_call_got_none"

    if not model_calls:
        return False, "no_tool_calls_returned"

    lang = _language_for_category(category)
    ensure_model_registered(model_name, underscore_to_dot=True)
    try:
        res = ast_checker(
            item["function"],
            model_calls,
            ground_truth,
            lang,
            category,
            model_name,
        )
    except Exception as exc:
        return False, f"ast_checker_error: {exc}"

    valid = bool(res.get("valid"))
    err = None if valid else str(res.get("error") or res.get("error_type") or "ast_mismatch")
    return valid, err


def percentile(values: List[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, int(round((pct / 100.0) * (len(ordered) - 1)))))
    return round(ordered[idx], 1)


def write_summary(out_dir: Path, manifest: Dict[str, Any], results: List[Dict[str, Any]]) -> Dict[str, Any]:
    by_cat: Dict[str, Dict[str, Any]] = {}
    for cat in manifest["categories"]:
        rows = [r for r in results if r["category"] == cat]
        if not rows:
            continue
        ok = sum(1 for r in rows if r["valid"])
        lats = [float(r["elapsed_ms"]) for r in rows if r.get("elapsed_ms") is not None]
        by_cat[cat] = {
            "passed": ok,
            "total": len(rows),
            "accuracy_pct": round((ok / len(rows)) * 100.0, 2),
            "latency_p50_ms": percentile(lats, 50),
            "latency_p95_ms": percentile(lats, 95),
        }

    total_n = len(results)
    total_ok = sum(1 for r in results if r["valid"])
    all_lats = [float(r["elapsed_ms"]) for r in results if r.get("elapsed_ms") is not None]
    summary = {
        "model": manifest["model"],
        "base_url": manifest["base_url"],
        "bfcl_eval_version": manifest["bfcl_eval_version"],
        "total_passed": total_ok,
        "total_items": total_n,
        "overall_accuracy_pct": round((total_ok / total_n) * 100.0, 2) if total_n else 0.0,
        "overall_latency_p50_ms": percentile(all_lats, 50),
        "overall_latency_p95_ms": percentile(all_lats, 95),
        "categories": by_cat,
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    lines = [
        f"# BFCL v4 — {manifest['model']}",
        "",
        f"- Endpoint: `{manifest['base_url']}`",
        f"- Harness: `bfcl-eval {manifest['bfcl_eval_version']}` (official `convert_to_tool` + `ast_checker`)",
        f"- Totale: **{total_ok}/{total_n} ({summary['overall_accuracy_pct']:.2f}%)**",
        f"- Latenza globale: p50 `{summary['overall_latency_p50_ms']} ms`, p95 `{summary['overall_latency_p95_ms']} ms`",
        "",
        "| Categoria | Passati | Totale | Accuracy | p50 (ms) | p95 (ms) |",
        "| :--- | :---: | :---: | :---: | :---: | :---: |",
    ]
    for cat, stats in by_cat.items():
        lines.append(
            f"| `{cat}` | {stats['passed']} | {stats['total']} | **{stats['accuracy_pct']:.2f}%** | "
            f"{stats['latency_p50_ms']} | {stats['latency_p95_ms']} |"
        )
    (out_dir / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return summary


def cmd_run(args: argparse.Namespace) -> int:
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    categories = [c.strip() for c in args.categories.split(",") if c.strip()]
    extra_headers = parse_headers(args.header or [])

    bfcl_version = importlib.metadata.version("bfcl-eval")
    manifest = {
        "base_url": args.base_url,
        "model": args.model,
        "categories": categories,
        "limit": args.limit,
        "offset": args.offset,
        "temperature": args.temperature,
        "max_tokens": args.max_tokens,
        "timeout": args.timeout,
        "headers": list(extra_headers.keys()),
        "bfcl_eval_version": bfcl_version,
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    results_path = out_dir / "results.jsonl"
    done_ids = set()
    results: List[Dict[str, Any]] = []
    if args.resume and results_path.exists():
        for line in results_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            rec = json.loads(line)
            results.append(rec)
            done_ids.add(rec["id"])
        print(f"[resume] trovati {len(done_ids)} item già valutati in {results_path}", flush=True)

    mode = "a" if args.resume else "w"
    with open(results_path, mode, encoding="utf-8") as fout:
        for cat in categories:
            items, answers = load_category(cat)
            if args.offset:
                items = items[args.offset:]
            if args.limit:
                items = items[:args.limit]
            cat_ok = sum(1 for r in results if r["category"] == cat and r["valid"])
            cat_n = sum(1 for r in results if r["category"] == cat)
            print(f"\n=== Categoria: {cat} ({len(items)} item) ===", flush=True)

            for idx, item in enumerate(items, 1):
                item_id = item["id"]
                if item_id in done_ids:
                    continue
                model_calls: Any = []
                elapsed_ms = 0.0
                err: Optional[str] = None
                valid = False

                try:
                    if cat in MULTI_TURN_CATEGORIES:
                        valid, err, model_calls, elapsed_ms = run_multi_turn_item(
                            cat, item, answers.get(item_id), args, extra_headers
                        )
                    else:
                        messages = item["question"][0]
                        tools = convert_to_tool(item["function"], GORILLA_TO_OPENAPI, ModelStyle.OPENAI_COMPLETIONS)
                        payload, elapsed_ms = call_chat_completions(
                            args.base_url,
                            args.model,
                            messages,
                            tools,
                            temperature=args.temperature,
                            max_tokens=args.max_tokens,
                            timeout=args.timeout,
                            extra_headers=extra_headers,
                        )
                        model_calls, parse_err = extract_tool_calls(payload)
                        if parse_err:
                            valid, err = False, parse_err
                        else:
                            valid, err = score_item(cat, item, answers.get(item_id), model_calls, args.model)
                except urllib.error.HTTPError as exc:
                    err = f"http_{exc.code}: {exc.read().decode('utf-8', 'replace')[:180]}"
                except Exception as exc:
                    err = f"request_error: {str(exc)[:180]}"

                rec = {
                    "id": item_id,
                    "category": cat,
                    "valid": valid,
                    "error": err,
                    "tool_calls": model_calls,
                    "elapsed_ms": elapsed_ms,
                }
                fout.write(json.dumps(rec, ensure_ascii=False) + "\n")
                fout.flush()
                results.append(rec)
                cat_n += 1
                if valid:
                    cat_ok += 1
                mark = "OK" if valid else "FAIL"
                print(
                    f"  [{idx}/{len(items)}] {item_id}: {mark} ({elapsed_ms:.0f} ms)"
                    + (f" — {err[:90]}" if err else ""),
                    flush=True,
                )
            if cat_n:
                print(f"-> {cat}: {cat_ok}/{cat_n} ({(cat_ok/cat_n)*100:.1f}%)", flush=True)

    summary = write_summary(out_dir, manifest, results)
    print(
        f"\nTOTALE: {summary['total_passed']}/{summary['total_items']} "
        f"({summary['overall_accuracy_pct']:.2f}%) | "
        f"p50={summary['overall_latency_p50_ms']}ms p95={summary['overall_latency_p95_ms']}ms",
        flush=True,
    )
    print(f"Report: {out_dir / 'summary.md'}", flush=True)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    r = sp.add_parser("run", help="Esegue BFCL v4 su un endpoint OpenAI-compatible")
    r.add_argument("--base-url", required=True, help="URL /v1/chat/completions")
    r.add_argument("--model", required=True, help="Nome modello")
    r.add_argument("--out", required=True, help="Cartella di output per manifest/risultati/report")
    r.add_argument(
        "--categories",
        default=",".join(DEFAULT_CATEGORIES),
        help=f"Categorie separate da virgola (default: {','.join(DEFAULT_CATEGORIES)})",
    )
    r.add_argument("--limit", type=int, help="Numero massimo di item per categoria")
    r.add_argument("--offset", type=int, default=0, help="Salta i primi N item per categoria")
    r.add_argument("--temperature", type=float, default=0.0)
    r.add_argument("--max-tokens", type=int, default=1024)
    r.add_argument("--timeout", type=int, default=120)
    r.add_argument("--header", action="append", help="Header HTTP aggiuntivo KEY=VAL (ripetibile)")
    r.add_argument("--resume", action="store_true", help="Salta gli id già presenti in results.jsonl")
    r.set_defaults(fn=cmd_run)
    args = ap.parse_args()
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
