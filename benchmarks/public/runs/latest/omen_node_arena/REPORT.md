# HyperSpace PMI & Multimodal Model Arena

- Endpoint: `http://100.104.238.125:8085/v1/chat/completions`

| Modello | Score | T1 Vision | T2 Tool | T3 Italiano | T4 GAIA L3 | Tempo tot (s) |
|---|---|---|---|---|---|---|
| `huihui_ai/qwen3.5-abliterated:9b` | **1/4** | mismatch (11.6s) | mismatch (154.7s) | PASS (12.2s) | mismatch (21.0s) | 199.6 |
| `hf.co/mradermacher/Qwen3.5-9B-Coder-GGUF:Q4_K_M` | **0/4** | mismatch (10.2s) | mismatch (31.3s) | words=726,slop=[] (40.6s) | mismatch (13.7s) | 95.8 |
