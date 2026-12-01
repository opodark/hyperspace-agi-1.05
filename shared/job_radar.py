# SPDX-License-Identifier: Apache-2.0
"""HyperSpace Job Radar: ricerca offerte pubbliche, fit scoring e dossier assistito.

PERIMETRO E INVARIANTI DI SICUREZZA:
- Sola lettura verso le bacheche pubbliche e API ufficiali (Arbeitnow, Remotive,
  Greenhouse, Lever, Ashby; opzionali Adzuna e Jooble via variabili d'ambiente).
- Nessun invio automatico di form o candidature e nessuna automazione su sessioni
  autenticate LinkedIn.
- Arresto immediato (`BLOCKED_CHALLENGE` / `AUTHWALL_MANUAL_OPEN`) davanti a
  login wall, CAPTCHA o challenge anti-bot, senza tentativi di aggiramento.
- I testi generati mantengono un profilo sobrio e non espongono dettagli tecnici
  riservati di R&D interno.
"""

from __future__ import annotations

import hashlib
import html as html_lib
import ipaddress
import json
import os
import re
import socket
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import requests

DEFAULT_TIMEOUT = 12
USER_AGENT = "HyperSpace-JobRadar/1.0 (read-only; +https://os.zerozerocomputer.it)"

_SAFE_SLUG_RE = re.compile(r"^[A-Za-z0-9._-]{1,80}$")

_CHALLENGE_PATTERNS = (
    re.compile(r"cf-turnstile|challenges\.cloudflare\.com/turnstile", re.I),
    re.compile(r"id=[\"']challenge-running[\"']|id=[\"']cf-challenge-running[\"']", re.I),
    re.compile(r"<title>\s*(Just a moment\.\.\.|Attention Required!\s*\|\s*Cloudflare)\s*</title>", re.I),
    re.compile(r"g-recaptcha|hcaptcha\.com/1/api\.js", re.I),
)

_HIDDEN_STYLE_RE = re.compile(
    r"(display\s*:\s*none|visibility\s*:\s*hidden|opacity\s*:\s*0(?![.0-9])|font-size\s*:\s*0)",
    re.I,
)

TRACK_KEYWORDS: dict[str, dict[str, int]] = {
    "sysadmin_it_support": {
        "system administrator": 14,
        "sistemista": 14,
        "sysadmin": 12,
        "it manager": 12,
        "help desk": 12,
        "helpdesk": 12,
        "service desk": 10,
        "field engineer": 12,
        "field technical": 12,
        "supporto l2": 12,
        "l2/l3": 12,
        "l1/l2": 10,
        "windows server": 10,
        "active directory": 10,
        "microsoft 365": 9,
        "office 365": 8,
        "vmware": 10,
        "vsphere": 10,
        "linux": 8,
        "firewall": 8,
        "vpn": 7,
        "networking": 8,
        "disaster recovery": 10,
        "backup": 6,
        "cybersecurity": 8,
        "glpi": 8,
        "rollout": 8,
        "endpoint": 7,
    },
    "ai_automation": {
        "python": 12,
        "automation": 11,
        "automazione": 11,
        "ai engineer": 14,
        "llm": 12,
        "multi-agent": 13,
        "agentic": 13,
        "mcp": 10,
        "docker": 9,
        "rest api": 8,
        "fastapi": 9,
        "django": 8,
        "bash": 7,
        "ci/cd": 7,
        "devops": 8,
        "observability": 7,
        "on-premise": 10,
        "backend": 7,
        "iot": 7,
        "lorawan": 8,
    },
}

_LOCAL_BOOSTS: tuple[tuple[str, int], ...] = (
    ("verbania", 18),
    ("vignone", 18),
    ("novara", 15),
    ("varese", 15),
    ("milano", 14),
    ("milan", 14),
    ("ticino", 16),
    ("lugano", 16),
    ("bellinzona", 16),
    ("chiasso", 16),
    ("locarno", 16),
    ("piemonte", 12),
    ("lombardia", 12),
    ("switzerland", 10),
    ("svizzera", 10),
    ("italy", 10),
    ("italia", 10),
    ("remote", 10),
    ("remoto", 10),
    ("europe", 8),
    ("anywhere", 8),
)

_GEO_PENALTIES: tuple[tuple[str, int], ...] = (
    ("us only", 35),
    ("u.s. only", 35),
    ("united states only", 35),
    ("must reside in the us", 35),
    ("must be located in the united states", 35),
    ("us citizenship", 35),
)

_ITALIAN_MARKERS = (
    "candidati",
    "ricerchiamo",
    "sede di lavoro",
    "esperienza",
    "requisiti",
    "sistemista",
    "supporto tecnico",
    "assistenza",
    "milano",
    "italia",
    "remoto",
    "competenze",
)


