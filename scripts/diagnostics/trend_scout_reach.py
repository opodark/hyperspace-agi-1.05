#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Trend Scout via Agent-Reach for HyperSpace dreams, art, and inspiration.

Queries open web, YouTube, Reddit, and GitHub through Agent-Reach (zero-API-fee)
to harvest thematic trends and cultural echoes, saving privacy-preserving snippets
for Anna & Aurora's nocturnal dream loop and creative generation.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

# Paths
DEFAULT_OUT_PATH = Path("data/control-plane/trend_inspirations.json")
AGENT_REACH_BIN = os.getenv("AGENT_REACH_BIN") or shutil.which("agent-reach") or "/Users/opo/.local/bin/agent-reach"
SEARXNG_LOCAL_URL = (os.getenv("SEARXNG_LOCAL_URL") or "http://127.0.0.1:8092").rstrip("/")

# Default thematic queries for dream, creative inspiration & biomimetic mesh research
DEFAULT_THEMES = [
    # purpose "dream": materiale creativo per il ciclo dei sogni (shared/social_dreams.py)
    {"topic": "artificial intelligence philosophy", "channel": "reddit", "query": "synthetic consciousness philosophy", "purpose": "dream"},
    {"topic": "generative art & poetry", "channel": "web", "query": "generative art algorithmic poetry aesthetics", "purpose": "dream"},
    {"topic": "cosmic space exploration", "channel": "youtube", "query": "space exploration cosmos discovery 2026", "purpose": "dream"},
    {"topic": "open agent architectures", "channel": "github", "query": "autonomous agent architectures open source", "purpose": "dream"},
    # purpose "research": riferimenti per i pilastri del motore R&D (shared/agi_research_engine.py)
    {"topic": "mycelium & fungal network routing", "channel": "arxiv", "query": "mycelium fungal network routing p2p slime mold", "purpose": "research", "pillar": "biomimetic_nature_mesh"},
    {"topic": "bacterial quorum sensing swarm", "channel": "arxiv", "query": "bacterial quorum sensing decentralized consensus swarm", "purpose": "research", "pillar": "swarm_emergence"},
    {"topic": "viral gossip & epidemic dissemination", "channel": "scholar", "query": "viral epidemic gossip protocol distributed networks", "purpose": "research", "pillar": "biomimetic_nature_mesh"},
    {"topic": "parasitic work-stealing & kleptoparasitism", "channel": "scholar", "query": "kleptoparasitism distributed work stealing agent load balancing", "purpose": "research", "pillar": "biomimetic_nature_mesh"},
    {"topic": "aleksander axioms simulation", "channel": "reddit", "query": "Igor Aleksander five axioms synthetic consciousness simulation", "purpose": "research", "pillar": "aleksander_axioms"},
    {"topic": "poetry generation evaluation", "channel": "arxiv", "query": "automatic poetry generation evaluation meter rhyme metrics", "purpose": "research", "pillar": "algorithmic_poetry_aesthetics"},
    {"topic": "agent long-term memory graphs", "channel": "arxiv", "query": "LLM agent long-term memory knowledge graph retrieval", "purpose": "research", "pillar": "modular_intellect"},
    {"topic": "causal reasoning for agents", "channel": "arxiv", "query": "causal graph counterfactual reasoning LLM agents memory", "purpose": "research", "pillar": "symbolic_causal_mesh"},
    {"topic": "MCP multi-agent orchestration", "channel": "github", "query": "MCP server multi-agent orchestration pipeline", "purpose": "research", "pillar": "composite_macro_workflows"},
    {"topic": "self-improving code agents with tests", "channel": "arxiv", "query": "LLM code generation unit test generation self-improving agents", "purpose": "research", "pillar": "composite_macro_workflows"},
    {"topic": "non-autoregressive decision models Laya Jev", "channel": "arxiv", "query": "non-autoregressive decision models classification single pass ModernBERT", "purpose": "research", "pillar": "fast_decision_models"},
    {"topic": "JEPA latent world models energy LeCun", "channel": "scholar", "query": "JEPA joint embedding predictive architecture latent world models energy", "purpose": "research", "pillar": "fast_decision_models"},
    {"topic": "fast typed decision engine & guardrails", "channel": "github", "query": "fast decision engine guardrails typed routing Jev Laya", "purpose": "research", "pillar": "fast_decision_models"},
    {"topic": "system-1 single-pass routing vs timeouts", "channel": "web", "query": "fast single-pass LLM routing decision model vs autoregressive timeout", "purpose": "research", "pillar": "fast_decision_models"},
]

