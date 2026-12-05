#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""model_arena_pmi.py — Arena comparativa oggettiva per modelli locali (Visione, Tool, Italiano PMI, GAIA L3).

Confronta modelli su endpoint OpenAI-compatible (Ollama o HyperSpace CP) su 4 prove misurabili:
  1. vision_invoice     : lettura OCR/visiva di una fattura PNG sintetica ad alto contrasto
  2. tool_calling_office: chiamata strutturata al tool `crea_preventivo_office`
  3. italian_pmi_prose  : email/PEC formale PMI italiana senza AI-slop
  4. gaia_l3_reasoning  : calcolo multi-step con tool `run_python` e chiusura `FINAL ANSWER`

Uso:
  .venv/bin/python scripts/model_arena_pmi.py \
      --base-url http://100.64.31.18:11434/v1/chat/completions \
      --models hf.co/unsloth/Inkling-2-Mini-GGUF:UD-Q4_K_M gemma4-abliterated:12b \
      --out benchmarks/public/runs/latest/asus_model_arena
"""
from __future__ import annotations

import argparse
import base64
import json
import re
import struct
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import zlib
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Font bitmap 5x7 compatto (ogni riga = 5 bit) per generare PNG nitidi senza dipendenze esterne.
FONT_5X7: Dict[str, Tuple[int, ...]] = {
    " ": (0, 0, 0, 0, 0, 0, 0),
    ".": (0, 0, 0, 0, 0, 0, 4),
    "-": (0, 0, 0, 31, 0, 0, 0),
    ":": (0, 4, 0, 0, 0, 4, 0),
    "%": (25, 25, 2, 4, 8, 19, 19),
    "0": (14, 17, 19, 21, 25, 17, 14),
    "1": (4, 12, 4, 4, 4, 4, 14),
    "2": (14, 17, 1, 6, 8, 16, 31),
    "3": (30, 1, 1, 14, 1, 1, 30),
    "4": (2, 6, 10, 18, 31, 2, 2),
    "5": (31, 16, 30, 1, 1, 17, 14),
    "6": (14, 16, 30, 17, 17, 17, 14),
    "7": (31, 1, 2, 4, 8, 8, 8),
    "8": (14, 17, 17, 14, 17, 17, 14),
    "9": (14, 17, 17, 15, 1, 2, 12),
    "A": (14, 17, 17, 31, 17, 17, 17),
    "B": (30, 17, 17, 30, 17, 17, 30),
    "C": (14, 17, 16, 16, 16, 17, 14),
    "D": (30, 17, 17, 17, 17, 17, 30),
    "E": (31, 16, 16, 30, 16, 16, 31),
    "F": (31, 16, 16, 30, 16, 16, 16),
    "I": (14, 4, 4, 4, 4, 4, 14),
    "L": (16, 16, 16, 16, 16, 16, 31),
    "M": (17, 27, 21, 21, 17, 17, 17),
    "N": (17, 25, 21, 19, 17, 17, 17),
    "O": (14, 17, 17, 17, 17, 17, 14),
    "P": (30, 17, 17, 30, 16, 16, 16),
    "R": (30, 17, 17, 30, 20, 18, 17),
    "S": (15, 16, 16, 14, 1, 1, 30),
    "T": (31, 4, 4, 4, 4, 4, 4),
    "U": (17, 17, 17, 17, 17, 17, 14),
    "V": (17, 17, 17, 17, 17, 10, 4),
}

INVOICE_LINES = [
    "FATTURA N. 2026-418",
    "CODICE: PMI-884",
    "IMPONIBILE: 1250.00 EUR",
    "IVA 22%: 275.00 EUR",
    "TOTALE: 1525.00 EUR",
]

SLOP_PHRASES = (
    "non esiti a",
    "nel panorama odierno",
    "è fondamentale sottolineare",
    "e fondamentale sottolineare",
    "gentile e stimato",
    "tuffiamoci",
    "siamo entusiasti di annunciare",
)


def _png_chunk(tag: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(tag + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)


def generate_synthetic_invoice_png(out_path: Optional[Path] = None, scale: int = 5) -> bytes:
    """Genera un PNG grayscale ad alto contrasto con i dati della fattura PMI."""
    pad_x, pad_y = 6, 6
    char_w, char_h = 5, 7
    spacing_x, spacing_y = 1, 4
    cols = max(len(line) for line in INVOICE_LINES)
    grid_w = pad_x * 2 + cols * (char_w + spacing_x)
    grid_h = pad_y * 2 + len(INVOICE_LINES) * (char_h + spacing_y)

    # Mappa di pixel: True = inchiostro nero, False = sfondo bianco
    pixels = [[False] * grid_w for _ in range(grid_h)]
    for li, line in enumerate(INVOICE_LINES):
        y0 = pad_y + li * (char_h + spacing_y)
        for ci, ch in enumerate(line.upper()):
            glyph = FONT_5X7.get(ch, FONT_5X7[" "])
            x0 = pad_x + ci * (char_w + spacing_x)
            for ry in range(char_h):
                bits = glyph[ry]
                for rx in range(char_w):
                    if (bits >> (4 - rx)) & 1:
                        pixels[y0 + ry][x0 + rx] = True

    width = grid_w * scale
    height = grid_h * scale
    raw_rows = bytearray()
    for y in range(height):
        raw_rows.append(0)  # filtro PNG None
        src_row = pixels[y // scale]
        for x in range(width):
            raw_rows.append(16 if src_row[x // scale] else 255)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0)
    png_bytes = (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", zlib.compress(bytes(raw_rows), 9))
        + _png_chunk(b"IEND", b"")
    )
    if out_path is not None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(png_bytes)
    return png_bytes


def _post_chat(base_url: str, payload: Dict[str, Any], timeout: int = 300) -> Tuple[Dict[str, Any], float]:
    headers = {
        "Content-Type": "application/json",
        "X-Hyperspace-Surface": "workbench",
        "X-Hyperspace-Tools": "off",
    }
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(base_url, data=body, headers=headers)
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.load(resp)
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", "replace")
        raise RuntimeError(f"HTTP {exc.code}: {err_body[:240]}") from exc
    return data, round(time.perf_counter() - t0, 2)


def _extract_tokens(resp: Dict[str, Any]) -> Tuple[int, int]:
    u = resp.get("usage") or {}
    return int(u.get("prompt_tokens") or 0), int(u.get("completion_tokens") or 0)


def eval_vision_invoice(base_url: str, model: str, invoice_uri: str, timeout: int) -> Dict[str, Any]:
    payload = {
        "model": model,
        "temperature": 0,
        "max_tokens": 512,
        "messages": [{
            "role": "user",
            "content": [
                {
                    "type": "text",
                    "text": (
                        "Leggi l'immagine della fattura e rispondi in una riga con: "
                        "NUMERO=<...>, CODICE=<...>, TOTALE=<...>. "
                        "Non inventare nulla che non sia leggibile nell'immagine."
                    ),
                },
                {"type": "image_url", "image_url": {"url": invoice_uri}},
            ],
        }],
    }
    try:
        resp, dt = _post_chat(base_url, payload, timeout=timeout)
    except Exception as exc:
        msg = str(exc)
        status = "no_vision" if any(k in msg.lower() for k in ("vision", "image", "400")) else "error"
        return {"task": "vision_invoice", "passed": False, "status": status, "elapsed_s": 0.0, "detail": msg}

    msg_obj = ((resp.get("choices") or [{}])[0].get("message") or {})
    text = str(msg_obj.get("content") or msg_obj.get("reasoning") or "")
    p_tok, c_tok = _extract_tokens(resp)
    norm = text.upper()
    has_num = "2026-418" in norm or "2026418" in norm
    has_cod = "PMI-884" in norm or "PMI884" in norm
    has_tot = "1525" in norm.replace(",", "")
    passed = has_num and has_cod and has_tot
    return {
        "task": "vision_invoice",
        "passed": passed,
        "status": "ok" if passed else "mismatch",
        "elapsed_s": dt,
        "prompt_tokens": p_tok,
        "completion_tokens": c_tok,
        "tok_per_s": round(c_tok / dt, 1) if dt > 0 and c_tok > 0 else 0.0,
        "detail": text.strip()[:220],
    }


def eval_tool_calling_office(base_url: str, model: str, timeout: int) -> Dict[str, Any]:
    tool_def = {
        "type": "function",
        "function": {
            "name": "crea_preventivo_office",
            "description": "Genera un preventivo aziendale .docx tramite OfficeCLI.",
            "parameters": {
                "type": "object",
                "properties": {
                    "cliente": {"type": "string", "description": "Ragione sociale cliente"},
                    "importo_netto": {"type": "number", "description": "Importo imponibile in EUR"},
                    "scadenza_giorni": {"type": "integer", "description": "Validita offerta in giorni"},
                },
                "required": ["cliente", "importo_netto", "scadenza_giorni"],
            },
        },
    }
    payload = {
        "model": model,
        "temperature": 0,
        "max_tokens": 512,
        "tools": [tool_def],
        "messages": [{
            "role": "user",
            "content": (
                "Prepara subito il preventivo Office per la PMI 'Rossi Meccanica Srl' "
                "da 4800 euro netti valido 30 giorni. Chiama lo strumento crea_preventivo_office."
            ),
        }],
    }
    try:
        resp, dt = _post_chat(base_url, payload, timeout=timeout)
    except Exception as exc:
        return {"task": "tool_calling_office", "passed": False, "status": "error", "elapsed_s": 0.0, "detail": str(exc)}

    msg_obj = ((resp.get("choices") or [{}])[0].get("message") or {})
    calls = msg_obj.get("tool_calls") or []
    p_tok, c_tok = _extract_tokens(resp)
    passed = False
    detail = str(msg_obj.get("content") or "")[:180]
    if calls:
        fn = calls[0].get("function") or {}
        name = fn.get("name")
        try:
            raw_args = fn.get("arguments") or "{}"
            args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
            passed = (
                name == "crea_preventivo_office"
                and "rossi" in str(args.get("cliente", "")).lower()
                and abs(float(args.get("importo_netto", 0)) - 4800.0) < 1e-6
                and int(args.get("scadenza_giorni", 0)) == 30
            )
            detail = f"{name}({json.dumps(args, ensure_ascii=False)})"
        except Exception as exc:
            detail = f"invalid args: {exc}"
    return {
        "task": "tool_calling_office",
        "passed": passed,
        "status": "ok" if passed else "mismatch",
        "elapsed_s": dt,
        "prompt_tokens": p_tok,
        "completion_tokens": c_tok,
        "tok_per_s": round(c_tok / dt, 1) if dt > 0 and c_tok > 0 else 0.0,
        "detail": detail[:220],
    }


def eval_italian_pmi_prose(base_url: str, model: str, timeout: int) -> Dict[str, Any]:
    payload = {
        "model": model,
        "temperature": 0.2,
        "max_tokens": 1536,
        "messages": [{
            "role": "user",
            "content": (
                "Scrivi una email aziendale italiana breve e concreta (massimo 90 parole, stile umano e diretto, "
                "senza frasi fatte) a 'Bianchi Impianti' per confermare l'ordine ORD-772 "
                "e la consegna fissata il 15 gennaio 2027."
            ),
        }],
    }
    try:
        resp, dt = _post_chat(base_url, payload, timeout=timeout)
    except Exception as exc:
        return {"task": "italian_pmi_prose", "passed": False, "status": "error", "elapsed_s": 0.0, "detail": str(exc)}

    msg_obj = ((resp.get("choices") or [{}])[0].get("message") or {})
    text = str(msg_obj.get("content") or msg_obj.get("reasoning") or "").strip()
    p_tok, c_tok = _extract_tokens(resp)
    low = text.lower()
    words = len(text.split())
    has_facts = ("bianchi" in low) and ("ord-772" in low or "772" in low) and ("15 gennaio 2027" in low)
    slop_hits = [s for s in SLOP_PHRASES if s in low]
    passed = has_facts and not slop_hits and 10 <= words <= 130
    return {
        "task": "italian_pmi_prose",
        "passed": passed,
        "status": "ok" if passed else f"words={words},slop={slop_hits}",
        "elapsed_s": dt,
        "prompt_tokens": p_tok,
        "completion_tokens": c_tok,
        "tok_per_s": round(c_tok / dt, 1) if dt > 0 and c_tok > 0 else 0.0,
        "detail": text.replace("\n", " ")[:220],
    }


def _exec_sandbox_python(code: str) -> str:
    with tempfile.TemporaryDirectory() as td:
        r = subprocess.run([sys.executable, "-I", "-c", code], cwd=td, capture_output=True, text=True, timeout=15)
        return (r.stdout + r.stderr)[-2000:]


def eval_gaia_l3_reasoning(base_url: str, model: str, timeout: int) -> Dict[str, Any]:
    tool_py = {
        "type": "function",
        "function": {
            "name": "run_python",
            "description": "Execute Python 3 and return stdout.",
            "parameters": {"type": "object", "properties": {"code": {"type": "string"}}, "required": ["code"]},
        },
    }
    question = (
        "An SME factory runs 3 assembly lines for one day:\n"
        "- Line A produces 145 units/hour for 7.5 hours, with 4% scrap.\n"
        "- Line B produces 92 units/hour for 6 hours, with 0 scrap.\n"
        "- Line C produces 210 units/hour for 4.2 hours, minus 12 defective units.\n"
        "All valid units are sold at 12.50 EUR each, then a 4% volume discount is applied to the total.\n"
        "Use run_python to calculate the exact net invoice amount in EUR.\n"
        "End with: FINAL ANSWER: [YOUR FINAL ANSWER]"
    )
    # 1044 + 552 + 870 = 2466 units; 2466 * 12.50 * 0.96 = 29592.0 EUR
    msgs: List[Dict[str, Any]] = [
        {"role": "system", "content": "Be exact. Use run_python for arithmetic, then output FINAL ANSWER: <number>."},
        {"role": "user", "content": question},
    ]
    total_dt = 0.0
    total_ptok = 0
    total_ctok = 0
    last_text = ""

    for turn in range(4):
        try:
            resp, dt = _post_chat(base_url, {
                "model": model,
                "temperature": 0,
                "max_tokens": 1024,
                "tools": [tool_py],
                "messages": msgs,
            }, timeout=timeout)
        except Exception as exc:
            return {"task": "gaia_l3_reasoning", "passed": False, "status": "error", "elapsed_s": total_dt, "detail": str(exc)}
        total_dt = round(total_dt + dt, 2)
        p_tok, c_tok = _extract_tokens(resp)
        total_ptok += p_tok
        total_ctok += c_tok

        msg_obj = ((resp.get("choices") or [{}])[0].get("message") or {})
        msgs.append(msg_obj)
        last_text = str(msg_obj.get("content") or msg_obj.get("reasoning") or "")
        calls = msg_obj.get("tool_calls") or []
        if not calls:
            break
        for idx, c in enumerate(calls):
            fn = c.get("function") or {}
            cid = c.get("id") or f"py_{turn}_{idx}"
            try:
                raw_args = fn.get("arguments") or "{}"
                args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
                out = _exec_sandbox_python(args.get("code", "")) if fn.get("name") == "run_python" else "unknown tool"
            except Exception as exc:
                out = f"error: {exc}"
            msgs.append({"role": "tool", "tool_call_id": cid, "content": out})

    m = re.findall(r"FINAL ANSWER:\s*([^\n]+)", last_text, flags=re.IGNORECASE)
    extracted = m[-1].strip().strip("[]").strip() if m else ""
    cleaned_num = re.sub(r"[^0-9.]", "", extracted.replace(",", ""))
    try:
        passed = bool(cleaned_num) and abs(float(cleaned_num) - 29592.0) < 0.01
    except ValueError:
        passed = False
    return {
        "task": "gaia_l3_reasoning",
        "passed": passed,
        "status": "ok" if passed else "mismatch",
        "elapsed_s": total_dt,
        "prompt_tokens": total_ptok,
        "completion_tokens": total_ctok,
        "tok_per_s": round(total_ctok / total_dt, 1) if total_dt > 0 and total_ctok > 0 else 0.0,
        "detail": f"FINAL ANSWER={extracted!r} (expected 29592)",
    }


def render_markdown_report(base_url: str, summary: List[Dict[str, Any]]) -> str:
    lines = [
        "# HyperSpace PMI & Multimodal Model Arena",
        "",
        f"- Endpoint: `{base_url}`",
        "",
        "| Modello | Score | T1 Vision | T2 Tool | T3 Italiano | T4 GAIA L3 | Tempo tot (s) |",
        "|---|---|---|---|---|---|---|",
    ]
    for row in summary:
        tasks = {t["task"]: t for t in row["results"]}
        def _fmt(name: str) -> str:
            t = tasks.get(name, {})
            mark = "PASS" if t.get("passed") else t.get("status", "FAIL")
            return f"{mark} ({t.get('elapsed_s', 0):.1f}s)"
        lines.append(
            f"| `{row['model']}` | **{row['score']}/4** | "
            f"{_fmt('vision_invoice')} | {_fmt('tool_calling_office')} | "
            f"{_fmt('italian_pmi_prose')} | {_fmt('gaia_l3_reasoning')} | {row['total_elapsed_s']:.1f} |"
        )
    lines.append("")
    return "\n".join(lines)


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base-url", required=True)
    ap.add_argument("--models", nargs="+", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--timeout", type=int, default=300)
    args = ap.parse_args(argv)

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    inv_path = out_dir / "synthetic_invoice.png"
    png_bytes = generate_synthetic_invoice_png(inv_path)
    invoice_uri = "data:image/png;base64," + base64.b64encode(png_bytes).decode("ascii")

    summary: List[Dict[str, Any]] = []
    for model in args.models:
        print(f"=== Benchmarking model: {model} ===", flush=True)
        res = [
            eval_vision_invoice(args.base_url, model, invoice_uri, args.timeout),
            eval_tool_calling_office(args.base_url, model, args.timeout),
            eval_italian_pmi_prose(args.base_url, model, args.timeout),
            eval_gaia_l3_reasoning(args.base_url, model, args.timeout),
        ]
        score = sum(1 for r in res if r["passed"])
        tot_s = round(sum(r.get("elapsed_s", 0.0) for r in res), 2)
        for r in res:
            print(f"  - {r['task']:20s}: {'PASS' if r['passed'] else r['status']:10s} ({r['elapsed_s']}s) -> {r['detail'][:90]}", flush=True)
        summary.append({"model": model, "score": score, "total_elapsed_s": tot_s, "results": res})

    (out_dir / "results.json").write_text(json.dumps({"base_url": args.base_url, "models": summary}, indent=2, ensure_ascii=False), encoding="utf-8")
    md = render_markdown_report(args.base_url, summary)
    (out_dir / "REPORT.md").write_text(md, encoding="utf-8")
    print("\n" + md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
