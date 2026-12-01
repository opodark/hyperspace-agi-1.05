# Analisi tecnica `xyc999-ai/go-bot` ed endpoint `/v1/responses`

Documento di riferimento sull'analisi architetturale di [`xyc999-ai/go-bot`](https://github.com/xyc999-ai/go-bot) (MIT, Go 1.26 + React 19 + Electron + Expo) e [`xyc999-ai/go-bot-plugins`](https://github.com/xyc999-ai/go-bot-plugins) (MIT), e sull'implementazione dell'endpoint OpenAI Responses **`POST /v1/responses`** nel Control Plane di HyperSpace (`control-plane/cp/responses.py`).

---

## 1. Endpoint `/v1/responses` nel Control Plane (`control-plane/cp/responses.py`)

### Perché serviva
`go-bot` (così come Codex CLI e gli SDK OpenAI recenti basati su `client.responses.create`) usa come protocollo predefinito **OpenAI Responses** (`POST <base_url>/responses`), mentre nella UI di `go-bot` l'adattatore `Chat Completions` è interno e non selezionabile nei settings. Il Control Plane esponeva finora solo `/v1/chat/completions`.

### Come funziona l'adattatore
Il modulo `control-plane/cp/responses.py` registra la rotta `POST /v1/responses` (con `OPTIONS /v1/responses` -> `204`) e traduce il contratto ai bordi delegando l'esecuzione interna a `v1_chat_completions` (`control-plane/cp/chat.py`), ereditando integralmente:
- routing sulla mesh (`OMEN` / `ASUS` / `Mac`), tetto `num_ctx` per VRAM e memory gate ComfyUI (`_chat_memory_entry`);
- tracciamento attività foreground (`_track_foreground_activity`);
- iniezione delle skill approvate del Forge;
- ciclo tool nativi (`web_search` via SearXNG `:8092`, connettori) + **passthrough automatico dei tool del client** (`structured_output`, `officecli`, `agent-browser`, ecc.);
- review gate LAYA e fallback esterno OmniRoute.

### Dettagli del contratto supportati
- **Ingresso (`responses_to_chat_request`)**:
  - `instructions` -> messaggio `system` iniziale;
  - `input` come stringa singola oppure array eterogeneo di item (`message` con blocchi `input_text` / `output_text` / `input_image`, ruolo `developer` normalizzato a `system`, `reasoning`, `function_call`, `function_call_output`);
  - `tools` in formato piatto Responses (`{"type": "function", "name": "...", "parameters": {...}, "strict": ...}`) e marker hosted `{"type": "web_search"}` ignorati senza errore (coperti dal `web_search` nativo del CP);
  - `tool_choice` (`"auto"`, `"none"`, `"required"` o `{"type": "function", "name": "..."}`);
  - `text.format` (`json_object` / `json_schema` -> `response_format`);
  - gestione prudente di `reasoning: {"effort": "medium"}` (inviato sempre di default da `go-bot` in `thirdparty/llm/client.go`): non sovrascrive la regola del CP che spegne il thinking quando sono attivi i tool, a meno di `think` booleano esplicito.
- **Uscita sincrona (`chat_to_responses_object`)**:
  - Oggetto `response` conforme a `thirdparty/llm/decode.go` (`id: "resp_..."`, `status: "completed" | "incomplete"`, `incomplete_details`, `output` ordinato con item `reasoning`, `message` e `function_call`, `output_text` e `usage` con `input_tokens`, `output_tokens`, `cached_tokens`, `reasoning_tokens`).
- **Uscita streaming SSE (`chat_sse_to_responses_sse`)**:
  - Emette subito `response.created` (resettando il watchdog di inattività di `go-bot` durante il caricamento pesi), seguito da `response.output_item.added`, `response.content_part.added`, `response.output_text.delta` / `response.reasoning_text.delta` / `response.function_call_arguments.delta`, `response.output_item.done` e l'evento terminale `response.completed` (o `response.incomplete` / `error`).

### Come collegare `go-bot` (o altri client Responses) a HyperSpace
1. In **Model settings** di `go-bot`:
   - **Protocol**: `OpenAI Responses`
   - **Base URL**: `http://<ip-o-magicdns-tailscale-del-cp>:8085/v1` (il client Go appende `/responses`)
   - **Model ID**: es. `flint:latest` (o `flint:latest::omen`)
2. **Avvertenza sul Context Budget**: l'Host di `go-bot` presuppone di default una finestra di **1.000.000 di token** (`docs/configuration.md`). Con modelli locali su nodi 8–24 GB VRAM (8k–64k token), il CP applica già il cap `num_ctx` prudenziale per nodo, ma lato `go-bot` conviene ridurre la soglia di compaction dell'Host per evitare prompt troncati sulle conversazioni lunghe.

