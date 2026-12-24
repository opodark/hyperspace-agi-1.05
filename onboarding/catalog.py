# SPDX-License-Identifier: Apache-2.0
"""HyperSpace v1.06 Onboarding Catalog, Core Provisioning (OpenCode + Hermes), Presets & Diagnostics."""
from __future__ import annotations

import json
import os
import platform
import re
import secrets
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Tuple

try:
    from onboarding.node_copilot import (
        probe_hardware,
        probe_preflight,
        probe_runtimes,
        redact_secrets,
    )
except ImportError:
    from node_copilot import (  # type: ignore[no-redef]
        probe_hardware,
        probe_preflight,
        probe_runtimes,
        redact_secrets,
    )


APP_VERSION = "1.06"
GITHUB_RELEASES_API = "https://api.github.com/repos/opodark/hyperspace-agi-1.02/releases/latest"
GITHUB_RELEASES_URL = "https://github.com/opodark/hyperspace-agi-1.02/releases"

_MANAGED_CLIENT_AGENTS = (
    ("agents", ".agents/skills"),
    ("opencode", ".config/opencode/skills"),
    ("hermes", ".hermes/skills"),
    ("claude", ".claude/skills"),
    ("antigravity", ".gemini/antigravity/skills"),
)

_ALLOWED_ROLES = {"ufficio", "worker-gpu", "studio-media", "hub"}

# ---------------------------------------------------------------------------
# 1-Click Role Presets
# ---------------------------------------------------------------------------

PRESET_PROFILES: Dict[str, Dict[str, Any]] = {
    "ufficio": {
        "id": "ufficio",
        "label": "🏢 Ufficio & Azienda",
        "role": "ufficio",
        "tools": [
            "officecli",
            "anydoc",
            "pdf-inspector",
            "unlimited-ocr",
            "humanizer",
            "mcp-bundle",
            "scrapling-parser",
            "handoff",
        ],
        "summary": "Documenti Word/Excel/PPT, OCR locale fatture, PDF inspector, riscrittura testi e MCP.",
    },
    "creator": {
        "id": "creator",
        "label": "🎵 Creator Audio/Video/Img",
        "role": "studio-media",
        "tools": [
            "reel-editor",
            "youtube-publisher",
            "comfy-ipadapter-gguf",
            "instagram-connector",
            "marketing-psychology",
            "unslop-anything",
            "mcp-bundle",
        ],
        "summary": "Studio musicale, immagini ComfyUI, montaggio vinile/spettrogrammi e export social.",
    },
    "dev_mesh": {
        "id": "dev_mesh",
        "label": "⚡ Dev & Mesh",
        "role": "worker-gpu",
        "tools": [
            "mcp-bundle",
            "github-connector",
            "scrapling-parser",
            "chrome-extension",
            "cli-hub-meta-skill",
            "anatomy",
            "unslop-anything",
            "handoff",
        ],
        "summary": "Coding locale/mesh su OpenCode + Hermes, GitHub, diagrammi SVG, browser bridge e UX audit.",
    },
    "light_edge": {
        "id": "light_edge",
        "label": "🪶 PC Leggero",
        "role": "ufficio",
        "tools": [
            "anydoc",
            "humanizer",
            "mcp-bundle",
            "handoff",
        ],
        "summary": "Solo Micro-Copilot locale, lettura documenti e collegamento verso i nodi potenti della mesh.",
    },
}

# ---------------------------------------------------------------------------
# Whitelisted catalogs: Apps to install vs Optional Tools & Skills to check
# ---------------------------------------------------------------------------

