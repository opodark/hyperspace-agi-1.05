# SPDX-License-Identifier: Apache-2.0
"""Router e pool virtuale per il cluster 00MESH unificato su Qwen4-35B-A3B Heretic + Strata.

Permette a nodi eterogenei (ASUS V16 48GB, HP OMEN 32GB, MacBook Air M5 16GB)
di servire distillazioni e quantizzazioni diverse dello stesso modello base
sotto un unico set di pool virtuali (`qwen4-35b`, `qwen4-35b-heretic`,
`qwen4-35b:deep`, `qwen4-35b:fast`), scegliendo il nodo in base al contesto
richiesto e riscrivendo il nome modello sull'ID esatto caricato dal nodo.
"""
from __future__ import annotations

from shared.model_fit import quant_bits

VIRTUAL_POOL_IDS = (
    "qwen4-35b",
    "qwen4-35b-heretic",
    "qwen4-35b:deep",
    "qwen4-35b:fast",
)

QWEN4_HERETIC_NODE_PROFILES = {
    "asus_v16": {
        "recommended_model": "qwen4-35b-a3b-heretic-ud-iq4_xs",
        "fallback_model": "qwen4-35b-a3b-ud-iq3_xxs",
        "tier_profile": "deep",
        "max_ctx": 131072,
        "vram_gb": 8.0,
        "system_ram_gb": 48.0,
    },
    "hp_omen": {
        "recommended_model": "qwen4-35b-a3b-heretic-ud-iq3_xxs",
        "fallback_model": "qwen4-35b-a3b-ud-iq3_xxs",
        "tier_profile": "balanced",
        "max_ctx": 65536,
        "vram_gb": 8.0,
        "system_ram_gb": 32.0,
    },
    "macbook_air": {
        "recommended_model": "qwen4-35b-a3b-heretic-reap-ud-iq2_m",
        "fallback_model": "qwen4-35b-a3b-heretic-ud-iq2_xxs",
        "tier_profile": "compact",
        "max_ctx": 32768,
        "vram_gb": 16.0,
        "system_ram_gb": 16.0,
    },
}


def is_virtual_pool_id(model_name: str) -> bool:
    """True se `model_name` corrisponde a un ID del pool virtuale Qwen4-35B."""
    return str(model_name or "").strip().lower() in VIRTUAL_POOL_IDS


def is_qwen4_35b_model(model_name: str) -> bool:
    """True per varianti Qwen4-35B-A3B (incluse distillazioni REAP e Heretic)."""
    m = str(model_name or "").strip().lower()
    if not m or is_virtual_pool_id(m):
        return False
    has_qwen4 = ("qwen4" in m) or ("qwen-4" in m)
    has_family = ("35b" in m) or ("a3b" in m) or ("reap" in m)
    return has_qwen4 and has_family


def is_heretic_variant(model_name: str) -> bool:
    """True se il modello e' una variante uncensored/abliterated (Heretic)."""
    m = str(model_name or "").strip().lower()
    return any(tag in m for tag in ("heretic", "abliterated", "uncensored"))


def estimate_node_ctx_cap(node: dict) -> int:
    """Contesto massimo operativo sicuro per un nodo in base a RAM, VRAM ed engine."""
    ram = float((node or {}).get("system_ram_gb") or 0)
    vram = float((node or {}).get("vram_gb") or 0)
    engine = str((node or {}).get("engine") or "").strip().lower()

    if ram >= 40.0:
        return 131072
    if ram >= 24.0:
        return 65536
    if ram >= 14.0 or engine == "strata":
        return 32768
    return 32768 if vram > 8.5 else 8192


