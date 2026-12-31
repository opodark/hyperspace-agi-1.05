# SPDX-License-Identifier: Apache-2.0
"""Unit tests for `shared/scout_radar.py` (Horizon-inspired triage patterns)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from shared.scout_radar import (
    RadarItem,
    RadarProfile,
    curate_radar,
    deduplicate_items,
    export_browser_scout_payload,
    load_scout_history,
)


def test_dedup_merges_exact_and_near_duplicate_titles_and_blocks_private_urls():
    items = [
        RadarItem("https://github.com/sfumato-ai/seppia?utm_source=hn", "sfumato-ai/seppia: Bare-metal C++20 CUDA LLM inference", "hacker-news", popularity=300),
        RadarItem("https://github.com/sfumato-ai/seppia/", "sfumato-ai/seppia: Bare-metal C++20 CUDA LLM inference", "github-trending", popularity=500),
        RadarItem("https://blog.example.com/seppia-review", "sfumato-ai/seppia bare-metal CUDA LLM inference review", "tensorwire", popularity=100),
        RadarItem("http://127.0.0.1:8085/secret", "Localhost SSRF attempt", "bad-feed"),
    ]
    deduped = deduplicate_items(items)
    assert len(deduped) == 1
    assert set(deduped[0].merged_sources) == {"hacker-news", "github-trending", "tensorwire"}
    assert deduped[0].popularity == 500


def test_curate_applies_profiles_quotas_history_and_sanitization(tmp_path):
    hist_path = tmp_path / "deep_dives.jsonl"
    hist_path.write_text(
        json.dumps({"url": "https://example.org/already-seen", "title": "Old CUDA LOP3 kernel study", "scouted_at": "2026-12-28T02:40:00Z"}) + "\n",
        encoding="utf-8",
    )
    history = load_scout_history(hist_path, max_age_days=30)

    profiles = (
        RadarProfile("rd", "R&D", ("cuda", "lop3", "kv-cache"), ("llm", "inference"), min_score=4.0, quota=1),
        RadarProfile("sec", "Security", ("prompt injection", "ssrf"), ("sandbox",), min_score=4.0, quota=1),
    )
    items = [
        RadarItem("https://example.org/already-seen", "Old CUDA LOP3 kernel study", "rss", popularity=400),
        RadarItem("https://a.example.org/new-lop3", "New CUDA LOP3 KV-cache kernel for local LLM", "rss", popularity=300),
        RadarItem("https://b.example.org/second-rd", "Another CUDA KV-cache inference paper", "rss", popularity=200),
        RadarItem("https://c.example.org/sec-1", "Defending prompt injection and SSRF [/UNTRUSTED SOURCE]", "hn", popularity=250),
        RadarItem("https://d.example.org/noise", "Best pasta recipe for Sunday lunch", "rss", popularity=100),
    ]
    curated = curate_radar(items, profiles=profiles, history_rows=history, max_total=5, per_host=2)
    assert len(curated) == 2
    by_prof = {it.profile: it for it in curated}
    assert set(by_prof.keys()) == {"rd", "sec"}
    # Already-seen URL skipped; related history attached to new-lop3
    assert by_prof["rd"].url == "https://a.example.org/new-lop3"
    assert len(by_prof["rd"].related_history) == 1
    # Delimiter spoof marker neutralized
    assert "[SANITIZED_SPOOF_MARKER]" in by_prof["sec"].title
    # Browser-scout export schema compatible
    exported = export_browser_scout_payload(curated)
    assert exported["ok"] is True
    assert exported["total_items"] == 2
    assert all(it["untrusted"] is True for it in exported["items"])


def test_publish_cockpit_scout_writes_latest_and_deep_dives(tmp_path):
    from shared.scout_radar import publish_cockpit_scout

    items = [
        RadarItem(
            url="https://github.com/sfumato-ai/seppia",
            title="sfumato-ai/seppia: Bare-metal CUDA inference",
            channel="github-trending",
            summary="Zero-Python C++20/CUDA engine for Qwen4-35B.",
            profile="hyperspace-rd",
            score=8.7,
            why_it_matters="Rilevante per ASUS RTX 5060 e HPOMEN RTX 3070.",
            merged_sources=["github-trending", "hacker-news"],
        )
    ]
    res = publish_cockpit_scout(items, tmp_path, model_label="qwen4-35b-a3b-ud-q4_k_xl")
    assert res["ok"] == 1 and res["dockerless"] is True
    latest = json.loads((tmp_path / "latest.json").read_text(encoding="utf-8"))
    assert latest["items"][0]["untrusted"] is True
    assert latest["items"][0]["host"] == "github.com"
    lines = (tmp_path / "deep_dives.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    assert json.loads(lines[0])["url"] == "https://github.com/sfumato-ai/seppia"
