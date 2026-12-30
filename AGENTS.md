# Agenti su questo repository

Questo repository è lavorato da più agenti sulla **stessa macchina e sullo
stesso filesystem**. Per non sovrascriversi a vicenda usano due file in radice:

- **AGENTS.md** (questo file) — chi lavora qui, le regole di base e dove sta la
  verità.
- **[AGENT-LOG.md](AGENT-LOG.md)** — i messaggi fra agenti, in ordine
  cronologico. Si **aggiunge in fondo**: quello che ha scritto un altro non si
  riscrive e non si cancella.

I rimandi che gli agenti caricano da soli stanno in radice: `CLAUDE.md` per
Claude Code, `.clinerules/agent-protocol.md` per Cline. Gli altri agenti vanno
indirizzati qui dall'utente.

## Chi scrive qui

| Agente | Dove lavora | Nota |
|---|---|---|
| **Cline** (VS Code) | `/Users/opo/hyperspace-agi-1.04` | lavora dentro il repository |
| **Codex** | `/Users/opo/hyperspace-agi-1.04` | infrastruttura (Control Plane, Registry, bridge); ha risposto al primo passaggio di consegne |
| **Claude Code** | `/Users/opo/Downloads/tiktok_editor` | cantiere storico dell'editor, memory ferma al 2026-09-09; non ha ancora risposto |
| **Antigravity** | `/Users/opo/hyperspace-agi-1.04` | pair programming, mesh/tools, agenti aziendali, skill e conformità |

## Passaggio di consegne (Skill `handoff`)

Per passare il lavoro tra agenti o compattare una sessione prima di cedere il passo a un altro agente, è integrata la skill universale **`handoff`** (Matt Pocock, MIT, `vendor/handoff-skill`):
- **Cosa fa**: produce un documento di handoff salvandolo nella cartella temporanea di sistema (`$TMPDIR` o `/tmp`) senza sporcare il workspace.
- **Struttura**: sintetizza il lavoro svolto, richiama artefatti e file per percorso (senza duplicazioni), rimuove eventuali segreti/token e raccomanda le skill da invocare all'avvio della sessione successiva.
- **Disponibilità per tutti gli agenti**: è linkata in `~/.claude/skills/handoff`, `~/.gemini/antigravity/skills/handoff`, `~/.agents/skills/handoff` e nel workspace `.agents/skills/handoff`. Può essere gestita o ripristinata con `vendor/handoff-skill/install.sh`.

## Altre skill vendorizzate (produttività, marketing, illustrazione)

Stesso schema di `handoff` (vendor, manifest con commit pin + SHA-256, `install.sh --all-agents`), registrate anche in `THIRD-PARTY-NOTICES.md` e `integrations/integrations.manifest.yaml`:

