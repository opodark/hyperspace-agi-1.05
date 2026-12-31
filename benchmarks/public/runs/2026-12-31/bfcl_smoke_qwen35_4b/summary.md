# BFCL v4 — qwen3.5:4b

- Endpoint: `http://127.0.0.1:11434/v1/chat/completions`
- Harness: `bfcl-eval 2026.3.23` (official `convert_to_tool` + `ast_checker`)
- Totale: **14/15 (93.33%)**
- Latenza globale: p50 `7824.2 ms`, p95 `16768.6 ms`

| Categoria | Passati | Totale | Accuracy | p50 (ms) | p95 (ms) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `simple_python` | 3 | 3 | **100.00%** | 5346.2 | 6282.6 |
| `multiple` | 3 | 3 | **100.00%** | 7359.9 | 9934.3 |
| `parallel` | 3 | 3 | **100.00%** | 7824.2 | 8971.8 |
| `parallel_multiple` | 3 | 3 | **100.00%** | 8011.9 | 12726.3 |
| `irrelevance` | 2 | 3 | **66.67%** | 16768.6 | 18936.0 |
