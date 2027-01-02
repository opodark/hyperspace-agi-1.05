# SPDX-License-Identifier: Apache-2.0
"""Test unitari per shared/epic_research_engine.py (multi-file + ping-pong avversariale)."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from shared.epic_research_engine import (
    EPIC_BACKLOG,
    GRAND_UNIFIED_PHASES,
    EpicResearchEngine,
    _validate_epic_file,
    discover_best_prototypes,
    parse_multifile_response,
    summarize_python_api,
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
                redteam_mode="always",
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

    def test_grand_unified_backlog_has_8_layers_and_api_digest_works(self):
        self.assertEqual(len(GRAND_UNIFIED_PHASES), 8)
        epic_ids = [e["id"] for e in EPIC_BACKLOG]
        self.assertIn("grand_unified_biocognitive_mesh", epic_ids)
        self.assertEqual(EPIC_BACKLOG[0]["id"], "super_epic_aesthetic_biomimesis_v4")
        self.assertIn("super_epic_federated_cognitive_os_v3", epic_ids)
        self.assertIn("super_epic_self_evolving_swarm_v2", epic_ids)

        big_code = (
            "from dataclasses import dataclass\n\n"
            "@dataclass(frozen=True)\n"
            "class UnifiedSignal:\n"
            "    energy: float\n"
            "    def is_low(self, threshold: float = 0.5) -> bool:\n"
            "        " + ("x = 1\n        " * 300) + "return self.energy <= threshold\n"
        )
        digest = summarize_python_api(big_code, max_chars=600)
        self.assertIn("class UnifiedSignal", digest)
        self.assertIn("energy: float", digest)
        self.assertIn("def is_low", digest)
        self.assertLessEqual(len(digest), 600)

    def test_atomic_rollback_preserves_green_phase_when_next_phase_fails(self):
        phase1_ok = (
            "=== FILE: contracts.py ===\n```python\n"
            "from dataclasses import dataclass\n"
            "@dataclass(frozen=True)\nclass BaseItem:\n    x: int\n    y: int = 1\n"
            "    def total(self) -> int:\n        return self.x + self.y\n"
            "    def scaled(self, k: int = 2) -> int:\n        return (self.x + self.y) * k\n```\n"
            "=== FILE: test_u1.py ===\n```python\n"
            "import unittest\nfrom contracts import BaseItem\n"
            "class TestU1(unittest.TestCase):\n"
            "    def test_ok(self): self.assertEqual(BaseItem(3).x, 3)\n"
            "    def test_y(self): self.assertEqual(BaseItem(3).total(), 4)\n```\n"
        )
        # Phase 2 breaks contracts.py AND fails even after intra-cycle repair -> must rollback cleanly!
        phase2_broken = (
            "=== FILE: contracts.py ===\n```python\n"
            "from dataclasses import dataclass\n"
            "@dataclass(frozen=True)\nclass BaseItem:\n    broken_field: int\n    z: int = 0\n"
            "    def total(self) -> int:\n        return self.broken_field + self.z\n"
            "    def scaled(self, k: int = 2) -> int:\n        return self.broken_field * k\n```\n"
            "=== FILE: engine.py ===\n```python\n"
            "from contracts import BaseItem\ndef run_e(v: int = 1) -> int:\n"
            "    item = BaseItem(v)\n    return item.total() + item.scaled(3) + 99\n```\n"
            "=== FILE: test_u2.py ===\n```python\n"
            "import unittest\nfrom engine import run_e\n"
            "class TestU2(unittest.TestCase):\n"
            "    def test_fail(self): self.assertEqual(run_e(1), -999)\n```\n"
        )
        calls = []

        def fake_primary(prompt, model="", timeout=60):
            calls.append(1)
            if len(calls) == 1:
                return {"status": "ok", "response": phase1_ok}
            return {"status": "ok", "response": phase2_broken}

        with tempfile.TemporaryDirectory() as tmp:
            tp = Path(tmp)
            engine = EpicResearchEngine(
                epics_dir=tp / "epics",
                backlog=[{"id": "rb_epic", "title": "RB", "goal": "g", "repo_context_files": [], "seed_prototypes": []}],
                history_log=tp / "hist.jsonl",
            )
            r1 = engine.execute_next_epic_step(primary_executor_fn=fake_primary)
            self.assertTrue(r1["tests_ok"])
            self.assertTrue(r1["advanced"])

            r2 = engine.execute_next_epic_step(primary_executor_fn=fake_primary)
            self.assertEqual(r2["status"], "needs_retry")
            self.assertTrue(r2["rolled_back"])
            # contracts.py from Phase 1 must be intact and engine.py/test_u2.py removed!
            epic_dir = tp / "epics" / "rb_epic"
            self.assertIn("class BaseItem:\n    x: int", (epic_dir / "contracts.py").read_text(encoding="utf-8"))
            self.assertFalse((epic_dir / "engine.py").exists())

    def test_discover_best_prototypes_picks_largest_valid_ast(self):
        with tempfile.TemporaryDirectory() as tmp:
            pdir = Path(tmp)
            body = "class MyBioProto:\n" + "".join(f"    def m{i}(self, a: int = {i}) -> int:\n        return a + {i}\n" for i in range(35))
            (pdir / "proto_demo_1.py").write_text(body, encoding="utf-8")
            found = discover_best_prototypes(["demo"], prototypes_dir=pdir)
            self.assertEqual(len(found), 1)
            self.assertEqual(found[0].name, "proto_demo_1.py")

    def test_final_only_redteam_skips_intermediate_phase(self):
        with tempfile.TemporaryDirectory() as tmp:
            tp = Path(tmp)
            custom_epic = {
                "id": "two_phase_epic",
                "title": "Two Phase Test",
                "goal": "Test final_only redteam skipping intermediate phase",
                "pillar_tags": ["test"],
                "phases": [
                    {"id": "p1", "title": "Phase 1", "instructions": "Create contracts.py"},
                    {"id": "p2", "title": "Phase 2", "instructions": "Create engine.py"},
                ],
            }
            engine = EpicResearchEngine(
                epics_dir=tp / "epics",
                history_log=tp / "history.jsonl",
                backlog=[custom_epic],
            )
            reviewer_calls = []

            def fake_primary(prompt, model="qwen4-35b", timeout=600):
                if "Phase 1" in prompt:
                    return {
                        "status": "ok",
                        "response": (
                            "=== FILE: contracts.py ===\n```python\n"
                            "from dataclasses import dataclass\n\n"
                            "@dataclass(frozen=True)\n"
                            "class Item:\n"
                            "    a: int\n"
                            "    b: int\n"
                            "    def sum_ab(self) -> int:\n"
                            "        return self.a + self.b\n\n"
                            "def add(a: int, b: int) -> int:\n"
                            "    return Item(a=a, b=b).sum_ab()\n```\n"
                            "=== FILE: test_p1.py ===\n```python\n"
                            "import unittest\nfrom contracts import add\n"
                            "class T1(unittest.TestCase):\n"
                            "    def test_ok(self): self.assertEqual(add(1, 2), 3)\n```\n"
                        ),
                    }
                return {
                    "status": "ok",
                    "response": (
                        "=== FILE: engine.py ===\n```python\n"
                        "from contracts import add\n\n"
                        "class Engine:\n"
                        "    def __init__(self, scale: int = 1) -> None:\n"
                        "        self.scale = scale\n"
                        "    def mul2(self, x: int) -> int:\n"
                        "        return add(x, x) * self.scale\n\n"
                        "def mul2(x: int) -> int:\n"
                        "    return Engine().mul2(x)\n```\n"
                        "=== FILE: test_p2.py ===\n```python\n"
                        "import unittest\nfrom engine import mul2\n"
                        "class T2(unittest.TestCase):\n"
                        "    def test_ok(self): self.assertEqual(mul2(4), 8)\n```\n"
                    ),
                }

            def fake_reviewer(prompt, model="qwen4-35b", timeout=450):
                reviewer_calls.append(prompt)
                return {
                    "status": "ok",
                    "response": (
                        "=== FILE: test_redteam_p2.py ===\n```python\n"
                        "import unittest\nfrom engine import mul2\n"
                        "class RT(unittest.TestCase):\n"
                        "    def test_zero(self): self.assertEqual(mul2(0), 0)\n```\n"
                    ),
                }

            r1 = engine.execute_next_epic_step(
                primary_executor_fn=fake_primary,
                reviewer_executor_fn=fake_reviewer,
            )
            self.assertTrue(r1["tests_ok"])
            self.assertFalse(r1["redteam"]["executed"])
            self.assertTrue(r1["redteam"]["skipped_intermediate"])
            self.assertEqual(len(reviewer_calls), 0)

            r2 = engine.execute_next_epic_step(
                primary_executor_fn=fake_primary,
                reviewer_executor_fn=fake_reviewer,
            )
            self.assertTrue(r2["completed"])
            self.assertTrue(r2["redteam"]["executed"])
            self.assertEqual(len(reviewer_calls), 1)


if __name__ == "__main__":
    unittest.main()
