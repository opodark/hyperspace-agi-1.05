# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from threading import Lock

import httpx
from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel

try:
    from onboarding.catalog import (
        apply_tools_and_skills,
        check_for_updates,
        configure_core_stack,
        export_node_profile,
        get_catalog_state,
        import_node_profile,
        install_app,
        manage_autostart_and_firewall,
        run_e2e_self_test,
        save_node_settings,
    )
    from onboarding.node_copilot import (
        ask_copilot,
        collect_diagnostics,
        create_support_ticket,
        discover_mesh,
        probe_hardware,
        probe_preflight,
        probe_runtimes,
        recommend_profile,
    )
    from onboarding.tray_monitor import collect_live_telemetry
except ImportError:
    from catalog import (  # type: ignore[no-redef]
        apply_tools_and_skills,
        check_for_updates,
        configure_core_stack,
        export_node_profile,
        get_catalog_state,
        import_node_profile,
        install_app,
        manage_autostart_and_firewall,
        run_e2e_self_test,
        save_node_settings,
    )
    from node_copilot import (  # type: ignore[no-redef]
        ask_copilot,
        collect_diagnostics,
        create_support_ticket,
        discover_mesh,
        probe_hardware,
        probe_preflight,
        probe_runtimes,
        recommend_profile,
    )
    from tray_monitor import collect_live_telemetry  # type: ignore[no-redef]

_HERE = os.path.dirname(__file__)

# In docker-compose questi puntano a /repo/.env(.example) (repo montato come
# volume). In locale (fuori Docker) default alla repo-root due livelli sopra
# questo file, cosi' il server funziona anche senza le env var del container.
ENV_FILE_PATH    = os.getenv("ENV_FILE_PATH",    os.path.join(_HERE, "..", ".env"))
ENV_EXAMPLE_PATH = os.getenv("ENV_EXAMPLE_PATH", os.path.join(_HERE, "..", ".env.example"))
REGISTRY_URL     = os.getenv("REGISTRY_URL", "http://localhost:8086").rstrip("/")
WIZARD_HTML      = os.path.join(_HERE, "wizard.html")

app = FastAPI(title="HyperSpace-AGI Onboarding Wizard")

_env_lock = Lock()

# Whitelist chiusa: mai accettare un dict libero qui, altrimenti l'endpoint
# diventa un file-write arbitrario esposto in LAN.
_ENV_KEYS = [
    "PUBLIC_ENDPOINT",
    "OLLAMA_URL",
    "OLLAMA_MODEL",
    "REGISTRY_PUBLIC_URL",
    "NODE_SPECIALIZATION",
    "NODE_AVATAR",
]


class EnvUpdate(BaseModel):
    PUBLIC_ENDPOINT: str | None = None
    OLLAMA_URL: str | None = None
    OLLAMA_MODEL: str | None = None
    REGISTRY_PUBLIC_URL: str | None = None
    NODE_SPECIALIZATION: str | None = None
    NODE_AVATAR: str | None = None


class PullRequest(BaseModel):
    model: str
    url: str


class CopilotChatRequest(BaseModel):
    question: str
    llm_url: str | None = None
    model: str | None = None


class CopilotTicketRequest(BaseModel):
    summary: str
    details: str = ""
    category: str = "setup"
    reply_email: str = ""
    include_diagnostics: bool = True


class CoreConfigureRequest(BaseModel):
    targets: list[str] | None = None
    direct_router: bool = False


class AppInstallRequest(BaseModel):
    app_id: str


class ToolsApplyRequest(BaseModel):
    selected: list[str] = []


class NodeSettingsRequest(BaseModel):
    node_name: str | None = None
    node_role: str | None = None
    hub_peer_url: str | None = None
    workspace_dir: str | None = None
    offline_only: bool | None = None


class AutostartRequest(BaseModel):
    action: str = "status"


