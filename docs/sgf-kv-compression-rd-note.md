# Nota R&D — Semantic Gravity Fields (`arXiv:2612.17084`) & Compressione KV a Memoria Fissa

- **Fonte**: Curtis Siemens (SemGrav Inc.), *"Fixed Memory, Long Context: Semantic Gravity Fields for Unmodified Language Models"*, `arXiv:2612.17084`, 10 dicembre 2026.
- **Stato IP / Riproducibilità**: **patent pending**, **nessun codice pubblico**, omessi *merge-cost function*, *orbital write gates*, *recall scoring* e gran parte dei parametri. Tutti i risultati sono *self-reported* e in attesa di verifica indipendente.
- **Regola per HyperSpace**: usare **solo** come spunto concettuale / riferimento di letteratura pubblica (`AsymKV`, `KVSlimmer`, `ReAttention`, `CacheBlend`, `EM-LLM`), senza copiare implementazioni proprietarie o brevettate.

## Sintesi tecnica (da PDF integrale, 27 pp.)

1. **Livello 1 — *The Field* (stato residente fisso)**:
   - Layout per ogni layer globale: `[anchor][gist wells][recalled pool][bridge][window][current token]`.
   - Su `Gemma 4 E2B`: 20/35 layer condividono KV, 12/35 sono sliding-window (512 tok), solo **3/35 sono global-attention** (~6.3 KB/tok full KV).
   - Chiavi salvate **pre-RoPE** ($k_{\text{pre}}$), fuse come **centroidi pesati per massa** e ri-posizionate in un frame fisso `[0, 1.071]` anche a `4M` token (~`18.6 MB` residenti vs `25.8 GB` full KV).
   - Nei run da `20.000` turni (`8.4M` tok E2B, `9.2M` tok Llama-3.2-1B) con orbital memory spenta: memoria, velocità e failure rate piatti.
2. **Livello 2 — *Orbital Memory & Rehydration*** (su disco, separato dai `19 MB`):
   - Salva enunciati come testo (gate basato su *surprisal* + altri gate non pubblicati), con **copie ritirate collegate** quando un fatto viene aggiornato.
   - Al turno successivo seleziona candidati (parole rare + attenzione dal prompt + link + storia aggiornamenti) e fa **KV rehydration** usando un secondo contesto sugli stessi pesi (`[system][preceding text][statement]`).
   - Disco: mediana `7.3 MB` a `1M–4M`, max `52.4 MB` a `4M` (+ `157 MB` buffer fissi).

## Limiti e compromessi misurati nel paper

- **Prefill lento**: `995 → 722–853 tok/s` flat contro `25.196 → 5.284 tok/s` di Full KV (`2M` tok = `40–45 min`, `4M` tok = `65–95 min`).
- **Decode**: `51–53 tok/s` (RULER) / `54–67 tok/s` (chat) contro `190 → 131 tok/s` di Full KV.
- **Ablazioni mancanti**: nessuna ablazione di *orbital recall* su RULER; nessun confronto *KV rehydration* vs *prompt-pasting*; nessun confronto a parità di budget con `AsymKV`/`KVSlimmer`/`InfiniPot`/`LaCache`.
- **Conteggio esatto globale** (`frequent words`): strutturalmente inferiore a Full KV a ogni lunghezza.

## 3 direzioni R&D aperte per HyperSpace

1. **`Gemma 4 E2B` (Setup Copilot v1.06) — *thinking on* per memoria/triage**:
   In `deep4y`, a parità esatta di fatti disponibili (`333/424`), **thinking ON** ha portato l'accuratezza da **`54.2%` a `71.0%`** (RULER 8K: `82.4 → 89.0`) tagliando 24/30 contraddizioni *"Non ho record... hai menzionato X"*, al costo di soli ~`2 tok/s`. Da valutare come flag opzionale sui task di triage/diagnostica in `onboarding/node_copilot.py`.
2. **`hermes` — fatti con storia & copie ritirate collegate**:
   Quando una configurazione, porta o preventivo cambia valore, mantenere il valore corrente **collegato** alla versione precedente (*superseded*) invece di sovrascrivere o duplicare senza relazione.
3. **`Resin 1.06` — letteratura aperta di KV merging / pre-RoPE**:
   Monitorare e sperimentare solo su metodi pubblici/aperti (`AsymKV`, `KVSlimmer`, `ReAttention`, `CacheBlend`) per ridurre il consumo KV sui nodi con VRAM limitata (RTX 3070 8 GB su OMEN, 16 GB unificati su Mac M5).