APP_CATALOG: List[Dict[str, Any]] = [
    {
        "id": "opencode",
        "name": "OpenCode CLI",
        "group": "core",
        "runtime_key": "opencode",
        "summary": "Agent & coding CLI collegato al Control Plane (:8085) e al router mesh (:8889).",
        "url": "https://opencode.ai",
        "commands": {
            "Darwin": ["brew", "install", "anomalyco/tap/opencode"],
            "Windows": ["npm", "install", "-g", "opencode-ai"],
            "Linux": ["npm", "install", "-g", "opencode-ai"],
        },
        "fallback_cmd": "npm install -g opencode-ai",
    },
    {
        "id": "hermes",
        "name": "Hermes Agent",
        "group": "core",
        "runtime_key": "hermes",
        "summary": "Agente con memoria persistente e ponte MCP nativo verso HyperSpace.",
        "url": "https://github.com/NousResearch/hermes-agent",
        "commands": {
            "Darwin": ["pip", "install", "-U", "hermes-agent"],
            "Windows": ["pip", "install", "-U", "hermes-agent"],
            "Linux": ["pip", "install", "-U", "hermes-agent"],
        },
        "fallback_cmd": "pip install -U hermes-agent",
    },
    {
        "id": "ollama",
        "name": "Ollama",
        "group": "runtime",
        "runtime_key": "ollama",
        "summary": "Engine locale plug-and-play per modelli Micro-Copilot (Gemma 4, Qwen3) su porta :11434.",
        "url": "https://ollama.com/download",
        "commands": {
            "Darwin": ["brew", "install", "--cask", "ollama"],
            "Windows": ["winget", "install", "-e", "--id", "Ollama.Ollama", "--accept-package-agreements", "--accept-source-agreements"],
            "Linux": [],
        },
        "fallback_cmd": "winget install Ollama.Ollama  (oppure https://ollama.com/download)",
    },
    {
        "id": "llama_cpp",
        "name": "llama.cpp (llama-server)",
        "group": "runtime",
        "runtime_key": "llama_server",
        "summary": "Inference engine CUDA/Metal ad alte prestazioni per modelli GGUF MoE (Gemma 4 26B-A4B, Qwen 4).",
        "url": "https://github.com/ggml-org/llama.cpp/releases",
        "commands": {
            "Darwin": ["brew", "install", "llama.cpp"],
            "Windows": ["winget", "install", "-e", "--id", "ggml.llamacpp", "--accept-package-agreements", "--accept-source-agreements"],
            "Linux": [],
        },
        "fallback_cmd": "Scarica la release CUDA/Metal nativa da https://github.com/ggml-org/llama.cpp/releases",
    },
    {
        "id": "tailscale",
        "name": "Tailscale Mesh VPN",
        "group": "mesh",
        "runtime_key": "tailscale",
        "summary": "Rete cifrata zero-config (100.64.x.x) per collegare OMEN, ASUS, Mac e nodi remoti.",
        "url": "https://tailscale.com/download",
        "commands": {
            "Darwin": ["brew", "install", "--cask", "tailscale"],
            "Windows": ["winget", "install", "-e", "--id", "Tailscale.Tailscale", "--accept-package-agreements", "--accept-source-agreements"],
            "Linux": [],
        },
        "fallback_cmd": "winget install Tailscale.Tailscale  (oppure https://tailscale.com/download)",
    },
    {
        "id": "ffmpeg",
        "name": "FFmpeg",
        "group": "studio",
        "bin": "ffmpeg",
        "summary": "Elaborazione audio/video locale indispensabile per ACE-Step, sottotitoli e Reel Studio.",
        "url": "https://ffmpeg.org/download.html",
        "commands": {
            "Darwin": ["brew", "install", "ffmpeg"],
            "Windows": ["winget", "install", "-e", "--id", "Gyan.FFmpeg", "--accept-package-agreements", "--accept-source-agreements"],
            "Linux": [],
        },
        "fallback_cmd": "winget install Gyan.FFmpeg  /  brew install ffmpeg",
    },
    {
        "id": "whisper",
        "name": "Whisper (Trascrizione Offline)",
        "group": "studio",
        "bin": "whisper-cli",
        "summary": "Trascrizione vocale offline di riunioni, appunti vocali e sottotitoli video.",
        "url": "https://github.com/ggml-org/whisper.cpp",
        "commands": {
            "Darwin": ["brew", "install", "whisper-cpp"],
            "Windows": ["pip", "install", "-U", "faster-whisper"],
            "Linux": ["pip", "install", "-U", "faster-whisper"],
        },
        "fallback_cmd": "brew install whisper-cpp  /  pip install -U faster-whisper",
    },
    {
        "id": "libreoffice_ocr",
        "name": "LibreOffice + Tesseract OCR",
        "group": "office",
        "bin": "soffice",
        "summary": "Conversione PDF fedele da Office e OCR locale per fatture e documenti scansionati.",
        "url": "https://www.libreoffice.org/download/",
        "commands": {
            "Darwin": ["brew", "install", "--cask", "libreoffice"],
            "Windows": ["winget", "install", "-e", "--id", "TheDocumentFoundation.LibreOffice", "--accept-package-agreements", "--accept-source-agreements"],
            "Linux": [],
        },
        "fallback_cmd": "winget install TheDocumentFoundation.LibreOffice  /  brew install --cask libreoffice",
    },
    {
        "id": "nodejs_uv",
        "name": "Node.js + uv (Prerequisiti CLI)",
        "group": "core",
        "bin": "node",
        "summary": "Toolchain rapida per server MCP, officecli, OpenCode e ambienti Python isolati.",
        "url": "https://nodejs.org/",
        "commands": {
            "Darwin": ["brew", "install", "node", "uv"],
            "Windows": ["winget", "install", "-e", "--id", "OpenJS.NodeJS.LTS", "--accept-package-agreements", "--accept-source-agreements"],
            "Linux": [],
        },
        "fallback_cmd": "winget install OpenJS.NodeJS.LTS  (e pip install uv)",
    },
    {
        "id": "comfyui",
        "name": "ComfyUI (Image Studio)",
        "group": "studio",
        "runtime_key": "comfyui",
        "summary": "Pipeline generazione immagini locale o remota su porta :8188.",
        "url": "https://www.comfy.org/download",
        "commands": {"Darwin": [], "Windows": [], "Linux": []},
        "fallback_cmd": "Installa ComfyUI Desktop da https://www.comfy.org/download o avvia su :8188",
    },
    {
        "id": "ace_step",
        "name": "ACE-Step (Audio & Musica)",
        "group": "studio",
        "runtime_key": "ace_music",
        "summary": "Studio generazione brani musicali GPU/mesh collegato su :23765/:23766.",
        "url": "https://github.com/ace-step/ACE-Step",
        "commands": {"Darwin": [], "Windows": [], "Linux": []},
        "fallback_cmd": "Avvia il worker integrations/ace_step su porta :23765/:23766",
    },
    {
        "id": "strata_unsloth_gui",
        "name": "Unsloth / Strata / LM Studio",
        "group": "runtime",
        "runtime_key": "strata",
        "summary": "Rileva runtime grafici desktop (Unsloth :8888, Strata :47832, LM Studio :1234).",
        "url": "https://unsloth.ai",
        "commands": {"Darwin": [], "Windows": [], "Linux": []},
        "fallback_cmd": "Avvia Unsloth Studio, Strata Desktop o LM Studio: il Router :8889 li aggancia da solo.",
    },
    {
        "id": "open_webui",
        "name": "Open WebUI (Opzionale)",
        "group": "ui",
        "runtime_key": "open_webui",
        "summary": "Chat WebUI compatibile con il router :8889 (opzionale se usi OpenCode/Hermes).",
        "url": "https://github.com/open-webui/open-webui",
        "commands": {
            "Darwin": ["pip", "install", "-U", "open-webui"],
            "Windows": ["pip", "install", "-U", "open-webui"],
            "Linux": ["pip", "install", "-U", "open-webui"],
        },
        "fallback_cmd": "pip install -U open-webui && open-webui serve --port 3000",
    },
]

