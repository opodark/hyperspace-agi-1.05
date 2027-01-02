#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""HyperSpace Epic Research Engine — Sviluppo multi-ciclo, Mega-Epic di Convergenza e Red-Team.

Costruisce veri package multi-modulo in ``data/research/epics/<epic_id>/`` sfruttando
il contesto ampio (256k su ASUS Qwen4) e il loop avversariale ASUS ↔ OMEN:

1. Supporta sia Epic standard a 4 fasi sia **Mega-Epic multi-layer** (es. 8 fasi per la
   convergenza unificata Physarum/Stigmergia + Memoria Tri-Modale Epigenetica + System-1 JEPA
   + System-2 Aleksander + WAL Idempotente).
2. Auto-discovery dei migliori prototipi AST-validi da ``data/research/prototypes/`` per pilastro.
3. Compressione API strutturale (AST signature digest) per i moduli già consolidati dell'Epic,
   così anche alla Fase 8 l'architetto vede tutte le classi/firme esatte senza sforare il contesto.
4. **Snapshot Atomico Anti-Regressione + Self-Repair Intra-Ciclo**: se una nuova fase fallisce
   pytest, esegue subito 1 round di repair mirato col traceback; se ancora non passa, ripristina
   intatti i file delle fasi precedenti già verdi (zero regressioni notturne).
5. **Ping-Pong Avversariale ASUS ↔ OMEN**: quando la suite base è verde, OMEN scrive test
   red-team cross-layer; se espongono un difetto, ASUS ripara il codice.
