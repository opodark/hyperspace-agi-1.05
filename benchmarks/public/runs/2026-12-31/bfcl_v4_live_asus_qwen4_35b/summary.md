# BFCL v4 — qwen4-35b-a3b-ud-q4_k_xl

- Endpoint: `http://100.64.31.18:8889/v1/chat/completions`
- Harness: `bfcl-eval 2026.3.23` (official `convert_to_tool` + `ast_checker`)
- Totale: **87/112 (77.68%)**
- Latenza globale: p50 `22789.2 ms`, p95 `88015.0 ms`

| Categoria | Passati | Totale | Accuracy | p50 (ms) | p95 (ms) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `live_simple` | 19 | 20 | **95.00%** | 12916.6 | 19498.3 |
| `live_multiple` | 16 | 20 | **80.00%** | 20415.8 | 34808.2 |
| `live_parallel` | 12 | 16 | **75.00%** | 18236.2 | 66246.9 |
| `live_parallel_multiple` | 13 | 20 | **65.00%** | 28325.7 | 41893.4 |
| `live_irrelevance` | 14 | 20 | **70.00%** | 70674.5 | 142462.5 |
| `live_relevance` | 13 | 16 | **81.25%** | 31802.9 | 60450.6 |