class _SafeTextHTMLParser(HTMLParser):
    """Estrae testo visibile scartando blocchi nascosti e script/style/iframe."""

    _SKIP_TAGS = {"script", "style", "noscript", "iframe", "svg", "template"}
    _BLOCK_TAGS = {"p", "div", "li", "br", "h1", "h2", "h3", "h4", "tr", "section", "article"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._skip_depth = 0
        self._parts: list[str] = []
        self.title = ""
        self._in_title = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        if t == "title" and self._skip_depth == 0:
            self._in_title = True
        is_hidden = (
            "hidden" in attr_map
            or attr_map.get("aria-hidden", "").lower() == "true"
            or bool(_HIDDEN_STYLE_RE.search(attr_map.get("style", "")))
        )
        if self._skip_depth > 0 or t in self._SKIP_TAGS or is_hidden:
            self._skip_depth += 1
            return
        if t in self._BLOCK_TAGS:
            self._parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t == "title":
            self._in_title = False
        if self._skip_depth > 0:
            self._skip_depth -= 1
            return
        if t in self._BLOCK_TAGS:
            self._parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self._skip_depth > 0:
            return
        if self._in_title:
            self.title += data
        else:
            self._parts.append(data)


def clean_job_html(raw_html: str, max_chars: int = 6000) -> str:
    """Rimuove HTML, script e nodi nascosti restituendo testo normalizzato."""
    if not raw_html:
        return ""
    parser = _SafeTextHTMLParser()
    parser.feed(html_lib.unescape(raw_html))
    parser.close()
    text = re.sub(r"[ \t\r\f\v]+", " ", "".join(parser._parts))
    text = re.sub(r"\n\s*\n+", "\n", text).strip()
    return text[:max_chars]


def detect_job_page_block(status_code: int, final_url: str, html: str) -> dict[str, str] | None:
    """Rileva authwall LinkedIn o challenge anti-bot e si ferma immediatamente."""
    low_url = (final_url or "").lower()
    if (
        "linkedin.com/authwall" in low_url
        or "linkedin.com/uas/login" in low_url
        or status_code == 999
    ):
        return {
            "status": "AUTHWALL_MANUAL_OPEN",
            "reason": (
                "Pagina protetta da login wall: aprila nel browser personale "
                "oppure incolla il testo dell'annuncio."
            ),
        }

    sample = (html or "")[:25000]
    for pat in _CHALLENGE_PATTERNS:
        m = pat.search(sample)
        if m and (status_code in (401, 403, 429, 503) or "Just a moment..." in sample):
            return {
                "status": "BLOCKED_CHALLENGE",
                "reason": (
                    f"Rilevato blocco/challenge anti-bot (HTTP {status_code}): "
                    "nessun tentativo di aggiramento effettuato."
                ),
            }
    if status_code in (401, 403, 429, 503):
        return {
            "status": "BLOCKED_CHALLENGE",
            "reason": (
                f"Accesso negato o limitato dal server remoto (HTTP {status_code}): "
                "nessun tentativo di aggiramento effettuato."
            ),
        }
    return None


def _validate_public_http_url(url: str) -> str:
    parsed = urlparse((url or "").strip())
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("URL non valido: sono consentiti solo indirizzi http/https pubblici")
    host = (parsed.hostname or "").strip().lower()
    if not host or host in ("localhost", "localhost.localdomain"):
        raise ValueError("Host locale non consentito")
    try:
        ip_obj = ipaddress.ip_address(host)
        if ip_obj.is_private or ip_obj.is_loopback or ip_obj.is_link_local or ip_obj.is_reserved:
            raise ValueError("Indirizzo IP privato o locale non consentito")
    except ValueError as exc:
        if "non consentito" in str(exc):
            raise
        try:
            infos = socket.getaddrinfo(host, None)
            for info in infos:
                addr = info[4][0].split("%")[0]
                ip_obj = ipaddress.ip_address(addr)
                if ip_obj.is_private or ip_obj.is_loopback or ip_obj.is_link_local or ip_obj.is_reserved:
                    raise ValueError("Host risolto su rete privata o locale non consentita")
        except socket.gaierror:
            pass
    return parsed.geturl()


def _http_client(session: Any = None):
    return session if session is not None else requests


def _make_offer_id(source: str, raw_id: str, url: str) -> str:
    seed = f"{source}:{raw_id}:{url}".encode("utf-8", errors="replace")
    return hashlib.sha256(seed).hexdigest()[:16]


def _matches_query(offer: dict[str, Any], query: str) -> bool:
    tokens = [t.lower() for t in re.split(r"[\s,;]+", query or "") if len(t) >= 2]
    if not tokens:
        return True
    haystack = " ".join(
        [
            offer.get("title", ""),
            offer.get("company", ""),
            offer.get("location", ""),
            " ".join(offer.get("tags") or []),
            offer.get("description", ""),
        ]
    ).lower()
    return any(tok in haystack for tok in tokens)


def _normalize_offer(
    *,
    source: str,
    raw_id: str,
    title: str,
    company: str,
    location: str,
    remote: bool,
    url: str,
    published_at: str = "",
    tags: list[str] | None = None,
    description: str = "",
) -> dict[str, Any]:
    clean_tags = [str(t).strip() for t in (tags or []) if str(t).strip()][:15]
    return {
        "id": _make_offer_id(source, raw_id, url),
        "source": source,
        "title": str(title or "").strip(),
        "company": str(company or "").strip(),
        "location": str(location or "").strip(),
        "remote": bool(remote),
        "url": str(url or "").strip(),
        "published_at": str(published_at or "").strip(),
        "tags": clean_tags,
        "description": str(description or "").strip()[:6000],
    }


def fetch_arbeitnow(
    query: str = "",
    remote_only: bool = False,
    limit: int = 25,
    session: Any = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Interroga l'API pubblica di Arbeitnow (EU / Remote / Tech)."""
    client = _http_client(session)
    try:
        resp = client.get(
            "https://www.arbeitnow.com/api/job-board-api",
            headers={"User-Agent": USER_AGENT},
            timeout=DEFAULT_TIMEOUT,
        )
        resp.raise_for_status()
        payload = resp.json()
    except Exception as exc:
        return [], {"source": "arbeitnow", "status": "error", "error": str(exc)}

    offers: list[dict[str, Any]] = []
    for row in payload.get("data", []):
        if remote_only and not row.get("remote"):
            continue
        desc = clean_job_html(row.get("description", ""), max_chars=4000)
        offer = _normalize_offer(
            source="arbeitnow",
            raw_id=str(row.get("slug", "")),
            title=row.get("title", ""),
            company=row.get("company_name", ""),
            location=row.get("location", ""),
            remote=bool(row.get("remote", False)),
            url=row.get("url", ""),
            published_at=str(row.get("created_at", "")),
            tags=list(row.get("tags") or []),
            description=desc,
        )
        if _matches_query(offer, query):
            offers.append(offer)
        if len(offers) >= limit:
            break
    return offers, {"source": "arbeitnow", "status": "ok", "count": len(offers)}


def fetch_remotive(
    query: str = "",
    limit: int = 25,
    session: Any = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Interroga l'API pubblica di Remotive (posizioni remote tech/IT)."""
    client = _http_client(session)
    params = {}
    clean_q = (query or "").strip()
    if clean_q and " " not in clean_q:
        params["search"] = clean_q
    try:
        resp = client.get(
            "https://remotive.com/api/remote-jobs",
            params=params,
            headers={"User-Agent": USER_AGENT},
            timeout=DEFAULT_TIMEOUT,
        )
        resp.raise_for_status()
        payload = resp.json()
    except Exception as exc:
        return [], {"source": "remotive", "status": "error", "error": str(exc)}

    offers: list[dict[str, Any]] = []
    for row in payload.get("jobs", []):
        desc = clean_job_html(row.get("description", ""), max_chars=4000)
        loc = row.get("candidate_required_location") or "Remote"
        offer = _normalize_offer(
            source="remotive",
            raw_id=str(row.get("id", "")),
            title=row.get("title", ""),
            company=row.get("company_name", ""),
            location=loc,
            remote=True,
            url=row.get("url", ""),
            published_at=row.get("publication_date", ""),
            tags=list(row.get("tags") or []),
            description=desc,
        )
        if _matches_query(offer, query):
            offers.append(offer)
        if len(offers) >= limit:
            break
    return offers, {"source": "remotive", "status": "ok", "count": len(offers)}


def fetch_greenhouse_board(
    board_token: str,
    query: str = "",
    limit: int = 25,
    session: Any = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Legge il feed JSON pubblico di un board Greenhouse."""
    token = (board_token or "").strip()
    if not _SAFE_SLUG_RE.fullmatch(token):
        return [], {"source": f"greenhouse:{token}", "status": "error", "error": "board_token non valido"}
    client = _http_client(session)
    try:
        resp = client.get(
            f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs",
            params={"content": "true"},
            headers={"User-Agent": USER_AGENT},
            timeout=DEFAULT_TIMEOUT,
        )
        resp.raise_for_status()
        payload = resp.json()
    except Exception as exc:
        return [], {"source": f"greenhouse:{token}", "status": "error", "error": str(exc)}

    offers: list[dict[str, Any]] = []
    for row in payload.get("jobs", []):
        loc = (row.get("location") or {}).get("name", "")
        desc = clean_job_html(row.get("content", ""), max_chars=4000)
        offer = _normalize_offer(
            source=f"greenhouse:{token}",
            raw_id=str(row.get("id", "")),
            title=row.get("title", ""),
            company=token,
            location=loc,
            remote="remote" in loc.lower() or "remoto" in loc.lower(),
            url=row.get("absolute_url", ""),
            published_at=row.get("updated_at", ""),
            tags=[],
            description=desc,
        )
        if _matches_query(offer, query):
            offers.append(offer)
        if len(offers) >= limit:
            break
    return offers, {"source": f"greenhouse:{token}", "status": "ok", "count": len(offers)}


def fetch_lever_board(
    site: str,
    query: str = "",
    limit: int = 25,
    session: Any = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Legge il feed JSON pubblico di un board Lever."""
    slug = (site or "").strip()
    if not _SAFE_SLUG_RE.fullmatch(slug):
        return [], {"source": f"lever:{slug}", "status": "error", "error": "site Lever non valido"}
    client = _http_client(session)
    try:
        resp = client.get(
            f"https://api.lever.co/v0/postings/{slug}",
            params={"mode": "json"},
            headers={"User-Agent": USER_AGENT},
            timeout=DEFAULT_TIMEOUT,
        )
        resp.raise_for_status()
        rows = resp.json()
    except Exception as exc:
        return [], {"source": f"lever:{slug}", "status": "error", "error": str(exc)}

    offers: list[dict[str, Any]] = []
    for row in rows if isinstance(rows, list) else []:
        cats = row.get("categories") or {}
        loc = cats.get("location", "")
        desc = clean_job_html(row.get("description", ""), max_chars=4000) or row.get("descriptionPlain", "")
        offer = _normalize_offer(
            source=f"lever:{slug}",
            raw_id=str(row.get("id", "")),
            title=row.get("text", ""),
            company=slug,
            location=loc,
            remote="remote" in loc.lower() or row.get("workplaceType") == "remote",
            url=row.get("hostedUrl", ""),
            published_at=str(row.get("createdAt", "")),
            tags=[t for t in (cats.get("team"), cats.get("department")) if t],
            description=desc,
        )
        if _matches_query(offer, query):
            offers.append(offer)
        if len(offers) >= limit:
            break
    return offers, {"source": f"lever:{slug}", "status": "ok", "count": len(offers)}


def fetch_ashby_board(
    board_name: str,
    query: str = "",
    limit: int = 25,
    session: Any = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Legge il feed JSON pubblico di un board Ashby."""
    slug = (board_name or "").strip()
    if not _SAFE_SLUG_RE.fullmatch(slug):
        return [], {"source": f"ashby:{slug}", "status": "error", "error": "board Ashby non valido"}
    client = _http_client(session)
    try:
        resp = client.get(
            f"https://api.ashbyhq.com/posting-api/job-board/{slug}",
            headers={"User-Agent": USER_AGENT},
            timeout=DEFAULT_TIMEOUT,
        )
        resp.raise_for_status()
        payload = resp.json()
    except Exception as exc:
        return [], {"source": f"ashby:{slug}", "status": "error", "error": str(exc)}

    offers: list[dict[str, Any]] = []
    for row in payload.get("jobs", []):
        loc = row.get("location", "")
        desc = clean_job_html(row.get("descriptionHtml", ""), max_chars=4000) or row.get("descriptionPlain", "")
        offer = _normalize_offer(
            source=f"ashby:{slug}",
            raw_id=str(row.get("id", "")),
            title=row.get("title", ""),
            company=slug,
            location=loc,
            remote=bool(row.get("isRemote", False)),
            url=row.get("jobUrl", "") or row.get("applyUrl", ""),
            published_at=row.get("publishedAt", ""),
            tags=[t for t in (row.get("department"), row.get("team")) if t],
            description=desc,
        )
        if _matches_query(offer, query):
            offers.append(offer)
        if len(offers) >= limit:
            break
    return offers, {"source": f"ashby:{slug}", "status": "ok", "count": len(offers)}


def fetch_adzuna(
    query: str,
    location: str = "",
    country: str = "it",
    limit: int = 20,
    session: Any = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Interroga l'API ufficiale Adzuna se ADZUNA_APP_ID e ADZUNA_APP_KEY sono configurate."""
    app_id = os.getenv("ADZUNA_APP_ID", "").strip()
    app_key = os.getenv("ADZUNA_APP_KEY", "").strip()
    c = re.sub(r"[^a-z]", "", (country or "it").lower()) or "it"
    if not app_id or not app_key:
        return [], {
            "source": f"adzuna:{c}",
            "status": "skipped_unconfigured",
            "hint": "Imposta ADZUNA_APP_ID e ADZUNA_APP_KEY per interrogare Adzuna IT/CH",
        }
    client = _http_client(session)
    params: dict[str, Any] = {
        "app_id": app_id,
        "app_key": app_key,
        "results_per_page": min(max(1, limit), 50),
        "what": query or "system administrator python",
    }
    if location:
        params["where"] = location
    try:
        resp = client.get(
            f"https://api.adzuna.com/v1/api/jobs/{c}/search/1",
            params=params,
            headers={"User-Agent": USER_AGENT},
            timeout=DEFAULT_TIMEOUT,
        )
        resp.raise_for_status()
        payload = resp.json()
    except Exception as exc:
        return [], {"source": f"adzuna:{c}", "status": "error", "error": str(exc)}

    offers: list[dict[str, Any]] = []
    for row in payload.get("results", []):
        loc = (row.get("location") or {}).get("display_name", "")
        comp = (row.get("company") or {}).get("display_name", "")
        desc = clean_job_html(row.get("description", ""), max_chars=4000)
        offers.append(
            _normalize_offer(
                source=f"adzuna:{c}",
                raw_id=str(row.get("id", "")),
                title=row.get("title", ""),
                company=comp,
                location=loc,
                remote="remote" in loc.lower() or "remoto" in desc.lower(),
                url=row.get("redirect_url", ""),
                published_at=row.get("created", ""),
                tags=[(row.get("category") or {}).get("label", "")],
                description=desc,
            )
        )
    return offers, {"source": f"adzuna:{c}", "status": "ok", "count": len(offers)}


def fetch_jooble(
    query: str,
    location: str = "",
    host: str = "it.jooble.org",
    limit: int = 20,
    session: Any = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Interroga l'API ufficiale Jooble se JOOBLE_API_KEY e' configurata."""
    api_key = os.getenv("JOOBLE_API_KEY", "").strip()
    safe_host = re.sub(r"[^a-z0-9.-]", "", (host or "it.jooble.org").lower()) or "it.jooble.org"
    if not api_key:
        return [], {
            "source": f"jooble:{safe_host}",
            "status": "skipped_unconfigured",
            "hint": "Imposta JOOBLE_API_KEY per interrogare Jooble IT/CH",
        }
    client = _http_client(session)
    try:
        resp = client.post(
            f"https://{safe_host}/api/{api_key}",
            json={"keywords": query or "system administrator python", "location": location or ""},
            headers={"User-Agent": USER_AGENT},
            timeout=DEFAULT_TIMEOUT,
        )
        resp.raise_for_status()
        payload = resp.json()
    except Exception as exc:
        return [], {"source": f"jooble:{safe_host}", "status": "error", "error": str(exc)}

    offers: list[dict[str, Any]] = []
    for row in (payload.get("jobs") or [])[:limit]:
        loc = row.get("location", "")
        desc = clean_job_html(row.get("snippet", ""), max_chars=4000)
        offers.append(
            _normalize_offer(
                source=f"jooble:{safe_host}",
                raw_id=str(row.get("id", "")),
                title=row.get("title", ""),
                company=row.get("company", ""),
                location=loc,
                remote="remote" in loc.lower() or "remoto" in loc.lower(),
                url=row.get("link", ""),
                published_at=row.get("updated", ""),
                tags=[],
                description=desc,
            )
        )
    return offers, {"source": f"jooble:{safe_host}", "status": "ok", "count": len(offers)}


def inspect_public_job_url(url: str, session: Any = None) -> dict[str, Any]:
    """Legge una singola pagina annuncio pubblica, fermandosi davanti a blocchi anti-bot."""
    safe_url = _validate_public_http_url(url)
    client = _http_client(session)
    try:
        resp = client.get(
            safe_url,
            headers={"User-Agent": USER_AGENT},
            timeout=DEFAULT_TIMEOUT,
            allow_redirects=True,
        )
    except Exception as exc:
        return {"status": "ERROR", "url": safe_url, "reason": str(exc)}

    final_url = getattr(resp, "url", safe_url) or safe_url
    raw_html = getattr(resp, "text", "") or ""
    blocked = detect_job_page_block(resp.status_code, final_url, raw_html)
    if blocked is not None:
        return {"status": blocked["status"], "url": final_url, "reason": blocked["reason"]}

    parser = _SafeTextHTMLParser()
    parser.feed(html_lib.unescape(raw_html))
    parser.close()
    title = re.sub(r"\s+", " ", parser.title).strip()
    text = clean_job_html(raw_html, max_chars=6000)
    return {
        "status": "OK",
        "url": final_url,
        "title": title,
        "text": text,
    }


def score_offer(offer: dict[str, Any]) -> dict[str, Any]:
    """Valuta la compatibilita' dual-track (SysAdmin/IT L2-L3 vs AI/Python Automation)."""
    title_low = (offer.get("title") or "").lower()
    loc_low = (offer.get("location") or "").lower()
    desc_low = (offer.get("description") or "").lower()
    tags_low = " ".join(offer.get("tags") or []).lower()
    full_text = f"{title_low}\n{tags_low}\n{desc_low}"

    track_scores: dict[str, int] = {}
    matched: list[str] = []

    for track, weights in TRACK_KEYWORDS.items():
        t_score = 0
        for kw, weight in weights.items():
            if kw in full_text:
                bonus = 4 if kw in title_low else 0
                t_score += weight + bonus
                if kw not in matched:
                    matched.append(kw)
        track_scores[track] = t_score

    best_track = max(track_scores, key=track_scores.get)
    raw_skill_score = track_scores[best_track] + int(0.35 * min(track_scores.values()))

    location_fit = []
    loc_score = 0
    loc_haystack = f"{loc_low} {title_low}"
    for geo, boost in _LOCAL_BOOSTS:
        if geo in loc_haystack or (geo in ("remote", "remoto") and offer.get("remote")):
            loc_score = max(loc_score, boost)
            if geo not in location_fit:
                location_fit.append(geo)

    penalties: list[str] = []
    penalty_val = 0
    geo_check_text = f"{loc_low}\n{desc_low[:1800]}"
    for pat, pen in _GEO_PENALTIES:
        if pat in geo_check_text:
            penalty_val += pen
            penalties.append(pat)

    total = max(0, min(100, raw_skill_score + loc_score - penalty_val))

    it_hits = sum(1 for m in _ITALIAN_MARKERS if m in f"{title_low} {loc_low} {desc_low[:1500]}")
    recommended_cv = "CV_IT" if it_hits >= 2 else "CV_EN"

    enriched = dict(offer)
    enriched.update(
        {
            "score": total,
            "best_track": best_track,
            "track_scores": track_scores,
            "recommended_cv": recommended_cv,
            "matched_keywords": matched[:12],
            "location_fit": location_fit[:5],
            "penalties": penalties,
        }
    )
    return enriched


def search_and_rank_jobs(
    *,
    query: str = "",
    location: str = "",
    remote_only: bool = False,
    sources: list[str] | None = None,
    greenhouse_boards: list[str] | None = None,
    lever_sites: list[str] | None = None,
    ashby_boards: list[str] | None = None,
    min_score: int = 20,
    limit: int = 15,
    session: Any = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Aggrega offerte pubbliche da più fonti, deduplica e ordina per score."""
    chosen = [s.strip().lower() for s in (sources or ["arbeitnow", "remotive"]) if s.strip()]
    collected: list[dict[str, Any]] = []
    meta_list: list[dict[str, Any]] = []

    if "arbeitnow" in chosen:
        items, meta = fetch_arbeitnow(query=query, remote_only=remote_only, limit=max(limit * 3, 30), session=session)
        collected.extend(items)
        meta_list.append(meta)
    if "remotive" in chosen:
        items, meta = fetch_remotive(query=query, limit=max(limit * 3, 30), session=session)
        collected.extend(items)
        meta_list.append(meta)
    if "adzuna" in chosen:
        for country in ("it", "ch"):
            items, meta = fetch_adzuna(query=query, location=location, country=country, limit=limit, session=session)
            collected.extend(items)
            meta_list.append(meta)
    if "jooble" in chosen:
        for host in ("it.jooble.org", "ch.jooble.org"):
            items, meta = fetch_jooble(query=query, location=location, host=host, limit=limit, session=session)
            collected.extend(items)
            meta_list.append(meta)

    for board in greenhouse_boards or []:
        items, meta = fetch_greenhouse_board(board, query=query, limit=limit, session=session)
        collected.extend(items)
        meta_list.append(meta)
    for site in lever_sites or []:
        items, meta = fetch_lever_board(site, query=query, limit=limit, session=session)
        collected.extend(items)
        meta_list.append(meta)
    for board in ashby_boards or []:
        items, meta = fetch_ashby_board(board, query=query, limit=limit, session=session)
        collected.extend(items)
        meta_list.append(meta)

    seen_urls: set[str] = set()
    scored: list[dict[str, Any]] = []
    loc_tokens = [t.lower() for t in re.split(r"[\s,;]+", location or "") if len(t) >= 2]
    for item in collected:
        key = item.get("url") or item.get("id")
        if key in seen_urls:
            continue
        seen_urls.add(key)
        if remote_only and not item.get("remote"):
            continue
        if loc_tokens:
            loc_str = f"{item.get('location', '')} {item.get('title', '')}".lower()
            if not any(tok in loc_str for tok in loc_tokens) and not item.get("remote"):
                continue
        ranked = score_offer(item)
        if ranked["score"] >= min_score:
            scored.append(ranked)

    scored.sort(key=lambda x: x["score"], reverse=True)
    return scored[:limit], meta_list


def _deterministic_cover_note(scored_offer: dict[str, Any], language: str) -> str:
    title = scored_offer.get("title") or "the open role"
    company = scored_offer.get("company") or "your team"
    track = scored_offer.get("best_track", "sysadmin_it_support")
    kws = ", ".join(scored_offer.get("matched_keywords", [])[:4])

    if language == "it":
        if track == "ai_automation":
            focus = (
                "sviluppo Python, automazione su Docker/API REST e integrazione di workflow AI in ambienti controllati"
            )
        else:
            focus = (
                "amministrazione sistemi Windows Server/Linux, supporto enterprise L2/L3, networking, VMware e Microsoft 365"
            )
        kw_note = f" (con esperienza diretta su {kws})" if kws else ""
        return (
            f"Buongiorno,\n"
            f"mi candido per la posizione di {title} presso {company}. "
            f"Ho oltre 20 anni di esperienza sul campo tra {focus}{kw_note}, "
            f"maturata in contesti aziendali strutturati (S&P Global Italy, Pernod Ricard Italia, N&C/ASL) e consulenza IT.\n"
            f"Allego il curriculum aggiornato e resto disponibile per un breve colloquio conoscitivo.\n"
            f"Cordiali saluti, Alberto Marinoni"
        )

    if track == "ai_automation":
        focus = (
            "Python automation, Docker-based services, REST APIs, and integrating AI workflows into real infrastructure"
        )
    else:
        focus = (
            "Windows Server/Linux administration, enterprise L2/L3 support, networking, VMware vSphere, and Microsoft 365"
        )
    kw_note = f" (including hands-on work with {kws})" if kws else ""
    return (
        f"Hello,\n"
        f"I am applying for the {title} role at {company}. "
        f"I bring 20+ years of practical experience across {focus}{kw_note}, "
        f"backed by enterprise field roles (S&P Global Italy, Pernod Ricard Italia) and end-to-end IT consulting.\n"
        f"Please find my CV attached; I would welcome a brief conversation to discuss how I can contribute.\n"
        f"Best regards, Alberto Marinoni"
    )


def _draft_cover_note_ollama(scored_offer: dict[str, Any], language: str) -> str | None:
    ollama_url = (os.getenv("OLLAMA_URL") or "").strip()
    model = (os.getenv("JOB_RADAR_MODEL") or os.getenv("FORGE_MODEL") or "").strip()
    if not ollama_url or not model:
        return None
    lang_label = "Italian" if language == "it" else "English"
    sys_prompt = (
        f"Write a concise, direct 4-line job application note in {lang_label} for Alberto Marinoni. "
        "Facts allowed ONLY: 20+ years IT infrastructure (Windows Server, Active Directory, Linux, VMware, M365, "
        "networking, GLPI, disaster recovery), enterprise roles at S&P Global Italy (IT Manager) and Pernod Ricard "
        "Italia (L2/L3 Field Technical Engineer), Python/Docker automation and local AI integration. "
        "NEVER mention internal startup codenames, GPU specs, benchmark scores, or side R&D projects. "
        "No hype, no buzzwords, plain human tone."
    )
    user_prompt = (
        f"Role: {scored_offer.get('title')}\nCompany: {scored_offer.get('company')}\n"
        f"Matched skills: {', '.join(scored_offer.get('matched_keywords', []))}\n"
        f"Excerpt: {(scored_offer.get('description') or '')[:1200]}"
    )
    try:
        resp = requests.post(
            f"{ollama_url.rstrip('/')}/api/chat",
            json={
                "model": model,
                "stream": False,
                "messages": [
                    {"role": "system", "content": sys_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "options": {"temperature": 0.2, "num_predict": 240},
            },
            timeout=25,
        )
        resp.raise_for_status()
        content = (resp.json().get("message") or {}).get("content", "").strip()
        if content and len(content) >= 40:
            return content
    except Exception:
        return None
    return None


def prepare_application_dossier(
    *,
    title: str,
    company: str,
    url: str,
    description: str,
    location: str = "",
    language: str = "auto",
    use_local_llm: bool = False,
) -> dict[str, Any]:
    """Prepara scheda di candidatura assistita: MAI invio automatico."""
    base = _normalize_offer(
        source="manual",
        raw_id=url or title,
        title=title,
        company=company,
        location=location,
        remote="remote" in (location or "").lower() or "remoto" in (location or "").lower(),
        url=url,
        description=description,
    )
    scored = score_offer(base)
    if language in ("it", "en"):
        chosen_lang = language
        cv_file = "CV_Alberto_Marinoni_IT.pdf" if language == "it" else "CV_Alberto_Marinoni_EN.pdf"
    else:
        chosen_lang = "it" if scored["recommended_cv"] == "CV_IT" else "en"
        cv_file = "CV_Alberto_Marinoni_IT.pdf" if chosen_lang == "it" else "CV_Alberto_Marinoni_EN.pdf"

    note = _draft_cover_note_ollama(scored, chosen_lang) if use_local_llm else None
    note_source = "local_llm" if note else "deterministic"
    if not note:
        note = _deterministic_cover_note(scored, chosen_lang)

    return {
        "human_approval_required": True,
        "auto_submitted": False,
        "title": scored["title"],
        "company": scored["company"],
        "location": scored["location"],
        "url": scored["url"],
        "score": scored["score"],
        "best_track": scored["best_track"],
        "recommended_cv": cv_file,
        "language": chosen_lang,
        "matched_keywords": scored["matched_keywords"],
        "penalties": scored["penalties"],
        "cover_note": note,
        "note_source": note_source,
        "checklist": [
            f"Apri manualmente l'offerta nel tuo browser: {scored['url'] or '(URL da inserire)'}",
            f"Allega il file: {cv_file}",
            "Rileggi e personalizza eventualmente le 4 righe di accompagnamento prima di inviare.",
        ],
    }


def render_dossier_markdown(dossier: dict[str, Any]) -> str:
    lines = [
        f"# Dossier Candidatura (Approvazione Umana Obbligatoria)",
        "",
        f"- **Ruolo:** {dossier.get('title')}",
        f"- **Azienda:** {dossier.get('company')}",
        f"- **Localita:** {dossier.get('location') or 'n/d'}",
        f"- **URL:** {dossier.get('url') or 'n/d'}",
        f"- **Fit Score:** {dossier.get('score')}/100 (`{dossier.get('best_track')}`)",
        f"- **CV Consigliato:** `{dossier.get('recommended_cv')}`",
        f"- **Keyword riconosciute:** {', '.join(dossier.get('matched_keywords') or []) or 'nessuna'}",
        f"- **Invio automatico:** NO (`human_approval_required=True`)",
        "",
        "## Nota di accompagnamento pronta",
        "",
        "```text",
        dossier.get("cover_note", ""),
        "```",
        "",
        "## Checklist di invio manuale",
        "",
    ]
    for step in dossier.get("checklist") or []:
        lines.append(f"- [ ] {step}")
    return "\n".join(lines) + "\n"


def render_digest_markdown(offers: list[dict[str, Any]], meta: list[dict[str, Any]]) -> str:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    lines = [
        f"# Job Radar Digest ({now})",
        "",
        "## Stato Fonti",
        "",
    ]
    for m in meta:
        lines.append(f"- **{m.get('source')}**: `{m.get('status')}`" + (f" ({m.get('count')} trovate)" if "count" in m else ""))
    lines.extend(["", f"## Top Offerte Selezionate ({len(offers)})", ""])
    if not offers:
        lines.append("_Nessuna offerta sopra la soglia richiesta._")
    for idx, item in enumerate(offers, 1):
        kws = ", ".join(item.get("matched_keywords") or [])
        lines.extend(
            [
                f"### {idx}. {item.get('title')} — {item.get('company')} (`{item.get('score')}/100`)",
                f"- **Fonte:** `{item.get('source')}` · **Localita:** {item.get('location') or 'n/d'} · **CV:** `{item.get('recommended_cv')}`",
                f"- **Link:** {item.get('url')}",
                f"- **Match:** {kws or 'n/d'}",
                "",
            ]
        )
    return "\n".join(lines)


class SeenJobsStore:
    """Archivio locale JSONL per evitare duplicati tra run successive."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)

    def load_ids(self) -> set[str]:
        if not self.path.is_file():
            return set()
        ids: set[str] = set()
        for line in self.path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                ids.add(str(json.loads(line).get("id", "")))
            except ValueError:
                continue
        return {i for i in ids if i}

    def record_offers(self, offers: list[dict[str, Any]]) -> int:
        existing = self.load_ids()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        added = 0
        with self.path.open("a", encoding="utf-8") as handle:
            for item in offers:
                oid = str(item.get("id", ""))
                if not oid or oid in existing:
                    continue
                existing.add(oid)
                row = {
                    "id": oid,
                    "title": item.get("title", ""),
                    "company": item.get("company", ""),
                    "url": item.get("url", ""),
                    "score": item.get("score", 0),
                    "recorded_at": now,
                }
                handle.write(json.dumps(row, ensure_ascii=False) + "\n")
                added += 1
        return added