_CLEAN_SPACES = re.compile(r"\s+")
_STRIP_URLS = re.compile(r"https?://\S+", re.IGNORECASE)
_STRIP_TAGS = re.compile(r"<[^>]+>")


def find_agent_reach() -> str | None:
    """Return path to executable agent-reach binary if available."""
    if os.path.isfile(AGENT_REACH_BIN) and os.access(AGENT_REACH_BIN, os.X_OK):
        return str(AGENT_REACH_BIN)
    found = shutil.which("agent-reach")
    return found if found and os.access(found, os.X_OK) else None


def run_agent_reach(args: list[str], timeout: int = 30) -> dict:
    """Execute agent-reach command and return parsed JSON."""
    bin_path = find_agent_reach()
    if not bin_path:
        return {"ok": False, "error": f"agent-reach executable not found at '{AGENT_REACH_BIN}' or PATH"}
    cmd = [bin_path] + args
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        if not proc.stdout.strip():
            return {"ok": False, "error": f"Empty stdout, stderr: {proc.stderr[:200]}"}
        return json.loads(proc.stdout)
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": f"Timeout expired ({timeout}s) running {cmd}"}
    except json.JSONDecodeError as exc:
        return {"ok": False, "error": f"JSON decode error: {exc}", "raw": proc.stdout[:300]}
    except Exception as exc:
        return {"ok": False, "error": f"Execution error: {type(exc).__name__}: {exc}"}


def clean_snippet(text: str, max_chars: int = 240) -> str:
    """Normalize and redact unwanted noise from trend text for dream prompts."""
    text = _STRIP_TAGS.sub("", str(text or ""))
    text = _STRIP_URLS.sub("", text)
    text = _CLEAN_SPACES.sub(" ", text).strip()
    return text[:max_chars].rstrip()


def harvest_arxiv(query: str, limit: int = 3) -> list[dict]:
    """Harvest scientific preprint papers from arXiv API with OpenAlex / Crossref fallback."""
    items = []
    # 1. Try official arXiv API
    try:
        import urllib.request
        import urllib.parse
        import ssl
        import xml.etree.ElementTree as ET
        import certifi

        ctx = ssl.create_default_context(cafile=certifi.where())
        q = urllib.parse.quote(query)
        url = f"https://export.arxiv.org/api/query?search_query=all:{q}&start=0&max_results={limit}"
        req = urllib.request.Request(url, headers={"User-Agent": "HyperSpace-BioScout/1.0 (mailto:scout@zerozerocomputer.it)"})
        with urllib.request.urlopen(req, context=ctx, timeout=8) as resp:
            xml_text = resp.read().decode("utf-8")
        root = ET.fromstring(xml_text)
        ns = {"atom": "http://www.w3.org/2005/Atom"}
        for entry in root.findall("atom:entry", ns):
            title = clean_snippet((entry.find("atom:title", ns).text or "").replace("\n", " "), max_chars=140)
            summary = clean_snippet((entry.find("atom:summary", ns).text or "").replace("\n", " "), max_chars=280)
            link = (entry.find("atom:id", ns).text or "").strip()
            if title:
                items.append({
                    "channel": "arxiv",
                    "title": title,
                    "snippet": summary,
                    "summary": f"[arXiv] {title}: {summary}",
                    "url": link,
                    "ts": int(time.time()),
                })
        if items:
            return items
    except Exception:
        pass

    # 2. Fallback to OpenAlex / Crossref
    return harvest_scholar_academic(query, limit=limit, channel_label="arxiv")


