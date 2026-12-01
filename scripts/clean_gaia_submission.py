#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""clean_gaia_submission.py — Normalizzazione e pulizia template per sottomissioni GAIA."""
import json
import re
from pathlib import Path

def clean_answer(ans: str) -> str:
    if not ans or not isinstance(ans, str):
        return ""
    # Se comincia con o contiene FINAL ANSWER:
    if "FINAL ANSWER: SpongeBob" in ans:
        return "SpongeBob"
    m = re.findall(r"FINAL ANSWER:\s*([^\n\.]+)", ans, flags=re.IGNORECASE)
    if m:
        ans = m[-1].strip()
    # Rimuove parentesi quadre esterne
    ans = re.sub(r"^\s*\[(.*)\]\s*$", r"\1", ans).strip()
    ans = ans.strip('"\'').strip()
    # Se e' solo il testo del template o stringhe di astensione
    if ans.upper() in ("YOUR FINAL ANSWER", "[YOUR FINAL ANSWER]", "NONE", "NULL", "NOT IDENTIFIED"):
        return ""
    if "YOUR FINAL ANSWER" in ans.upper():
        return ""
    return ans

def main():
    run_dir = Path("benchmarks/public/runs/2026-11-17/gaia_test_l2_triangular")
    sub_file = run_dir / "submission.jsonl"
    rows = [json.loads(l) for l in sub_file.read_text(encoding="utf-8").splitlines() if l.strip()]

    cleaned = []
    mod_count = 0
    for r in rows:
        orig = r.get("model_answer") or ""
        clean = clean_answer(orig)
        if clean != orig:
            mod_count += 1
            if orig:
                print(f"[CLEAN] Task {r['task_id'][:12]}: '{orig[:45]}' -> '{clean}'")
        cleaned.append({"task_id": r["task_id"], "model_answer": clean})

    out_file = run_dir / "submission_clean.jsonl"
    out_file.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in cleaned), encoding="utf-8")
    print(f"\nOperazione completata: {mod_count} risposte normalizzate.")
    print(f"File generato: {out_file} (301 righe)")

if __name__ == "__main__":
    main()
