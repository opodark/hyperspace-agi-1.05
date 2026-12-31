# BFCL v4 — hf.co/ornith-ai/Ornith-1.5-9B-GGUF:Q4_K_M

- Endpoint: `http://127.0.0.1:11434/v1/chat/completions`
- Harness: `bfcl-eval 2026.3.23` (official `convert_to_tool` + `ast_checker`)
- Totale: **94/100 (94.00%)**
- Latenza globale: p50 `12941.3 ms`, p95 `44706.8 ms`

| Categoria | Passati | Totale | Accuracy | p50 (ms) | p95 (ms) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `simple_python` | 19 | 20 | **95.00%** | 4674.9 | 8435.9 |
| `multiple` | 19 | 20 | **95.00%** | 11149.1 | 16562.6 |
| `parallel` | 18 | 20 | **90.00%** | 15859.2 | 21122.9 |
| `parallel_multiple` | 20 | 20 | **100.00%** | 16910.8 | 22985.8 |
| `irrelevance` | 18 | 20 | **90.00%** | 27288.6 | 55449.8 |