"""
from __future__ import annotations

import ast
import datetime
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

EPICS_DIR = ROOT / "data" / "research" / "epics"
PROTOTYPES_DIR = ROOT / "data" / "research" / "prototypes"
EPIC_HISTORY_LOG = ROOT / "data" / "research" / "epic_history.jsonl"

# Con chiamata diretta ad ASUS Strata (256k ctx, senza timeout proxy 600s) possiamo
# fornire ~36k chars (~9k token) di contesto strutturato ad altissima densità.
MAX_CONTEXT_FILE_CHARS = 9_000
MAX_TOTAL_CONTEXT_CHARS = 36_000

EPIC_PHASES: List[Dict[str, Any]] = [
    {
        "id": "architecture_contracts",
        "title": "Architettura, Contratti & Tipi",
        "instructions": (
            "Fase 1/4: progetta l'architettura del package multi-modulo. "
            "Produci `contracts.py` (dataclass immutabili, enum, protocolli/interfacce, eccezioni tipizzate, "
            "timestamp UTC-safe mai time.monotonic() tra nodi remoti) e `test_contracts.py` "
            "(almeno 5 test unitari con asserzioni forti su invarianti, serializzazione ed edge case)."
        ),
    },
    {
        "id": "core_engine",
        "title": "Implementazione Core & Fusione Prototipi",
        "instructions": (
            "Fase 2/4: implementa il motore principale fondendo i prototipi seed in modo coerente "
            "sopra `contracts.py` (senza duplicazioni). Produci `engine.py` (thread-safe con RLock, "
            "strutture dati limitate con deque/cap anti-memory-leak, deduplica eventi) e `test_engine.py` "
            "(almeno 6 test su comportamento nominale, decadimento/scoring, limiti e guasti)."
        ),
    },
    {
        "id": "integration_bridge",
        "title": "Bridge di Integrazione con HyperSpace",
        "instructions": (
            "Fase 3/4: costruisci `bridge.py` per collegare `engine.py` ai moduli reali del repository "
            "(compatibile con le firme e le strutture dati viste nel contesto reale, senza dipendenze esterne "
            "non stdlib) e `test_integration.py` (almeno 5 test end-to-end multi-nodo / multi-step)."
        ),
    },
    {
        "id": "hardening_and_benchmark",
        "title": "Hardening, Concorrenza & Stress Test",
        "instructions": (
            "Fase 4/4: rifinisci `engine.py` e `bridge.py` se servono fix, e aggiungi `test_stress.py` "
            "con test deterministici di concorrenza multi-thread, partizioni di rete, clock skew, "
            "input malformati e verifica di assenza di crescita illimitata in memoria."
        ),
    },
]

# 8-Layer Mega-Epic: La "Super Via Comune" (Variational Homeostatic Bio-Cognitive Mesh)
GRAND_UNIFIED_PHASES: List[Dict[str, Any]] = [
    {
        "id": "u1_unified_contracts",
        "title": "Layer 1/8 — Lingua Franca & Variational Free-Energy Contracts",
        "pillars": ["swarm_emergence", "fast_decision_models"],
        "seed_files": [
            "data/research/epics/mesh_stigmergic_router/contracts.py",
            "data/research/epics/epigenetic_causal_memory/contracts.py",
        ],
        "instructions": (
            "Costruisci la lingua franca matematica comune a tutti i campi bio-cognitivi di HyperSpace.\n"
            "Produci ESATTAMENTE `unified_contracts.py` e `test_u1_contracts.py`.\n"
            "`unified_contracts.py` deve definire tipi immutabili (`@dataclass(frozen=True)`), enum ed eccezioni:\n"
            "- `VectorClock` (increment, merge, happens_before, concurrent_with, dict serialization),\n"
            "- `HomeostaticState` (vettore metriche normalizzate + target omeostatico + VRAM/latency),\n"
            "- `SurpriseSignal` (energia libera variazionale / prediction error `free_energy >= 0`, `is_anomalous`),\n"
            "- `BioPheromone` (UTC timestamp `time.time()`, decay esponenziale, origin_node, vector_clock),\n"
            "- `MemoryModality` (`DOCUMENT`, `INTERACTION`, `RECURSIVE_NOTE`) + `EpigeneticPolarity` (`REINFORCE`, `ATTENUATE`, `NEUTRAL`),\n"
            "- `CandidateAction` (action_id, command_preview, estimated_vram_gb, delta_state: dict[str, float]),\n"
            "- `ExecutionCheckpoint` (run_id, step_id, idempotency_key, status, payload).\n"
            "`test_u1_contracts.py`: almeno 7 test deterministici su ordinamento causale, invarianza UTC, validazione e immutabilità."
        ),
    },
    {
        "id": "u2_physarum_quorum_substrate",
        "title": "Layer 2/8 — Physarum Conductance, Stigmergy, Quorum Sensing & Antigenic Gossip",
        "pillars": ["biomimetic_nature_mesh", "swarm_emergence"],
        "seed_files": [
            "data/research/epics/mesh_stigmergic_router/engine.py",
        ],
        "instructions": (
            "Importa da `unified_contracts` e produci ESATTAMENTE `physarum_quorum.py` e `test_u2_physarum.py`.\n"
            "Fondi in `class PhysarumQuorumSubstrate` (thread-safe con `RLock`, memory-bounded con `deque`/cap):\n"
            "1. **Physarum Hyphal Routing**: conduttanza adattiva $D_n$ per ogni nodo che si rinforza sui task riusciti "
            "e decade nel tempo ($D_n(t+1) = D_n(t) \\cdot (1 - \\gamma) + \\alpha \\cdot \\text{flux}$), combinata con VRAM disponibile e feromoni di carico.\n"
            "2. **Bacterial Quorum Sensing**: accumulo di autoinduttori per topic; `quorum_reached(topic, threshold)` sblocca "
            "operazioni costose (System-2 / compaction) solo sopra la densità critica.\n"
            "3. **Antigenic Epidemic Gossip**: propagazione deduplicata di pacchetti immutabili con verifica antigenica "
            "(scarta payload corrotti, clock regressivi o nodi in quarantena/DOWN).\n"
            "NON modificare `unified_contracts.py` né `test_u1_contracts.py`. Scrivi almeno 6 test rigorosi in `test_u2_physarum.py`."
        ),
    },
    {
        "id": "u3_trimodal_epigenetic_memory",
        "title": "Layer 3/8 — Tri-Modal Graph Memory (ModularIntellect) + Epigenetic Causal Lineage",
        "pillars": ["modular_intellect", "symbolic_causal_mesh"],
        "seed_files": [
            "data/research/epics/epigenetic_causal_memory/engine.py",
        ],
        "instructions": (
            "Importa da `unified_contracts` e produci ESATTAMENTE `trimodal_memory.py` e `test_u3_memory.py`.\n"
            "Fondi `ModularIntellect` e `EpigeneticCausalEngine` in `class TrimodalEpigeneticMemory` (thread-safe, bounded `max_nodes`):\n"
            "1. **Tri-Modal Store**: memorizza nodi `DOCUMENT`, `INTERACTION` e `RECURSIVE_NOTE` (note che referenziano altre note/interazioni creando astrazioni di ordine superiore).\n"
            "2. **Epigenetic Causal Arcs**: archi causali diretti `link_causal(cause_id, effect_id, base_weight)` modulati da `SurpriseSignal`: "
            "bassa sorpresa / esito positivo -> `REINFORCE` (amplifica peso), alta sorpresa / fallimento -> `ATTENUATE` (attenua peso).\n"
            "3. **Cycle-Safe Multi-Hop Retrieval**: `retrieve_causal_context(seed_id, max_hops)` e `trace_lineage(effect_id, max_depth)` "
            "con rilevamento cicli attivo (solleva eccezione esplicita sui cicli) e pruning FIFO/peso sui nodi meno rilevanti.\n"
            "NON modificare i file delle fasi precedenti. Almeno 6 test in `test_u3_memory.py` (inclusi cicli, note ricorsive, pruning e modulazione sorpresa)."
        ),
    },
    {
        "id": "u4_system1_jepa_arbiter",
        "title": "Layer 4/8 — System-1 Non-Autoregressive JEPA World Judge & Deterministic Safety Gate",
        "pillars": ["fast_decision_models"],
        "seed_files": [],
        "instructions": (
            "Importa da `unified_contracts` e `physarum_quorum` e produci ESATTAMENTE `system1_jepa.py` e `test_u4_system1.py`.\n"
            "Implementa `class System1JEPAGate` (decisione rapida single-pass <1ms senza loop autoregressivi):\n"
            "1. **Deterministic Safety Gate**: blocca istantaneamente `CandidateAction` con path traversal, shell injection/comandi distruttivi "
            "o violazioni di invarianti espliciti passati dal chiamante.\n"
            "2. **JEPA Variational Energy Scorer**: predice lo stato risultante $\\hat{s} = s + \\Delta a$ e calcola `SurpriseSignal` "
            "(distanza pesata L2 dal `target` di `HomeostaticState` + penalità di rischio).\n"
            "3. **Fast Dispatch vs System-2 Escalation**: `arbitrate(state, actions, substrate, escalation_threshold)` scarta le azioni insicure, "
            "ordina le sicure per energia minima; se la migliore ha `free_energy <= escalation_threshold` seleziona subito azione + nodo ottimo "
            "da `PhysarumQuorumSubstrate`, altrimenti restituisce `needs_system2=True` con il segnale di sorpresa!\n"
            "NON modificare i file delle fasi precedenti. Almeno 6 test in `test_u4_system1.py`."
        ),
    },
    {
        "id": "u5_system2_aleksander_governor",
        "title": "Layer 5/8 — System-2 Aleksander Metacognitive Governor (5 Axioms & Counterfactuals)",
        "pillars": ["aleksander_axioms"],
        "seed_files": [],
        "instructions": (
            "Importa da `unified_contracts`, `physarum_quorum`, `trimodal_memory` e `system1_jepa`, "
            "e produci ESATTAMENTE `system2_aleksander.py` e `test_u5_system2.py`.\n"
            "Implementa `class AleksanderMetacognitiveGovernor` che realizza formalmente i 5 Assiomi quando System-1 scala per alta sorpresa:\n"
            "1. **Self-Depiction**: costruisce uno snapshot interno della salute del cluster (`PhysarumQuorumSubstrate`) e del budget disponibile.\n"
            "2. **Counterfactual Imagination**: simula rollout a 2-3 passi per ciascuna `CandidateAction` consultando i precedenti causali "
            "in `TrimodalEpigeneticMemory` (penalizzando azioni collegate ad archi attenuati da fallimenti passati!).\n"
            "3. **Attention**: concentra il budget computazionale sui top-K rami ad alta salienza.\n"
            "4. **Causal Planning**: seleziona il piano a minima energia libera attesa.\n"
            "5. **Valencing & Recursive Reflection**: produce una `RECURSIVE_NOTE` nella memoria tri-modale che spiega la scelta e aggiorna i pesi epigenetici.\n"
            "NON modificare i file delle fasi precedenti. Almeno 6 test in `test_u5_system2.py` (verifica che un fallimento registrato in memoria cambi la scelta controfattuale!)."
        ),
    },
    {
        "id": "u6_idempotent_closed_loop",
        "title": "Layer 6/8 — Idempotent WAL Closed-Loop Macro-Orchestrator (Active Inference Cycle)",
        "pillars": ["composite_macro_workflows"],
        "seed_files": [
            "shared/resumable_state_machine.py",
        ],
        "instructions": (
            "Importa i Layer 1..5 (`unified_contracts`, `physarum_quorum`, `trimodal_memory`, `system1_jepa`, `system2_aleksander`) "
            "e produci ESATTAMENTE `closed_loop_orchestrator.py` e `test_u6_orchestrator.py`.\n"
            "Implementa `class BioCognitiveClosedLoop` — la 'Super Via Comune' che chiude l'anello percezione -> decisione -> azione -> feedback epigenetico:\n"
            "1. **Idempotent WAL Checkpointing**: ogni chiamata `run_episode(episode_id, idempotency_key, state, actions)` registra checkpoint tipizzati; "
            "se rieseguita con la stessa `idempotency_key` (es. dopo crash/resume), restituisce il risultato già committato SENZA rieseguire effetti collaterali.\n"
            "2. **Dual-System Routing**: passa prima per `System1JEPAGate`; se `needs_system2` è True, deposita autoinduttore di quorum e invoca "
            "`AleksanderMetacognitiveGovernor`.\n"
            "3. **Homeostatic Feedback**: dopo l'esecuzione osserva l'esito reale, calcola il `SurpriseSignal` post-azione, aggiorna la conduttanza "
            "Physarum + feromoni sul nodo usato E applica `REINFORCE`/`ATTENUATE` in `TrimodalEpigeneticMemory`.\n"
            "NON modificare i file delle fasi precedenti. Almeno 6 test in `test_u6_orchestrator.py` (inclusi idempotenza crash/resume, fast-path System-1, escalation System-2 e apprendimento tra episodi)."
        ),
    },
    {
        "id": "u7_hyperspace_runtime_bridge",
        "title": "Layer 7/8 — Production Adapter for HyperSpace Control Plane & Mesh",
        "pillars": ["swarm_emergence", "symbolic_causal_mesh"],
        "seed_files": [
            "shared/cp_failover.py",
            "shared/causal_memory_graph.py",
        ],
        "instructions": (
            "Importa `BioCognitiveClosedLoop` e i moduli Layer 1..6, e produci ESATTAMENTE `hyperspace_bridge.py` e `test_u7_bridge.py`.\n"
            "Implementa `class HyperSpaceBioCognitiveAdapter` (solo stdlib + moduli dell'Epic):\n"
            "- Converte dizionari nodo in stile Control Plane (`{'node_id': ..., 'vram_gb': ..., 'status': ..., 'latency_ms': ...}`) "
            "in registrazioni/aggiornamenti per `PhysarumQuorumSubstrate`, gestendo anche il failover multi-CP.\n"
            "- Esporta/importa lo stato causale ed epigenetico in formato JSON-serializzabile compatibile con Hermes / `CausalMemoryGraph`.\n"
            "- Espone `dispatch_mission_task(task_dict, cluster_nodes_list)` che restituisce un dizionario strutturato pronto per Mission Control "
            "(`selected_node`, `chosen_action`, `used_system2`, `free_energy`, `idempotent_replay`, `lineage_summary`).\n"
            "NON modificare i file delle fasi precedenti. Almeno 5 test end-to-end in `test_u7_bridge.py`."
        ),
    },
    {
        "id": "u8_emergence_synergy_suite",
        "title": "Layer 8/8 — Multi-Thread Stress & Mathematical Synergy Ablation Proof",
        "pillars": ["composite_macro_workflows", "biomimetic_nature_mesh"],
        "seed_files": [],
        "instructions": (
            "Importa tutti i layer dell'Epic (`unified_contracts` .. `hyperspace_bridge`) e produci ESATTAMENTE "
            "`synergy_ablation.py` e `test_u8_synergy.py`.\n"
            "1. In `synergy_ablation.py` implementa `run_synergy_experiment(episodes=60, seed=42) -> dict` deterministico che confronta:\n"
            "   - `isolated_baseline` (nessun feedback epigenetico in memoria, nessun adattamento Physarum, System-2 sempre o mai),\n"
            "   - `unified_biocognitive` (`BioCognitiveClosedLoop` completo con feedback Physarum + Memoria Epigenetica + gate JEPA/Aleksander).\n"
            "   Deve restituire metriche verificabili (`completion_rate`, `mean_free_energy_first_half`, `mean_free_energy_second_half`, "
            "   `system2_call_ratio`, `duplicate_side_effects_on_replay`, `safety_violations`).\n"
            "2. In `test_u8_synergy.py` scrivi almeno 5 test (incluso stress test multi-thread con `ThreadPoolExecutor` su `BioCognitiveClosedLoop` "
            "e verifica che nel sistema unificato `safety_violations == 0`, `duplicate_side_effects_on_replay == 0` e l'energia/errore non degradi).\n"
            "NON modificare i file delle fasi precedenti."
        ),
    },
]

# Super-Epic v2 (Livello "Epic-Epic"): fonde Grand Unified Bio-Cognitive Mesh con la letteratura
# arXiv 2025-2026 (Active Inference arXiv:2412.10425, SwarmWorld Pressure-Field arXiv:2608.26081,
# SAGE/ExpGraph decoupled memory, WorldEvolver dream consolidation, SuperBrain arXiv:2509.00510).
SUPER_EPIC_V2_PHASES: List[Dict[str, Any]] = [
    {
        "id": "se1_pressure_field_o1",
        "title": "Super-Epic 1/4 — O(1) Pressure-Field & Bayesian Active-Inference Coordinator",
        "pillars": ["biomimetic_nature_mesh", "swarm_emergence"],
        "seed_files": [
            "data/research/epics/grand_unified_biocognitive_mesh/unified_contracts.py",
            "data/research/epics/grand_unified_biocognitive_mesh/physarum_quorum.py",
        ],
        "instructions": (
            "Ispirandoti a SwarmWorld (arXiv:2608.26081) e Active Inference Multi-LLM (arXiv:2412.10425), "
            "produci ESATTAMENTE `pressure_field.py` e `test_se1_pressure_field.py`.\n"
            "Implementa `class PressureFieldCoordinator` (stdlib, thread-safe con RLock, memoria O(1) per topic):\n"
            "- Mantiene un campo di pressione scalare con decay temporale UTC-safe per ciascun topic/risorsa "
            "(coordinamento O(1) senza message-passing verboso tra agenti).\n"
            "- Calcola Expected Free Energy (EFE = epistemic_value + pragmatic_value) per bilanciare "
            "esplorazione (alta incertezza) e sfruttamento (bassa energia libera) in modo puramente bayesiano.\n"
            "- Almeno 6 test deterministici in `test_se1_pressure_field.py`."
        ),
    },
    {
        "id": "se2_sage_expgraph_memory",
        "title": "Super-Epic 2/4 — SAGE/ExpGraph Decoupled Self-Evolving Experience Graph",
        "pillars": ["modular_intellect", "symbolic_causal_mesh"],
        "seed_files": [
            "data/research/epics/grand_unified_biocognitive_mesh/trimodal_memory.py",
        ],
        "instructions": (
            "Importa da `pressure_field` e produci ESATTAMENTE `expgraph_memory.py` e `test_se2_expgraph.py`.\n"
            "Implementa `class DecoupledExpGraph` (ispirato a SAGE, ExpGraph ed EvolveR):\n"
            "- Grafo di esperienza portatile e serializzabile (to_json/from_json), disaccoppiato dal modello esecutore.\n"
            "- Loop accoppiato write-read-update: registra traiettorie di successo e fallimento localizzato, "
            "distilla automaticamente euristiche riusabili (`distill_heuristics(min_support)`), e pota nodi a bassa utilità.\n"
            "- Almeno 6 test in `test_se2_expgraph.py` (inclusi round-trip JSON portatile, distillazione e pruning)."
        ),
    },
    {
        "id": "se3_world_evolver_dreamer",
        "title": "Super-Epic 3/4 — WorldEvolver Dream Consolidation & Poisoned-Path Rollback",
        "pillars": ["aleksander_axioms", "fast_decision_models"],
        "seed_files": [
            "data/research/epics/grand_unified_biocognitive_mesh/system2_aleksander.py",
            "data/research/epics/grand_unified_biocognitive_mesh/closed_loop_orchestrator.py",
        ],
        "instructions": (
            "Importa da `pressure_field` e `expgraph_memory` e produci ESATTAMENTE `world_evolver.py` e `test_se3_world_evolver.py`.\n"
            "Implementa `class WorldEvolverDreamer`:\n"
            "- Esegue cicli onirici di consolidamento offline (`run_dream_consolidation`) che simulano rollout multi-step "
            "sul grafo di esperienza, identificano e mettono in quarantena i `poisoned_paths` (rami a fallimento ricorrente) "
            "e salvano checkpoint di traiettoria per rollback istantaneo su nodi guasti.\n"
            "- Almeno 6 test in `test_se3_world_evolver.py`."
        ),
    },
    {
        "id": "se4_superbrain_evolution",
        "title": "Super-Epic 4/4 — SuperBrain Evolutionary Swarm & Cross-Generation Ablation",
        "pillars": ["composite_macro_workflows"],
        "seed_files": [
            "data/research/epics/grand_unified_biocognitive_mesh/synergy_ablation.py",
        ],
        "instructions": (
            "Importa `pressure_field`, `expgraph_memory` e `world_evolver` e produci ESATTAMENTE "
            "`superbrain_evolution.py` e `test_se4_superbrain.py`.\n"
            "Implementa `run_evolution_ablation(generations=5, episodes_per_gen=20, seed=42) -> dict` "
            "(ispirato a SuperBrain arXiv:2509.00510): dimostra che scambiando euristiche distillate tra generazioni "
            "e consolidando con WorldEvolver, il tasso di successo cresce e l'energia libera scende tra Gen 1 e Gen 5 "
            "senza modificare i pesi del modello base.\n"
            "- Almeno 5 test in `test_se4_superbrain.py` (incluso stress test multi-thread)."
        ),
    },
]

SUPER_EPIC_V3_PHASES: List[Dict[str, Any]] = [
    {
        "id": "v3_1_federated_bus",
        "title": "Phase 1/4 — Federated Typed Message Bus & Idempotency",
        "pillars": ["swarm_emergence", "distributed_systems"],
        "seed_files": [
            "data/research/epics/super_epic_self_evolving_swarm_v2/pressure_field.py",
        ],
        "instructions": (
            "Produci ESATTAMENTE `federated_bus.py` (compatto, max ~220 righe) e `test_v3_1_bus.py`.\n"
            "`federated_bus.py`: envelope tipizzato immutabile (`BusEnvelope`: msg_id, task_id, origin_node, "
            "idempotency_key, attempt, deadline_utc, payload), `FederatedBus` thread-safe con deduplica O(1) "
            "limitata (deque/cap) e coda di backpressure.\n"
            "`test_v3_1_bus.py`: almeno 5 test deterministici su deduplica, deadline scadute, backpressure e thread-safety."
        ),
    },
    {
        "id": "v3_2_heuristic_gossip",
        "title": "Phase 2/4 — Cross-Node CRDT Heuristic Gossip",
        "pillars": ["biomimetic_nature_mesh", "causal_memory"],
        "seed_files": [
            "data/research/epics/super_epic_self_evolving_swarm_v2/expgraph_memory.py",
        ],
        "instructions": (
            "Produci ESATTAMENTE `heuristic_gossip.py` (compatto, max ~220 righe) e `test_v3_2_gossip.py`.\n"
            "`heuristic_gossip.py`: protocollo di gossip anti-entropy per sincronizzare euristiche tra Mac/ASUS/OMEN "
            "con merge CRDT (supporto sommato, confidence pesata, timestamp UTC LWW) e firma compatta per rilevare conflitti.\n"
            "`test_v3_2_gossip.py`: almeno 5 test su convergenza dopo partizione, idempotenza del merge e conflitti."
        ),
    },
    {
        "id": "v3_3_mission_bridge",
        "title": "Phase 3/4 — Fail-Safe Mission Control Bridge",
        "pillars": ["fast_decision_models", "reliability"],
        "seed_files": [
            "data/research/epics/super_epic_self_evolving_swarm_v2/world_evolver.py",
        ],
        "instructions": (
            "Produci ESATTAMENTE `mission_bridge.py` (compatto, max ~220 righe) e `test_v3_3_bridge.py`.\n"
            "`mission_bridge.py`: bridge puro stdlib che collega `FederatedBus` + `heuristic_gossip` a checkpoint "
            "pre-azione, quarantena poisoned-paths e failover primario->standby con codici d'errore strutturati.\n"
            "`test_v3_3_bridge.py`: almeno 5 test su failover, blocco azioni in quarantena e ripresa idempotente."
        ),
    },
    {
        "id": "v3_4_eval_harness",
        "title": "Phase 4/4 — Reproducible End-to-End Eval Harness",
        "pillars": ["evaluation", "swarm_emergence"],
        "seed_files": [
            "data/research/epics/super_epic_self_evolving_swarm_v2/superbrain_evolution.py",
        ],
        "instructions": (
            "Produci ESATTAMENTE `eval_harness.py` (compatto, max ~220 righe) e `test_v3_4_eval.py`.\n"
            "`eval_harness.py`: harness deterministico multi-nodo che simula Mac+ASUS+OMEN con latenza, "
            "partizione temporanea e scambio euristiche; produce un `EvalReport` JSON con success_rate, "
            "p95_latency_ms, duplicates_dropped e memory_bounded.\n"
            "`test_v3_4_eval.py`: almeno 4 test su riproducibilità del seed, metriche JSON e convergenza."
        ),
    },
]

SUPER_EPIC_V4_AESTHETIC_PHASES: List[Dict[str, Any]] = [
    {
        "id": "v4_1_tension_arc",
        "title": "Phase 1/4 — Active-Inference Aesthetic Tension & Resolution Arc",
        "pillars": ["aesthetic_biomimesis", "biomimetic_nature_mesh"],
        "seed_files": [
            "data/research/epics/super_epic_self_evolving_swarm_v2/pressure_field.py",
        ],
        "instructions": (
            "Produci ESATTAMENTE `tension_arc.py` (compatto, max ~200 righe, stdlib) e `test_v4_1_tension.py`.\n"
            "`tension_arc.py`: modella la curva di tensione/risoluzione estetica (Active Inference) per sezioni "
            "musicali/poetiche/cinematografiche (`SectionSpec`, `TensionArc`, `evaluate_arc_balance`: penalizza sia "
            "piattezza/noia sia caos irrisolto, premia build-up + rilascio coerente col BPM).\n"
            "`test_v4_1_tension.py`: almeno 5 test deterministici su bilanciamento tensione/risoluzione, flat-penalty e chaos-penalty."
        ),
    },
    {
        "id": "v4_2_aesthetic_memory",
        "title": "Phase 2/4 — Aesthetic ExpGraph Memory & Anti-Slop Quarantine",
        "pillars": ["aesthetic_biomimesis", "causal_memory"],
        "seed_files": [
            "data/research/epics/super_epic_self_evolving_swarm_v2/expgraph_memory.py",
        ],
        "instructions": (
            "Produci ESATTAMENTE `aesthetic_memory.py` (compatto, max ~220 righe, stdlib) e `test_v4_2_memory.py`.\n"
            "`aesthetic_memory.py`: store portabile JSON di euristiche estetiche (`StyleHeuristic`: genre, bpm, language, "
            "poetic_form, human_rating 1..5, slop_score) con quarantena automatica dei cliché testuali/musicali ripetuti "
            "e selezione esplorativa bilanciata (es. target 70% hip-hop / 30% electronic-tekno).\n"
            "`test_v4_2_memory.py`: almeno 5 test su quarantena anti-slop, aggiornamento rating umano, JSON roundtrip e bilanciamento 70/30."
        ),
    },
    {
        "id": "v4_3_multimodal_director",
        "title": "Phase 3/4 — Multimodal Director (Poetry -> Music -> Visual -> Beat-Cut)",
        "pillars": ["aesthetic_biomimesis", "swarm_emergence"],
        "seed_files": [
            "integrations/ace_step/client.py",
            "shared/neuro_symbolic_poetry.py",
        ],
        "instructions": (
            "Produci ESATTAMENTE `multimodal_director.py` (compatto, max ~220 righe, stdlib) e `test_v4_3_director.py`.\n"
            "`multimodal_director.py`: coordina una produzione artistica completa (`ArtworkBrief` -> `ProductionPlan`: "
            "controllo prosodia/sillabe, payload per ACE-Step 1.5 / V1 Flash, prompt visivo per ComfyUI/Anatomy e "
            "timeline di tagli video sincronizzati al BPM) con guardie anti-copyright (testi originali per artisti contemporanei).\n"
            "`test_v4_3_director.py`: almeno 5 test su generazione piano completo, sync BPM, controllo copyright e coerenza stile."
        ),
    },
    {
        "id": "v4_4_aesthetic_eval",
        "title": "Phase 4/4 — Cross-Generation Aesthetic Evolution & Eval Harness",
        "pillars": ["aesthetic_biomimesis", "evaluation"],
        "seed_files": [
            "data/research/epics/super_epic_federated_cognitive_os_v3/eval_harness.py",
        ],
        "instructions": (
            "Produci ESATTAMENTE `aesthetic_eval.py` (compatto, max ~200 righe, stdlib) e `test_v4_4_eval.py`.\n"
            "`aesthetic_eval.py`: harness deterministico che simula più generazioni di produzioni (poesia+musica+visual) "
            "con feedback umano simulato e quarantena anti-slop; produce `AestheticEvalReport` JSON verificando crescita "
            "del punteggio estetico, rispetto del mix 70/30 e riduzione dei cliché.\n"
            "`test_v4_4_eval.py`: almeno 4 test su riproducibilità seed, riduzione slop e rispetto del mix di genere."
        ),
    },
]

EPIC_BACKLOG: List[Dict[str, Any]] = [
    {
        "id": "super_epic_aesthetic_biomimesis_v4",
        "title": "Super-Epic v4 — Aesthetic Biomimesis Lab (Tension Arc + Anti-Slop Memory + Multimodal Director + Eval)",
        "goal": (
            "Aprire il ramo R&D di biomimesi estetica di HyperSpace per musica, poesia, arte visiva e cinema: "
            "curva Active-Inference di tensione/risoluzione, memoria estetica con quarantena anti-slop e feedback umano, "
            "regista multimodale (Gemma 4 + ACE-Step 1.5 + ComfyUI/Anatomy + HyperFrames/TikTok Editor) ed eval riproducibile."
        ),
        "phases": SUPER_EPIC_V4_AESTHETIC_PHASES,
        "repo_context_files": [
            "docs/aesthetic-biomimesis-lab.md",
            "integrations/ace_step/client.py",
            "shared/neuro_symbolic_poetry.py",
        ],
        "seed_prototypes": [],
    },
    {
        "id": "super_epic_federated_cognitive_os_v3",
        "title": "Super-Epic v3 — Federated Cognitive OS (Idempotent Bus + CRDT Heuristic Gossip + Fail-Safe Bridge + Eval Harness)",
        "goal": (
            "Trasformare i moduli bio-cognitivi di Super-Epic v2 in un layer distribuito federato "
            "pronto per Mac + ASUS + OMEN: bus idempotente tipizzato, gossip CRDT delle euristiche, "
            "bridge fail-safe con quarantena e harness di evaluation riproducibile."
        ),
        "phases": SUPER_EPIC_V3_PHASES,
        "repo_context_files": [
            "shared/cp_failover.py",
        ],
        "seed_prototypes": [],
    },
    {
        "id": "super_epic_self_evolving_swarm_v2",
        "title": "Super-Epic v2 — Self-Evolving Active-Inference Swarm (Pressure-Field + SAGE ExpGraph + WorldEvolver + SuperBrain)",
        "goal": (
            "Portare HyperSpace al livello successivo integrando i 4 filoni frontier arXiv 2025-2026 "
            "(O(1) Pressure-Field & Bayesian EFE, Decoupled SAGE/ExpGraph Memory, WorldEvolver Dream Consolidation "
            "con quarantena poisoned-paths, e SuperBrain Evolutionary Heuristic Exchange) sopra i moduli verificati di HyperSpace."
        ),
        "phases": SUPER_EPIC_V2_PHASES,
        "repo_context_files": [
            "shared/cp_failover.py",
        ],
        "seed_prototypes": [],
    },
    {
        "id": "grand_unified_biocognitive_mesh",
        "title": "Grand Unified Bio-Cognitive Mesh (Physarum + Epigenetic Trimodal Memory + JEPA System-1 + Aleksander System-2 + WAL)",
        "goal": (
            "Unificare in un solo package coerente a 8 layer tutti i filoni di ricerca di HyperSpace AGI 1.05 "
            "attraverso il principio comune della minimizzazione della Sorpresa / Energia Libera Variazionale (Active Inference) "
            "e dell'ordine causale UTC-safe: Physarum/Stigmergia/Quorum, Memoria Tri-Modale Epigenetica, System-1 JEPA Safety Gate, "
            "System-2 Aleksander Metacognitive Governor e Orchestratore Chiuso WAL Idempotente."
        ),
        "phases": GRAND_UNIFIED_PHASES,
        "repo_context_files": [
            "shared/cp_failover.py",
            "shared/causal_memory_graph.py",
        ],
        "seed_prototypes": [],
    },
    {
        "id": "mesh_stigmergic_router",
        "title": "Mesh Stigmergic Router (VRAM + Latenza + VectorClock + Failover)",
        "goal": (
            "Fondere il coordinamento stigmergico multi-nodo (VectorClock causale, PheromoneTrace "
            "con decay UTC-safe e quorum) con lo scoring single-pass VRAM+latenza e il failover "
            "multi-Control Plane, producendo un package integrabile con control-plane/cp/mesh.py "
            "e shared/cp_failover.py."
        ),
        "repo_context_files": [
            "control-plane/cp/mesh.py",
            "shared/cp_failover.py",
        ],
        "seed_prototypes": [
            "data/research/prototypes/proto_swarm_emergence_1797506342.py",
            "data/research/prototypes/proto_fast_decision_models_1797506945.py",
        ],
    },
    {
        "id": "epigenetic_causal_memory",
        "title": "Epigenetic Causal Memory (Hermes + CausalGraph + Lineage)",
        "goal": (
            "Fondere SwarmEpigeneticCausalBridge e CausalEpisodicGraph sopra shared/causal_memory_graph.py "
            "e shared/hermes_memory.py, creando un package con marcatori epigenetici di rinforzo/decadimento, "
            "query di genealogia (lineage) anti-ciclo, pruning controllato e bridge compatibile con Hermes."
        ),
        "repo_context_files": [
            "shared/causal_memory_graph.py",
            "shared/hermes_memory.py",
        ],
        "seed_prototypes": [
            "data/research/prototypes/proto_symbolic_causal_mesh_1797508611.py",
            "data/research/prototypes/proto_symbolic_causal_mesh_1797508061.py",
        ],
    },
]

_FILE_BLOCK_RE = re.compile(
    r"===\s*FILE\s*:\s*([A-Za-z0-9_.-]+\.py)\s*===\s*(?:```(?:python)?\s*\n)?(.*?)(?:\n```)?(?=\n===\s*FILE\s*:|\Z)",
    re.DOTALL | re.IGNORECASE,
)
_FENCED_PY_RE = re.compile(r"```(?:python)?\s*\n(.*?)```", re.DOTALL | re.IGNORECASE)
_SAFE_FILENAME_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9_]{1,48}\.py$")


def discover_best_prototypes(
    pillar_ids: List[str],
    prototypes_dir: Optional[Path] = None,
    max_per_pillar: int = 1,
) -> List[Path]:
    """Auto-seleziona i migliori prototipi AST-validi in data/research/prototypes/ per i pilastri richiesti."""
    pdir = Path(prototypes_dir) if prototypes_dir else PROTOTYPES_DIR
    if not pdir.exists():
        return []
    selected: List[Path] = []
    seen: Set[Path] = set()
    for pid in pillar_ids:
        matches = sorted(pdir.glob(f"proto_{pid}_*.py"), key=lambda p: p.stat().st_mtime, reverse=True)[:20]
        scored: List[Tuple[int, Path]] = []
        for cand in matches:
            try:
                txt = cand.read_text(encoding="utf-8", errors="ignore")
                tree = ast.parse(txt)
            except Exception:
                continue
            pub_classes = [n.name for n in tree.body if isinstance(n, ast.ClassDef) and not n.name.startswith("Test")]
            if not pub_classes:
                continue
            nodes = sum(1 for _ in ast.walk(tree))
            has_tests = any(isinstance(n, ast.ClassDef) and n.name.startswith("Test") for n in tree.body)
            score = nodes + (250 if has_tests else 0)
            if nodes >= 200:
                scored.append((score, cand))
        scored.sort(key=lambda x: -x[0])
        for _, best_path in scored[:max_per_pillar]:
            if best_path not in seen:
                seen.add(best_path)
                selected.append(best_path)
    return selected


def summarize_python_api(code: str, max_chars: int = 4500) -> str:
    """Estrae firme esatte di classi, campi dataclass, metodi e funzioni pubbliche via AST.

    Permette alle fasi avanzate (es. Layer 6-8) di conoscere con precisione 100% tutte le API
    dei layer precedenti in ~1.5-3 KB per file invece di iniettare decine di KB di corpi interni.
    """
    if len(code) <= max_chars:
        return code
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return code[:max_chars] + "\n# ... [truncated] ...\n"

    lines: List[str] = ["# [API Signature Digest — exact classes, fields, and method signatures]"]
    mod_doc = ast.get_docstring(tree)
    if mod_doc:
        lines.append(f'"""{mod_doc.splitlines()[0][:140]}"""')

    for node in tree.body:
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            seg = ast.get_source_segment(code, node)
            if seg and len(seg) <= 160:
                lines.append(seg)
        elif isinstance(node, ast.FunctionDef) and not node.name.startswith("_"):
            args_src = ast.unparse(node.args) if hasattr(ast, "unparse") else "..."
            ret_src = f" -> {ast.unparse(node.returns)}" if getattr(node, "returns", None) and hasattr(ast, "unparse") else ""
            lines.append(f"def {node.name}({args_src}){ret_src}: ...")
        elif isinstance(node, ast.ClassDef):
            bases = ", ".join(ast.unparse(b) for b in node.bases) if node.bases and hasattr(ast, "unparse") else ""
            decs = [f"@{ast.unparse(d)}" for d in node.decorator_list] if hasattr(ast, "unparse") else []
            lines.extend(decs)
            lines.append(f"class {node.name}({bases}):" if bases else f"class {node.name}:")
            cdoc = ast.get_docstring(node)
            if cdoc:
                lines.append(f'    """{cdoc.splitlines()[0][:140]}"""')
            body_added = False
            for item in node.body:
                if isinstance(item, ast.AnnAssign):
                    seg = ast.get_source_segment(code, item)
                    if seg:
                        lines.append(f"    {seg.strip()}")
                        body_added = True
                elif isinstance(item, ast.Assign):
                    seg = ast.get_source_segment(code, item)
                    if seg and len(seg) <= 120:
                        lines.append(f"    {seg.strip()}")
                        body_added = True
                elif isinstance(item, ast.FunctionDef) and (item.name == "__init__" or not item.name.startswith("_")):
                    for d in getattr(item, "decorator_list", ()):
                        if hasattr(ast, "unparse"):
                            lines.append(f"    @{ast.unparse(d)}")
                    args_src = ast.unparse(item.args) if hasattr(ast, "unparse") else "self, ..."
                    ret_src = f" -> {ast.unparse(item.returns)}" if getattr(item, "returns", None) and hasattr(ast, "unparse") else ""
                    lines.append(f"    def {item.name}({args_src}){ret_src}: ...")
                    body_added = True
            if not body_added:
                lines.append("    pass")
            lines.append("")

    digest = "\n".join(lines)
    return digest[:max_chars]


def parse_multifile_response(text: str, default_filename: str = "module.py") -> Dict[str, str]:
    """Estrae blocchi ``=== FILE: nome.py ===`` (o fallback a singolo blocco ```python```)."""
    raw = str(text or "")
    files: Dict[str, str] = {}
    for match in _FILE_BLOCK_RE.finditer(raw):
        fname = Path(match.group(1).strip()).name
        body = match.group(2).strip()
        if _SAFE_FILENAME_RE.match(fname) and body:
            body = re.sub(r"\n```\s*$", "", body).strip()
            # Normalizza eventuali trattini Unicode non-breaking (U+2011) che causano SyntaxError fuori dalle stringhe
            body = body.replace("\u2011", "-")
            files[fname] = body
    if files:
        return files

    fenced = _FENCED_PY_RE.findall(raw)
    if fenced:
        longest = max(fenced, key=len).strip().replace("\u2011", "-")
        if longest and _SAFE_FILENAME_RE.match(default_filename):
            return {default_filename: longest}
    return {}


def _validate_epic_file(filename: str, code: str, *, is_test: bool = False) -> Optional[str]:
    """Valida sintassi AST e cancelli di sicurezza su un file dell'Epic."""
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return f"SyntaxError in {filename}: {exc}"
    min_nodes = 20 if is_test else 40
    from shared.prototype_gates import DENY_CALLS, DENY_MODULES, DENY_OS_ATTRS

    node_count = sum(1 for _ in ast.walk(tree))
    if node_count < min_nodes:
        return f"{filename} troppo piccolo ({node_count} nodi < {min_nodes})"

    for node in ast.walk(tree):
        mods: List[str] = []
        if isinstance(node, ast.Import):
            mods = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            mods = [node.module or ""]
        for m in mods:
            root = m.split(".")[0]
            if m in DENY_MODULES or root in DENY_MODULES:
                return f"import vietato in {filename}: {m}"
        if isinstance(node, ast.Call):
            f = node.func
            if isinstance(f, ast.Name) and f.id in DENY_CALLS:
                return f"chiamata vietata in {filename}: {f.id}()"
            if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name):
                if f.value.id == "os" and f.attr in DENY_OS_ATTRS:
                    return f"chiamata vietata in {filename}: os.{f.attr}()"
    return None


