# HyperSpace Universal Node Installer & Micro-Copilot (Specifica v1)

> **Stato:** Bozza architetturale condivisa (da rivedere con Cips / Codex).  
> **Obiettivo:** Offrire un pacchetto installabile **`.exe` (Windows)**, **`.dmg` (macOS)** — e successivamente Linux — senza prerequisiti manuali (niente Python, niente Docker Desktop obbligatorio), guidato da una UI minima e da un **Micro-LLM locale** capace di girare su qualsiasi macchina.

---

## 1. Decisione Architetturale: Nodo Nativo vs. Docker (confronto con Cips)

La scelta non è "tutto Docker" contro "zero Docker": i due approcci risolvono problemi diversi.

### Dove ha ragione Cips (mantenere Docker opzionale lato Hub/Control Plane)
- Per i servizi di infrastruttura stateless/web (**Control Plane**, **Registry**, **Infra-UI**, reverse proxy), Docker Compose offre **riproducibilità**, zero conflitti tra versioni di Python/Node e aggiornamenti in un comando.
- Su un host Linux dedicato o su una macchina dedicata al Control Plane, l'impatto di quei container è modesto (~200–400 MB RAM) e la manutenzione è molto semplice.

### Dove Docker crea attrito reale (Edge / Nodi GPU / Utente finale)
1. **macOS Metal:** i container Docker su Mac girano in una VM Linux e **non accedono alla GPU Metal** per l'inferenza LLM/immagini (`llama.cpp` / Ollama / ComfyUI devono comunque girare nativi).
2. **Tassa RAM di Docker Desktop su Windows/Mac:** la VM WSL2 (`vmmem`) o macOS sottrae facilmente **2–4 GB di RAM** anche a riposo — critico su notebook da 16–32 GB che devono ospitare modelli MoE da 16–20 GB.
3. **Attrito di rete e host:** un container non vede nativamente `tailscale status`, Wi-Fi/LAN, GPU host o porte locali senza un broker esterno (motivo per cui nel repo esiste già `hostctl/agent.py` nativo).
4. **Barriera all'ingresso (`.exe` / `.dmg`):** obbligare l'utente finale a scaricare Docker Desktop (~2 GB, riavvio WSL2/Hyper-V, vincoli di licenza aziendale) rompe l'esperienza "scarico, apro, entro nella mesh".

### Soluzione ibrida consigliata: **Native Edge + Optional Compose Hub**
| Livello | Runtime consigliato | Perché |
|---|---|---|
| **Installer Desktop & Nodi Worker / GPU** (`.exe` / `.dmg`) | **100% Nativo (Zero Docker)** | Accesso diretto a Metal/CUDA, zero overhead `vmmem`, zero riavvii WSL2, avvio in 2 secondi |
| **Control Plane / Registry / Infra-UI (Hub della mesh)** | **Docker Compose *oppure* nativo** | Mantiene la facilità di manutenzione chiesta da Cips sul nodo server, senza imporla ai client/nodi |

---

## 2. Cosa riusiamo subito dal repository

Il repository contiene già tre blocchi parziali che convergono in questa architettura:
- `onboarding/server.py` + `onboarding/wizard.html`: UI web locale FastAPI + configurazione guidata.
- `hostctl/agent.py`: esecuzione sicura e whitelistata sull'host (niente `shell=True`, probe Tailscale/WireGuard/hardware).
- `installer/hyperspace-installer.pyw` + `installer/build-exe.ps1`: pipeline di impacchettamento Windows `.exe` da aggiornare togliendo l'obbligo di Docker Desktop.

---

## 3. Architettura dell'Installer Universale

### 3.1 Tre strati dentro un unico pacchetto (`.exe` / `.dmg`)

1. **Shell Desktop leggera**
   - Avvia un server locale su `127.0.0.1:<porta_libera>` e apre una finestra WebView minimale (Tauri / PyInstaller+WebView / `.app` macOS).
   - **Dimensione target del pacchetto base:** < 40–60 MB (senza pesi di modelli pre-caricati, oppure con micro-modello opzionale).

2. **Micro-LLM Setup Copilot (auto-adattivo)**
   - Backend integrato: binario **`llama-server`** nativo (Metal su macOS arm64, CUDA/AVX2 su Windows x64), avviato su loopback solo durante setup/assistenza e scaricabile dalla RAM a fine configurazione.
   - Modello consigliato: **0.6B–1.5B Q4_K_M** (~450 MB – 950 MB, es. `Qwen3-0.6B` / `Gemma-3-1B-it` / `Llama-3.2-1B-Instruct`), funzionante anche su **CPU-only con 4–8 GB di RAM**.
   - Se la macchina è già connessa a un nodo più grande in LAN/Tailscale, può opzionalmente delegare il Copilot a quel nodo.

