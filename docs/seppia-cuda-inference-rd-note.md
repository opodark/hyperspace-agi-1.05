# Nota R&D — `sfumato-ai/seppia` (Bare-Metal C++20/CUDA LLM Inference)

- **Data valutazione**: 2026-12-31
- **Repository**: <https://github.com/sfumato-ai/seppia> (`1.343 ⭐`, C++20 / CUDA, aggiornato al `2026-12-31`)
- **Progetto gemello**: `sfumato-ai/tela` (inferenza C++20/CUDA zero-Python per immagine/video)
- **Decisione**: **Candidato R&D ad alta priorità per test isolato su `ASUS` (RTX 5060 `sm_120`, via WSL2 CUDA)**; non ancora integrato nel runtime di produzione per stato beta (`< v1.0.0`) e licenza `BUSL-1.1`.

## Perché combacia 1:1 con la nostra ricerca (`ESPA` / `LUMI` / `zLLM`)

1. **Zero Python / Zero PyTorch**: singolo binario C++20/CUDA verificato a `0` register spills e `0.00 MiB` VRAM leak.
2. **Modelli supportati identici al nostro stack**: `Qwen4-35B-A3B`, `Qwen3.6-35B-A3B`, `Muse-Glimmer-1.5-30B`, `NemoChonk-Nano-95B-A7B`, `Inkling-2-Mini`.
3. **Hardware compatibile con i nostri nodi**: fatbin ufficiali `sm_86` (**`HPOMEN` RTX 3070**), `sm_89` (Ada), `sm_120` (**`ASUS` RTX 5060**).
4. **KV-cache gerarchica `L1/L2/L3`** (VRAM → pinned RAM → NVMe) + quantizzazione `seal2` / `seal4` / `fp8` + `--vram-budget auto` + `--spill-mode hybrid` (molto promettente su GPU da 8 GB per MoE oversized e per riprovare `Muse-Glimmer-1.5-30B`).
5. **Drop-in dietro `node_v1_router.py :8889`**: espone nativamente `/v1/chat/completions`, `/v1/responses`, `/v1/messages`, `XGrammar` per JSON strutturato, `DFlash2` / Native MTP e thinking guardrails.

## Vincoli & caveat da rispettare

- **Licenza `BUSL-1.1`** (non OSI pura): gratuita per uso personale, accademico, valutazione e uso commerciale sotto `\$1M` di fatturato/funding; vietata per API hosted o oltre `\$1M` senza licenza commerciale.
- **Stato Beta**: gli autori stessi avvertono che fino a `v1.0.0` ci sono regressioni rapide.
- **Piattaforma**: installer `install.sh` Linux-first → su `ASUS`/`HPOMEN` Windows va testato in **WSL2 CUDA** in ambiente isolato, confrontando `tok/s`, TTFT e stabilità VRAM contro Strata (`41.9–53.4 tok/s`).