def _run_epic_tests(epic_dir: Path, timeout_s: int = 60) -> Dict[str, Any]:
    """Esegue tutti i test_*.py dentro la cartella dell'Epic in sottoprocesso isolato."""
    test_files = sorted(epic_dir.glob("test_*.py"))
    if not test_files:
        return {"ok": False, "passed": 0, "failed": 0, "output": "nessun file test_*.py presente"}

    env = {
        **os.environ,
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONPATH": f"{epic_dir}{os.pathsep}{ROOT}{os.pathsep}{os.environ.get('PYTHONPATH', '')}",
    }
    cmd = [sys.executable, "-m", "pytest", *[str(f) for f in test_files], "-q", "-p", "no:cacheprovider", "--tb=short"]
    try:
        proc = subprocess.run(cmd, cwd=str(epic_dir), env=env, capture_output=True, text=True, timeout=timeout_s)
        out = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()
        m_pass = re.search(r"(\d+)\s+passed", out)
        m_fail = re.search(r"(\d+)\s+failed", out)
        m_err = re.search(r"(\d+)\s+error", out)
        passed = int(m_pass.group(1)) if m_pass else 0
        failed = (int(m_fail.group(1)) if m_fail else 0) + (int(m_err.group(1)) if m_err else 0)
        if proc.returncode != 0 and failed == 0:
            failed = 1
        return {
            "ok": proc.returncode == 0 and passed > 0,
            "passed": passed,
            "failed": failed,
            "returncode": proc.returncode,
            "output": out[-3500:],
        }
    except subprocess.TimeoutExpired:
        return {"ok": False, "passed": 0, "failed": 1, "output": f"pytest timeout ({timeout_s}s)"}
    except Exception as exc:
        return {"ok": False, "passed": 0, "failed": 1, "output": str(exc)}


