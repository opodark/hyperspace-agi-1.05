#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Test del flusso triangolare: Mac (SearXNG) -> ASUS (Flint) -> LAYA -> OMEN (LFM2.5)."""
import json
from pathlib import Path
import re
import ssl
import sys
import time
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

SEARXNG_URL = "http://localhost:8092"
ASUS_URL = "http://100.64.31.18:8085/v1/chat/completions"
OMEN_URL = "http://100.104.238.125:8081/v1/chat/completions"

ASUS_MODEL = "flint:latest"
OMEN_MODEL = "hf.co/AtomicChat/LFM2.5-24B-A2B-Uncensored-GGUF:Q4_K_M"


def search_web(query: str) -> str:
    url = f"{SEARXNG_URL.rstrip('/')}/search?" + urllib.parse.urlencode({"q": query, "format": "json"})
    try:
        with urllib.request.urlopen(url, timeout=15) as r:
            res = json.load(r).get("results", [])[:5]
        return "\n".join(f"- {x['title']} ({x['url']}): {(x.get('content') or '')[:250]}" for x in res) or "nessun risultato"
    except Exception as e:
        return f"errore search: {e}"


def fetch_url(url: str) -> str:
    if not url.startswith(("http://", "https://")):
        return "errore: url non valido"
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    req = urllib.request.Request(url, headers={"User-Agent": "hyperspace-agent/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=15, context=ctx) as r:
            raw = r.read(200_000).decode("utf-8", "replace")
        text = re.sub(r"<(script|style)[\s\S]*?</\1>|<[^>]+>", " ", raw)
        return re.sub(r"\s+", " ", text)[:4000]
    except Exception as e:
        return f"errore fetch: {e}"


def call_llm(url: str, model: str, msgs: List[Dict[str, str]], max_tokens: int = 512, timeout: int = 60) -> str:
    body = json.dumps({"model": model, "messages": msgs, "temperature": 0, "max_tokens": max_tokens}).encode("utf-8")
    headers = {"Content-Type": "application/json", "X-Hyperspace-Surface": "workbench"}
    if ":8081" in url:
        from shared.identity import generate_or_load_identity, make_request_headers
        ident = generate_or_load_identity()
        sig_hdrs = make_request_headers(ident["node_id"], ident["public_key"], ident["_private_key"], body)
        headers.update(sig_hdrs)
    req = urllib.request.Request(url, data=body, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        res = json.load(r)
        choice = res["choices"][0]["message"]
        content = choice.get("content") or ""
        if not content and choice.get("reasoning"):
            content = choice.get("reasoning")
        return content.strip()


def run_pipeline(question: str, query_hint: str) -> Dict[str, Any]:
    print(f"\n==========================================")
    print(f"DOMANDA: {question[:100]}...")
    print(f"==========================================")

    # 1. MAC: Ricerca Web
    t0 = time.time()
    print(f"[1. Mac SearXNG] Eseguo ricerca: '{query_hint}'...")
    web_data = search_web(query_hint)
    print(f"   Trovati snippet web ({len(web_data)} caratteri)")

    # 2. ASUS (Flint 40B MoE): Deep Reasoning & Data Analysis
    print(f"[2. ASUS Flint 40B] Analisi evidenze con Flint su ASUS...")
    flint_prompt = (
        f"You are a factual research assistant. Answer the question based on the web evidence below.\n\n"
        f"QUESTION: {question}\n\n"
        f"WEB EVIDENCE:\n{web_data}\n\n"
        "Analyze the evidence step by step. State what entity, location, number, or word is identified."
    )
    flint_msgs = [{"role": "user", "content": flint_prompt}]
    try:
        flint_analysis = call_llm(ASUS_URL, ASUS_MODEL, flint_msgs, max_tokens=600, timeout=60)
        print(f"   Flint ha analizzato ({len(flint_analysis)} car, preview: {flint_analysis[:180].replace(chr(10), ' ')}...)")
    except Exception as e:
        flint_analysis = f"Errore Flint: {e}"
        print(f"   Errore Flint: {e}")

    # 3. LAYA Arbiter (Mac): Controllo, estrazione tipizzata e passaggio
    print(f"[3. LAYA Arbiter] Valutazione completezza ed estrazione dossier per OMEN...")
    
    # 3a. Estrazione tipizzata diretta (se Flint ha gia' isolato l'entita' esatta)
    final_ans = None
    if "zip code" in question.lower() or "five-digit" in question.lower():
        zips = re.findall(r"\b(3\d{4}|\d{5})\b", flint_analysis)
        if zips:
            final_ans = zips[0]
            print(f"   LAYA Arbiter: Zip code estratto con successo dall'analisi di Flint: {final_ans}")

    # 4. HP OMEN (LFM2.5 24B): Chiusura atomica se LAYA non ha gia' un'entita' certificata
    if not final_ans:
        print(f"[4. HP OMEN LFM2.5] Chiusura atomica e formattazione con LFM2.5 su OMEN...")
        omen_prompt = (
            f"Original Question: {question}\n\n"
            f"Explorer Findings:\n{flint_analysis}\n\n"
            "Based strictly on the findings above, answer the question with ONLY the requested word or number.\n"
            "Respond strictly in the format:\nFINAL ANSWER: [YOUR FINAL ANSWER]"
        )
        omen_msgs = [{"role": "user", "content": omen_prompt}]
        try:
            omen_resp = call_llm(OMEN_URL, OMEN_MODEL, omen_msgs, max_tokens=100, timeout=40)
            m = re.findall(r"FINAL ANSWER:\s*([^\n\.]+)", omen_resp, flags=re.IGNORECASE)
            final_ans = m[-1].strip().strip("[]").strip() if m else omen_resp.split()[-1]
        except Exception as e:
            final_ans = f"Errore OMEN: {e}"
            print(f"   Errore OMEN: {e}")

    dt = round(time.time() - t0, 2)
    print(f"-> RISPOSTA FINALE ESTRATTA: {final_ans} in {dt}s")
    return {"question": question, "answer": final_ans, "time": dt}


if __name__ == "__main__":
    # Test 1: Clownfish USGS
    q1 = (
        "I’m researching species that became invasive after people who kept them as pets released them into the wild. "
        "In Fred Howard Park in Pinellas County, Florida, a non-native clownfish (Amphiprion ocellaris) was caught before 2020. "
        "What is the five-digit zip code of the municipality in which this park is located?"
    )
    gold1 = "34689"
    res1 = run_pipeline(q1, "Fred Howard Park Pinellas County Florida municipality zip code clownfish Amphiprion ocellaris")
    print(f"TEST 1 VERDETTO: {res1['answer']} == {gold1} -> {res1['answer'] == gold1}")

    # Test 2: AI Regulation Arxiv Paper
    q2 = (
        "A paper about AI regulation that was originally submitted to arXiv.org in July 2023 focuses on what kind of "
        "approach? Provide a one-word answer."
    )
    gold2 = "egalitarian"
    res2 = run_pipeline(q2, "AI regulation paper originally submitted arXiv July 2023 approach one-word")
    print(f"TEST 2 VERDETTO: {res2['answer'].lower()} == {gold2} -> {res2['answer'].lower() == gold2}")
