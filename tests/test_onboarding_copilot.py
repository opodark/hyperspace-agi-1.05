# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

from pathlib import Path

from onboarding.catalog import (
    apply_tools_and_skills,
    check_for_updates,
    configure_core_stack,
    export_node_profile,
    get_catalog_state,
    import_node_profile,
    install_app,
    manage_autostart_and_firewall,
    probe_core_stack,
    run_e2e_self_test,
    save_node_settings,
)
from onboarding.node_copilot import (
    ask_copilot,
    collect_diagnostics,
    create_support_ticket,
    probe_hardware,
    probe_preflight,
    probe_runtimes,
    recommend_profile,
    redact_secrets,
)
from onboarding.tray_monitor import collect_live_telemetry, format_tray_tooltip


def test_redact_secrets_strips_tokens_and_keys():
    raw = (
        "Authorization: Bearer super_secret_token_1234567890\n"
        "MCP_CLIENTS=hermes=abcdef0123456789abcdef0123456789abcdef0123456789abcdef\n"
        "secret=GOCSPX-TestSecretValue999999\n"
    )
    cleaned = redact_secrets(raw)
    assert "super_secret_token_1234567890" not in cleaned
    assert "GOCSPX-TestSecretValue999999" not in cleaned
    assert "abcdef0123456789abcdef0123456789abcdef0123456789abcdef" not in cleaned


def test_recommend_profile_tiers():
    omen = recommend_profile({"gpu_backend": "cuda", "vram_gb": 8.0, "ram_total_gb": 32.0})
    assert omen["tier"] == "hybrid-moe"
    assert any("26B" in m for m in omen["recommended_models"])
    assert "Gemma 4 E2B" in omen["copilot_micro_model"]

    mid = recommend_profile({"gpu_backend": "cpu", "vram_gb": 0.0, "ram_total_gb": 7.0})
    assert "Qwen3-1.7B" in mid["copilot_micro_model"]

    mac = recommend_profile({"gpu_backend": "metal", "vram_gb": 16.8, "ram_total_gb": 24.0})
    assert mac["tier"] == "apple-unified"

    tiny = recommend_profile({"gpu_backend": "cpu", "vram_gb": 0.0, "ram_total_gb": 4.0})
    assert tiny["tier"] == "micro-edge"
    assert "Gemma-3-1B" in tiny["copilot_micro_model"]


def test_create_support_ticket_redacts_secrets(tmp_path: Path):
    res = create_support_ticket(
        "Errore porta Bearer secret_token_value_12345",
        "HYPERSPACE_MCP_TOKEN=abcdef1234567890",
        {"hardware": {"os": "Darwin"}, "log_tails": {}},
        tmp_path,
        category="network",
        reply_email="utente@example.com",
    )
    assert res["ok"] is True
    assert res["ticket_id"].startswith("HS-")
    assert res["email_to"] == "info@zerozerocomputer.it"
    assert "mailto:info%40zerozerocomputer.it" in res["mailto_url"]
    assert "secret_token_value_12345" not in res["email_body"]
    ticket_path = Path(res["path"])
    assert ticket_path.exists()
    raw = ticket_path.read_text(encoding="utf-8")
    assert "secret_token_value_12345" not in raw
    assert "abcdef1234567890" not in raw
    assert "<REDACTED>" in raw


def test_collect_diagnostics_redacts_log_files(tmp_path: Path):
    reports = tmp_path / "data" / "reports"
    reports.mkdir(parents=True)
    (reports / "sample.log").write_text(
        "INFO booting node\nHYPERSPACE_MCP_TOKEN=my_real_secret_token_value\n",
        encoding="utf-8",
    )
    bundle = collect_diagnostics(tmp_path)
    assert "hardware" in bundle
    assert "runtimes" in bundle
    assert "sample.log" in bundle["log_tails"]
    joined = "\n".join(bundle["log_tails"]["sample.log"])
    assert "my_real_secret_token_value" not in joined
    assert "<REDACTED>" in joined


