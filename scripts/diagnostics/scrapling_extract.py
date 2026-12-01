#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Estrazione e parsing HTML adattivo (CSS / XPath / Markdown) tramite Scrapling core.

PERIMETRO E REGOLE D'USO:
- Sola lettura: legge un file HTML locale (`--file`) oppure effettua una singola
  richiesta HTTP standard (`--url`) su pagine pubbliche legittime.
- Usa ESCLUSIVAMENTE il parser core BSD-3-Clause di Scrapling (`scrapling.parser.Selector`)
  in `~/.local/share/hyperspace-tools/scrapling-venv`, SENZA browser stealth,
  `patchright`, `curl_cffi` né meccanismi di aggiramento anti-bot/CAPTCHA.
- Se una risorsa remota risponde con challenge anti-bot / CAPTCHA / Cloudflare
  Turnstile (HTTP 403/429/503 o firme challenge nel markup), si ferma subito e
  restituisce stato `BLOCKED_CHALLENGE` (exit code 3) senza tentare alcun bypass.

Esempi d'uso:
  python3 scripts/diagnostics/scrapling_extract.py --file page.html --format markdown
  python3 scripts/diagnostics/scrapling_extract.py --url https://example.com --selector "h1, p" --format json
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

DEFAULT_VENV_PY = Path.home() / ".local" / "share" / "hyperspace-tools" / "scrapling-venv" / "bin" / "python"


def _ensure_scrapling_runtime() -> None:
    """Se invocato da CLI con un interprete privo di `scrapling`, riesegue in `scrapling-venv`."""
    if os.environ.get("_HS_SCRAPLING_REEXEC") == "1":
        return
    try:
        import scrapling  # noqa: F401
    except ImportError:
        venv_py = Path(os.environ.get("SCRAPLING_PYTHON") or DEFAULT_VENV_PY)
        if venv_py.is_file():
            env = {**os.environ, "_HS_SCRAPLING_REEXEC": "1"}
            os.execve(str(venv_py), [str(venv_py), *sys.argv], env)
        sys.stderr.write(
            "Errore: `scrapling` non trovato. Verifica ~/.local/share/hyperspace-tools/scrapling-venv.\n"
        )
        raise SystemExit(2)


CHALLENGE_PATTERNS = (
    re.compile(r"cf-turnstile|challenges\.cloudflare\.com/turnstile", re.I),
    re.compile(r"id=[\"']challenge-running[\"']|id=[\"']cf-challenge-running[\"']", re.I),
    re.compile(r"<title>\s*(Just a moment\.\.\.|Attention Required!\s*\|\s*Cloudflare)\s*</title>", re.I),
    re.compile(r"g-recaptcha|hcaptcha\.com/1/api\.js", re.I),
)

HIDDEN_STYLE_RE = re.compile(
    r"(display\s*:\s*none|visibility\s*:\s*hidden|opacity\s*:\s*0(?![.0-9])|font-size\s*:\s*0)",
    re.I,
)


def detect_antibot_challenge(status_code: int, html: str) -> str | None:
    """Rileva pagine protette da challenge anti-bot/CAPTCHA per fermarsi subito."""
    sample = html[:25000]
    for pat in CHALLENGE_PATTERNS:
        m = pat.search(sample)
        if m and (status_code in (401, 403, 429, 503) or "Just a moment..." in sample):
            return f"rilevata challenge anti-bot ({m.group(0)[:60]}) con HTTP {status_code}"
    if status_code in (403, 429):
        return f"accesso rifiutato o limitato dal server remoto (HTTP {status_code})"
    return None


def sanitize_html_for_ai(html: str) -> str:
    """Rimuove script, style, commenti e blocchi nascosti (difesa base da prompt injection)."""
    from lxml import etree, html as lxml_html

    doc = lxml_html.fromstring(html or "<html><body></body></html>")
    etree.strip_elements(doc, "script", "style", "noscript", "iframe", "svg", "template", with_tail=False)
    for comment in doc.xpath("//comment()"):
        parent = comment.getparent()
        if parent is not None:
            parent.remove(comment)
    for el in list(doc.iter()):
        if not isinstance(el.tag, str):
            continue
        if el.get("hidden") is not None or str(el.get("aria-hidden", "")).lower() == "true":
            parent = el.getparent()
            if parent is not None:
                parent.remove(el)
            continue
        style = el.get("style") or ""
        if style and HIDDEN_STYLE_RE.search(style):
            parent = el.getparent()
            if parent is not None:
                parent.remove(el)
    return lxml_html.tostring(doc, encoding="unicode")


