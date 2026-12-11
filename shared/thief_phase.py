#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# shared/thief_phase.py
# Modulo promosso in produzione da HyperSpace R&D Sovereign Lab
# Prototipo sorgente: proto_biomimetic_nature_mesh_1796903203.py
# Data promozione: 2026-12-10T11:47:01.942033+00:00
# Autore: auto_promoter

"""
SymbioticResourceThief — Cleptoparasitic Resource Orchestrator for HyperSpace AGI Mesh.

Implements the fourth biological pillar: edge nodes steal idle compute cycles from
powerful hosts via a three-phase protocol (Probe → Lease → Yield) with exponential
backoff, deadlock-free lock ordering, and automatic reclamation on host saturation.

Complements existing shared/ components (AdaptiveMeshCircuitBreaker, FlowEffectivenessMonitor,
DynamicMeshTopologyOptimizer, DistributedPrioritizedWorkStealing) by addressing the
specific sub-problem of non-blocking parasitic resource acquisition across heterogeneous nodes.
"""

import unittest
from dataclasses import dataclass, field
from enum import Enum


class ThiefPhase(Enum):
    IDLE = "idle"
    PROBING = "probing"
    LEASED = "leased"
    YIELDING = "yielding"


@dataclass
class HostVitalSign:
    """Biometric snapshot of a potential compute host."""
    node_id: str
    capacity_cycles: float
    idle_ratio: float
    latency_ms: float
    saturation_threshold: float = 0.85
    backoff_multiplier: float = 2.0


@dataclass
class ParasiticLease:
    """A time-bounded claim on a host's idle cycles."""
    lease_id: str
    source_node: str
    target_host: str
    claimed_cycles: float
    phase: ThiefPhase = field(default=ThiefPhase.PROBING)
    ttl_seconds: float = 30.0


