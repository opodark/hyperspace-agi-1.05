# SPDX-License-Identifier: Apache-2.0
"""Tool Open WebUI per la ricerca di offerte di lavoro e preparazione dossier assistito.

Usa esclusivamente API/feed pubblici (nessun bot su LinkedIn, nessun aggiramento
anti-bot, nessun invio automatico delle candidature). I report opzionali vengono
scritti solo dentro la cartella condivisa `WEBUI_SHARE_DIR`.
"""

import os
from pathlib import Path

from shared import job_radar
from shared.webui_tool_registry import tool

MAX_LIMIT = 30


def _share_root() -> Path:
    try:
        return Path(os.getenv("WEBUI_SHARE_DIR", "/app/hyperspace_share")).resolve(strict=True)
    except OSError as error:
        raise ValueError(f"Cartella condivisa non disponibile: {error}") from error


def _within(relative: str) -> Path:
    if not isinstance(relative, str) or not relative.strip() or Path(relative).is_absolute():
        raise ValueError("Usa un percorso relativo non vuoto nella cartella condivisa")
    base = _share_root()
    target = (base / relative).resolve()
    if not target.is_relative_to(base):
        raise ValueError("Percorso esterno alla cartella condivisa")
    return target


def _split_csv(raw: str) -> list[str]:
    return [part.strip() for part in (raw or "").split(",") if part.strip()]


@tool(
    description=(
        "Cerca offerte di lavoro su feed pubblici (Arbeitnow, Remotive, board Greenhouse/Lever/Ashby "
        "ed eventuali API Adzuna/Jooble se configurate), calcola il punteggio di compatibilita' dual-track "
        "(SysAdmin/IT L2-L3 e Python/AI Automation) e restituisce i risultati ordinati. "
        "Non usa credenziali LinkedIn e non invia candidature."
    )
)
def cerca_offerte_lavoro(
    query: str = "",
    localita: str = "",
    solo_remoto: bool = False,
    fonti: str = "arbeitnow,remotive",
    board_greenhouse: str = "",
    board_lever: str = "",
    board_ashby: str = "",
    punteggio_minimo: int = 20,
    limite: int = 10,
    cartella_report: str = "",
    sovrascrivi: bool = False,
) -> dict:
    if not 1 <= limite <= MAX_LIMIT:
        raise ValueError(f"limite deve stare tra 1 e {MAX_LIMIT}")
    if not 0 <= punteggio_minimo <= 100:
        raise ValueError("punteggio_minimo deve stare tra 0 e 100")

    offers, meta = job_radar.search_and_rank_jobs(
        query=query,
        location=localita,
        remote_only=solo_remoto,
        sources=_split_csv(fonti) or ["arbeitnow", "remotive"],
        greenhouse_boards=_split_csv(board_greenhouse),
        lever_sites=_split_csv(board_lever),
        ashby_boards=_split_csv(board_ashby),
        min_score=punteggio_minimo,
        limit=limite,
    )

    saved_report = None
    if cartella_report.strip():
        report_dir = _within(cartella_report.strip())
        report_dir.mkdir(parents=True, exist_ok=True)
        digest_path = report_dir / "job_radar_digest.md"
        if digest_path.exists() and not sovrascrivi:
            raise ValueError(f"Esiste gia' {digest_path.name}: passa sovrascrivi=True per aggiornarlo")
        digest_path.write_text(job_radar.render_digest_markdown(offers, meta), encoding="utf-8")
        saved_report = str(digest_path.relative_to(_share_root()))

    compact = [
        {
            "id": o["id"],
            "title": o["title"],
            "company": o["company"],
            "location": o["location"],
            "remote": o["remote"],
            "url": o["url"],
            "source": o["source"],
            "score": o["score"],
            "best_track": o["best_track"],
            "recommended_cv": o["recommended_cv"],
            "matched_keywords": o["matched_keywords"],
        }
        for o in offers
    ]
    return {
        "count": len(compact),
        "fonti": meta,
        "offerte": compact,
        "report_salvato": saved_report,
        "invio_automatico": False,
    }


@tool(
    description=(
        "Prepara una scheda di candidatura assistita per una singola offerta: suggerisce il CV "
        "(IT o EN), genera 4 righe sobrie di accompagnamento senza esporre dettagli interni R&D e "
        "restituisce la checklist per l'invio manuale da parte dell'utente (human_approval_required=True)."
    )
)
def prepara_candidatura_assistita(
    titolo: str,
    azienda: str,
    url_offerta: str,
    descrizione_offerta: str,
    localita: str = "",
    lingua: str = "auto",
    usa_modello_locale: bool = False,
    file_uscita: str = "",
    sovrascrivi: bool = False,
) -> dict:
    if not titolo.strip() or not azienda.strip():
        raise ValueError("titolo e azienda sono obbligatori")
    if lingua not in ("auto", "it", "en"):
        raise ValueError("lingua deve essere 'auto', 'it' o 'en'")

    dossier = job_radar.prepare_application_dossier(
        title=titolo,
        company=azienda,
        url=url_offerta,
        description=descrizione_offerta,
        location=localita,
        language=lingua,
        use_local_llm=usa_modello_locale,
    )

    saved_file = None
    if file_uscita.strip():
        target = _within(file_uscita.strip())
        if target.exists() and not sovrascrivi:
            raise ValueError(f"Esiste gia' {target.name}: passa sovrascrivi=True per sovrascriverlo")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(job_radar.render_dossier_markdown(dossier), encoding="utf-8")
        saved_file = str(target.relative_to(_share_root()))

    dossier["file_salvato"] = saved_file
    return dossier
