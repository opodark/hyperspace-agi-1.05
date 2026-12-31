# SPDX-License-Identifier: Apache-2.0
"""P1 Crash/Restart, Checkpoint & Idempotency tests for Mission Control (`AGENTS.md` §P1)."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from shared.mission import MissionStore
from shared.mission_controller import MissionController


def test_crash_after_receipt_before_complete_does_not_duplicate_side_effect(tmp_path):
    store1 = MissionStore(tmp_path)
    budget = {"max_steps": 6, "max_replans": 1, "max_wall_seconds": 120, "max_concurrency": 1, "max_task_attempts": 2}
    criteria = ["produce verified artifact", "applied stays false"]
    caps = {"coder": ["code_sandbox"], "verifier": []}
    m = store1.create(
        "Build deterministic P1 report",
        success_criteria=criteria,
        budget=budget,
        capabilities=caps,
    )
    mid = m["id"]

    plan_tasks = [
        {"key": "t1", "role": "coder", "title": "Generate artifact", "instruction": "Build draft", "dependencies": []},
        {"key": "t2", "role": "coder", "title": "Summarize", "instruction": "Summarize draft", "dependencies": ["t1"]},
    ]
    store1.set_plan(mid, plan_tasks, plan={"roles": ["coder"]}, capabilities=caps)
    store1.record_checkpoint(mid, "plan_committed", {"tasks": 2})

    # Simulate pre-crash execution: claim t1, run side-effect once, persist receipt, crash BEFORE store.complete()
    side_effects = []
    claimed = store1.claim(mid, "t1")
    assert claimed is not None and claimed["attempts"] == 1
    side_effects.append(("t1", claimed["attempts"]))
    outcome_t1 = {
        "ok": True,
        "output": "t1 artifact generated",
        "artifacts": [{"path": "draft.pdf", "applied": False}],
        "model": "qwen4-35b",
        "target": "asus",
        "tokens": 120,
    }
    store1.record_receipt(mid, f"{mid}:t1:1", "task_execution", outcome_t1)
    # Process crashes here: t1 is still `running` on disk!
    assert store1.get(mid)["tasks"][0]["status"] == "running"

    # Brand-new MissionStore + MissionController = simulated process restart
    store2 = MissionStore(tmp_path)

    def worker(task, mission):
        side_effects.append((task["task_id"], task["attempts"]))
        return {
            "ok": True,
            "output": f"{task['task_id']} done",
            "artifacts": [],
            "model": "qwen4-35b",
            "target": "asus",
            "tokens": 80,
        }

    def verifier(scope, mission, task=None, outcome=None):
        return {"verdict": "pass", "reason": "verified"}

    ctrl2 = MissionController(
        store2,
        planner=lambda mission, reason="": [],
        worker=worker,
        verifier=verifier,
        budget=budget,
    )
    summary = ctrl2.run(mid)
    final_m = store2.get(mid)

    assert summary["status"] == "done"
    # t1 MUST NOT have re-executed its external side effect! Only t1 (pre-crash) + t2 (post-crash).
    assert [tid for tid, _ in side_effects] == ["t1", "t2"]
    assert final_m["budget"] == budget
    assert final_m["success_criteria"] == criteria
    assert final_m["plan_version"] == 1
    assert final_m["capabilities_snapshot"] == caps
    phases = [cp["phase"] for cp in final_m.get("checkpoints", [])]
    assert "plan_committed" in phases
    assert "resumed_after_crash" in phases
    assert "wave_completed" in phases


def test_hitl_blocked_survives_restart_without_reexecuting_completed_tasks(tmp_path):
    store1 = MissionStore(tmp_path)
    budget = {"max_steps": 6, "max_replans": 1, "max_wall_seconds": 120, "max_concurrency": 1, "max_task_attempts": 2}
    criteria = ["human review before apply"]
    m = store1.create("HITL guarded task", success_criteria=criteria, budget=budget)
    mid = m["id"]

    side_effects = []

    def planner(mission, reason=""):
        return [{"key": "build", "role": "coder", "title": "Build", "instruction": "Produce file", "dependencies": []}]

    def worker(task, mission):
        side_effects.append(task["task_id"])
        return {
            "ok": True,
            "output": "file ready for review",
            "artifacts": [{"path": "out.pdf", "applied": False}],
            "model": "qwen4-35b",
            "target": "asus",
            "tokens": 100,
        }

    ctrl1 = MissionController(
        store1,
        planner=planner,
        worker=worker,
        verifier=lambda scope, mission, task=None, outcome=None: {"verdict": "pass", "reason": "ok"},
        budget=budget,
    )
    ctrl1.run(mid)
    # Mark blocked for HITL review and reload from disk
    ctrl1._finish_mission(mid, "blocked", "waiting for human review")

    store2 = MissionStore(tmp_path)
    reloaded = store2.get(mid)
    assert reloaded["status"] == "blocked"
    assert reloaded["budget"] == budget
    assert reloaded["success_criteria"] == criteria
    assert any(cp["phase"] == "hitl_blocked" for cp in reloaded.get("checkpoints", []))

    ctrl2 = MissionController(
        store2,
        planner=planner,
        worker=worker,
        verifier=lambda scope, mission, task=None, outcome=None: {"verdict": "pass", "reason": "ok"},
        budget=budget,
    )
    assert len(ctrl2.pending_review(reloaded)) == 1
    assert all(not a.get("applied") for a in reloaded["tasks"][0]["artifacts"])

    # Human approves -> resume does not re-execute completed task
    store2.review(mid, "approve", "operator", "verified")
    ctrl2.run(mid)
    assert side_effects == ["build"]
