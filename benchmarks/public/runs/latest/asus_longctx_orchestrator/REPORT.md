# HyperSpace Long-Context Orchestrator Benchmark

- Endpoint: `http://100.64.31.18:11434/api/chat`
- Dossier chars: `19061` (`target=18000`, `max_tokens=6144`, `num_ctx=16384`)

| Modello | Score | Tempo (s) | Prompt tok | Gen tok | tok/s | Fattura | SLA | Riordino | SKU | Piano |
|---|---:|---:|---:|---:|---:|---|---|---|---|---|
| `flint-1.1:latest` | **4/5** | 134.11 | 6783 | 3185 | 23.7 | PASS | PASS | FAIL | PASS | PASS |
| `inkling-2-mini:latest` | **5/5** | 462.81 | 7284 | 498 | 1.1 | PASS | PASS | PASS | PASS | PASS |