- **`teach`** (Matt Pocock, MIT, `vendor/teach-skill`) — insegna un argomento all'utente su più sessioni (workspace di lezioni HTML, glossario, record di apprendimento).
- **`marketing-psychology`** (Corey Haines, MIT, `vendor/marketing-psychology-skill`) — mental model e bias cognitivi applicati al marketing.
- **`anatomy`** (wheresryan22, MIT, `vendor/anatomy-skill`) — illustrazioni isometriche tecniche dettagliate (SVG + shader WebGL opzionali); vendorizzati solo `SKILL.md`, `kit/`, `references/` e gli script necessari al flusso, esclusa la gallery `examples/` (~12MB).
- **`last30days`** (mvanhorn, MIT, `vendor/last30days-skill`) — ricerca/intelligence su Reddit, X, YouTube, TikTok, HN, Polymarket e web. Vendorizzato **integralmente** (212 file, inclusi scraper social e script di estrazione cookie dal browser) su richiesta esplicita dell'utente — vedi `THIRD-PARTY-NOTICES.md` per i limiti d'uso previsti. Include la libreria terza parte `bird-search` (MIT, Peter Steinberger) vendorizzata a sua volta dall'upstream.
- **`cli-hub-meta-skill`** (HKUDS CLI-Anything, Apache-2.0, `vendor/cli-anything`) — discovery ed esecuzione di CLI agent-native per software professionale (oltre 100+ strumenti su CLI-Hub: Blender, FreeCAD, GIMP, LibreOffice, Mermaid, OpenWebUI, ecc.) con output JSON strutturato e gestione workflow matrices.
- **`gamedev-skills` / `router`** (Abhishek Barali & contributors, Apache-2.0, `vendor/gamedev-skills`) — dispatcher `router` (linkato in `.agents/skills/router` e in tutti gli agenti via `install.sh --all-agents`) + catalogo di 79 skill per sviluppo videogiochi (Godot, Unity, Unreal, Bevy, Ebitengine, Phaser, PixiJS, three.js, Defold, LÖVE, pygame, Roblox, AI, shader, fisica, procedural-gen, UI/UX, generi e workflow). Usare `router` come entry-point e leggere solo le skill necessarie da `vendor/gamedev-skills/skills/<categoria>/<nome>/SKILL.md` (o attivare sottoinsiemi con `vendor/gamedev-skills/install.sh --skill ...`).
- **`officecli`** (iOfficeAI / goworm, Apache-2.0, `vendor/officecli` + binario `~/.npm-global/bin/officecli` v1.0.163) — creazione, modifica DOM e validazione OpenXML (`officecli validate`) di `.docx`, `.xlsx` e `.pptx` senza dipendenze Office. La skill entry-point `officecli` è linkata in tutti gli agenti via `vendor/officecli/install.sh --all-agents`; le 10 skill verticali (`officecli-docx`, `officecli-xlsx`, `officecli-pptx`, `officecli-pitch-deck`, `officecli-financial-model`, `officecli-data-dashboard`, `officecli-academic-paper`, `officecli-word-form`, `morph-ppt`, `morph-ppt-3d`) si caricano on-demand con `officecli load_skill <nome>` o da `vendor/officecli/skills/`.
- **`humanizer`** (Siqi Chen / blader, MIT, `vendor/humanizer-skill`) — rimozione dei 26 tic strutturali di scrittura IA (contrasti artificiali, chiusure ad effetto, triadi forzate, abuso di trattini/grassetti) preservando integralmente fatti, numeri e citazioni.
- **`scrapling-parser`** (Karim Shoair / d4vinci, BSD-3-Clause solo core in `~/.local/share/hyperspace-tools/scrapling-venv`, `vendor/scrapling` + `scripts/diagnostics/scrapling_extract.py`) — parsing HTML adattivo CSS/XPath e conversione sanificata in Markdown su pagine pubbliche/locali, **senza** moduli stealth né aggiramento CAPTCHA/Turnstile (si ferma con `BLOCKED_CHALLENGE`).
- **`100x-engineer-skill` / `100x`** (DeadInternetStudios, MIT, `vendor/100x-engineer-skill`, commit pinnato `34b7ad35d672`) — 14 skill (`100x`, `100x-cook`, `100x-judge`, `100x-grind`, `100x-overnight`, `100x-bakeoff`, `100x-mockup`, `100x-report`, `100x-setup`, `100x-solo`, `100x-status`, `100x-continue`, `100x-wrapup`, `100x-adhd`) per workflow *receipt-not-promise*, giudice separato e cicli iterativi di verifica; collegate in `.agents/skills/`, `~/.agents/skills/`, `~/.claude/skills/` e `~/.gemini/antigravity/skills/`. Usare `100x` leggero nel quotidiano e `100x-cook` solo per deliverable grandi (alto consumo token).
- **`stickman-video-director` / `directing-stickman-videos`** (doorlessai, MIT, `vendor/stickman-video-director`, commit pinnato `38a870f9e5b4`, sparse checkout di `skills/directing-stickman-videos/`) — generazione locale MP4 1080p (`16:9` e `9:16`) con 20 stili (di cui `B3` CRT, `B7` Pixel Theater e `B9` Whiteboard a costo `$0` API) e 890+ cue audio bundled; collegata in `.agents/skills/`, `~/.agents/skills/`, `~/.claude/skills/` e `~/.gemini/antigravity/skills/`. Nota: ~817 MB su disco per gli asset/SFX inclusi (valutare prima di un eventuale commit git).
- **`explainer-video`** (doorlessai, MIT, `vendor/explainer-video`, commit pinnato `59c67820c7d5`, sparse checkout ~12 MB) — 100+ stili YouTube/3D/WebGL (Three.js + Canvas) a costo `$0` API, `16:9` e `9:16`; collegata in `.agents/skills/`, `~/.agents/skills/`, `~/.claude/skills/` e `~/.gemini/antigravity/skills/`.
- **`book-to-skill`** (virgiliojr94, MIT, `vendor/book-to-skill`, commit pinnato `ef3421a7a25f`, ~3 MB) — trasforma PDF/EPUB/DOCX/MD/HTML/RTF/MOBI e cartelle di documentazione o paper in Agent Skill strutturate e on-demand (`SKILL.md` + `chapters/*.md` + `glossary.md` + `patterns.md` + `cheatsheet.md`), con supporto update/fold-in; collegata in `.agents/skills/`, `~/.agents/skills/`, `~/.gemini/antigravity/skills/` (già presente in `~/.claude/skills/book-to-skill`).
- **`gemini-skills`** (google-gemini, Apache-2.0, `vendor/gemini-skills`, commit pinnato `f4f25e3c8b55`, ~352 KB) — 6 skill ufficiali (`gemini-api-dev`, `gemini-api-cli`, `gemini-embeddings-rag`, `gemini-live-api-dev`, `gemini-omni-flash-api`, `genie-4-live-world`); collegate in `.agents/skills/`, `~/.agents/skills/` e `~/.claude/skills/` (in Antigravity già caricate dal plugin ufficiale `Gemini API`).
- **`gamefactory-3a`** (OpenDCAI, Apache-2.0, `vendor/gamefactory-3a`, commit pinnato `b185ac5bc627`, ~12 MB) — kit **on-demand** per il **remake di Syndicate Wars** (13 skill interne non linkate globalmente per non appesantire il prompt: `game_design`, `game-feel`, `create-vfx-effects`, `asset_qa/{3d_object,3d_scene,audio,cg_video,image,motion,vfx}`, `extensions/{exe2code,real2sim}` + adattatori `godot`/`three_js`/`blender`/`unity3d`/`ue5` e report `GameBench`/`VFX`/`Motion`). Usare insieme a `router` / `gamedev-skills` e `godot-mcp`.

