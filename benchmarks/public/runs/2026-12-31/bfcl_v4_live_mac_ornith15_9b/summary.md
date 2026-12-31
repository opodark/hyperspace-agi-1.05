# BFCL v4 — hf.co/ornith-ai/Ornith-1.5-9B-GGUF:Q4_K_M

- Endpoint: `http://127.0.0.1:11434/v1/chat/completions`
- Harness: `bfcl-eval 2026.3.23` (official `convert_to_tool` + `ast_checker`)
- Totale: **88/112 (78.57%)**
- Latenza globale: p50 `20008.6 ms`, p95 `104934.6 ms`

| Categoria | Passati | Totale | Accuracy | p50 (ms) | p95 (ms) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `live_simple` | 19 | 20 | **95.00%** | 8698.8 | 13039.7 |
| `live_multiple` | 15 | 20 | **75.00%** | 10582.1 | 26538.7 |
| `live_parallel` | 13 | 16 | **81.25%** | 12452.5 | 37389.9 |
| `live_parallel_multiple` | 13 | 20 | **65.00%** | 36331.7 | 84525.2 |
| `live_irrelevance` | 15 | 20 | **75.00%** | 71587.0 | 115098.3 |
| `live_relevance` | 13 | 16 | **81.25%** | 31948.7 | 52535.3 |
