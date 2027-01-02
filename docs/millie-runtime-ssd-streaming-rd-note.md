# Nota R&D — `llmsforall/millie-runtime` (Expert Streaming + Attention Streaming su SSD)

- **Data inserimento:** 2027-01-01
- **Repository:** `https://github.com/llmsforall/millie-runtime` (`MIT`, C++ su `llama.cpp`, 116 ⭐)
- **Paper di riferimento:** `arXiv:2611.41874`
- **Stato:** Nota R&D (nessun download eseguito; riferimento diretto per `zLLM` / streaming SSD su flotta locale)

---

## 1. Perché conta per HyperSpace

`millie-runtime` implementa in codice aperto (**MIT**) ciò che nella nostra knowledge base chiamiamo *SSD streaming*: esegue modelli MoE molto più grandi della RAM/VRAM leggendo da SSD gli esperti "freddi" on-demand e tenendo residenti solo gli esperti caldi:

1. **Expert Streaming + Hot Experts** (`docs/hot-experts.md`):
   - `--hot-experts N` (`8..256` per layer): mantiene residenti `N` esperti per layer in LRU e legge da disco/GGUF gli esperti mancanti.
   - `--hot-expert-bias` (default `1.0`): aggiunge un bias ai logit di routing per favorire gli esperti già residenti in RAM/Metal e ridurre i miss su disco.
   - Su Apple Silicon (Metal) usa buffer dedicati per gli esperti invece del `mmap` dell'intero file.
2. **Attention Streaming + Q8 KV Cache persistente**: mantiene la KV cache a lunghezza nativa anche su dispositivi con poca memoria.
3. **MTP / DFlash Draft + Server OpenAI**:
   - Espone su `127.0.0.1:28297` `/v1/chat/completions`, **`/v1/responses`** e **function tools** (compatibile con `SmartFleetToolRouter`).
   - Supporta head Multi-Token Prediction (MTP) e `DFlash` draft.

---

## 2. Taglie esatte su Hugging Face (`llmsforall/Millie-*`)

| Modello Hugging Face | Dimensione totale | File GGUF | Target flotta HyperSpace |
|---|---:|---:|---|
| `llmsforall/Millie-35B-A3B-7GB` | **`6.91 GB`** | 2 | **Mac M5** (entra comodamente nei `25 GiB` liberi) |
| `llmsforall/Millie-1.1-35B-A3B-Ternary` | **`8.61 GB`** | 2 | **Mac M5** (35B-A3B ternario + vision projector) |
| `llmsforall/Millie-35B-A3B-9GB` | `8.92 GB` | 2 | Mac M5 / OMEN / ASUS |
| `llmsforall/Millie-35B-A3B-11GB` | `10.94 GB` | 2 | Mac M5 / OMEN / ASUS |
| `llmsforall/Millie-Qwen4-35B-A3B-Q4` | `26.43 GB` | 8 + `flash-router.bin` | **HP OMEN / ASUS** (confronto diretto vs `qwen4-35b-a3b`) |
| `llmsforall/Millie-2-Flash-Preview-2026-12-05` | `27.02 GB` | 9 | **HP OMEN / ASUS** (lookahead router + Metal/Vulkan) |
| `llmsforall/Millie-2-Ternary` | `36.91 GB` | 1 (+ MTP) | **HP OMEN / ASUS** (streaming SSD da ~37 GB) |
| `llmsforall/Millie-2-Q3` | `56.36 GB` | 1 (+ MTP) | **HP OMEN / ASUS** (solo con ~60 GB disco liberi) |

---

## 3. Esperimenti possibili (quando si decide di provarlo)

1. **Su `Mac M5` (`--hot-experts` su Metal)**: scaricare `Millie-1.1-35B-A3B-Ternary` (`8.61 GB`) o `Millie-35B-A3B-7GB` (`6.91 GB`) e misurare `tok/s` e qualità BFCL v4 con `--hot-experts 32/64` vs `Ornith-1.5-9B`.
2. **Su `HP OMEN` / `ASUS` (`Windows/Linux`)**: testare `Millie-2-Ternary` (`36.9 GB`) o `Millie-Qwen4-35B-A3B-Q4` (`26.4 GB`) in streaming SSD su `:28297` per verificare se l'expert streaming supera il nostro offload CPU+GPU attuale in latenza e accuracy.
3. **Riuso codice (`MIT`)**: estrarre la logica `hot_experts` + `hot_expert_bias` per il nostro filone `zLLM` / KV-cache persistente su SSD.
