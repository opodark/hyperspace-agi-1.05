# SPDX-License-Identifier: Apache-2.0
"""Test per il failover Control Plane Mac -> ASUS (pool client + standby CP)."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from flask import Flask

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
CP_DIR = ROOT / "control-plane"
if str(CP_DIR) not in sys.path:
    sys.path.insert(0, str(CP_DIR))

from shared.cp_failover import ControlPlaneFailoverPool, parse_cp_urls
from cp import failover as cp_failover


class TestControlPlaneFailoverPool(unittest.TestCase):
    def test_parse_cp_urls_deduplicates_and_preserves_order(self):
        with patch.dict("os.environ", {"CP_FAILOVER_URLS": "http://127.0.0.1:8085/, http://100.64.31.18:8085"}, clear=False):
            urls = parse_cp_urls("http://127.0.0.1:8085")
        self.assertEqual(urls, ["http://127.0.0.1:8085", "http://100.64.31.18:8085"])

    def test_failover_to_asus_when_mac_down_and_failback_when_mac_recovers(self):
        healthy = {"http://127.0.0.1:8085": False, "http://100.64.31.18:8085": True}
        pool = ControlPlaneFailoverPool(
            ["http://127.0.0.1:8085", "http://100.64.31.18:8085"],
            probe_fn=lambda url, _t: healthy.get(url, False),
            cooldown_s=1.0,
            cache_ttl_s=0.5,
        )
        self.assertEqual(pool.active_url(force_probe=True), "http://100.64.31.18:8085")

        # Il Mac rientra e il cooldown scade -> rientra sul primario
        healthy["http://127.0.0.1:8085"] = True
        pool._cooldown_until.clear()
        self.assertEqual(pool.active_url(force_probe=True), "http://127.0.0.1:8085")


class TestControlPlaneStandbyFailover(unittest.TestCase):
    def test_primary_mode_when_standby_url_not_set(self):
        app = Flask(__name__)
        guard = cp_failover.monta_failover(app, primary_url="", start_watchdog=False)
        self.assertIsNone(guard)
        client = app.test_client()
        resp = client.get("/failover/status")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertEqual(data["cp_role"], "primary")
        self.assertFalse(data["standby_enabled"])
        self.assertTrue(data["is_active_cp"])
        self.assertFalse(data["failover_active"])

    def test_standby_auto_promotes_when_primary_unreachable_and_recovers(self):
        app = Flask(__name__)
        events = []
        guard = cp_failover.monta_failover(
            app,
            push_log=lambda *a, **k: events.append(a),
            primary_url="http://100.100.0.1:8085",
            start_watchdog=False,
        )
        self.assertIsNotNone(guard)
        self.assertEqual(cp_failover.failover_health_fields()["cp_role"], "standby")
        self.assertFalse(cp_failover.failover_health_fields()["failover_active"])

        # 3 miss consecutivi -> ASUS si auto-promuove in active_failover
        guard.tick(force_probe_result=False)
        guard.tick(force_probe_result=False)
        guard.tick(force_probe_result=False)
        self.assertEqual(cp_failover.failover_health_fields()["cp_role"], "active_failover")
        self.assertTrue(cp_failover.failover_health_fields()["failover_active"])

        # 2 hit consecutivi -> recovering, poi 1 hit -> standby
        guard.tick(force_probe_result=True)
        guard.tick(force_probe_result=True)
        self.assertEqual(cp_failover.failover_health_fields()["cp_role"], "recovering")
        self.assertFalse(cp_failover.failover_health_fields()["failover_active"])
        guard.tick(force_probe_result=True)
        self.assertEqual(cp_failover.failover_health_fields()["cp_role"], "standby")
        self.assertFalse(cp_failover.failover_health_fields()["failover_active"])

        # Override manuale via /failover/force
        client = app.test_client()
        r_force = client.post("/failover/force", json={"active": True})
        self.assertEqual(r_force.status_code, 200)
        self.assertTrue(r_force.get_json()["failover_active"])
        self.assertGreaterEqual(len(events), 2)

    def test_standby_starts_watchdog_cleanly(self):
        app = Flask(__name__)
        guard = cp_failover.monta_failover(
            app,
            primary_url="http://127.0.0.1:19999",
            start_watchdog=True,
        )
        self.assertIsNotNone(guard)
        guard.stop_watchdog()


if __name__ == "__main__":
    unittest.main()
