# HyperSpace Long-Context Orchestrator Benchmark

- Endpoint: `http://100.64.31.18:11434/v1/chat/completions`
- Dossier chars: `19061` (`target=18000`, `max_tokens=6144`, `num_ctx=0`)

| Modello | Score | Tempo (s) | Prompt tok | Gen tok | tok/s | Fattura | SLA | Riordino | SKU | Piano |
|---|---:|---:|---:|---:|---:|---|---|---|---|---|
| `hf.co/synthetic0x/Qwen4-35B-A3B-Heretic-GGUF:Q4_K_M` | **5/5** | 44.09 | 6895 | 384 | 8.7 | PASS | PASS | PASS | PASS | PASS |