def test_ask_copilot_deterministic_fallback():
    diag = {
        "hardware": {"os": "Darwin", "arch": "arm64", "ram_total_gb": 16.0, "gpu_name": "Apple M5", "gpu_backend": "metal"},
        "advisor": recommend_profile({"gpu_backend": "metal", "vram_gb": 11.2, "ram_total_gb": 16.0}),
        "runtimes": {"llama_server": {"is_docker_vulkan_stub": True}},
        "mesh_endpoints": [],
    }
    res = ask_copilot("Quale modello uso?", diag, llm_url="http://127.0.0.1:9")
    assert res["ok"] is True
    assert res["source"] == "deterministic-fallback"
    assert "apple-unified" in res["answer"]
    assert ".docker" in res["answer"]


def test_live_probe_hardware_and_runtimes():
    hw = probe_hardware()
    rt = probe_runtimes(scan_ports=False)
    assert hw["os"] in ("Darwin", "Linux", "Windows")
    assert hw["cpu_cores"] >= 1
    for key in (
        "llama_server",
        "ollama",
        "lm_studio",
        "unsloth_studio",
        "strata",
        "vllm",
        "ace_music",
        "comfyui",
        "open_webui",
        "known_active_ports",
        "listening_ports",
    ):
        assert key in rt


def test_core_configure_opencode_and_hermes_without_secret_leak(tmp_path: Path):
    fake_repo = tmp_path / "repo"
    fake_repo.mkdir()
    (fake_repo / "AGENTS.md").write_text("# agents\n", encoding="utf-8")
    fake_home = tmp_path / "home"
    fake_home.mkdir()

    res = configure_core_stack(fake_repo, direct_router=True, home_dir=fake_home)
    assert res["ok"] is True
    assert res["base_url"] == "http://127.0.0.1:8889/v1"
    assert res["configured"]["hermes"]["token_configured"] is True

    oc_cfg = fake_home / ".config" / "opencode" / "opencode.jsonc"
    assert oc_cfg.is_file()
    assert "http://127.0.0.1:8889/v1" in oc_cfg.read_text(encoding="utf-8")

    # Hermes home on Darwin/Linux is ~/.hermes; on Windows could check %LOCALAPPDATA% only when home_dir == Path.home()
    hermes_cfg = fake_home / ".hermes" / "config.yaml"
    hermes_env = fake_home / ".hermes" / ".env"
    assert hermes_cfg.is_file()
    assert hermes_env.is_file()
    assert "HYPERSPACE_MCP_TOKEN=" in hermes_env.read_text(encoding="utf-8")

    repo_env = (fake_repo / ".env").read_text(encoding="utf-8")
    assert "MCP_ENABLED=true" in repo_env
    assert "MCP_CLIENTS=" in repo_env

    core_state = probe_core_stack(fake_repo, {"known_active_ports": {}}, home_dir=fake_home)
    assert core_state["opencode"]["configured"] is True
    assert core_state["hermes"]["configured"] is True
    assert core_state["hermes"]["mcp_token_configured"] is True


def test_catalog_and_apply_tools_syncs_skills(tmp_path: Path):
    fake_repo = tmp_path / "repo"
    (fake_repo / ".agents" / "skills" / "humanizer").mkdir(parents=True)
    (fake_repo / ".agents" / "skills" / "humanizer" / "SKILL.md").write_text("# Humanizer\n", encoding="utf-8")
    (fake_repo / "config").mkdir(parents=True)
    (fake_repo / "config" / "mcp_servers.json").write_text('{"mcpServers":{}}\n', encoding="utf-8")

    fake_home = tmp_path / "home"
    fake_home.mkdir()

    state = get_catalog_state(fake_repo, {"known_active_ports": {}}, home_dir=fake_home)
    app_ids = {a["id"] for a in state["apps"]}
    tool_ids = {t["id"] for t in state["tools_and_skills"]}
    assert {"opencode", "hermes", "ollama", "llama_cpp", "tailscale", "comfyui", "ace_step"}.issubset(app_ids)
    assert {"officecli", "anydoc", "humanizer", "mcp-bundle", "google-workspace"}.issubset(tool_ids)

    applied = apply_tools_and_skills(
        ["humanizer", "mcp-bundle", "google-workspace", "nonexistent-tool"],
        fake_repo,
        home_dir=fake_home,
    )
    assert applied["ok"] is True
    assert applied["selected"] == ["humanizer", "mcp-bundle", "google-workspace"]
    assert applied["unknown"] == ["nonexistent-tool"]
    assert (fake_home / ".config" / "opencode" / "skills" / "humanizer" / "SKILL.md").is_file()
    assert (fake_home / ".hermes" / "skills" / "humanizer" / "SKILL.md").is_file()
    assert (fake_home / ".hyperspace" / "mcp_servers.json").is_file()
    assert (fake_home / ".hyperspace" / "node_profile.json").is_file()


