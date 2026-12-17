# SPDX-License-Identifier: Apache-2.0
"""Test unitari per shared/epic_research_engine.py (multi-file + ping-pong avversariale)."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from shared.epic_research_engine import (
    EpicResearchEngine,
    _validate_epic_file,
    parse_multifile_response,
)


class TestEpicResearchEngine(unittest.TestCase):
    def test_parse_multifile_response_extracts_multiple_modules(self):
        raw = (
            "=== FILE: contracts.py ===\n"
            "```python\n"
            "from dataclasses import dataclass\n"
            "@dataclass(frozen=True)\n"
            "class Sample:\n"
            "    value: int\n"
            "```\n"
            "=== FILE: test_contracts.py ===\n"
            "```python\n"
            "import unittest\n"
            "from contracts import Sample\n"
            "class TestSample(unittest.TestCase):\n"
            "    def test_v(self): self.assertEqual(Sample(1).value, 1)\n"
            "```\n"
        )
        files = parse_multifile_response(raw)
        self.assertEqual(sorted(files.keys()), ["contracts.py", "test_contracts.py"])
        self.assertIn("class Sample", files["contracts.py"])

    def test_validate_epic_file_blocks_forbidden_imports_and_calls(self):
        bad_import = "import subprocess\n" + "\n".join(f"x{i} = {i}" for i in range(25))
        self.assertIsNotNone(_validate_epic_file("bad.py", bad_import))
        bad_eval = "def f(x):\n    return eval(x)\n" + "\n".join(f"y{i} = {i}" for i in range(25))
        self.assertIsNotNone(_validate_epic_file("bad2.py", bad_eval))

    def test_epic_step_with_adversarial_redteam_catch_and_repair(self):
        # 1a chiamata primario: scrive contracts.py con un bug su score negativo + test base verde
        initial_response = (
            "=== FILE: contracts.py ===\n"
            "```python\n"
            "from dataclasses import dataclass\n\n"
            "@dataclass(frozen=True)\n"
            "class NodeMetric:\n"
            "    node_id: str\n"
            "    vram_free_gb: float\n"
            "    latency_ms: float\n\n"
            "def compute_score(metric: NodeMetric) -> float:\n"
            "    if not metric.node_id:\n"
            "        raise ValueError('node_id required')\n"
            "    return round(metric.vram_free_gb / (metric.latency_ms + 1.0), 4)\n"
            "```\n"
            "=== FILE: test_contracts.py ===\n"
            "```python\n"
            "import unittest\n"
            "from contracts import NodeMetric, compute_score\n\n"
            "class TestContracts(unittest.TestCase):\n"
            "    def test_positive_score(self):\n"
            "        s = compute_score(NodeMetric('asus', 16.0, 9.0))\n"
            "        self.assertAlmostEqual(s, 1.6)\n"
            "    def test_empty_node_raises(self):\n"
            "        with self.assertRaises(ValueError):\n"
            "            compute_score(NodeMetric('', 8.0, 5.0))\n"
            "```\n"
        )
        # Red-team (OMEN): scrive un test avversariale su latency_ms negativa che ESPONE il bug!
        redteam_response = (
            "=== FILE: test_redteam_architecture_contracts.py ===\n"
            "```python\n"
            "import unittest\n"
            "from contracts import NodeMetric, compute_score\n\n"
            "class TestRedTeamContracts(unittest.TestCase):\n"
            "    def test_negative_latency_must_raise(self):\n"
            "        with self.assertRaises(ValueError):\n"
            "            compute_score(NodeMetric('asus', 16.0, -5.0))\n"
            "```\n"
        )
        # Repair (ASUS): fixa compute_score validando latency_ms < 0
        repair_response = (
            "=== FILE: contracts.py ===\n"
            "```python\n"
            "from dataclasses import dataclass\n\n"
            "@dataclass(frozen=True)\n"
            "class NodeMetric:\n"
            "    node_id: str\n"
            "    vram_free_gb: float\n"
            "    latency_ms: float\n\n"
            "def compute_score(metric: NodeMetric) -> float:\n"
            "    if not metric.node_id:\n"
            "        raise ValueError('node_id required')\n"
            "    if metric.latency_ms < 0 or metric.vram_free_gb < 0:\n"
            "        raise ValueError('metrics must be non-negative')\n"
            "    return round(metric.vram_free_gb / (metric.latency_ms + 1.0), 4)\n"
            "```\n"
        )

        primary_calls = []

        def fake_primary(prompt, model="", timeout=60):
            primary_calls.append(prompt)
            if len(primary_calls) == 1:
                return {"status": "ok", "response": initial_response}
            return {"status": "ok", "response": repair_response}

        def fake_reviewer(prompt, model="", timeout=60):
            return {"status": "ok", "response": redteam_response}

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            backlog = [{
                "id": "demo_epic",
                "title": "Demo Epic",
                "goal": "Test multi-file adversarial epic",
                "repo_context_files": [],
                "seed_prototypes": [],
            }]
            engine = EpicResearchEngine(
                epics_dir=tmp_path / "epics",
                backlog=backlog,
                history_log=tmp_path / "history.jsonl",
            )
            rec = engine.execute_next_epic_step(
                primary_executor_fn=fake_primary,
                reviewer_executor_fn=fake_reviewer,
            )

            self.assertEqual(rec["status"], "ok")
            self.assertTrue(rec["tests_ok"])
            self.assertEqual(rec["tests_passed"], 3)  # 2 base + 1 redteam
            self.assertTrue(rec["advanced"])
            self.assertTrue(rec["redteam"]["executed"])
            self.assertFalse(rec["redteam"]["initial_ok"])
            self.assertTrue(rec["redteam"]["repaired_ok"])
            st = engine.load_epic_state("demo_epic")
            self.assertEqual(st["phase_index"], 1)
            self.assertEqual(st["redteam_bugs_caught"], 1)
            self.assertEqual(st["redteam_bugs_fixed"], 1)


if __name__ == "__main__":
    unittest.main()
