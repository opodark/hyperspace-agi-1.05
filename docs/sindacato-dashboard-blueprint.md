# Blueprint Clean-Room — Dashboard `sindacato.zerozerocomputer.it`

Specifica architetturale e di interfaccia per la centrale operativa web di **Neo Milano 2099** e della simulazione cittadina **MiroFish** su `sindacato.zerozerocomputer.it`.

> **Nota di conformità licenze (`THIRD-PARTY-NOTICES.md`)**: il progetto pubblico `koala73/worldmonitor` è rilasciato sotto **AGPL-3.0** (copyleft forte di rete). Nessun file, riga di codice, schema o asset di `worldmonitor` viene copiato, scaricato o derivato in HyperSpace o in `syndicate-godot`. Questo documento definisce esclusivamente pattern funzionali clean-room per costruire la nostra dashboard proprietaria Apache-2.0 / MIT, verificata con le guardie anti-slop `vendor/taste-skill` e `vendor/unslop-anything`.

---

## 1. Identità Visiva & Anti-Slop (Regole Ferree)

Niente template SaaS generici (niente card bianche/grigie standard, niente gradienti viola AI, niente metriche inventate o icone decorative inutili). La dashboard è un **terminale tattico-operativo diegetico del 2099** condiviso tra spettatori neutrali, operatori del Sindacato e nodi 00MESH:

- **Palette disciplinata**: fondo grafite/ossidiana (`#090C10` / `#0E1319`), testo tecnico ad alto contrasto (`#E6EDF3`), accenti funzionali legati unicamente alle fazioni reali del gioco:
  - **EuroCorp**: ciano industriale (`#00D8FF`)
  - **Chiesa della Nuova Epoca**: ambra liturgico / oro antico (`#E5A93C`) — riservare il viola solo ai marker reliquiari sulla mappa
  - **Senzaguida**: ruggine / arancio radio pirata (`#E06C3B`)
  - **Allerta / Conflitto attivo (MiniNuke, sparatorie)**: cremisi tattico (`#FF3B30`)
- **Tipografia leggibile**: font monospazio tecnico per coordinate, frequenze radio, orologi di simulazione e log eventi; sans-serif condensato ad alta leggibilità per titoli di distretto e dossier cittadini. Didascalie esplicite e unità di misura su ogni grafico.

---

## 2. Architettura a 4 Quadranti Operativi (Situational Awareness)

1. **Mappa Vettoriale/Isometrica Live dei 10 Settori (Centro, 60% viewport)**
   - Geometria reale di Milano derivata dai poligoni estratti con `Aleph` (`vendor/aleph`, dati OpenStreetMap + altimetria) allineata ai JSON `assets/data/city/plans/settore_*.json` di `syndicate-godot`.
   - Layer commutabili con tasti rapidi (`1–5`):
     1. *Controllo Fazioni* (confini distretti, presidi polizia EuroCorp, mense Chiesa, mercati neri Senzaguida).
     2. *Flussi Cittadini MiroFish* (densità pedonale, pendolarismo monorotaia Bastioni, chiatte merci Darsena/Navigli).
     3. *Bisogni & Tensioni* (`cibo`, `acqua`, `salute`, `sicurezza`, `consenso`, `rifiuti`).
     4. *Incidenti & Scena del Crimine* (sparatorie in corso, crateri/radiazioni, blackout sottostazioni).
     5. *Architetto Notturno OMEN* (stato di generazione procedurale degli interni dei palazzi e workplace assegnati ai giocatori).

2. **Feed Radio & Intelligence Eventi Live (Destra, 25% viewport)**
   - Flusso cronologico filtrabile alimentato da `events/settore_*.jsonl` e dal motore MiroFish.
   - Ogni evento dichiara fonte diegetica (*Radio Free Herzog 107.7 FM*, *EuroCorp Media*, *Chiesa della Nuova Epoca*, *Radio Pirata dei Senzaguida*), coordinate cliccabili (centrano la mappa sul punto esatto) e impatto numerico reale sugli equilibri del quartiere.

3. **Telemetria MiroFish & Economia Urbana (Basso, striscia compatta)**
   - Serie temporali essenziali (popolazione attiva per classe sociale, prezzo acqua/cibo tra Mercato Galleggiante e Mercato dei Binari, indice di stabilità per settore).
   - Stato del nodo **HP OMEN** (coda lavori interni stanze/ComfyUI/LLM, latenza tick simulazione) senza mai esporre IP interni, token o variabili `.env`.

4. **Selettore Modalità Utente (Barra Superiore)**
   - **Spettatore Neutrale**: sola lettura pubblica in streaming WebSocket/SSE a basso consumo.
   - **Terminale Operatore / Workplace Giocatore** (autenticato): accesso rapido al proprio personaggio, magazzino, contratti attivi e stanza assegnata nel grattacielo.

---

## 3. Pipeline di Verifica Qualità UI prima del Deploy

Prima di pubblicare ogni schermata di `sindacato.zerozerocomputer.it`:
1. Scansione statica zero-dipendenze con `unslop-anything`:
   ```bash
   node vendor/unslop-anything/skills/unslop-anything/scripts/detect.js <cartella-frontend> --platform web --json
   ```
2. Controllo responsive su 4 larghezze (`375px`, `768px`, `1280px`, `1920px`) e zoom `200%` per garantire leggibilità totale dei caratteri e delle didascalie.
