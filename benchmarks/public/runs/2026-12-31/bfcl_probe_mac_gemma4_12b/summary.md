# BFCL v4 — gemma4:12b

- Endpoint: `http://127.0.0.1:11434/v1/chat/completions`
- Harness: `bfcl-eval 2026.3.23` (official `convert_to_tool` + `ast_checker`)
- Totale: **3/4 (75.00%)**
- Latenza globale: p50 `8419.7 ms`, p95 `15635.2 ms`

| Categoria | Passati | Totale | Accuracy | p50 (ms) | p95 (ms) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `simple_python` | 2 | 2 | **100.00%** | 1336.5 | 8419.7 |
| `irrelevance` | 1 | 2 | **50.00%** | 5854.2 | 15635.2 |