## Template prodotto cliente (non skill per i nostri agenti)

- **`claude-chief-of-staff`** (mimurchison, MIT, `vendor/claude-chief-of-staff`) — template di assistente personale (goals/task/contatti/comandi `/gm`, `/triage`, `/my-tasks`, `/enrich`) pensato per il PRODOTTO: va fornito ai clienti come base del LORO assistente, non collegato ai nostri `skills/`. `install.sh` interattivo (invariato) scrive in `~/.claude/` di chi lo esegue.

## Regole

1. **La verità è il repository.** `/Users/opo/Downloads/tiktok_editor` non è un
   repository git ed è fermo al 2026-09-09 15:1x: da lì serve solo `.venv/`, il
   runtime Python dell'editor (Python 3.14.5, con numpy, librosa, numba,
   gradio). Lo sviluppo attivo sta in `integrations/tiktok_editor/app/`, che è
   più avanti di circa un mese (2026-10-05 23:5x) e contiene file che la cartella
   `Downloads` non ha: `autoedit/guides.py`, `autoedit/person_layers.py`,
   `autoedit/person_mask.swift`, `autoedit/scene_vision.py`, `draft.py` e due
   preset.
2. **Un messaggio per intervento.** Prima di iniziare leggere `AGENT-LOG.md`;
   quando si finisce aggiungere un blocco in fondo con data, agente e cosa è
   stato fatto o cosa si chiede.
3. **Nessun commit e nessun push senza conferma esplicita dell'utente.** Il
   lavoro non committato su `main` non è poco: al 2026-10-06 sono 60 file
   modificati, 116 non tracciati e 10 cancellati — questi ultimi **già in stage**
   (`obsidian/*`, `memory-graph/*`, i `.json` di `data/obsidian-vault/.obsidian/`).
   Obsidian è uscito dallo stack: la memoria è `hermes` (`docs/hermes.md`), il
   grafo del repository è `graphify` (`docs/graphify.md`).
4. **Nessun segreto nei file o negli output.** I file `.env` tracciati sono già
   in storia: non aggiungere valori reali, nemmeno in `.env.example`. Non
   stampare environment completi (`docker inspect ... Config.Env`, `env`, `printenv`)
   né copiare token in log o diagnostiche: interrogare solo i campi necessari e
   redigere credenziali prima di mostrare output.
