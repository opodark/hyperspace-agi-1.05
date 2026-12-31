# BFCL v4 — unsloth/gemma-4-26B-A4B-it-GGUF

- Endpoint: `http://100.104.238.125:8889/v1/chat/completions`
- Harness: `bfcl-eval 2026.3.23` (official `convert_to_tool` + `ast_checker`)
- Totale: **91/100 (91.00%)**
- Latenza globale: p50 `6713.6 ms`, p95 `23934.4 ms`

| Categoria | Passati | Totale | Accuracy | p50 (ms) | p95 (ms) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `simple_python` | 19 | 20 | **95.00%** | 4147.8 | 11392.1 |
| `multiple` | 19 | 20 | **95.00%** | 6152.2 | 9676.4 |
| `parallel` | 15 | 20 | **75.00%** | 8270.8 | 14136.6 |
| `parallel_multiple` | 18 | 20 | **90.00%** | 8007.5 | 15686.3 |
| `irrelevance` | 20 | 20 | **100.00%** | 19644.8 | 32726.3 |