def estimate_request_tokens(messages: list, requested_ctx: int = 0) -> int:
    """Stima i token richiesti dalla conversazione (prompt + margine di risposta)."""
    chars = 0
    for msg in messages or []:
        if not isinstance(msg, dict):
            continue
        content = msg.get("content")
        if isinstance(content, str):
            chars += len(content)
        elif isinstance(content, list):
            for part in content:
                if isinstance(part, dict) and part.get("type") == "text":
                    chars += len(str(part.get("text") or ""))
    prompt_tokens = (chars // 3) + 1024
    return max(prompt_tokens, int(requested_ctx or 0))


def virtual_pool_entries(bare_models: list, per_node: list) -> list[str]:
    """Elenco degli ID pool virtuali da esporre quando almeno un Qwen4-35B e' attivo."""
    bare_list = list(bare_models or [])
    bare_set = {str(m or "").strip().lower() for m in bare_list}
    all_models = list(bare_list) + [
        str(e.get("base_model") or "") for e in (per_node or []) if isinstance(e, dict)
    ]
    if not any(is_qwen4_35b_model(m) for m in all_models):
        return []
    return [pid for pid in VIRTUAL_POOL_IDS if pid not in bare_set]


def pick_best_qwen4_model(models: list[str], pool_id: str) -> str:
    """Sceglie dal catalogo di un nodo il modello Qwen4-35B piu' adatto a `pool_id`."""
    candidates = [str(m) for m in (models or []) if is_qwen4_35b_model(m)]
    if not candidates:
        return ""

    pid = str(pool_id or "qwen4-35b").strip().lower()

    def _score(m: str) -> tuple:
        bits, _ = quant_bits(m)
        heretic = 1 if is_heretic_variant(m) else 0
        reap = 1 if "reap" in m.lower() else 0
        if pid == "qwen4-35b-heretic":
            return (heretic, bits, m)
        if pid == "qwen4-35b:deep":
            return (round(bits, 2), heretic, -reap, m)
        if pid == "qwen4-35b:fast":
            return (reap, round(10.0 - bits, 2), heretic, m)
        return (heretic, round(bits, 2), m)

    return max(candidates, key=_score)


def resolve_pool_candidates(
    pool_id: str,
    active_nodes: list[dict],
    per_node: list[dict],
    required_ctx: int = 0,
) -> tuple[list[dict], dict[str, str]]:
    """Filtra i nodi idonei per il pool virtuale e mappa ogni `node_id` al modello reale."""
    models_by_node: dict[str, list[str]] = {}
    for entry in per_node or []:
        if not isinstance(entry, dict):
            continue
        nid = str(entry.get("node_id") or "").strip()
        bm = str(entry.get("base_model") or "").strip()
        if nid and bm:
            models_by_node.setdefault(nid, []).append(bm)

    pid = str(pool_id or "qwen4-35b").strip().lower()
    matched_nodes: list[dict] = []
    node_model_map: dict[str, str] = {}

    for node in active_nodes or []:
        nid = str(node.get("node_id") or "").strip()
        if not nid:
            continue
        chosen = pick_best_qwen4_model(models_by_node.get(nid, []), pid)
        if chosen:
            matched_nodes.append(node)
            node_model_map[nid] = chosen

    if not matched_nodes:
        return [], {}

    if pid == "qwen4-35b-heretic":
        heretic_nodes = [
            n for n in matched_nodes
            if is_heretic_variant(node_model_map.get(n.get("node_id", ""), ""))
        ]
        if heretic_nodes:
            matched_nodes = heretic_nodes

    if required_ctx and required_ctx > 0:
        ctx_ok = [n for n in matched_nodes if estimate_node_ctx_cap(n) >= required_ctx]
        if ctx_ok:
            matched_nodes = ctx_ok
        else:
            max_cap = max(estimate_node_ctx_cap(n) for n in matched_nodes)
            matched_nodes = [n for n in matched_nodes if estimate_node_ctx_cap(n) == max_cap]

    filtered_map = {
        n.get("node_id", ""): node_model_map[n.get("node_id", "")]
        for n in matched_nodes
        if n.get("node_id", "") in node_model_map
    }
    return matched_nodes, filtered_map


def resolve_direct_pool_model(pool_id: str, direct_models: list[str], fallback_default: str = "") -> str:
    """Risolve un pool virtuale verso il miglior modello caricato su inferenza diretta."""
    chosen = pick_best_qwen4_model(direct_models or [], pool_id)
    if chosen:
        return chosen
    if is_qwen4_35b_model(fallback_default):
        return str(fallback_default).strip()
    return ""
