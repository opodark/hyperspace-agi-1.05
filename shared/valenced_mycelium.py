#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# shared/valenced_mycelium.py
# Modulo promosso in produzione da HyperSpace R&D Sovereign Lab
# Prototipo sorgente: proto_valenced_mycelium_1797033363.py
# Data promozione: 2026-12-12T00:00:59.054672+00:00
# Autore: antigravity_sovereign

"""HyperSpace AGI - Valenced Mycelium: Physarum + Valenza (Aleksander, assioma 5).

La rete Physarum (`shared/mesh_bio_monitor.py`) rinforza i condutti che scorrono
e pota quelli lenti, ma lo fa con una soglia binaria (latenza > 500ms = pota).
Questo ibrido aggiunge il SIGNALMENTO AFFETTIVO alla Aleksander: ogni arco ha una
*valenza* in [-1, +1] che deriva dalla sua esperienza (latenza, flusso, errori),
e la valenza modula la conduzione in modo continuo:

  - valenza alta (condutto sano, veloce, utile)  -> rinforzo proporzionale;
  - valenza negativa (condutto sofferente)        -> atrofizzazione proporzionale;
  - valenza sotto la soglia di sofferenza          -> potatura.

L'assioma 5 di Aleksander ("Emotion/Valencing") richiede che il sistema moduli la
sua risposta in base al beneficio/danno percepito: qui il "beneficio" e' la
conduzione pulita, il "danno" e' la latenza e gli errori. La potatura resta, ma
diventa una scelta *valutativa* e graduale, non solo una soglia.

Solo libreria standard Python. Nessun effetto collaterale a livello di modulo.
"""

import math
import unittest


# ---------------------------------------------------------------- Costanti

CONDUCTIVITY_DECAY = 0.92        # fattore di decadimento per valenza negativa
CONDUCTIVITY_BOOST = 1.15        # fattore di rinforzo per valenza positiva
VALENCE_SUFFERING_THRESHOLD = -0.5   # sotto: il condutto viene potato
VALENCE_PRUNING_LATENCY_MS = 500.0   # soglia latenza oltre la quale valenza crolla
VALENCE_ERROR_PENALTY = 0.4      # quanto pesa un errore sul segnale di valenza


class ValencedLink:
    """Singolo collegamento con conduttivita' E valenza affettiva."""
    __slots__ = ("src", "dst", "conductivity", "latency_ms", "flow", "valence",
                 "error_streak")

    def __init__(self, src: str, dst: str):
        self.src = src
        self.dst = dst
        self.conductivity = 1.0
        self.latency_ms = 0.0
        self.flow = 0.0
        self.valence = 0.0        # inizia neutra: nessuna esperienza ancora
        self.error_streak = 0     # errori consecutivi (per il segnale di valenza)


class ValencedMycelium:
    """Rete Physarum con valenza alla Aleksander (assioma 5).

    Ogni arco accumula esperienza (latenza misurata, flusso, errori) e ne ricava
    una valenza in [-1, +1]. La valenza modula la conduzione in modo continuo e
    decide la potatura: un condutto che "soffre" (valenza sotto soglia) viene
    rimosso, un condutto "felice" si rinforza.
    """

    def __init__(self):
        self._links: dict[tuple[str, str], ValencedLink] = {}

    # -- gestione archi -----------------------------------------------------
    def add_link(self, src: str, dst: str) -> ValencedLink:
        link = ValencedLink(src, dst)
        self._links[(src, dst)] = link
        return link

    def get_link(self, src: str, dst: str):
        return self._links.get((src, dst))

    def remove_link(self, src: str, dst: str) -> bool:
        return self._links.pop((src, dst), None) is not None

    @property
    def links(self) -> dict[tuple[str, str], ValencedLink]:
        return dict(self._links)

    # -- segnale di valenza (Aleksander, assioma 5) ------------------------
    def _valence_signal(self, latency_ms: float, flow: float, errors: int) -> float:
        """Traduce l'esperienza dell'arco in valenza in [-1, +1].

        Latenza bassa e flusso alto -> valenza positiva (il condutto "sta bene").
        Latenza alta, flusso basso o errori -> valenza negativa (il condutto
        "soffre"). La latenza e' mappata linearmente fino alla soglia di potatura.
        """
        # Componente latenza: 0 ms -> +1, soglia di potatura -> -1.
        lat_component = 1.0 - 2.0 * min(latency_ms / VALENCE_PRUNING_LATENCY_MS, 1.0)
        # Componente flusso: piu' scorre, piu' il condutto e' utile.
        flow_component = max(0.0, min(flow, 1.0))
        # Penalita' per errori consecutivi (un arco che fallisce "soffre").
        error_component = -VALENCE_ERROR_PENALTY * min(errors, 3)
        valence = 0.6 * lat_component + 0.4 * flow_component + error_component
        return max(-1.0, min(1.0, valence))

    # -- aggiornamento: la valenza modula la conduzione -------------------
    def update_flow(self, src: str, dst: str, flow: float, latency_ms: float,
                    errors: int = 0):
        """Un giro di esperienza per l'arco: ricalcola valenza e conduzione."""
        link = self.get_link(src, dst)
        if link is None:
            return
        link.flow = flow
        link.latency_ms = latency_ms
        link.error_streak = errors if errors > 0 else 0
        link.valence = self._valence_signal(latency_ms, flow, link.error_streak)
        # La valenza modula la conduzione in modo continuo (non piu' binario).
        if link.valence > 0:
            link.conductivity *= (1.0 + (CONDUCTIVITY_BOOST - 1.0) * link.valence)
        elif link.valence < 0:
            link.conductivity *= (1.0 + (CONDUCTIVITY_DECAY - 1.0) * (-link.valence))

    def prune(self) -> list[tuple[str, str]]:
        """Potatura valutativa: rimuove i condutti che soffrono o sono inerti.

        Un arco viene potato se (a) la sua valenza e' sotto la soglia di
        sofferenza, (b) la latenza supera la soglia di potatura, o (c) la
        conduttivita' e' scesa quasi a zero.
        """
        pruned = []
        for key, lk in list(self._links.items()):
            if (lk.valence < VALENCE_SUFFERING_THRESHOLD
                    or lk.latency_ms > VALENCE_PRUNING_LATENCY_MS
                    or lk.conductivity < 0.01):
                del self._links[key]
                pruned.append(key)
        return pruned

    # -- metriche di rete ---------------------------------------------------
    def total_conductivity(self) -> float:
        return sum(lk.conductivity for lk in self._links.values())

    def mean_valence(self) -> float:
        """Valenza media della rete: un indicatore di "stato di salute" del
        micelio, aggregato alla Aleksander."""
        if not self._links:
            return 0.0
        return sum(lk.valence for lk in self._links.values()) / len(self._links)

    def mesh_entropy(self) -> float:
        """Entropia di Shannon sulla distribuzione di conduttivita' dei link."""
        links = self.links
        if not links:
            return 0.0
        total_c = sum(lk.conductivity for lk in links.values())
        if total_c <= 0:
            return 0.0
        n = len(links)
        entropy = 0.0
        for lk in links.values():
            p = lk.conductivity / total_c
            if p > 0:
                entropy -= p * math.log2(p)
        return entropy / math.log2(n) if n > 1 else 0.0


