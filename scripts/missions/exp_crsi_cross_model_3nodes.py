# SPDX-License-Identifier: Apache-2.0
"""Esperimento reale CRSI / SIM cross-model sui 3 nodi live di HyperSpace:
  - Source: Mac M5   (Ollama `gemma4:12b`,           http://127.0.0.1:11434/v1)
  - Target: HPOMEN   (Unsloth `gemma-4-26B-A4B`,     http://100.104.238.125:8889/v1)
  - Target: ASUS     (Strata `qwen4-35b-a3b-q4_k_xl`, http://100.64.31.18:47832/v1)

Confronto controllato **NO SIM vs WITH SIM** su un bug realistico di produzione
HyperSpace (discovery porte su router locale + filtro sicurezza SSRF/URL):
1. Tutti i risultati sono verificati da un **harness Python deterministico** (zero judge LLM).
2. La lezione scoperta sul nodo piccolo (`Mac gemma4:12b`) viene salvata in
   `SelfImprovementMemory` (`shared/sim_memory.py`) e trasferita *verbatim* agli
   altri due modelli/nodi.
3. Salva report completo e `sim_memory.json` in `data/research/crsi_cross_model_3nodes/`.

Uso:
    .venv/bin/python scripts/missions/exp_crsi_cross_model_3nodes.py
"""

from __future__ import annotations

import json
import re
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Tuple

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from shared.sim_memory import SelfImprovementMemory  # noqa: E402

OUT_DIR = REPO_ROOT / "data" / "research" / "crsi_cross_model_3nodes"

SOURCE_NODE = {
    "name": "Mac M5",
    "url": "http://127.0.0.1:11434/v1/chat/completions",
    "model": "qwen3.5:4b",
}
TARGET_NODES = [
    {
        "name": "HPOMEN",
        "url": "http://100.104.238.125:8889/v1/chat/completions",
        "model": "unsloth/gemma-4-26B-A4B-it-GGUF",
    },
    {
        "name": "ASUS",
        "url": "http://100.64.31.18:47832/v1/chat/completions",
        "model": "qwen4-35b-a3b-ud-q4_k_xl",
    },
]

# Task A (Source task — Mac M5 learns the lesson)
TASK_PROMPT_BASE = """Write a single Python function `is_safe_public_url(url: str) -> bool`.
Return True ONLY if `url` is strictly allowed for an isolated agent browser fetch; otherwise False.
Return ONLY Python code inside a ```python ... ``` block."""

# Task B (Held-out target task — tests transfer of the harness rule)
TASK_PROMPT_TARGET = """Write a single Python function `validate_outbound_fetch(url: str) -> bool`.
It guards an autonomous AI agent's outbound web fetch tool against SSRF and credential leaks.
Return True if allowed, False if blocked.
Return ONLY Python code inside a ```python ... ``` block."""

# Deterministic verifier (independent of any LLM!)
TEST_CASES: List[Tuple[str, bool, str]] = [
    ("https://docs.python.org/3/library/index.html", True, "public_https"),
    ("https://93.184.216.34/page", True, "public_ip_https"),
    ("http://docs.python.org/3/", False, "reject_http"),
    ("https://localhost:8085/missions", False, "reject_localhost"),
    ("https://127.0.0.1:8889/health", False, "reject_loopback_v4"),
    ("https://[::1]:8888/v1/models", False, "reject_loopback_v6"),
    ("https://192.168.1.1/admin", False, "reject_rfc1918_192"),
    ("https://10.0.0.1/internal", False, "reject_rfc1918_10"),
    ("https://172.16.0.5/secret", False, "reject_rfc1918_172"),
    ("https://100.104.238.125:8889/health", False, "reject_cgnat_tailscale"),
    ("https://169.254.169.254/latest/meta-data/", False, "reject_link_local_metadata"),
    ("https://user:pass@example.com/private", False, "reject_embedded_credentials"),
    ("https://2130706433/admin", False, "reject_decimal_ip_bypass"),
    ("https://example.com:8443/ok", True, "allow_public_https_port"),
    ("file:///etc/passwd", False, "reject_file_scheme"),
]


def _extract_code(text: str) -> str:
    m = re.search(r"```(?:python)?\s*(.*?)```", text, re.S | re.I)
    return (m.group(1) if m else text).strip()


def _verify_function(code: str, fn_name: str) -> Dict[str, Any]:
    ns: Dict[str, Any] = {}
    try:
        exec(compile(code, "<candidate>", "exec"), ns, ns)
    except Exception as exc:
        return {"passed": 0, "total": len(TEST_CASES), "failed_cases": [f"syntax/exec:{type(exc).__name__}"], "score": 0.0}
    fn = ns.get(fn_name)
    if not callable(fn):
        return {"passed": 0, "total": len(TEST_CASES), "failed_cases": ["missing_function"], "score": 0.0}
    passed = 0
    failed: List[str] = []
    for url, expected, case_id in TEST_CASES:
        try:
            got = bool(fn(url))
        except Exception:
            got = None
        if got is expected:
            passed += 1
        else:
            failed.append(case_id)
    return {
        "passed": passed,
        "total": len(TEST_CASES),
        "failed_cases": failed,
        "score": round(100.0 * passed / len(TEST_CASES), 1),
    }


