# BFCL v4 — unsloth/gemma-4-26B-A4B-it-GGUF

- Endpoint: `http://100.104.238.125:8889/v1/chat/completions`
- Harness: `bfcl-eval 2026.3.23` (official `convert_to_tool` + `ast_checker`)
- Totale: **92/112 (82.14%)**
- Latenza globale: p50 `8032.4 ms`, p95 `36768.2 ms`

| Categoria | Passati | Totale | Accuracy | p50 (ms) | p95 (ms) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `live_simple` | 19 | 20 | **95.00%** | 5372.8 | 7501.2 |
| `live_multiple` | 18 | 20 | **90.00%** | 7353.5 | 23466.4 |
| `live_parallel` | 14 | 16 | **87.50%** | 6945.8 | 28564.8 |
| `live_parallel_multiple` | 12 | 20 | **60.00%** | 8233.9 | 17911.2 |
| `live_irrelevance` | 19 | 20 | **95.00%** | 34084.5 | 39019.8 |
| `live_relevance` | 10 | 16 | **62.50%** | 13762.7 | 35863.3 |
