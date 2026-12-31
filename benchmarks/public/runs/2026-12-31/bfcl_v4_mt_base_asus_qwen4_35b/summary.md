# BFCL v4 — qwen4-35b-a3b-ud-q4_k_xl

- Endpoint: `http://100.64.31.18:8889/v1/chat/completions`
- Harness: `bfcl-eval 2026.3.23` (official `convert_to_tool` + `ast_checker`)
- Totale: **9/20 (45.00%)**
- Latenza globale: p50 `177767.4 ms`, p95 `334511.1 ms`

| Categoria | Passati | Totale | Accuracy | p50 (ms) | p95 (ms) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `multi_turn_base` | 9 | 20 | **45.00%** | 177767.4 | 334511.1 |
