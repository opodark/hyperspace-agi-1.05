#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Diagnostica read-only per il backend di inferenza Strata (niko1221/strata).

Verifica:
  1. Raggiungibilita' di Strata (`GET /v1/models`) e lista modelli caricati.
  2. Compatibilita' Docker (`Host: host.docker.internal:<port>`): intercetta il
     blocco DNS-rebinding HTTP 403 di Strata prima che i container Docker falliscano.
  3. (Opzionale, `--smoke`) Micro-completamento con `reasoning_effort="none"` per
     misurare latenza e tok/s reali.

Uso:
  .venv/Scripts/python.exe scripts/diagnostics/check_strata.py
  .venv/Scripts/python.exe scripts/diagnostics/check_strata.py --url http://127.0.0.1:47831 --smoke
  .venv/Scripts/python.exe scripts/diagnostics/check_strata.py --json

Perimetro: sola lettura HTTP verso l'endpoint Strata locale. Non modifica file,
non stampa token (`STRATA_API_KEY` letta solo da env se presente e mai loggata).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request


def _request(url: str, *, method: str = "GET", headers: dict | None = None,
             body: dict | None = None, timeout: float = 10.0) -> tuple[int, dict | str]:
    req_headers = dict(headers or {})
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        req_headers.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(url, data=data, headers=req_headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            try:
                return resp.status, json.loads(raw)
            except ValueError:
                return resp.status, raw[:200]
    except urllib.error.HTTPError as err:
        try:
            raw = err.read().decode("utf-8", errors="replace") if err.fp else ""
        finally:
            err.close()
        return err.code, raw[:200]
    except Exception as err:
        return 0, str(err)[:200]


def check_strata(base_url: str, *, api_key: str = "", smoke: bool = False,
                 timeout: float = 30.0) -> dict:
    base = base_url.rstrip("/")
    parsed = urllib.parse.urlparse(base)
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    auth = {"Authorization": f"Bearer {api_key}"} if api_key else {}

    report: dict = {
        "url": base,
        "auth_configured": bool(api_key),
        "reachable": False,
        "models": [],
        "docker_host_check": {"tested": False, "ok": None, "status": None, "hint": ""},
        "smoke": None,
    }

    status, payload = _request(f"{base}/v1/models", headers=auth, timeout=min(timeout, 8.0))
    if status != 200 or not isinstance(payload, dict) or "data" not in payload:
        report["error"] = f"GET /v1/models -> HTTP {status}: {payload}"
        return report

    report["reachable"] = True
    for item in payload.get("data") or []:
        if not isinstance(item, dict) or not item.get("id"):
            continue
        st = item.get("status")
        arch = item.get("architecture") or {}
        report["models"].append({
            "id": item["id"],
            "owned_by": item.get("owned_by", ""),
            "status": st.get("value", "loaded") if isinstance(st, dict) else "loaded",
            "context_length": item.get("context_length"),
            "input_modalities": arch.get("input_modalities", []),
        })

    # Verifica protezione Host header di Strata per container Docker (host.docker.internal)
    if parsed.hostname in ("127.0.0.1", "localhost"):
        docker_hdrs = {**auth, "Host": f"host.docker.internal:{port}"}
        d_status, _ = _request(f"{base}/v1/models", headers=docker_hdrs, timeout=5.0)
        ok = d_status == 200
        hint = ""
        if d_status == 403:
            hint = (
                "Strata blocca Host: host.docker.internal con HTTP 403 (protezione DNS rebinding). "
                "Imposta STRATA_ALLOWED_HOSTS=host.docker.internal su Windows e riavvia Strata Desktop, "
                "oppure configura una API key in Strata + STRATA_API_KEY in .env."
            )
        report["docker_host_check"] = {
            "tested": True,
            "ok": ok,
            "status": d_status,
            "hint": hint,
        }

    if smoke and report["models"]:
        model_id = report["models"][0]["id"]
        t0 = time.perf_counter()
        s_status, s_payload = _request(
            f"{base}/v1/chat/completions",
            method="POST",
            headers=auth,
            body={
                "model": model_id,
                "messages": [{"role": "user", "content": "Rispondi solo: OK"}],
                "max_tokens": 16,
                "temperature": 0,
                "reasoning_effort": "none",
            },
            timeout=timeout,
        )
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
        if s_status == 200 and isinstance(s_payload, dict):
            msg = ((s_payload.get("choices") or [{}])[0] or {}).get("message") or {}
            timings = s_payload.get("timings") or {}
            usage = s_payload.get("usage") or {}
            report["smoke"] = {
                "ok": True,
                "model": model_id,
                "reply": str(msg.get("content") or "").strip()[:80],
                "elapsed_ms": elapsed_ms,
                "tokens_per_sec": timings.get("predicted_per_second"),
                "prompt_tokens_per_sec": timings.get("prompt_per_second"),
                "reasoning_tokens": (usage.get("completion_tokens_details") or {}).get("reasoning_tokens"),
            }
        else:
            report["smoke"] = {
                "ok": False,
                "model": model_id,
                "status": s_status,
                "elapsed_ms": elapsed_ms,
                "error": str(s_payload)[:160],
            }

    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Verifica salute e compatibilita' Docker di Strata.")
    parser.add_argument(
        "--url",
        default=(os.getenv("STRATA_URL") or "http://127.0.0.1:47831").replace("host.docker.internal", "127.0.0.1"),
        help="Base URL di Strata (default: STRATA_URL o http://127.0.0.1:47831)",
    )
    parser.add_argument("--smoke", action="store_true", help="Esegue una micro-inferenza di prova.")
    parser.add_argument("--json", action="store_true", help="Stampa output JSON compatto.")
    parser.add_argument("--timeout", type=float, default=30.0, help="Timeout smoke test in secondi.")
    args = parser.parse_args()

    api_key = os.getenv("STRATA_API_KEY", "").strip()
    report = check_strata(args.url, api_key=api_key, smoke=args.smoke, timeout=args.timeout)

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"Strata URL      : {report['url']}")
        print(f"Raggiungibile   : {'SI' if report['reachable'] else 'NO'}")
        if report.get("error"):
            print(f"Errore          : {report['error']}")
        for m in report["models"]:
            mods = ",".join(m.get("input_modalities") or []) or "text"
            print(f"Modello         : {m['id']} (status={m['status']}, ctx={m['context_length']}, in={mods})")
        dhc = report["docker_host_check"]
        if dhc["tested"]:
            dhc_label = "OK" if dhc["ok"] else f"BLOCCATO (HTTP {dhc['status']})"
            print(f"Docker Host chk : {dhc_label}")
            if dhc["hint"]:
                print(f"  -> {dhc['hint']}")
        if report["smoke"] is not None:
            sm = report["smoke"]
            if sm["ok"]:
                print(
                    f"Smoke test      : OK reply={sm['reply']!r} "
                    f"tps={sm.get('tokens_per_sec')} elapsed={sm['elapsed_ms']}ms "
                    f"reasoning_tok={sm.get('reasoning_tokens')}"
                )
            else:
                print(f"Smoke test      : FAIL (HTTP {sm.get('status')}) {sm.get('error')}")

    if not report["reachable"]:
        return 1
    if report["smoke"] is not None and not report["smoke"]["ok"]:
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
