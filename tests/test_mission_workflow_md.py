# SPDX-License-Identifier: Apache-2.0
"""Unit tests for `shared/mission_workflow_md.py` (OpenFactory-inspired UX patterns)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from shared.mission import MissionStore
from shared.mission_workflow_md import (
    detect_stalled_missions,
    parse_workflow_markdown,
    render_workflow_markdown,
)


SAMPLE_MD = """# Ship Payment Guard Patch

Objective: Implement and verify SSRF & egress guard update
Criteria:
- All unit tests pass
- Zero secrets leaked

## Build
- By: builder
- Instruction: Write the patch and unit tests inside sandbox
- Next: review

## Review
- By: reviewer
- Instruction: Audit edge cases and verify test evidence
- Next: build, when a finding breaks something
- Next: merge, when nothing is open

## Merge
- By: lead
- Asks: the person, before it goes live
- Instruction: Prepare final approval summary (applied: false)
"""


def test_parse_markdown_workflow_builds_valid_dag_and_hitl_gates():
    parsed = parse_workflow_markdown(SAMPLE_MD, allowed_roles=["coder", "verifier", "repo-analyst"])
    assert parsed["objective"] == "Implement and verify SSRF & egress guard update"
    assert len(parsed["criteria"]) == 2
    tasks = parsed["tasks"]
    assert [t["key"] for t in tasks] == ["build", "review", "merge"]
    assert [t["role"] for t in tasks] == ["coder", "verifier", "verifier"]
    assert tasks[0]["dependencies"] == []
    assert tasks[1]["dependencies"] == ["build"]
    assert tasks[2]["dependencies"] == ["review"]
    assert len(parsed["hitl_gates"]) == 1
    assert parsed["hitl_gates"][0]["step"] == "merge"
    assert len(parsed["review_loops"]) == 1
    assert parsed["review_loops"][0]["from"] == "review" and parsed["review_loops"][0]["to"] == "build"


def test_parse_markdown_workflow_rejects_disallowed_role():
    md = "## Step1\n- By: root-admin\n- Instruction: Nope\n"
    with pytest.raises(ValueError, match="disallowed role"):
        parse_workflow_markdown(md, allowed_roles=["coder", "verifier"])


def test_render_workflow_markdown_roundtrip(tmp_path):
    store = MissionStore(tmp_path)
    parsed = parse_workflow_markdown(SAMPLE_MD)
    m = store.create(parsed["objective"], parsed["criteria"])
    store.set_plan(m["id"], parsed["tasks"])
    rendered = render_workflow_markdown(store.get(m["id"]))
    assert "## Build" in rendered
    assert "- By: coder" in rendered
    assert "- Depends: build" in rendered


def test_detect_stalled_missions_flags_running_and_blocked_past_sla():
    missions = [
        {
            "id": "m-stalled",
            "status": "running",
            "tasks": [
                {"task_id": "t1", "role": "coder", "status": "running", "updated_at": "2026-12-31T08:00:00+00:00"},
            ],
        },
        {
            "id": "m-review-old",
            "status": "blocked",
            "updated_at": "2026-12-31T08:05:00+00:00",
            "tasks": [],
        },
        {
            "id": "m-fresh",
            "status": "running",
            "tasks": [
                {"task_id": "t2", "role": "coder", "status": "running", "updated_at": "2026-12-31T08:25:00+00:00"},
            ],
        },
    ]
    # now = 08:30:00 UTC -> m-stalled idle 30m (1800s), m-review-old waiting 25m (1500s), m-fresh idle 5m (300s)
    from datetime import datetime, timezone
    now_ep = datetime(2026, 12, 31, 8, 30, 0, tzinfo=timezone.utc).timestamp()
    alerts = detect_stalled_missions(missions, now_epoch=now_ep, running_stall_s=900, review_wait_s=900)
    assert len(alerts) == 2
    assert alerts[0]["kind"] == "task_stalled" and alerts[0]["mission_id"] == "m-stalled"
    assert alerts[1]["kind"] == "review_sla_breached" and alerts[1]["mission_id"] == "m-review-old"
