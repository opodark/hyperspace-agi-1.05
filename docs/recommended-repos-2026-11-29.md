# Integrazioni e Valutazioni del 2026-11-29 (`humanizer`, `openui`, `Scrapling`, `OpenMausBot`, `freellmapi`)

Riferimento tecnico sulle cinque repository valutate il 29 novembre 2026: i **tre componenti integrati** nel perimetro conforme di HyperSpace (`blader/humanizer`, `thesysdev/openui`, `d4vinci/Scrapling`) e i **due pattern architetturali annotati senza installazione** (`milind-soni/OpenMausBot`, `tashfeenahmed/freellmapi`).

---

## 1. `blader/humanizer` — Bonifica anti-AI-slop per i testi (`vendor/humanizer-skill`, MIT)

- **Origine e licenza**: [`blader/humanizer`](https://github.com/blader/humanizer), commit `a32f24407364c74c812b43c15926d638bee1e072`, licenza **MIT**.
- **Cosa fa**: Agent Skill (`SKILL.md` v4.0.0) fondata sulla guida editoriale di Wikipedia *Signs of AI writing*. Cataloga **26 pattern strutturali** tipici dei modelli (contrasti *"not X, it's Y"*, chiusure teatrali *"Let that sink in"*, triadi forzate, abuso di trattini lunghi, etichette in grassetto ripetitive, tono promozionale gonfiato) e guida la riscrittura mantenendo invariati fatti, numeri, date e citazioni.
- **Dove vive**: `vendor/humanizer-skill/` (`manifest.json` SHA-256 + `install.sh --all-agents`), collegata in `~/.claude/skills/humanizer`, `~/.gemini/antigravity/skills/humanizer`, `~/.agents/skills/humanizer`, `~/.codex/skills/humanizer` e `.agents/skills/humanizer`.
- **Casi d'uso in HyperSpace**:
  1. Revisione di post, didascalie e riflessioni di **Anna e Aurora** (`docs/growth-strategy.md`).
  2. Pulizia di lore, comunicati e bollettini radiofonici generati per ***Il Sindacato*** (*Neo Milano 2099*).
  3. Rifinitura della prosa nei `.docx` e `.pptx` prodotti da **Mission Control + `OfficeCLI`**.

---

## 2. `thesysdev/openui` — Generative UI in streaming a basso costo di token (`vendor/openui`, MIT)

- **Origine e licenza**: [`thesysdev/openui`](https://github.com/thesysdev/openui), commit `990a24fe3349a8785abbd533234656de67daa21e` (`@openuidev/lang-core@1.2.0` + `@openuidev/browser-bundle@0.2.4`), licenza **MIT**.
- **Perimetro selettivo**:
  - Vendorizzati **solo** il parser/generatore di prompt offline `vendor/openui/lang-core/` (esclusi `cloud.mjs`/`cjs` e `postinstall.cjs`) e il bundle browser zero-build `vendor/openui/dist/openui-bundle.min.js` + `openui-styles.css` (verificata l'assenza di endpoint telemetrici).
  - Escluso `@openuidev/observability-cloud` e il resto del monorepo.
- **Integrazione `web-node`**:
  - `web-node/serve.mjs` espone in sola lettura `/vendor/openui/*` (con guardia contro path traversal), rendendo immediato l'uso di OpenUI Lang nelle pagine HTML di `web-node` senza introdurre bundler o dipendenze server-side (in continuità con `docs/ag-ui.md`).
  - OpenUI Lang dimezza i token di output (-52% / -67% rispetto al JSON), riducendo la latenza di streaming sui modelli locali della mesh (OMEN / ASUS).

---

## 3. `d4vinci/Scrapling` — Parser HTML adattivo e Markdown sicuro (`scrapling-venv` + `vendor/scrapling`, BSD-3-Clause)

- **Origine e licenza**: [`d4vinci/Scrapling`](https://github.com/d4vinci/Scrapling) (`v0.5.1`, commit `253979906b454e963d85177a94f6423354da010f`), licenza **BSD-3-Clause**.
- **Confine rigoroso di sicurezza e conformità**:
  - Installato **esclusivamente il pacchetto core** (`scrapling==0.5.1` + `markdownify` + `httpx`) nell'ambiente isolato `~/.local/share/hyperspace-tools/scrapling-venv`.
  - **Esclusi deliberatamente** `scrapling[fetchers]`, `patchright`, `curl_cffi`, `browserforge` e tutti i moduli/documenti upstream dedicati all'aggiramento di Cloudflare Turnstile, CAPTCHA o protezioni anti-bot (`stealthy.md`, `proxy-blocking.md`, `SKILL.md` upstream).
- **Strumenti per gli agenti**:
  - Script diagnostico/estrattore **sola lettura**: `scripts/diagnostics/scrapling_extract.py` (linkato anche in `~/.npm-global/bin/scrapling-extract`). Sanifica i nodi nascosti/script contro prompt injection, estrae selettori CSS/XPath o Markdown pulito, e se incontra HTTP `403`/`429` o firme di challenge CAPTCHA/Turnstile **si ferma immediatamente** restituendo `BLOCKED_CHALLENGE` (exit code `3`).
  - Skill conforme `scrapling-parser` (`vendor/scrapling/local-skill/scrapling-parser/SKILL.md`), collegata a tutti gli agenti con `vendor/scrapling/install.sh --all-agents`, affiancata dalle sole guide upstream di parsing e RAG (`vendor/scrapling/references/`).

---

## 4. Note architetturali sui due repository non installati

### `milind-soni/OpenMausBot` — Non installato (carve-out proprietario `enterprise/`), annotato il formato Team `.md`
- `LICENSING.md` separa il core Apache-2.0 dalla cartella `enterprise/` sotto licenza proprietaria (*OpenMausBot Enterprise License*) e riserva marchi e mascotte. Inoltre il runtime (shell Electron sopra CLI esterni + servizi sponsor) duplica capacità già native in HyperSpace (`cp/canali.py`, `FastDecisionEngine`, Kokoro TTS, `anna.mavatar`).
- **Idea clean-room riutilizzabile (dalla specifica pubblica Apache-2.0 `openmausbot-teams/FORMAT.md`)**: impacchettare un reparto aziendale per i clienti (Chief of Staff + agenti specialisti + stanze + routine con `enabledAfterInstall: false` + checklist connettori privi di credenziali) in **un singolo file Markdown con frontmatter YAML**, leggibile sia da umani sia da un importatore di Mission Control / `claude-chief-of-staff`.

### `tashfeenahmed/freellmapi` — Non installato nel core (sovrapposto a `OmniRoute`)
- Utile solo eventualmente come container esterno personale (`:3001`) dietro `EXTERNAL_FALLBACK_API_URL` per sperimentazione gratuita multi-provider quando i nodi GPU locali sono saturi; non idoneo a produzione (catalogo gratuito arretrato di 30 giorni rispetto al feed a pagamento, assenza di SLA e limiti ToS dei provider).
- **Pattern MIT annotati per evoluzioni future di `cp/budget.py` / `cp/chat.py`**: lettura dinamica delle soglie residue dagli header `x-ratelimit-*` per chiave e generazione di una *compact handoff note* automatica quando una sessione cambia modello a metà conversazione.
