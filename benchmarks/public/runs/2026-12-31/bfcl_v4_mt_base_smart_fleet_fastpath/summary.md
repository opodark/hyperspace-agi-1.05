# BFCL v4 — hyperspace-smart-fleet-fastpath

- Endpoint: `http://127.0.0.1:8085/v1/fleet/tool-call`
- Harness: `bfcl-eval 2026.3.23` (official `convert_to_tool` + `ast_checker`)
- Totale: **13/20 (65.00%)**
- Latenza globale: p50 `105426.7 ms`, p95 `263815.7 ms`

| Categoria | Passati | Totale | Accuracy | p50 (ms) | p95 (ms) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `multi_turn_base` | 13 | 20 | **65.00%** | 105426.7 | 263815.7 |
