# SPDX-License-Identifier: Apache-2.0
"""Unit test per shared/sim_memory.py (SIM + ExecutionGatingInterlock)."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from shared.sim_memory import (
    ExecutionGatingInterlock,
    ProblemEntry,
    SelfImprovementMemory,
)


def test_record_attempt_verifies_predictions_and_preserves_missed():
    sim = SelfImprovementMemory()
    entry, attempt = sim.record_attempt(
        root_cause="premature completion without execution verification",
        round_num=6,
        sample="s2",
        accepted=True,
        what="Add ExecutionGatingInterlock before termination",
        files=["execution_gating_interlock.py"],
        predicted=["task-a", "task-b", "task-c"],
        observed_outcomes={"task-a": True, "task-b": False, "task-c": True},
        passed=49,
        total=60,
        domain="coding",
        benchmark="TB2.1",
        policy="gemini-3.8-flash",
    )
    assert entry.id == "P1"
    assert attempt.fixed == ["task-a", "task-c"]
    assert attempt.missed == ["task-b"]
    assert attempt.accepted is True
    assert len(attempt.evidence_sha256) == 64

    stats = sim.stats()
    assert stats["problems"] == 1
    assert stats["attempts"] == 1
    assert stats["fixed_total"] == 2
    assert stats["missed_total"] == 1


def test_merge_identical_problems_keeps_aliases_and_history():
    p1 = ProblemEntry(id="P5", name="Premature completion", opened_round=2)
    p2 = ProblemEntry(id="P6", name="  premature   completion ", opened_round=5)
    sim = SelfImprovementMemory(next_id=7, problems=[p1, p2])
    sim.record_attempt(
        root_cause="Premature completion",
        round_num=3,
        sample="s1",
        accepted=True,
        what="first fix",
        files=["a.py"],
        predicted=["t1"],
        observed_outcomes={"t1": True},
        passed=10,
        total=20,
        problem_id="P5",
    )
    sim.record_attempt(
        root_cause="premature completion",
        round_num=5,
        sample="s2",
        accepted=False,
        what="second fix",
        files=["b.py"],
        predicted=["t2"],
        observed_outcomes={"t2": False},
        passed=9,
        total=20,
        problem_id="P6",
    )

    merged = sim.merge_identical_problems()
    assert merged == [("P6", "P5")]
    assert sim.aliases["P6"] == "P5"
    resolved = sim.get_problem("P6")
    assert resolved is not None and resolved.id == "P5"
    assert len(resolved.attempts) == 2
    assert resolved.opened_round == 2


def test_carry_over_and_atomic_persistence(tmp_path: Path):
    sim = SelfImprovementMemory()
    sim.record_attempt(
        root_cause="missing schema check",
        round_num=4,
        sample="s1",
        accepted=True,
        what="add schema validator",
        files=["schema.py"],
        predicted=["t1", "t2"],
        observed_outcomes={"t1": True, "t2": False},
        passed=40,
        total=50,
        domain="source",
        benchmark="TB2.1",
        policy="opus",
    )

    carried = sim.carry_over(source_run="run_src", source_domain="TB2.1", target_run="run_tgt")
    carried.record_attempt(
        root_cause="missing schema check",
        round_num=5,
        sample="s3",
        accepted=True,
        what="extend validator for target contract",
        files=["schema.py"],
        predicted=["t2", "t3"],
        observed_outcomes={"t2": True, "t3": True},
        passed=44,
        total=50,
        domain="target",
        benchmark="TB4",
        policy="gemini",
    )

    dest = tmp_path / "sim.json"
    carried.save(dest)
    loaded = SelfImprovementMemory.load(dest)

    assert loaded.carried_from == {"arm": "run_src", "domain": "TB2.1", "into": "run_tgt"}
    assert len(loaded.problems) == 1
    assert len(loaded.problems[0].attempts) == 2
    assert loaded.problems[0].attempts[0].policy == "opus"
    assert loaded.problems[0].attempts[1].policy == "gemini"

    # Source non viene mutato dal carry_over
    assert len(sim.problems[0].attempts) == 1

    prompt_full = loaded.render_for_prompt(problem_only=False)
    prompt_prob = loaded.render_for_prompt(problem_only=True)
    assert "extend validator for target contract" in prompt_full
    assert "extend validator for target contract" not in prompt_prob
    assert "missing schema check" in prompt_prob


def test_execution_gating_interlock_bounded_and_cases():
    gate = ExecutionGatingInterlock(max_rejections=3)

    # Caso 0: errore terminale visibile
    blocked, reason = gate.check_completion_attempt(
        commands_in_turn=0, output="Traceback (most recent call last): boom"
    )
    assert blocked and "CASE_0_TERMINAL_ERROR" in reason

    # Caso A: errore di parse al turno precedente senza esecuzione successiva
    gate.record_turn(executed_commands=0, had_parse_error=True)
    blocked, reason = gate.check_completion_attempt(commands_in_turn=0, output="ok")
    assert blocked and "CASE_A_PREV_PARSE_ERROR" in reason

    # Caso B: output scartato/troncato
    gate.record_turn(executed_commands=0, had_discarded_output=True)
    blocked, reason = gate.check_completion_attempt(commands_in_turn=0, output="ok")
    assert blocked and "CASE_B_DISCARDED_BLOCK" in reason

    # Dopo 3 rifiuti consecutivi non blocca mai più (evita deadlock)
    blocked, reason = gate.check_completion_attempt(
        commands_in_turn=0, output="HTTP 404 Not Found"
    )
    assert not blocked and reason == ""

    # Feasibility notice (Appendix F.2.2)
    notice = gate.detect_optimization_feasibility_notice(
        "ALL CHECKS PASSED\nscore = 42.5"
    )
    assert notice is not None and "FEASIBILITY, NOT OPTIMALITY" in notice
    assert gate.detect_optimization_feasibility_notice("hello world") is None


def test_mission_controller_records_sim_memory(tmp_path: Path):
    from shared.mission import MissionStore
    from shared.mission_controller import MissionController

    store = MissionStore(tmp_path / "missions")
    mission = store.create("Build a smoke check", ["pass"])
    sim_path = tmp_path / "mission_sim_memory.json"

    def planner(_m, _r):
        return [{"key": "build", "role": "coder", "title": "Build", "instruction": "do it"}]

    def worker(task, _m):
        return {"ok": False, "error_code": "path_missing", "error": "file not found", "model": "qwen4"}

    def verifier(_scope, _m, task=None, outcome=None):
        return {"verdict": "pass", "reason": "ok"}

    ctrl = MissionController(
        store,
        planner=planner,
        worker=worker,
        verifier=verifier,
        budget={"max_steps": 4, "max_task_attempts": 1, "max_tokens_per_task": 1000,
                "max_tokens_per_mission": 5000, "max_wall_s": 60, "max_concurrency": 1,
                "max_replans": 0},
        sim_path=sim_path,
    )
    ctrl.run(mission["id"])

    assert sim_path.exists()
    status = ctrl.status()
    assert status["sim_memory"]["problems"] == 1
    assert status["sim_memory"]["missed_total"] == 1
    loaded = SelfImprovementMemory.load(sim_path)
    assert loaded.problems[0].name == "task:coder:path_missing"
    assert loaded.problems[0].attempts[0].policy == "qwen4"

