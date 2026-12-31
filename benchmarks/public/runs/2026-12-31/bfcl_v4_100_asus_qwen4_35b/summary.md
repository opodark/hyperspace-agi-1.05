# BFCL v4 — qwen4-35b-a3b-ud-q4_k_xl

- Endpoint: `http://100.64.31.18:8889/v1/chat/completions`
- Harness: `bfcl-eval 2026.3.23` (official `convert_to_tool` + `ast_checker`)
- Totale: **88/100 (88.00%)**
- Latenza globale: p50 `21109.7 ms`, p95 `70278.9 ms`

| Categoria | Passati | Totale | Accuracy | p50 (ms) | p95 (ms) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `simple_python` | 17 | 20 | **85.00%** | 11253.9 | 16064.3 |
| `multiple` | 18 | 20 | **90.00%** | 15548.1 | 31401.2 |
| `parallel` | 16 | 20 | **80.00%** | 22314.2 | 35332.0 |
| `parallel_multiple` | 19 | 20 | **95.00%** | 21996.0 | 34558.2 |
| `irrelevance` | 18 | 20 | **90.00%** | 35521.5 | 87942.7 |
