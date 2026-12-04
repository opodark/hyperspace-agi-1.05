# HyperSpace PMI & Multimodal Model Arena

- Endpoint: `http://100.64.31.18:11434/v1/chat/completions`

| Modello | Score | T1 Vision | T2 Tool | T3 Italiano | T4 GAIA L3 | Tempo tot (s) |
|---|---|---|---|---|---|---|
| `flint-1.1:latest` | **3/4** | no_vision (0.0s) | PASS (5.1s) | PASS (28.4s) | PASS (31.0s) | 64.6 |
| `gemma4-abliterated:12b` | **2/4** | PASS (110.5s) | PASS (12.6s) | words=78,slop=[] (102.8s) | mismatch (69.1s) | 294.9 |
