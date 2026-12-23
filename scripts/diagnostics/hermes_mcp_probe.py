#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Diagnostica read-only per il collegamento Hermes Agent <-> HyperSpace (/v1 + /mcp).

Uso:
    .venv/bin/python scripts/diagnostics/hermes_mcp_probe.py
    HYPERSPACE_MCP_TOKEN=... .venv/bin/python scripts/diagnostics/hermes_mcp_probe.py --base-url http://127.0.0.1:8085

Non stampa mai token o segreti in output.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from typing import Any


def _http_json(
    url: str,
    *,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    payload: dict[str, Any] | None = None,
    timeout: float = 5.0,
) -> tuple[int, Any]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req_headers = {"Accept": "application/json"}
    if payload is not None:
        req_headers["Content-Type"] = "application/json"
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, data=data, headers=req_headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            try:
                return resp.status, json.loads(raw)
            except json.JSONDecodeError:
                return resp.status, raw
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            return exc.code, json.loads(raw)
        except json.JSONDecodeError:
            return exc.code, raw
    except Exception as exc:
        return 0, str(exc)


def main() -> int:
    parser = argparse.ArgumentParser(description="Probe read-only per Hermes -> HyperSpace /v1 e /mcp")
    parser.add_argument("--base-url", default="http://127.0.0.1:8085", help="URL base del Control Plane")
    parser.add_argument("--omen-url", default="http://100.104.238.125:8889", help="URL opzionale OMEN Gemma 4 26B")
    parser.add_argument("--timeout", type=float, default=5.0, help="Timeout HTTP in secondi")
    args = parser.parse_args()

    base = args.base_url.rstrip("/")
    omen = args.omen_url.rstrip("/")
    token = os.environ.get("HYPERSPACE_MCP_TOKEN", "").strip()

    report: dict[str, Any] = {
        "control_plane": base,
        "v1_models": {},
        "omen_v1_models": {},
        "mcp_status": {},
        "mcp_tools_list": {},
    }

    # 1. Control Plane /v1/models
    code, body = _http_json(f"{base}/v1/models", timeout=args.timeout)
    if code == 200 and isinstance(body, dict):
        models = [m.get("id") for m in body.get("data", []) if isinstance(m, dict)]
        report["v1_models"] = {"ok": True, "status": code, "count": len(models), "models": models[:10]}
    else:
        report["v1_models"] = {"ok": False, "status": code, "detail": str(body)[:200]}

    # 2. OMEN /v1/models (Gemma 4 26B-A4B)
    code, body = _http_json(f"{omen}/v1/models", timeout=args.timeout)
    if code == 200 and isinstance(body, dict):
        models = [m.get("id") for m in body.get("data", []) if isinstance(m, dict)]
        report["omen_v1_models"] = {"ok": True, "status": code, "models": models[:5]}
    else:
        report["omen_v1_models"] = {"ok": False, "status": code, "detail": str(body)[:200]}

    # 3. Control Plane /mcp/status (pubblico, mai contiene token)
    code, body = _http_json(f"{base}/mcp/status", timeout=args.timeout)
    if code == 200 and isinstance(body, dict):
        report["mcp_status"] = {
            "ok": True,
            "status": code,
            "enabled": body.get("enabled"),
            "clients": list((body.get("clients") or {}).keys()) if isinstance(body.get("clients"), dict) else body.get("clients"),
        }
    else:
        report["mcp_status"] = {"ok": False, "status": code, "detail": str(body)[:200]}

    # 4. Authenticated MCP tools/list se HYPERSPACE_MCP_TOKEN e' presente
    if token:
        code, body = _http_json(
            f"{base}/mcp",
            method="POST",
            headers={"Authorization": f"Bearer {token}"},
            payload={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
            timeout=args.timeout,
        )
        if code == 200 and isinstance(body, dict) and isinstance(body.get("result"), dict):
            tools = [t.get("name") for t in body["result"].get("tools", []) if isinstance(t, dict)]
            report["mcp_tools_list"] = {"ok": True, "status": code, "tools_count": len(tools), "tools": tools}
        else:
            report["mcp_tools_list"] = {"ok": False, "status": code, "detail": str(body)[:200]}
    else:
        report["mcp_tools_list"] = {"skipped": True, "reason": "HYPERSPACE_MCP_TOKEN non impostato in ambiente"}

    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if (report["v1_models"].get("ok") or report["omen_v1_models"].get("ok")) else 1


if __name__ == "__main__":
    raise SystemExit(main())
