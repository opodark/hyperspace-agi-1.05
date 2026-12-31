# Smart Fleet Tool Router — BFCL v4 Full 212 Evaluation (Zero-Oracle)

- **Modalità:** `active_judge_live` (`compare_exact_args=False`)
- **Flotta:** Primary=`HP OMEN (gemma-4-26B-A4B)` · Secondary=`Mac M5 (Ornith-1.5-9B)` · Active Judge=`ASUS (qwen4-35b-a3b-ud-q4_k_xl)`
- **Risultato Zero-Oracle:** **`194/212 (91.51%)`** (vs miglior singolo nodo `183/212 = 86.32%`, **`+5.19` punti**, Oracle 3-nodi `202/212 = 95.28%`)
- **Chiamate medie per richiesta:** **`2.14`** (`ASUS` invocato live come Judge solo **`17/212`** volte = `8.0%`, accuratezza Judge sui disaccordi: `16/17`)
- **Distribuzione strategie:** `{'quorum_agree': 184, 'active_judge': 17, 'majority_vote': 6, 'primary_fallback': 2, 'schema_gate_win': 3}`

## Confronto per Categoria

| Categoria | N | HP OMEN (26B) | Mac Ornith (9B) | ASUS (35B) | **Smart Fleet Router** |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `simple_python` | 20 | 19/20 (95.0%) | 19/20 (95.0%) | 17/20 (85.0%) | **19/20 (95.0%)** |
| `multiple` | 20 | 19/20 (95.0%) | 19/20 (95.0%) | 18/20 (90.0%) | **19/20 (95.0%)** |
| `parallel` | 20 | 15/20 (75.0%) | 18/20 (90.0%) | 16/20 (80.0%) | **17/20 (85.0%)** |
| `parallel_multiple` | 20 | 18/20 (90.0%) | 20/20 (100.0%) | 19/20 (95.0%) | **20/20 (100.0%)** |
| `irrelevance` | 20 | 20/20 (100.0%) | 18/20 (90.0%) | 18/20 (90.0%) | **20/20 (100.0%)** |
| `live_simple` | 20 | 19/20 (95.0%) | 19/20 (95.0%) | 19/20 (95.0%) | **19/20 (95.0%)** |
| `live_multiple` | 20 | 18/20 (90.0%) | 15/20 (75.0%) | 16/20 (80.0%) | **18/20 (90.0%)** |
| `live_parallel` | 16 | 14/16 (87.5%) | 13/16 (81.2%) | 12/16 (75.0%) | **15/16 (93.8%)** |
| `live_parallel_multiple` | 20 | 12/20 (60.0%) | 13/20 (65.0%) | 13/20 (65.0%) | **15/20 (75.0%)** |
| `live_irrelevance` | 20 | 19/20 (95.0%) | 15/20 (75.0%) | 14/20 (70.0%) | **19/20 (95.0%)** |
| `live_relevance` | 16 | 10/16 (62.5%) | 13/16 (81.2%) | 13/16 (81.2%) | **13/16 (81.2%)** |
