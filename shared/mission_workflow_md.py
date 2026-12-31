# SPDX-License-Identifier: Apache-2.0
"""Declarative Markdown Workflows & Stall/SLA Watchdog for Mission Control.

Ported UX patterns inspired by `AgentlyLabs/OpenFactory` (MIT), zero external deps:
  1. `parse_workflow_markdown(text)`: parses human-readable Markdown workflow specs
     (`## Step`, `- By:`, `- Next:`, `- Depends:`, `- Asks:`, `- Instruction:`)
     into a validated HyperSpace Mission Control task DAG (`validate_dag`).
  2. `render_workflow_markdown(mission)`: renders any MissionStore record back
     into readable Markdown for end-users / clients.
  3. `detect_stalled_missions(missions)`: deterministic watchdog flagging
     stalled `running` tasks and `blocked` HITL reviews exceeding SLA thresholds.
"""
from __future__ import annotations

import re
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence

from shared.mission import validate_dag

ROLE_ALIASES = {
    "builder": "coder",
    "developer": "coder",
    "dev": "coder",
    "reviewer": "verifier",
    "auditor": "verifier",
    "lead": "verifier",
    "analyst": "repo-analyst",
    "researcher": "repo-analyst",
    "memory": "memory-agent",
    "ops": "ops-agent",
}


