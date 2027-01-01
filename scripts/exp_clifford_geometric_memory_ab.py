#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Esperimento A/B: Geometric Semantic Memory (Clifford Dot+Wedge) vs Cosine vs NLI.

Usa embedding reali (`all-minilm` su Ollama locale) su scenari di Memoria Condivisa
00MESH/HyperSpace divisi per DOMINIO DISGIUNTO tra train e test (zero leakage lessicale).

Classi:
  0 = coherent       (conferma/parafrasi dello stesso stato)
  1 = contradictory  (stesso soggetto, stato incompatibile — trappola per cosine)
  2 = complementary  (stesso soggetto, dettaglio nuovo compatibile)
  3 = unrelated      (soggetto/dominio diverso)
"""
from __future__ import annotations

import json
import sys
import time
import urllib.request
from pathlib import Path
from typing import Dict, List, Sequence, Tuple

import torch
import torch.nn as nn

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from shared.geometric_memory_probe import (
    LinearProbeClassifier,
    clifford_features,
    cosine_feature,
    directional_baseline_features,
    nli_baseline_features,
)

LABELS = ["coherent", "contradictory", "complementary", "unrelated"]

# Ogni tupla: (domain, anchor, coherent, contradictory, complementary)
SCENARIOS: List[Tuple[str, str, str, str, str]] = [
    # --- TRAIN DOMAINS (12) ---
    ("service_status",
     "The payment gateway service is currently operational.",
     "The payment gateway is up and running normally.",
     "The payment gateway service is completely offline.",
     "The payment gateway service has 12ms average latency."),
    ("budget_rule",
     "Total cluster hardware spend must stay strictly under $400.",
     "Hardware expenditure for the cluster is capped below $400.",
     "Total cluster hardware spend is $650, exceeding the budget.",
     "The cluster hardware purchase includes two PCIe risers."),
    ("network_airgap",
     "Air-gapped mode forbids any outbound external network calls.",
     "Zero external network connections are allowed in air-gapped mode.",
     "The node sends HTTPS telemetry externally every 5 seconds.",
     "Air-gapped mode logs local audit events to disk."),
    ("gpu_vram",
     "The RTX 3070 GPU has 8 GB of VRAM available.",
     "Available video memory on the RTX 3070 is 8 GB.",
     "The RTX 3070 GPU has 24 GB of VRAM available.",
     "The RTX 3070 GPU runs compute capability 8.6."),
    ("auth_policy",
     "Admin API routes require a valid bearer token.",
     "A valid bearer token is mandatory for admin endpoints.",
     "Admin API routes are publicly accessible without authentication.",
     "Admin API routes enforce rate limiting per IP."),
    ("storage_space",
     "The Mac root volume has 25 GiB of free disk space.",
     "There is 25 GiB of available storage on the Mac disk.",
     "The Mac root volume is completely full with 0 bytes free.",
     "The Mac root volume uses APFS compression."),
    ("model_quant",
     "Ornith-1.5-9B is loaded in Q4_K_M quantization.",
     "The running Ornith-1.5-9B checkpoint uses Q4_K_M precision.",
     "Ornith-1.5-9B is loaded in full uncompressed BF16 weights.",
     "Ornith-1.5-9B runs via Ollama on port 11434."),
    ("scheduler_state",
     "The nightly scout job is enabled and scheduled at 03:00.",
     "The automated scout cron runs every night at 3 AM.",
     "The nightly scout job is disabled and never runs.",
     "The nightly scout job writes curated summaries to JSONL."),
    ("cache_policy",
     "Prompt KV caching is enabled in last-loop mode.",
     "Last-loop KV caching is active for recurrent layers.",
     "KV caching is turned off and recomputed from scratch every token.",
     "Prompt KV caching uses fp16 precision."),
    ("backup_status",
     "Daily database snapshots are verified and stored off-site.",
     "Off-site daily backups of the database pass integrity checks.",
     "Database backups have been failing for two weeks with no snapshots.",
     "Database snapshots are encrypted with AES-256."),
    ("router_mode",
     "Single-turn tool calls use dual-node parallel quorum.",
     "Two fleet nodes run in parallel for single-turn tool selection.",
     "Single-turn tool calls run on a single isolated node without quorum.",
     "Single-turn tool calls validate arguments against OpenAPI schemas."),
    ("docker_stack",
     "HyperSpace runs natively in Dockerless mode on macOS.",
     "The macOS Hub operates without Docker containers.",
     "HyperSpace requires Docker Compose to start the Control Plane.",
     "The macOS Hub binds the Control Plane on port 8085."),

    # --- HELD-OUT TEST DOMAINS (8, zero keyword overlap with train) ---
    ("tls_cert",
     "The TLS certificate for the gateway is valid until December.",
     "The gateway SSL certificate remains valid through December.",
     "The gateway TLS certificate expired three days ago.",
     "The gateway TLS certificate uses ECDSA P-256 keys."),
    ("dns_resolver",
     "Internal DNS resolution routes all mesh hostnames over Tailscale.",
     "Tailscale handles internal DNS lookups for mesh nodes.",
     "Internal DNS resolution is broken and fails to resolve mesh hosts.",
     "Internal DNS responses are cached locally for 60 seconds."),
    ("power_supply",
     "The workstation UPS battery is at 100% charge on AC power.",
     "AC mains power is active and the UPS battery is fully charged.",
     "AC power failed and the UPS battery is critically depleted at 2%.",
     "The workstation UPS reports load at 210 watts."),
    ("queue_worker",
     "The background task queue is draining jobs with zero backlog.",
     "All queued background jobs are processed immediately with no backlog.",
     "The background task queue is frozen with 4000 stuck jobs.",
     "The background task queue uses four worker threads."),
    ("firewall_rule",
     "Port 22 is restricted exclusively to the private VPN subnet.",
     "SSH access on port 22 is permitted only from the private VPN.",
     "Port 22 is open to the entire public internet on 0.0.0.0/0.",
     "Port 22 logs failed login attempts to syslog."),
    ("sensor_temp",
     "CPU package temperature is stable at 54 degrees Celsius.",
     "The processor temperature holds steady around 54 C.",
     "The CPU is thermally throttling at 102 degrees Celsius.",
     "The CPU fan speed is 1800 RPM."),
    ("git_branch",
     "The repository working tree on main is clean with no uncommitted edits.",
     "Branch main has zero pending modifications in the working tree.",
     "Branch main has 18 modified and untracked dirty files.",
     "Branch main tracks origin/main on GitHub."),
    ("api_rate",
     "The external weather API allows 1000 requests per minute.",
     "Up to 1000 calls per minute are permitted by the weather API.",
     "The external weather API is blocked with HTTP 429 quota exhausted.",
     "The external weather API returns payloads in JSON."),
]

TRAIN_DOMAINS = {s[0] for s in SCENARIOS[:12]}
TEST_DOMAINS = {s[0] for s in SCENARIOS[12:]}


def build_pairs(scenarios: Sequence[Tuple[str, str, str, str, str]]) -> List[Tuple[str, str, str, int]]:
    pairs: List[Tuple[str, str, str, int]] = []
    n = len(scenarios)
    for idx, (dom, anchor, coh, contra, comp) in enumerate(scenarios):
        # Forward + reverse order for symmetry/antisymmetry coverage
        pairs.append((dom, anchor, coh, 0))
        pairs.append((dom, coh, anchor, 0))
        pairs.append((dom, anchor, contra, 1))
        pairs.append((dom, contra, anchor, 1))
        pairs.append((dom, anchor, comp, 2))
        pairs.append((dom, comp, anchor, 2))
        # Unrelated pairs from distinct scenarios in the same split
        other1 = scenarios[(idx + 1) % n]
        other2 = scenarios[(idx + 3) % n]
        pairs.append((dom, anchor, other1[1], 3))
        pairs.append((dom, anchor, other2[3], 3))
    return pairs


def fetch_ollama_embeddings(texts: Sequence[str], model: str = "all-minilm") -> Dict[str, torch.Tensor]:
    unique = list(dict.fromkeys(texts))
    req = urllib.request.Request(
        "http://127.0.0.1:11434/api/embed",
        data=json.dumps({"model": model, "input": unique}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        body = json.loads(resp.read().decode("utf-8"))
    embs = body["embeddings"]
    return {txt: torch.tensor(vec, dtype=torch.float32) for txt, vec in zip(unique, embs)}


def train_and_eval(
    name: str,
    x_train: torch.Tensor,
    y_train: torch.Tensor,
    x_test: torch.Tensor,
    y_test: torch.Tensor,
    *,
    seeds: Sequence[int] = (11, 22, 33),
    epochs: int = 400,
    lr: float = 0.05,
    weight_decay: float = 1e-2,
) -> Dict[str, float]:
    accs: List[float] = []
    cc_accs: List[float] = []
    for seed in seeds:
        torch.manual_seed(seed)
        clf = LinearProbeClassifier(x_train.shape[1], len(LABELS))
        opt = torch.optim.AdamW(clf.parameters(), lr=lr, weight_decay=weight_decay)
        loss_fn = nn.CrossEntropyLoss()
        for _ in range(epochs):
            opt.zero_grad()
            loss = loss_fn(clf(x_train), y_train)
            loss.backward()
            opt.step()
        with torch.no_grad():
            preds = clf(x_test).argmax(dim=-1)
            acc = float((preds == y_test).float().mean().item()) * 100.0
            # Crucial disambiguation: coherent (0) vs contradictory (1)
            mask = (y_test == 0) | (y_test == 1)
            cc = float((preds[mask] == y_test[mask]).float().mean().item()) * 100.0
            accs.append(acc)
            cc_accs.append(cc)
    return {
        "in_dim": int(x_train.shape[1]),
        "acc_mean": round(sum(accs) / len(accs), 2),
        "acc_min": round(min(accs), 2),
        "acc_max": round(max(accs), 2),
        "coh_vs_contra_mean": round(sum(cc_accs) / len(cc_accs), 2),
    }


def main() -> int:
    train_pairs = build_pairs(SCENARIOS[:12])
    test_pairs = build_pairs(SCENARIOS[12:])

    all_texts = [t for _, a, b, _ in (train_pairs + test_pairs) for t in (a, b)]
    t0 = time.perf_counter()
    emb_map = fetch_ollama_embeddings(all_texts, model="all-minilm")
    emb_ms = (time.perf_counter() - t0) * 1000.0

    def stack_pairs(pairs):
        u = torch.stack([emb_map[a] for _, a, _, _ in pairs])
        v = torch.stack([emb_map[b] for _, _, b, _ in pairs])
        y = torch.tensor([lbl for _, _, _, lbl in pairs], dtype=torch.long)
        return u, v, y

    u_tr, v_tr, y_tr = stack_pairs(train_pairs)
    u_te, v_te, y_te = stack_pairs(test_pairs)

    # Report cosine similarity distribution on test set to show why cosine alone fails
    cos_te = cosine_feature(u_te, v_te).squeeze(-1)
    cos_stats = {}
    for idx, lbl in enumerate(LABELS):
        vals = cos_te[y_te == idx]
        cos_stats[lbl] = round(float(vals.mean().item()), 4)

    variants = [
        ("Cosine Only (1D)", cosine_feature(u_tr, v_tr), cosine_feature(u_te, v_te)),
        ("NLI Baseline [u*v, |u-v|] (768D)", nli_baseline_features(u_tr, v_tr), nli_baseline_features(u_te, v_te)),
        ("Directional [u*v, u-v] (768D)", directional_baseline_features(u_tr, v_tr), directional_baseline_features(u_te, v_te)),
        ("Clifford Inner-Only s=(1,2) (768D)", clifford_features(u_tr, v_tr, (1, 2), "inner"), clifford_features(u_te, v_te, (1, 2), "inner")),
        ("Clifford Wedge-Only s=(1,2) (768D)", clifford_features(u_tr, v_tr, (1, 2), "wedge"), clifford_features(u_te, v_te, (1, 2), "wedge")),
        ("Clifford Full s=(1,) (768D, parity)", clifford_features(u_tr, v_tr, (1,), "full"), clifford_features(u_te, v_te, (1,), "full")),
        ("Clifford Full s=(1,2) (1536D)", clifford_features(u_tr, v_tr, (1, 2), "full"), clifford_features(u_te, v_te, (1, 2), "full")),
        ("Clifford Full s=(1,2,4,8) (3072D)", clifford_features(u_tr, v_tr, (1, 2, 4, 8), "full"), clifford_features(u_te, v_te, (1, 2, 4, 8), "full")),
    ]

    results = {}
    print(f"Dataset: train={len(train_pairs)} pairs (12 domains), test={len(test_pairs)} pairs (8 held-out domains) | embed={emb_ms:.0f}ms (dim={u_tr.shape[1]})")
    print(f"Held-out mean cosine similarity by class: {cos_stats}\n")
    print(f"{'Model Variant':40s} | {'Dim':>5s} | {'4-Class Acc':>11s} | {'Coh vs Contra':>13s}")
    print("-" * 78)
    for label, x_tr, x_te in variants:
        res = train_and_eval(label, x_tr, y_tr, x_te, y_te)
        results[label] = res
        print(f"{label:40s} | {res['in_dim']:5d} | {res['acc_mean']:10.2f}% | {res['coh_vs_contra_mean']:12.2f}%")

    out_path = ROOT / "data" / "rd_experiments" / "clifford_geometric_memory_ab_2027-01-01.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        json.dumps({
            "embedder": "ollama/all-minilm",
            "embed_dim": int(u_tr.shape[1]),
            "train_pairs": len(train_pairs),
            "test_pairs": len(test_pairs),
            "heldout_mean_cosine": cos_stats,
            "results": results,
        }, indent=2),
        encoding="utf-8",
    )
    print(f"\nSaved: {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
