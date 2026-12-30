# Nota R&D — `BitterSecurity/Decepticon` (Red Team autonomo)

- **Data valutazione**: 2026-12-27
- **Repository**: <https://github.com/BitterSecurity/Decepticon>
- **Stato upstream**: 25.322 ⭐, 4.368 fork, 73 issue aperte, `Apache-2.0`, aggiornato il 2026-12-27
- **Decisione**: **Non installato** nello stack principale di HyperSpace (troppo pesante per Mac M5 16 GB; sovrapposizione parziale con `zword`, REA e `strix`).

## Stack & stato tecnico

- Release OSS `v2.2.2` su Docker Compose: **LiteLLM + PostgreSQL + Neo4j + Skillogy + LangGraph + sandbox** (+ on-demand: BloodHound CE, Sliver C2, REA/Ghidra).
- Migrazione in corso verso **Rust** (`decepticon-quantum-agent`, parity gate `v3.0.0` ancora aperto); desktop app Tauri non ancora rilasciata.
- Idea architetturale da osservare: **loop continuo Red vs Blue** (`Decepticon + AutoBot`).

## Vincoli operativi

- Solo per sistemi propri o esplicitamente autorizzati, rigorosamente in **VM/lab isolato** (eventualmente su `OMEN` WSL2/Docker, mai sul Mac M5 quotidiano).
- I veri colli di bottiglia per audit di sicurezza locali sono la **capacità di ragionamento / tool-calling** e l'uso di scanner deterministici (`semgrep`, `trivy`, `nuclei`, `zword`, `strix`), non la dimensione del filtro sui modelli.

## Follow-up quando `OMEN` e `ASUS` saranno accesi

- Verificare RAM/VRAM libere e modelli Ollama già installati su `OMEN` e `ASUS`.
- **`qwen4 35b` (MoE `A3B`, 4-bit)**: prima scelta per audit/pentest autorizzati (lettura codice, tool-calling, ragionamento multi-step con pochi parametri attivi per token).
- **`gemma4 26b`**: seconda scelta / complemento se servono input visivi (screenshot/UI) o report lunghi.
- Mantenere `gemma4:12b` + `qwen3.5:4b` sul Mac M5 (`16 GB`) per triage e sviluppo locale.