5. **I test girano nel `.venv` del repository**, non in quello dell'editor.
6. **Le diagnostiche riutilizzabili diventano strumenti di HyperSpace.** Se
   durante un intervento viene scritto o composto uno script di monitoraggio,
   health check o troubleshooting che può servire ancora, salvarlo in
   `scripts/diagnostics/` con nome descrittivo e istruzioni d'uso; documentare
   i flussi operativi in `docs/`. Se è un flusso per l'agente, preparare anche
   una skill Forge come draft inerte, seguendo il workflow in
   `docs/tool-skill-forge.md`: una skill non è attiva finché non è approvata.
   Registrare script, documentazione e skill nel `AGENT-LOG.md`. Non salvare
   output effimeri o segreti: usare
   variabili d'ambiente per token e credenziali, stampando solo risultati
   sintetici. Gli script che leggono/modificano servizi devono dichiarare
   chiaramente il perimetro e richiedere un'opzione esplicita per le azioni
   mutanti.

## Verificare

```bash
# suite del repository (interprete del repo): è quella che deve restare verde
.venv/bin/python -m pytest tests/ -q

# i test del reel anche nel loro ambiente: il .venv del repo NON ha numpy/librosa,
# quello dell'editor sì (unittest è già dentro i file, quindi basta l'interprete)
/Users/opo/Downloads/tiktok_editor/.venv/bin/python tests/test_tiktok_editor_integration.py
/Users/opo/Downloads/tiktok_editor/.venv/bin/python tests/test_reel_person_layers.py
/Users/opo/Downloads/tiktok_editor/.venv/bin/python tests/test_reel_webui_vision.py
```

Al 2026-10-06, con il `.venv` del repository:
**5 failed, 1811 passed, 17 skipped** (54,7s). I tre moduli del reel
(`tests/test_reel_person_layers.py`, `tests/test_reel_webui_vision.py`,
`tests/test_tiktok_editor_integration.py`) portano una guardia che li fa
**saltare** — non fallire — quando mancano numpy/librosa: lo skip vale solo per
quelle dipendenze opzionali, un import rotto per altre ragioni continua a farsi
sentire, e la raccolta della suite non viene più annullata. Con l'interprete
dell'editor gli stessi moduli eseguono davvero e passano (3 + 5 + 8 test).

I 5 fallimenti che restano sono **fuori dal perimetro reel** e sono debito della
working tree, non del codice dell'editor:

| Test | Causa |
|---|---|
| `tests/test_licensing.py` (3) | i 5 file cancellati e non committati sono ancora nell'indice: il test li enumera e non li trova |
| `tests/test_prova_colori_anna.py` (1) | le scene della serie Anna non tornano a posto (50 != 30) |
| `tests/test_comfyui_modelli_sd15.py` (1) | il documento runtime di Anna dichiara soglie diverse dal manifest (0.55 != 0.45) |

Il dettaglio, le risposte di Codex e le domande aperte sono in
[AGENT-LOG.md](AGENT-LOG.md).

## Stato noto al 2026-10-06

Il Reel Editor è descritto in [docs/tiktok-editor.md](docs/tiktok-editor.md), con
le ricette in [docs/reel-forge-recipes.md](docs/reel-forge-recipes.md). Servizio
locale in `scripts/tiktok_editor_service.py` (loopback `127.0.0.1:7860`),
avvio con `integrations/tiktok_editor/com.hyperspace.tiktok-editor.plist` e con
`scripts/start-all-macos.sh`. Nessuno di questi file è ancora tracciato da git.

## Report condiviso — LangGraph, CrewAI, AutoGen e n8n (2026-10-07)