def harvest_scholar_academic(query: str, limit: int = 3, channel_label: str = "scholar") -> list[dict]:
    """Harvest academic papers from OpenAlex / Crossref and agent-reach academic web search."""
    items = []
    # 1. Try agent-reach if accessible
    try:
        raw = run_agent_reach(["web", "search", f"scholar {query}", "--limit", str(limit)], timeout=15)
        if raw.get("ok") and raw.get("items"):
            for it in raw.get("items") or []:
                title = clean_snippet(it.get("title", ""), max_chars=140)
                snippet = clean_snippet(it.get("text", ""), max_chars=280)
                if title or snippet:
                    items.append({
                        "channel": channel_label,
                        "title": title,
                        "snippet": snippet,
                        "summary": f"[{channel_label.upper()}] {title}: {snippet}" if title and snippet else (title or snippet),
                        "url": it.get("url", ""),
                        "ts": int(time.time()),
                    })
            if items:
                return items
    except Exception:
        pass

    # 2. Try OpenAlex open science API
    try:
        import urllib.request
        import urllib.parse
        import ssl
        import certifi

        ctx = ssl.create_default_context(cafile=certifi.where())
        q = urllib.parse.quote(query)
        url = f"https://api.openalex.org/works?search={q}&per_page={limit}&mailto=scout@zerozerocomputer.it"
        req = urllib.request.Request(url, headers={"User-Agent": "HyperSpace-BioScout/1.0 (mailto:scout@zerozerocomputer.it)"})
        with urllib.request.urlopen(req, context=ctx, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        for r in data.get("results", []):
            title = clean_snippet(r.get("title") or "", max_chars=140)
            url = r.get("doi") or r.get("id") or ""
            inv = r.get("abstract_inverted_index")
            abstract = ""
            if inv:
                words = []
                for word, positions in inv.items():
                    for p in positions:
                        words.append((p, word))
                words.sort()
                abstract = clean_snippet(" ".join(w[1] for w in words), max_chars=280)
            if title:
                items.append({
                    "channel": channel_label,
                    "title": title,
                    "snippet": abstract or title,
                    "summary": f"[{channel_label.upper()}] {title}: {abstract}" if abstract else title,
                    "url": url,
                    "ts": int(time.time()),
                })
        if items:
            return items
    except Exception:
        pass

    # 3. Try Crossref DOI open API
    try:
        import urllib.request
        import urllib.parse
        import ssl
        import certifi

        ctx = ssl.create_default_context(cafile=certifi.where())
        q = urllib.parse.quote(query)
        url = f"https://api.crossref.org/works?query={q}&rows={limit}&mailto=scout@zerozerocomputer.it"
        req = urllib.request.Request(url, headers={"User-Agent": "HyperSpace-BioScout/1.0 (mailto:scout@zerozerocomputer.it)"})
        with urllib.request.urlopen(req, context=ctx, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        for it in data.get("message", {}).get("items", []):
            titles = it.get("title") or []
            title = clean_snippet(titles[0] if titles else "", max_chars=140)
            doi = it.get("DOI") or ""
            container = (it.get("container-title") or [""])[0]
            url = f"https://doi.org/{doi}" if doi else ""
            if title:
                items.append({
                    "channel": channel_label,
                    "title": title,
                    "snippet": f"Pubblicato su {container}" if container else title,
                    "summary": f"[{channel_label.upper()}] {title} ({container})" if container else title,
                    "url": url,
                    "ts": int(time.time()),
                })
        if items:
            return items
    except Exception:
        pass

    return items


def harvest_searxng(query: str, limit: int = 3, channel_label: str = "web", site_filter: str = "") -> list[dict]:
    """Fallback self-hosted via SearXNG locale (:8092) quando agent-reach non e' installato (es. Windows)."""
    items = []
    try:
        import urllib.parse
        import urllib.request

        full_q = f"site:{site_filter} {query}" if site_filter else query
        q = urllib.parse.quote(full_q)
        url = f"{SEARXNG_LOCAL_URL}/search?q={q}&format=json"
        req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "HyperSpace-TrendScout/1.0"})
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        for r in (data.get("results") or [])[: max(limit * 2, 6)]:
            title = clean_snippet(r.get("title") or "", max_chars=130)
            snippet = clean_snippet(r.get("content") or "", max_chars=220)
            link = str(r.get("url") or "").strip()
            if not (title or snippet) or not link.startswith(("http://", "https://")):
                continue
            summary = f"{title}: {snippet}" if title and snippet else (title or snippet)
            items.append({
                "channel": channel_label,
                "title": title,
                "snippet": snippet,
                "summary": summary,
                "url": link,
                "ts": int(time.time()),
            })
            if len(items) >= limit:
                break
    except Exception:
        pass
    return items