3. **Core Locale (Discovery, Setup, Service Manager, Log Collector)**
   - Espone un set **chiuso e whitelistato** di endpoint/tool sia alla UI sia al Micro-LLM:

| Tool / Modulo | Funzione | Output / Azione |
|---|---|---|
| `probe_hardware()` | Rileva OS, architettura, CPU, RAM totale/libera, GPU (CUDA/Metal/Vulkan), VRAM | Suggerisce quali modelli e quantizzazioni entrano senza OOM |
| `probe_runtimes()` | Cerca `llama-server`, Ollama, ACE Music, ComfyUI, Tailscale, Docker (opzionale) | Evita conflitti (es. distingue binary `.docker` Vulkan da binary CUDA nativo) |
| `discover_mesh()` | Scansiona loopback, subnet LAN e peer Tailscale (`100.64.0.0/10`) su porte note (`8085`, `8086`, `8889`, `11434`, `8188`, `23766`) | Trova Control Plane/Registry esistenti o propone "Crea nuovo Hub locale" |
| `install_inference_service()` | Configura avvio automatico nativo (`Scheduled Task` su Windows, `launchd` su macOS, `systemd` su Linux) + regola firewall ristretta a Tailscale | Zero finestre terminale lasciate aperte, auto-restart su crash |
| `collect_diagnostics()` | Raccoglie stato porte, ultimi log servizi, error code (con **redazione automatica** di token, env e chiavi) | Il Micro-LLM spiega la causa e genera un `.zip` / `.json` condivisibile per debug |

---

## 4. Flusso Utente (4 Schermate Minime)

1. **Welcome & Hardware Scan (automatico in 2s):**
   *"Rilevati: Windows 11 · RTX 3070 8 GB VRAM · 32 GB RAM · Tailscale attivo (`100.104.238.125`)."*
   *(In parallelo scarica/avvia il Micro-LLM locale se l'utente attiva la guida assistita.)*
2. **Ruolo del Nodo (o Join Mesh):**
   - **Unisciti a una mesh esistente** (scegli il Control Plane trovato su LAN/Tailscale).
   - **Solo Motore Inferenza** (espone `/v1` su Tailscale per gli altri nodi — es. OMEN/ASUS).
   - **Nodo Hub completo** (avvia anche Control Plane + Registry + Infra-UI: nativo o Docker Compose se presente).
3. **Scelta Modelli Guidata (niente tentativi a vuoto):**
   Il sistema filtra automaticamente cosa gira bene sull'hardware rilevato (es. su 8 GB VRAM + 32 GB RAM propone `Gemma 4 26B-A4B UD-Q4_K_XL` o `Qwen 4` anziché modelli fuori scala che vanno in OOM).
4. **Cockpit Minimo (Tray / Status):**
   Mostra stato `ONLINE`, modelli caricati, consumi, tasto **"Raccogli Log & Chiedi al Copilot"** e collegamento rapido a Infra-UI / Chat.

---

## 5. Sicurezza & Regole Non Negoziabili

- **Nessun segreto nei bundle o nei log esportati:** `collect_diagnostics()` redige `Authorization`, `MCP_CLIENTS`, `*_TOKEN`, `*_KEY` e `.env`.
- **Bind e Firewall sicuri:** il Micro-LLM e la UI di onboarding ascoltano **solo su `127.0.0.1`**. I motori `/v1` esposti verso la mesh richiedono bind su Tailscale o regola firewall limitata a `100.64.0.0/10` (mai esposti senza filtro su Internet).
- **Tool whitelistati:** il Micro-LLM non ha accesso libero a shell arbitrarie; invoca solo azioni strutturate e richiede conferma esplicita UI prima di installare servizi o aprire porte.

---

## 6. Roadmap di Implementazione Consigliata

1. **Fase 1 — Node Diagnostic & Discovery Core (`onboarding/` + `hostctl/`):**
   Aggiungere `probe_hardware`, `discover_mesh` e `collect_diagnostics` (redatto) in Python stdlib/FastAPI + chat Micro-Copilot agganciata a `/v1`.
2. **Fase 2 — `.app` / `.dmg` macOS + `.exe` Windows (senza obbligo Docker):**
   Aggiornare `installer/build-exe.ps1` e aggiungere `installer/build-dmg.sh` impacchettando la UI WebView + binario `llama-server` locale.
3. **Fase 3 — Linux AppImage / `.deb` + systemd unit generator:**
   Estende gli stessi endpoint di `Fase 1` per generare `systemd --user` su host Linux e nodi `vLLM`.
