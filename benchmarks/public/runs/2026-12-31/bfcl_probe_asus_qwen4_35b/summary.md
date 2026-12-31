# BFCL v4 — qwen4-35b-a3b-ud-q4_k_xl

- Endpoint: `http://100.64.31.18:8889/v1/chat/completions`
- Harness: `bfcl-eval 2026.3.23` (official `convert_to_tool` + `ast_checker`)
- Totale: **3/4 (75.00%)**
- Latenza globale: p50 `16141.9 ms`, p95 `59916.9 ms`

| Categoria | Passati | Totale | Accuracy | p50 (ms) | p95 (ms) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `simple_python` | 2 | 2 | **100.00%** | 8415.2 | 12202.7 |
| `irrelevance` | 1 | 2 | **50.00%** | 16141.9 | 59916.9 |
