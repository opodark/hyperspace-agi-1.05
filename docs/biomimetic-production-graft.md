# Operazione Bio-Graft — Sistema Nervoso Biomimetico in Produzione

Collega i moduli validati dall'**HyperSpace R&D Sovereign Lab** (`shared/`) al runtime operativo live (**Control Plane**, **Virtual Pool `00MESH`**, **Mission Control** e **Node**), sotto l'adapter unificato thread-safe `shared/bio_runtime.py`.

## Architettura dei due rami innestati

### Ramo A — Apparato Vascolare & Omeostasi (`00MESH` Control Plane)
- **Moduli R&D composti**:
  - `PhysarumMesh` / `PhysarumLink` (`shared/physarum_link.py`): conduttanza adattiva delle ife `cp -> node_id`, rinforzata dalle risposte rapide e potata sui link ad alta latenza o in errore.
  - `AdaptiveMeshCircuitBreaker` (`shared/adaptive_mesh_circuit_breaker.py`): isolamento fail-fast (`CLOSED -> OPEN -> HALF_OPEN`) sui guasti upstream (es. `502`/timeout di Strata), con riflesso di sopravvivenza che sonda il nodo fallito da più tempo se tutti i circuiti sono aperti.
  - `InferenceLatencyPIDController` (`shared/inference_latency_pid.py`): regolazione omeostatica attorno alla latenza target per attenuare l'affinità dei nodi sotto pressione prima della saturazione.
- **Punti di innesto**:
  - `control-plane/cp/mesh.py`: `_rank_candidate_nodes()`, arricchimento `bio_vascular` in `/mesh/nodes` e telemetria read-only `GET /mesh/biomimetics`.
  - `control-plane/cp/inferenza.py`: `_call_ollama_one()` misura latenza, `503 node_busy_timeout` ed errori `5xx` per aggiornare conduttanza, circuit breaker e PID.
  - `control-plane/cp/chat.py`: failover pre-header sugli stream SSE quando un nodo restituisce `5xx` e notifica di attività foreground.

### Ramo B — Metabolismo Simbiotico, Quorum Sensing & Work-Stealing (`Mission Control` & `Node`)
- **Moduli R&D composti**:
  - `SymbioticResourceThief` (`shared/thief_phase.py`): protocollo a tre fasi `Probe -> Lease -> Yield` con revoca automatica dei `ParasiticLease` su saturazione host o arrivo di traffico interattivo utente.
  - `QuorumSensor` (`shared/physarum_link.py`): gate batterico ad autoinduttori che autorizza i loop autonomi pesanti solo sopra la densità critica di capacità libera.
  - `WorkStealingDAGScheduler` (`shared/work_stealing_dag_scheduler.py`): ordinamento per fan-out DAG a valle e ribilanciamento work-stealing delle ondate `ready`.
- **Punti di innesto**:
  - `shared/mission_controller.py`: `_dispatch_wave()` acquisisce e rilascia (`finally`) i `ParasiticLease` per ogni ondata e pubblica `biomimetic_metabolism` in `status()`.
  - `control-plane/cp/mission.py`: `_mission_tick()` verifica il quorum batterico prima di avviare missioni autonome in background.
  - `node/main.py`: `_try_acquire_slot()` revoca immediatamente i lease background locali all'arrivo di richieste utente; `_acquire_idle_symbiotic()` protegge i cicli `Dream` ed espone `bio_metabolism` in `/status`.

### Ramo C — Plasticità Epigenetica & Sinaptica (`CausalMemoryGraph` + `Mission Control`)
- **Moduli R&D composti**:
  - `EpigeneticRegistry` (`shared/epigenetic_mark.py`): marcature `ACETYLATION` (su `pass`), `PHOSPHORYLATION` (su `retry`) e `METHYLATION` (su `fail`/`replan`). I nodi storici di `CausalMemoryGraph` non vengono mai cancellati.
  - `SynapticDecayScheduler` (`shared/synaptic_decay_scheduler.py`): rinforzo Hebbiano e decadimento esponenziale per epoca con protezione `HUB_PROTECTION_FLOOR` sui nodi critici (`goal:<mission_id>`).
  - `StigmergicMeshSwarm` (`shared/stigmergic_mesh_swarm.py`): tracce feromoniche `strategy_success` / `strategy_retry` / `strategy_failure` e consenso tramite `VectorClock`.
- **Punti di innesto**:
  - `shared/mission_controller.py`: `mark_hub()` in `_plan()`, `record_verdict()` in `_apply_result()`, `decay_epoch()` in `_finish_mission()`, `biomimetic_epigenetics` in `status()` ed `epigenetic_states` in `export_mission_causal_subgraph()`.
  - `control-plane/cp/mission.py`: inietta `planner_guidance()["hint"]` nel prompt del planner per privilegiare i pattern verificati acetilati ed evitare quelli silenziati per metilazione.

## Configurazione (variabili d'ambiente)

| Variabile | Default | Ruolo |
| --- | --- | --- |
| `HYPERSPACE_BIOMESH_ENABLED` | `true` | Interruttore generale (`false` ripristina il passthrough classico) |
| `BIOMESH_CB_FAIL_THRESHOLD` | `3` | Errori consecutivi prima dell'apertura `OPEN` del circuit breaker |
| `BIOMESH_CB_RECOVERY_S` | `15.0` | Secondi prima della sonda `HALF_OPEN` |
| `BIOMESH_TARGET_LATENCY_S` | `25.0` | Latenza target (secondi) del controller PID omeostatico |
| `BIOMESH_QUORUM_THRESHOLD` | `0.65` | Soglia di densità autoinduttori per il gate di quorum batterico |
| `BIOMESH_SYNAPTIC_DECAY_RATE` | `0.15` | Fattore di decadimento sinaptico per epoca di chiusura missione |

## Diagnostica sola-lettura

```bash
# Verifica live sul Control Plane (non stampa segreti o token)
python scripts/diagnostics/biomesh_health.py --base http://127.0.0.1:8085

# Collaudo offline dell'adapter BioRuntime
python scripts/diagnostics/biomesh_health.py --self-test --json
```