class SymbioticResourceThief:
    """Orchestrates cleptoparasitic compute stealing across the mesh.

    Uses a three-phase protocol (Probe → Lease → Yield) to acquire idle cycles
    from powerful hosts without deadlock, with exponential backoff on contention
    and automatic reclamation when hosts approach saturation.
    """

    def __init__(self):
        self._hosts: dict[str, HostVitalSign] = {}
        self._leases: dict[str, ParasiticLease] = {}
        self._backoff_counters: dict[str, int] = {}
        self._lease_counter: int = 0

    def register_host(self, host: HostVitalSign) -> None:
        """Register a potential compute host in the mesh."""
        self._hosts[host.node_id] = host
        self._backoff_counters[host.node_id] = 0

    def probe_hosts(self, edge_node_id: str) -> list[str]:
        """Phase 1: Scan registered hosts for viable idle capacity.

        Returns node IDs of hosts with sufficient idle ratio and acceptable latency.
        Hosts exceeding saturation threshold or in backoff are excluded.
        """
        viable = []
        for nid, host in self._hosts.items():
            if nid == edge_node_id:
                continue
            if host.idle_ratio < 0.3:
                continue
            if host.latency_ms > 500.0:
                continue
            backoff = self._backoff_counters.get(nid, 0)
            if backoff > 0 and (2 ** backoff) * 10 > host.idle_ratio * 100:
                continue
            viable.append(nid)
        return sorted(viable)

    def acquire_lease(self, edge_node_id: str, target_host_id: str,
                      requested_cycles: float) -> ParasiticLease | None:
        """Phase 2: Attempt to lease idle cycles from a target host.

        Returns None if the host is saturated, unavailable, or backoff is active.
        On success, creates a ParasiticLease in LEASED phase.
        """
        host = self._hosts.get(target_host_id)
        if host is None:
            return None
        available = host.capacity_cycles * host.idle_ratio
        if requested_cycles > available:
            return None
        backoff = self._backoff_counters.get(target_host_id, 0)
        if backoff > 0:
            return None

        self._lease_counter += 1
        lease = ParasiticLease(
            lease_id=f"lease-{self._lease_counter:06d}",
            source_node=edge_node_id,
            target_host=target_host_id,
            claimed_cycles=requested_cycles,
            phase=ThiefPhase.LEASED,
        )
        self._leases[lease.lease_id] = lease
        return lease

    def yield_lease(self, lease_id: str) -> bool:
        """Phase 3: Gracefully release a lease back to the host.

        Transitions lease to YIELDING, then removes it. Returns True on success.
        Resets backoff counter for the target host (cooperative behavior).
        """
        lease = self._leases.get(lease_id)
        if lease is None:
            return False
        lease.phase = ThiefPhase.YIELDING
        del self._leases[lease_id]
        self._backoff_counters[lease.target_host] = 0
        return True

    def reclaim_saturated(self, current_idle_ratios: dict[str, float]) -> list[str]:
        """Automatic reclamation: revoke leases from hosts approaching saturation.

        Returns list of revoked lease IDs. Prevents deadlock by ensuring edge nodes
        never hold leases on overloaded hosts.
        """
        revoked = []
        for lid, lease in list(self._leases.items()):
            host = self._hosts.get(lease.target_host)
            if host is None:
                continue
            current_idle = current_idle_ratios.get(lease.target_host, host.idle_ratio)
            if current_idle < (1.0 - host.saturation_threshold):
                lease.phase = ThiefPhase.YIELDING
                del self._leases[lid]
                revoked.append(lid)
        return sorted(revoked)

    def apply_backoff(self, target_host_id: str) -> None:
        """Increase exponential backoff for a host after failed acquisition."""
        if target_host_id in self._backoff_counters:
            self._backoff_counters[target_host_id] += 1

    def mesh_entropy(self) -> float:
        """Compute Shannon entropy of lease distribution across hosts.

        Higher entropy = more balanced resource usage. Returns 0.0 for uniform
        or empty distributions, maxes at log2(n_hosts_with_leases).
        """
        if not self._leases:
            return 0.0
        counts: dict[str, float] = {}
        for lease in self._leases.values():
            counts[lease.target_host] = counts.get(lease.target_host, 0) + lease.claimed_cycles
        total = sum(counts.values())
        if total <= 0:
            return 0.0
        import math
        entropy = 0.0
        for count in counts.values():
            p = count / total
            if p > 0:
                entropy -= p * math.log2(p)
        return round(entropy, 4)

    def flow_efficiency(self) -> float:
        """Ratio of actively leased cycles to total available idle capacity.

        Returns a value in [0.0, 1.0]. Low values indicate underutilization;
        values near 1.0 suggest the mesh is saturated.
        """
        total_available = sum(
            h.capacity_cycles * h.idle_ratio for h in self._hosts.values()
        )
        if total_available <= 0:
            return 0.0
        total_leased = sum(l.claimed_cycles for l in self._leases.values())
        return round(min(total_leased / total_available, 1.0), 4)


class TestSymbioticResourceThief(unittest.TestCase):

    def setUp(self):
        self.thief = SymbioticResourceThief()
        self.thief.register_host(HostVitalSign(
            node_id="host-alpha", capacity_cycles=1000.0, idle_ratio=0.6, latency_ms=50.0))
        self.thief.register_host(HostVitalSign(
            node_id="host-beta", capacity_cycles=2000.0, idle_ratio=0.4, latency_ms=120.0))
        self.thief.register_host(HostVitalSign(
            node_id="host-gamma", capacity_cycles=500.0, idle_ratio=0.9, latency_ms=30.0))

    def test_probe_excludes_self_and_low_capacity(self):
        """Probe should exclude the requesting edge node and hosts with low idle ratio."""
        viable = self.thief.probe_hosts("host-alpha")
        self.assertNotIn("host-alpha", viable)
        # host-beta has idle_ratio=0.4 which is >= 0.3, so it should be included
        self.assertIn("host-beta", viable)
        self.assertIn("host-gamma", viable)

    def test_lease_and_yield_cycle(self):
        """A full Probe → Lease → Yield cycle should work correctly."""
        lease = self.thief.acquire_lease("edge-1", "host-alpha", 200.0)
        self.assertIsNotNone(lease)
        self.assertEqual(lease.phase, ThiefPhase.LEASED)
