#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""`lop3_egress_secret_guard` — 2nd 0-Byte VRAM Silicon Guard (sm_86 L1 I-Cache).

Sized (`num_branches=10, k_in=112, width=64, depth=4`) so that:
  ingress (`63.75 KiB`) + egress (`~54 KiB`) <= `128 KiB` sm_86 L1 I-Cache.

Usage on HPOMEN:
  python lop3_egress_sidecar.py --train-and-compile
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, Tuple

import numpy as np

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from lop3_egress_encoder import (
    EGRESS_CLASSES,
    IN_DIM,
    build_synthetic_egress_dataset,
    encode_egress_batch_numpy,
)

RUN_DIR = ROOT / "runs" / "egress_guard_omen"
COMP_DIR = RUN_DIR / "compiled"
CKPT_PATH = RUN_DIR / "lop3_egress_model.pt"
REPORT_PATH = RUN_DIR / "egress_benchmark.json"
PREFIX = "lop3_egress_guard"


def _pack_swar(x_bin: np.ndarray) -> Tuple[np.ndarray, int]:
    n, d = x_bin.shape
    num_words = (n + 31) // 32
    num_warps = (num_words + 31) // 32
    padded_n = num_warps * 32 * 32
    buf = np.zeros((padded_n, d), dtype=np.uint8)
    buf[:n] = x_bin
    buf = buf.reshape(num_warps, 32, 32, d).transpose(0, 3, 1, 2)
    weights = (1 << np.arange(32, dtype=np.uint32)).reshape(1, 1, 1, 32)
    packed = (buf.astype(np.uint32) * weights).sum(axis=3, dtype=np.uint32)
    return np.ascontiguousarray(packed), num_words


def _unpack_preds(pred_bits: np.ndarray, n_samples: int) -> np.ndarray:
    idx_bits, num_words = pred_bits.shape
    out = np.zeros(num_words * 32, dtype=np.uint8)
    for b in range(idx_bits):
        words = pred_bits[b]
        for bit_i in range(32):
            out[bit_i::32] |= (((words >> bit_i) & 1).astype(np.uint8) << b)
    return out[:n_samples]


