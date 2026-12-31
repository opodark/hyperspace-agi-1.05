# BFCL v4 — ornith-ai/Ornith-1.5-35B-A3B-GGUF

- Endpoint: `http://100.104.238.125:8889/v1/chat/completions`
- Harness: `bfcl-eval 2026.3.23` (official `convert_to_tool` + `ast_checker`)
- Totale: **81/112 (72.32%)**
- Latenza globale: p50 `9227.1 ms`, p95 `32536.3 ms`

| Categoria | Passati | Totale | Accuracy | p50 (ms) | p95 (ms) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `live_simple` | 19 | 20 | **95.00%** | 5076.2 | 6572.6 |
| `live_multiple` | 11 | 20 | **55.00%** | 6974.0 | 25962.1 |
| `live_parallel` | 10 | 16 | **62.50%** | 7439.6 | 32536.3 |
| `live_parallel_multiple` | 12 | 20 | **60.00%** | 11643.3 | 16176.9 |
| `live_irrelevance` | 17 | 20 | **85.00%** | 22538.6 | 34565.0 |
| `live_relevance` | 12 | 16 | **75.00%** | 12582.0 | 26665.4 |