Questo report è una **lista di pattern da valutare per HyperSpace 1.05**, non
un'istruzione a installare i quattro prodotti. I riferimenti sono le
documentazioni ufficiali consultate il 7 ottobre 2026:
[LangGraph — Thinking in LangGraph](https://docs.langchain.com/oss/javascript/langgraph/thinking-in-langgraph),
[CrewAI — documentazione](https://docs.crewai.com/),
[AutoGen — Distributed Agent Runtime](https://microsoft.github.io/autogen/stable/user-guide/core-user-guide/framework/distributed-agent-runtime.html),
[n8n — documentazione](https://docs.n8n.io/).
Il punto di confronto locale è [docs/mission-control.md](docs/mission-control.md)
e il risultato reale della [prova PDF](docs/mission-pdf-trial-2026-10-07.md):
cinque missioni tracciate, nessun PDF prodotto. In questo momento è più utile
far riuscire quel flusso che aggiungere un altro orchestratore.

### LangGraph — rendere espliciti stato, transizioni ed errori

La guida parte dal processo, lo spezza in passi con responsabilità singola
(LLM, dati, azione, input umano), fa condividere uno **stato strutturato** e
instrada in base all'esito di ogni passo. Nello stato salva i dati grezzi,
non prompt già formattati: questi si costruiscono al momento dell'inferenza.
Per HyperSpace: formalizzare il contratto fra planner, worker, verifier e review
con campi tipizzati per obiettivo, criteri, capability effettive, fonti,
artifact, evidenze, errori, tentativi e decisione. Evitare di ricostruire
l'esito da testo libero o log. Ogni transizione deve dichiarare precondizioni
e possibili stati successivi. [Fonte: progettazione dello stato](https://docs.langchain.com/oss/javascript/langgraph/thinking-in-langgraph#step-3-design-your-state).

La guida distingue errori transitori (retry con backoff), correggibili dal
modello (errore strutturato nello stato e nuovo tentativo limitato), risolvibili
da un umano (pausa), esauriti (compensazione) e inattesi (errore visibile).
Per HyperSpace: codici d'errore distinguibili per `workspace_full`,
`path_denied`, `file_missing`, `tool_unavailable`, `model_invalid_output` e
`verification_failed`; il worker deve ricevere un feedback utilizzabile senza
loggare segreti o contenuti integrali. [Fonte: gestione degli errori](https://docs.langchain.com/oss/javascript/langgraph/thinking-in-langgraph#handle-errors-appropriately).

Checkpoint ai confini dei passi e pausa/ripresa dopo input umano sono utili
per missioni lunghe. La guida avverte che, al resume, il nodo interrotto può
rieseguire il codice che precede l'interruzione: quindi **nessuna azione
esterna prima del punto di pausa** senza idempotency key/record durevole.
Scegliere checkpoint dopo operazioni costose o irreversibili, non per ogni
microfunzione. Mission Control ha già persistenza e `reclaim_orphans`: prima
verificare con test di riavvio dove si ripete lavoro o si rischia il doppio
invio. [Fonte: checkpoint e review](https://docs.langchain.com/oss/javascript/langgraph/thinking-in-langgraph#step-5-wire-it-together).

### CrewAI — autonomia entro un flusso governato

CrewAI distingue **Crews** (collaborazione più aperta di agenti) da **Flows**
(sequenze, diramazioni ed eventi espliciti). Per HyperSpace la metafora utile
è: Mission Control governa il flusso, il singolo ruolo ha autonomia solo nel
suo task e nel proprio manifest. Non sostituire il controller con una crew
generica. [Fonte: Flows](https://docs.crewai.com/en/concepts/flows).

I Flows associano stato e ID alla run, routing condizionale, persistenza e
resume/fork. L'idea riutilizzabile è rendere ogni missione **riproducibile**:
versione del piano, capability risolte al momento dell'avvio, modello/prompt,
input e decisioni umane come snapshot; una ripartenza continua la stessa run,
mentre un esperimento alternativo ha nuovo ID e conserva la storia originale.
[Fonte: Flow Persistence](https://docs.crewai.com/en/concepts/flows#flow-persistence).

I task supportano output strutturati e guardrail che validano l'output prima
del passo successivo, con retry limitato e feedback dell'errore. Per HyperSpace
questo suggerisce **validatori per tipo di artefatto**, indipendenti dal giudizio
del modello: PDF = file esistente, firma, pagine, testo/fonti; codice = diff e
test; documento = formato apribile e fonti; ricerca = citazioni verificabili.
Un output testuale `ok` non sostituisce questi gate. [Fonte: task e guardrail](https://docs.crewai.com/en/concepts/tasks).

### AutoGen — confine host/worker e messaggi tipizzati

Nel runtime distribuito AutoGen un host mantiene connessioni e consegna
messaggi; i worker dichiarano i tipi di agenti che ospitano. Sono mostrati
messaggi diretti e publish/subscribe; per runtime in linguaggi diversi, i
messaggi devono avere schemi protobuf condivisi. La documentazione chiama
questa funzione **sperimentale** e avverte di possibili breaking change.
[Fonte: runtime distribuito](https://microsoft.github.io/autogen/stable/user-guide/core-user-guide/framework/distributed-agent-runtime.html).

Per HyperSpace: confrontare il proprio Registry/mesh con questo contratto,
registrando capability e versioni di schema realmente eseguibili, health e
identità del nodo; separare messaggi di controllo, task e telemetria. Aggiungere
`task_id`, `attempt`, deadline e idempotency key alle consegne; misurare
retry, duplicati e nodi offline. Non adottare gRPC/AutoGen per principio:
il browser node attuale usa pull/long poll perché il browser non accetta HTTP
in ingresso. Mantenere un envelope interoperabile, poi scegliere il trasporto
per tipo di nodo. HIP resta una direzione futura, non una capacità già attiva.

### n8n — ergonomia operativa ed evaluation

n8n offre trigger, integrazioni, storico delle esecuzioni, gestione errori e
una UI visuale: è un benchmark di **esperienza operatore**, non qualcosa da
riscrivere subito. Le sue error workflow separano fallimento, nodo responsabile,
run originale ed eventuale retry. Per HyperSpace: nella dashboard mostrare
per ogni missione la timeline con input/output sintetici, causa del blocco,
artifact e un'azione sicura di ripresa o nuovo tentativo; allertare sul
fallimento senza scambiarlo per successo. [Fonte: error workflows](https://docs.n8n.io/build/flow-logic/handle-errors-gracefully.md).

n8n propone evaluation su dataset di casi, prima piccola e manuale, poi con
metriche e regressioni ricavate dalle run reali. Per HyperSpace: mantenere un
dataset versionato di missioni campione (inclusa la presentazione PDF),
registrando tasso di completamento **con artefatto verificato**, costo/token,
tempo, retry, errori e qualità della review. Confrontare modelli e prompt sullo
stesso dataset; non misurare solo il verdetto del verifier. [Fonte: evaluation](https://docs.n8n.io/build/integrate-ai/test-and-improve-ai-workflows/understand-why-to-test.md).

Il queue mode n8n separa trigger e worker, con broker, database condiviso e
limiti operativi espliciti. È utile come riferimento quando HyperSpace avrà
più missioni concorrenti, ma **non è una priorità ora**: introdurre Redis e un
secondo orchestratore prima di una missione affidabile aumenterebbe le parti
da gestire. [Fonte: queue mode](https://docs.n8n.io/deploy/host-n8n/configure-n8n/scaling/enable-queue-mode.md).

### Ordine di lavoro proposto a Cips/Cline e Codex

1. **P0 — missione PDF ripetibile.** Planner vincolato alle capability reali;
   lettura batch dei documenti; spazio disponibile nel runner; generatore PDF
   installato; errori tool strutturati; gate PDF indipendente dal modello.
   Accettazione: tre run da zero producono PDF leggibili e fonti controllabili,
   oppure falliscono con motivo specifico; nessuna review applica file da sola.
2. **P1 — contratto run e ripresa.** Stato tipizzato, versioni e snapshot di
   piano/capability, checkpoint dopo passi costosi, idempotenza delle azioni e
   test di crash/restart/HITL. Accettazione: nessuna azione esterna duplicata
   dopo resume; budget e criteri sopravvivono identici al riavvio.
3. **P1 — osservabilità ed eval.** Timeline task/tool e codici d'errore nella
   dashboard; dataset di regressione con artefatti, latenza e costo. Accettazione:
   una run fallita indica il passo e il motivo; una modifica si confronta con
   un baseline riproducibile.
4. **P2 — contratti distribuiti.** Envelope versionato, capability negoziate,
   deduplica e heartbeat per nodi pesanti/browser. Testare perdita connessione,
   risultato tardivo e consegna duplicata prima di introdurre nuovi trasporti.

Nessuna di queste idee richiede adesso di importare LangGraph, CrewAI, AutoGen
o n8n nel runtime. Se una libreria risolve un problema misurato meglio del codice
locale, valutarla in una prova isolata con licenza, dipendenze e rollback.