TOOL_SKILL_CATALOG: List[Dict[str, Any]] = [
    # --- Office & Documenti ---
    {
        "id": "officecli",
        "name": "officecli (Word/Excel/PPT)",
        "category": "office",
        "kind": "tool+skill",
        "recommended": True,
        "skill_name": "officecli",
        "summary": "Creazione, editing DOM e validazione OpenXML (.docx, .xlsx, .pptx) senza Office.",
    },
    {
        "id": "anydoc",
        "name": "anydoc (PDF & Documenti)",
        "category": "office",
        "kind": "tool",
        "recommended": True,
        "vendor_dir": "anydoc",
        "summary": "Estrazione testo e conversione strutturata da PDF e documenti multi-formato.",
    },
    {
        "id": "pdf-inspector",
        "name": "PDF Inspector (Testo vs Scan)",
        "category": "office",
        "kind": "tool",
        "recommended": True,
        "repo_file": "shared/webui_custom_tools/ufficio_pdf_inspector.py",
        "summary": "Classifica subito se un PDF ha testo selezionabile o richiede OCR locale.",
    },
    {
        "id": "unlimited-ocr",
        "name": "Unlimited OCR (Locale offline)",
        "category": "office",
        "kind": "tool",
        "recommended": True,
        "repo_file": "shared/webui_custom_tools/ufficio_unlimited_ocr.py",
        "summary": "OCR illimitato locale per fatture, contratti e immagini senza invii cloud.",
    },
    {
        "id": "cli-hub-meta-skill",
        "name": "CLI-Hub Meta-Skill",
        "category": "office",
        "kind": "skill",
        "recommended": False,
        "skill_name": "cli-hub-meta-skill",
        "summary": "Scoperta CLI agent-native per LibreOffice, GIMP, Blender, Mermaid e oltre 100 tool.",
    },
    {
        "id": "humanizer",
        "name": "Humanizer (Scrittura naturale)",
        "category": "office",
        "kind": "skill",
        "recommended": True,
        "skill_name": "humanizer",
        "summary": "Rimuove i tic artificiali da testi e report preservando dati, numeri e citazioni.",
    },
    {
        "id": "anatomy",
        "name": "Anatomy (Diagrammi SVG)",
        "category": "office",
        "kind": "skill",
        "recommended": False,
        "skill_name": "anatomy",
        "summary": "Genera diagrammi isometrici interattivi SVG per doc tecniche e presentazioni.",
    },
    {
        "id": "marketing-psychology",
        "name": "Marketing Psychology",
        "category": "office",
        "kind": "skill",
        "recommended": False,
        "skill_name": "marketing-psychology",
        "summary": "Modelli decisionali, pricing e copy per landing, email e presentazioni commerciali.",
    },
    {
        "id": "unslop-anything",
        "name": "Unslop Anything (UX Polish)",
        "category": "office",
        "kind": "skill",
        "recommended": False,
        "skill_name": "unslop-anything",
        "summary": "Audit UX/UI per ripulire app e pagine web dall'effetto template generico.",
    },
    {
        "id": "job-radar",
        "name": "Job Radar (Triage Offerte)",
        "category": "office",
        "kind": "tool+skill",
        "recommended": False,
        "skill_name": "job-radar",
        "summary": "Monitoraggio offerte lavoro su feed pubblici con preparazione dossier guidata.",
    },
    # --- Connettori & Knowledge ---
    {
        "id": "mcp-bundle",
        "name": "MCP Servers Bundle",
        "category": "connectors",
        "kind": "connector",
        "recommended": True,
        "config_file": "config/mcp_servers.json",
        "summary": "Collega i server MCP base (Control Plane, memoria, ricerca) a OpenCode e Hermes.",
    },
    {
        "id": "seo-gsc-mcp",
        "name": "SEO / GEO + Search Console MCP",
        "category": "connectors",
        "kind": "connector",
        "recommended": False,
        "requires_auth": True,
        "config_file": "config/mcp_servers.json",
        "summary": "Audit GEO/AEO e query reali Google Search Console per siti aziendali.",
    },
    {
        "id": "chrome-extension",
        "name": "Chrome Extension Bridge",
        "category": "connectors",
        "kind": "connector",
        "recommended": False,
        "integration_dir": "integrations/chrome-extension",
        "summary": "Invia pagine web, note e selezioni dal browser dritto a Hermes e Control Plane.",
    },
    {
        "id": "scrapling-parser",
        "name": "Scrapling Parser (Web -> MD)",
        "category": "connectors",
        "kind": "skill",
        "recommended": True,
        "skill_name": "scrapling-parser",
        "summary": "Estrae contenuto pulito in Markdown da pagine web pubbliche o HTML locali.",
    },
    {
        "id": "last30days",
        "name": "Last30Days (Trend Intelligence)",
        "category": "connectors",
        "kind": "skill",
        "recommended": False,
        "skill_name": "last30days",
        "summary": "Ricerca opinioni e trend degli ultimi 30 giorni su Reddit, HN, GitHub e web.",
    },
    {
        "id": "google-workspace",
        "name": "Google Workspace Connector",
        "category": "connectors",
        "kind": "connector",
        "recommended": False,
        "requires_auth": True,
        "connector_file": "control-plane/connectors/google.py",
        "summary": "Integrazione Drive, Gmail, Calendar e Docs (richiede credenziali OAuth).",
    },
    {
        "id": "microsoft-365",
        "name": "Microsoft 365 Connector",
        "category": "connectors",
        "kind": "connector",
        "recommended": False,
        "requires_auth": True,
        "connector_file": "control-plane/connectors/office365.py",
        "summary": "Integrazione Outlook, OneDrive e Graph API (richiede token tenant M365).",
    },
    {
        "id": "github-connector",
        "name": "GitHub Connector",
        "category": "connectors",
        "kind": "connector",
        "recommended": False,
        "requires_auth": True,
        "connector_file": "control-plane/connectors/github.py",
        "summary": "Accesso repository, issue e pull request (richiede token GitHub personale).",
    },
    {
        "id": "instagram-connector",
        "name": "Instagram Connector",
        "category": "connectors",
        "kind": "connector",
        "recommended": False,
        "requires_auth": True,
        "connector_file": "control-plane/connectors/instagram.py",
        "summary": "Gestione media e risposte social (richiede token account creator/business).",
    },
    {
        "id": "telegram-worker",
        "name": "Telegram Worker",
        "category": "connectors",
        "kind": "connector",
        "recommended": False,
        "requires_auth": True,
        "integration_dir": "integrations/telegram-worker",
        "summary": "Notifiche e comandi remoti via bot Telegram (richiede bot token).",
    },
    {
        "id": "discord-irc-bot",
        "name": "Discord / IRC Team Bot",
        "category": "connectors",
        "kind": "connector",
        "recommended": False,
        "requires_auth": True,
        "repo_file": "scripts/discord_bot.py",
        "summary": "Ponte notifiche e richieste verso stanze Discord o IRC di squadra.",
    },
    {
        "id": "claude-chief-of-staff",
        "name": "Chief of Staff (Template Cliente)",
        "category": "connectors",
        "kind": "template",
        "recommended": False,
        "vendor_dir": "claude-chief-of-staff",
        "summary": "Template assistente personale cliente (triage, task, /gm) da esportare separatamente.",
    },
    # --- Media & Agent Utility ---
    {
        "id": "reel-editor",
        "name": "Reel & Video Studio",
        "category": "media",
        "kind": "tool",
        "recommended": False,
        "integration_dir": "integrations/tiktok_editor",
        "summary": "Pipeline montaggio video, vinile/spettrogrammi audio-reattivi ed export social.",
    },
    {
        "id": "youtube-publisher",
        "name": "YouTube & Radio Publisher",
        "category": "media",
        "kind": "tool",
        "recommended": False,
        "requires_auth": True,
        "repo_file": "scripts/build_radio_manifest.py",
        "summary": "Coda upload YouTube con descrizioni strutturate, watermark e manifest radio.",
    },
    {
        "id": "comfy-ipadapter-gguf",
        "name": "ComfyUI IPAdapter + GGUF Pack",
        "category": "media",
        "kind": "tool",
        "recommended": False,
        "repo_file": "integrations/integrations.manifest.yaml",
        "summary": "Profilo nodi ComfyUI per coerenza volto e checkpoint leggeri quantizzati.",
    },
    {
        "id": "apple-intelligence",
        "name": "Apple Intelligence Bridge (macOS)",
        "category": "media",
        "kind": "tool",
        "recommended": False,
        "macos_only": True,
        "integration_dir": "integrations/apple-intelligence",
        "summary": "Riepiloghi ed estrazioni on-device sfruttando le API native Apple Silicon.",
    },
    {
        "id": "browser-scout",
        "name": "Browser Scout",
        "category": "media",
        "kind": "tool",
        "recommended": False,
        "integration_dir": "integrations/browser-scout",
        "summary": "Modulo di esplorazione e raccolta asset web strutturati.",
    },
    {
        "id": "handoff",
        "name": "Handoff Multi-Agente",
        "category": "skills",
        "kind": "skill",
        "recommended": True,
        "skill_name": "handoff",
        "summary": "Passaggio consegne pulito tra OpenCode, Hermes e sessioni future senza segreti.",
    },
    {
        "id": "teach",
        "name": "Teach (Tutor Progressivo)",
        "category": "skills",
        "kind": "skill",
        "recommended": False,
        "skill_name": "teach",
        "summary": "Tutor interattivo multi-sessione con lezioni e glossario personale.",
    },
]

_APP_BY_ID = {item["id"]: item for item in APP_CATALOG}
_TOOL_BY_ID = {item["id"]: item for item in TOOL_SKILL_CATALOG}


def _resolve_home(home_dir: Optional[Path] = None) -> Path:
    return home_dir.resolve() if home_dir is not None else Path.home().resolve()


def _hermes_home(home: Path) -> Path:
    env_val = os.getenv("HERMES_HOME", "").strip()
    if env_val and home == Path.home().resolve():
        return Path(env_val)
    if platform.system() == "Windows" and home == Path.home().resolve():
        local_app = os.getenv("LOCALAPPDATA", "").strip()
        if local_app:
            return Path(local_app) / "hermes"
    return home / ".hermes"


