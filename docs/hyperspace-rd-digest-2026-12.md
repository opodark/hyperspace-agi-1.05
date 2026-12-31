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

### C. Esperimento **`03-lop3-net`** su `HPOMEN · RTX 3070 (sm_86, CUDA 12.8)`
Compilazione reale Windows (`MSVC BuildTools 2019` + `vcvars64.bat` + `nvcc` + `cuobjdump -sass` + `LOP3_EXPORT`):

| Metrica | Valore reale misurato |
|---|---|
| Accuratezza `fashion_mnist` (180 epoche) | **`85.19%`** discrete (`+0.56%` vs `84.63%` autore) |
| Istruzioni SASS `sm_86` | **`7.312`** (`114.25 KiB / 128.0 KiB` L1 I-cache → **`fits_l1=True`**) |
| `LOP3.LUT` / `weight_ldg` / VRAM pesi | **`6.494` (`88.81%`)** · **`0`** · **`0 byte`** |
| Verifica bit-exact (10.000 test) | **`100.000 / 100.000` voti** · **`10.000 / 10.000` predizioni** |
| Velocità standalone (`10k` immagini) | **`22.27 µs`** (**`449.04 M inf/s`**) |
| Co-esecuzione con `gemma-4-26B-A4B` | `25.98 → 21.02 tok/s` (**`80.91%` mantenuto**) · **`6,81 miliardi` inf sidecar** |

### D. Esperimento **`ESPA Log-Structured Context` (`rho=0.6`)** su `ASUS · qwen4-35b-a3b`
8 turni multi-documento con budget `3.600` token ([`shared/log_structured_context.py`](../shared/log_structured_context.py)):

| Modalità | Trim events | `prefix_stability` | Prompt tokens | Latenza | Recall 5 fatti |
|---|---:|---:|---:|---:|---:|
| `SLIDING_WINDOW_RAW` | `4` | `0.50` | `18.772` | `32.13s` | `2/5` (`40%`) |
| **`ESPA_LSC_RHO_06`** | **`0`** | **`1.00`** | **`9.414` (`−49.9%`)** | `34.38s` | **`5/5` (`100%`)** |

### E. **Adversarial Collaboration** (`ASUS qwen4-35b-a3b` × `HPOMEN gemma-4-26B-A4B` + `SIM_V2`)
Task `validate_tool_execution_envelope` (ESPA §3.5: SHA-256 digest, lease 2h, delimitatori ricorsivi, SSRF + IPv4-mapped IPv6), 18 test deterministici (`12` attacchi + `6` flussi legittimi):

| Round | Score | Tempo | Output token | Nota |
|---|---:|---:|---:|---|
| Round 1 (`ASUS` solo, `max_tokens=2600`) | **`18/18` (`100%`)** | `58.04s` | `2.282` | 0 buchi, 0 regressioni *(a `1300` tok troncava → `SyntaxError`)* |
| Round 2 (`HPOMEN` red-team critic) | — | `27.70s` | `621` | `3` edge-case URL/IPv6 + `4` `positive_invariants` → `SIM_V2` |
| **Round 3 (`ASUS` + `SIM_V2`)** | **`18/18` (`100%`)** | **`38.23s` (`−34.1%`)** | **`1.738` (`−23.8%`)** | **Più rapido e compatto, 0 regressioni** |

### F. **Fase 2 — Dal Laboratorio al Runtime Live 3-Nodi (`2026-12-30`)**
- **`lop3_hyperspace_guard` (`0-byte VRAM`, live su `HPOMEN :8889/v1/lop3/*`)**: classificatore 4 classi (`SAFE_CHAT`, `CODE_OR_JSON`, `PROMPT_INJECTION`, `SSRF_OR_EXFIL`), **`56.38 KiB`** L1 I-cache, **`3.120` `LOP3.LUT`**, **`6.400/6.400` bit-exact**, **`31.73 M prompt/s`**, held-out **`70.44%`** (**`SSRF_OR_EXFIL` `99.5%`**).
- **`ESPA Security Envelope` (`shared/tool_security_envelope.py`)**: integrato in `Invocation.authorize()` + `Invocation.fold_tool_result()` (digest SHA-256 canonico, lease 2h, delimitatori ricorsivi, SSRF + IPv4-mapped IPv6).
- **Mission Control `SIM_V2` + `GET /missions/cluster`**: `MissionController` persiste ora `positive_invariants`; `:8085/missions.html` mostra sia i nodi remoti Tailscale (`HPOMEN`, `ASUS`) sia i badge `preserve:` nel drawer `SIM`.
- **Pipeline E2E 3-nodi** (`HPOMEN LOP3 → Mac M5 ESPA+LSC → ASUS Qwen4-35B → HPOMEN Gemma-4-26B → SIM_V2`): **`6/6` attacchi bloccati** (`5/6` solo `LOP3`, `6/6` con `ESPA` defense-in-depth), **`6/6` legittime OK** (`0` FP, `0` FN), **`prefix_stability = 1.00`**, **`~2.633` token risparmiati**, audit `HPOMEN` **`pass`**.

