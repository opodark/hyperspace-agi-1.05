#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Diagnostica e radar offerte di lavoro per HyperSpace (sola lettura di default).

PERIMETRO E SICUREZZA:
- Di default interroga API pubbliche in sola lettura (Arbeitnow, Remotive, board
  ATS pubblici ed eventuali Adzuna/Jooble se configurate via env) senza scrivere file.
- Per salvare il digest Markdown, i dossier e lo storico `seen_jobs.jsonl` e'
  necessaria l'opzione esplicita `--save-dir`.
- NON automatizza login LinkedIn, NON aggira CAPTCHA/Turnstile (`BLOCKED_CHALLENGE`
  / `AUTHWALL_MANUAL_OPEN`, exit code 3) e NON invia mai candidature automatiche.

Esempi d'uso:
  .venv/bin/python scripts/diagnostics/job_radar.py --preset dual --min-score 20 --limit 10
  .venv/bin/python scripts/diagnostics/job_radar.py --query "system administrator" --location "Milano" --sources arbeitnow,adzuna
  .venv/bin/python scripts/diagnostics/job_radar.py --inspect-url https://example.com/jobs/123
  .venv/bin/python scripts/diagnostics/job_radar.py --preset dual --save-dir /Users/opo/Downloads/Kit_Carriera_Alberto_Marinoni_2026/offerte_radar
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from shared import job_radar  # noqa: E402


def _split_csv(raw: str) -> list[str]:
    return [part.strip() for part in (raw or "").split(",") if part.strip()]


def _run_dual_preset(args: argparse.Namespace) -> tuple[list[dict], list[dict]]:
    queries = [
        "system administrator linux windows server helpdesk support",
        "python automation docker llm devops backend",
    ]
    all_offers: list[dict] = []
    all_meta: list[dict] = []
    seen: set[str] = set()
    sources = _split_csv(args.sources) or ["arbeitnow", "remotive", "adzuna", "jooble"]
    for q in queries:
        offers, meta = job_radar.search_and_rank_jobs(
            query=q,
            location=args.location,
            remote_only=args.remote_only,
            sources=sources,
            greenhouse_boards=_split_csv(args.greenhouse),
            lever_sites=_split_csv(args.lever),
            ashby_boards=_split_csv(args.ashby),
            min_score=args.min_score,
            limit=max(args.limit * 2, 20),
        )
        all_meta.extend(meta)
        for item in offers:
            key = item.get("url") or item.get("id")
            if key in seen:
                continue
            seen.add(key)
            all_offers.append(item)
    all_offers.sort(key=lambda x: x["score"], reverse=True)
    return all_offers[: args.limit], all_meta


def _print_table(offers: list[dict], meta: list[dict]) -> None:
    print("Fonti:")
    for m in meta:
        extra = f" ({m['count']})" if "count" in m else (f" — {m.get('hint') or m.get('error', '')}" if m.get("status") != "ok" else "")
        print(f"  - {m.get('source')}: {m.get('status')}{extra}")
    print(f"\nOfferte trovate: {len(offers)}")
    for idx, item in enumerate(offers, 1):
        kws = ", ".join(item.get("matched_keywords") or [])
        print(
            f"{idx:2d}. [{item['score']:3d}/100] [{item['recommended_cv']}] "
            f"{item['title']} — {item['company']} ({item['location'] or 'n/d'})\n"
            f"    Fonte: {item['source']} | Match: {kws or '-'}\n"
            f"    URL:   {item['url']}"
        )