def _snapshot_epic_files(epic_dir: Path) -> Dict[str, str]:
    return {
        p.name: p.read_text(encoding="utf-8", errors="ignore")
        for p in epic_dir.glob("*.py")
        if p.name != "__init__.py"
    }


def _restore_epic_files(epic_dir: Path, snapshot: Dict[str, str]) -> None:
    for p in list(epic_dir.glob("*.py")):
        if p.name == "__init__.py":
            continue
        if p.name not in snapshot:
            p.unlink(missing_ok=True)
    for fname, content in snapshot.items():
        (epic_dir / fname).write_text(content, encoding="utf-8")


class EpicResearchEngine:
    """Orchestratore di Epic e Mega-Epic multi-ciclo con composizione prototipi e Red-Team ASUS ↔ OMEN."""

    def __init__(
        self,
        epics_dir: Optional[Path] = None,
        backlog: Optional[List[Dict[str, Any]]] = None,
        history_log: Optional[Path] = None,
        prototypes_dir: Optional[Path] = None,
    ) -> None:
        self.epics_dir = Path(epics_dir) if epics_dir else EPICS_DIR
        self.epics_dir.mkdir(parents=True, exist_ok=True)
        self.backlog = backlog if backlog is not None else EPIC_BACKLOG
        self.history_log = Path(history_log) if history_log else EPIC_HISTORY_LOG
        self.prototypes_dir = Path(prototypes_dir) if prototypes_dir else PROTOTYPES_DIR

    @staticmethod
    def _phases_for(epic: Dict[str, Any]) -> List[Dict[str, Any]]:
        return list(epic.get("phases") or EPIC_PHASES)

    def _state_path(self, epic_id: str) -> Path:
        return self.epics_dir / epic_id / "epic_state.json"

    def load_epic_state(self, epic_id: str) -> Dict[str, Any]:
        p = self._state_path(epic_id)
        if p.exists():
            try:
                return json.loads(p.read_text(encoding="utf-8"))
            except Exception:
                pass
        return {
            "epic_id": epic_id,
            "phase_index": 0,
            "completed": False,
            "iterations": 0,
            "last_test_passed": 0,
            "redteam_bugs_caught": 0,
            "redteam_bugs_fixed": 0,
            "intracyle_repairs": 0,
            "updated_at": None,
        }

    def save_epic_state(self, epic_id: str, state: Dict[str, Any]) -> None:
        epic_dir = self.epics_dir / epic_id
        epic_dir.mkdir(parents=True, exist_ok=True)
        state["updated_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
        self._state_path(epic_id).write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")

    def pick_next_epic(self, epic_id: Optional[str] = None) -> Tuple[Dict[str, Any], Dict[str, Any]]:
        """Sceglie l'Epic richiesto o il primo attivo non completato (dando priorità ai Mega-Epic attivi)."""
        if epic_id:
            for item in self.backlog:
                if item["id"] == epic_id:
                    return item, self.load_epic_state(item["id"])
        candidates = []
        for idx, item in enumerate(self.backlog):
            st = self.load_epic_state(item["id"])
            if not st.get("completed"):
                # Ordina per priorità di backlog (idx) a parità, avanzando con continuità l'Epic in corso
                candidates.append((idx, int(st.get("iterations", 0)), item, st))
        if candidates:
            candidates.sort(key=lambda x: (x[0], x[1]))
            return candidates[0][2], candidates[0][3]
        first = self.backlog[0]
        phases = self._phases_for(first)
        st = self.load_epic_state(first["id"])
        st["completed"] = False
        st["phase_index"] = len(phases) - 1
        return first, st

    def _collect_context_block(
        self,
        epic: Dict[str, Any],
        phase: Dict[str, Any],
        epic_dir: Path,
    ) -> str:
        """Costruisce il blocco di contesto ad alta densità per la fase corrente:
        1. Moduli di produzione già presenti nell'Epic (interi se piccoli, API digest esatto se grandi).
        2. Prototipi top auto-scoperti per i pilastri della fase corrente + seed specifici della fase.
        3. File reali del repository HyperSpace.
        """
        parts: List[str] = []
        budget = MAX_TOTAL_CONTEXT_CHARS

        def _append_chunk(label: str, code_text: str) -> None:
            nonlocal budget
            if budget <= 800 or not code_text.strip():
                return
            chunk = f"--- {label} ---\n```python\n{code_text}\n```\n"
            if len(chunk) > budget:
                chunk = chunk[:budget]
            parts.append(chunk)
            budget -= len(chunk)

        # 1. Moduli di produzione già consolidati nell'Epic (escludiamo i test vecchi dal prompt per risparmiare token preziosi!)
        existing_prod = sorted(
            p for p in epic_dir.glob("*.py")
            if p.name != "__init__.py" and not p.name.startswith("test_")
        )
        for existing in existing_prod:
            raw = existing.read_text(encoding="utf-8", errors="ignore")
            # Se ci sono molti moduli nell'Epic (>3), riassumiamo in API signature digest quelli oltre i 5.5 KB
            cap = 5_500 if len(existing_prod) >= 3 else MAX_CONTEXT_FILE_CHARS
            formatted = summarize_python_api(raw, max_chars=cap)
            _append_chunk(f"EPIC_EXISTING_MODULE:{existing.name} (DO NOT BREAK ITS PUBLIC API)", formatted)

        # 2. Seed espliciti della fase + auto-discovery dei migliori prototipi dai pilastri della fase
        phase_seeds: List[Path] = []
        for rel in phase.get("seed_files") or []:
            p = ROOT / rel
            if p.exists():
                phase_seeds.append(p)
        for rel in epic.get("seed_prototypes") or []:
            p = ROOT / rel
            if p.exists() and p not in phase_seeds:
                phase_seeds.append(p)
        discovered = discover_best_prototypes(
            list(phase.get("pillars") or []),
            prototypes_dir=self.prototypes_dir,
            max_per_pillar=1,
        )
        for dp in discovered:
            if dp not in phase_seeds:
                phase_seeds.append(dp)

        for sp in phase_seeds:
            raw = sp.read_text(encoding="utf-8", errors="ignore")
            formatted = summarize_python_api(raw, max_chars=5_000)
            _append_chunk(f"SEED_REFERENCE:{sp.name}", formatted)

        # 3. File reali del repository
        for rel in epic.get("repo_context_files") or []:
            rp = ROOT / rel
            if rp.exists():
                raw = rp.read_text(encoding="utf-8", errors="ignore")
                formatted = summarize_python_api(raw, max_chars=4_500)
                _append_chunk(f"REPO_REAL:{rel}", formatted)

        return "\n".join(parts)

    def _build_phase_prompt(
        self,
        epic: Dict[str, Any],
        phase: Dict[str, Any],
        phase_idx: int,
        total_phases: int,
        epic_dir: Path,
        last_failure_output: str = "",
    ) -> str:
        ctx = self._collect_context_block(epic, phase, epic_dir)
        retry_block = ""
        if last_failure_output.strip():
            retry_block = (
                "\nERRORE DEL TENTATIVO PRECEDENTE SU QUESTA FASE "
                "(CORREGGI QUESTO DIFETTO MIRATO RISPETTANDO LE FIRME ESATTE DEI MODULI ESISTENTI):\n"
                f"```\n{last_failure_output[-2200:]}\n```\n"
            )
        return (
            f"Sei il Principal Systems & Bio-Cognitive Architect di HyperSpace AGI 1.05.\n"
            f"EPIC: {epic['title']} ({epic['id']})\n"
            f"OBIETTIVO GLOBALE: {epic['goal']}\n\n"
            f"FASE CORRENTE ({phase_idx + 1}/{total_phases}): {phase['title']} ({phase['id']})\n"
            f"CONSEGNA:\n{phase['instructions']}\n"
            f"{retry_block}\n"
            "VINCOLI INGEGNERISTICI OBBLIGATORI:\n"
            "- Solo Python stdlib (VIETATI subprocess/socket/http/urllib/eval/exec/os.system/pickle/shutil) + import diretti "
            "dei moduli già presenti nella cartella dell'Epic (es. `from unified_contracts import ...`).\n"
            "- Usa ESATTAMENTE i nomi di classi, campi e argomenti mostrati in `EPIC_EXISTING_MODULE`: non inventare metodi o attributi non presenti!\n"
            "- NON riscrivere né modificare i file delle fasi precedenti già verdi salvo che sia strettamente richiesto per correggere un bug.\n"
            "- Niente stub giocattolo, niente `time.monotonic()` confrontato tra nodi remoti (usa `time.time()` UTC o clock logici), "
            "e metti sempre limiti (`maxlen`/cap) alle strutture accumulative.\n"
            "- Tutti i test devono essere deterministici, veloci (<2s) con `unittest.TestCase` e asserzioni sui valori reali.\n"
            "- Rispondi ESCLUSIVAMENTE con i file richiesti per questa fase nel formato esatto:\n"
            "=== FILE: nome_file.py ===\n"
            "```python\n"
            "<codice completo del file>\n"
            "```\n\n"
            f"CONTESTO MODULI ESISTENTI, SEED PROTOTYPES E REPOSITORY:\n{ctx}\n"
        )

    def _build_redteam_prompt(self, epic: Dict[str, Any], phase: Dict[str, Any], epic_dir: Path) -> str:
        code_chunks = []
        for py in sorted(epic_dir.glob("*.py")):
            if py.name == "__init__.py" or py.name.startswith("test_"):
                continue
            txt = summarize_python_api(py.read_text(encoding="utf-8", errors="ignore"), max_chars=6_500)
            code_chunks.append(f"=== MODULE: {py.name} ===\n```python\n{txt}\n```")
        redteam_fname = f"test_redteam_{phase['id']}.py"
        return (
            f"Sei il Red-Team Reviewer indipendente di HyperSpace AGI 1.05 (NON hai scritto questo codice).\n"
            f"EPIC: {epic['title']} — Fase: {phase['title']}\n\n"
            "Analizza le firme e i moduli dell'Epic qui sotto e scrivi UN file di test avversariali cross-layer "
            f"`{redteam_fname}` con 3-5 test `unittest.TestCase` mirati a trovare difetti REALI:\n"
            "- race condition / concorrenza multi-thread,\n"
            "- interazioni cross-layer (es. memoria piena, cicli causali, energie NaN/negative, nodi tutti DOWN, replay idempotente),\n"
            "- verifica che i limiti di memoria (`maxlen`/cap) reggano sotto raffica di eventi.\n"
            "IMPORTANTE: invoca ESATTAMENTE e SOLO le classi, i metodi e le firme reali mostrate sotto (non inventare metodi o argomenti!).\n"
            f"Rispondi ESCLUSIVAMENTE con:\n=== FILE: {redteam_fname} ===\n```python\n<codice>\n```\n\n"
            + "\n\n".join(code_chunks)
        )

    def _build_repair_prompt(
        self,
        epic: Dict[str, Any],
        phase: Dict[str, Any],
        epic_dir: Path,
        failure_output: str,
        focus_files: List[str],
    ) -> str:
        code_chunks = []
        focus_set = set(focus_files)
        for py in sorted(epic_dir.glob("*.py")):
            if py.name == "__init__.py":
                continue
            raw = py.read_text(encoding="utf-8", errors="ignore")
            if py.name in focus_set or not py.name.startswith("test_"):
                txt = raw[:MAX_CONTEXT_FILE_CHARS]
            else:
                continue
            code_chunks.append(f"=== FILE: {py.name} ===\n```python\n{txt}\n```")
        return (
            f"I test dell'Epic `{epic['id']}` (fase `{phase['id']}`) sono FALLITI.\n"
            f"File coinvolti in questa fase: {focus_files}\n\n"
            f"OUTPUT PYTEST FALLITO:\n```\n{failure_output[-2600:]}\n```\n\n"
            "Correggi i file difettosi (senza rompere i moduli delle fasi precedenti!). "
            "Rispondi ESCLUSIVAMENTE con i file modificati completi nel formato:\n"
            "=== FILE: nome_file.py ===\n```python\n<codice completo>\n```\n\n"
            + "\n\n".join(code_chunks)
        )

    def _write_validated_files(
        self,
        epic_dir: Path,
        files: Dict[str, str],
        *,
        allowed_prefix: Optional[str] = None,
    ) -> Tuple[List[str], List[str]]:
        written: List[str] = []
        errors: List[str] = []
        for fname, code in files.items():
            if allowed_prefix and not fname.startswith(allowed_prefix):
                continue
            is_test = fname.startswith("test_")
            err = _validate_epic_file(fname, code, is_test=is_test)
            if err:
                errors.append(err)
                continue
            header = "# SPDX-License-Identifier: Apache-2.0\n"
            full_code = code if "SPDX-License-Identifier" in code[:200] else (header + code + "\n")
            (epic_dir / fname).write_text(full_code, encoding="utf-8")
            written.append(fname)
        return written, errors

    def execute_next_epic_step(
        self,
        *,
        primary_executor_fn: Callable[..., Dict[str, Any]],
        reviewer_executor_fn: Optional[Callable[..., Dict[str, Any]]] = None,
        epic_id: Optional[str] = None,
        log_fn: Optional[Callable[[str], None]] = None,
        redteam_mode: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Esegue una fase dell'Epic con snapshot anti-regressione, self-repair intra-ciclo e Red-Team mirato."""
        def _emit(msg: str) -> None:
            if log_fn:
                try:
                    log_fn(msg)
                except Exception:
                    pass

        t0 = time.perf_counter()
        epic, state = self.pick_next_epic(epic_id=epic_id)
        phases = self._phases_for(epic)
        phase_idx = min(int(state.get("phase_index", 0)), len(phases) - 1)
        phase = phases[phase_idx]
        epic_dir = self.epics_dir / epic["id"]
        epic_dir.mkdir(parents=True, exist_ok=True)
        init_file = epic_dir / "__init__.py"
        if not init_file.exists():
            init_file.write_text("# SPDX-License-Identifier: Apache-2.0\n", encoding="utf-8")

        # Snapshot atomico dei file già verdi prima di iniziare la nuova fase
        pre_snapshot = _snapshot_epic_files(epic_dir)
        pre_tests_ok = _run_epic_tests(epic_dir)["ok"] if any(k.startswith("test_") for k in pre_snapshot) else False
        existing_files = sorted(pre_snapshot.keys())

        # 1. Generazione / estensione su motore primario (ASUS 256k)
        prompt = self._build_phase_prompt(
            epic,
            phase,
            phase_idx,
            len(phases),
            epic_dir,
            last_failure_output=str(state.get("last_failure_output") or ""),
        )
        _emit(
            f"[1/4] Epic `{epic['id']}` fase {phase_idx + 1}/{len(phases)} (`{phase['id']}`): "
            f"prompt={len(prompt)} chars, file_esistenti={existing_files or 'nessuno'}"
        )
        gen_timeout = int(os.getenv("HYPERSPACE_EPIC_TIMEOUT_S", "600"))
        rt_timeout = int(os.getenv("HYPERSPACE_EPIC_REDTEAM_TIMEOUT_S", "450"))
        rt_mode = (
            redteam_mode
            or os.getenv("HYPERSPACE_EPIC_REDTEAM_MODE", "final_only")
        ).strip().lower()
        t_gen = time.perf_counter()
        gen_res = primary_executor_fn(prompt, model="qwen4-35b", timeout=gen_timeout)
        if gen_res.get("status") != "ok":
            _emit(f"[2/4] Generazione fallita in {round(time.perf_counter() - t_gen, 1)}s: {gen_res.get('error')}")
            state["iterations"] = int(state.get("iterations", 0)) + 1
            self.save_epic_state(epic["id"], state)
            return {
                "status": "error",
                "epic_id": epic["id"],
                "phase": phase["id"],
                "error": gen_res.get("error", "primary_executor_failed"),
                "elapsed_s": round(time.perf_counter() - t0, 2),
            }

        default_fname = "contracts.py" if phase_idx == 0 else f"{phase['id']}.py"
        parsed_files = parse_multifile_response(gen_res.get("response", ""), default_filename=default_fname)
        written, val_errors = self._write_validated_files(epic_dir, parsed_files)
        _emit(
            f"[2/4] Generazione OK in {round(time.perf_counter() - t_gen, 1)}s "
            f"(tok/s={gen_res.get('tok_s', 0)}): scritti={written}, errori_gate={val_errors or 'nessuno'}"
        )
        base_tests = _run_epic_tests(epic_dir)

        # 1b. Self-Repair Intra-Ciclo immediato se pytest base fallisce!
        intracyle_repaired = False
        if not base_tests["ok"] and written:
            tail_err = " | ".join(
                ln.strip() for ln in str(base_tests.get("output", "")).splitlines()[-4:] if ln.strip()
            )[:240]
            _emit(
                f"[3/4] Pytest base FALLITO ({base_tests['passed']} passed, {base_tests['failed']} failed): {tail_err} "
                "-> avvio self-repair immediato su ASUS..."
            )
            rep_prompt = self._build_repair_prompt(epic, phase, epic_dir, base_tests["output"], written)
            t_rep = time.perf_counter()
            rep_res = primary_executor_fn(rep_prompt, model="qwen4-35b", timeout=gen_timeout)
            if rep_res.get("status") == "ok":
                rep_files = parse_multifile_response(rep_res.get("response", ""), default_filename=default_fname)
                rep_written, _ = self._write_validated_files(epic_dir, rep_files)
                for fn in rep_written:
                    if fn not in written:
                        written.append(fn)
                base_tests = _run_epic_tests(epic_dir)
                if base_tests["ok"]:
                    intracyle_repaired = True
                    state["intracyle_repairs"] = int(state.get("intracyle_repairs", 0)) + 1
                    _emit(
                        f"[3/4] Self-repair ASUS riuscito in {round(time.perf_counter() - t_rep, 1)}s! "
                        f"Pytest VERDE ({base_tests['passed']} passed)."
                    )

        rolled_back = False
        if base_tests["ok"]:
            if not intracyle_repaired:
                _emit(f"[3/4] Pytest base VERDE al primo colpo: {base_tests['passed']} passed, 0 failed.")
        else:
            tail_err = " | ".join(
                ln.strip() for ln in str(base_tests.get("output", "")).splitlines()[-4:] if ln.strip()
            )[:260]
            _emit(f"[3/4] Pytest ancora rosso dopo repair ({base_tests['passed']}/{base_tests['failed']}): {tail_err}")
            # Protezione anti-regressione: se avevamo fasi precedenti già verdi, ripristiniamo lo snapshot pulito!
            if pre_tests_ok and pre_snapshot:
                failed_output_copy = str(base_tests.get("output") or "")
                _restore_epic_files(epic_dir, pre_snapshot)
                rolled_back = True
                base_tests["output"] = failed_output_copy
                _emit("[3/4] Rollback atomico applicato: fasi precedenti preservate 100% verdi.")

        # 2. Ping-Pong Avversariale con OMEN: in modalita' default `final_only` gira
        # solo sull'ultima fase (quando il package e' completo) per risparmiare round
        # senza perdere controllo cross-layer.
        is_final_phase = (phase_idx + 1 >= len(phases))
        run_redteam = (
            rt_mode == "always"
            or (rt_mode == "final_only" and is_final_phase)
        )
        redteam_info: Dict[str, Any] = {
            "executed": False,
            "mode": rt_mode,
            "skipped_intermediate": bool(
                reviewer_executor_fn is not None and not run_redteam and rt_mode == "final_only"
            ),
        }
        if base_tests["ok"] and written and not val_errors and reviewer_executor_fn is not None and run_redteam:
            post_base_snapshot = _snapshot_epic_files(epic_dir)
            rt_fname = f"test_redteam_{phase['id']}.py"
            rt_prompt = self._build_redteam_prompt(epic, phase, epic_dir)
            _emit(f"[4/4] Avvio Red-Team avversariale su OMEN ({rt_fname}, prompt={len(rt_prompt)} chars)...")
            rt_res = reviewer_executor_fn(rt_prompt, model="qwen4-35b", timeout=rt_timeout)
            if rt_res.get("status") == "ok":
                rt_files = parse_multifile_response(rt_res.get("response", ""), default_filename=rt_fname)
                rt_written, rt_errs = self._write_validated_files(epic_dir, rt_files, allowed_prefix="test_redteam_")
                if rt_written:
                    redteam_info["executed"] = True
                    redteam_info["file"] = rt_written[0]
                    rt_run = _run_epic_tests(epic_dir)
                    redteam_info["initial_ok"] = rt_run["ok"]
                    if not rt_run["ok"]:
                        _emit(
                            f"[4/4] Red-Team OMEN ha esposto un difetto ({rt_run['passed']} passed, "
                            f"{rt_run['failed']} failed)! Avvio repair su ASUS..."
                        )
                        state["redteam_bugs_caught"] = int(state.get("redteam_bugs_caught", 0)) + 1
                        rep_prompt = self._build_repair_prompt(
                            epic, phase, epic_dir, rt_run["output"], written + rt_written
                        )
                        rep_res = primary_executor_fn(rep_prompt, model="qwen4-35b", timeout=gen_timeout)
                        if rep_res.get("status") == "ok":
                            rep_files = parse_multifile_response(rep_res.get("response", ""), default_filename=default_fname)
                            rep_written, _ = self._write_validated_files(epic_dir, rep_files)
                            redteam_info["repaired_files"] = rep_written
                        final_rt = _run_epic_tests(epic_dir)
                        redteam_info["repaired_ok"] = final_rt["ok"]
                        if final_rt["ok"]:
                            _emit(f"[4/4] Repair ASUS riuscito! Suite completa VERDE ({final_rt['passed']} passed).")
                            state["redteam_bugs_fixed"] = int(state.get("redteam_bugs_fixed", 0)) + 1
                            base_tests = final_rt
                        else:
                            _emit(
                                f"[4/4] Red-Team `{rt_written[0]}` non riparato: ripristino snapshot post-base verde."
                            )
                            _restore_epic_files(epic_dir, post_base_snapshot)
                            redteam_info["discarded_broken_redteam"] = True
                            base_tests = _run_epic_tests(epic_dir)
                    else:
                        _emit(f"[4/4] Red-Team OMEN superato al primo colpo ({rt_run['passed']} passed).")
                        base_tests = rt_run
                else:
                    _emit(f"[4/4] Red-Team OMEN senza file validi: {rt_errs}")
                    redteam_info["validation_errors"] = rt_errs
            else:
                _emit(f"[4/4] Red-Team OMEN saltato/errore: {rt_res.get('error')}")

        # 3. Aggiornamento stato dell'Epic
        state["iterations"] = int(state.get("iterations", 0)) + 1
        state["last_test_passed"] = int(base_tests.get("passed", 0))
        advanced = False
        if base_tests["ok"] and written and not rolled_back:
            state["last_failure_output"] = ""
            if phase_idx + 1 >= len(phases):
                state["completed"] = True
            else:
                state["phase_index"] = phase_idx + 1
                advanced = True
        else:
            state["last_failure_output"] = str(base_tests.get("output") or "")[-2200:]
        self.save_epic_state(epic["id"], state)

        record = {
            "status": "ok" if (base_tests["ok"] and not rolled_back) else "needs_retry",
            "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "epic_id": epic["id"],
            "epic_title": epic["title"],
            "phase": phase["id"],
            "phase_index": phase_idx,
            "total_phases": len(phases),
            "advanced": advanced,
            "completed": bool(state.get("completed")),
            "files_written": written,
            "intracyle_repaired": intracyle_repaired,
            "rolled_back": rolled_back,
            "validation_errors": val_errors,
            "tests_ok": base_tests["ok"] and not rolled_back,
            "tests_passed": base_tests["passed"],
            "tests_failed": base_tests["failed"],
            "redteam": redteam_info,
            "elapsed_s": round(time.perf_counter() - t0, 2),
        }
        try:
            self.history_log.parent.mkdir(parents=True, exist_ok=True)
            with open(self.history_log, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(record, ensure_ascii=False) + "\n")
        except OSError:
            pass
        return record
