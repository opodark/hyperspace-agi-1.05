---
name: scrapling-parser
description: Parse complex HTML, extract structured CSS/XPath elements, track relocated DOM elements adaptively, and convert public web pages or local HTML files into sanitized Markdown using HyperSpace's isolated Scrapling core parser (BSD-3-Clause). Never use to solve or bypass CAPTCHAs, Cloudflare Turnstile, or anti-bot gates.
---

# Scrapling Adaptive Parser (HyperSpace Safe Core)

HyperSpace installs **only the BSD-3-Clause parsing core** of [d4vinci/Scrapling](https://github.com/d4vinci/Scrapling) (`scrapling==0.5.1` + `markdownify` + `httpx`) inside `~/.local/share/hyperspace-tools/scrapling-venv`, deliberately excluding `patchright`, stealth browsers, and anti-bot bypass modules.

## Strict Safety & Compliance Boundary

- **NEVER** attempt to solve, click through, wait out, or bypass CAPTCHAs, Cloudflare Turnstile, or anti-bot challenges.
- If `scrapling_extract.py` returns `BLOCKED_CHALLENGE` (exit code `3`), **stop immediately** and report to the user that the target URL is gated by an anti-bot challenge or access restriction.

## Quick CLI Usage

Use the wrapper script `scripts/diagnostics/scrapling_extract.py` (auto-switches to `scrapling-venv` and strips hidden prompt-injection nodes by default):

```bash
# Convert a public documentation/article URL to clean Markdown
python3 scripts/diagnostics/scrapling_extract.py --url "https://example.com" --format markdown

# Extract specific CSS elements as structured JSON
python3 scripts/diagnostics/scrapling_extract.py --url "https://example.com" --selector "table tr, article h2" --format json

# Parse an already-downloaded local HTML file offline
python3 scripts/diagnostics/scrapling_extract.py --file /tmp/sample.html --xpath "//main//p" --format text
```

## Direct Python API (`Selector`)

When writing custom extraction scripts run with `~/.local/share/hyperspace-tools/scrapling-venv/bin/python`:

```python
from scrapling.parser import Selector

page = Selector(html_string, url="https://example.com")
titles = [el.text.strip() for el in page.css("article h2") if el.text]
rows = page.xpath("//table//tr")
```

## Vendored Upstream Parsing References

For advanced selector combinators, BeautifulSoup migration, adaptive element relocation (`auto_save` / `adaptive` on `Selector`), and RAG chunking, read the vendored upstream references in `/Users/opo/hyperspace-agi-1.04/vendor/scrapling/references/`:
- `parsing/selection.md` — CSS, XPath, text/regex search, pseudo-elements (`::text`, `::attr(...)`)
- `parsing/main_classes.md` — `Selector` / `Selectors` methods, navigation (`.parent`, `.next`, `.find_similar()`)
- `parsing/adaptive.md` — adaptive DOM element tracking across layout changes
- `building-rag-systems.md` — clean extraction patterns for RAG & benchmark pipelines
- `migrating_from_beautifulsoup.md` — mapping BS4 idioms to fast Scrapling selectors
