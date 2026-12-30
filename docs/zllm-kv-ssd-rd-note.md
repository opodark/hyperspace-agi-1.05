# Nota R&D — `zLLM` (KV-cache compressa su SSD e composizione RoPE-shifted)

- **Data valutazione**: 2026-12-27
- **Repository**: <https://github.com/MuhammadSadiyev/zllm>
- **Stato upstream**: 26 ⭐, 3 fork, 1 issue aperta, aggiornato il 2026-12-27
- **Licenza**: README dichiara `Apache-2.0`; GitHub riporta `NOASSERTION` su `LICENSE` (da verificare prima di qualsiasi vendoring)
- **Decisione**: **Solo R&D / osservazione** — non sostituisce Ollama né `llama.cpp` nello stack principale

## Idee riutilizzabili per HyperSpace (Resin / RAG locale)

1. **KV-cache persistente su SSD (`KVC2`)**: indicizzazione unica di `.txt`, `.md` e `.pdf` con salvataggio del KV-cache compresso su NVMe per evitare il re-prefill ad ogni domanda (dichiarato `15–18×` più veloce e `6.6×` più piccolo su `Qwen2.5-1.5B`).
2. **Composizione KV multi-documento con RoPE shift** (`--top-k N`): combina più blocchi KV pre-computati a runtime senza ri-leggere i sorgenti.
3. **Runtime C11 + OpenMP stand-alone (`zllm-run`)**: formato `.zllm` singolo file (3-plane Bit-Plane FFN, INT4 group-32 attention, `lm_head` Plane-0 screening) con server OpenAI-compatibile (`zllm serve`).

## Limiti attuali

- **Qualità QAT ancora acerba**: dopo 1.000 step di QAT densa 3-bit il progetto riporta `PPL 30.06` (`RAG 66.7%`, `Math 50.0%`), inferiore ai quantizzati `Q4_K_M`/FP16 standard.
- **Perimetro benchmark ristretto**: valutato principalmente su `Qwen2.5-1.5B`.
- **Hardware**: ottimizzato per CPU x86 (`AVX-512`/OpenMP) e CUDA; nessun backend Metal nativo per Mac M5.

## Quando rivalutarlo

- Quando `zLLM` supererà benchmark su modelli `7B–14B` con qualità `Q4` comparabile a `llama.cpp`.
- Oppure se vogliamo sperimentare un prototipo isolato di **SSD KV-cache persistente** sui nodi `OMEN`/`ASUS` (CUDA/x86) in coppia con `Resin` e `docs/sgf-kv-compression-rd-note.md`.
