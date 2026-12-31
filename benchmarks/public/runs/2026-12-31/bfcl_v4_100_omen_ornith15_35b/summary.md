# BFCL v4 — ornith-ai/Ornith-1.5-35B-A3B-GGUF

- Endpoint: `http://100.104.238.125:8889/v1/chat/completions`
- Harness: `bfcl-eval 2026.3.23` (official `convert_to_tool` + `ast_checker`)
- Totale: **93/100 (93.00%)**
- Latenza globale: p50 `9034.8 ms`, p95 `23318.0 ms`

| Categoria | Passati | Totale | Accuracy | p50 (ms) | p95 (ms) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `simple_python` | 19 | 20 | **95.00%** | 4871.4 | 7433.9 |
| `multiple` | 18 | 20 | **90.00%** | 8758.0 | 12814.0 |
| `parallel` | 17 | 20 | **85.00%** | 10120.6 | 11259.8 |
| `parallel_multiple` | 19 | 20 | **95.00%** | 11307.2 | 15727.0 |
| `irrelevance` | 20 | 20 | **100.00%** | 12480.6 | 29000.0 |
