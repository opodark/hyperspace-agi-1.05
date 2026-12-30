# SPDX-License-Identifier: Apache-2.0
"""Unit test per shared/log_structured_context.py (ESPA LSC §3.3)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from shared.log_structured_context import (
    DEFAULT_HYSTERETIC_RHO,
    LogStructuredContext,
    estimate_tokens,
    extractive_fold,
)


def test_byte_exact_prefix_stability_before_overflow():
    lsc = LogStructuredContext(max_budget_tokens=2048, rho=DEFAULT_HYSTERETIC_RHO)
    lsc.append("system", "You are a precise HyperSpace agent.")
    lsc.append("user", "Inspect docs/espa-lumi-lsc-rd-note.md")
    d2 = lsc.prefix_digest(upto_count=2)

    lsc.append("assistant", "Reading document now.")
    lsc.append("tool", "rho=0.6 hysteretic trimming", untrusted_source="docs/espa-lumi-lsc-rd-note.md")
    assert lsc.prefix_digest(upto_count=2) == d2
    assert lsc.trim_events == 0
    assert lsc.prefix_preserved_appends == 4


def test_hysteretic_trimming_rho_06_preserves_pinned_and_minimizes_trims():
    # Budget 600 tok, rho=0.6 -> target trim 360 tok.
    lsc = LogStructuredContext(max_budget_tokens=600, rho=0.6)
    lsc.append("system", "SYSTEM_PINNED_HEADER " + ("rule " * 12), pinned=True)
    lsc.append("user", "PINNED_OBJECTIVE: keep track of KVC2", pinned=True)

    # 12 turni da ~120 tok l'uno (~1440 tok totali) -> ~2-3 trim invece di 8+.
    for i in range(12):
        lsc.append("user", f"Turn {i}: " + ("context_payload_" * 26))

    st = lsc.stats()
    assert st["trim_events"] <= 3
    assert st["trim_events"] >= 1
    assert st["prefix_stability_ratio"] >= 0.75
    assert lsc.total_tokens <= 600
    roles_contents = [m["content"] for m in lsc.to_messages()]
    assert any("SYSTEM_PINNED_HEADER" in c for c in roles_contents)
    assert any("PINNED_OBJECTIVE: keep track of KVC2" in c for c in roles_contents)


def test_extractive_fold_preserves_order_and_provenance():
    filler = "Unrelated paragraph about routine cache eviction policies without identifiers."
    fact_a = "ALPHA_MARKER: LUMI achieved 2.07 tok/s on RTX 5090 laptop with 192 GB RAM."
    fact_b = "OMEGA_MARKER: KVC2 compresses KV cache blocks on NVMe SSD."
    big_doc = "\n\n".join(
        [filler] * 25 + [fact_a] + [filler] * 40 + [fact_b] + [filler] * 25
    )
    assert len(big_doc) > 6000

    folded = extractive_fold(
        big_doc,
        query="LUMI tok/s KVC2 NVMe",
        target_chars=900,
        source_label="benchmark_dump.md",
    )
    assert folded.startswith("[FOLDED UNTRUSTED SOURCE: benchmark_dump.md |")
    assert folded.endswith("[/FOLDED UNTRUSTED SOURCE]")
    assert "ALPHA_MARKER" in folded
    assert "OMEGA_MARKER" in folded
    # Ordine originale preservato
    assert folded.index("ALPHA_MARKER") < folded.index("OMEGA_MARKER")
    # Corpo interno <= target_chars
    inner = folded.split("\n", 1)[1].rsplit("\n[/FOLDED UNTRUSTED SOURCE]", 1)[0]
    assert len(inner) <= 900


def test_append_autofold_and_roundtrip_and_validation():
    lsc = LogStructuredContext(max_budget_tokens=1024, rho=0.6, fold_threshold_chars=500, fold_target_chars=300)
    big_tool = "\n\n".join([f"Paragraph {i} metric={i * 10} detail payload text." for i in range(40)])
    entry = lsc.append("tool", big_tool, untrusted_source="search://result", focus_query="metric 390")
    assert entry.folded is True
    assert lsc.folded_entries == 1
    assert "[FOLDED UNTRUSTED SOURCE: search://result" in entry.raw_content
    assert estimate_tokens(entry.raw_content) == entry.tokens

    restored = LogStructuredContext.from_dict(lsc.to_dict())
    assert restored.to_messages() == lsc.to_messages()
    assert restored.stats() == lsc.stats()

    with pytest.raises(ValueError):
        LogStructuredContext(max_budget_tokens=64)
    with pytest.raises(ValueError):
        LogStructuredContext(max_budget_tokens=512, rho=1.0)
    with pytest.raises(ValueError):
        LogStructuredContext(max_budget_tokens=512, rho=0.1)
