# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

from pathlib import Path

from onboarding.node_copilot import (
    ask_copilot,
    collect_diagnostics,
    create_support_ticket,
    probe_hardware,
    probe_runtimes,
    recommend_profile,
    redact_secrets,
)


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
    )
    assert res["ok"] is True
    assert res["ticket_id"].startswith("HS-")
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