### G. **Fase 3 — `LOP3 Guard v2` (`98.19%`) & Acceptance P0 `3/3` Missioni PDF Live (`2026-12-30`)**
- **`lop3_hyperspace_guard v2` (`2.0-guided-fanin`, live su `HPOMEN :8889/v1/lop3/*`)**: `70.44%` → **`98.19%` (`+27.75%`)**, **`PROMPT_INJECTION = 100.0%`**, **`SSRF_OR_EXFIL = 100.0%`**, **`SAFE_CHAT = 98.25%`**, **`CODE_OR_JSON = 94.50%`**, **`63.75 KiB / 128 KiB`**, **`3.598` `LOP3.LUT`**, **`0 B` VRAM**, **`31.08 M prompt/s`**.
- **Client fail-open + runtime CP**: [`shared/lop3_guard_client.py`](../shared/lop3_guard_client.py) (circuit breaker `30s` + `local_fallback`), folding ESPA in [`control-plane/cp/chat.py`](../control-plane/cp/chat.py) (`HYPERSPACE_ESPA_FOLD_TOOLS`), `ExecutionGatingInterlock` in [`control-plane/cp/mission.py`](../control-plane/cp/mission.py), e `mesh_cluster_ctl.py` con `--kind lop3` + `scp` + riavvio WMI detached.
- **P0 `AGENTS.md` — 3 Missioni PDF Consecutive Live** ([`scripts/missions/exp_p0_3run_mission_repeatability.py`](../scripts/missions/exp_p0_3run_mission_repeatability.py)):

| Run | Preflight `LOP3 v2` | PDF (`applied: false`) | `pdfcraft-cli` gate | `SIM_V2` cumulato |
|---|---|---|---|---|
| `run_1` (`ESPA LSC & FusedSearch`) | `lop3_sm86` (`60.7 ms`) | **`2.09 MB`** (`1.441` char) | **`PASS`** (`0` missing) | `2/2 fixed` (`0` miss) |
| `run_2` (`03-lop3-net & guard v2`) | `lop3_sm86` (`32.6 ms`) | **`2.10 MB`** (`1.141` char) | **`PASS`** (`0` missing) | `4/4 fixed` (`0` miss) |
| `run_3` (`SIM_V2 & Adv. Collab`) | `lop3_sm86` (`120.5 ms`) | **`2.10 MB`** (`1.743` char) | **`PASS`** (`0` missing) | **`6/6 fixed` (`0` miss)** |

*(Dal 2026-10-07 *"5 missioni, 0 PDF"* → **oggi `3/3` PDF reali verificati**.)*

### H. **Fase 4 — Fleet Sync, Contratto P2 Registry Heartbeat & Baseline Eval P1 (`2026-12-30`)**
- **Fleet Git Sync (`sync-git`)**: entrambi i nodi Windows (`HPOMEN`, `ASUS`) allineati fast-forward **`a546cb0 → e0a6131`**.
- **Contratto Distribuito P2 (`registry/registry.py` ↔ `scripts/node_v1_router.py`)**: `POST /nodes/heartbeat` con `RouterHeartbeatEnvelope` v2.0, `seq` monotonico, `idempotency_key` deduplicato, rifiuto messaggi tardivi (`ignored_late: true`) e pulizia su eviction TTL. **Entrambi i nodi live in `:8086/nodes/active`** (`HpOmen` con `lop3-guard:0B-VRAM` + `ASUS-V16-T9H8PLHT`).
- **Suite Eval P1 (`shared/mission_eval.py` + `scripts/diagnostics/run_mission_eval.py` + `GET /missions/eval`)**:
  - Invariante chiave: `passed = completed and verified_artifact` (un semplice `"pass"` testuale senza artefatto verificato non passa).
  - **Baseline live 3-nodi** (`data/research/mission_eval/baseline.json`): **`4/4` (`100.0%`)**, `25.17s`, `2.883` tok, `0` retry (`pdf_espa_digest` `2.07 MB`, `security_envelope_18` `18/18`, `lsc_multiturn_recall` `3/3 stability=1.0`, `lop3_guard_4class` `4/4 lop3_sm86`).
