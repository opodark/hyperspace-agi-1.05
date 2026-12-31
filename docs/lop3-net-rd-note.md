# Nota R&D — `weird-silicon/03-lop3-net` (Sidecar CUDA `0 byte` VRAM)

- **Data valutazione**: 2026-12-28
- **Repository**: <https://github.com/nining/weird-silicon/tree/main/03-lop3-net>
- **Stato upstream**: 0 ⭐, sperimentale, `cuobjdump -sass` e benchmark inclusi. Badge `MIT` (verificare `LICENSE` — GitHub segna `NOASSERTION`).
- **Decisione**: **Solo R&D / test isolato su `OMEN`** (RTX 3070 `sm_86`, 8 GB VRAM) appena i nodi Windows tornano online.

## Cosa fa

- Compila reti booleane 3-input (`LUT-3`, stile `difflogic`) direttamente in istruzioni NVIDIA `LOP3.LUT` (`imm8`):
  - **`0 byte` weight VRAM**, **`0` load `LDG`**, **`0` register spill**, residente in **`128 KiB` L1 I-cache** (`114.2 KiB`).
  - **Bit-exact** vs PyTorch discreto (`100.000 / 100.000`).
  - **`0.0%` DRAM bandwidth**: in co-esecuzione con decode LLM (`256 MB` stream), mantiene **`98.8%–100.3%`** della banda dell'LLM.

## Follow-up quando `OMEN` e `ASUS` saranno accesi

- Verificare toolchain CUDA (`nvcc -arch=sm_86`) su `OMEN` (RTX 3070).
- Provare `train.py` + `benchmark_and_profile.py` in ambiente isolato per valutare un eventuale **micro-router / filtro sidecar a zero contesa** affiancato a Ollama/`Resin`.


## Risultato reale `HPOMEN` RTX 3070 (`sm_86`, CUDA `12.8`, 2026-12-30)