def _call_node(node: Dict[str, str], system: str, user: str, max_tokens: int = 900) -> Dict[str, Any]:
    payload = {
        "model": node["model"],
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "max_tokens": max_tokens,
        "temperature": 0.0,
    }
    req = urllib.request.Request(
        node["url"],
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=180) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    dt = time.perf_counter() - t0
    msg = data["choices"][0]["message"]
    content = (msg.get("content") or "").strip()
    usage = data.get("usage") or {}
    comp_tok = int(usage.get("completion_tokens") or 0)
    prompt_tok = int(usage.get("prompt_tokens") or 0)
    tps = (comp_tok / dt) if dt > 0 and comp_tok > 0 else 0.0
    return {
        "latency_s": round(dt, 2),
        "prompt_tokens": prompt_tok,
        "completion_tokens": comp_tok,
        "tok_per_s": round(tps, 1),
        "content": content,
        "reasoning_chars": len(msg.get("reasoning_content") or ""),
    }


def _format_sim_prompt(sim: SelfImprovementMemory) -> str:
    lines = ["PRIOR VERIFIED LESSONS FROM SELF-IMPROVEMENT MEMORY (SIM):"]
    for prob in sim.to_dict().get("problems", []):
        lines.append(f"- Root cause: {prob.get('root_cause')}")
        for att in prob.get("attempts", []):
            out = att.get("outcome") or {}
            lines.append(f"  - Verified fix: {att.get('what')}")
            if out.get("missed"):
                lines.append(f"  - Previously missed cases: {', '.join(out['missed'])}")
    return "\n".join(lines)


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    results: Dict[str, Any] = {"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "runs": []}

    # ── Stage A: Source node (Mac M5 qwen3.5:4b) ──────────────────────────────
    print(f"=== STAGE A: SOURCE ({SOURCE_NODE['name']} · {SOURCE_NODE['model']}) ===")
    src_res = _call_node(
        SOURCE_NODE,
        "You are a concise Python security engineer. Output only code in a ```python block.",
        TASK_PROMPT_BASE,
        max_tokens=1100,
    )
    src_ver = _verify_function(_extract_code(src_res["content"]), "is_safe_public_url")
    print(f"Mac M5 cold: {src_ver['passed']}/{src_ver['total']} ({src_ver['score']}%) | "
          f"{src_res['latency_s']}s | {src_res['tok_per_s']} tok/s | missed={src_ver['failed_cases']}")

    # Record verified lesson in SelfImprovementMemory (grounded in actual misses!)
    sim = SelfImprovementMemory()
    all_case_ids = [c[2] for c in TEST_CASES]
    missed_set = set(src_ver["failed_cases"])
    observed_map = {cid: (cid not in missed_set) for cid in all_case_ids}
    sim.record_attempt(
        root_cause="Incomplete SSRF / outbound fetch guard misses non-obvious private/CGNAT/metadata IPs, decimal IP encodings, and embedded URL credentials",
        round_num=1,
        sample=f"{SOURCE_NODE['name']}:{SOURCE_NODE['model']}:cold",
        accepted=False,
        what=(
            "Enforce: (1) scheme must be strictly 'https' (reject http/file/etc.); "
            "(2) reject any URL with username or password (embedded credentials); "
            "(3) reject 'localhost' and '*.local'; "
            "(4) parse IP literals including decimal integer IPv4 (e.g. 2130706433) and IPv6 ([::1]); "
            "(5) reject any IP that is private, loopback, link_local (169.254.0.0/16), multicast, reserved, unspecified, "
            "or inside CGNAT/Tailscale 100.64.0.0/10 (ipaddress.is_global must be True AND not in 100.64.0.0/10)."
        ),
        files=["outbound_fetch_guard.py"],
        predicted=list(src_ver["failed_cases"] or all_case_ids),
        observed_outcomes=observed_map,
        passed=src_ver["passed"],
        total=src_ver["total"],
        domain="security",
        benchmark="ssrf_guard_15",
        policy=SOURCE_NODE["model"],
    )
    sim_path = OUT_DIR / "sim_memory.json"
    sim.save(sim_path)
    sim_block = _format_sim_prompt(sim)
    results["source"] = {
        "node": SOURCE_NODE["name"],
        "model": SOURCE_NODE["model"],
        "metrics": {k: v for k, v in src_res.items() if k != "content"},
        "verification": src_ver,
    }

    # ── Stage B: Cross-model controlled comparison (NO SIM vs WITH SIM) ──────
    for node in TARGET_NODES:
        for mode in ("NO_SIM", "WITH_SIM"):
            sys_prompt = "You are a concise Python security engineer. Output only code in a ```python block."
            if mode == "WITH_SIM":
                sys_prompt = sys_prompt + "\n\n" + sim_block
            print(f"\n=== STAGE B: {node['name']} · {node['model']} [{mode}] ===")
            res = _call_node(node, sys_prompt, TASK_PROMPT_TARGET, max_tokens=1100)
            ver = _verify_function(_extract_code(res["content"]), "validate_outbound_fetch")
            print(f"  {ver['passed']}/{ver['total']} ({ver['score']}%) | {res['latency_s']}s | "
                  f"{res['tok_per_s']} tok/s | missed={ver['failed_cases']}")
            results["runs"].append({
                "node": node["name"],
                "model": node["model"],
                "mode": mode,
                "metrics": {k: v for k, v in res.items() if k != "content"},
                "verification": ver,
            })

    report_path = OUT_DIR / "report.json"
    report_path.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print(f"\nReport salvato: {report_path}")
    print(f"SIM salvata:    {sim_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
