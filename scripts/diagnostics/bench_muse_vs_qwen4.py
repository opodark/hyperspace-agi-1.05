#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Head-to-head benchmark: ASUS Unsloth (Muse Glimmer 1.5) vs OMEN Strata (Qwen4-35B).

Reads ASUS_UNSLOTH_URL / ASUS_UNSLOTH_API_KEY from .env.mac (never prints secrets).
Measures TTFT, total latency, tok/s, AST validity, and unit-test execution.
"""
from __future__ import annotations

import ast
import concurrent.futures
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import Any, Dict, Tuple

PROMPT = """Write a compact, self-contained Python module (stdlib only) implementing a thread-safe
`TokenBucketLimiter(rate_per_sec: float, burst: int)` with `allow(cost: float = 1.0, now: float | None = None) -> bool`
and a `unittest.TestCase` class `TestTokenBucket` with 4 deterministic tests (using injected `now`).
Return ONLY a single ```python ... ``` code block, no prose."""


def _load_env_file(path: Path) -> None:
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.strip()
        v = v.strip().strip('"').strip("'")
        if k and k not in os.environ:
            os.environ[k] = v


def _get_first_model(base_url: str, api_key: str = "") -> str:
    headers = {"Accept": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    req = urllib.request.Request(f"{base_url.rstrip('/')}/v1/models", headers=headers)
    with urllib.request.urlopen(req, timeout=10) as resp:
        data = json.loads(resp.read().decode("utf-8", errors="replace"))
    items = data.get("data") or []
    if not items:
        raise RuntimeError(f"No models returned by {base_url}/v1/models")
    return str(items[0].get("id") or "")


def _extract_python(text: str) -> str:
    m = re.search(r"```python\s*(.*?)```", text, flags=re.S | re.I)
    if m:
        return m.group(1).strip()
    m = re.search(r"```\s*(.*?)```", text, flags=re.S)
    if m:
        return m.group(1).strip()
    return text.strip()


def _bench_endpoint(name: str, base_url: str, api_key: str = "") -> Dict[str, Any]:
    try:
        model_id = _get_first_model(base_url, api_key=api_key)
    except Exception as exc:
        return {"name": name, "ok": False, "error": f"models_failed: {exc}"}

    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    payload = json.dumps({
        "model": model_id,
        "messages": [{"role": "user", "content": PROMPT}],
        "temperature": 0.1,
        "max_tokens": 1536,
        "think": False,
        "stream": True,
    }).encode("utf-8")

    t0 = time.perf_counter()
    ttft = None
    chunks = []
    tokens = 0
    try:
        req = urllib.request.Request(f"{base_url.rstrip('/')}/v1/chat/completions", data=payload, headers=headers)
        with urllib.request.urlopen(req, timeout=240) as resp:
            for raw_line in resp:
                line = raw_line.decode("utf-8", errors="replace").strip()
                if not line.startswith("data:"):
                    continue
                body = line[5:].strip()
                if body == "[DONE]":
                    break
                try:
                    ev = json.loads(body)
                except Exception:
                    continue
                delta = ((ev.get("choices") or [{}])[0] or {}).get("delta") or {}
                piece = delta.get("content") or ""
                rpiece = delta.get("reasoning_content") or ""
                if piece or rpiece:
                    if ttft is None:
                        ttft = time.perf_counter() - t0
                    tokens += 1
                    if piece:
                        chunks.append(piece)
    except Exception as exc:
        return {"name": name, "model": model_id, "ok": False, "error": f"infer_failed: {exc}"}

    elapsed = time.perf_counter() - t0
    full_text = "".join(chunks)
    code = _extract_python(full_text)
    ast_ok = False
    ast_err = ""
    try:
        ast.parse(code)
        ast_ok = True
    except SyntaxError as exc:
        ast_err = f"{exc.msg} (line {exc.lineno})"

    tests_ok = False
    test_summary = ""
    if ast_ok:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "candidate.py"
            p.write_text(code + "\n\nif __name__ == '__main__':\n    import unittest\n    unittest.main()\n", encoding="utf-8")
            proc = subprocess.run([sys.executable, str(p)], capture_output=True, text=True, timeout=15)
            tests_ok = proc.returncode == 0
            out = (proc.stderr or proc.stdout or "").strip().splitlines()
            test_summary = " | ".join(out[-2:]) if out else ""

    return {
        "name": name,
        "model": model_id,
        "ok": True,
        "ttft_s": round(ttft or 0.0, 2),
        "elapsed_s": round(elapsed, 2),
        "chunks": tokens,
        "tok_s_approx": round(tokens / max(0.01, elapsed), 1),
        "chars": len(code),
        "ast_ok": ast_ok,
        "ast_err": ast_err,
        "tests_ok": tests_ok,
        "test_summary": test_summary[:180],
    }


def main() -> int:
    _load_env_file(Path(".env.mac"))
    asus_url = os.getenv("ASUS_UNSLOTH_URL", "http://100.64.31.18:8889").strip()
    asus_key = os.getenv("ASUS_UNSLOTH_API_KEY", "").strip()
    omen_url = os.getenv("OMEN_STRATA_URL", "http://100.104.238.125:47832").strip()
    omen_key = os.getenv("STRATA_REVIEWER_API_KEY", "").strip()

    targets: Tuple[Tuple[str, str, str], ...] = (
        ("ASUS-Unsloth (Muse 1.5)", asus_url, asus_key),
        ("OMEN-Strata (Qwen4-35B)", omen_url, omen_key),
    )
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        futs = [pool.submit(_bench_endpoint, n, u, k) for n, u, k in targets]
        results = [f.result() for f in futs]

    print(json.dumps(results, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
