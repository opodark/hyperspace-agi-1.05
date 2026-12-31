#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""CLI runner for HyperSpace Scout Radar (Horizon-inspired triage + browser-scout bridge).

Read-only by default (writes only to `data/scout/radar_briefing_latest.{json,md}`).
Pass `--write-inspirations` to explicitly update `data/control-plane/trend_inspirations.json`
for the isolated Docker `browser-scout`.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import List

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from shared.scout_radar import (
    DEFAULT_RSS_FEEDS,
    RadarItem,
    curate_radar,
    enrich_with_local_llm,
    export_browser_scout_payload,
    fetch_github_trending,
    fetch_hacker_news,
    fetch_rss_feed,
    load_scout_history,
    publish_cockpit_scout,
)

DEFAULT_ASUS_ENDPOINT = "http://100.64.31.18:8889/v1/chat/completions"
DEFAULT_ASUS_MODEL = "qwen4-35b-a3b-ud-q4_k_xl"


def main() -> int:
    parser = argparse.ArgumentParser(description="HyperSpace Scout Radar (RSS + HN + GitHub Trending + Local LLM)")
    parser.add_argument("--max-items", type=int, default=8)
    parser.add_argument("--per-host", type=int, default=2)
    parser.add_argument("--no-llm", action="store_true", help="Skip local LLM Italian enrichment")
    parser.add_argument("--llm-url", default=DEFAULT_ASUS_ENDPOINT)
    parser.add_argument("--llm-model", default=DEFAULT_ASUS_MODEL)
    parser.add_argument("--write-inspirations", action="store_true", help="Also write data/control-plane/trend_inspirations.json")
    parser.add_argument("--publish-scout", action="store_true", help="Publish dockerless results to data/scout/latest.json + deep_dives.jsonl for Cockpit")
    args = parser.parse_args()

    raw: List[RadarItem] = []
    source_stats = {}

    for ch, feed_url in DEFAULT_RSS_FEEDS:
        try:
            got = fetch_rss_feed(ch, feed_url, limit=18)
            raw.extend(got)
            source_stats[ch] = len(got)
        except Exception as exc:
            source_stats[ch] = f"err:{str(exc)[:60]}"

    try:
        hn = fetch_hacker_news(limit=22)
        raw.extend(hn)
        source_stats["hacker-news"] = len(hn)
    except Exception as exc:
        source_stats["hacker-news"] = f"err:{str(exc)[:60]}"

    try:
        gh = fetch_github_trending(days=14, limit=15)
        raw.extend(gh)
        source_stats["github-trending"] = len(gh)
    except Exception as exc:
        source_stats["github-trending"] = f"err:{str(exc)[:60]}"

    history = load_scout_history(ROOT / "data" / "scout" / "deep_dives.jsonl", max_age_days=30)
    curated = curate_radar(
        raw,
        history_rows=history,
        max_total=args.max_items,
        per_host=args.per_host,
    )

    llm_meta = {"skipped": True}
    if not args.no_llm and curated:
        try:
            llm_meta = enrich_with_local_llm(curated, endpoint=args.llm_url, model=args.llm_model)
            curated.sort(key=lambda x: x.score, reverse=True)
        except Exception as exc:
            llm_meta = {"ok": False, "error": str(exc)[:140]}

    payload = export_browser_scout_payload(curated)
    payload["source_stats"] = source_stats
    payload["raw_fetched"] = len(raw)
    payload["history_indexed"] = len(history)
    payload["llm_enrichment"] = llm_meta

    out_dir = ROOT / "data" / "scout"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_json = out_dir / "radar_briefing_latest.json"
    out_md = out_dir / "radar_briefing_latest.md"
    out_json.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    md = [
        f"# HyperSpace Scout Radar Briefing ({payload['scouted_at']})",
        "",
        f"- **Fonti raccolte**: `{len(raw)}` item grezzi (`{source_stats}`)",
        f"- **Storico indicizzato (`deep_dives.jsonl`)**: `{len(history)}`",
        f"- **Selezionati (post dedup + quote)**: **`{len(curated)}`** · LLM: `{llm_meta}`",
        "",
        "| # | Profilo | Score | Titolo | Fonte | Nota R&D |",
        "|---:|---|---:|---|---|---|",
    ]
    for i, it in enumerate(curated, 1):
        md.append(
            f"| {i} | `{it.profile}` | **{it.score:.1f}** | [{it.title[:72]}]({it.url}) | `{'+'.join(it.merged_sources)}` | {it.why_it_matters or it.summary[:90]} |"
        )
    out_md.write_text("\n".join(md) + "\n", encoding="utf-8")

    if args.write_inspirations:
        insp_path = ROOT / "data" / "control-plane" / "trend_inspirations.json"
        insp_path.parent.mkdir(parents=True, exist_ok=True)
        insp_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"[RADAR] Updated {insp_path}")

    if args.publish_scout:
        model_label = args.llm_model if (not args.no_llm and llm_meta.get("ok")) else "scout-radar-deterministic"
        publish_cockpit_scout(curated, out_dir, model_label=model_label)
        print(f"[RADAR] Published dockerless Cockpit feed -> {out_dir / 'latest.json'} + deep_dives.jsonl")

    print(f"[RADAR] Raw={len(raw)} -> Curated={len(curated)} | LLM={llm_meta}")
    print(f"[RADAR] Saved {out_json} and {out_md}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