class TestValencedMycelium(unittest.TestCase):

    def test_link_starts_neutral(self):
        net = ValencedMycelium()
        link = net.add_link("A", "B")
        self.assertEqual(link.conductivity, 1.0)
        self.assertEqual(link.valence, 0.0)

    def test_fast_link_gets_positive_valence_and_boosts(self):
        net = ValencedMycelium()
        net.add_link("A", "B")
        net.update_flow("A", "B", flow=0.9, latency_ms=10.0)
        link = net.get_link("A", "B")
        self.assertGreater(link.valence, 0.0)
        self.assertGreater(link.conductivity, 1.0)

    def test_slow_link_gets_negative_valence_and_decays(self):
        net = ValencedMycelium()
        net.add_link("A", "B")
        net.update_flow("A", "B", flow=0.1, latency_ms=450.0)
        link = net.get_link("A", "B")
        self.assertLess(link.valence, 0.0)
        self.assertLess(link.conductivity, 1.0)

    def test_suffering_link_is_pruned(self):
        """Un condutto che soffre a lungo (valenza sotto soglia) viene potato."""
        net = ValencedMycelium()
        net.add_link("A", "B")
        net.add_link("C", "D")
        # B soffre: latenza oltre soglia + errori -> valenza sotto -0.5.
        for _ in range(3):
            net.update_flow("C", "D", flow=0.0, latency_ms=600.0, errors=2)
        pruned = net.prune()
        self.assertIn(("C", "D"), pruned)
        self.assertNotIn(("C", "D"), net.links)
        # A sta bene: non viene potato.
        net.update_flow("A", "B", flow=0.9, latency_ms=10.0)
        self.assertIn(("A", "B"), net.links)

    def test_valence_signal_bounds(self):
        net = ValencedMycelium()
        # Valenza sempre in [-1, +1] anche in condizioni estreme.
        for lat, flow, err in [(0, 1, 0), (1000, 0, 5), (500, 0.5, 0), (0, 0, 0)]:
            v = net._valence_signal(lat, flow, err)
            self.assertGreaterEqual(v, -1.0)
            self.assertLessEqual(v, 1.0)

    def test_mean_valence_aggregates(self):
        net = ValencedMycelium()
        net.add_link("A", "B")
        net.add_link("C", "D")
        net.update_flow("A", "B", flow=0.9, latency_ms=10.0)   # felice
        net.update_flow("C", "D", flow=0.9, latency_ms=10.0)   # felice
        self.assertGreater(net.mean_valence(), 0.0)

    def test_entropy_uniform_for_equal_conductivity(self):
        net = ValencedMycelium()
        net.add_link("A", "B")
        net.add_link("C", "D")
        # Conduttivita' identica (nessuna esperienza): entropia uniforme = 1.
        self.assertAlmostEqual(net.mesh_entropy(), 1.0, places=5)


if __name__ == "__main__":
    unittest.main()