def test_install_app_rejects_unknown():
    res = install_app("evil-app;rm -rf", Path("."))
    assert res["ok"] is False
    assert "sconosciuta" in res["error"].lower()


def test_preflight_presets_settings_export_import_and_e2e(tmp_path: Path):
    fake_repo = tmp_path / "repo"
    (fake_repo / ".agents" / "skills" / "humanizer").mkdir(parents=True)
    (fake_repo / ".agents" / "skills" / "humanizer" / "SKILL.md").write_text("# Humanizer\n", encoding="utf-8")
    (fake_repo / "scripts").mkdir(parents=True)
    (fake_repo / "scripts" / "node_v1_router.py").write_text("# router\n", encoding="utf-8")
    fake_home = tmp_path / "home"
    fake_home.mkdir()

    hw = probe_hardware()
    assert "disk_free_gb" in hw
    pf = probe_preflight(hw)
    assert "disk_ok" in pf

    adv = recommend_profile({"gpu_backend": "cpu", "vram_gb": 0.0, "ram_total_gb": 8.0})
    assert adv["ollama_pull_tag"] == "gemma4:e2b"

    ws_target = fake_home / "MyStudioData"
    saved = save_node_settings(
        {
            "node_name": "pc-ufficio-01",
            "node_role": "ufficio",
            "workspace_dir": str(ws_target),
            "offline_only": True,
        },
        fake_repo,
        home_dir=fake_home,
    )
    assert saved["ok"] is True
    assert (ws_target / "office").is_dir()
    assert (ws_target / "audio").is_dir()

    upd = check_for_updates(fake_repo, home_dir=fake_home)
    assert upd["ok"] is False
    assert upd["offline_only"] is True

    state = get_catalog_state(fake_repo, {"known_active_ports": {}}, home_dir=fake_home)
    assert len(state["presets"]) == 4
    assert any(a["id"] == "ffmpeg" for a in state["apps"])
    assert any(t["id"] == "unlimited-ocr" for t in state["tools_and_skills"])

    exported = export_node_profile(fake_repo, home_dir=fake_home)
    assert exported["node_settings"]["node_name"] == "pc-ufficio-01"
    exported["selected_tools"] = ["humanizer", "bad-unknown"]

    imported = import_node_profile(exported, fake_repo, home_dir=fake_home)
    assert imported["ok"] is True
    assert imported["tools_result"]["selected"] == ["humanizer"]

    e2e = run_e2e_self_test(fake_repo, home_dir=fake_home)
    assert "duration_ms" in e2e
    assert any(s["id"] == "workspace_disk" and s["status"] == "pass" for s in e2e["steps"])

    st = manage_autostart_and_firewall("status", fake_repo, home_dir=fake_home)
    assert "enabled" in st


def test_live_telemetry_and_tray_tooltip(tmp_path: Path):
    tel = collect_live_telemetry(tmp_path, scan_ports=False)
    assert "resources" in tel
    assert "ports" in tel
    assert "mesh" in tel
    assert tel["resources"]["ram_total_gb"] >= 0.0
    assert tel["resources"]["cpu_cores"] >= 1
    tip = format_tray_tooltip(tel)
    assert "HyperSpace v1.06" in tip
    assert len(tip) <= 124
