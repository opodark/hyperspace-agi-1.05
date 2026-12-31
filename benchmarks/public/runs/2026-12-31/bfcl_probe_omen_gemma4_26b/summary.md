# BFCL v4 — unsloth/gemma-4-26B-A4B-it-GGUF

- Endpoint: `http://100.104.238.125:8889/v1/chat/completions`
- Harness: `bfcl-eval 2026.3.23` (official `convert_to_tool` + `ast_checker`)
- Totale: **4/4 (100.00%)**
- Latenza globale: p50 `4661.7 ms`, p95 `20632.5 ms`

| Categoria | Passati | Totale | Accuracy | p50 (ms) | p95 (ms) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `simple_python` | 2 | 2 | **100.00%** | 3590.6 | 4574.0 |
| `irrelevance` | 2 | 2 | **100.00%** | 4661.7 | 20632.5 |
