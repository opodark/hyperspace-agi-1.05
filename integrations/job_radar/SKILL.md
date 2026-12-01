---
name: job-radar
description: Ricerca offerte di lavoro su feed pubblici (Arbeitnow, Remotive, board Greenhouse/Lever/Ashby, Adzuna/Jooble), triage dual-track (SysAdmin/IT L2-L3 vs Python/AI Automation) e preparazione dossier assistito con approvazione umana obbligatoria.
---

# HyperSpace Job Radar & Assisted Application

Usa questa skill per cercare posizioni lavorative compatibili, valutarle e preparare schede di candidatura pronte per l'invio manuale da parte dell'utente.

## Regole Invalicabili (Safety & Anti-Ban)

1. **MAI inviare candidature in automatico.** Ogni scheda generata deve avere `human_approval_required=True` e `auto_submitted=False`: l'utente apre il link nel proprio browser e preme Invia.
2. **MAI automatizzare sessioni autenticate su LinkedIn.** Non usare browser headless o script autenticati per inviare "Candidatura semplice" (rischio ban immediato).
3. **MAI aggirare CAPTCHA, Cloudflare Turnstile o login wall.** Davanti a `BLOCKED_CHALLENGE` o `AUTHWALL_MANUAL_OPEN`, fermati subito e chiedi all'utente di aprire l'offerta nel browser o incollare il testo.
4. **Riservatezza R&D:** nei testi di accompagnamento cita solo competenze ed esperienze pubbliche (20+ anni Sistemista/IT Manager/Supporto L2-L3, Python, Docker, runtime AI locali), senza mai esporre nomi di nodi interni, pesi/quantizzazioni specifiche o metriche interne di laboratorio.
5. **Tono sobrio e umano:** scrivi note brevi (max 4 righe), concrete, senza frasi enfatiche o cliché da AI.

## Flusso Operativo

### 1. Raccolta e Triage (`cerca_offerte_lavoro` / `scripts/diagnostics/job_radar.py`)
- Raccogli offerte da feed pubblici (`arbeitnow`, `remotive`, board ATS pubblici o `adzuna`/`jooble` se configurate).
- Valuta ogni offerta su due profili:
  - **SysAdmin / IT Support L2–L3 / IT Manager** -> usa `CV_Alberto_Marinoni_IT.pdf` (se in italiano o sede Italia/Ticino) o `CV_Alberto_Marinoni_EN.pdf` (se internazionale/inglese).
  - **Python / Automation / AI Engineering** -> usa `CV_Alberto_Marinoni_EN.pdf` o `CV_Alberto_Marinoni_IT.pdf` in base alla lingua dell'annuncio.
- Scarta offerte chiaramente incompatibili (es. vincoli di residenza extra-UE come `US only`).

### 2. Preparazione Dossier (`prepara_candidatura_assistita`)
- Per le top offerte selezionate prepara la scheda con:
  - punteggio e parole chiave riconosciute;
  - file CV esatto da allegare (`CV_Alberto_Marinoni_IT.pdf` o `CV_Alberto_Marinoni_EN.pdf`);
  - 4 righe di accompagnamento sobrie e mirate;
  - checklist finale per l'invio manuale da parte dell'utente.

### 3. Gestione Blocchi o Errori
- Se un URL pubblico risponde con `AUTHWALL_MANUAL_OPEN` o `BLOCKED_CHALLENGE`, mostra il messaggio all'utente e chiedi di copiare il testo dell'annuncio nella chat per preparare comunque la scheda.
- Se una sorgente opzionale (`adzuna`, `jooble`) risulta `skipped_unconfigured`, segnalalo in chiaro e prosegui con le fonti disponibili.
