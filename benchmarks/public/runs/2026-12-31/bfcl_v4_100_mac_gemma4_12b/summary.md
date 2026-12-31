# BFCL v4 — gemma4:12b

- Endpoint: `http://127.0.0.1:11434/v1/chat/completions`
- Harness: `bfcl-eval 2026.3.23` (official `convert_to_tool` + `ast_checker`)
- Totale: **85/100 (85.00%)**
- Latenza globale: p50 `7106.2 ms`, p95 `29256.2 ms`

| Categoria | Passati | Totale | Accuracy | p50 (ms) | p95 (ms) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `simple_python` | 19 | 20 | **95.00%** | 3025.8 | 4756.6 |
| `multiple` | 19 | 20 | **95.00%** | 6136.0 | 12450.0 |
| `parallel` | 11 | 20 | **55.00%** | 7296.3 | 17452.5 |
| `parallel_multiple` | 18 | 20 | **90.00%** | 7983.8 | 13951.6 |
| `irrelevance` | 18 | 20 | **90.00%** | 19189.9 | 33838.7 |
