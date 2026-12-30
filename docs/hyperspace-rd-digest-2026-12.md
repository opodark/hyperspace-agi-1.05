# HyperSpace R&D Digest — Dicembre 2026
**Dalla teoria ai numeri reali misurati sul nostro cluster (`Mac M5` · `HPOMEN` · `ASUS`)**

- **Data**: 2026-12-30
- **Scopo**: sintetizzare in modo chiaro e pratico le ricerche studiate a fine dicembre 2026, separando ciò che è **dimostrato e già misurato in casa nostra** da ciò che resta solo osservazione/R&D.

---

## 1. Tesi unificante

Tutte le ricerche più solide convergono su **tre principi ingegneristici** molto concreti:

1. **Eliminare il movimento ridondante dei dati** (`ESPA`, `SGF`, `zLLM`, `LOP3-NET`): quando un modello locale gira su hardware consumer, il vero collo di bottiglia non è il calcolo puro — è rileggere pesi, invalidare la prefix cache o pompare intere pagine web nel prompt ad ogni turno.
2. **Ricordare il *perché* delle modifiche, non solo il codice finale** (`SIM/CRSI`, `Harness²`): senza la storia `problema → modifica → predizione → esito verificato`, cambiare modello o dataset fa ripetere gli stessi errori.
3. **Mai fidarsi dell'auto-report di un agente** (`Consciousness Science`, `Latent Agency`, `ESPA`): capacità linguistiche convincenti non implicano affidabilità né coscienza. Servono **gate deterministici** (`pdfcraft-cli`, test eseguibili, checksum), **evidenze causali** e **permessi legati al payload esatto**.

---

## 2. Le 6 ricerche in sintesi

### 2.1 `Self-Improvement Memory` (`SIM` / `CRSI`) — *Google, `arXiv:2611.18856v2`*
- **Idea**: la memoria di auto-miglioramento appartiene all'**ottimizzatore dell'harness**, non alla policy. Ogni problema ricorrente raccoglie tentativi ordinati con modifica, esiti *predetti prima* del test ed esiti *osservati dopo* (`fixed` / `missed`).
- **Stato in HyperSpace**: **attivo** in [`shared/sim_memory.py`](../shared/sim_memory.py), collegato a `Mission Control` (`GET /missions/sim` + drawer `SIM` in `:8085/missions.html`) e al bridge `EXPERIENCE.md` di `harness2`.
- **Capitolo on-demand**: `~/.agents/skills/hyperspace-rd/chapters/ch02-self-improvement-memory.md`.

### 2.2 `Harness²` (*Propose–Probe–Compose*) — *Google Research, `arXiv:2610.14224`*
- **Idea**: ottimizza gli 8 componenti attorno al modello tramite cicli *Propose → Probe → Compose* e salva lezioni trasferibili in `library/**/EXPERIENCE.md`.
- **Stato in HyperSpace**: installato in `modules/harness2/.venv`; collegato al nostro `SIM` via `import_harness2_library()` (idempotente tramite `evidence_sha256`).
- **Demo reale locale**: [`scripts/missions/harness2_pdf_ppc_demo.py`](../scripts/missions/harness2_pdf_ppc_demo.py) (16 run PDF reali con `designcraft-cli` + gate `pdfcraft-cli`).

### 2.3 `ESPA` (`LUMI`, `Log-Structured Context`, `FusedSearch`) — *PKU / Monash / UCSB, `arXiv:2612.29160v1`*
- **3 livelli**:
  - **`LUMI`**: cache MoE gerarchica inclusiva (`GPU ⊆ host ⊆ SSD`), *bit-exact*; mostra anche cosa **non** funziona (prefetch speculativo `−20%`, LFU `+78%`, expert su CPU laptop inutili).
  - **`LSC`**: log **append-only byte-exact** con *hysteretic trimming* ($\rho = 0.6$: taglia raramente al 60% del budget invece di invalidare la KV cache a ogni turno).
  - **`FusedSearch`**: fonde ricerca + fetch parallelo + estrazione passaggi (`≤ 900` char/pag) in **1 solo round** limitato nel tempo.
