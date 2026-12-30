# SPDX-License-Identifier: Apache-2.0
"""Unit test per scripts/diagnostics/mesh_cluster_ctl.py."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
MOD_PATH = ROOT / "scripts" / "diagnostics" / "mesh_cluster_ctl.py"
spec = importlib.util.spec_from_file_location("mesh_cluster_ctl", MOD_PATH)
assert spec and spec.loader
ctl = importlib.util.module_from_spec(spec)
sys.modules["mesh_cluster_ctl"] = ctl
spec.loader.exec_module(ctl)


def test_parse_nvidia_smi_csv_valid_and_invalid():
    parsed = ctl.parse_nvidia_smi_csv("NVIDIA GeForce RTX 3070 Laptop GPU, 6043, 8192, 12, 61\n")
    assert parsed["ok"] is True
    assert parsed["memory_used_mib"] == 6043
    assert parsed["memory_total_mib"] == 8192
    assert parsed["utilization_gpu_pct"] == 12
    assert parsed["temperature_c"] == 61

    bad = ctl.parse_nvidia_smi_csv("")
    assert bad["ok"] is False

    bad2 = ctl.parse_nvidia_smi_csv("only,two")
    assert bad2["ok"] is False


def test_build_probe_command_allowlist_and_injection_guard():
    node, cmd = ctl.build_probe_command("hpomen", "gpu")
    assert node.name == "hpomen"
    assert "nvidia-smi" in cmd

    node_l, cmd_l = ctl.build_probe_command("hpomen", "lop3")
    assert node_l.name == "hpomen"
    assert "/v1/lop3/health" in cmd_l

    with pytest.raises(ValueError):
        ctl.build_probe_command("hpomen; whoami", "gpu")
    with pytest.raises(ValueError):
        ctl.build_probe_command("hpomen", "shell")
    with pytest.raises(ValueError):
        ctl.build_probe_command("unknown", "git")


def test_restart_router_dry_run_never_mutates():
    calls = []

    def fake_ssh(*args, **kwargs):
        calls.append((args, kwargs))
        return 0, "", ""

    res = ctl.restart_router("all", apply=False, ssh_runner=fake_ssh)
    assert res["ok"] is True
    assert res["dry_run"] is True
    assert res["mutated"] is False
    assert calls == []
    assert len(res["targets"]) == 2


def test_restart_router_apply_runs_upload_restart_health():
    calls = []
    scp_calls = []

    def fake_scp(local_path, remote_spec, timeout=20.0):
        scp_calls.append((str(local_path), remote_spec))
        return 0, "ok", ""

    def fake_ssh(target, cmd, stdin_bytes=None, timeout=15.0):
        calls.append((target, "Stop-Process" in cmd, "Win32_Process" in cmd))
        return 0, "ok", ""

    def fake_get(url, timeout=4.0):
        return True, {"ok": True, "upstream_count": 1}

    res = ctl.restart_router(
        "hpomen",
        apply=True,
        scp_runner=fake_scp,
        ssh_runner=fake_ssh,
        http_getter=fake_get,
    )
    assert res["ok"] is True
    assert res["mutated"] is True
    assert len(scp_calls) == 1
    assert "node_v1_router.py" in scp_calls[0][1]
    assert len(calls) == 1
    assert calls[0][1] is True   # Stop-Process
    assert calls[0][2] is True   # WMI Win32_Process detached create
    assert res["results"][0]["upstream_count"] == 1


def test_sync_git_dry_run_never_mutates():
    calls = []

    def fake_ssh(*args, **kwargs):
        calls.append(args)
        return 0, "", ""

    res = ctl.sync_git("all", apply=False, ssh_runner=fake_ssh)
    assert res["ok"] is True
    assert res["dry_run"] is True
    assert res["mutated"] is False
    assert calls == []
    assert len(res["targets"]) == 2
