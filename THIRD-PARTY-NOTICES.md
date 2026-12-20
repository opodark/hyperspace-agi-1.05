# Componenti di terze parti

Librerie di terze parti distribuite con HyperSpace-AGI nei propri container, con
la licenza dichiarata. I testi integrali accompagnano ciascun pacchetto
installato (`*.dist-info/LICENSE*`) e non sono duplicati qui: questo file dice
*cosa* c'e' e *con quale licenza*, non ricopia le licenze.

La colonna **fonte** dice da dove viene il dato, e la differenza conta:

- `meta` — letto dal metadata del pacchetto **installato** (`.venv`): e' il dato
  piu' affidabile, ed e' quello da preferire se si rifa' la verifica;
- `pypi` — dichiarato dal progetto sulla propria pagina PyPI, non verificato
  localmente.

Verifica del 19/09/2026. **Nessuna dipendenza e' copyleft**: tutte MIT, BSD o
Apache-2.0, quindi non impongono nulla sulle scelte di licenza del progetto.

## control-plane — `control-plane/requirements.txt`

| Pacchetto | Licenza | Fonte |
|---|---|---|
| Flask | BSD-3-Clause | meta |
| flask-cors | MIT | meta |
| requests | Apache-2.0 | meta |
| O365 | **non dichiarata** | pypi |
| google-api-python-client | Apache-2.0 | pypi |
| google-auth-httplib2 | Apache-2.0 | pypi |
| google-auth-oauthlib | Apache-2.0 | pypi |
| firecrawl-anydoc | MIT | pypi |
| pdf-inspector | MIT | pypi |
| pypdfium2 | Apache-2.0 | pypi |
| Pillow | HPND | pypi |
| reportlab | BSD-3-Clause | pypi |

> **Aperto:** `O365` non dichiara la licenza nel metadata PyPI. E' l'unica
> dipendenza di questo progetto di cui non si conosce la licenza, e va verificata
> nel repository upstream **prima** di una distribuzione pubblica. Nota che e'
> proprio uno dei connettori con credenziali protetti dall'allowlist MCP.

## node — `node/requirements.txt`

| Pacchetto | Licenza | Fonte |
|---|---|---|
| fastapi | MIT | pypi |
| uvicorn[standard] | BSD-3-Clause | pypi |
| httpx | BSD-3-Clause | meta |
| requests | Apache-2.0 | meta |
| cryptography | Apache-2.0 OR BSD-3-Clause | meta |

## sandbox — `sandbox/requirements.txt`

cryptography, fastapi, flask, flask-cors, httpx, requests, uvicorn (le stesse
licenze qui sopra); `pytest` (MIT) e' presente solo per i test del runner.

Il preset di analisi Python include `bandit==1.8.6` (Apache-2.0), con
`stevedore` (Apache-2.0), `PyYAML` (MIT), `rich` (MIT) e `pygments`
(BSD-2-Clause): licenze verificate nel metadata locale il 20/09/2026.
`markdown-it-py` e `mdurl` sono MIT, verificati nei file LICENSE installati.
Il preset di lint include `ruff==0.14.10` (MIT), verificato nel metadata locale
e nella licenza del progetto Astral.

## web-node

Nessuna dipendenza: solo codice del progetto (`package.json` non ha
`dependencies`). I test girano con il runtime Node.

## Immagini dei servizi di terze parti

Open WebUI, SearXNG, Caddy, Ollama e OmniRoute sono
**scaricate** dalle rispettive registry a runtime e **non ridistribuite** da
questo repository: ciascuna immagine porta con se' la propria licenza, e la
responsabilita' di rispettarla e' di chi la esegue.

## ECC — skill testuali selezionate

