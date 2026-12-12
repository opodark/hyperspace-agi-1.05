# SPDX-License-Identifier: Apache-2.0
# control-plane/cp/micelio.py
# IL MICELIO: LA RETE FISICA DELL'ORBIONE BIOMIMETICO, ALIMENTATA DAL BATTITO.
#
# `shared/mesh_bio_monitor.py` (promosso in produzione) definisce l'organo:
# `PhysarumNetwork` rinforza i condotti che scorrono e pota quelli lenti. Ma
# un organo senza nutrienti e' un ornamento: qui i nutrienti sono i battiti
# reali. Ogni ciclo del battito (`cp/battito.py`, 15s) produce una misura di
# vivibilita' per ogni nodo attivo; questo modulo la traduce in conduttivita'
# di arco, con le stesse soglie dell'organo (`PRUNING_LATENCY_MS`).
#
# Le fonti sono SOLO letture, perche' lo stato vivo ha un solo proprietario:
#   - chi c'è:      `cp.mesh._node_list()` (registro, mutato dal battito)
#   - quanto vive:  `cp.metriche.ultima_metrica()` (cache del poller metriche)
#   - la soglia:    costanti di `shared.mesh_bio_monitor` (l'organo decide)
# Nessuna scrittura su strutture altrui: l'unico stato nuovo e' la rete qui.
#
# Il filo e' lo stesso pattern di `metriche.py`: un thread demone che legge il
# registro, aggiorna la rete e lascia la snapshot pronta per `/metrics/micelio`
# (e per il poller di infra-ui). Il boot lo avvia con `micelio_loop` e lo
# registra con `monta(app, local_node_id=...)`, come gia' fa per le metriche.
#
# Nota di cablaggio: questo modulo NON si aggancia da solo. La riga di avvio
# (near `threading.Thread(target=_battito.heartbeat_loop...)` in main.py) e'
# proposta, non applicata: main.py e' in lavoro nell'utente.

import threading
import time
from datetime import datetime, timezone

from flask import Blueprint, jsonify

import cp.mesh as mesh
import cp.metriche as metriche
from shared.mesh_bio_monitor import (PRUNING_LATENCY_MS, BioMeshOrchestrator,
                                     PhysarumNetwork)

_bp = Blueprint("micelio", __name__)

# La rete e' l'organo: un solo orchestrator, protetto da lock perche' la
# snapshot viene letta dalle rotte mentre il filo la aggiorna.
_orchestrator = BioMeshOrchestrator()
_net: PhysarumNetwork = _orchestrator.physarum
_lock = threading.Lock()

# Snapshot pubblica: l'ultimo stato calcolato, gia' serializzabile. Vive qui
# (non nella rete) perche' `/metrics/micelio` non deve ricalcolare niente.
_state = {
    "running": False,
    "cycle": 0,
    "last_tick": None,
    "links": {},
    "mesh_entropy": 0.0,
    "active_nodes": 0,
}

# L'id del nodo locale: arriva da `monta` al boot (come in metriche.py) e
# serve a sapere quale arco e' il nostro. Definita qui perche' `tick` la legge.
_LOCAL_NODE_ID = ""

# Soglie di interpretazione, dichiarate qui perche' il payload le espone.
# `PRUNING_LATENCY_MS` (500) e' quella dell'organo: oltre, il condutto si
# atrofizza da solo. La soglia di "cristallizzazione" e' nostra: un arco
# stabile sopra questa latenza non e' piu' un candidate di routing serio.
_CRITICAL_LATENCY_MS = 250.0


def _short(nid: str) -> str:
    return (nid or "?")[:12]


def _read_live_samples():
    """Ultimo campione per nodo attivo, dal poller metriche (sola lettura).

    Restituisce {node_id: sample}. Un nodo senza campioni (mai pollato o
    irraggiungibile) non compare: il micelio non ha niente da dire su di lui,
    e il battito gia' lo ha marcato `unreachable` nel registro."""
    out = {}
    for n in mesh._node_list():
        nid = n.get("node_id", "")
        if not nid or n.get("status") != "active":
            continue
        s = metriche.ultima_metrica(nid)
        if isinstance(s, dict):
            out[nid] = s
    return out


def _latency_of(sample: dict):
    """Latenza in ms dell'ultimo campione, se c'e'. None se il nodo non la
    pubblica: un arco senza misura resta neutro (conduzione invariata)."""
    for key in ("latency_ms_ewma", "latency_ms", "ping_ms"):
        v = sample.get(key)
        if isinstance(v, (int, float)) and v >= 0:
            return float(v)
    return None