def extract_from_html(
    raw_html: str,
    *,
    url: str = "https://local.invalid/",
    selector: str = "",
    xpath: str = "",
    fmt: str = "markdown",
    sanitize: bool = True,
) -> dict:
    from markdownify import markdownify as md
    from scrapling.parser import Selector

    working_html = sanitize_html_for_ai(raw_html) if sanitize else raw_html
    page = Selector(working_html, url=url)

    title_el = page.css("title")
    title = title_el[0].text.strip() if title_el and title_el[0].text else ""

    nodes = []
    if selector:
        nodes = list(page.css(selector))
    elif xpath:
        nodes = list(page.xpath(xpath))

    if selector or xpath:
        items = []
        for n in nodes:
            html_frag = n.html_content if hasattr(n, "html_content") else str(n)
            txt = (n.get_all_text(strip=True) if hasattr(n, "get_all_text") else (n.text or "")).strip()
            items.append({
                "tag": getattr(n, "tag", ""),
                "text": txt,
                "markdown": md(html_frag, heading_style="ATX").strip(),
                "attrib": dict(getattr(n, "attrib", {}) or {}),
            })
        if fmt == "json":
            return {"status": "ok", "title": title, "count": len(items), "items": items}
        if fmt == "text":
            return {"status": "ok", "title": title, "content": "\n\n".join(i["text"] for i in items if i["text"])}
        return {"status": "ok", "title": title, "content": "\n\n".join(i["markdown"] for i in items if i["markdown"])}

    body_nodes = page.css("main, article, body")
    target_html = body_nodes[0].html_content if body_nodes and hasattr(body_nodes[0], "html_content") else working_html
    if fmt == "text":
        full_text = page.get_all_text(strip=True) if hasattr(page, "get_all_text") else ""
        return {"status": "ok", "title": title, "content": full_text}
    markdown_out = md(target_html, heading_style="ATX").strip()
    markdown_out = re.sub(r"\n{3,}", "\n\n", markdown_out)
    if fmt == "json":
        return {"status": "ok", "title": title, "content": markdown_out}
    return {"status": "ok", "title": title, "content": markdown_out}


def main(argv: list[str] | None = None) -> int:
    _ensure_scrapling_runtime()
    parser = argparse.ArgumentParser(description="Scrapling adaptive HTML/Markdown extractor (read-only, no anti-bot bypass).")
    src = parser.add_mutually_exclusive_group(required=True)
    src.add_argument("--file", help="Percorso di un file HTML locale da analizzare")
    src.add_argument("--url", help="URL HTTP/HTTPS pubblico da scaricare con client standard")
    parser.add_argument("--selector", default="", help="Selettore CSS opzionale")
    parser.add_argument("--xpath", default="", help="Espressione XPath opzionale")
    parser.add_argument("--format", choices=("markdown", "text", "json"), default="markdown")
    parser.add_argument("--no-sanitize", action="store_true", help="Disattiva la rimozione di elementi nascosti/script")
    parser.add_argument("--timeout", type=float, default=15.0, help="Timeout HTTP in secondi (default: 15)")
    args = parser.parse_args(argv)

    source_url = "https://local.invalid/"
    if args.file:
        p = Path(args.file)
        if not p.is_file():
            sys.stderr.write(f"File non trovato: {p}\n")
            return 1
        raw_html = p.read_text(encoding="utf-8", errors="replace")
    else:
        import httpx

        source_url = args.url
        headers = {"User-Agent": "HyperSpace-ResearchReader/1.0 (+standard-http)"}
        try:
            with httpx.Client(follow_redirects=True, timeout=args.timeout, headers=headers) as client:
                resp = client.get(source_url)
        except Exception as exc:
            out = {"status": "error", "error": str(exc)}
            print(json.dumps(out, ensure_ascii=False))
            return 2

        raw_html = resp.text
        blocked_reason = detect_antibot_challenge(resp.status_code, raw_html)
        if blocked_reason:
            out = {
                "status": "BLOCKED_CHALLENGE",
                "http_status": resp.status_code,
                "reason": blocked_reason,
            }
            print(json.dumps(out, ensure_ascii=False))
            return 3
        if resp.status_code >= 400:
            out = {"status": "http_error", "http_status": resp.status_code}
            print(json.dumps(out, ensure_ascii=False))
            return 2

    result = extract_from_html(
        raw_html,
        url=source_url,
        selector=args.selector,
        xpath=args.xpath,
        fmt=args.format,
        sanitize=not args.no_sanitize,
    )
    if args.format == "json":
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(result.get("content", ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