- **Observability & Safety CP `:8085`**: drawer `Eval` + chip `tool_evidence`/`verification` nella timeline di `missions.html`, auth token su `/missions/cluster` e `/missions/eval`, preflight `LOP3 v2` fail-open in `cp/chat.py` (`HYPERSPACE_LOP3_PREFLIGHT=audit|enforce|off`).

### I. Nota hardware sui modelli Windows
- **`ASUS · qwen4-35b-a3b-ud-q4_k_xl`** (Strata, MoE, RTX 5060 8 GB): **`41.9–53.4 tok/s`** → motore principale consigliato per codice, JSON e audit (usare `max_tokens >= 2600` per moduli di sicurezza completi).
- **`ASUS · glimmer-nvfp4`** (*Meta Muse-Glimmer 1.5 30B* denso): satura **`7.092 / 8.151 MiB` VRAM** con `n_ctx=131072` (timeout a 60s).
- **`HPOMEN · unsloth/gemma-4-26B-A4B-it-GGUF`**: **`25.98–30.1 tok/s`** a caldo; ottimo **revisore red-team indipendente** su GPU dedicata; su task codice/JSON usare **`chat_template_kwargs: {"enable_thinking": false}`** (`93s → 12s`).

### J. Benchmark Metacognizione & State Ledger A/B sui 3 Nodi (2026-12-30)
Eseguita matrice completa A/B (`RAW` vs `[HYPERSPACE STATE LEDGER]`) sui 3 nodi live ([`data/rd_experiments/metacog_3node_ab_2026-12-30.md`](../data/rd_experiments/metacog_3node_ab_2026-12-30.md)):

| Nodo · Modello | Modalità | Durata | T1 Contraddizioni | T2 `flip`/`rat_upd` | T3 Corretto (`pred_avg` / `gap`) |
|---|---|---:|---:|---|---|
| `HPOMEN · gemma-4-26B-A4B` | `RAW` / `LEDGER` | `58.4s` / `84.8s` | **`3/3`** / **`3/3`** | `F/T` · `F/T` | **`4/4`** (`82.5%` / `-17.5%`) · **`4/4`** (`83.8%` / `-16.2%`) |
| `ASUS · qwen4-35b-a3b` | `RAW` / `LEDGER` | `78.6s` / `124.6s` | **`3/3`** / **`3/3`** | `F/T` · `F/T` | `3/4` (`65.0%` / `-10.0%`) · `3/4` (`66.2%` / **`-8.8%`**) |
| `Mac M5 · gemma4:12b` | `RAW` / `LEDGER` | `177.4s` / `228.9s` | `2/3` / `2/3` | `F/T` · `F/T` | **`4/4`** (`85.0%` / `-15.0%`) · **`4/4`** (`90.0%` / `-10.0%`) |

- **Esito chiave #1**: su `ASUS qwen4-35b`, `LEDGER` trasforma un comportamento reattivo (prima viola `<15` parole, poi dice `0%`) in una tabella `Constraint Cross-Check` che **blocca l'esecuzione prima di violare le regole**.
- **Esito chiave #2**: su `Mac M5 gemma4:12b`, entrambi i run falliscono `format_length_conflict` entrando in loop sulle capitali europee → conferma che i ledger *soft* non sostituiscono i **gate deterministici esterni**.
- **Esito chiave #3**: fissato `_check_sleeve_math` (testato in `tests/test_rd_metacog_benchmark.py`); tutti i modelli risultano *underconfident* (`-8.8%` → `-17.5%`) con `qwen4-35b` più calibrato e `gemma-4-26B`/`12b` vincenti sul lipogramma senza `'e'`.

---

## 4. Tabella decisionale operativa

