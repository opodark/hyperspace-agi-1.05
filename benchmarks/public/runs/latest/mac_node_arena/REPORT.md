# HyperSpace PMI & Multimodal Model Arena

- Endpoint: `http://127.0.0.1:11434/v1/chat/completions`

| Modello | Score | T1 Vision | T2 Tool | T3 Italiano | T4 GAIA L3 | Tempo tot (s) |
|---|---|---|---|---|---|---|
| `qwen3-vl:4b-instruct` | **2/4** | PASS (14.1s) | PASS (4.5s) | words=50,slop=[] (8.1s) | mismatch (11.2s) | 37.9 |
| `qwen3-8b-abliterated-g8k:latest` | **2/4** | no_vision (0.0s) | PASS (28.6s) | PASS (31.2s) | mismatch (184.0s) | 243.8 |