---

## 2. Anatomia di `internal/proactive` (Blueprint per HyperSpace e Prodotto Cliente)

Il motore di assistenza proattiva di `go-bot` (`internal/proactive/{service,state,result,output}.go`) trasforma un agente reattivo in un companion attento senza fare polling cieco. I quattro meccanismi da riusare in HyperSpace (accanto a `dreams.md` e nel template cliente `vendor/claude-chief-of-staff`) sono:

1. **Separazione tra Diario di Ricerca e Main Chat**:
   - L'agente proattivo gira in una sessione separata (`state.SessionID` != `state.MainSessionID`) esclusa dalla lista chat pubbliche. L'utente non vede tentativi a vuoto o ricerche intermedie: riceve un messaggio nella chat principale **solo** quando `notify != null`.
2. **Doppio cancello temporale sulle modifiche (`state.go`)**:
   - Quando cambiano dialoghi o memoria (`Changed()`), non parte subito una chiamata LLM:
     - `StabilityWindow = 10 min` (attende che l'utente abbia finito di scrivere/modificare);
     - `MinimumInterval = 30 min` dall'ultimo avvio (`LastRunStartedAt + 30m`).
     - `ChangeEligibleAt = max(LastChangeAt + 10m, LastRunStartedAt + 30m)`.
   - `NextWake()` sceglie il minimo tra il timer scelto dall'IA (`NextCheck.At`) e `ChangeEligibleAt`, con guardia anti-loop se l'ultimo giro è fallito (`LastError != ""`).
3. **Contratto di fine turno tipizzato obbligatorio (`result.go` -> `ResultSchema()`)**:
   - Ogni giro proattivo **deve** concludersi chiamando il tool `structured_output` con schema rigoroso (`DisallowUnknownFields`):
     ```json
     {
       "workSummary": "Sintesi verificabile di cosa è stato controllato (1..4000 char)",
       "nextCheck": {
         "at": "2026-11-29T18:00:00+01:00",
         "reason": "Controllo aggiornamenti serali (1..1000 char)"
       },
       "notify": null
     }
     ```
     Quando c'è una scoperta utile, `notify` contiene `message` (1..8000 char, già pronto da riferire) ed `evidence` (`[{title, reference}]`, max 20 fonti). `nextCheck` **non può mai essere `null`** e deve essere nel futuro rispetto a `now`: se il modello sbaglia data, il tool restituisce errore nello stesso turno permettendogli di correggersi.
4. **Consegna idempotente deterministica (`service.go`)**:
   - Quando `notify != null`, il servizio calcola `DeliveryMessageID = UUIDv5("go-bot/proactive/<sessionID>/<turn>")` e lo persiste prima della consegna. Se il processo cade durante l'invio alla main chat, al riavvio ritenta la consegna con lo stesso ID senza rieseguire il modello né duplicare il messaggio.

---

## 3. `OfficeCLI` e Plugin Ecosystem (`go-bot-plugins`)

L'analisi di `xyc999-ai/go-bot-plugins/scripts/prepare-upstream.sh` e `plugins/officecli/` mostra che `go-bot` non reimplementa internamente la generazione Office, ma incapsula tre strumenti upstream già pronti per agenti:

1. **`@officecli/officecli` (Apache-2.0)**:
   - Installabile via `npm install -g @officecli/officecli` (binario .NET standalone).
   - Il comando `officecli skills install <skill> codex` esporta **11 skill complete di reference e template**:
     - Base formato: `officecli`, `officecli-docx`, `officecli-xlsx`, `officecli-pptx`
     - Verticali pronti per Mission Control: `officecli-academic-paper`, `officecli-data-dashboard`, `officecli-financial-model`, `officecli-pitch-deck`, `officecli-word-form`, `morph-ppt`, `morph-ppt-3d`.
   - **Utilità per HyperSpace**: può essere installato in sandbox/nodo worker (senza portare dentro Cordis o Redis di `go-bot`) per dare a Mission Control creazione/modifica deterministica di `.docx`, `.xlsx` e `.pptx` verificabili con validatori di artefatto.
2. **`vercel-labs/agent-browser`** e **`googleworkspace/cli` (`gws`)**:
   - Entrambi impacchettati allo stesso modo tramite `npx skills add ...`, confermando la convergenza sullo stesso formato `SKILL.md` già adottato in `vendor/` da HyperSpace.