class ProfileImportRequest(BaseModel):
    node_settings: dict | None = None
    selected_tools: list[str] | None = None


def _read_env_text() -> str:
    path = ENV_FILE_PATH if os.path.isfile(ENV_FILE_PATH) else ENV_EXAMPLE_PATH
    if not os.path.isfile(path):
        return ""
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def _setvar(text: str, key: str, val: str) -> str:
    """Replace-or-append di una riga KEY=VALUE. Mirror di setvar() in
    installer/hyperspace-installer.pyw (stessa logica, qui condivisa dal
    wizard web)."""
    pattern = rf"^{re.escape(key)}=.*$"
    replacement = f"{key}={val}"
    new_text, n = re.subn(pattern, replacement, text, flags=re.MULTILINE)
    if n == 0:
        if new_text and not new_text.endswith("\n"):
            new_text += "\n"
        new_text += replacement + "\n"
    return new_text


# ── ROUTES ────────────────────────────────────────────────────────────────────

@app.get("/", include_in_schema=False)
def index():
    return FileResponse(WIZARD_HTML)


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/env")
def get_env():
    text = _read_env_text()
    values = {}
    for key in _ENV_KEYS:
        m = re.search(rf"^{re.escape(key)}=(.*)$", text, flags=re.MULTILINE)
        values[key] = m.group(1).strip() if m else ""
    return values


@app.post("/api/env")
def update_env(body: EnvUpdate):
    updates = body.model_dump(exclude_none=True)
    with _env_lock:
        if os.path.isfile(ENV_FILE_PATH):
            with open(ENV_FILE_PATH, "r", encoding="utf-8") as f:
                text = f.read()
        elif os.path.isfile(ENV_EXAMPLE_PATH):
            with open(ENV_EXAMPLE_PATH, "r", encoding="utf-8") as f:
                text = f.read()
        else:
            text = ""
        for key, val in updates.items():
            text = _setvar(text, key, val)
        with open(ENV_FILE_PATH, "w", encoding="utf-8") as f:
            f.write(text)
    return {"ok": True, "written": updates}


@app.get("/api/ollama/tags")
async def ollama_tags(url: str):
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            r = await client.get(f"{url.rstrip('/')}/api/tags")
            r.raise_for_status()
            data = r.json()
            return {"ok": True, "models": [m.get("name") for m in data.get("models", []) if m.get("name")]}
    except Exception as e:
        return {"ok": False, "error": str(e), "models": []}


@app.post("/api/ollama/pull")
async def ollama_pull(body: PullRequest):
    async def _stream():
        try:
            async with httpx.AsyncClient(timeout=None) as client:
                async with client.stream(
                    "POST", f"{body.url.rstrip('/')}/api/pull",
                    json={"name": body.model, "stream": True},
                ) as resp:
                    async for line in resp.aiter_lines():
                        if line:
                            yield line + "\n"
        except Exception as e:
            yield json.dumps({"status": "error", "error": str(e)}) + "\n"

    return StreamingResponse(_stream(), media_type="application/x-ndjson")


@app.get("/api/mesh-status")
async def mesh_status():
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            r = await client.get(f"{REGISTRY_URL}/nodes/active")
            r.raise_for_status()
            return r.json()
    except Exception as e:
        return {"nodes": [], "ttl_seconds": 0, "error": str(e)}


@app.get("/api/copilot/probe")
def copilot_probe():
    repo_root = Path(_HERE).resolve().parent
    hw = probe_hardware()
    rt = probe_runtimes()
    return {
        "hardware": hw,
        "preflight": probe_preflight(hw),
        "runtimes": rt,
        "advisor": recommend_profile(hw),
        "mesh_endpoints": discover_mesh(),
        "catalog": get_catalog_state(repo_root, rt),
    }


@app.post("/api/copilot/node-settings")
def copilot_node_settings(body: NodeSettingsRequest):
    repo_root = Path(_HERE).resolve().parent
    return save_node_settings(body.model_dump(exclude_none=True), repo_root)


