# BFCL v4 — HyperSpace 3-Node Local Fleet Full Report (212 Item × 3 Nodi = 636 Valutazioni)

**Data:** 2026-12-31 · **Harness:** `bfcl-eval 2026.3.23` (`convert_to_tool` + `ast_checker` ufficiali) · **Costo API:** `$0` · **Dati cloud:** `0 byte`

Frase difendibile: **«Su 212 prompt ufficiali BFCL v4 (11 categorie: 5 core + 6 live user-contributed), i modelli locali della flotta HyperSpace raggiungono l'86.32% in singolo nodo (HP OMEN), l'88.21% con Majority Vote 2/3 live (zero oracle) e il 92.45% come Oracle 2/3 nodi, a costo API = $0 e privacy 100% on-prem.»**

## Riepilogo Generale (212 item per nodo)

| Nodo | Modello live | Core (100) | Live (112) | **Totale (212)** | p50 | p95 |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| **HP OMEN (`:8889`)** | `unsloth/gemma-4-26B-A4B-it-GGUF` | 91/100 (91.0%) | 92/112 (82.14%) | **183/212 (86.32%)** | `7310 ms` | `35093 ms` |
| **ASUS (`:8889`)** | `qwen4-35b-a3b-ud-q4_k_xl` | 88/100 (88.0%) | 87/112 (77.68%) | **175/212 (82.55%)** | `21378 ms` | `84420 ms` |
| **Mac Air M5 (`:11434`)** | `gemma4:12b` | 85/100 (85.0%) | 83/112 (74.11%) | **168/212 (79.25%)** | `7762 ms` | `40844 ms` |
| **Mac Air M5 (`:11434`)** | `Ornith-1.5-9B-GGUF:Q4_K_M` | **94/100 (94.0%)** | 88/112 (78.57%) | **182/212 (85.85%)** | `14874 ms` | `75772 ms` |
| **HP OMEN (`:8889`, test A/B)** | `Ornith-1.5-35B-A3B-GGUF` | 93/100 (93.0%) | 81/112 (72.32%) | **174/212 (82.08%)** | `9058 ms` | `30227 ms` |

## Dettaglio per Categoria (11 categorie ufficiali BFCL v4)

| Categoria | N | HP OMEN (`gemma-4-26B`) | ASUS (`qwen4-35b`) | Mac M5 (`gemma4:12b`) | Mac M5 (`Ornith-1.5-9B`) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `simple_python` | 20 | 19/20 (95.0%) | 17/20 (85.0%) | 19/20 (95.0%) | 19/20 (95.0%) |
| `multiple` | 20 | 19/20 (95.0%) | 18/20 (90.0%) | 19/20 (95.0%) | 19/20 (95.0%) |
| `parallel` | 20 | 15/20 (75.0%) | 16/20 (80.0%) | 11/20 (55.0%) | **18/20 (90.0%)** |
| `parallel_multiple` | 20 | 18/20 (90.0%) | 19/20 (95.0%) | 18/20 (90.0%) | **20/20 (100.0%)** |
| `irrelevance` | 20 | 20/20 (100.0%) | 18/20 (90.0%) | 18/20 (90.0%) | 18/20 (90.0%) |
| `live_simple` | 20 | 19/20 (95.0%) | 19/20 (95.0%) | 20/20 (100.0%) | 19/20 (95.0%) |
| `live_multiple` | 20 | 18/20 (90.0%) | 16/20 (80.0%) | 17/20 (85.0%) | 15/20 (75.0%) |
| `live_parallel` | 16 | 14/16 (87.5%) | 12/16 (75.0%) | 13/16 (81.2%) | 13/16 (81.2%) |
| `live_parallel_multiple` | 20 | 12/20 (60.0%) | 13/20 (65.0%) | 11/20 (55.0%) | **13/20 (65.0%)** |
| `live_irrelevance` | 20 | 19/20 (95.0%) | 14/20 (70.0%) | 12/20 (60.0%) | 15/20 (75.0%) |
| `live_relevance` | 16 | 10/16 (62.5%) | 13/16 (81.2%) | 10/16 (62.5%) | **13/16 (81.2%)** |

## Complementarità & Ensemble (212 item)

| Strategia | Passati | Totale | Accuracy |
| :--- | :---: | :---: | :---: |
| **Majority Vote 2/3 (live, zero oracle, tie→OMEN)** | **187** | 212 | **88.21%** |
| Oracle 2 nodi (`OMEN ∪ ASUS`) | 196 | 212 | **92.45%** |
| Oracle 3 nodi (`OMEN ∪ ASUS ∪ Mac gemma4`) | 196 | 212 | **92.45%** |
| **Oracle 2 nodi (`OMEN ∪ Mac Ornith-1.5-9B`)** | **200** | 212 | **94.34%** |
| **Oracle 3 nodi (`OMEN ∪ ASUS ∪ Mac Ornith-1.5-9B`)** | **202** | 212 | **95.28%** |

- **Ornith-1.5-9B (9B Q4_K_M) su Mac M5** raggiunge **182/212 (85.85%)** (+14 item / +6.60 punti sopra `gemma4:12b`, +7 item sopra `ASUS qwen4-35b`, a 1 solo item da `HP OMEN 26B`), con **94/100 (94.0%)** sul blocco Core (#1 del cluster, `parallel_multiple 20/20`, `parallel 18/20`).
- Grazie alla diversità architetturale, **Ornith salva HP OMEN su 17 task** e **salva entrambi OMEN+ASUS su 6 task**, riducendo i falliti da tutti e 3 i nodi da `16/212 (7.5%)` a **`10/212 (4.7%)`**.
- **Nota operativa**: 3 dei 24 fail live di `Ornith` sono errori infrastrutturali Ollama (`2× http_500` parser JSON + `1× timeout` su `live_irrelevance`).
- **Artefatti Ornith-1.5-9B**: `benchmarks/public/runs/2026-12-31/bfcl_v4_{100,live}_mac_ornith15_9b/`.
- **Test A/B `HP OMEN · Ornith-1.5-35B-A3B-GGUF`**: `Core 93/100` (`irrelevance 20/20`, `parallel_multiple 19/20`), ma `Live 81/112` (`live_multiple 11/20`, `live_parallel 10/16`, `6` errori di troncamento/JSON con `max_tokens=1024`) → `174/212 (82.08%)`. L'unione a 4 modelli resta ferma a `202/212 (95.28%)`: non supera `gemma-4-26B-A4B` (`183/212`) su OMEN né `Ornith-1.5-9B` (`182/212`) su Mac. Artefatti: `benchmarks/public/runs/2026-12-31/bfcl_v4_{100,live}_omen_ornith15_35b/`.

- **ASUS salva HP OMEN** su **13** task (punti di forza: chiamate parallele e `live_relevance`).
- **HP OMEN salva ASUS** su **21** task (punti di forza: `irrelevance`, `live_irrelevance`, `simple_python`).
- **Falliti da tutti e 3 i nodi**: **16** su 212 (7.5%).

## Artefatti Grezzi (riproducibilità)
- Core (100 item × 3): `benchmarks/public/runs/2026-12-31/bfcl_v4_100_{omen_gemma4_26b,asus_qwen4_35b,mac_gemma4_12b}/`
- Live (112 item × 3): `benchmarks/public/runs/2026-12-31/bfcl_v4_live_{omen_gemma4_26b,asus_qwen4_35b,mac_gemma4_12b}/`
- Runner: `scripts/bfcl_bench.py` (`temperature=0.0`, `max_tokens=1024`, `timeout=180s`).