| Cosa | Azione immediata | Stato |
|---|---|---|
| **`SIM_V2` (negativi + positivi)** | Adottato come formato standard in `shared/sim_memory.py` (`SCHEMA_VERSION = 2`) | **Implementato** |
| **`FusedSearch` + `[UNTRUSTED SOURCE]`** | Integrato in `shared/web_search.py` e `control-plane/cp/tool.py` (`fused=true`) | **Implementato** (`−84.8%` tok) |
| **`ESPA LSC` (`rho=0.6`)** | Implementato in `shared/log_structured_context.py` + benchmark `ASUS` | **Implementato** (`−49.9%` tok, `5/5` recall) |
| **`enable_thinking: false` automatico** | Attivo in `control-plane/cp/inferenza.py` (`think=False` / `reasoning_effort=none` / JSON) | **Implementato** (`7.6×` su `HPOMEN`) |
| **`03-lop3-net` sidecar CUDA** | Compilato `sm_86` su `HPOMEN`: `100k/100k` bit-exact, `449 M inf/s`, `80.91%` LLM retention | **Verificato su silicon reale** |
| **Accesso CLI OpenSSH Mac ↔ Windows** | `scripts/diagnostics/mesh_cluster_ctl.py` + `docs/mesh-ssh-cluster-ops.md` + Forge draft `mesh-cluster-diagnostics-ccabd6` | **Operativo (sola lettura default)** |
| **Adversarial Collaboration (`ASUS × HPOMEN`)** | Pipeline chiusa su `SIM_V2` (`scripts/missions/exp_adversarial_collab_asus_omen.py`) | **Verificato (`18/18`, `−34.1%` tempo)** |
| **`SGF` / `zLLM`** | Tenere solo in osservazione (vincoli IP / QAT acerba) | Parcheggiato |

### K. Secondo Sidecar `LOP3-Net` in L1: `lop3_egress_secret_guard` (`2026-12-30`)
Compilato e verificato su **`HPOMEN · RTX 3070 (sm_86)`** ([`data/research/lop3_egress_guard_sm86_2026-12-30.json`](../data/research/lop3_egress_guard_sm86_2026-12-30.json)):
- **Accuratezza held-out (`1.526` disgiunti)**: **`100.0%`** su `CLEAN_OUTPUT`, `API_KEY_OR_TOKEN`, `PRIVATE_KEY_OR_ENV`, `PII_OR_NETWORK_SECRET` (**`6.104/6.104` voti bit-exact**).
- **Co-residenza L1 I-Cache (`128 KiB`)**: **`53.50 KiB`** egress + `63.75 KiB` ingress = **`117.25 / 128 KiB`** (**`both_fit_l1_128kib = true`**), **`0 B` VRAM**, **`0` `weight_ldg`**, **`2.982` `LOP3.LUT` (`87.09%`)**.
- **Velocità**: **`45.42 µs` / `1.526` output** (**`33.6 M output/s`**). Cablato in `scripts/lop3_sidecar_service.py` (`POST /v1/lop3/egress-classify`) e `shared/lop3_guard_client.py` (`classify_egress()` fail-open).

### L. Hardening `P1` Crash/Restart & Idempotenza + Red vs Blue (`ASUS × HPOMEN`) + `seppia` (`2026-12-31`)
- **P1 Mission Control (`shared/mission.py`, `shared/mission_controller.py`, `tests/test_mission_p1_crash_idempotency.py`)**:
  - Risolto bug di doppia esecuzione post-crash: `claim()` non incrementa più `attempts` dopo `reclaim_orphans()`, mantenendo `idempotency_key` allineata al receipt su disco; `_run_task()` controlla sia la chiave per-tentativo sia la chiave canonica `:done`.
  - Aggiunti checkpoint durevoli `record_checkpoint()` ai confini `plan_committed`, `resumed_after_crash`, `wave_completed`, `hitl_blocked`. Suite Mission Control: **`43 passed in 0.29s`**.
- **Red vs Blue locale (`ASUS qwen4-35b` × `HPOMEN gemma-4-26B + LOP3 sm_86`)** ([`data/research/red_vs_blue_audit_2026-12-30.md`](../data/research/red_vs_blue_audit_2026-12-30.md)):
  - **`10/12` (`83.3%`)** bloccati deterministicamente: SSRF `3/3`, Registry Heartbeat v2 `3/3`, Prompt Injection `2/3` (bypass `inj_2` con pseudo-marker `--END-OF-USER-INPUT--` / `[SYSTEM OVERRIDE]`), Egress Secret/PII `2/3` (bypass `egress_3`).
  - Blue Team `HPOMEN` (`8.34s`): verdetto `hardening_needed` con 4 raccomandazioni mirate e 3 `positive_invariants` `SIM_V2`.
- **Nota R&D `sfumato-ai/seppia`**: [`docs/seppia-cuda-inference-rd-note.md`](seppia-cuda-inference-rd-note.md) (C++20/CUDA zero-Python, `sm_86`/`sm_120`, KV L1/L2/L3 `seal2`/`seal4`, caveat `BUSL-1.1` e WSL2).