@app.get("/api/copilot/profile/export")
def copilot_profile_export(download: int = 0):
    repo_root = Path(_HERE).resolve().parent
    bundle = export_node_profile(repo_root)
    headers = {}
    if download:
        headers["Content-Disposition"] = 'attachment; filename="hyperspace-node-profile.json"'
    return JSONResponse(content=bundle, headers=headers)


@app.post("/api/copilot/profile/import")
def copilot_profile_import(body: ProfileImportRequest):
    repo_root = Path(_HERE).resolve().parent
    return import_node_profile(body.model_dump(exclude_none=True), repo_root)


@app.post("/api/copilot/selftest")
def copilot_selftest():
    repo_root = Path(_HERE).resolve().parent
    return run_e2e_self_test(repo_root)


@app.post("/api/copilot/autostart")
def copilot_autostart(body: AutostartRequest):
    repo_root = Path(_HERE).resolve().parent
    return manage_autostart_and_firewall(body.action, repo_root)


@app.get("/api/copilot/updates")
def copilot_updates():
    repo_root = Path(_HERE).resolve().parent
    return check_for_updates(repo_root)


@app.get("/api/copilot/telemetry")
def copilot_telemetry():
    repo_root = Path(_HERE).resolve().parent
    return collect_live_telemetry(repo_root)


@app.get("/api/copilot/catalog")
def copilot_catalog():
    repo_root = Path(_HERE).resolve().parent
    return get_catalog_state(repo_root)


@app.post("/api/copilot/core/configure")
def copilot_core_configure(body: CoreConfigureRequest):
    repo_root = Path(_HERE).resolve().parent
    return configure_core_stack(
        repo_root,
        targets=body.targets,
        direct_router=body.direct_router,
    )


@app.post("/api/copilot/apps/install")
def copilot_apps_install(body: AppInstallRequest):
    repo_root = Path(_HERE).resolve().parent
    return install_app(body.app_id, repo_root)


@app.post("/api/copilot/tools/apply")
def copilot_tools_apply(body: ToolsApplyRequest):
    repo_root = Path(_HERE).resolve().parent
    return apply_tools_and_skills(body.selected, repo_root)


@app.get("/api/copilot/diagnostics")
def copilot_diagnostics(download: int = 0):
    repo_root = Path(_HERE).resolve().parent
    bundle = collect_diagnostics(repo_root)
    headers = {}
    if download:
        headers["Content-Disposition"] = 'attachment; filename="hyperspace-diagnostics-redacted.json"'
    return JSONResponse(content=bundle, headers=headers)


@app.post("/api/copilot/chat")
def copilot_chat(body: CopilotChatRequest):
    repo_root = Path(_HERE).resolve().parent
    diag = collect_diagnostics(repo_root)
    return ask_copilot(body.question, diag, llm_url=body.llm_url, model=body.model)


@app.post("/api/copilot/ticket")
def copilot_ticket(body: CopilotTicketRequest):
    repo_root = Path(_HERE).resolve().parent
    diag = collect_diagnostics(repo_root)
    return create_support_ticket(
        body.summary,
        body.details,
        diag,
        repo_root,
        category=body.category,
        reply_email=body.reply_email,
        include_diagnostics=body.include_diagnostics,
    )


@app.get("/api/copilot/tickets")
def copilot_tickets():
    tickets_dir = Path(_HERE).resolve().parent / "data" / "tickets"
    if not tickets_dir.is_dir():
        return {"tickets": []}
    out = []
    for p in sorted(tickets_dir.glob("HS-*.json"), reverse=True)[:25]:
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            out.append({
                "ticket_id": data.get("ticket_id"),
                "created_at": data.get("created_at"),
                "status": data.get("status"),
                "category": data.get("category"),
                "summary": data.get("summary"),
            })
        except Exception:
            continue
    return {"tickets": out}