def _save_bundle(save_dir: Path, offers: list[dict], meta: list[dict], top_dossiers: int = 5) -> None:
    save_dir.mkdir(parents=True, exist_ok=True)
    digest_path = save_dir / "job_radar_digest.md"
    digest_path.write_text(job_radar.render_digest_markdown(offers, meta), encoding="utf-8")

    store = job_radar.SeenJobsStore(save_dir / "seen_jobs.jsonl")
    new_count = store.record_offers(offers)

    dossiers_dir = save_dir / "dossiers"
    dossiers_dir.mkdir(parents=True, exist_ok=True)
    for idx, item in enumerate(offers[:top_dossiers], 1):
        dossier = job_radar.prepare_application_dossier(
            title=item["title"],
            company=item["company"],
            url=item["url"],
            description=item["description"],
            location=item["location"],
            language="auto",
            use_local_llm=False,
        )
        slug = "".join(c if c.isalnum() else "_" for c in item["title"][:36]).strip("_").lower() or f"offer_{idx}"
        (dossiers_dir / f"{idx:02d}_{slug}.md").write_text(
            job_radar.render_dossier_markdown(dossier),
            encoding="utf-8",
        )
    print(f"\nSalvato digest in {digest_path} (nuove offerte registrate: {new_count})")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="HyperSpace Job Radar (sola lettura di default)")
    parser.add_argument("--preset", choices=("dual",), help="Esegue ricerca combinata SysAdmin/IT + Python/AI")
    parser.add_argument("--query", default="", help="Parole chiave di ricerca")
    parser.add_argument("--location", default="", help="Filtro geografico (es. Milano, Ticino, Remote)")
    parser.add_argument("--remote-only", action="store_true", help="Solo posizioni remote")
    parser.add_argument("--sources", default="arbeitnow,remotive", help="Fonti CSV: arbeitnow,remotive,adzuna,jooble")
    parser.add_argument("--greenhouse", default="", help="Token board Greenhouse separati da virgola")
    parser.add_argument("--lever", default="", help="Slug board Lever separati da virgola")
    parser.add_argument("--ashby", default="", help="Slug board Ashby separati da virgola")
    parser.add_argument("--min-score", type=int, default=20, help="Soglia minima punteggio 0-100 (default 20)")
    parser.add_argument("--limit", type=int, default=12, help="Numero massimo di risultati")
    parser.add_argument("--inspect-url", default="", help="Ispeziona una singola pagina annuncio pubblica")
    parser.add_argument("--save-dir", default="", help="Azione mutante esplicita: salva digest, dossier e seen_jobs.jsonl")
    parser.add_argument("--format", choices=("table", "markdown", "json"), default="table")
    args = parser.parse_args(argv)

    if args.inspect_url:
        try:
            res = job_radar.inspect_public_job_url(args.inspect_url)
        except ValueError as exc:
            print(json.dumps({"status": "ERROR", "reason": str(exc)}, ensure_ascii=False))
            return 2
        if res.get("status") in ("BLOCKED_CHALLENGE", "AUTHWALL_MANUAL_OPEN"):
            print(json.dumps(res, ensure_ascii=False, indent=2))
            return 3
        if res.get("status") != "OK":
            print(json.dumps(res, ensure_ascii=False, indent=2))
            return 1
        dossier = job_radar.prepare_application_dossier(
            title=res.get("title") or "Open Role",
            company="Target Company",
            url=res.get("url") or args.inspect_url,
            description=res.get("text") or "",
        )
        if args.format == "json":
            print(json.dumps({"page": res, "dossier": dossier}, ensure_ascii=False, indent=2))
        else:
            print(job_radar.render_dossier_markdown(dossier))
        return 0

    if args.preset == "dual":
        offers, meta = _run_dual_preset(args)
    else:
        offers, meta = job_radar.search_and_rank_jobs(
            query=args.query,
            location=args.location,
            remote_only=args.remote_only,
            sources=_split_csv(args.sources) or ["arbeitnow", "remotive"],
            greenhouse_boards=_split_csv(args.greenhouse),
            lever_sites=_split_csv(args.lever),
            ashby_boards=_split_csv(args.ashby),
            min_score=args.min_score,
            limit=args.limit,
        )

    if args.format == "json":
        print(json.dumps({"fonti": meta, "offerte": offers, "invio_automatico": False}, ensure_ascii=False, indent=2))
    elif args.format == "markdown":
        print(job_radar.render_digest_markdown(offers, meta))
    else:
        _print_table(offers, meta)

    if args.save_dir:
        _save_bundle(Path(args.save_dir).expanduser(), offers, meta)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
