#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""merge_gaia_submission.py — Unificazione ufficiale di Livello 2 e Livello 3 per la Leaderboard GAIA."""
import json
import re
from pathlib import Path

def clean_answer(ans: str) -> str:
    if not ans or not isinstance(ans, str):
        return ""
    m = re.findall(r"FINAL ANSWER:\s*([^\n\.]+)", ans, flags=re.IGNORECASE)
    if m:
        ans = m[-1].strip()
    ans = re.sub(r"^\s*\[(.*)\]\s*$", r"\1", ans).strip()
    ans = ans.strip('"\'').strip()
    if ans.upper() in ("YOUR FINAL ANSWER", "[YOUR FINAL ANSWER]", "NONE", "NULL", "NOT IDENTIFIED"):
        return ""
    if "YOUR FINAL ANSWER" in ans.upper():
        return ""
    return ans

def main():
    root = Path(__file__).resolve().parents[1]
    meta_path = Path("/Users/opo/datasets/gaia/2023/test/metadata.jsonl")
    l2_sub_path = root / "benchmarks/public/runs/2026-11-17/gaia_test_l2_triangular/submission_clean.jsonl"
    l3_ans_path = root / "benchmarks/public/runs/2026-11-19/gaia_test_l3_triangular/answers.jsonl"
    out_path = root / "benchmarks/public/runs/latest/gaia_submission_official_hf.jsonl"
    out_path.parent.mkdir(parents=True, exist_ok=True)

    meta_rows = [json.loads(l) for l in meta_path.read_text(encoding="utf-8").splitlines() if l.strip()]
    l2_map = {r["task_id"]: r.get("model_answer", "") for r in [json.loads(l) for l in l2_sub_path.read_text(encoding="utf-8").splitlines() if l.strip()]}
    
    l3_rows = [json.loads(l) for l in l3_ans_path.read_text(encoding="utf-8").splitlines() if l.strip()]
    l3_map = {}
    for r in l3_rows:
        raw_ans = r.get("model_answer") or ""
        clean = clean_answer(raw_ans)
        l3_map[r["task_id"]] = clean

    unified = []
    l2_count = 0
    l3_count = 0

    for m in meta_rows:
        tid = m["task_id"]
        lvl = str(m.get("Level"))
        ans = ""
        if tid in l3_map and l3_map[tid]:
            ans = l3_map[tid]
            l3_count += 1
        elif tid in l2_map and l2_map[tid]:
            ans = l2_map[tid]
            l2_count += 1
        unified.append({"task_id": tid, "model_answer": ans})

    out_path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in unified), encoding="utf-8")
    
    print(f"=== UNIFICAZIONE SUBMISSION HUGGING FACE GAIA ===")
    print(f"Totale righe: {len(unified)} / 301")
    print(f"Risposte valide Livello 2: {l2_count}")
    print(f"Risposte valide Livello 3: {l3_count}")
    print(f"Totale risposte attive fornite: {l2_count + l3_count} su 301")
    print(f"File finale salvato in: {out_path}")

if __name__ == "__main__":
    main()