def harvest_github_public(query: str, limit: int = 3) -> list[dict]:
    """Ricerca repository pubblici GitHub senza token (fallback SearXNG se rate-limited)."""
    items = []
    try:
        import ssl
        import urllib.parse
        import urllib.request
        import certifi

        ctx = ssl.create_default_context(cafile=certifi.where())
        q = urllib.parse.quote(query)
        url = f"https://api.github.com/search/repositories?q={q}&sort=updated&per_page={limit}"
        req = urllib.request.Request(
            url,
            headers={
                "Accept": "application/vnd.github+json",
                "User-Agent": "HyperSpace-TrendScout/1.0",
            },
        )
        with urllib.request.urlopen(req, context=ctx, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        for repo in (data.get("items") or [])[:limit]:
            full_name = clean_snippet(repo.get("full_name") or repo.get("name") or "", max_chars=120)
            desc = clean_snippet(repo.get("description") or "", max_chars=200)
            html_url = str(repo.get("html_url") or "").strip()
            if full_name and html_url:
                summary = f"[GitHub] {full_name}: {desc}" if desc else f"[GitHub] {full_name}"
                items.append({
                    "channel": "github",
                    "title": full_name,
                    "snippet": desc or full_name,
                    "summary": summary,
                    "url": html_url,
                    "ts": int(time.time()),
                })
        if items:
            return items
    except Exception:
        pass
    return harvest_searxng(query, limit=limit, channel_label="github", site_filter="github.com")


def harvest_trend(channel: str, query: str, limit: int = 3) -> list[dict]:
    """Harvest snippets from a single channel query."""
    ch = str(channel or "web").strip().lower()
    if ch == "arxiv":
        return harvest_arxiv(query, limit=limit)
    elif ch in ("scholar", "google_scholar", "science"):
        return harvest_scholar_academic(query, limit=limit, channel_label="scholar")

    args = [ch, "search", query, "--limit", str(limit)]
    raw = run_agent_reach(args, timeout=25)
    items = []
    if raw.get("ok") and raw.get("items"):
        for it in raw.get("items") or []:
            title = clean_snippet(it.get("title", ""), max_chars=120)
            snippet = clean_snippet(it.get("text", ""), max_chars=200)
            if title or snippet:
                summary = f"{title}: {snippet}" if title and snippet else (title or snippet)
                items.append({
                    "channel": ch,
                    "title": title,
                    "snippet": snippet,
                    "summary": summary,
                    "url": it.get("url", ""),
                    "ts": int(time.time()),
                })
        if items:
            return items

    # Fallback multipiattaforma (Windows / ambienti senza agent-reach): SearXNG locale + API pubbliche
    if ch == "github":
        return harvest_github_public(query, limit=limit)
    if ch == "reddit":
        return harvest_searxng(query, limit=limit, channel_label="reddit", site_filter="reddit.com")
    if ch == "youtube":
        return harvest_searxng(query, limit=limit, channel_label="youtube", site_filter="youtube.com")
    if ch == "v2ex":
        return harvest_searxng(query, limit=limit, channel_label="v2ex", site_filter="v2ex.com")
    found = harvest_searxng(query, limit=limit, channel_label=ch)
    if found:
        return found
    return harvest_scholar_academic(query, limit=limit, channel_label=ch)


def harvest_all_themes(themes: list[dict] | None = None, limit_per_theme: int = 2) -> dict:
    """Scout all default themes across channels."""
    themes = themes or DEFAULT_THEMES
    results: list[dict] = []
    errors: list[str] = []

    for th in themes:
        ch = th.get("channel", "web")
        q = th.get("query", "")
        topic = th.get("topic", q)
        harvested = harvest_trend(ch, q, limit=limit_per_theme)
        if harvested:
            for item in harvested:
                item["topic"] = topic
                item["purpose"] = th.get("purpose", "dream")
                if th.get("pillar"):
                    item["pillar"] = th["pillar"]
            results.extend(harvested)
        else:
            errors.append(f"Failed or empty on {ch}:{q}")

    inspirations = []
    for r in results:
        if r.get("purpose", "dream") != "dream":
            continue
        text = r.get("summary") or r.get("snippet") or r.get("title")
        if text and len(text) > 15:
            inspirations.append(text)

    return {
        "ok": len(results) > 0,
        "scouted_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "total_items": len(results),
        "inspirations": inspirations[:10],
        "items": results,
        "errors": errors,
    }


def save_inspirations(data: dict, out_path: Path = DEFAULT_OUT_PATH) -> bool:
    """Persist harvested inspirations for the nocturnal dream loop."""
    try:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        return True
    except Exception as exc:
        print(f"[!] Errore salvataggio {out_path}: {exc}", file=sys.stderr)
        return False


def doctor() -> dict:
    """Run agent-reach doctor diagnostics."""
    return run_agent_reach(["doctor"])


def main():
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
            sys.stderr.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    parser = argparse.ArgumentParser(description="HyperSpace Trend Scout via Agent-Reach")
    parser.add_argument("--doctor", action="store_true", help="Esegui agent-reach doctor")
    parser.add_argument("--query", "-q", type=str, help="Query personalizzata da cercare")
    parser.add_argument("--channel", "-c", type=str, default="web", choices=["web", "youtube", "reddit", "github", "v2ex", "arxiv", "scholar", "science"], help="Canale da interrogare")
    parser.add_argument("--limit", "-l", type=int, default=3, help="Numero massimo di risultati")
    parser.add_argument("--save", action="store_true", help="Salva l'output in data/control-plane/trend_inspirations.json")
    parser.add_argument("--json", action="store_true", help="Stampa l'output grezzo in JSON")
    args = parser.parse_args()

    bin_path = find_agent_reach()
    if args.doctor:
        if not bin_path:
            print(f"❌ agent-reach non trovato in {AGENT_REACH_BIN} o PATH.", file=sys.stderr)
            sys.exit(1)
        doc = doctor()
        print(json.dumps(doc, indent=2, ensure_ascii=False))
        sys.exit(0 if doc.get("ok") else 1)
    if not bin_path:
        print(f"[i] agent-reach non installato: uso fallback nativo (SearXNG {SEARXNG_LOCAL_URL} + arXiv/OpenAlex/GitHub).", file=sys.stderr)

    if args.query:
        print(f"[*] Scouting su '{args.channel}': {args.query}...")
        items = harvest_trend(args.channel, args.query, limit=args.limit)
        payload = {
            "ok": True,
            "scouted_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "total_items": len(items),
            "inspirations": [it["summary"] for it in items if it.get("summary")],
            "items": items,
        }
    else:
        print("[*] Esecuzione Trend Scouting multi-canale (temi predefiniti)...")
        payload = harvest_all_themes(limit_per_theme=args.limit)

    if args.save:
        ok = save_inspirations(payload)
        if ok and payload.get("ok"):
            print(f"✅ Ispirazioni salvate con successo in {DEFAULT_OUT_PATH} ({payload.get('total_items', 0)} riferimenti totali, {len(payload.get('inspirations', []))} dream)")
        elif not ok:
            print(f"❌ Fallito salvataggio in {DEFAULT_OUT_PATH}", file=sys.stderr)
            sys.exit(1)
        else:
            print(f"❌ Nessun riferimento raccolto (controlla connessione o SearXNG locale)", file=sys.stderr)
            sys.exit(1)

    if args.json or not args.save:
        print(json.dumps(payload, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
