# Nota R&D — `ESPA` (`arXiv:2612.29160v1`, LUMI · Log-Structured Context · FusedSearch)

- **Data analisi**: 2026-12-28
- **Fonte**: Zhixuan Liu et al. (DAGroup Peking University, Monash, UCSB), *"ESPA: An Efficient and Secure Personal Assistant Powered by Trillion-Parameter Models on Consumer Devices"*, `arXiv:2612.29160v1`, 17 dicembre 2026.
- **Repository dichiarato**: <https://github.com/DAGroup-PKU/ESPA>
- **Decisione**: Riferimento architetturale prioritario per **LSC**, **FusedSearch** e **Security by Construction**; non sostituto drop-in di Ollama su Mac M5 (`16 GB`).

## Le 3 innovazioni chiave

1. **`LUMI` (inferenza MoE oltre la RAM)**:
   - Cache gerarchica **inclusiva** 3-tier (`GPU ⊆ host ⊆ SSD`) con *wave prefill*, overlap PCIe/SSD e grafi CUDA per-layer (*bit-exact*).
   - `DeepSeek-V4-Pro` 1.6T su RTX 5090 laptop 24 GB / 192 GB RAM (`2.07 tok/s`), `748B` su iPhone 12 GB (`~1.5 tok/s`), `15.1×` più veloce di oMLX su M5 Max quando il modello eccede la RAM.
   - Lezioni negative (Appendix H): prefetch speculativo `−20%`, LFU `+78%`, CPU expert kernel sul laptop non paga (stesso memory controller delle copie PCIe).
2. **`Log-Structured Context` (`LSC`)**:
   - Conversazione **append-only byte-exact** (salva e ripete l'output grezzo del modello; timestamp resi una sola volta).
   - **Hysteretic trimming** ($\rho = 0.6$): taglia raramente a blocchi interi al 60% del budget invece di invalidare la prefix cache a ogni turno.
   - **Extractive folding**: su input giganti estrae le frasi più rilevanti mantenendo ordine e provenienza.
   - TTFT follow-up: `3s → 0.05–0.08s` (`−97%`); input `214K` tok: `84.3s → 5.0s` (`16.9×`).
3. **`FusedSearch`**:
   - Fonde `search + fetch (3 pagine parallele) + estrazione passaggi (≤900 char/pag)` in **1 sola tool call** (`T_soft = 3s`, `T_hard = 6s`, `T_read = 3.8s`).
   - Da **4 round → 1 round**, **−84% caratteri** (`6.3×` meno), mediana `12.4s → 6.8s`.

## Sicurezza by Construction (adottabile subito in HyperSpace)

- **Provenance delimiters**: segmenti `tool`/`web`/`memory`/`fold` marcati come dati non fidati, neutri rispetto ai marker di chat-template.
- **Vault credenziali out-of-band**: credenziali iniettate dal tool al runtime (max 2h), mai visibili nel prompt.
- **Approval legata al payload esatto** + **receipt obbligatoria** prima di dichiarare successo.
- **Browser isolato SSRF-safe**: solo HTTPS pubblici con DNS pinning (blocca `localhost` e LAN).

## Implementazione & misura reale in HyperSpace (`ASUS · qwen4-35b-a3b`, 2026-12-30)

- **Modulo locale**: [`shared/log_structured_context.py`](../shared/log_structured_context.py) (`LogStructuredContext`, `rho = 0.6`, `extractive_fold`, `prefix_digest` SHA-256).
- **Test unitari**: [`tests/test_log_structured_context.py`](../tests/test_log_structured_context.py).
- **Benchmark live 8 turni** ([`scripts/missions/exp_espa_lsc_hysteretic_asus.py`](../scripts/missions/exp_espa_lsc_hysteretic_asus.py), budget `3.600` token):
  - `SLIDING_WINDOW_RAW`: `4` trim (`prefix_preserved = 0.50`) · `18.772` prompt tok · `32.13s` · recall **`2/5` (`40%`)**
  - **`ESPA_LSC_RHO_06`**: **`0` trim (`prefix_preserved = 1.00`)** · `7` fold estrattivi · **`9.414` prompt tok (`−49.9%`)** · `34.38s` · recall **`5/5` (`100%`)**
- **Report**: [`data/research/espa_lsc_asus/report.json`](../data/research/espa_lsc_asus/report.json).

## Limiti da ricordare

- *"1.6T su laptop"* richiede **192 GB RAM host + NVMe Gen5** (`1.22–2.07 tok/s` lossless).
- La **KV relocation** dopo il taglio $\rho=0.6$ è modellata, non ancora misurata end-to-end sulla qualità.
