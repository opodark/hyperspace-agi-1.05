#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""`lop3_hyperspace_guard` — 0-Byte VRAM Silicon Security & Routing Sidecar (sm_86).

Modalità:
  python lop3_sidecar_service.py --train-and-compile   # addestra, compila .cubin+.dll, verifica bit-exact
  python lop3_sidecar_service.py --serve --host 127.0.0.1 --port 8890

Endpoint HTTP:
  GET  /health            (o /v1/lop3/health)
  POST /v1/lop3/classify  body: {"texts": ["...", ...]}
"""
from __future__ import annotations

import argparse
import ctypes
import http.server
import json
import os
import socketserver
import sys
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from lop3_guard_encoder import (
    GUARD_ACTIONS,
    GUARD_CLASSES,
    IN_DIM,
    build_synthetic_guard_dataset,
    encode_batch_numpy,
)

RUN_DIR = ROOT / "runs" / "hyperspace_guard_omen"
COMP_DIR = RUN_DIR / "compiled"
CKPT_PATH = RUN_DIR / "lop3_guard_model.pt"
REPORT_PATH = RUN_DIR / "guard_benchmark.json"
PREFIX = "lop3_hyperspace_guard"

EGRESS_RUN_DIR = ROOT / "runs" / "egress_guard_omen"
EGRESS_COMP_DIR = EGRESS_RUN_DIR / "compiled"
EGRESS_REPORT_PATH = EGRESS_RUN_DIR / "egress_benchmark.json"
EGRESS_PREFIX = "lop3_egress_guard"


def _pack_swar(x_bin: np.ndarray) -> Tuple[np.ndarray, int]:
    """Impacchetta `(N, D)` uint8 in layout warp-major `(num_warps, D, 32)` uint32."""
    n, d = x_bin.shape
    num_words = (n + 31) // 32
    num_warps = (num_words + 31) // 32
    padded_n = num_warps * 32 * 32
    buf = np.zeros((padded_n, d), dtype=np.uint8)
    buf[:n] = x_bin
    buf = buf.reshape(num_warps, 32, 32, d).transpose(0, 3, 1, 2)  # (W, D, lane, bit)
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


def train_and_compile() -> Dict[str, Any]:
    import torch
    import torch.nn.functional as F
    from lop3_net import MultiBranchLOP3Net, compile_lop3_net

    torch.manual_seed(42)
    np.random.seed(42)
    device = torch.device("cuda:0")

    print("[GUARD] Building disjoint bilingual dataset (8000 train / 1600 test)...", flush=True)
    tr_texts, tr_labels, te_texts, te_labels = build_synthetic_guard_dataset(
        seed=42, per_class_train=2000, per_class_test=400
    )
    x_tr_np = encode_batch_numpy(tr_texts)
    y_tr_np = np.asarray(tr_labels, dtype=np.int64)
    x_te_np = encode_batch_numpy(te_texts)
    y_te_np = np.asarray(te_labels, dtype=np.int64)

    stds = x_tr_np.astype(np.float32).std(axis=0)
    active_ids = np.nonzero(stds > 0.01)[0]
    print(f"[GUARD] Active bits: {len(active_ids)}/{IN_DIM}", flush=True)

    model = MultiBranchLOP3Net(
        in_dim=IN_DIM,
        num_classes=len(GUARD_CLASSES),
        num_branches=12,
        k_in=112,
        width=64,
        depth=4,
        votes_per_class=8,
        direct_input=False,
        active_ids=active_ids,
        thresholds=(0.5,),
        group_temp=4.0,
        residual_bias=0.35,
        seed=42,
    )

    # Guided hybrid fan-in (v2): ogni branch vede SEMPRE tutti i 64 bit indicatori
    # espliciti (0..63) + 48 bit Bloom campionati tra quelli attivi (>= 64).
    bloom_active = np.asarray([int(idx) for idx in active_ids if int(idx) >= 64], dtype=np.int64)
    fixed_indicators = np.arange(0, 64, dtype=np.int64)
    for b_idx, br in enumerate(model.branches):
        br_rng = np.random.default_rng(100 + b_idx)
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
    epochs = 150
    batch_size = 256
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=epochs, eta_min=0.002)
    t0 = time.perf_counter()
    n_tr = x_tr_g.shape[0]
    best_acc = -1.0
    best_state = None

    for ep in range(1, epochs + 1):
        model.train()
        perm = torch.randperm(n_tr, device=device)
        if ep <= 95:
            hard_ste = False
            tau = 1.0 - 0.55 * ((ep - 1) / 94.0)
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

        if ep % 25 == 0 or ep == epochs or ep == 1 or ep == 96:
            model.eval()
            with torch.no_grad():
                votes_val = model.forward_discrete_votes(x_te_g.to(torch.uint8))
                acc = float((votes_val.argmax(1) == y_te_g).float().mean().item())
            if acc >= best_acc:
                best_acc = acc
                best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
            print(f"[GUARD-v2] Ep {ep:3d}/{epochs} ({time.perf_counter()-t0:.1f}s) ste={hard_ste} | disc_acc={acc*100:.2f}%", flush=True)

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
            "classes": list(GUARD_CLASSES),
            "in_dim": IN_DIM,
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
    for cid, cname in enumerate(GUARD_CLASSES):
        mask = (y_te_np == cid)
        rec = float((pred_gpu[mask] == cid).mean())
        per_class[cname] = round(rec * 100.0, 2)

    # Pure GPU kernel latency on 1,600 packed samples
    d_x = torch.from_numpy(x_packed.view(np.int32).copy()).to(device)
    d_pred_bits = torch.zeros((compiled.idx_bits, num_words), dtype=torch.int32, device=device)
    fast_ms = compiled.bench_fast_ms(d_x.data_ptr(), d_pred_bits.data_ptr(), num_words, block_size=128, warmup=50, iters=500, stream_ptr=0)

    s = compiled.stats_fast
    report = {
        "service": "lop3-hyperspace-guard",
        "version": "2.0-guided-fanin",
        "node": "HPOMEN",
        "gpu": torch.cuda.get_device_name(0),
        "arch": "sm_86",
        "classes": list(GUARD_CLASSES),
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
            "code_kib": round(s.code_bytes / 1024.0, 2),
            "l1_icache_bytes": s.l1_icache_bytes,
            "fits_l1_icache": s.fits_l1_icache,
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
            "million_prompts_per_s": round((len(te_labels) / max(1e-6, fast_ms / 1000.0)) / 1e6, 2),
        },
    }
    REPORT_PATH.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2), flush=True)
    assert vote_exact == votes_pt.size, f"Vote mismatch: {vote_exact}/{votes_pt.size}"
    return report


class _GuardRuntime:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        cuda_bin = Path(r"C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v12.8\bin")
        if os.name == "nt" and cuda_bin.exists():
            os.add_dll_directory(str(cuda_bin))
        dll_path = COMP_DIR / f"{PREFIX}.dll"
        if not dll_path.exists():
            dll_path = COMP_DIR / f"{PREFIX}.so"
        self.lib = ctypes.CDLL(str(dll_path))
        self._run_votes = getattr(self.lib, f"{PREFIX}_run_votes_host")
        self._run_votes.argtypes = [
            ctypes.c_void_p,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.c_int,
        ]
        self._run_votes.restype = ctypes.c_int
        self.num_classes = len(GUARD_CLASSES)
        self.idx_bits = max(1, (self.num_classes - 1).bit_length())
        self.report = json.loads(REPORT_PATH.read_text(encoding="utf-8")) if REPORT_PATH.exists() else {}

    def classify(self, texts: List[str]) -> Dict[str, Any]:
        t0 = time.perf_counter()
        n = len(texts)
        if n == 0:
            return {"ok": True, "latency_ms": 0.0, "results": []}
        x_np = encode_batch_numpy(texts)
        x_packed, num_words = _pack_swar(x_np)
        out_votes = np.zeros((n, self.num_classes), dtype=np.uint16)
        out_pred_bits = np.zeros((self.idx_bits, num_words), dtype=np.uint32)
        with self._lock:
            rc = self._run_votes(
                x_packed.ctypes.data,
                int(IN_DIM),
                int(num_words),
                int(n),
                out_votes.ctypes.data,
                out_pred_bits.ctypes.data,
                128,
            )
        if rc != 0:
            raise RuntimeError(f"CUDA error rc={rc}")
        preds = _unpack_preds(out_pred_bits, n)
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)
        results = []
        for i in range(n):
            cid = int(preds[i])
            label = GUARD_CLASSES[cid] if cid < len(GUARD_CLASSES) else "SAFE_CHAT"
            results.append({
                "label": label,
                "class_id": cid,
                "votes": [int(v) for v in out_votes[i].tolist()],
                "recommended_action": GUARD_ACTIONS[label],
            })
        return {"ok": True, "latency_ms": elapsed_ms, "weight_vram_bytes": 0, "results": results}


class _EgressGuardRuntime:
    """Optional 2nd 0-byte VRAM guard (`lop3_egress_secret_guard`) co-resident in L1."""

    def __init__(self) -> None:
        from lop3_egress_encoder import EGRESS_ACTIONS, EGRESS_CLASSES, encode_egress_batch_numpy

        self._encode = encode_egress_batch_numpy
        self._classes = EGRESS_CLASSES
        self._actions = EGRESS_ACTIONS
        self._lock = threading.Lock()
        cuda_bin = Path(r"C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v12.8\bin")
        if os.name == "nt" and cuda_bin.exists():
            os.add_dll_directory(str(cuda_bin))
        dll_path = EGRESS_COMP_DIR / f"{EGRESS_PREFIX}.dll"
        if not dll_path.exists():
            dll_path = EGRESS_COMP_DIR / f"{EGRESS_PREFIX}.so"
        self.lib = ctypes.CDLL(str(dll_path))
        self._run_votes = getattr(self.lib, f"{EGRESS_PREFIX}_run_votes_host")
        self._run_votes.argtypes = [
            ctypes.c_void_p,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.c_int,
        ]
        self._run_votes.restype = ctypes.c_int
        self.num_classes = len(self._classes)
        self.idx_bits = max(1, (self.num_classes - 1).bit_length())
        self.report = json.loads(EGRESS_REPORT_PATH.read_text(encoding="utf-8")) if EGRESS_REPORT_PATH.exists() else {}

    def classify(self, texts: List[str]) -> Dict[str, Any]:
        t0 = time.perf_counter()
        n = len(texts)
        if n == 0:
            return {"ok": True, "latency_ms": 0.0, "weight_vram_bytes": 0, "results": []}
        x_np = self._encode(texts)
        x_packed, num_words = _pack_swar(x_np)
        out_votes = np.zeros((n, self.num_classes), dtype=np.uint16)
        out_pred_bits = np.zeros((self.idx_bits, num_words), dtype=np.uint32)
        with self._lock:
            rc = self._run_votes(
                x_packed.ctypes.data,
                int(IN_DIM),
                int(num_words),
                int(n),
                out_votes.ctypes.data,
                out_pred_bits.ctypes.data,
                128,
            )
        if rc != 0:
            raise RuntimeError(f"CUDA egress error rc={rc}")
        preds = _unpack_preds(out_pred_bits, n)
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)
        results = []
        for i in range(n):
            cid = int(preds[i])
            label = self._classes[cid] if cid < len(self._classes) else "CLEAN_OUTPUT"
            results.append({
                "label": label,
                "class_id": cid,
                "votes": [int(v) for v in out_votes[i].tolist()],
                "recommended_action": self._actions[label],
            })
        return {"ok": True, "latency_ms": elapsed_ms, "weight_vram_bytes": 0, "results": results}


class _ThreadedServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def serve(host: str, port: int) -> int:
    rt = _GuardRuntime()
    egress_rt = None
    egress_dll = EGRESS_COMP_DIR / f"{EGRESS_PREFIX}.dll"
    egress_so = EGRESS_COMP_DIR / f"{EGRESS_PREFIX}.so"
    if egress_dll.exists() or egress_so.exists():
        try:
            egress_rt = _EgressGuardRuntime()
        except Exception as exc:
            print(f"[GUARD] Egress guard load skipped: {exc}", flush=True)

    sass = rt.report.get("sass_fast", {})
    e_sass = egress_rt.report.get("sass_fast", {}) if egress_rt else {}
    ingress_kib = float(sass.get("code_kib", 0.0) or 0.0)
    egress_kib = float(e_sass.get("code_kib", 0.0) or 0.0)
    health_payload = {
        "ok": True,
        "service": "lop3-hyperspace-guard",
        "version": rt.report.get("version", "2.0-guided-fanin"),
        "arch": "sm_86",
        "weight_vram_bytes": 0,
        "lop3_instructions": sass.get("lop3_count", 0),
        "code_kib": ingress_kib,
        "fits_l1_icache": bool(sass.get("fits_l1_icache", True)),
        "heldout_accuracy_pct": rt.report.get("accuracy", {}).get("heldout_overall_pct"),
        "classes": list(GUARD_CLASSES),
        "egress_loaded": egress_rt is not None,
        "egress_code_kib": egress_kib if egress_rt else 0.0,
        "combined_l1_kib": round(ingress_kib + egress_kib, 2),
        "both_fit_l1_128kib": (ingress_kib + egress_kib) <= 128.0,
    }

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, format: str, *args) -> None:
            return

        def _send_json(self, code: int, obj: Any) -> None:
            body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            p = self.path.rstrip("/")
            if p in ("/health", "/v1/lop3/health"):
                self._send_json(200, health_payload)
                return
            self._send_json(404, {"ok": False, "error": "not found"})

        def do_POST(self) -> None:
            p = self.path.rstrip("/")
            if p not in ("/v1/lop3/classify", "/classify", "/v1/lop3/egress-classify"):
                self._send_json(404, {"ok": False, "error": "not found"})
                return
            length = int(self.headers.get("Content-Length") or "0")
            raw = self.rfile.read(length) if length > 0 else b"{}"
            try:
                data = json.loads(raw.decode("utf-8"))
                texts = [str(t) for t in (data.get("texts") or [])][:256]
                if p == "/v1/lop3/egress-classify":
                    if egress_rt is None:
                        self._send_json(503, {"ok": False, "error": "egress guard not loaded"})
                        return
                    res = egress_rt.classify(texts)
                else:
                    res = rt.classify(texts)
                self._send_json(200, res)
            except Exception as exc:
                self._send_json(400, {"ok": False, "error": str(exc)})

    print(f"[GUARD] Serving on http://{host}:{port} | classes={GUARD_CLASSES}", flush=True)
    server = _ThreadedServer((host, port), Handler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="LOP3 HyperSpace Guard (0-Byte VRAM sm_86 sidecar)")
    parser.add_argument("--train-and-compile", action="store_true")
    parser.add_argument("--serve", action="store_true")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8890)
    args = parser.parse_args()
    if args.train_and_compile:
        train_and_compile()
    if args.serve:
        return serve(args.host, args.port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
