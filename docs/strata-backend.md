# Backend di inferenza Strata (`niko1221/strata`)

[Strata](https://github.com/niko1221/strata) è un motore di inferenza locale OpenAI-compatibile progettato per eseguire modelli MoE di grandi dimensioni (come `Qwen4-35B-A3B`) su hardware consumer facendo tiering dei pesi tra VRAM, RAM e SSD/NVMe.

## Porte di default

- **Strata Desktop (Windows)**: `http://127.0.0.1:47831` (API OpenAI `/v1/models`, `/v1/chat/completions`, `/v1/messages`)
- **Strata CLI (`strata launch`)**: `http://127.0.0.1:8080`

## Configurazione HyperSpace (Windows primary-brain)

In `.env.windows` / `.env` (per `docker-compose.windows.yml`):

```env
INFERENCE_BACKEND=strata
STRATA_URL=http://host.docker.internal:47831
# STRATA_API_KEY=   # opzionale, solo se Strata richiede Bearer token
LOAD_SEED_CONCURRENCY=1

OLLAMA_BASE_URL=http://host.docker.internal:47831/v1
OLLAMA_CHAT_BASE_URL=http://host.docker.internal:47831/v1
OLLAMA_RAW_BASE_URL=http://host.docker.internal:47831

HS_MODEL_GENERAL=qwen4-35b-a3b-ud-iq3_xxs
HS_MODEL_GENERAL_FALLBACK=qwen4-35b-a3b-ud-iq3_xxs
HS_MODEL_CODER=qwen4-35b-a3b-ud-iq3_xxs
HS_MODEL_CODER_FALLBACK=qwen4-35b-a3b-ud-iq3_xxs
```

### Prerequisito Docker: Host header (`HTTP 403`)

Dalla versione `0.1.38`, Strata applica una protezione DNS-rebinding sul `Host` header e rifiuta le richieste provenienti da container Docker indirizzate a `host.docker.internal` con **`HTTP 403 Forbidden`** finché l'host non viene consentito esplicitamente.

Su Windows PowerShell (scope Utente, nessun privilegio admin richiesto):

```powershell
[Environment]::SetEnvironmentVariable("STRATA_ALLOWED_HOSTS", "host.docker.internal", "User")
```

Poi **riavvia Strata Desktop** e avvia/ricostruisci lo stack HyperSpace:

```powershell
docker compose -f docker-compose.windows.yml up -d --build
```

In alternativa, se preferisci usare l'autenticazione Bearer di Strata, imposta una API key in Strata e valorizza `STRATA_API_KEY` nel solo `.env` locale (mai nel repo).

## Comportamento dell'adapter in HyperSpace

- **Metriche nodo (`node/backend_metrics.py`)**: `StrataMetricsProvider` legge `GET /v1/models` (rispettando `status.value == "loaded"`), espone il profilo `inference_server` (`model_persistence: True`, `dynamic_loading: False`) e calcola EWMA tok/s e latenza dal log interazioni locale.
- **Proxy e telemetria (`node/ollama_proxy.py`, `node/main.py`, `shared/node_telemetry.py`)**:
  - Usa `/v1/models` per `/ollama/health`, `/ollama/models`, `/api/tags` e `/doctor/telemetry`.
  - Traduce `/execute` su `/v1/chat/completions` invece del vecchio `/api/generate`.
  - Converte `think: false` (decisione del Control Plane su tool-calling / risposte rapide) in `reasoning_effort: "none"`, che Strata rispetta nativamente azzerando i token di reasoning.
  - Estrae `tokens_per_sec` e `prompt_tokens_per_sec` reali dal blocco `timings` di Strata.
- **Control Plane (`control-plane/main.py`, `control-plane/cp/inferenza.py`, `control-plane/cp/chat.py`, `control-plane/cp/model_caps.py`, `control-plane/cp/canali.py`)**:
  - Disattiva i percorsi Ollama-nativi (`/api/chat`, `/api/show`, `/api/tags`) quando `INFERENCE_BACKEND=strata`.
  - Riconosce `qwen4` sia per il function calling (`_TOOL_CAPABLE_PATTERNS`) sia per i timeout reasoning (`_REASONING_PATTERNS`).

## Verifica diagnostica

```powershell
.\.venv\Scripts\python.exe scripts\diagnostics\check_strata.py --smoke
```

## Integrazione con OpenCode Desktop (`v2.5+`)

Nella radice del repository è presente [opencode.jsonc](../opencode.jsonc), validato con `opencode v2.5.0` (`opencode --standalone debug config` e `opencode --standalone models`):

- **`strata/qwen4-35b-a3b-ud-iq3_xxs`** (default): collega OpenCode direttamente a `http://127.0.0.1:47831/v1` (`package: "aisdk:@ai-sdk/openai-compatible"`, `settings.baseURL`, finestra operativa `131072` token) caricando automaticamente `AGENTS.md`.
- **`hyperspace/qwen4-35b-a3b-ud-iq3_xxs`**: collega OpenCode al Control Plane HyperSpace (`http://127.0.0.1:8085/v1`).
- Il blocco `mcp.servers.hyperspace` (`http://127.0.0.1:8085/mcp`) è predisposto e commentato in fondo a `opencode.jsonc`: va attivato dopo aver configurato `MCP_TOKEN` o `MCP_CLIENTS` (≥ 32 caratteri) in `.env`.

## Architettura 00MESH a 3 Nodi: Qwen4-35B-A3B Heretic + Strata

Tutta la mesh 00MESH converge sullo stesso modello base (**Qwen4-35B-A3B Heretic**, ~3B parametri attivi per token, visione nativa e tool calling OpenAI) eseguito tramite **Strata** su tutti e 3 i nodi, con tre tagli/distillazioni calibrati sulla memoria di ciascuna macchina:

| Nodo | Hardware | Distillazione / Taglio Heretic | `VRAM_GB` / `SYSTEM_RAM_GB` | Contesto sicuro |
|---|---|---|---|---|
| **ASUS V16** | RTX 5060 8 GB + 48 GB DDR5 | `qwen4-35b-a3b-heretic-ud-iq4_xs` *(transizione: `qwen4-35b-a3b-ud-iq3_xxs`)* | `8` / `48` | **131.072** token (`deep`) |
| **HP OMEN 16** | RTX 3070 8 GB + 32 GB RAM | `qwen4-35b-a3b-heretic-ud-iq3_xxs` | `8` / `32` | **65.536** token (`balanced`) |
| **MacBook Air M5** | Apple M5 16 GB Unified + NVMe | `qwen4-35b-a3b-heretic-reap-ud-iq2_m` *(o `ud-iq2_xxs`)* | `16` / `16` | **32.768** token (`compact`) |

### Pool Virtuali e Routing Context-Aware (`shared/qwen4_mesh_pool.py`)

Il Control Plane espone quattro alias virtuali in `/v1/models` quando almeno un nodo serve una variante Qwen4-35B, instradando automaticamente verso il nodo migliore e riscrivendo `model` sull'ID reale caricato da Strata sul nodo scelto:

- **`🕸️ qwen4-35b`**: pool generale load-balanced; esclude i nodi il cui tetto di contesto è inferiore ai token stimati dalla richiesta.
- **`🕸️ qwen4-35b-heretic`**: preferisce i nodi che servono una variante abliterated/uncensored (`heretic` / `abliterated` / `uncensored`).
- **`🕸️ qwen4-35b:deep`**: privilegia i nodi con contesto `>= 131k` e quantizzazione più alta (es. ASUS V16 `UD-IQ4_XS`).
- **`🕸️ qwen4-35b:fast`**: privilegia le distillazioni più compatte/veloci (es. MacBook Air REAP / `IQ2` o `IQ3_XXS`) per triage e task brevi.

### Checklist per OS

- **Windows (ASUS V16 e HP OMEN 16)**:
  1. Imposta `[Environment]::SetEnvironmentVariable("STRATA_ALLOWED_HOSTS", "host.docker.internal", "User")` e riavvia Strata Desktop (oppure imposta `STRATA_API_KEY` nel solo `.env` locale).
  2. Configura in `.env` `SYSTEM_RAM_GB=48` (ASUS) o `SYSTEM_RAM_GB=32` (OMEN), `VRAM_GB=8`, `INFERENCE_BACKEND=strata`.
- **macOS (MacBook Air M5)**:
  1. Avvia Strata Desktop su macOS (`127.0.0.1:47831`) con la build **Heretic REAP `IQ2_M`** / **`UD-IQ2_XXS`**.
  2. Usa `.env.mac` (`INFERENCE_BACKEND=strata`, `STRATA_URL=http://host.docker.internal:47831`, `VRAM_GB=16`, `SYSTEM_RAM_GB=16`). Su macOS Docker Desktop risolve `host.docker.internal` verso l'host senza configurazione `extra_hosts` aggiuntiva; se Strata richiede `STRATA_ALLOWED_HOSTS`, esporta `STRATA_ALLOWED_HOSTS=host.docker.internal` nell'ambiente macOS.

## Rollback a Ollama

Ripristina in `.env`:

```env
INFERENCE_BACKEND=ollama
STRATA_URL=
OLLAMA_BASE_URL=http://host.docker.internal:11434/v1
OLLAMA_CHAT_BASE_URL=http://host.docker.internal:11434/api
OLLAMA_RAW_BASE_URL=http://host.docker.internal:11434
HS_MODEL_GENERAL=<modello-ollama>
```

e riavvia con `docker compose -f docker-compose.windows.yml up -d`.