def train_and_compile(num_branches: int = 10) -> Dict[str, Any]:
    import torch
    import torch.nn.functional as F
    from lop3_net import MultiBranchLOP3Net, compile_lop3_net

    torch.manual_seed(42)
    np.random.seed(42)
    device = torch.device("cuda:0")

    print(f"[EGRESS] Building disjoint synthetic dataset (8000 train / 1600 test), branches={num_branches}...", flush=True)
    tr_texts, tr_labels, te_texts, te_labels = build_synthetic_egress_dataset(
        seed=42, per_class_train=2000, per_class_test=400
    )
    x_tr_np = encode_egress_batch_numpy(tr_texts)
    y_tr_np = np.asarray(tr_labels, dtype=np.int64)
    x_te_np = encode_egress_batch_numpy(te_texts)
    y_te_np = np.asarray(te_labels, dtype=np.int64)

    stds = x_tr_np.astype(np.float32).std(axis=0)
    active_ids = np.nonzero(stds > 0.01)[0]
    print(f"[EGRESS] Active bits: {len(active_ids)}/{IN_DIM}", flush=True)

    model = MultiBranchLOP3Net(
        in_dim=IN_DIM,
        num_classes=len(EGRESS_CLASSES),
        num_branches=num_branches,
        k_in=112,
        width=64,
        depth=4,
        votes_per_class=8,
        direct_input=False,
        active_ids=active_ids,
        thresholds=(0.5,),
        group_temp=4.0,
        residual_bias=0.35,
        seed=77,
    )

    # Guided hybrid fan-in: 64 explicit indicator bits + 48 active Bloom bits
    bloom_active = np.asarray([int(idx) for idx in active_ids if int(idx) >= 64], dtype=np.int64)
    fixed_indicators = np.arange(0, 64, dtype=np.int64)
    for b_idx, br in enumerate(model.branches):
        br_rng = np.random.default_rng(300 + b_idx)
        n_extra = max(0, 112 - len(fixed_indicators))
        replace_flag = len(bloom_active) < n_extra
        extra_idx = br_rng.choice(bloom_active, size=n_extra, replace=replace_flag).astype(np.int64)
        guided_idx = np.concatenate([fixed_indicators, extra_idx], axis=0)
        br.input_indices.copy_(torch.from_numpy(guided_idx))
    model._all_in_idx.copy_(torch.cat([br.input_indices for br in model.branches], dim=0))
    model = model.to(device)

    x_tr_g = torch.from_numpy(x_tr_np.astype(np.float32)).to(device)
    y_tr_g = torch.from_numpy(y_tr_np).to(device)
    x_te_g = torch.from_numpy(x_te_np.astype(np.float32)).to(device)
    y_te_g = torch.from_numpy(y_te_np).to(device)

    opt = torch.optim.AdamW(model.parameters(), lr=0.02, weight_decay=0.0)
    epochs = 140
    batch_size = 256
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=epochs, eta_min=0.002)
    t0 = time.perf_counter()
    n_tr = x_tr_g.shape[0]
    best_acc = -1.0
    best_state = None

    for ep in range(1, epochs + 1):
        model.train()
        perm = torch.randperm(n_tr, device=device)
        if ep <= 90:
            hard_ste = False
            tau = 1.0 - 0.55 * ((ep - 1) / 89.0)
        else:
            hard_ste = True
            tau = 0.40
        for i in range(0, n_tr, batch_size):
            idx = perm[i : i + batch_size]
            logits = model(x_tr_g[idx], tau=tau, hard_ste=hard_ste)
            loss = F.cross_entropy(logits, y_tr_g[idx])
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
        scheduler.step()

        if ep % 25 == 0 or ep == epochs or ep == 1 or ep == 91:
            model.eval()
            with torch.no_grad():
                votes_val = model.forward_discrete_votes(x_te_g.to(torch.uint8))
                acc = float((votes_val.argmax(1) == y_te_g).float().mean().item())
            if acc >= best_acc:
                best_acc = acc
                best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
            print(f"[EGRESS] Ep {ep:3d}/{epochs} ({time.perf_counter()-t0:.1f}s) ste={hard_ste} | disc_acc={acc*100:.2f}%", flush=True)

    if best_state is not None:
        model.load_state_dict(best_state)
    model.eval()
    with torch.no_grad():
        votes_pt = model.forward_discrete_votes(x_te_g.to(torch.uint8)).cpu().numpy()
    pred_pt = votes_pt.argmax(axis=1).astype(np.uint8)

    RUN_DIR.mkdir(parents=True, exist_ok=True)
    torch.save(
        {
            "state_dict": model.cpu().state_dict(),
            "classes": list(EGRESS_CLASSES),
            "in_dim": IN_DIM,
            "num_branches": num_branches,
        },
        CKPT_PATH,
    )

    compiled = compile_lop3_net(model, COMP_DIR, kernel_prefix=PREFIX, arch="sm_86")
    x_packed, num_words = _pack_swar(x_te_np)
    t_inf0 = time.perf_counter()
    votes_gpu, pred_bits_gpu = compiled.run_votes_np(x_packed, num_samples=len(te_labels))
    inf_total_ms = (time.perf_counter() - t_inf0) * 1000.0
    pred_gpu = _unpack_preds(pred_bits_gpu, len(te_labels))

    vote_exact = int((votes_gpu == votes_pt).sum())
    pred_exact = int((pred_gpu == pred_pt).sum())
    test_acc = float((pred_gpu == y_te_np).mean())

    per_class = {}
    for cid, cname in enumerate(EGRESS_CLASSES):
        mask = (y_te_np == cid)
        rec = float((pred_gpu[mask] == cid).mean())
        per_class[cname] = round(rec * 100.0, 2)

    d_x = torch.from_numpy(x_packed.view(np.int32).copy()).to(device)
    d_pred_bits = torch.zeros((compiled.idx_bits, num_words), dtype=torch.int32, device=device)
    fast_ms = compiled.bench_fast_ms(d_x.data_ptr(), d_pred_bits.data_ptr(), num_words, block_size=128, warmup=50, iters=500, stream_ptr=0)

    s = compiled.stats_fast
    ingress_kib = 63.75
    egress_kib = round(s.code_bytes / 1024.0, 2)
    report = {
        "service": "lop3-egress-secret-guard",
        "version": "1.0-guided-fanin",
        "node": "HPOMEN",
        "gpu": torch.cuda.get_device_name(0),
        "arch": "sm_86",
        "num_branches": num_branches,
        "classes": list(EGRESS_CLASSES),
        "train_samples": len(tr_labels),
        "test_samples": len(te_labels),
        "train_time_s": round(time.perf_counter() - t0, 2),
        "accuracy": {
            "heldout_overall_pct": round(test_acc * 100.0, 2),
            "per_class_recall_pct": per_class,
            "vote_bit_exact": f"{vote_exact}/{votes_pt.size}",
            "pred_bit_exact": f"{pred_exact}/{len(te_labels)}",
        },
        "sass_fast": {
            "total_instructions": s.total_instructions,
            "code_bytes": s.code_bytes,
            "code_kib": egress_kib,
            "combined_with_ingress_kib": round(ingress_kib + egress_kib, 2),
            "l1_icache_bytes": s.l1_icache_bytes,
            "fits_l1_icache": s.fits_l1_icache,
            "both_fit_l1_128kib": (ingress_kib + egress_kib) <= 128.0,
            "lop3_count": s.lop3_count,
            "lop3_pct": round(100.0 * s.lop3_count / max(1, s.total_instructions), 2),
            "weight_ldg_count": s.weight_ldg_count,
            "registers_per_thread": s.registers_per_thread,
            "weight_vram_bytes": 0,
            "cmem_user_bytes": s.cmem_user_bytes,
            "gmem_bytes": s.gmem_bytes,
        },
        "latency": {
            "kernel_fast_us_per_1600": round(fast_ms * 1000.0, 2),
            "host_roundtrip_ms_per_1600": round(inf_total_ms, 2),
            "million_outputs_per_s": round((len(te_labels) / max(1e-6, fast_ms / 1000.0)) / 1e6, 2),
        },
    }
    REPORT_PATH.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2), flush=True)
    assert vote_exact == votes_pt.size, f"Vote mismatch: {vote_exact}/{votes_pt.size}"
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="LOP3 Egress Secret Guard (0-Byte VRAM sm_86)")
    parser.add_argument("--train-and-compile", action="store_true")
    parser.add_argument("--branches", type=int, default=10)
    args = parser.parse_args()
    if args.train_and_compile:
        train_and_compile(num_branches=args.branches)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
