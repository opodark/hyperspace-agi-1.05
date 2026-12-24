#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""YouTube Data API v3 Batch Publisher per i video generati da render_vinyl_youtube_batch.py.

Legge i sidecar `*.youtube.json` in `data/music/poetry_hiphop/youtube_videos/`,
tiene un registro idempotente (`_published_ledger.json`) per non caricare mai
due volte lo stesso video, e rispetta la quota gratuita di YouTube (max 5-6/giorno).

Sicurezza:
- Modalita' DRY-RUN di default: senza `--publish` non carica nulla.
- Nessuna credenziale nel repository: legge il client OAuth Desktop da
  `~/.config/hyperspace/youtube_client_secret.json` (o env `YOUTUBE_CLIENT_SECRET`)
  e salva il token in `~/.config/hyperspace/youtube_token.json` (chmod 600).

Uso:
  # 1. Verifica coda (dry-run, nessuna modifica)
  .venv/bin/python scripts/youtube_publish_queue.py

  # 2. Primo login OAuth nel browser (una tantum)
  .venv/bin/python scripts/youtube_publish_queue.py --auth-only

  # 3. Carica fino a 3 video come "unlisted" (sicuro per controllo prima di renderli pubblici)
  .venv/bin/python scripts/youtube_publish_queue.py --publish --max-uploads 3 --privacy unlisted

  # 4. Carica e programma l'uscita automatica pubblica ogni 8 ore
  .venv/bin/python scripts/youtube_publish_queue.py --publish --max-uploads 5 --schedule-every-hours 8
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_VIDEO_DIR = ROOT / "data" / "music" / "poetry_hiphop" / "youtube_videos"
DEFAULT_SECRET_PATH = Path.home() / ".config" / "hyperspace" / "youtube_client_secret.json"
DEFAULT_TOKEN_PATH = Path.home() / ".config" / "hyperspace" / "youtube_token.json"
SCOPES = ["https://www.googleapis.com/auth/youtube.upload", "https://www.googleapis.com/auth/youtube"]


def _load_ledger(ledger_path: Path) -> Dict[str, Any]:
    if ledger_path.exists():
        try:
            return json.loads(ledger_path.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"uploaded": {}}