def _slug(text: str, fallback: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", str(text or "").strip().lower()).strip("-")
    return s[:64] or fallback


def _parse_iso_epoch(raw: Any) -> Optional[float]:
    s = str(raw or "").strip()
    if not s:
        return None
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    except ValueError:
        return None


def parse_workflow_markdown(
    markdown_text: str,
    *,
    allowed_roles: Optional[Sequence[str]] = None,
) -> Dict[str, Any]:
    """Parse a readable Markdown workflow into a validated Mission Control DAG."""
    lines = str(markdown_text or "").splitlines()
    title = ""
    objective = ""
    criteria: List[str] = []
    steps: List[Dict[str, Any]] = []
    cur: Optional[Dict[str, Any]] = None
    in_criteria = False

    for raw_line in lines:
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("# ") and not title:
            title = line[2:].strip()
            in_criteria = False
            continue
        if line.startswith("## "):
            in_criteria = False
            heading = line[3:].strip()
            cur = {
                "key": _slug(heading, f"step-{len(steps) + 1}"),
                "title": heading,
                "role": "coder",
                "instruction": "",
                "dependencies": [],
                "next_targets": [],
                "asks": "",
                "max_attempts": 2,
            }
            steps.append(cur)
            continue

        if cur is None:
            low = line.lower()
            if low.startswith("objective:"):
                objective = line.split(":", 1)[1].strip()
                in_criteria = False
            elif low.startswith("criteria:"):
                in_criteria = True
            elif in_criteria and line.startswith(("-", "*")):
                item = line.lstrip("-* ").strip()
                if item:
                    criteria.append(item)
            continue

        # Inside a `## Step` block
        m_kv = re.match(r"^[-*]\s*([A-Za-z][A-Za-z _-]{0,24})\s*:\s*(.+)$", line)
        if m_kv:
            k = m_kv.group(1).strip().lower().replace(" ", "_")
            v = m_kv.group(2).strip()
            if k in ("by", "role"):
                raw_role = v.lower().strip()
                cur["role"] = ROLE_ALIASES.get(raw_role, raw_role)
            elif k in ("instruction", "do", "task"):
                cur["instruction"] = v
            elif k in ("depends", "after", "requires"):
                deps = [_slug(d, "") for d in re.split(r"[,;]+", v) if d.strip()]
                cur["dependencies"].extend([d for d in deps if d])
            elif k == "next":
                # Supports `- Next: merge, when nothing is open`
                target = v.split(",", 1)[0].strip()
                slug_t = _slug(target, "")
                if slug_t:
                    cur["next_targets"].append((slug_t, v))
            elif k in ("asks", "approval", "gate"):
                cur["asks"] = v
            elif k in ("max_attempts", "attempts", "retries"):
                try:
                    cur["max_attempts"] = max(1, min(3, int(re.findall(r"\d+", v)[0])))
                except (IndexError, ValueError):
                    pass
        elif not cur["instruction"]:
            cur["instruction"] = line

    if not steps:
        raise ValueError("workflow markdown must declare at least one '## Step' heading")

    step_by_key = {s["key"]: s for s in steps}
    hitl_gates: List[Dict[str, str]] = []
    has_explicit_edges = any(s["dependencies"] or s["next_targets"] for s in steps)

    # Translate forward `- Next:` pointers into backward DAG `dependencies`
    # (skipping backward retry loops like `review -> build`, recorded as review_loops)
    order_idx = {s["key"]: i for i, s in enumerate(steps)}
    review_loops: List[Dict[str, str]] = []
    for s in steps:
        for target_key, raw_rule in s["next_targets"]:
            if target_key not in step_by_key:
                raise ValueError(f"step '{s['key']}' references unknown next step '{target_key}'")
            if order_idx[target_key] <= order_idx[s["key"]]:
                review_loops.append({"from": s["key"], "to": target_key, "rule": raw_rule})
            else:
                if s["key"] not in step_by_key[target_key]["dependencies"]:
                    step_by_key[target_key]["dependencies"].append(s["key"])

    # If no explicit edges were written, chain steps sequentially
    if not has_explicit_edges and len(steps) > 1:
        for i in range(1, len(steps)):
            steps[i]["dependencies"].append(steps[i - 1]["key"])

    allowed_set = set(allowed_roles) if allowed_roles else None
    tasks: List[Dict[str, Any]] = []
    for s in steps:
        role = s["role"]
        if allowed_set is not None and role not in allowed_set:
            raise ValueError(f"step '{s['key']}' uses disallowed role '{role}'")
        if s["asks"]:
            hitl_gates.append({"step": s["key"], "asks": s["asks"]})
        instr = s["instruction"] or f"Execute step '{s['title']}'"
        if s["asks"]:
            instr = f"{instr} [HUMAN GATE: {s['asks']}]"
        tasks.append({
            "key": s["key"],
            "role": role,
            "title": s["title"],
            "instruction": instr,
            "dependencies": list(dict.fromkeys(s["dependencies"])),
            "max_attempts": s["max_attempts"],
        })

    # Validate DAG acyclicity and dependency integrity using MissionStore's canonical checker
    validate_dag(tasks)

    return {
        "title": title or objective or "Markdown Workflow",
        "objective": objective or title or f"Execute workflow ({len(tasks)} steps)",
        "criteria": criteria,
        "tasks": tasks,
        "hitl_gates": hitl_gates,
        "review_loops": review_loops,
    }


def render_workflow_markdown(mission: Dict[str, Any]) -> str:
    """Render a persisted MissionStore record back into readable Markdown."""
    lines = [
        f"# {mission.get('objective') or mission.get('id') or 'Mission'}",
        "",
    ]
    criteria = mission.get("success_criteria") or []
    if criteria:
        lines.append("Criteria:")
        for c in criteria:
            lines.append(f"- {c}")
        lines.append("")

    for task in mission.get("tasks") or []:
        title = task.get("title") or task.get("key") or task.get("task_id") or "Step"
        lines.append(f"## {title}")
        lines.append(f"- By: {task.get('role') or 'coder'}")
        deps = task.get("dependencies") or []
        if deps:
            lines.append(f"- Depends: {', '.join(deps)}")
        lines.append(f"- Max attempts: {task.get('max_attempts', 2)}")
        if task.get("instruction"):
            lines.append(f"- Instruction: {task['instruction']}")
        lines.append("")
    return "\n".join(lines).strip() + "\n"


def detect_stalled_missions(
    missions: Sequence[Dict[str, Any]],
    *,
    now_epoch: Optional[float] = None,
    running_stall_s: float = 900.0,
    review_wait_s: float = 900.0,
) -> List[Dict[str, Any]]:
    """Deterministic stall & HITL review SLA watchdog across active missions."""
    now = float(time.time() if now_epoch is None else now_epoch)
    alerts: List[Dict[str, Any]] = []

    for m in missions:
        if not isinstance(m, dict):
            continue
        mid = str(m.get("id") or "")
        status = str(m.get("status") or "")

        if status == "running":
            for t in m.get("tasks") or []:
                if t.get("status") != "running":
                    continue
                ref_ts = _parse_iso_epoch(t.get("updated_at") or t.get("started_at"))
                if ref_ts is None:
                    continue
                idle = max(0.0, now - ref_ts)
                if idle >= running_stall_s:
                    alerts.append({
                        "kind": "task_stalled",
                        "severity": "warn",
                        "mission_id": mid,
                        "task_id": t.get("task_id") or t.get("key"),
                        "role": t.get("role", ""),
                        "idle_seconds": int(idle),
                        "threshold_seconds": int(running_stall_s),
                        "recommended_action": "reclaim_or_cancel",
                    })
        elif status == "blocked":
            ref_ts = _parse_iso_epoch(m.get("updated_at"))
            if ref_ts is not None:
                wait_s = max(0.0, now - ref_ts)
                if wait_s >= review_wait_s:
                    alerts.append({
                        "kind": "review_sla_breached",
                        "severity": "info",
                        "mission_id": mid,
                        "task_id": None,
                        "role": "human",
                        "idle_seconds": int(wait_s),
                        "threshold_seconds": int(review_wait_s),
                        "recommended_action": "operator_review_required",
                    })

    alerts.sort(key=lambda a: a["idle_seconds"], reverse=True)
    return alerts
