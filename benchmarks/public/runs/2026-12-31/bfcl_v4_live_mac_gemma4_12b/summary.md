# BFCL v4 — gemma4:12b

- Endpoint: `http://127.0.0.1:11434/v1/chat/completions`
- Harness: `bfcl-eval 2026.3.23` (official `convert_to_tool` + `ast_checker`)
- Totale: **83/112 (74.11%)**
- Latenza globale: p50 `8457.4 ms`, p95 `45864.7 ms`

| Categoria | Passati | Totale | Accuracy | p50 (ms) | p95 (ms) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `live_simple` | 20 | 20 | **100.00%** | 3919.8 | 6813.6 |
| `live_multiple` | 17 | 20 | **85.00%** | 6950.1 | 12722.2 |
| `live_parallel` | 13 | 16 | **81.25%** | 5851.3 | 26075.8 |
| `live_parallel_multiple` | 11 | 20 | **55.00%** | 11417.2 | 21341.4 |
| `live_irrelevance` | 12 | 20 | **60.00%** | 33704.3 | 58768.6 |
| `live_relevance` | 10 | 16 | **62.50%** | 15789.6 | 44621.1 |