`vendor/ecc` contiene `security-review` e `verification-loop` dal repository
ufficiale [affaan-m/ECC](https://github.com/affaan-m/ECC), commit
`9ac593b55cba44c8b20152a5c7f28d300a67ec7e`, sotto licenza MIT.
Copyright (c) 2026 Affaan Mustafa. La licenza integrale è conservata in
`vendor/ecc/LICENSE`; provenienza e SHA-256 sono in `vendor/ecc/manifest.json`.
Le skill sono distribuite senza modifiche; l'adattamento a Hyperspace è aggiunto
dal loader come contesto separato. Nessun hook o runtime ECC è incluso.

## anydoc — conversione di documenti d'ufficio

`vendor/anydoc` contiene la Agent Skill `convert-documents-to-markdown` dal
repository ufficiale [firecrawl/anydoc](https://github.com/firecrawl/anydoc),
commit `261fc257d17c3eab0f673be31c408fd9fdc2171a`, sotto licenza MIT.
Copyright (c) 2026 Sideguide Technologies Inc. (Firecrawl). La licenza integrale
è conservata in `vendor/anydoc/LICENSE`; provenienza e SHA-256 sono in
`vendor/anydoc/manifest.json`. La skill è distribuita senza modifiche;
l'adattamento a Hyperspace è aggiunto dal loader come contesto separato, e
l'import resta inerte (nessuna esecuzione, nessun fetch). La conversione
eseguibile usa la libreria `firecrawl-anydoc` (MIT), installata nell'immagine del
control-plane e dichiarata nella tabella qui sopra.

## firecrawl/skills — catalogo di skill testuali

`vendor/firecrawl-skills` contiene quattro Agent Skill di consultazione/metodo
(`firecrawl-search`, `firecrawl-scrape`, `firecrawl-research-index`,
`firecrawl-developer-index`) dal repository ufficiale
[firecrawl/skills](https://github.com/firecrawl/skills), commit
`d0ffd7c85e75497682a62fa39df876882c40a21e`, sotto licenza ISC.
Copyright (c) Firecrawl. La licenza integrale è conservata in
`vendor/firecrawl-skills/LICENSE`; provenienza e SHA-256 sono in
`vendor/firecrawl-skills/manifest.json`. Le skill sono distribuite senza
modifiche; l'adattamento a Hyperspace è aggiunto dal loader come contesto
separato, e l'import resta inerte (nessuna esecuzione, nessun fetch). Hyperspace
non include né esegue il runtime Firecrawl, non usa `FIRECRAWL_API_KEY` e non
effettua chiamate di rete per queste skill: sono solo testo di metodo.

## handoff — passaggio di consegne tra agenti

`vendor/handoff-skill` contiene la Agent Skill `handoff` dal repository ufficiale
[mattpocock/skills](https://github.com/mattpocock/skills), commit
`a496f5513d4a4cf889bc48e189e579f4b0bdf6aa`, sotto licenza MIT.
Copyright (c) 2026 Matt Pocock. La licenza integrale è conservata in
`vendor/handoff-skill/LICENSE`; provenienza e SHA-256 sono in
`vendor/handoff-skill/manifest.json`. La skill è distribuita senza modifiche;
è utilizzata da Antigravity, Claude Code, Cline, Codex e agenti standard per
produrre documenti di handoff verso `$TMPDIR` in modo trasparente e confidenziale.

## teach — insegnare un argomento su più sessioni

`vendor/teach-skill` contiene la Agent Skill `teach` dal repository ufficiale
[mattpocock/skills](https://github.com/mattpocock/skills), commit
`5ae481693d13b37d4d2c2c92d0b66d299c93e695`, sotto licenza MIT.
Copyright (c) 2026 Matt Pocock. La licenza integrale è conservata in
`vendor/teach-skill/LICENSE`; provenienza e SHA-256 sono in
`vendor/teach-skill/manifest.json`. La skill è distribuita senza modifiche;
gestisce una workspace di lezioni HTML, glossario e record di apprendimento
nella directory corrente, nessuna chiamata di rete propria.

## marketing-psychology — mental model per il marketing

`vendor/marketing-psychology-skill` contiene la Agent Skill `marketing-psychology`
dal repository ufficiale [coreyhaines31/marketingskills](https://github.com/coreyhaines31/marketingskills),
commit `88c79f6528a9347420e57ceb1fff9a60de651768`, sotto licenza MIT.
Copyright (c) 2026 Corey Haines. La licenza integrale è conservata in
`vendor/marketing-psychology-skill/LICENSE`; provenienza e SHA-256 sono in
`vendor/marketing-psychology-skill/manifest.json`. La skill è distribuita
senza modifiche: solo testo di metodo, nessuna chiamata di rete.

## anatomy — illustrazioni isometriche tecniche

`vendor/anatomy-skill` contiene la Agent Skill `anatomy` dal repository
ufficiale [wheresryan22/anatomy](https://github.com/wheresryan22/anatomy),
commit `1482e8469b0a9e0d8cc18ea2740a01423d29ae80`, sotto licenza MIT.
Copyright (c) 2026 wheresryan22. La licenza integrale è conservata in
`vendor/anatomy-skill/LICENSE`; provenienza e SHA-256 sono in
`vendor/anatomy-skill/manifest.json`. Vendorizzati solo `SKILL.md`, `kit/`,
`references/` e gli script non di test necessari al flusso (capture, drive,
lines, print, publish, session, turn-*); esclusi deliberatamente `examples/`
(gallery ~12MB di PDF/immagini), `evals/`, `tests/fixtures/` e gli `*.test.mjs`
dello sviluppo upstream, non necessari per usare la skill. Build locale via
Node (nessuna dipendenza npm); richiede Chrome/Chromium solo per gli script
di verifica (`capture.mjs`, `drive.mjs`), mai eseguiti automaticamente.

## last30days — ricerca/intelligence su piattaforme social e web

`vendor/last30days-skill` contiene l'intero repository
[mvanhorn/last30days-skill](https://github.com/mvanhorn/last30days-skill),
commit `7efc0ef764765ed9ceff5ce1204462b35b89d680`, sotto licenza MIT.
Copyright (c) 2026 mvanhorn. La licenza integrale è conservata in
`vendor/last30days-skill/LICENSE`; provenienza e SHA-256 per 212 file sono in
`vendor/last30days-skill/manifest.json`. Vendorizzato **integralmente**, su
richiesta esplicita dell'utente, inclusi gli script di raccolta per varie
piattaforme (Reddit, X/Twitter, Instagram, TikTok, LinkedIn, YouTube, Hacker
News, Polymarket) e gli script di estrazione cookie dal browser
(`chrome_cookies.py`, `safari_cookies.py`) usati per autenticarsi su alcune di
esse. **Uso previsto: ricerca/intelligence su richiesta, non scraping di
massa, automazione invisibile o bypass di restrizioni di accesso delle
piattaforme** — l'operatore resta responsabile di rispettare i termini di
servizio di ciascuna piattaforma quando la skill viene invocata.

All'interno, `vendor/last30days-skill/skills/last30days/scripts/lib/vendor/bird-search`
contiene una libreria di terze parti vendorizzata a sua volta dal progetto
upstream: licenza MIT propria, Copyright (c) 2025 Peter Steinberger, conservata
in `.../vendor/bird-search/LICENSE`. Non modificata.

## AI Chief of Staff — template per il prodotto cliente

`vendor/claude-chief-of-staff` contiene l'intero repository
[mimurchison/claude-chief-of-staff](https://github.com/mimurchison/claude-chief-of-staff),
commit `2a10609f6beb295299d6169e3873327178634405`, sotto licenza MIT.
Copyright (c) 2026 mimurchison. La licenza integrale è conservata in
`vendor/claude-chief-of-staff/LICENSE`; provenienza e SHA-256 sono in
`vendor/claude-chief-of-staff/manifest.json`. Non è una Agent Skill per i
nostri agenti: è il template di partenza per il prodotto "assistente
personale" da fornire ai clienti (comandi `/gm`, `/triage`, `/my-tasks`,
`/enrich`, config `goals.yaml`/`my-tasks.yaml`/`schedules.yaml`, contatti).
L'`install.sh` interattivo (invariato dall'upstream) scrive in `~/.claude/`
della macchina/account del cliente che lo esegue, non della nostra.

## CLI-Anything — software agent-native e catalogo CLI-Hub

`vendor/cli-anything` contiene la Agent Skill `cli-hub-meta-skill` dal
repository ufficiale [HKUDS/CLI-Anything](https://github.com/HKUDS/CLI-Anything),
commit `34f519533bc175d2fe287ab8316b0dd99bb9cc43`, sotto licenza Apache-2.0.
Copyright (c) 2026 HKUDS CLI-Anything Team. La licenza integrale è conservata in
`vendor/cli-anything/LICENSE`; provenienza e SHA-256 sono in
`vendor/cli-anything/manifest.json`. La libreria client di consultazione e
gestione `cli-anything-hub` (Apache-2.0) è installata nel runtime per consentire
agli agenti di scoprire, installare e pilotare software desktop/server con
output strutturato JSON.

## awesome-gamedev-agent-skills — router e 79 skill per lo sviluppo di videogiochi

`vendor/gamedev-skills` contiene il dispatcher `router/` e tutte le 79 Agent Skill
sotto `skills/` (motori di gioco, discipline, generi e workflow, completi di
`references/`, `scripts/`, `assets/` e `agents/`) dal repository ufficiale
[gamedev-skills/awesome-gamedev-agent-skills](https://github.com/gamedev-skills/awesome-gamedev-agent-skills),
commit `c6ca6c41c839b68319ffc08430b99ab768debc32`, sotto licenza Apache-2.0.
Copyright 2026 Abhishek Barali and the awesome-gamedev-agent-skills contributors.
I file integrali `LICENSE` e `NOTICE` sono conservati in
`vendor/gamedev-skills/LICENSE` e `vendor/gamedev-skills/NOTICE`; provenienza e
impronte SHA-256 di tutti i 254 file vendorizzati sono registrate in
`vendor/gamedev-skills/manifest.json`. Esclusi deliberatamente `.github/`,
`docs/`, `evals/`, `tests/`, `scripts/` e `templates/` del sito/CI upstream.
All'interno di `skills/ebitengine/ebitengine-game/assets/starter/licenses/Go-Fonts.txt`
è conservata la licenza BSD-3-Clause dei Go Fonts (Copyright (c) 2016 Bigelow &
Holmes Inc.) inclusi nello starter template Ebitengine.

## pdf-inspector — classificazione dei PDF

`pdf-inspector` (PyPI, MIT) è il binding Python della libreria Rust omonima di
Firecrawl: classifica un PDF (`text_based`/`scanned`/`image_based`/`mixed`) e
dice quali pagine non hanno testo estraibile. È installato nell'immagine del
control-plane (riga in tabella sopra) ed è usato dal tool locale
`classifica_pdf`. Il wheel non incorpora modelli OCR, PDFium o ONNX Runtime: le
funzioni native usate dal tool non eseguono OCR e non scaricano nulla.

## Strumenti di sviluppo (non distribuiti)

`graphify` (pacchetto PyPI `graphifyy`) e' uno strumento di sviluppo per agenti
di coding: costruisce un grafo di conoscenza locale del repository. **Non** fa
parte dello stack di runtime e **non** viene distribuito con i container;
l'installazione e' documentata in [`docs/graphify.md`](docs/graphify.md).

| Pacchetto | Licenza | Fonte |
|---|---|---|
| graphifyy | Apache-2.0 | meta |
| tree-sitter + grammar per linguaggio | MIT (elixir: Apache-2.0) | meta |
| networkx | BSD-3-Clause | meta |
| numpy | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 | meta |
| pydantic, pydantic_core | MIT | meta |
| openai | Apache-2.0 | meta |
| httpx2, httpcore2, idna | BSD-3-Clause | meta |
| RapidFuzz, jiter, h11, anyio, truststore | MIT | meta |
| sniffio | MIT OR Apache-2.0 | meta |
| typing-extensions | PSF-2.0 | meta |

Verifica del 03/10/2026 sul metadata dell'ambiente locale (`uv tool`, versione
pinnata 0.9.74): nessuna dipendenza copyleft. La licenza di `graphifyy` e'
confermata anche dal file `LICENSE` del repository
[Graphify-Labs/graphify](https://github.com/Graphify-Labs/graphify). Queste
dipendenze sono installate solo nell'ambiente di sviluppo, mai nelle immagini di
servizio.

## Non coperto da questo file

- **I modelli** (pesi GGUF/Ollama) scaricati dai nodi: ognuno ha la licenza del
  proprio autore. Non sono distribuiti con il progetto: si scaricano a parte.
  Quello del nodo d'immagine e' `abenzerps/Qwen-Image-2.1-Uncensored-GGUF`
  (quantizzazioni GGUF di `Qwen/Qwen-Image-2.1`, revisione
  `1206d38bb47ef93961bfb77bc2c700d43a25860e`) sotto **Qwen Research License**:
  `integrations/comfyui/install-model.ps1` lo scarica da Hugging Face e confronta
  l'impronta SHA-256 con `integrations/comfyui/modelli.json` — la verifica e' del
  *file*, non una dichiarazione di licenza, che resta di chi lo scarica.
  I due checkpoint del Mac seguono la stessa regola, con un manifest ciascuno:
  `integrations/comfyui/modelli-sdxl.json` (`cyberdelia/CyberRealisticPony`,
  revisione `bf85880a58614199d0391c93151211be2832bb8c`) e
  `integrations/comfyui/modelli-sd15.json` (ChickMixFlat v1.0, autore `xxxholic`,
  versione v1.0 del 2023-05-10). Entrambi sono **CreativeML Open RAIL-M**: una
  licenza che ammette l'uso commerciale con restrizioni d'uso (niente contenuti
  illeciti o dannosi) e che resta dell'autore dei pesi. Due differenze da sapere,
  e sono scritte nel manifest invece che qui: ChickMixFlat e' un upload **Civitai**
  — non c'e' un repository con revisioni, quindi il pin e' l'impronta SHA-256 — e
  Civitai non dichiara per esso un permesso di uso commerciale esplicito: il dato
  certo e' la licenza del modello. Il file e' inoltre un **PickleTensor** (Civitai
  non ne offre la variante SafeTensor): lo scan di Civitai lo dichiara senza
  import di pickle, ma la fiducia in quel formato sta li' e non in noi.
  Un terzo file, dal 2026-09-30, e' l'ingranditore del fix dei ritratti di Anna:
  `integrations/comfyui/modelli-upscaler.json` (Real-ESRGAN 4x+, autore Xintao
  Wang, release v0.1.0) sotto **BSD 3-Clause** — una licenza di software, non d'uso
  dei pesi: e' il file che A1111 chiama «R-ESRGAN 4x+» nei metadati dei demo di
  ChickMixFlat, e senza di lui il secondo passaggio del fix non si costruisce.
  Anche qui il pin e' l'impronta SHA-256, e anche qui i pesi non sono distribuiti
  con HyperSpace.
- **Le dipendenze di sviluppo** (vitest, typescript nel web-node; pytest nella
  sandbox): presenti solo negli ambienti di test, non nelle immagini di servizio.

## Matt Pocock skills — Wayfinder

Selected Markdown workflows and supporting formats from
https://github.com/mattpocock/skills, commit
`6fd947921b935b7e1e69293a200400f0fdd5c15f`, are bundled in `vendor/wayfinder/`.
Copyright (c) 2026 Matt Pocock; MIT License. The complete upstream license is
preserved in `vendor/wayfinder/LICENSE`; original paths and SHA-256 values are
recorded in `vendor/wayfinder/manifest.json`. HyperSpace's adapter is separate in
`integrations/wayfinder/SKILL.md`. No upstream executable or installer is run.

## Skill activation hook reference (diet103)

- Upstream: https://github.com/diet103/claude-code-infrastructure-showcase
- Commit: `07f75ce3c301259e857343596e7883b8ce5a9f50`
- License: MIT; copyright (c) 2025 Claude Code Infrastructure Contributors.
- Original reference: `vendor/skill-hooks/skill-activation-prompt.ts`.
- Full license: `vendor/skill-hooks/LICENSE`; checksums: `vendor/skill-hooks/manifest.json`.
- Used as a design reference for the local Python skill selector. The upstream
  TypeScript script is not executed and its provider dependencies are not installed.

## Motion Reels — font incorporati

`integrations/tiktok_editor/motion/fonts/` contiene sottoinsiemi `.woff` di due
famiglie, incorporati come data URI nelle pagine e nei video dei Motion Reels
(`docs/motion-reels.md`). I nomi CSS `MeshDisplay`/`MeshMono` sono solo alias.

| Font | Licenza | Testo integrale |
|---|---|---|
| Inter Display (Black, SemiBold, Medium) — The Inter Project Authors | OFL-1.1 | `motion/fonts/LICENSE-Inter.txt` |
| DejaVu Sans Mono (Book, Bold) — Bitstream Vera + modifiche DejaVu | Bitstream Vera License; modifiche in pubblico dominio | `motion/fonts/LICENSE-DejaVu.txt` |

## StrixPersona Viewer — bundle web statico

`scripts/strixpersona-viewer/` include una proiezione ridotta di `live_view.py` e il bundle React compilato (`static/`) provenienti da [usestrix/strix](https://github.com/usestrix/strix) (Copyright (c) 2025 OmniSecure Inc.), sotto licenza **Apache-2.0** (testo integrale in `scripts/strixpersona-viewer/LICENSE-strix-viewer-upstream.txt`). Il bundle statico compilato incorpora il runtime di produzione di React (Copyright (c) Meta Platforms, Inc., licenza MIT).

## godot-mcp — controllo MCP per Godot 4.x

`vendor/godot-mcp` contiene i sorgenti TypeScript e gli script GDScript (`godot_operations.gd`, `mcp_interaction_server.gd`, `validate_script.gd`) dal repository [tugcantopaloglu/godot-mcp](https://github.com/tugcantopaloglu/godot-mcp), commit `48ab61c7804eb86e681d0ee49695cced5932f7e4`, sotto licenza **MIT** (Copyright Tugcan Topaloglu e Solomon Elias / Coding-Solo). Licenza integrale in `vendor/godot-mcp/LICENSE`; provenienza e SHA-256 in `vendor/godot-mcp/manifest.json`. Il runtime compilato per lo sviluppo locale vive fuori dal repository in `~/.local/share/hyperspace-tools/godot-mcp` (symlink `~/.npm-global/bin/godot-mcp`), mai nelle immagini container di servizio.

## Aleph (`alephgeo`) — acquisizione geospaziale per LLM e 3D

`vendor/aleph` contiene il pacchetto Python `alephgeo` dal repository [belluxx/Aleph](https://github.com/belluxx/Aleph), commit `1b307cdb7c470a7715da497ba406355dfe7d3163`, sotto licenza **MIT**. Licenza integrale in `vendor/aleph/LICENSE`; provenienza e SHA-256 in `vendor/aleph/manifest.json` (esclusi `resources/` e `tests/` dello sviluppo upstream). Usato come strumento di acquisizione on-demand di ortofoto, rilievi e mesh 3D per la modellazione dei settori urbani de *Il Sindacato*.

## unslop-anything — skill e detector statico anti-slop UI/UX

`vendor/unslop-anything` contiene la Agent Skill `unslop-anything` e lo scanner statico zero-dipendenze `scripts/detect.js` dal repository [erkamyaman/unslop-anything](https://github.com/erkamyaman/unslop-anything), commit `68c676df0535a67d36a913ec467968b7ea14ab25`, sotto licenza **MIT**. Licenza integrale in `vendor/unslop-anything/LICENSE`; provenienza e SHA-256 in `vendor/unslop-anything/manifest.json` (esclusi `docs/`, `research/` e fixture di test). Collegata agli agenti locali tramite `vendor/unslop-anything/install.sh`.

## gguf-radar — scansione statica di sicurezza per modelli GGUF

`vendor/gguf-radar` contiene esclusivamente i moduli sorgente `src/gguf_radar/` dal repository [root0ne/gguf-radar](https://github.com/root0ne/gguf-radar), commit `609765d54a2d893e20967c574dc11e57cf53ea07`, sotto licenza **MIT** (Copyright (c) 2026 Root0ne). Licenza integrale in `vendor/gguf-radar/LICENSE`; provenienza e SHA-256 in `vendor/gguf-radar/manifest.json`. Gli asset grafici e la documentazione upstream sotto CC-BY-4.0 (`assets/`, `docs/`, `rules/`) sono deliberatamente esclusi per mantenere l'intero pacchetto vendorizzato sotto pura licenza MIT.

## headroom-ai — compressione di contesto nell'ambiente di sviluppo

`headroom-ai` (`0.45.0`, [headroomlabs-ai/headroom](https://github.com/headroomlabs-ai/headroom), licenza **Apache-2.0**) è installato esclusivamente in un ambiente virtuale isolato di sviluppo (`~/.local/share/hyperspace-tools/headroom-venv`), mai nel `.venv` principale né ridistribuito nei container HyperSpace. Interrogato tramite `scripts/diagnostics/headroom_compress_probe.py`.

## Mesh Avatar Studio (`mesh-avatar`) — runtime WebGL 2D per l'avatar di Anna

`vendor/mesh-avatar` contiene esclusivamente il runtime browser compilato (`packages/runtime` v0.9.0 e `packages/element` v0.4.6, incluso il decompressore `fflate` sotto licenza MIT, Copyright (c) 2026 Arjun Barrett) dal repository [shinshin86/mesh-avatar-studio](https://github.com/shinshin86/mesh-avatar-studio), commit `fb823c05c9963d241fec42e772959be562c927eb`, sotto licenza **MIT** (Copyright (c) 2026 Yuki Shindo). Licenza integrale in `vendor/mesh-avatar/LICENSE`; provenienza e SHA-256 in `vendor/mesh-avatar/manifest.json`. L'asset dimostrativo upstream `samples/miko-qipao/` (soggetto alle *Miko Character Usage Guidelines*) è deliberatamente escluso dal repository: l'archivio `web-node/assets/anna/anna.mavatar` è generato interamente dall'illustrazione canonica di Anna (`data/persona-anna.json`). L'editor di authoring completo vive fuori dal monorepo in `~/.local/share/hyperspace-tools/mesh-avatar-studio`.

## OfficeCLI (`@officecli/officecli`) — CLI e Agent Skills per `.docx`, `.xlsx`, `.pptx`

`vendor/officecli` contiene `LICENSE`, `NOTICE` e le 11 Agent Skills ufficiali (`officecli`, `officecli-docx`, `officecli-xlsx`, `officecli-pptx`, `officecli-academic-paper`, `officecli-data-dashboard`, `officecli-financial-model`, `officecli-pitch-deck`, `officecli-word-form`, `morph-ppt`, `morph-ppt-3d`) dal repository [iOfficeAI/OfficeCLI](https://github.com/iOfficeAI/OfficeCLI) (`@officecli/officecli@1.0.163`, commit `fecece3ee6054f419d2e8ecca899d7498142d417`), sotto licenza **Apache-2.0** (Copyright 2026 OfficeCLI / goworm). Licenza e attribuzione integrali in `vendor/officecli/LICENSE` e `vendor/officecli/NOTICE`; impronte SHA-256 in `vendor/officecli/manifest.json`. Il binario nativo per lo sviluppo locale risiede fuori dal repository in `~/.npm-global/bin/officecli`.

## Humanizer (`blader/humanizer`) — Agent Skill anti-AI-slop testuale

`vendor/humanizer-skill` contiene `LICENSE`, `skills/humanizer/SKILL.md` (v4.0.0) e `skills/humanizer/agents/openai.yaml` dal repository [blader/humanizer](https://github.com/blader/humanizer), commit `a32f24407364c74c812b43c15926d638bee1e072`, sotto licenza **MIT** (Copyright (c) 2025 Siqi Chen). Licenza integrale in `vendor/humanizer-skill/LICENSE`; provenienza e SHA-256 in `vendor/humanizer-skill/manifest.json`.

## OpenUI (`@openuidev/lang-core` & `@openuidev/browser-bundle`) — runtime Generative UI

`vendor/openui` contiene esclusivamente il parser/prompt-generator offline `@openuidev/lang-core` (`1.2.0`, esclusi `cloud.*` e `postinstall.cjs`) e il bundle browser precompilato `@openuidev/browser-bundle` (`0.2.4`, `dist/openui-bundle.min.js` + `dist/openui-styles.css`, che incorpora React 19 MIT) dal repository [thesysdev/openui](https://github.com/thesysdev/openui), commit `990a24fe3349a8785abbd533234656de67daa21e`, sotto licenza **MIT** (Copyright (c) 2011-2024 Thesys Inc.). Licenza integrale in `vendor/openui/LICENSE`; provenienza e SHA-256 in `vendor/openui/manifest.json`. Il pacchetto telemetrico `@openuidev/observability-cloud` è escluso.

## Scrapling (`d4vinci/Scrapling`) — parser HTML adattivo (solo core)

`vendor/scrapling` contiene `LICENSE` e cinque guide di riferimento sul parsing e RAG (`references/parsing/*`, `building-rag-systems.md`, `migrating_from_beautifulsoup.md`) dal repository [d4vinci/Scrapling](https://github.com/d4vinci/Scrapling) (`v0.5.1`, commit `253979906b454e963d85177a94f6423354da010f`), sotto licenza **BSD-3-Clause** (Copyright (c) 2024 Karim Shoair). Licenza integrale in `vendor/scrapling/LICENSE`; provenienza e SHA-256 in `vendor/scrapling/manifest.json`. Il solo pacchetto core `scrapling==0.5.1` è installato nell'ambiente virtuale locale isolato `~/.local/share/hyperspace-tools/scrapling-venv`, escludendo `scrapling[fetchers]`, browser stealth e qualsiasi modulo o documentazione per l'aggiramento di CAPTCHA / Cloudflare Turnstile / controlli anti-bot.



## ACE-Step 1.5 (`ACE-Music/ACE-Step-1.5`) — generazione musicale open-source

Integrazione esterna (`integrations/ace_step/`, `docs/ace-step.md`) collegata al servizio `acestep-api` sul nodo OMEN dal repository [ACE-Music/ACE-Step-1.5](https://github.com/ACE-Music/ACE-Step-1.5), rilasciato sotto licenza **MIT**. Nessun peso del modello è incluso nel repository HyperSpace.