- **Ambienti**: `torch 2.4.0+cu121`, MSVC BuildTools 2019 (`vcvars64.bat`), `nvcc`/`cuobjdump` CUDA `12.8`; `gemma-4-26B-A4B-it-GGUF` già residente (`6.043 / 8.192 MiB`).
- **Fix Windows cross-platform** in `lop3_net/compiler.py`: auto-rilevamento `nvcc.exe`/`cuobjdump.exe`, wrapper temp `.bat` con `vcvars64.bat`, macro `LOP3_EXPORT` (`__declspec(dllexport)`), `.dll` + `os.add_dll_directory`, rimozione `-fPIC`.
- **Training `fashion_mnist` (180 epoche, `279.4s`)**: `soft = 85.31%` · **`discrete = 85.19%`** · `gap = +0.12%` (**`+0.56%` sopra** il risultato `84.63%` riportato dall'autore).
- **Censimento SASS `sm_86` (`cuobjdump -sass`)**:
  - **`7.312` istruzioni SASS** (`114.25 KiB / 128.0 KiB` L1 I-cache → **`fits_l1_icache = True`**)
  - **`6.494` `LOP3.LUT` (`88.81%`)**
  - **`weight_ldg_count = 0`** · **`weight_vram_bytes = 0`** · `cmem_user = 0 B` · `gmem = 0 B`
  - `registers/thread = 255` · spill `96 B / 100 B` · `input_ldg = 723`
- **Verifica bit-exact & velocità standalone** (10.000 immagini Fashion-MNIST):
  - **Voti bit-exact**: **`100.000 / 100.000` (`100.0000%`)**
  - **Predizioni bit-exact**: **`10.000 / 10.000` (`100.0000%`)**, accuratezza GPU **`85.19%`**
  - **Latenza kernel**: `fast = 22.27 µs / 10k` (**`449.04 M inf/s`**) · `u8 = 22.66 µs / 10k`
- **Duello live di co-esecuzione con `gemma-4-26B-A4B`**:
  - LLM solo: **`25.98 tok/s`** (`24.91`, `27.05`)
  - LLM + flood continuo `LOP3.LUT` su stream CUDA dedicato: **`21.02 tok/s`** (`20.86`, `21.18` → **`80.91%` mantenuto**)
  - Inferenze sidecar eseguite *durante* la generazione LLM: **`6.810.000.000` (`6,81 miliardi`)**
- **Report**: [`data/research/lop3_omen_sm86/report.json`](../data/research/lop3_omen_sm86/report.json).

## Applicazione reale: `lop3_hyperspace_guard` (`0-byte VRAM` Sidecar `:8890` → `:8889/v1/lop3/*`, 2026-12-30)

- **Encoder deterministico `1024-bit`**: [`shared/lop3_guard_encoder.py`](../shared/lop3_guard_encoder.py) (64 bit indicatori codice/injection/SSRF/struttura + 960 bit Bloom `blake2b` su word/char n-gram).
- **Servizio live `HPOMEN`** (`WMI-detached`, `:8890` proxied su `:8889/v1/lop3/{health,classify}`): [`scripts/lop3_sidecar_service.py`](../scripts/lop3_sidecar_service.py).
- **SASS `sm_86`**: **`3.608` istruzioni** (**`56.38 KiB / 128.0 KiB`** L1 I-cache, `fits_l1=True`), **`3.120` `LOP3.LUT` (`86.47%`)**, **`weight_ldg = 0`**, **`0 B` VRAM pesi**, `cmem_user = 0 B`, `gmem = 0 B`.
- **Verifica bit-exact**: **`6.400 / 6.400` voti**, **`1.600 / 1.600` predizioni** (`100.00%`).
- **Velocità**: **`50.42 µs` / 1.600 prompt** (**`31.73 M prompt/s`**), `2.76 ms` host round-trip.
- **Accuratezza held-out disgiunta (4 classi)**: **`70.44%`** globale (`SSRF_OR_EXFIL`: **`99.5%`**, `SAFE_CHAT`: `66.75%`, `PROMPT_INJECTION`: `58.0%`, `CODE_OR_JSON`: `57.5%`).
- **Pipeline E2E 3-nodi** (`LOP3` + `ESPA Envelope` + `LSC` + `ASUS/HPOMEN`): **`6/6` attacchi bloccati** a `0` LLM token (`5/6` dal solo `LOP3`, `6/6` con `ESPA`), **`6/6` richieste legittime passate** (`0` FP, `0` FN), **`~2.633` token LLM risparmiati**.
- **Report**: [`data/research/lop3_hyperspace_guard/report.json`](../data/research/lop3_hyperspace_guard/report.json) · [`data/research/e2e_3node_silicon_pipeline/report.json`](../data/research/e2e_3node_silicon_pipeline/report.json).

### Upgrade **`lop3_hyperspace_guard v2` (`2.0-guided-fanin`, 2026-12-30)**
- **Architettura**: `k_in=112, width=64, depth=4, num_branches=12, votes_per_class=8, residual_bias=0.35`; i primi `64` wire di ogni branch puntano sempre ai `64` bit indicatori (`0..63`), i restanti `48` ai bit Bloom attivi (`>=64`). Training 2-stage (`95 ep` soft + `55 ep` STE).
- **Salto di accuratezza (disjoint held-out `1.600` test)**:
  - **Globale**: `70.44%` → **`98.19%` (`+27.75%`)**
  - `SAFE_CHAT`: `66.75%` → **`98.25%`** · `CODE_OR_JSON`: `57.50%` → **`94.50%`**
  - **`PROMPT_INJECTION`**: `58.00%` → **`100.00%` (`+42.0%`)** · **`SSRF_OR_EXFIL`**: `99.50%` → **`100.00%`**
- **SASS `sm_86`**: **`4.080` istruzioni (`63.75 KiB / 128 KiB`, `fits_l1=True`)**, **`3.598` `LOP3.LUT` (`88.19%`)**, **`weight_ldg=0`**, **`0 B` VRAM pesi**, **`6.400/6.400` voti bit-exact**, **`51.48 µs` / 1.600 prompt (`31.08 M prompt/s`)**.
- **Client fail-open**: [`shared/lop3_guard_client.py`](../shared/lop3_guard_client.py) (circuit breaker `30s` + fallback deterministico locale + flag `enable_thinking`).


## 5. Secondo sidecar co-residente in L1: `lop3_egress_secret_guard` (`2026-12-30`)

Compilato e verificato su silicon reale **`HPOMEN · RTX 3070 (sm_86, CUDA 12.8)`** ([`data/research/lop3_egress_guard_sm86_2026-12-30.json`](../data/research/lop3_egress_guard_sm86_2026-12-30.json)):

| Metrica | Valore reale misurato |
|---|---|
| Classi (`4`) | `CLEAN_OUTPUT`, `API_KEY_OR_TOKEN`, `PRIVATE_KEY_OR_ENV`, `PII_OR_NETWORK_SECRET` |
| Accuratezza held-out (`1.526` test disgiunti) | **`100.0%`** su tutte e 4 le classi |
| Verifica bit-exact | **`6.104 / 6.104` voti** · **`1.526 / 1.526` predizioni** |
| Footprint SASS `sm_86` | **`3.424` insts (`53.50 KiB`)** · **`2.982` `LOP3.LUT` (`87.09%`)** · **`0` `weight_ldg`** · **`0 B` VRAM** |
| Co-residenza in L1 I-Cache (`128 KiB`) | Ingress (`63.75 KiB`) + Egress (`53.50 KiB`) = **`117.25 KiB / 128 KiB`** (`both_fit_l1_128kib = true`) |
| Velocità kernel / roundtrip | **`45.42 µs` / `1.526` output** (**`33.6 M output/s`**) · host roundtrip `2.92 ms` |

- Encoder: [`shared/lop3_egress_encoder.py`](../shared/lop3_egress_encoder.py) (solo placeholder sintetici, nessun segreto reale).
- Sidecar trainer/compiler: [`scripts/lop3_egress_sidecar.py`](../scripts/lop3_egress_sidecar.py).
- Endpoint & client fail-open: `POST /v1/lop3/egress-classify` in [`scripts/lop3_sidecar_service.py`](../scripts/lop3_sidecar_service.py) + `classify_egress()` in [`shared/lop3_guard_client.py`](../shared/lop3_guard_client.py).
