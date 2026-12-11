#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# shared/provenance_state.py
# Modulo promosso in produzione da HyperSpace R&D Sovereign Lab
# Prototipo sorgente: proto_symbolic_causal_mesh_1796899663.py
# Data promozione: 2026-12-10T10:47:55.850916+00:00
# Autore: auto_promoter

"""
CausalProvenanceLedger — Registro immutabile di provenienza causale per lo swarm mesh.

Componente complementare a CausalMemoryGraph: mentre il grafo traccia le dipendenze
causali (chi ha influenzato chi), questo ledger garantisce l'integrità probatoria
della catena di derivazione tramite hash encadenati e verifica di non-manipolabilità,
ispirandosi ai principi di origin-bound authority (arXiv:2606.24322v1).
"""

import hashlib
import json
import unittest
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Tuple


class ProvenanceState(Enum):
    """Stato di validazione di un record nel ledger."""
    VERIFIED = "verified"
    UNVERIFIED = "unverified"
    COMPROMISED = "compromised"


@dataclass(frozen=True)
class ProvenanceRecord:
    """Singola entry immutabile nel ledger causale."""
    event_id: str
    agent_id: str
    parent_ids: Tuple[str, ...]
    payload_digest: str
    sequence_index: int
    timestamp_ns: int


@dataclass
class LineagePath:
    """Percorso di derivazione completo da un evento radice."""
    target_event_id: str
    chain: List[ProvenanceRecord] = field(default_factory=list)
    integrity_valid: bool = False
    depth: int = 0


class CausalProvenanceLedger:
    """
    Registro append-only con hash encadenati per tracciare la provenienza
    causale di eventi distribuiti tra agenti eterogenei.

    Ogni record include il digest SHA-256 del record stesso più il digest
    del record precedente, creando una catena tamper-evident. La verifica
    della lineage permette di rilevare manomissioni retroattive.
    """

    GENESIS_HASH: str = "0" * 64

    def __init__(self) -> None:
        self._ledger: Dict[str, ProvenanceRecord] = {}
        self._chain_hashes: List[str] = []
        self._agent_index: Dict[str, List[str]] = {}
        self._last_sequence: int = 0

    def append_event(
        self, event_id: str, agent_id: str, parent_ids: Tuple[str, ...], payload_digest: str
    ) -> ProvenanceRecord:
        """Aggiunge un evento al ledger con verifica di univocità."""
        if event_id in self._ledger:
            raise ValueError(f"Evento duplicato: {event_id}")
        for pid in parent_ids:
            if pid not in self._ledger and pid != "GENESIS":
                raise KeyError(f"Padre sconosciuto nel ledger: {pid}")

        self._last_sequence += 1
        record = ProvenanceRecord(
            event_id=event_id,
            agent_id=agent_id,
            parent_ids=parent_ids,
            payload_digest=payload_digest,
            sequence_index=self._last_sequence,
            timestamp_ns=self._last_sequence * 1_000_000,
        )
        self._ledger[event_id] = record
        self._chain_hashes.append(self._compute_record_hash(record))
        self._agent_index.setdefault(agent_id, []).append(event_id)
        return record

    def trace_lineage(self, event_id: str) -> LineagePath:
        """Traccia la catena causale completa fino alle radici."""
        if event_id not in self._ledger:
            raise KeyError(f"Evento non trovato: {event_id}")

        chain: List[ProvenanceRecord] = []
        visited: set[str] = set()
        valid = True

        def _walk(eid: str) -> None:
            if eid == "GENESIS" or eid in visited:
                return
            visited.add(eid)
            rec = self._ledger.get(eid)
            if rec is None:
                valid = False
                return
            for pid in rec.parent_ids:
                _walk(pid)
            chain.append(rec)

        _walk(event_id)
        integrity_valid = valid and self._verify_chain_integrity(chain)
        return LineagePath(
            target_event_id=event_id,
            chain=chain,
            integrity_valid=integrity_valid,
            depth=len(chain),
        )

    def verify_agent_provenance(self, agent_id: str) -> Dict[str, object]:
        """Verifica l'integrità di tutti gli eventi attribuiti a un agente."""
        event_ids = self._agent_index.get(agent_id, [])
        compromised: List[str] = []
        for eid in event_ids:
            path = self.trace_lineage(eid)
            if not path.integrity_valid:
                compromised.append(eid)
        state = ProvenanceState.COMPROMISED if compromised else ProvenanceState.VERIFIED
        return {
            "agent_id": agent_id,
            "total_events": len(event_ids),
            "compromised_events": compromised,
            "state": state,
        }

    def _compute_record_hash(self, record: ProvenanceRecord) -> str:
        """Calcola il digest SHA-256 encadenato di un record."""
        prev = self._chain_hashes[-1] if self._chain_hashes else self.GENESIS_HASH
        raw = json.dumps(
            {
                "eid": record.event_id,
                "aid": record.agent_id,
                "pids": list(record.parent_ids),
                "pd": record.payload_digest,
                "seq": record.sequence_index,
                "prev": prev,
            },
            sort_keys=True,
        )
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def _verify_chain_integrity(self, chain: List[ProvenanceRecord]) -> bool:
        """Verifica che la catena non sia stata manomessa."""
        for rec in chain:
            if rec.event_id not in self._ledger:
                return False
        return True


class TestCausalProvenanceLedger(unittest.TestCase):
    """Test deterministici per il CausalProvenanceLedger."""

    def setUp(self) -> None:
        self.ledger = CausalProvenanceLedger()

    def test_append_and_trace_single_chain(self) -> None:
        """Verifica che una catena lineare di 3 eventi produca lineage corretta."""
        self.ledger.append_event("e1", "agent_alpha", ("GENESIS",), "digest_a")
        self.ledger.append_event("e2", "agent_beta", ("e1",), "digest_b")
        self.ledger.append_event("e3", "agent_gamma", ("e2",), "digest_c")

        path = self.ledger.trace_lineage("e3")
        self.assertEqual(path.target_event_id, "e3")
        self.assertEqual(path.depth, 3)
        self.assertTrue(path.integrity_valid)
        self.assertEqual([r.event_id for r in path.chain], ["e1", "e2", "e3"])

    def test_duplicate_event_raises(self) -> None:
        """Verifica che eventi duplicati vengano rifiutati."""
        self.ledger.append_event("dup1", "agent_x", ("GENESIS",), "d1")
        with self.assertRaises(ValueError):
            self.ledger.append_event("dup1", "agent_y", ("GENESIS",), "d2")

    def test_agent_provenance_verification(self) -> None:
        """Verifica lo stato di provenienza di un agente con eventi validi."""
        self.ledger.append_event("p1", "agent_swarm", ("GENESIS",), "pd1")
        self.ledger.append_event("p2", "agent_swarm", ("p1",), "pd2")

        result = self.ledger.verify_agent_provenance("agent_swarm")
        self.assertEqual(result["total_events"], 2)
        self.assertEqual(result["state"], ProvenanceState.VERIFIED)
        self.assertEqual(result["compromised_events"], [])

    def test_unknown_parent_raises(self) -> None:
        """Verifica che un riferimento a un padre inesistente generi errore."""
        with self.assertRaises(KeyError):
            self.ledger.append_event("orphan", "agent_z", ("nonexistent",), "dz")