- **Sicurezza**: delimitatori di provenienza (`[UNTRUSTED SOURCE]`), vault credenziali out-of-band (TTL 2h), approval legata al payload esatto, browser isolato SSRF-safe.
- **Nota**: [`docs/espa-lumi-lsc-rd-note.md`](espa-lumi-lsc-rd-note.md).

### 2.4 `03-lop3-net` — *`nining/weird-silicon`*
- **Idea**: compila reti booleane 3-input (`LUT-3`) direttamente dentro le istruzioni GPU NVIDIA **`LOP3.LUT`** (`sm_86`).
- **Numeri dichiarati**: **`0 byte` di VRAM per i pesi**, `0` load `LDG`, residente nella `128 KiB` L1 I-cache, **`0.0%` DRAM bandwidth** (lascia intatto il `98.8–100.3%` della velocità di un LLM in co-esecuzione).
- **Stato**: in test proprio ora su **`HPOMEN`** (RTX 3070 `sm_86`, CUDA `12.8`).
- **Nota**: [`docs/lop3-net-rd-note.md`](lop3-net-rd-note.md).

### 2.5 Compressione KV a memoria fissa & SSD — *`SGF` (`arXiv:2612.17084v1`) & `zLLM`*
- **`SGF` (SemGrav Inc.)**: *The Field* residente fisso (`~19 MB` fino a 4M token) + *Orbital Memory* su disco con copie *superseded* collegate. **Vincolo IP**: *patent pending*, nessun codice pubblico → usare **solo** letteratura aperta (`AsymKV`, `KVSlimmer`, `ReAttention`, `CacheBlend`).
- **`zLLM`**: `KVC2` (KV-cache compressa su NVMe + composizione RoPE-shifted). Idea valida per RAG locale, ma QAT 3-bit ancora acerba (`PPL 30.06`) e nessun backend Metal nativo.
- **Note**: [`docs/sgf-kv-compression-rd-note.md`](sgf-kv-compression-rd-note.md) · [`docs/zllm-kv-ssd-rd-note.md`](zllm-kv-ssd-rd-note.md).

### 2.6 Coscienza, Agency e Rigore Scientifico — *Cleeremans, Mudrik, Seth (2025) & Witkowski/Levin (2026)*
- **Cleeremans/Mudrik/Seth (*Frontiers in Science*, peer-reviewed)**: distinguono coscienza *di accesso* da coscienza *fenomenica*; ricordano che l'intelligenza artificiale si sta disaccoppiando dalla coscienza e che il rischio reale è la **pseudo-coscienza** (*intentional stance* umana). Denunciano il bias confermativo (ConTraSt: solo 15% degli esperimenti sfida una teoria, 7% confronta più teorie) → servono *adversarial collaborations*.
- **Witkowski & Levin (`arXiv:2612.1776`, preprint)**: propongono di studiare eventuali *quasi-agenti* tramite persistenza, perturbazioni e ricorrenza oltre il testo superficiale.
- **Note**: [`docs/consciousness-science-ai-rd-note.md`](consciousness-science-ai-rd-note.md) · `~/.agents/skills/hyperspace-rd/chapters/ch01-latent-agency-llms.md`.

---

## 3. Numeri reali misurati sul nostro cluster (2026-12-27 → 2026-12-30)

### A. Esperimento `CRSI / SIM` *cross-model* (15 test SSRF deterministici)
Lezione scoperta sul nodo piccolo (`Mac M5 · qwen3.5:4b`, `4/15`) e trasferita a `HPOMEN` e `ASUS`:

| Nodo · Modello | Modalità | Score | Tempo | Token | `tok/s` | Osservazione chiave |
|---|---|---:|---:|---:|---:|---|
| `Mac M5 · qwen3.5:4b` | `COLD` (source) | `4/15` (`26.7%`) | `42.25s` | — | `9.8` | 11 casi SSRF persi |
| `HPOMEN · gemma-4-26B-A4B` | Thinking ON (`2800`) | `0/15` (`0.0%`) | `93.09s` | ~2800 | `30.1` | Troncato in `reasoning_content` |
| `HPOMEN · gemma-4-26B-A4B` | `NO_SIM` *(no think)* | `13/15` (`86.7%`) | **`12.16s`** | `356` | `29.3` | Persi `reject_http`, `reject_cgnat_tailscale` |
| `HPOMEN · gemma-4-26B-A4B` | `WITH_SIM_V1` *(no think)* | `12/15` (`80.0%`) | `20.47s` | `608` | `29.7` | **0 buchi SSRF**, ma regressione sui 3 `allow` |
| `ASUS · qwen4-35b-a3b` | `NO_SIM` *(no think)* | `13/15` (`86.7%`) | `20.96s` | `842` | `40.2` | Persi `reject_http`, `allow_public_https_port` |
| **`ASUS · qwen4-35b-a3b`** | **`WITH_SIM_V1`** | **`15/15` (`100.0%`)** | `17.74s` | `698` | `39.4` | **0 errori** |
| **`ASUS · qwen4-35b-a3b`** | **`WITH_SIM_V2`** *(+ positivi)* | **`15/15` (`100.0%`)** | **`14.96s` (`−29%`)** | **`595` (`−29%`)** | `39.8` | **0 errori, più veloce e compatto** |

**Lezione empirica originale**: aggiungere **invarianti positivi di non-regressione** in `SIM` evita che i modelli diventino iper-restrittivi (visto su `HPOMEN`) e taglia **tempo e token del 29%** (visto su `ASUS`).

### B. Esperimento `ESPA FusedSearch` su `ASUS · qwen4-35b-a3b`
Confronto sugli stessi 3 documenti del repo:

| Modalità | Round LLM | Caratteri in ingresso | Prompt tokens | Latenza totale | Fatti catturati |
|---|---:|---:|---:|---:|---:|
| Baseline (`search-then-fetch`) | `4` | `20.312` | `6.705` | `24.72s` | `1/5` (`0.6`) |
| **`ESPA FusedSearch`** | **`1`** | **`3.140` (`−84.5%`)** | **`1.016` (`−84.8%`)** | **`14.12s` (`1.75×`)** | **`2/5` (`0.6`, `KVC2`)** |

### C. Nota hardware sui modelli Windows
- **`ASUS · qwen4-35b-a3b-ud-q4_k_xl`** (Strata, MoE, RTX 5060 8 GB): **`41.9–53.4 tok/s`** → motore principale consigliato per codice, JSON e audit.
- **`ASUS · glimmer-nvfp4`** (*Meta Muse-Glimmer 1.5 30B* denso): satura **`7.092 / 8.151 MiB` VRAM** con `n_ctx=131072` (timeout a 60s).
- **`HPOMEN · unsloth/gemma-4-26B-A4B-it-GGUF`**: **`29.3–30.1 tok/s`** a caldo; su task codice/JSON usare **`chat_template_kwargs: {"enable_thinking": false}`** (`93s → 12s`).

---

## 4. Tabella decisionale operativa

| Cosa | Azione immediata | Stato |
|---|---|---|
| **`SIM_V2` (negativi + positivi)** | Adottato come formato standard in `shared/sim_memory.py` (`SCHEMA_VERSION = 2`) | **Implementato** |
| **`FusedSearch` + `[UNTRUSTED SOURCE]`** | Integrato in `shared/web_search.py` e `control-plane/cp/tool.py` (`fused=true`) | **Implementato** (`−84.8%` tok) |
| **`enable_thinking: false` automatico** | Attivo in `control-plane/cp/inferenza.py` (`think=False` / `reasoning_effort=none` / JSON) | **Implementato** (`7.6×` su `HPOMEN`) |
| **`03-lop3-net` sidecar CUDA** | Training `85.19%` ok su `HPOMEN` (RTX 3070 `sm_86`); manca compilazione `nvcc`/`cuobjdump` | In attesa di `ssh-add` |
| **Accesso CLI OpenSSH Mac ↔ Windows** | Chiave pubblica accettata da entrambi i nodi (`Server accepts key`); caricare passphrase su Mac | Quasi pronto |
| **`SGF` / `zLLM`** | Tenere solo in osservazione (vincoli IP / QAT acerba) | Parcheggiato |
