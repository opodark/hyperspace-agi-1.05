# Anna & Aurora Mesh Avatar 2D (`anna.mavatar`, `anna-fullbody.mavatar`, `aurora.mavatar`)

## Panoramica

Il sistema avatar interattivo di HyperSpace utilizza il formato aperto **`.mavatar`** (v1)
e il runtime WebGL MIT **`mesh-avatar`** da
[shinshin86/mesh-avatar-studio](https://github.com/shinshin86/mesh-avatar-studio),
includendo tre pacchetti completi con tutti i 7 sprite disegnati per visemi e
palpebre (`eyes_closed`, `eyes_half`, `eyes_smile`, `mouth_a`, `mouth_a_half`,
`mouth_i`, `mouth_o`, errore fuori maschera `0.000/255`) e due overlay
(`cyber_hud`, `blush`).

## Componenti e percorsi

| Percorso | Ruolo | Licenza |
|---|---|---|
| `vendor/mesh-avatar/` | Runtime ESM WebGL `mesh-avatar` 0.9.0 + `<mesh-avatar>` standalone 0.4.6 + `manifest.json` SHA-256 (escluso `samples/miko-qipao/`) | MIT |
| `web-node/assets/anna/anna.mavatar` | Avatar mezzo busto di Anna (`1,8 MiB`, 10 sprite + `cyber_hud`/`blush`) | Apache-2.0 |
| `web-node/assets/anna/anna-fullbody.mavatar` | Avatar **figura intera** di Anna (`845 KiB`) con gambe piantate e spostamento peso (`rig.legs`), braccia oscillanti (`rig.arms`), 10 sprite e overlay | Apache-2.0 |
| `web-node/assets/anna/aurora.mavatar` | Avatar mezzo busto di **Aurora** (sorella maggiore, `1,8 MiB`, 10 sprite + `cyber_hud`/`blush`) | Apache-2.0 |
| `web-node/src/anna-avatar-stage.js` | Controller WebGL stati, cambio archivio hot-swap, regia camera (`full`, `bust`, `closeup`), espressioni, lip-sync Kokoro TTS / Web Speech e `BroadcastChannel` | Apache-2.0 |
| `web-node/src/anna-voice-ptt.js` | Modulo Push-to-Talk vocale italiano locale (`SpeechRecognition` `it-IT` + fallback `MediaRecorder` -> Whisper loopback `:8880`, rilascio immediato del microfono) | Apache-2.0 |
| `web-node/anna.html` | Palco conversazionale con selettore `🧍 Corpo Intero`, regia camera, palco **Dual-Avatar (`🌙 Sorella Aurora`)**, pulsante `🎤 Parla` e voce italiana | Apache-2.0 |
| `web-node/anna-live.html` | Palco trasparente / Chroma Key per **OBS Browser Source**, selettore Busto / Corpo Intero / Aurora, lip-sync da microfono e bridge IPC | Apache-2.0 |
| `scripts/anna_desktop_companion.py` | Launcher dell'avatar trasparente nativo macOS Metal (`mesh-avatar-desktop`) + guida contestuale locale della finestra attiva con denylist privacy (`1Password`, `Keychain`, incognito) | Apache-2.0 |
| `scripts/anna_talking_reel.py` | Generatore deterministico di video Talking-Head `.mp4` (9:16) e `.webm` (VP9 canale alpha trasparente) per il TikTok / Reel Editor con sintesi vocale Kokoro `anna` / `aurora` | Apache-2.0 |
| `data/anna-hyperspace-reel-episodes.json` | Piano editoriale strutturato in **6 puntate 9:16** della serie divulgativa *«Dentro HyperSpace · Spiegato da Anna»* (incluso cammeo di Aurora nell'Ep. 03) | Apache-2.0 |
| `scripts/serie_reel_hyperspace_anna.py` | Produttore multi-scena 9:16 con regia multicamera (`full`/`bust`/`closeup`), coreografia conversazionale organica, badge HUD e sottotitoli dinamici sincronizzati | Apache-2.0 |

## Comandi rapidi

### 1. Chatbot Web, Corpo Intero, Push-to-Talk e Palco Anna + Aurora

```bash
cd /Users/opo/hyperspace-agi-1.04/web-node && npm run serve
# (Opzionale) Avviare Kokoro TTS locale con timbri dedicati 'anna' e 'aurora':
/Users/opo/hyperspace-agi-1.04/data/kokoro-venv/bin/python /Users/opo/hyperspace-agi-1.04/scripts/kokoro_tts_service.py
```

Aprire `http://localhost:8790/anna.html` (oppure `http://localhost:8790/anna-live.html?avatar=fullbody&bg=transparent&hud=0` in OBS).

### 2. Companion Desktop trasparente nativo macOS (Metal + Screen Context)

```bash
# Avvia Anna a figura intera trasparente sulla scrivania macOS (C = click-through, E = espressioni, Esc = esci):
.venv/bin/python scripts/anna_desktop_companion.py --launch --avatar fullbody

# Chiedi ad Anna cosa stai guardando nella finestra attiva (con esclusione automatica password/incognito):
.venv/bin/python scripts/anna_desktop_companion.py --ask "Cosa sto guardando?" --speak
```

### 3. Generazione automatica clip Talking-Head per i Reel

```bash
# Clip 9:16 H.264 + AAC con voce neurale italiana di Anna:
.venv/bin/python scripts/anna_talking_reel.py \
  --text "Ciao! Sono Anna a figura intera nella rete sovrana HyperSpace!" \
  --avatar fullbody --out /tmp/anna-reel.mp4

# Overlay trasparente VP9 alpha (.webm) per compositing in integrations/tiktok_editor/app:
.venv/bin/python scripts/anna_talking_reel.py \
  --text "Benvenuti su 00MESH!" \
  --avatar fullbody --transparent --out /tmp/anna-overlay.webm
```

### 4. Serie Multi-Puntata Reel «Dentro HyperSpace · Spiegato da Anna»

```bash
# Elenca le 6 puntate divulgative nel manifest:
.venv/bin/python scripts/serie_reel_hyperspace_anna.py --list

# Renderizza una singola puntata in data/reel-preview/ (es. Puntata 1, o Puntata 3 con Aurora):
.venv/bin/python scripts/serie_reel_hyperspace_anna.py --episode 1
.venv/bin/python scripts/serie_reel_hyperspace_anna.py --episode 3

# Renderizza l'intera stagione di 6 puntate:
.venv/bin/python scripts/serie_reel_hyperspace_anna.py --all
```