def _save_ledger(ledger_path: Path, ledger: Dict[str, Any]) -> None:
    ledger_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = ledger_path.with_suffix(".tmp")
    tmp.write_text(json.dumps(ledger, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(ledger_path)


def _get_youtube_service(secret_path: Path, token_path: Path):
    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
        from googleapiclient.discovery import build
    except ImportError as exc:
        raise RuntimeError(
            "Dipendenze mancanti. Installa con:\n"
            "  .venv/bin/pip install google-api-python-client google-auth-oauthlib"
        ) from exc

    creds: Optional[Credentials] = None
    if token_path.exists():
        creds = Credentials.from_authorized_user_file(str(token_path), SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not secret_path.exists():
                raise RuntimeError(
                    f"File OAuth mancante: {secret_path}\n"
                    "Scaricalo da Google Cloud Console -> API e servizi -> Credenziali -> "
                    "Crea credenziali -> ID client OAuth (App desktop) e salvalo in quel percorso."
                )
            flow = InstalledAppFlow.from_client_secrets_file(str(secret_path), SCOPES)
            creds = flow.run_local_server(port=0, prompt="consent")
        token_path.parent.mkdir(parents=True, exist_ok=True)
        token_path.write_text(creds.to_json(), encoding="utf-8")
        try:
            os.chmod(token_path, 0o600)
        except OSError:
            pass

    return build("youtube", "v3", credentials=creds)


def _discover_queue(video_dir: Path, ledger: Dict[str, Any], prioritize: str = "") -> List[Path]:
    uploaded = ledger.get("uploaded") or {}
    sidecars = sorted(video_dir.glob("*.youtube.json"), key=lambda p: p.stat().st_mtime)
    pending: List[Path] = [sc for sc in sidecars if sc.name not in uploaded]
    if prioritize.strip():
        keys = [k.strip().lower() for k in prioritize.split(",") if k.strip()]
        def _prio_key(p: Path) -> tuple[int, float]:
            name_low = p.name.lower()
            for idx, k in enumerate(keys):
                if k in name_low:
                    return (0, idx)
            return (1, p.stat().st_mtime)
        pending.sort(key=_prio_key)
    return pending


def _upload_one(
    youtube,
    sidecar_path: Path,
    *,
    privacy: str,
    publish_at_iso: Optional[str],
    playlist_id: str,
) -> Dict[str, Any]:
    from googleapiclient.http import MediaFileUpload

    meta = json.loads(sidecar_path.read_text(encoding="utf-8"))
    video_file = Path(meta["video_file"])
    if not video_file.exists():
        raise FileNotFoundError(f"MP4 non trovato: {video_file}")

    title = str(meta.get("title") or video_file.stem)[:100]
    description = str(meta.get("description") or "")
    if "zerozerocomputer.it" not in description.lower():
        description = (
            "🎧 Live 24/7 AI Poetry Radio: https://www.zerozerocomputer.it/radio/\n"
            "🌐 Official Site: https://www.zerozerocomputer.it\n\n"
            + description
        )
    description = description[:4900]
    tags = [str(t)[:30] for t in (meta.get("tags") or []) if str(t).strip()]
    if "zerozerocomputer" not in [t.lower() for t in tags]:
        tags.insert(0, "zerozerocomputer")
    tags = tags[:25]
    lang = str(meta.get("language") or "en")[:5]

    status_block: Dict[str, Any] = {
        "privacyStatus": "private" if publish_at_iso else privacy,
        "selfDeclaredMadeForKids": False,
    }
    if publish_at_iso:
        status_block["publishAt"] = publish_at_iso

    body = {
        "snippet": {
            "title": title,
            "description": description,
            "tags": tags,
            "categoryId": "10",  # Music
            "defaultLanguage": lang,
            "defaultAudioLanguage": lang,
        },
        "status": status_block,
    }

    media = MediaFileUpload(str(video_file), mimetype="video/mp4", chunksize=8 * 1024 * 1024, resumable=True)
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)

    response = None
    while response is None:
        status, response = request.next_chunk()
        if status:
            pct = int(status.progress() * 100)
            print(f"  [UPLOAD] {video_file.name}: {pct}%", flush=True)

    video_id = response["id"]
    yt_url = f"https://www.youtube.com/watch?v={video_id}"
    print(f"[OK] Pubblicato: {title} -> {yt_url} (privacy={status_block['privacyStatus']})", flush=True)

    if playlist_id:
        try:
            youtube.playlistItems().insert(
                part="snippet",
                body={
                    "snippet": {
                        "playlistId": playlist_id,
                        "resourceId": {"kind": "youtube#video", "videoId": video_id},
                    }
                },
            ).execute()
            print(f"  [PLAYLIST] Aggiunto a playlist {playlist_id}", flush=True)
        except Exception as exc:
            print(f"  [WARN] Aggiunta a playlist fallita: {exc}", flush=True)

    return {
        "video_id": video_id,
        "url": yt_url,
        "title": title,
        "video_file": str(video_file),
        "privacy": status_block["privacyStatus"],
        "publish_at": publish_at_iso,
        "uploaded_at": dt.datetime.now(dt.timezone.utc).isoformat(),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="YouTube Data API v3 Batch Publisher (dry-run di default)")
    parser.add_argument("--video-dir", type=Path, default=DEFAULT_VIDEO_DIR, help="Cartella con *.youtube.json")
    parser.add_argument("--client-secret", type=Path, default=Path(os.environ.get("YOUTUBE_CLIENT_SECRET", DEFAULT_SECRET_PATH)))
    parser.add_argument("--token-file", type=Path, default=Path(os.environ.get("YOUTUBE_TOKEN_FILE", DEFAULT_TOKEN_PATH)))
    parser.add_argument("--max-uploads", type=int, default=5, help="Max upload per esecuzione (quota free ~6/giorno)")
    parser.add_argument("--privacy", choices=["private", "unlisted", "public"], default="unlisted")
    parser.add_argument("--schedule-every-hours", type=float, default=0.0,
                        help="Se > 0, carica come private con publishAt scaglionato ogni N ore a partire da +1h")
    parser.add_argument("--playlist-id", default="", help="ID playlist YouTube opzionale a cui aggiungere i video")
    parser.add_argument("--prioritize", default="jodorowsky,rumi,gurdjieff,gibran",
                        help="Parole chiave (separate da virgola) da mettere in testa alla coda (es. jodorowsky,rumi,gurdjieff)")
    parser.add_argument("--auth-only", action="store_true", help="Esegue solo il login OAuth nel browser e salva il token")
    parser.add_argument("--publish", action="store_true", help="Esegue realmente gli upload su YouTube")
    args = parser.parse_args()

    if args.auth_only:
        _get_youtube_service(args.client_secret, args.token_file)
        print(f"[OK] Autenticazione YouTube completata. Token salvato in {args.token_file}")
        return 0

    ledger_path = args.video_dir / "_published_ledger.json"
    ledger = _load_ledger(ledger_path)
    pending = _discover_queue(args.video_dir, ledger, prioritize=args.prioritize)

    print(f"[QUEUE] Cartella     : {args.video_dir}")
    print(f"[QUEUE] Già caricati : {len(ledger.get('uploaded') or {})}")
    print(f"[QUEUE] In coda      : {len(pending)}")
    print(f"[QUEUE] OAuth secret : {'PRESENTE' if args.client_secret.exists() else 'MANCANTE'} ({args.client_secret})")
    print(f"[QUEUE] OAuth token  : {'PRESENTE' if args.token_file.exists() else 'NON ANCORA CREATO'} ({args.token_file})")

    batch = pending[: max(0, args.max_uploads)]
    if not batch:
        print("[QUEUE] Nessun nuovo video in coda.")
        return 0

    now_utc = dt.datetime.now(dt.timezone.utc)
    for idx, sc in enumerate(batch):
        meta = json.loads(sc.read_text(encoding="utf-8"))
        vpath = Path(meta["video_file"])
        sched = ""
        if args.schedule_every_hours > 0:
            t_pub = now_utc + dt.timedelta(hours=1.0 + idx * args.schedule_every_hours)
            sched = f" | publishAt={t_pub.strftime('%Y-%m-%dT%H:%M:%SZ')}"
        print(f"  {idx + 1}. {meta.get('title')} ({meta.get('language', '?')}, {meta.get('duration_s', 0):.0f}s, mp4={'OK' if vpath.exists() else 'MISSING'}){sched}")

    if not args.publish:
        print("\n[DRY-RUN] Nessun video caricato. Aggiungi --publish per avviare l'upload su YouTube.")
        return 0

    youtube = _get_youtube_service(args.client_secret, args.token_file)
    for idx, sc in enumerate(batch):
        publish_at_iso = None
        if args.schedule_every_hours > 0:
            t_pub = now_utc + dt.timedelta(hours=1.0 + idx * args.schedule_every_hours)
            publish_at_iso = t_pub.strftime("%Y-%m-%dT%H:%M:%SZ")
        rec = _upload_one(
            youtube,
            sc,
            privacy=args.privacy,
            publish_at_iso=publish_at_iso,
            playlist_id=args.playlist_id,
        )
        ledger.setdefault("uploaded", {})[sc.name] = rec
        _save_ledger(ledger_path, ledger)

    print(f"\n[DONE] Caricati {len(batch)} video. Ledger aggiornato in {ledger_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