def _profile_path(repo_root: Path, home: Path) -> Path:
    hyperspace_dir = home / ".hyperspace"
    if (repo_root / "onboarding").is_dir() and (repo_root / "AGENTS.md").is_file() and home == Path.home().resolve():
        return repo_root / "data" / "runtime" / "node_profile.json"
    return hyperspace_dir / "node_profile.json"


def _default_node_settings(home: Path) -> Dict[str, Any]:
    return {
        "node_name": socket.gethostname(),
        "node_role": "ufficio",
        "hub_peer_url": "http://127.0.0.1:8085",
        "workspace_dir": str(home / "HyperSpace-Data"),
        "offline_only": False,
    }


def _load_profile(repo_root: Path, home: Path) -> Dict[str, Any]:
    path = _profile_path(repo_root, home)
    base: Dict[str, Any] = {
        "selected_tools": [],
        "core_configured": {},
        "node_settings": _default_node_settings(home),
    }
    if not path.is_file():
        return base
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return base
        base.update(data)
        if not isinstance(base.get("node_settings"), dict):
            base["node_settings"] = _default_node_settings(home)
        else:
            merged_settings = _default_node_settings(home)
            merged_settings.update(base["node_settings"])
            base["node_settings"] = merged_settings
        return base
    except Exception:
        return base


def _save_profile(repo_root: Path, home: Path, data: Dict[str, Any]) -> Path:
    path = _profile_path(repo_root, home)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def _run_install_cmd(argv: List[str], timeout: float = 180.0) -> Tuple[int, str]:
    kwargs: Dict[str, Any] = {
        "capture_output": True,
        "text": True,
        "timeout": timeout,
        "check": False,
    }
    if platform.system() == "Windows":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    try:
        proc = subprocess.run(argv, **kwargs)
        combined = "\n".join(p for p in ((proc.stdout or "").strip(), (proc.stderr or "").strip()) if p)
        return proc.returncode, redact_secrets(combined[-1800:])
    except Exception as exc:
        return 1, redact_secrets(str(exc))


def _set_env_line(path: Path, key: str, value: str, *, quote: bool = False) -> None:
    formatted = f'{key}="{value}"' if quote else f"{key}={value}"
    lines = path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
    pattern = re.compile(rf"^\s*{re.escape(key)}\s*=")
    updated = False
    for idx, line in enumerate(lines):
        if pattern.match(line):
            lines[idx] = formatted
            updated = True
            break
    if not updated:
        lines.append(formatted)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _get_env_value(path: Path, key: str) -> Optional[str]:
    if not path.is_file():
        return None
    pattern = re.compile(rf"^\s*{re.escape(key)}\s*=\s*(.*)$")
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        m = pattern.match(line)
        if m:
            return m.group(1).strip().strip('"').strip("'")
    return None


def _merge_semicolon_entry(existing: Optional[str], client_name: str, client_val: str) -> str:
    entries: List[str] = []
    found = False
    if existing:
        for part in existing.split(";"):
            trimmed = part.strip()
            if not trimmed:
                continue
            if trimmed.startswith(f"{client_name}="):
                entries.append(f"{client_name}={client_val}")
                found = True
            else:
                entries.append(trimmed)
    if not found:
        entries.append(f"{client_name}={client_val}")
    return ";".join(entries)


def get_node_settings(repo_root: Path, *, home_dir: Optional[Path] = None) -> Dict[str, Any]:
    home = _resolve_home(home_dir)
    prof = _load_profile(repo_root, home)
    return dict(prof.get("node_settings") or _default_node_settings(home))