def _flow_of(latency_ms: float) -> float:
    """Flusso normalizzato: piu' il nodo risponde in fretta, piu' il condutto
    si nutre. 1.0 a 0 ms, 0.0 a `PRUNING_LATENCY_MS` e oltre."""
    if latency_ms is None:
        return 0.0
    f = 1.0 - (latency_ms / PRUNING_LATENCY_MS)
    return max(0.0, min(1.0, f))


def tick(samples: dict | None = None) -> dict:
    """Un giro del micelio sul registro vivo. Ritorna la snapshot.

    `samples` e' iniettabile per i test (stessa forma di `_read_live_samples`);
    in produzione il loop lo legge dal poller metriche. La semantica e' quella
    dell'organo: `update_flow` rinforza i condutti nutiti e atrofizza quelli
    lenti, e gli archi verso nodi non piu' attivi vengono rimossi: il micelio
    segue la mesh, non la memoria."""
    if samples is None:
        samples = _read_live_samples()

    local_id = _short(mesh._LOCAL_NODE_ID) if mesh._LOCAL_NODE_ID else _short(_LOCAL_NODE_ID)
    with _lock:
        for nid, sample in samples.items():
            sid = _short(nid)
            if not sid or sid == local_id:
                continue
            lat = _latency_of(sample)
            # `update_flow` dell'organo non crea archi: il primo contatto li
            # va seminati qui, con la conduzione neutra di partenza.
            if (local_id, sid) not in _net.links:
                _net.add_link(local_id, sid)
            # La latenza Misurata e' il nutrimento: l'organo rinforza chi
            # sta sotto la soglia di potatura e atrofizza chi sta sopra. Il
            # flow e' la stessa misura normalizzata, per i consumer che la
            # vogliono senza rifarsi i conti.
            flow = _flow_of(lat)
            _net.update_flow(local_id, sid, flow, lat if lat is not None else PRUNING_LATENCY_MS)
        # Chi non piu' attivo perde l'arco: la rete non porta memoria dei
        # morti. `prune` dell'organo pota per latenza/conduttivita'; l'assenza
        # dal registro la gestiamo qui, perche' e' una scelta di questo modulo.
        active_short = {_short(nid) for nid in samples}
        for (src, dst) in list(_net.links.keys()):
            if dst not in active_short:
                del _net._links[(src, dst)]
        _net.prune()
        entropy = _orchestrator.mesh_entropy()
        _state["cycle"] += 1
        _state["last_tick"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        _state["links"] = {
            f"{src}->{dst}": {
                "conductivity": round(lk.conductivity, 4),
                "latency_ms": round(lk.latency_ms, 1),
                "flow": round(lk.flow, 4),
            }
            for (src, dst), lk in _net.links.items()
        }
        _state["mesh_entropy"] = round(entropy, 4)
        _state["active_nodes"] = len(active_short)
        # `snapshot()` prende lo stesso `_lock`: qui si ritorna la copia grezza,
        # per non richieste il lock gia' detenuto da questo stesso giro (deadlock).
        return dict(_state)


def snapshot() -> dict:
    """Stato corrente del micelio, serializzabile (per la rotta e il poller)."""
    with _lock:
        return dict(_state)


def micelio_loop():
    """Il filo: un giro ogni `MICELIO_TICK_S` (default 20s, come il poller
    metriche). Il battito resta il metro; il micelio e' il suo riflesso."""
    _state["running"] = True
    interval = 20.0
    try:
        from cp.config import METRICS_POLL_INTERVAL_S
        interval = max(5.0, float(METRICS_POLL_INTERVAL_S))
    except Exception:
        pass
    time.sleep(5)
    while True:
        cycle_start = time.time()
        try:
            tick()
        except Exception:
            pass  # il battito e le metriche hanno il loro logging; qui basta non morire
        time.sleep(max(interval - (time.time() - cycle_start), 1))


def monta(app, *, local_node_id=None):
    """Registra `/metrics/micelio`. L'identita' del nodo locale arriva dal
    boot; senza, il micelio non sa quale arco e' il suo e resta neutro."""
    global _LOCAL_NODE_ID
    _LOCAL_NODE_ID = local_node_id if local_node_id is not None else ""
    app.register_blueprint(_bp)
    return app


@_bp.route('/metrics/micelio')
def get_micelio():
    """La snapshot del micelio: conduttivita' per arco, entropia della mesh,
    nodi attivi. Sola lettura; il calcolo avviene nel thread."""
    snap = snapshot()
    snap["local_node_id"] = _short(_LOCAL_NODE_ID)
    snap["pruning_latency_ms"] = PRUNING_LATENCY_MS
    snap["critical_latency_ms"] = _CRITICAL_LATENCY_MS
    return jsonify(snap)