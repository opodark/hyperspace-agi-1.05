# BFCL v4 — HyperSpace 3-Node Local Fleet Report (2026-12-31)

Frase difendibile: **«Il sistema HyperSpace, su 3 nodi locali con `bfcl-eval 2026.3.23` ufficiale (AST checker deterministico, nessun modello giudice), ottiene i risultati seguenti a costo API = $0 e con dati 100% on-prem.»**

## Risultati per nodo (100 item: 20 × 5 categorie core)

| Nodo | Modello live | `simple_python` | `multiple` | `parallel` | `parallel_multiple` | `irrelevance` | **Totale** | p50 | p95 |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **HP OMEN (`:8889`)** | `unsloth/gemma-4-26B-A4B-it-GGUF` | 95.0% | 95.0% | 75.0% | 90.0% | 100.0% | **91/100 (91.00%)** | `6714 ms` | `23934 ms` |
| **ASUS (`:8889`)** | `qwen4-35b-a3b-ud-q4_k_xl` | 85.0% | 90.0% | 80.0% | 95.0% | 90.0% | **88/100 (88.00%)** | `21110 ms` | `70279 ms` |
| **Mac Air M5 (`:11434`)** | `gemma4:12b` | 95.0% | 95.0% | 55.0% | 90.0% | 90.0% | **85/100 (85.00%)** | `7106 ms` | `29256 ms` |

## Analisi Ensemble & Complementarità (100 item)

| Strategia | Passati | Totale | Accuracy | Note |
| :--- | :---: | :---: | :---: | :--- |
| **Majority Vote 2/3 (live, zero oracle)** | **91** | 100 | **91.00%** | Consenso esatto tra 3 nodi, tie-break → HP OMEN |
| Oracle 2 nodi (`OMEN ∪ ASUS`) | 94 | 100 | 94.00% | Upper bound: ASUS salva 3 casi di OMEN, OMEN salva 6 di ASUS |
| Oracle 3 nodi (`OMEN ∪ ASUS ∪ Mac`) | 94 | 100 | 94.00% | Upper bound sull'intera flotta |

### Dove emerge la complementarità
- **ASUS (`qwen4-35b`) salva HP OMEN (`gemma-4-26B`)** su **3** task (soprattutto chiamate parallele): `parallel_1, parallel_13, parallel_multiple_3`
- **HP OMEN (`gemma-4-26B`) salva ASUS (`qwen4-35b`)** su **6** task (soprattutto `irrelevance` e `simple_python`): `irrelevance_1, irrelevance_11, multiple_10, parallel_6, simple_python_17, simple_python_5`
- **Falliti da tutti e 3 i nodi (6)**: `multiple_7, parallel_19, parallel_3, parallel_9, parallel_multiple_6, simple_python_13`

### Condizioni sperimentali (riproducibili)
- Harness: `bfcl-eval 2026.3.23` (`convert_to_tool` + `ast_checker` ufficiali), script `scripts/bfcl_bench.py`
- Parametri identici su tutti i nodi: `temperature=0.0`, `max_tokens=1024`, `timeout=180s`
- Costo API: **`$0`** · Dati inviati a cloud esterni: **`0 byte`**
- Artefatti grezzi: `bfcl_v4_100_{omen_gemma4_26b,asus_qwen4_35b,mac_gemma4_12b}/{manifest.json,results.jsonl,summary.json,summary.md}`