def save_node_settings(
    updates: Dict[str, Any],
    repo_root: Path,
    *,
    home_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Persist node identity, role, hub peer URL, data workspace folders, and offline_only flag."""
    home = _resolve_home(home_dir)
    prof = _load_profile(repo_root, home)
    cur = dict(prof.get("node_settings") or _default_node_settings(home))

    if "node_name" in updates and updates["node_name"] is not None:
        clean_name = re.sub(r"[^a-zA-Z0-9._\- ]+", "", str(updates["node_name"]).strip())[:64]
        if clean_name:
            cur["node_name"] = clean_name
    if "node_role" in updates and updates["node_role"] is not None:
        role = str(updates["node_role"]).strip().lower()
        if role in _ALLOWED_ROLES:
            cur["node_role"] = role
    if "hub_peer_url" in updates and updates["hub_peer_url"] is not None:
        url = str(updates["hub_peer_url"]).strip()[:240]
        if not url or url.startswith(("http://", "https://")):
            cur["hub_peer_url"] = url
    if "offline_only" in updates and updates["offline_only"] is not None:
        cur["offline_only"] = bool(updates["offline_only"])

    if "workspace_dir" in updates and updates["workspace_dir"] is not None:
        raw_ws = str(updates["workspace_dir"]).strip()
        if raw_ws:
            ws_path = Path(os.path.expanduser(raw_ws)).resolve()
            # Safety guard: confine custom workspace inside user home unless already explicitly there
            try:
                ws_path.relative_to(home)
                cur["workspace_dir"] = str(ws_path)
            except ValueError:
                pass

    ws_root = Path(cur["workspace_dir"])
    created_dirs: List[str] = []
    for sub in ("inbox", "office", "audio", "images"):
        p = ws_root / sub
        p.mkdir(parents=True, exist_ok=True)
        created_dirs.append(str(p))

    prof["node_settings"] = cur
    p_file = _save_profile(repo_root, home, prof)
    return {
        "ok": True,
        "node_settings": cur,
        "workspace_folders": created_dirs,
        "profile_path": str(p_file),
    }


def probe_core_stack(
    repo_root: Path,
    runtimes: Optional[Dict[str, Any]] = None,
    *,
    home_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Check real installation & HyperSpace config state for Core items (OpenCode, Hermes, Router)."""
    home = _resolve_home(home_dir)
    rt = runtimes if runtimes is not None else probe_runtimes(scan_ports=True)

    opencode_bin = shutil.which("opencode") or ""
    opencode_user_cfg = home / ".config" / "opencode" / "opencode.jsonc"
    opencode_user_json = home / ".config" / "opencode" / "opencode.json"
    opencode_repo_cfg = repo_root / "opencode.jsonc"
    opencode_cfg_path = (
        opencode_user_cfg
        if opencode_user_cfg.is_file()
        else (opencode_user_json if opencode_user_json.is_file() else (opencode_repo_cfg if opencode_repo_cfg.is_file() else None))
    )
    opencode_wired = False
    if opencode_cfg_path is not None:
        try:
            txt = opencode_cfg_path.read_text(encoding="utf-8", errors="replace")
            opencode_wired = ("127.0.0.1:8085" in txt) or ("127.0.0.1:8889" in txt) or ("hyperspace" in txt.lower())
        except OSError:
            pass

    hermes_bin = shutil.which("hermes") or ""
    h_home = _hermes_home(home)
    hermes_cfg = h_home / "config.yaml"
    hermes_env = h_home / ".env"
    hermes_wired = False
    if hermes_cfg.is_file():
        try:
            htxt = hermes_cfg.read_text(encoding="utf-8", errors="replace")
            hermes_wired = ("127.0.0.1:8085" in htxt) or ("127.0.0.1:8889" in htxt) or ("hyperspace" in htxt.lower())
        except OSError:
            pass
    hermes_token_present = bool(_get_env_value(hermes_env, "HYPERSPACE_MCP_TOKEN"))

    cp_ports = (rt.get("control_plane") or {}).get("active_ports") or []
    rtr_ports = (rt.get("llama_server") or {}).get("active_ports") or []
    active_ports = rt.get("known_active_ports") or {}
    cp_active = bool(active_ports.get("control_plane") or cp_ports)
    router_active = 8889 in (active_ports.get("llama_server") or rtr_ports)

    return {
        "opencode": {
            "installed": bool(opencode_bin),
            "binary": opencode_bin,
            "configured": opencode_wired,
            "config_path": str(opencode_cfg_path) if opencode_cfg_path else str(opencode_user_cfg),
            "recommended_base_url": "http://127.0.0.1:8085/v1" if cp_active else "http://127.0.0.1:8889/v1",
        },
        "hermes": {
            "installed": bool(hermes_bin),
            "binary": hermes_bin,
            "configured": hermes_wired,
            "config_path": str(hermes_cfg),
            "hermes_home": str(h_home),
            "mcp_token_configured": hermes_token_present,
        },
        "router": {
            "active": router_active,
            "port": 8889,
            "url": "http://127.0.0.1:8889/v1",
        },
        "control_plane": {
            "active": cp_active,
            "port": 8085,
            "url": "http://127.0.0.1:8085/v1",
        },
    }


def _build_opencode_config(base_url: str, default_model: str) -> Dict[str, Any]:
    return {
        "$schema": "https://opencode.ai/config.json",
        "model": f"hyperspace/{default_model}",
        "providers": {
            "hyperspace": {
                "name": f"HyperSpace Mesh ({base_url})",
                "package": "aisdk:@ai-sdk/openai-compatible",
                "settings": {
                    "baseURL": base_url,
                    "apiKey": "hyperspace-local",
                },
                "models": {
                    default_model: {
                        "name": f"HyperSpace Auto ({default_model})",
                        "attachment": True,
                        "reasoning": True,
                        "tool_call": True,
                        "limit": {"context": 131072, "output": 16384},
                    },
                    "qwen4-35b-a3b-ud-q4_k_xl": {
                        "name": "Qwen4 35B A3B Q4_K_XL (HyperSpace Mesh)",
                        "attachment": True,
                        "reasoning": True,
                        "tool_call": True,
                        "limit": {"context": 131072, "output": 16384},
                    },
                    "gemma-4-26B-A4B-it-UD-Q4_K_XL": {
                        "name": "Gemma 4 26B-A4B Q4_K_XL (HyperSpace Mesh)",
                        "attachment": True,
                        "reasoning": True,
                        "tool_call": True,
                        "limit": {"context": 32768, "output": 8192},
                    },
                },
            }
        },
    }


def configure_core_stack(
    repo_root: Path,
    *,
    targets: Optional[List[str]] = None,
    direct_router: bool = False,
    home_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Configure Core integration for OpenCode CLI and Hermes Agent (cross-platform, secret-safe)."""
    home = _resolve_home(home_dir)
    selected = {t.strip().lower() for t in (targets or ["opencode", "hermes"]) if t.strip()}
    rt = probe_runtimes(scan_ports=False)
    core = probe_core_stack(repo_root, rt, home_dir=home)

    cp_base = "http://127.0.0.1:8085"
    router_v1 = "http://127.0.0.1:8889/v1"
    model_base_url = router_v1 if (direct_router or not core["control_plane"]["active"]) else f"{cp_base}/v1"
    default_model = "gemma-4-26B-A4B-it-UD-Q4_K_XL"

    results: Dict[str, Any] = {}

    if "opencode" in selected:
        oc_path = home / ".config" / "opencode" / "opencode.jsonc"
        oc_path.parent.mkdir(parents=True, exist_ok=True)
        if oc_path.is_file():
            shutil.copy2(oc_path, oc_path.with_suffix(".jsonc.bak"))
        payload = _build_opencode_config(model_base_url, default_model)
        oc_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        results["opencode"] = {
            "ok": True,
            "config_path": str(oc_path),
            "base_url": model_base_url,
            "installed_binary": core["opencode"]["installed"],
        }

    if "hermes" in selected:
        h_home = _hermes_home(home)
        h_home.mkdir(parents=True, exist_ok=True)
        h_cfg = h_home / "config.yaml"
        h_env = h_home / ".env"

        repo_env = repo_root / ".env"
        repo_has_project = (repo_root / "AGENTS.md").is_file() or repo_env.is_file()
        token = _get_env_value(h_env, "HYPERSPACE_MCP_TOKEN") or secrets.token_hex(32)
        _set_env_line(h_env, "HYPERSPACE_MCP_TOKEN", token)

        if repo_has_project:
            existing_clients = _get_env_value(repo_env, "MCP_CLIENTS")
            merged_clients = _merge_semicolon_entry(existing_clients, "hermes", token)
            _set_env_line(repo_env, "MCP_ENABLED", "true")
            _set_env_line(repo_env, "MCP_CLIENTS", merged_clients, quote=True)
            if not _get_env_value(repo_env, "MCP_CLIENT_TOOLS"):
                _set_env_line(
                    repo_env,
                    "MCP_CLIENT_TOOLS",
                    "hermes=omega_query,omega_store,get_mesh_status,web_search,web_fetch",
                    quote=True,
                )

        if h_cfg.is_file():
            shutil.copy2(h_cfg, h_cfg.with_suffix(".yaml.bak"))

        yaml_text = (
            "# Generato automaticamente da HyperSpace Node v1.06 Onboarding\n"
            "model:\n"
            '  provider: "custom"\n'
            f'  base_url: "{model_base_url}"\n'
            f'  default: "{default_model}"\n'
            '  api_key: "hyperspace-local"\n'
            "  context_length: 32768\n"
            "\n"
            "mcp_servers:\n"
            "  hyperspace:\n"
            f'    url: "{cp_base}/mcp"\n'
            "    headers:\n"
            '      Authorization: "Bearer ${HYPERSPACE_MCP_TOKEN}"\n'
        )
        h_cfg.write_text(yaml_text, encoding="utf-8")
        results["hermes"] = {
            "ok": True,
            "config_path": str(h_cfg),
            "base_url": model_base_url,
            "mcp_url": f"{cp_base}/mcp",
            "token_configured": True,
            "repo_env_synced": repo_has_project,
            "installed_binary": core["hermes"]["installed"],
        }

    prof = _load_profile(repo_root, home)
    prof.setdefault("core_configured", {})
    for k, v in results.items():
        prof["core_configured"][k] = {"base_url": v.get("base_url"), "configured": True}
    _save_profile(repo_root, home, prof)

    return {"ok": True, "base_url": model_base_url, "configured": results}


def _find_skill_source(repo_root: Path, skill_name: str) -> Optional[Path]:
    candidate = repo_root / ".agents" / "skills" / skill_name
    if candidate.exists() and (candidate / "SKILL.md").is_file():
        return candidate
    for skill_md in (repo_root / "vendor").glob(f"*/skills/{skill_name}/SKILL.md"):
        return skill_md.parent
    return None


def _is_tool_installed(item: Dict[str, Any], repo_root: Path, home: Path, selected_set: set[str]) -> bool:
    tid = item["id"]
    if tid == "officecli":
        return bool(
            shutil.which("officecli")
            or (home / ".npm-global" / "bin" / "officecli").exists()
            or (home / ".agents" / "skills" / "officecli" / "SKILL.md").is_file()
        )
    if "skill_name" in item:
        sname = item["skill_name"]
        return (
            (home / ".agents" / "skills" / sname / "SKILL.md").is_file()
            or (home / ".config" / "opencode" / "skills" / sname / "SKILL.md").is_file()
            or (home / ".hermes" / "skills" / sname / "SKILL.md").is_file()
        )
    if tid == "mcp-bundle":
        return (home / ".hyperspace" / "mcp_servers.json").is_file() or (repo_root / "config" / "mcp_servers.json").is_file()
    if "vendor_dir" in item:
        return (repo_root / "vendor" / item["vendor_dir"]).exists() or tid in selected_set
    if "repo_file" in item:
        return (repo_root / item["repo_file"]).exists() or tid in selected_set
    if "connector_file" in item:
        return tid in selected_set
    if "integration_dir" in item:
        return tid in selected_set
    return tid in selected_set


def get_catalog_state(
    repo_root: Path,
    runtimes: Optional[Dict[str, Any]] = None,
    *,
    home_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Return Core status, Presets, Apps, Checkable Tools & Skills, Settings, and Autostart state."""
    home = _resolve_home(home_dir)
    rt = runtimes if runtimes is not None else probe_runtimes(scan_ports=True)
    core = probe_core_stack(repo_root, rt, home_dir=home)
    profile = _load_profile(repo_root, home)
    selected_set = set(profile.get("selected_tools") or [])
    os_name = platform.system()
    active_map = rt.get("known_active_ports") or {}

    apps_out: List[Dict[str, Any]] = []
    for app in APP_CATALOG:
        rkey = app.get("runtime_key")
        bin_name = app.get("bin")
        if rkey in ("opencode", "hermes"):
            installed = bool(core[rkey]["installed"])
            active_ports: List[int] = []
            configured = bool(core[rkey]["configured"])
        elif rkey:
            info = rt.get(rkey) or {}
            installed = bool(info.get("installed"))
            active_ports = list(active_map.get(rkey) or info.get("active_ports") or [])
            configured = installed
        elif bin_name:
            installed = bool(shutil.which(str(bin_name)))
            active_ports = []
            configured = installed
        else:
            installed = False
            active_ports = []
            configured = False

        cmd_argv = (app.get("commands") or {}).get(os_name) or []
        apps_out.append({
            "id": app["id"],
            "name": app["name"],
            "group": app["group"],
            "summary": app["summary"],
            "url": app["url"],
            "installed": installed,
            "configured": configured,
            "active_ports": active_ports,
            "can_auto_install": bool(cmd_argv and shutil.which(cmd_argv[0])),
            "install_hint": " ".join(cmd_argv) if cmd_argv else app["fallback_cmd"],
        })

    tools_out: List[Dict[str, Any]] = []
    for item in TOOL_SKILL_CATALOG:
        if item.get("macos_only") and os_name != "Darwin":
            continue
        tid = item["id"]
        installed = _is_tool_installed(item, repo_root, home, selected_set)
        checked = tid in selected_set or (bool(item.get("recommended")) and not selected_set)
        source_present = True
        if "skill_name" in item:
            source_present = _find_skill_source(repo_root, item["skill_name"]) is not None
        elif "vendor_dir" in item:
            source_present = (repo_root / "vendor" / item["vendor_dir"]).exists()
        elif "repo_file" in item:
            source_present = (repo_root / item["repo_file"]).exists()
        elif "connector_file" in item:
            source_present = (repo_root / item["connector_file"]).exists()
        elif "integration_dir" in item:
            source_present = (repo_root / item["integration_dir"]).exists()

        tools_out.append({
            "id": tid,
            "name": item["name"],
            "category": item["category"],
            "kind": item["kind"],
            "recommended": bool(item.get("recommended")),
            "requires_auth": bool(item.get("requires_auth")),
            "installed": installed,
            "checked": checked,
            "available_in_bundle": source_present,
            "summary": item["summary"],
        })

    return {
        "app_version": APP_VERSION,
        "core": core,
        "presets": list(PRESET_PROFILES.values()),
        "apps": apps_out,
        "tools_and_skills": tools_out,
        "saved_selection": sorted(selected_set),
        "node_settings": dict(profile.get("node_settings") or _default_node_settings(home)),
        "autostart": manage_autostart_and_firewall("status", repo_root, home_dir=home),
    }


def install_app(app_id: str, repo_root: Path, *, home_dir: Optional[Path] = None) -> Dict[str, Any]:
    """Run a safe, whitelisted installer command for an app or return a guided command."""
    app = _APP_BY_ID.get(app_id)
    if app is None:
        return {"ok": False, "error": f"App sconosciuta: {app_id}"}

    home = _resolve_home(home_dir)
    os_name = platform.system()
    cmd_argv = list((app.get("commands") or {}).get(os_name) or [])

    if app_id in ("opencode", "hermes"):
        core_now = probe_core_stack(repo_root, probe_runtimes(scan_ports=False), home_dir=home)
        if core_now[app_id]["installed"]:
            cfg = configure_core_stack(repo_root, targets=[app_id], home_dir=home)
            return {"ok": True, "status": "already_installed_and_configured", "app": app_id, "detail": cfg}

    if not cmd_argv or not shutil.which(cmd_argv[0]):
        return {
            "ok": False,
            "status": "manual_required",
            "app": app_id,
            "install_hint": app["fallback_cmd"],
            "url": app["url"],
            "message": f"Package manager locale assente per {app['name']}. Usa: {app['fallback_cmd']}",
        }

    rc, out = _run_install_cmd(cmd_argv, timeout=180.0)
    if rc == 0 and app_id in ("opencode", "hermes"):
        configure_core_stack(repo_root, targets=[app_id], home_dir=home)

    return {
        "ok": rc == 0,
        "status": "installed" if rc == 0 else "failed",
        "app": app_id,
        "command": " ".join(cmd_argv),
        "output": out,
        "url": app["url"],
    }


def _sync_skill_to_agents(src_dir: Path, skill_name: str, home: Path) -> List[str]:
    synced: List[str] = []
    for agent_name, rel_dir in _MANAGED_CLIENT_AGENTS:
        dest_dir = home / rel_dir / skill_name
        dest_dir.parent.mkdir(parents=True, exist_ok=True)
        if dest_dir.resolve() == src_dir.resolve():
            synced.append(agent_name)
            continue
        if dest_dir.is_symlink() or dest_dir.is_file():
            dest_dir.unlink()
        elif dest_dir.is_dir():
            shutil.rmtree(dest_dir)
        shutil.copytree(src_dir, dest_dir, symlinks=False)
        synced.append(agent_name)
    return synced


def apply_tools_and_skills(
    selected_ids: List[str],
    repo_root: Path,
    *,
    home_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Activate/install checked optional tools & skills and persist selection profile."""
    home = _resolve_home(home_dir)
    valid_ids = [tid for tid in selected_ids if tid in _TOOL_BY_ID]
    unknown_ids = [tid for tid in selected_ids if tid not in _TOOL_BY_ID]

    actions: List[Dict[str, Any]] = []
    for tid in valid_ids:
        item = _TOOL_BY_ID[tid]
        entry: Dict[str, Any] = {"id": tid, "name": item["name"], "status": "enabled", "targets": []}

        if "skill_name" in item:
            src = _find_skill_source(repo_root, item["skill_name"])
            if src is not None:
                entry["targets"] = _sync_skill_to_agents(src, item["skill_name"], home)
                entry["status"] = "installed"
            else:
                entry["status"] = "selected_bundle_missing"

        if tid == "officecli":
            if not shutil.which("officecli") and not (home / ".npm-global" / "bin" / "officecli").exists():
                if shutil.which("npm"):
                    rc, out = _run_install_cmd(["npm", "install", "-g", "@officecli/cli"], timeout=120.0)
                    entry["cli_install"] = "installed" if rc == 0 else f"failed: {out[:200]}"
                else:
                    entry["cli_install"] = "npm_missing_skill_synced"
            else:
                entry["cli_install"] = "ready"

        if tid in ("mcp-bundle", "seo-gsc-mcp"):
            src_mcp = repo_root / "config" / "mcp_servers.json"
            dst_mcp = home / ".hyperspace" / "mcp_servers.json"
            dst_mcp.parent.mkdir(parents=True, exist_ok=True)
            if src_mcp.is_file() and not dst_mcp.is_file():
                shutil.copy2(src_mcp, dst_mcp)
                entry["config_path"] = str(dst_mcp)
                entry["status"] = "installed"
            elif dst_mcp.is_file():
                entry["config_path"] = str(dst_mcp)
                entry["status"] = "ready"

        if item.get("requires_auth"):
            entry["status"] = "enabled_needs_auth"

        actions.append(entry)

    prof = _load_profile(repo_root, home)
    prof["selected_tools"] = valid_ids
    profile_file = _save_profile(repo_root, home, prof)

    return {
        "ok": True,
        "selected": valid_ids,
        "unknown": unknown_ids,
        "profile_path": str(profile_file),
        "results": actions,
    }


def export_node_profile(repo_root: Path, *, home_dir: Optional[Path] = None) -> Dict[str, Any]:
    """Export shareable node_profile.json without credentials."""
    home = _resolve_home(home_dir)
    prof = _load_profile(repo_root, home)
    return {
        "schema": "hyperspace.node_profile.v1",
        "app_version": APP_VERSION,
        "node_settings": dict(prof.get("node_settings") or _default_node_settings(home)),
        "selected_tools": [tid for tid in (prof.get("selected_tools") or []) if tid in _TOOL_BY_ID],
    }


def import_node_profile(
    profile_payload: Dict[str, Any],
    repo_root: Path,
    *,
    home_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Import node_profile.json safely: validates settings and activates whitelisted tools/skills."""
    home = _resolve_home(home_dir)
    settings_in = profile_payload.get("node_settings")
    tools_in = profile_payload.get("selected_tools")

    settings_res = (
        save_node_settings(settings_in, repo_root, home_dir=home)
        if isinstance(settings_in, dict)
        else {"ok": True, "node_settings": get_node_settings(repo_root, home_dir=home)}
    )
    tools_list = [str(x) for x in tools_in] if isinstance(tools_in, list) else []
    tools_res = apply_tools_and_skills(tools_list, repo_root, home_dir=home)
    return {
        "ok": True,
        "node_settings": settings_res.get("node_settings"),
        "tools_result": tools_res,
    }


def _probe_json_endpoint(url: str, timeout: float = 2.0) -> Tuple[bool, int, float]:
    t0 = time.monotonic()
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return True, resp.status, round((time.monotonic() - t0) * 1000.0, 1)
    except urllib.error.HTTPError as exc:
        return False, exc.code, round((time.monotonic() - t0) * 1000.0, 1)
    except Exception:
        return False, 0, round((time.monotonic() - t0) * 1000.0, 1)


def run_e2e_self_test(repo_root: Path, *, home_dir: Optional[Path] = None) -> Dict[str, Any]:
    """Execute a fast (<10s) real end-to-end health check across Router, CP, Core, Workspace & Micro-LLM."""
    t_start = time.monotonic()
    home = _resolve_home(home_dir)
    hw = probe_hardware()
    pf = probe_preflight(hw)
    core = probe_core_stack(repo_root, probe_runtimes(scan_ports=False), home_dir=home)
    settings = get_node_settings(repo_root, home_dir=home)

    steps: List[Dict[str, Any]] = []

    rtr_ok, rtr_code, rtr_ms = _probe_json_endpoint("http://127.0.0.1:8889/v1/models", timeout=1.5)
    steps.append({
        "id": "router",
        "label": "Router /v1 (:8889)",
        "status": "pass" if rtr_ok else "warn",
        "detail": f"HTTP {rtr_code} ({rtr_ms} ms)" if rtr_code else "Non attivo ora (usa 'Avvio automatico' o start-hub-native)",
    })

    cp_ok, cp_code, cp_ms = _probe_json_endpoint("http://127.0.0.1:8085/health", timeout=1.5)
    steps.append({
        "id": "control_plane",
        "label": "Control Plane (:8085)",
        "status": "pass" if cp_ok else "warn",
        "detail": f"HTTP {cp_code} ({cp_ms} ms)" if cp_code else "Modalità Edge standalone (opzionale su nodi secondari)",
    })

    ol_ok, ol_code, ol_ms = _probe_json_endpoint("http://127.0.0.1:11434/api/tags", timeout=1.5)
    steps.append({
        "id": "micro_llm",
        "label": "Engine Micro-LLM (:11434 / :8889)",
        "status": "pass" if (ol_ok or rtr_ok) else "warn",
        "detail": f"Ollama ok ({ol_ms} ms)" if ol_ok else ("Router ok" if rtr_ok else "Nessun motore LLM locale attivo al momento"),
    })

    oc_ok = bool(core["opencode"]["configured"])
    hm_ok = bool(core["hermes"]["configured"] and core["hermes"]["mcp_token_configured"])
    steps.append({
        "id": "core_clients",
        "label": "Core (OpenCode + Hermes MCP)",
        "status": "pass" if (oc_ok and hm_ok) else "warn",
        "detail": f"OpenCode={'ok' if oc_ok else 'manca'} · Hermes={'ok' if hm_ok else 'manca'}",
    })

    ws_path = Path(settings["workspace_dir"])
    ws_writable = False
    try:
        ws_path.mkdir(parents=True, exist_ok=True)
        probe_file = ws_path / ".hs_probe.tmp"
        probe_file.write_text("ok", encoding="utf-8")
        probe_file.unlink()
        ws_writable = True
    except OSError:
        ws_writable = False

    steps.append({
        "id": "workspace_disk",
        "label": "Workspace & Spazio Disco",
        "status": "pass" if (ws_writable and pf["disk_free_gb"] >= 2.0) else "fail",
        "detail": f"{pf['disk_free_gb']} GB liberi · {ws_path}",
    })

    overall = "fail" if any(s["status"] == "fail" for s in steps) else (
        "warn" if any(s["status"] == "warn" for s in steps) else "pass"
    )
    return {
        "ok": overall != "fail",
        "overall": overall,
        "duration_ms": round((time.monotonic() - t_start) * 1000.0, 1),
        "steps": steps,
    }


def manage_autostart_and_firewall(
    action: str,
    repo_root: Path,
    *,
    home_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Enable/disable/inspect native autostart (launchd / Scheduled Task / systemd) + backup restore."""
    home = _resolve_home(home_dir)
    sys_name = platform.system()
    act = (action or "status").strip().lower()

    router_script = repo_root / "scripts" / "node_v1_router.py"
    win_setup = repo_root / "scripts" / "setup-windows-dockerless.ps1"

    if sys_name == "Darwin":
        plist_path = home / "Library" / "LaunchAgents" / "ai.hyperspace.node-router.plist"
        if act == "status":
            return {
                "os": sys_name,
                "enabled": plist_path.is_file(),
                "mechanism": "launchd",
                "target": str(plist_path),
            }
        if act == "enable":
            plist_path.parent.mkdir(parents=True, exist_ok=True)
            log_dir = home / ".hyperspace" / "logs"
            log_dir.mkdir(parents=True, exist_ok=True)
            plist_xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>ai.hyperspace.node-router</string>
  <key>ProgramArguments</key>
  <array>
    <string>{sys.executable}</string>
    <string>{router_script}</string>
    <string>--host</string><string>127.0.0.1</string>
    <string>--port</string><string>8889</string>
  </array>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>StandardOutPath</key><string>{log_dir / 'router.out.log'}</string>
  <key>StandardErrorPath</key><string>{log_dir / 'router.err.log'}</string>
</dict>
</plist>
"""
            plist_path.write_text(plist_xml, encoding="utf-8")
            rc, out = _run_install_cmd(["launchctl", "load", "-w", str(plist_path)], timeout=8.0)
            return {"ok": True, "enabled": True, "mechanism": "launchd", "target": str(plist_path), "note": out or "LaunchAgent pronto"}
        if act == "disable":
            if plist_path.is_file():
                _run_install_cmd(["launchctl", "unload", str(plist_path)], timeout=8.0)
                plist_path.unlink()
            return {"ok": True, "enabled": False, "mechanism": "launchd", "target": str(plist_path)}

    elif sys_name == "Windows":
        task_name = "HyperSpace-Node-Router"
        if act == "status":
            rc, _ = _run_install_cmd(["schtasks", "/Query", "/TN", task_name], timeout=5.0)
            return {"os": sys_name, "enabled": rc == 0, "mechanism": "ScheduledTask + Firewall Tailscale", "target": task_name}
        if act == "enable":
            if win_setup.is_file():
                rc, out = _run_install_cmd(
                    ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(win_setup), "-Apply"],
                    timeout=30.0,
                )
                return {"ok": rc == 0, "enabled": rc == 0, "mechanism": "ScheduledTask + Firewall", "output": out}
            return {"ok": False, "enabled": False, "error": "setup-windows-dockerless.ps1 non trovato"}
        if act == "disable":
            rc, out = _run_install_cmd(["schtasks", "/Delete", "/TN", task_name, "/F"], timeout=10.0)
            return {"ok": rc == 0, "enabled": False, "mechanism": "ScheduledTask", "output": out}

    else:
        unit_path = home / ".config" / "systemd" / "user" / "hyperspace-router.service"
        if act == "status":
            return {"os": sys_name, "enabled": unit_path.is_file(), "mechanism": "systemd-user", "target": str(unit_path)}
        if act == "enable":
            unit_path.parent.mkdir(parents=True, exist_ok=True)
            unit_path.write_text(
                "[Unit]\nDescription=HyperSpace Dynamic /v1 Router\n\n"
                "[Service]\n"
                f"ExecStart={sys.executable} {router_script} --host 127.0.0.1 --port 8889\n"
                "Restart=always\n\n[Install]\nWantedBy=default.target\n",
                encoding="utf-8",
            )
            return {"ok": True, "enabled": True, "mechanism": "systemd-user", "target": str(unit_path)}
        if act == "disable":
            if unit_path.is_file():
                unit_path.unlink()
            return {"ok": True, "enabled": False, "mechanism": "systemd-user", "target": str(unit_path)}

    if act == "reset_core_backups":
        restored: List[str] = []
        oc_cfg = home / ".config" / "opencode" / "opencode.jsonc"
        oc_bak = oc_cfg.with_suffix(".jsonc.bak")
        if oc_bak.is_file():
            shutil.move(str(oc_bak), str(oc_cfg))
            restored.append(str(oc_cfg))
        h_cfg = _hermes_home(home) / "config.yaml"
        h_bak = h_cfg.with_suffix(".yaml.bak")
        if h_bak.is_file():
            shutil.move(str(h_bak), str(h_cfg))
            restored.append(str(h_cfg))
        disable_res = manage_autostart_and_firewall("disable", repo_root, home_dir=home)
        return {"ok": True, "restored_files": restored, "autostart": disable_res}

    return {"ok": False, "error": f"Azione autostart sconosciuta: {act}"}


def check_for_updates(
    repo_root: Path,
    *,
    current_version: str = APP_VERSION,
    home_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Explicit user-triggered update check (blocked cleanly when offline_only=True)."""
    settings = get_node_settings(repo_root, home_dir=home_dir)
    if settings.get("offline_only"):
        return {
            "ok": False,
            "offline_only": True,
            "current_version": current_version,
            "message": "Modalità 100% Locale attiva: controllo online disabilitato.",
        }
    req = urllib.request.Request(
        GITHUB_RELEASES_API,
        headers={"Accept": "application/vnd.github+json", "User-Agent": "HyperSpace-Node-Onboarding"},
    )
    try:
        with urllib.request.urlopen(req, timeout=4.0) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
        latest = str(data.get("tag_name") or "").lstrip("v")
        html_url = str(data.get("html_url") or GITHUB_RELEASES_URL)
        return {
            "ok": True,
            "current_version": current_version,
            "latest_version": latest or current_version,
            "update_available": bool(latest and latest != current_version),
            "release_url": html_url,
        }
    except Exception as exc:
        return {
            "ok": False,
            "current_version": current_version,
            "release_url": GITHUB_RELEASES_URL,
            "message": f"Controllo rilasci non disponibile ({exc})",
        }


def list_ollama_models(ollama_url: str = "http://127.0.0.1:11434") -> Dict[str, Any]:
    base = ollama_url.strip().rstrip("/") or "http://127.0.0.1:11434"
    req = urllib.request.Request(f"{base}/api/tags", headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=4.0) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
        models = [m.get("name") for m in data.get("models", []) if isinstance(m, dict) and m.get("name")]
        return {"ok": True, "models": models}
    except Exception as exc:
        return {"ok": False, "models": [], "error": str(exc)}


def stream_ollama_pull(model: str, ollama_url: str = "http://127.0.0.1:11434") -> Iterator[bytes]:
    """Pure-stdlib NDJSON proxy stream for Ollama /api/pull (works in both FastAPI & .exe stdlib server)."""
    base = ollama_url.strip().rstrip("/") or "http://127.0.0.1:11434"
    payload = json.dumps({"name": model.strip(), "stream": True}).encode("utf-8")
    req = urllib.request.Request(
        f"{base}/api/pull",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=600.0) as resp:
            while True:
                line = resp.readline()
                if not line:
                    break
                if line.strip():
                    yield line if line.endswith(b"\n") else (line + b"\n")
    except Exception as exc:
        err = json.dumps({"status": "error", "error": str(exc)}).encode("utf-8") + b"\n"
        yield err
