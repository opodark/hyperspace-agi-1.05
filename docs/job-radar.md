# HyperSpace Job Radar & Assisted Application

Il modulo **Job Radar** raccoglie offerte di lavoro da feed e API pubbliche ufficiali, le classifica sui due profili operativi dell'operatore (**SysAdmin / IT Support L2–L3 / IT Manager** e **Python / Automazione / AI**) e prepara una scheda di candidatura pronta per la revisione e l'invio **manuale**.

## Confini di sicurezza e conformità

- **Nessun invio automatico (`human_approval_required=True`, `auto_submitted=False`):** il sistema non compila né invia form di candidatura in autonomia.
- **Nessun bot su sessioni autenticate LinkedIn:** non vengono usate credenziali personali né automazioni browser su LinkedIn (per evitare blocchi account ai sensi della sez. 8.2 ToS).
- **Nessun aggiramento anti-bot:** davanti a login wall (`AUTHWALL_MANUAL_OPEN`) o challenge CAPTCHA / Cloudflare Turnstile (`BLOCKED_CHALLENGE`), l'ispezione URL si ferma immediatamente (exit code `3` da CLI).
- **Riservatezza tecnica nei testi:** le note di accompagnamento generate citano solo esperienze pubbliche (20+ anni di sistemistica, S&P Global Italy, Pernod Ricard Italia, Python/Docker/AI applicata), senza esporre dettagli interni di R&D.

## Componenti del repository

| Componente | Percorso | Ruolo |
|---|---|---|
| Core engine | `shared/job_radar.py` | Connettori pubblici, sanitizzazione HTML anti-injection, dual-track scoring, generatore dossier e archivio JSONL `SeenJobsStore` |
| Tool Open WebUI | `shared/webui_custom_tools/ufficio_job_radar.py` | Espone `cerca_offerte_lavoro` e `prepara_candidatura_assistita` nel catalogo OpenAPI di HyperSpace |
| CLI diagnostica | `scripts/diagnostics/job_radar.py` | Ricerca da terminale in **sola lettura** di default (`--save-dir` esplicito per salvare digest, dossier e `seen_jobs.jsonl`) |
| Skill Forge (draft inerte) | `integrations/job_radar/SKILL.md` | Importabile come draft con `POST /forge/import/job-radar` (`X-Hyperspace-Forge-Token`); inattiva finché non viene approvata |
| Suite test | `tests/test_job_radar.py` | Verifica anti-bot, SSRF, scoring, connettori mockati, Open WebUI tool e rotta Forge |

## Fonti supportate e variabili d'ambiente opzionali

Senza configurare alcuna chiave funzionano subito:
- **Arbeitnow** (`https://www.arbeitnow.com/api/job-board-api`)
- **Remotive** (`https://remotive.com/api/remote-jobs`)
- **Board ATS aziendali pubblici**: **Greenhouse**, **Lever**, **Ashby**

Per estendere la ricerca a Italia e Svizzera/Ticino, imposta opzionalmente nel `.env` locale (senza mai committare valori reali):
- `ADZUNA_APP_ID` e `ADZUNA_APP_KEY` — abilita la fonte `adzuna` su paesi `it` e `ch`.
- `JOOBLE_API_KEY` — abilita la fonte `jooble` su `it.jooble.org` e `ch.jooble.org`.
- `OLLAMA_URL` + `JOB_RADAR_MODEL` (o `FORGE_MODEL`) — abilita opzionalmente la stesura della nota tramite modello locale (con fallback deterministico se non raggiungibile).

## Uso rapido da terminale

```bash
# Ricerca combinata SysAdmin/IT + Python/AI (sola lettura)
.venv/bin/python scripts/diagnostics/job_radar.py --preset dual --min-score 20 --limit 10

# Ricerca su board ATS aziendali noti + salvataggio digest e dossier
.venv/bin/python scripts/diagnostics/job_radar.py --preset dual --greenhouse <token> --save-dir /tmp/job_radar_out

# Ispezione di un singolo annuncio pubblico
.venv/bin/python scripts/diagnostics/job_radar.py --inspect-url https://example.com/jobs/sysadmin
```

## Attivazione della Skill nel Forge

```bash
# Importa la skill come draft inerte (richiede FORGE_ADMIN_TOKEN)
curl -X POST http://127.0.0.1:8085/forge/import/job-radar \
  -H "X-Hyperspace-Forge-Token: $FORGE_ADMIN_TOKEN"
```

Una volta revisionata dal pannello **Forge** e portata nello stato `approved`, la skill può essere richiamata selettivamente in `/v1/chat/completions` tramite `hyperspace_skills: ["hyperspace-job-radar-..."]`.
