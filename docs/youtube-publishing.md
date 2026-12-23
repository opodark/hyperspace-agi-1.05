# Pubblicazione automatica su YouTube (Vinyl Batch + YouTube Data API v3)

Pipeline in due passi per trasformare i brani generati da **ACE Music** in video Full HD col vinile che gira e pubblicarli su YouTube rispettando le quote gratuite dell'API.

## 1. Genera i video MP4 + metadati `.youtube.json`

```bash
# 16:9 YouTube (1080p, ~13s per brano)
.venv/bin/python scripts/render_vinyl_youtube_batch.py --limit 10

# 9:16 YouTube Shorts / TikTok
.venv/bin/python scripts/render_vinyl_youtube_batch.py --limit 5 --vertical
```

Output in `data/music/poetry_hiphop/youtube_videos/`:
- `<slug>_1080p.mp4`
- `<slug>_1080p.youtube.json` (titolo, descrizione con poeta + testo, tag, lingua, durata)

## 2. Configura OAuth2 Google (una sola volta, 3 minuti)

1. Vai su [Google Cloud Console](https://console.cloud.google.com/) e crea un progetto (es. `00mesh-youtube`).
2. **API e servizi → Libreria** → cerca **YouTube Data API v3** → **Abilita**.
3. **Schermata consenso OAuth** → tipo **Esterno** → aggiungi la tua email tra gli **Utenti di test**.
4. **Credenziali → Crea credenziali → ID client OAuth → App desktop** → scarica il JSON e salvalo fuori dal repository in:
   ```bash
   mkdir -p ~/.config/hyperspace
   mv ~/Downloads/client_secret_*.json ~/.config/hyperspace/youtube_client_secret.json
   chmod 600 ~/.config/hyperspace/youtube_client_secret.json
   ```
5. Installa le librerie Google nel `.venv` del repository e fai il login una tantum:
   ```bash
   .venv/bin/pip install google-api-python-client google-auth-oauthlib
   .venv/bin/python scripts/youtube_publish_queue.py --auth-only
   ```

## 3. Pubblica o programma la coda

> [!NOTE]
> La quota gratuita di YouTube Data API v3 è **10.000 unità/giorno** e un upload costa **1.600 unità** → massimo **5–6 video al giorno** per progetto gratuito. Lo script mantiene `_published_ledger.json` per evitare doppi upload.

```bash
# Controlla la coda senza caricare nulla (dry-run)
.venv/bin/python scripts/youtube_publish_queue.py

# Carica fino a 3 video come "unlisted" per rivederli prima
.venv/bin/python scripts/youtube_publish_queue.py --publish --max-uploads 3 --privacy unlisted

# Carica fino a 5 video programmando l'uscita pubblica automatica ogni 8 ore
.venv/bin/python scripts/youtube_publish_queue.py --publish --max-uploads 5 --schedule-every-hours 8
```
