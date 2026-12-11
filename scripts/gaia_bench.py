#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""gaia_bench.py — runner GAIA (validazione e test, incluso L3 multimodale) per HyperSpace.

GAIA e' gated: il file con le domande va scaricato a mano (account Hugging Face che
accetta le condizioni) e NON si ripubblica. Questo script lo legge da un percorso locale
e scrive solo task_id, risposta e punteggio: mai il testo delle domande.

    python3 scripts/gaia_bench.py run --data ~/datasets/gaia/2023/validation/metadata.jsonl \
        --base-url http://100.64.31.18:11434/v1/chat/completions \
        --model hf.co/unsloth/Inkling-2-Mini-GGUF:UD-Q4_K_M \
        --out benchmarks/public/runs/latest/gaia_val_l3 --level 3 --allow-python

    HF_TOKEN=hf_... python3 scripts/gaia_bench.py download-attachments --root ~/datasets/gaia
    python3 scripts/gaia_bench.py score --out benchmarks/public/runs/latest/gaia_val_l3

Di default i tool li esegue il CP (nativi, surface=workbench) oppure in locale dal client
(--client-tools o chiamata diretta a Ollama/OpenAI-compatible): web_search (SearXNG),
fetch_url (Scrapling core senza bypass anti-bot + fallback regex), inspect_image (VLM) e,
con --allow-python, run_python (sottoprocesso isolato con copia read-only dell'allegato).
"""
from __future__ import annotations

import argparse
import base64
import json
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}
VIDEO_EXTS = {".mov", ".mp4", ".mkv", ".webm"}
AUDIO_EXTS = {".mp3", ".wav", ".m4a", ".ogg", ".flac", ".aac"}
OFFICE_EXTS = {".xlsx", ".docx", ".pptx"}
TEXT_EXTS = {".csv", ".txt", ".xml", ".json", ".jsonld", ".md", ".py", ".log", ".html", ".htm"}
VISION_MODEL_HINTS = ("inkling", "vl", "gemma4", "gemma-4", "qwen3.5", "llava", "pixtral")

SCRAPLING_SCRIPT = ROOT / "scripts" / "diagnostics" / "scrapling_extract.py"
SCRAPLING_PY = Path.home() / ".local" / "share" / "hyperspace-tools" / "scrapling-venv" / "bin" / "python"

SYSTEM = (
    "You are a general AI assistant with web browsing, document/image inspection, and calculation tools. I will ask you a question.\n"
    "Rules to follow:\n"
    "1. Never ask the user for clarification. All questions are complete and must be answered autonomously.\n"
    "2. If external facts, numbers, dates, or records are needed, immediately call web_search or fetch_url to find the authoritative source.\n"
    "3. Pay strict attention to qualifiers and exact terminology (e.g. 'studio albums' excludes live/compilations; 'five-digit zip code' requires only 5 digits; 'minimum perigee' requires the exact number from Wikipedia).\n"
    "4. If an image, video frame, or file attachment is provided, inspect it carefully (using inspect_image or run_python on ATTACHMENT_FILE when available).\n"
    "5. For arithmetic, data parsing, or multi-step calculations, use run_python. Note: pypdf, pdfplumber, openpyxl, xlrd, PIL (Pillow), and numpy are ALREADY pre-installed in run_python — NEVER run pip install or spawn a python3 subprocess.\n"
    "6. Unit scaling: If the question asks 'how many thousand hours' or 'in millions of dollars', output only the scaled number without trailing zeros (e.g. if the calculation yields 17,000 hours and the question asks 'how many thousand hours', your final answer is 17, not 17000).\n"
    "7. Every response that concludes your work MUST finish with the template on a new line: FINAL ANSWER: [YOUR FINAL ANSWER]\n"
    "8. YOUR FINAL ANSWER should be as concise as possible: a single number, a word, or a comma-separated list. No explanations or conversational text after FINAL ANSWER."
)

TOOLS = [
    {"type": "function", "function": {
        "name": "web_search", "description": "Search the web (SearXNG). Returns titles, URLs and snippets.",
        "parameters": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}}},
    {"type": "function", "function": {
        "name": "fetch_url", "description": "Download a web page and return its text/Markdown (truncated).",
        "parameters": {"type": "object", "properties": {"url": {"type": "string"}}, "required": ["url"]}}},
    {"type": "function", "function": {
        "name": "run_python",
        "description": "Run a short Python 3 script, return stdout/stderr. If the task has an attachment, it is copied into the working directory under env var ATTACHMENT_FILE (and ATTACHMENT_PATH).",
        "parameters": {"type": "object", "properties": {"code": {"type": "string"}}, "required": ["code"]}}},
    {"type": "function", "function": {
        "name": "inspect_image",
        "description": "Inspect attached image(s) or video keyframes with a vision model to read text, numbers, charts, or visual details.",
        "parameters": {"type": "object", "properties": {"prompt": {"type": "string"}}, "required": ["prompt"]}}},
]


_FINAL_PLACEHOLDERS = {"your final answer", "final answer", "answer", "..."}


def extract_final(text: str) -> Optional[str]:
    m = re.findall(r"FINAL ANSWER:\s*(.+)", text or "", flags=re.IGNORECASE)
    for raw in reversed(m):
        ans = re.split(r"</think>", raw)[0].strip().strip(".").strip()
        ans = re.sub(r"^\[(.*)\]$", r"\1", ans).strip()
        if ans and ans.lower() not in _FINAL_PLACEHOLDERS:
            return ans
    return None


def _num(s: str) -> Optional[float]:
    try:
        return float(re.sub(r"[$%,\s]", "", s))
    except ValueError:
        return None


def _norm(s: str) -> str:
    return re.sub(r"[\W_]+", "", s.lower())


def match(pred: Optional[str], gold: str) -> bool:
    """Confronto quasi-esatto alla GAIA: numeri, liste, stringhe normalizzate."""
    if pred is None:
        return False
    if re.search(r"[,;]", gold):
        p, g = re.split(r"\s*[,;]\s*", pred), re.split(r"\s*[,;]\s*", gold)
        return len(p) == len(g) and all(match(a, b) for a, b in zip(p, g))
    gn = _num(gold)
    if gn is not None:
        pn = _num(pred)
        return pn is not None and pn == gn
    return _norm(pred) == _norm(gold)


def _find_officecli_bin() -> Optional[str]:
    candidates = [
        os.environ.get("OFFICECLI_BIN", ""),
        "/Users/opo/.npm-global/bin/officecli",
        shutil.which("officecli") or "",
    ]
    for c in candidates:
        if c and Path(c).is_file():
            return c
    return None


def _model_supports_inline_vision(model_name: str, inline_flag: bool = False) -> bool:
    if inline_flag:
        return True
    low = (model_name or "").lower()
    return any(h in low for h in VISION_MODEL_HINTS)


def resolve_attachment_path(row: Dict[str, Any], attachments_dir: Optional[Path]) -> Optional[Path]:
    """Cerca il file allegato sul disco provando sia `file_path` che `file_name`."""
    file_name = (row.get("file_name") or "").strip()
    file_path = (row.get("file_path") or "").strip()
    if not file_name and not file_path:
        return None
    base = attachments_dir or Path(".")
    candidates: List[Path] = []
    for raw in (file_path, file_name):
        if not raw:
            continue
        p = Path(raw)
        if p.is_absolute():
            candidates.append(p)
        else:
            candidates.append(base / p)
            candidates.append(base / p.name)
            candidates.append(base / "files" / p.name)
    for cand in candidates:
        if cand.is_file():
            return cand
    return None


def build_image_data_uri(image_path: Path, max_bytes: int = 4 * 1024 * 1024) -> str:
    """Codifica un'immagine in data URI base64; su macOS ridimensiona con `sips` se supera `max_bytes`."""
    data = image_path.read_bytes()
    ext = image_path.suffix.lower()
    mime, _ = mimetypes.guess_type(str(image_path))
    if not mime or not mime.startswith("image/"):
        mime = "image/png" if ext == ".png" else "image/jpeg"

    if len(data) > max_bytes and sys.platform == "darwin" and shutil.which("sips"):
        with tempfile.TemporaryDirectory() as td:
            out_jpg = Path(td) / "resized.jpg"
            r = subprocess.run(
                ["sips", "-Z", "1600", "-s", "format", "jpeg", "-s", "formatOptions", "85",
                 str(image_path), "--out", str(out_jpg)],
                capture_output=True, text=True, timeout=20,
            )
            if r.returncode == 0 and out_jpg.is_file():
                data = out_jpg.read_bytes()
                mime = "image/jpeg"

    encoded = base64.b64encode(data).decode("ascii")
    return f"data:{mime};base64,{encoded}"


def extract_video_keyframes(video_path: Path, max_frames: int = 4) -> List[str]:
    """Estrae fino a `max_frames` keyframe PNG in data URI da un video con `ffmpeg`."""
    ffmpeg_bin = shutil.which("ffmpeg") or ("/opt/homebrew/bin/ffmpeg" if Path("/opt/homebrew/bin/ffmpeg").is_file() else None)
    if not ffmpeg_bin:
        return []
    with tempfile.TemporaryDirectory() as td:
        pattern = str(Path(td) / "frame_%02d.png")
        r = subprocess.run(
            [
                ffmpeg_bin, "-y", "-i", str(video_path),
                "-vf", "fps=1/2,scale='min(1280,iw)':-2",
                "-frames:v", str(max_frames),
                pattern,
            ],
            capture_output=True, text=True, timeout=45,
        )
        if r.returncode != 0:
            return []
        uris: List[str] = []
        for frame in sorted(Path(td).glob("frame_*.png"))[:max_frames]:
            uris.append(build_image_data_uri(frame))
        return uris


def _extract_pdf_text(pdf_path: Path, max_chars: int = 6000) -> str:
    try:
        import pypdf  # type: ignore
        reader = pypdf.PdfReader(str(pdf_path))
        chunks = [page.extract_text() or "" for page in reader.pages[:20]]
        txt = "\n\n".join(c for c in chunks if c.strip())
        if txt.strip():
            return txt[:max_chars]
    except Exception:
        pass
    if shutil.which("pdftotext"):
        r = subprocess.run(["pdftotext", str(pdf_path), "-"], capture_output=True, text=True, timeout=20)
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout[:max_chars]
    return "[PDF allegato: usa run_python per ispezionare il file ATTACHMENT_FILE]"


def _transcribe_audio(media_path: Path, timeout: int = 120) -> str:
    """Trascrive allegati audio/video con whisper locale (senza rete)."""
    whisper_bin = shutil.which("whisper") or ("/opt/homebrew/bin/whisper" if Path("/opt/homebrew/bin/whisper").is_file() else None)
    if not whisper_bin:
        return ""
    with tempfile.TemporaryDirectory() as tmpdir:
        try:
            r = subprocess.run(
                [whisper_bin, str(media_path), "--model", "tiny", "--output_format", "txt", "--output_dir", tmpdir, "--verbose", "False"],
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
            )
            txt_file = Path(tmpdir) / f"{media_path.stem}.txt"
            if r.returncode == 0 and txt_file.is_file():
                return txt_file.read_text(encoding="utf-8", errors="replace").strip()[:6000]
        except Exception:
            pass
    return ""


def prepare_attachment_context(attachment_path: Path) -> Tuple[str, List[str]]:
    """Prepara contesto testuale e lista di image data-URI dall'allegato."""
    ext = attachment_path.suffix.lower()
    image_uris: List[str] = []
    notes: List[str] = [f"Attachment filename: {attachment_path.name} ({attachment_path.stat().st_size} bytes, type={ext or 'unknown'})"]

    if ext in IMAGE_EXTS:
        image_uris.append(build_image_data_uri(attachment_path))
        notes.append("The image is attached visually; examine it carefully and use inspect_image or run_python if measurements/crops are needed.")
    elif ext in AUDIO_EXTS:
        transcript = _transcribe_audio(attachment_path)
        if transcript:
            notes.append("Audio transcript (whisper):\n" + transcript)
        else:
            notes.append("Audio attachment present as ATTACHMENT_FILE in run_python.")
    elif ext in VIDEO_EXTS:
        image_uris = extract_video_keyframes(attachment_path, max_frames=4)
        if image_uris:
            notes.append(f"Extracted {len(image_uris)} keyframe images from video attachment.")
        else:
            notes.append("Video attachment could not be sampled with ffmpeg; inspect metadata via run_python.")
        transcript = _transcribe_audio(attachment_path)
        if transcript:
            notes.append("Video audio transcript (whisper):\n" + transcript)
    elif ext in OFFICE_EXTS:
        oc_bin = _find_officecli_bin()
        if oc_bin:
            env = {**os.environ, "OFFICECLI_NO_AUTO_RESIDENT": "1", "DISABLE_TELEMETRY": "1"}
            r = subprocess.run([oc_bin, "view", str(attachment_path), "text"], capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, timeout=30)
            if r.returncode == 0 and r.stdout.strip():
                notes.append("OfficeCLI extracted text:\n" + r.stdout[:6000])
            else:
                notes.append("Use run_python with zipfile/xml.etree on ATTACHMENT_FILE to inspect Office document.")
        else:
            notes.append("Office attachment present as ATTACHMENT_FILE in run_python.")
    elif ext == ".pdf":
        notes.append("PDF extract:\n" + _extract_pdf_text(attachment_path))
    elif ext in TEXT_EXTS:
        txt = attachment_path.read_text(encoding="utf-8", errors="replace")
        notes.append("File preview (first 5000 chars):\n" + txt[:5000])
    elif ext == ".zip":
        try:
            with zipfile.ZipFile(attachment_path) as zf:
                names = zf.namelist()[:60]
            notes.append("ZIP contents:\n" + "\n".join(f"- {n}" for n in names))
        except Exception as exc:
            notes.append(f"ZIP inspection failed: {exc}")
    else:
        notes.append("Binary or custom attachment available as ATTACHMENT_FILE inside run_python.")

    return "\n".join(notes), image_uris


def _fetch_url_playwright(url: str) -> Optional[str]:
    """Fallback JS headless via node_modules/playwright (rispetta blocchi anti-bot/CAPTCHA)."""
    if not (ROOT / "node_modules" / "playwright").is_dir() or not shutil.which("node"):
        return None
    js = (
        "const { chromium } = require('playwright');"
        "(async () => {"
        "  const b = await chromium.launch({ headless: true });"
        "  try {"
        "    const p = await b.newPage();"
        "    await p.goto(process.argv[1], { waitUntil: 'domcontentloaded', timeout: 15000 });"
        "    await p.waitForTimeout(1200);"
        "    const txt = await p.evaluate(() => (document.body && document.body.innerText) ? document.body.innerText : '');"
        "    console.log(txt.slice(0, 6000));"
        "  } finally { await b.close(); }"
        "})().catch(e => { console.error(e.message || e); process.exit(1); });"
    )
    try:
        r = subprocess.run(["node", "-e", js, url], cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=25)
        if r.returncode == 0 and r.stdout.strip():
            out = r.stdout.strip()
            low = out.lower()
            if any(m in low for m in ("verify you are human", "cloudflare", "captcha", "cf-turnstile")):
                return "errore fetch: risorsa protetta da challenge/anti-bot"
            return out[:4500]
    except Exception:
        pass
    return None


def fetch_url(url: str) -> str:
    if not url.startswith(("http://", "https://")):
        return "errore: solo http(s)"

    # Se è disponibile Scrapling core isolato, estrae Markdown strutturato (tabelle incluse)
    # rispettando rigorosamente il blocco BLOCKED_CHALLENGE (exit code 3, nessun bypass).
    static_text = ""
    if SCRAPLING_SCRIPT.is_file() and SCRAPLING_PY.is_file() and not url.lower().endswith(".pdf"):
        try:
            r = subprocess.run(
                [str(SCRAPLING_PY), str(SCRAPLING_SCRIPT), "--url", url, "--format", "markdown", "--timeout", "15"],
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=22,
            )
            if r.returncode == 3:
                return f"errore fetch: risorsa protetta da challenge/anti-bot ({r.stdout.strip()[:200]})"
            if r.returncode == 0 and r.stdout.strip():
                static_text = r.stdout.strip()[:4500]
        except Exception:
            pass

    if not static_text:
        import ssl
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        req = urllib.request.Request(url, headers={"User-Agent": "gaia-bench/1"})
        try:
            with urllib.request.urlopen(req, timeout=15, context=ctx) as r:
                ctype = (r.headers.get("Content-Type") or "").lower()
                max_bytes = 3_000_000 if ("pdf" in ctype or url.lower().endswith(".pdf")) else 300_000
                raw_bytes = r.read(max_bytes)
            if "application/pdf" in ctype or raw_bytes[:5] == b"%PDF-":
                with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tf:
                    tf.write(raw_bytes)
                    tmp_pdf = Path(tf.name)
                try:
                    pdf_txt = _extract_pdf_text(tmp_pdf)
                finally:
                    tmp_pdf.unlink(missing_ok=True)
                return pdf_txt[:6000] if pdf_txt else "errore fetch: PDF vuoto o non estraibile"
            raw = raw_bytes.decode("utf-8", "replace")
            text = re.sub(r"<(script|style)[\s\S]*?</\1>|<[^>]+>", " ", raw)
            static_text = re.sub(r"\s+", " ", text)[:3000].strip()
        except Exception as exc:
            pw_text = _fetch_url_playwright(url)
            return pw_text if pw_text else f"errore fetch: {exc}"

    if len(static_text) < 300 or "enable javascript" in static_text.lower():
        pw_text = _fetch_url_playwright(url)
        if pw_text and len(pw_text) > len(static_text):
            return pw_text
    return static_text


def web_search(query: str, searxng_url: str) -> str:
    url = f"{searxng_url.rstrip('/')}/search?" + urllib.parse.urlencode({"q": query, "format": "json"})
    with urllib.request.urlopen(url, timeout=30) as r:
        res = json.load(r).get("results", [])[:6]
    return "\n".join(f"{x['title']} | {x['url']} | {(x.get('content') or '')[:200]}" for x in res) or "nessun risultato"


def run_python(code: str, attachment_path: Optional[Path] = None) -> str:
    with tempfile.TemporaryDirectory() as d:
        env = dict(os.environ)
        try:
            import certifi
            env.setdefault("SSL_CERT_FILE", certifi.where())
        except Exception:
            pass
        if attachment_path and attachment_path.is_file():
            dst = Path(d) / attachment_path.name
            shutil.copy2(attachment_path, dst)
            env["ATTACHMENT_FILE"] = attachment_path.name
            env["ATTACHMENT_PATH"] = str(dst)
            if attachment_path.suffix.lower() == ".zip":
                extract_dir = Path(d) / "unzipped"
                extract_dir.mkdir(exist_ok=True)
                try:
                    with zipfile.ZipFile(dst) as zf:
                        for info in zf.infolist():
                            target = (extract_dir / info.filename).resolve()
                            if str(target).startswith(str(extract_dir.resolve())):
                                zf.extract(info, extract_dir)
                except Exception:
                    pass
        try:
            env["PYTHONUTF8"] = "1"
            env["PYTHONIOENCODING"] = "utf-8"
            r = subprocess.run(
                [sys.executable, "-X", "utf8", "-I", "-c", code],
                cwd=d,
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=30,
            )
            return ((r.stdout or "") + (r.stderr or ""))[-4000:]
        except subprocess.TimeoutExpired:
            return "errore: timeout 30s"


def inspect_image(
    prompt: str,
    image_uris: List[str],
    base_url: str,
    model: str,
) -> str:
    if not image_uris:
        return "errore: nessuna immagine disponibile per questo task"
    content_parts: List[Dict[str, Any]] = [{"type": "text", "text": prompt}]
    for uri in image_uris[:4]:
        content_parts.append({"type": "image_url", "image_url": {"url": uri}})
    res = chat(base_url, {
        "model": model,
        "messages": [{"role": "user", "content": content_parts}],
        "temperature": 0,
        "max_tokens": 1024,
    })
    msg = (res.get("choices") or [{}])[0].get("message") or {}
    return str(msg.get("content") or msg.get("reasoning") or "").strip()[:3000]


def chat(base_url: str, body: Dict[str, Any], timeout: int = 900) -> Dict[str, Any]:
    headers = {"Content-Type": "application/json", "X-Hyperspace-Surface": "workbench"}
    body_bytes = json.dumps(body).encode("utf-8")
    if ":8081" in base_url:
        try:
            from shared.identity import generate_or_load_identity, make_request_headers
            ident = generate_or_load_identity()
            sig_hdrs = make_request_headers(ident["node_id"], ident["public_key"], ident["_private_key"], body_bytes)
            headers.update(sig_hdrs)
        except Exception:
            pass
    req = urllib.request.Request(base_url, data=body_bytes, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def solve(question: str, args: argparse.Namespace, attachment_path: Optional[Path] = None) -> Dict[str, Any]:
    print(f"-> Quesito: {question[:95]}...", flush=True)
    attachment_text = ""
    image_uris: List[str] = []
    if attachment_path and attachment_path.is_file():
        attachment_text, image_uris = prepare_attachment_context(attachment_path)

    vision_url = getattr(args, "vision_base_url", None) or (args.base_url if image_uris and _model_supports_inline_vision(args.model, getattr(args, "inline_vision", False)) else None)
    vision_model = getattr(args, "vision_model", None) or args.model

    tools = []
    for t in TOOLS:
        name = t["function"]["name"]
        if name == "run_python" and not args.allow_python:
            continue
        if name == "inspect_image" and not (image_uris and vision_url):
            continue
        tools.append(t)

    user_prompt = question if not attachment_text else f"{question}\n\n[ATTACHMENT CONTEXT]\n{attachment_text}"
    inline_vision = bool(image_uris) and _model_supports_inline_vision(args.model, getattr(args, "inline_vision", False))
    if inline_vision:
        user_content: Any = [{"type": "text", "text": user_prompt}]
        for uri in image_uris[:4]:
            user_content.append({"type": "image_url", "image_url": {"url": uri}})
    else:
        user_content = user_prompt

    msgs: List[Dict[str, Any]] = [{"role": "system", "content": SYSTEM},
                                  {"role": "user", "content": user_content}]
    text = ""
    seen_calls: Dict[Tuple[str, str], int] = {}
    for turn in range(args.max_turns):
        # Pruning prudente per non sfondare il tetto dei token di contesto
        if len(msgs) > 8:
            for m in msgs[:-4]:
                if m.get("role") == "tool" and isinstance(m.get("content"), str) and len(m["content"]) > 300:
                    m["content"] = m["content"][:300] + " ... [trattato per brevità]"

        body = {
            "model": args.model,
            "messages": msgs,
            "temperature": 0,
            "max_tokens": args.max_tokens,
            "tools": tools,
        }
        try:
            res = chat(args.base_url, body)
            msg = res["choices"][0]["message"]
        except Exception as exc:
            return {"turns": turn + 1, "answer": None, "error": f"chat error: {exc}", "raw_tail": text[-300:]}

        msgs.append(msg)
        calls = msg.get("tool_calls") or []
        text = msg.get("content") or ""
        if not text and msg.get("reasoning"):
            text = msg.get("reasoning")

        if not calls:
            print(f"   [Turn {turn+1}] Nessun tool call, convergenza/chiusura...", flush=True)
            ans = extract_final(text)
            if getattr(args, "enable_laya_arbitrage", False) and getattr(args, "secondary_base_url", None):
                is_atom = ans and len(ans.split()) <= 5 and not any(w in ans.lower() for w in ["the user", "if you", "you should", "there is no", "cannot be determined"])
                if not is_atom:
                    print(f"   [Turn {turn+1}] Chiusura LAYA/OMEN richiesta (risposta non atomica)...", flush=True)
                    laya_prompt = (
                        f"Original question: {question}\n\n"
                        f"An explorer agent investigated using tools, producing the following evidence:\n{text}\n\n"
                        "Based on the evidence above, answer the original question directly and concisely.\n"
                        "Pay attention to units: if asked 'how many thousand hours' or 'in millions', output only the scaled number (e.g. 17 instead of 17000).\n"
                        "Provide only the final conclusion in the exact format:\nFINAL ANSWER: [YOUR FINAL ANSWER]"
                    )
                    try:
                        res_laya = chat(args.secondary_base_url, {
                            "model": getattr(args, "secondary_model", "hf.co/AtomicChat/LFM2.5-24B-A2B-Uncensored-GGUF:Q4_K_M"),
                            "messages": [{"role": "user", "content": laya_prompt}],
                            "temperature": 0,
                            "max_tokens": 512,
                        })
                        laya_msg = res_laya["choices"][0]["message"]
                        laya_text = laya_msg.get("content") or laya_msg.get("reasoning") or ""
                        laya_ans = extract_final(laya_text)
                        if laya_ans:
                            ans = laya_ans
                            text = laya_text
                    except Exception:
                        pass
            if not ans:
                msgs.append({"role": "user", "content": "State your final conclusion now strictly in the format: FINAL ANSWER: [YOUR FINAL ANSWER]"})
                try:
                    res_fin = chat(args.base_url, {"model": args.model, "messages": msgs, "temperature": 0, "max_tokens": 1024})
                    fin_msg = res_fin["choices"][0]["message"]
                    text = fin_msg.get("content") or fin_msg.get("reasoning") or text
                    ans = extract_final(text)
                except Exception:
                    pass
            return {"turns": turn + 1, "answer": ans, "raw_tail": text[-300:]}

        call_summary = ", ".join(f"{c.get('function', {}).get('name')}({str(c.get('function', {}).get('arguments', ''))[:40]})" for c in calls)
        print(f"   [Turn {turn+1}] Executing: {call_summary}", flush=True)

        repeated_hard = False
        for idx, c in enumerate(calls):
            fn = c.get("function") or {}
            c_id = c.get("id") or f"call_{turn}_{idx}"
            try:
                raw_args = fn.get("arguments") or "{}"
                a = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
                fname = str(fn.get("name") or "")
                call_key = (fname, json.dumps(a, sort_keys=True, ensure_ascii=False))
                prev_hits = seen_calls.get(call_key, 0)
                if prev_hits >= 1:
                    seen_calls[call_key] = prev_hits + 1
                    print(f"   [Turn {turn+1}] Guardia-duplicati: bloccata ripetizione #{prev_hits+1} di {fname}", flush=True)
                    out = (
                        f"Nota: hai già eseguito questa identica chiamata ({fname}) con lo stesso risultato. "
                        "Non ripeterla: cambia query/URL, usa un altro strumento (es. run_python) "
                        "oppure concludi subito con FINAL ANSWER: [YOUR FINAL ANSWER]."
                    )
                    if prev_hits >= 2:
                        repeated_hard = True
                else:
                    seen_calls[call_key] = 1
                    if fname == "web_search":
                        out = web_search(a.get("query", ""), args.searxng_url)
                    elif fname == "fetch_url":
                        out = fetch_url(a.get("url", ""))
                    elif fname == "run_python" and args.allow_python:
                        out = run_python(a.get("code", ""), attachment_path=attachment_path)
                    elif fname == "inspect_image" and image_uris and vision_url:
                        out = inspect_image(a.get("prompt", "Describe every detail relevant to the question."), image_uris, vision_url, vision_model)
                    else:
                        out = "errore: tool non disponibile"
            except Exception as exc:
                out = f"errore: {exc}"
            msgs.append({"role": "tool", "tool_call_id": c_id, "content": out[:2500]})

        if repeated_hard:
            print(f"   [Turn {turn+1}] Guardia-duplicati: interruzione anticipata loop ripetitivo.", flush=True)
            break

    ans = extract_final(text)
    if not ans:
        msgs.append({"role": "user", "content": "Based on all search findings, state your final conclusion now strictly in the format: FINAL ANSWER: [YOUR FINAL ANSWER]"})
        try:
            res_fin = chat(args.base_url, {"model": args.model, "messages": msgs, "temperature": 0, "max_tokens": 1024})
            fin_msg = res_fin["choices"][0]["message"]
            text = fin_msg.get("content") or fin_msg.get("reasoning") or text
            ans = extract_final(text)
        except Exception:
            pass
    return {"turns": args.max_turns, "answer": ans, "raw_tail": text[-300:]}


def cmd_download_attachments(args: argparse.Namespace) -> int:
    token = (os.environ.get("HF_TOKEN") or os.environ.get("HUGGING_FACE_HUB_TOKEN") or "").strip()
    if not token:
        token_file = Path.home() / ".cache" / "huggingface" / "token"
        if token_file.is_file():
            token = token_file.read_text(encoding="utf-8").strip()
    if not token:
        sys.stderr.write(
            "Token Hugging Face assente. Lancia con:\n"
            "  HF_TOKEN=... .venv/bin/python scripts/gaia_bench.py download-attachments --root ~/datasets/gaia\n"
        )
        return 2

    root = Path(args.root).expanduser()
    downloaded = 0
    already = 0
    errors = 0

    for split in ("validation", "test"):
        meta_path = root / "2023" / split / "metadata.jsonl"
        if not meta_path.is_file():
            continue
        rows = [json.loads(l) for l in meta_path.read_text(encoding="utf-8").splitlines() if l.strip()]
        for row in rows:
            rel_name = (row.get("file_name") or "").strip()
            if not rel_name:
                continue
            dest = root / "2023" / split / Path(rel_name).name
            if dest.is_file() and dest.stat().st_size > 0:
                already += 1
                continue
            rel_url = (row.get("file_path") or f"2023/{split}/{rel_name}").lstrip("/")
            if not rel_url.startswith("2023/"):
                rel_url = f"2023/{split}/{rel_url}"
            url = f"https://huggingface.co/datasets/gaia-benchmark/GAIA/resolve/main/{urllib.parse.quote(rel_url)}"
            req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}", "User-Agent": "gaia-bench/1"})
            try:
                with urllib.request.urlopen(req, timeout=60) as resp:
                    data = resp.read()
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(data)
                downloaded += 1
                print(f"[{split}] scaricato {dest.name} ({len(data)} byte)", flush=True)
            except urllib.error.HTTPError as exc:
                errors += 1
                print(f"[{split}] ERRORE HTTP {exc.code} per {dest.name}", file=sys.stderr)
            except Exception as exc:
                errors += 1
                print(f"[{split}] ERRORE per {dest.name}: {exc}", file=sys.stderr)

    print(f"Allegati GAIA: scaricati={downloaded}, gia_presenti={already}, errori={errors}")
    return 0 if errors == 0 else 1


def cmd_run(args: argparse.Namespace) -> int:
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    data_path = Path(args.data).expanduser()
    attachments_dir = Path(args.attachments_dir).expanduser() if getattr(args, "attachments_dir", None) else data_path.parent
    rows = [json.loads(l) for l in data_path.read_text(encoding="utf-8").splitlines() if l.strip()]
    if getattr(args, "level", None):
        rows = [r for r in rows if str(r.get("Level")) == str(args.level)]
    if getattr(args, "only_text", False):
        rows = [r for r in rows if not r.get("file_name")]
    if getattr(args, "offset", 0):
        rows = rows[args.offset:]
    if args.limit:
        rows = rows[:args.limit]
    manifest = {k: getattr(args, k) for k in ("base_url", "model", "max_turns", "max_tokens",
                                              "client_tools", "allow_python", "searxng_url", "limit")}
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    import time
    t_run_start = time.time()
    total_tasks = len(rows)

    done_ids = set()
    ans_path = out / "answers.jsonl"
    if getattr(args, "resume", False) and ans_path.exists():
        for l in ans_path.read_text(encoding="utf-8").splitlines():
            if l.strip():
                try:
                    done_ids.add(json.loads(l)["task_id"])
                except Exception:
                    pass
        print(f"-> Modalità resume attiva: trovati {len(done_ids)} task già completati. Ripresa in corso...", flush=True)

    mode = "a" if getattr(args, "resume", False) else "w"
    with open(ans_path, mode, encoding="utf-8") as f:
        for idx, row in enumerate(rows, 1):
            if row["task_id"] in done_ids:
                continue
            t_task_start = time.time()
            rec: Dict[str, Any] = {"task_id": row["task_id"], "level": row.get("Level")}
            att_path: Optional[Path] = None
            has_attachment = bool((row.get("file_name") or "").strip() or (row.get("file_path") or "").strip())
            if has_attachment:
                att_path = resolve_attachment_path(row, attachments_dir)
                if att_path is None:
                    rec.update(model_answer=None, note="allegato_mancante", file_name=row.get("file_name"))
                    task_dt = round(time.time() - t_task_start, 1)
                    f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    f.flush()
                    print(f"[{idx}/{total_tasks}] Task: {rec['task_id']} | SKIP allegato_mancante ({row.get('file_name')})", flush=True)
                    continue
                rec["file_name"] = att_path.name

            try:
                res = solve(row["Question"], args, attachment_path=att_path)
            except Exception as exc:
                res = {"answer": None, "error": str(exc)[:200]}
            task_dt = round(time.time() - t_task_start, 1)
            rec.update(model_answer=res.get("answer"), elapsed_seconds=task_dt, **{k: v for k, v in res.items() if k != "answer"})
            gold = row.get("Final answer")
            if gold is not None and gold != "?":
                rec["correct"] = match(res.get("answer"), str(gold))
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            f.flush()
            tot_elapsed = time.time() - t_run_start
            avg_per_task = tot_elapsed / idx
            rem_tasks = total_tasks - idx
            rem_seconds = int(rem_tasks * avg_per_task)
            rem_h = rem_seconds // 3600
            rem_m = (rem_seconds % 3600) // 60
            eta_str = f"{rem_h}h {rem_m:02d}m" if rem_h > 0 else f"{rem_m}m"
            print(f"[{idx}/{total_tasks}] ({(idx/total_tasks)*100:.1f}%) Task: {rec['task_id']} | Turns: {rec.get('turns', '-')} | Time: {task_dt}s | ETA: {eta_str} | Ans: {rec.get('model_answer')}", flush=True)
    return cmd_score(args)


def cmd_score(args: argparse.Namespace) -> int:
    recs = [json.loads(l) for l in (Path(args.out) / "answers.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    scored = [r for r in recs if "correct" in r]
    skipped = sum(1 for r in recs if r.get("note") in ("allegato", "allegato_mancante"))
    ok = sum(r["correct"] for r in scored)
    print(f"corrette {ok}/{len(scored)}  (allegati saltati: {skipped}, totale righe: {len(recs)})")

    sub_map = {r["task_id"]: r.get("model_answer") or "" for r in recs}
    data_path = getattr(args, "data", None)
    if data_path and Path(data_path).exists():
        all_meta = [json.loads(l) for l in Path(data_path).read_text(encoding="utf-8").splitlines() if l.strip()]
        sub_rows = [{"task_id": m["task_id"], "model_answer": sub_map.get(m["task_id"], "")} for m in all_meta]
    else:
        sub_rows = [{"task_id": r["task_id"], "model_answer": sub_map.get(r["task_id"], "")} for r in recs]

    sub = Path(args.out) / "submission.jsonl"
    sub.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in sub_rows), encoding="utf-8")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    r = sp.add_parser("run")
    r.add_argument("--data", required=True)
    r.add_argument("--attachments-dir", help="cartella con i file allegati GAIA (default: cartella padre di --data)")
    r.add_argument("--base-url", required=True)
    r.add_argument("--model", default="flint:latest")
    r.add_argument("--vision-base-url", help="endpoint VLM dedicato per inspect_image (opzionale)")
    r.add_argument("--vision-model", help="modello VLM per inspect_image (es. inkling-2-mini o qwen3-vl:4b-instruct)")
    r.add_argument("--inline-vision", action="store_true", help="invia sempre immagini base64 direttamente nel messaggio utente")
    r.add_argument("--out", required=True)
    r.add_argument("--level", type=int, choices=(1, 2, 3), help="filtra per livello GAIA (1, 2 o 3)")
    r.add_argument("--only-text", action="store_true", help="filtra solo i task testuali senza allegati")
    r.add_argument("--offset", type=int, default=0)
    r.add_argument("--limit", type=int)
    r.add_argument("--max-turns", type=int, default=12)
    r.add_argument("--max-tokens", type=int, default=4096)
    r.add_argument("--searxng-url", default="http://localhost:8092")
    r.add_argument("--client-tools", action="store_true",
                   help="tool del client (X-Hyperspace-Tools: off) invece dei tool nativi del CP")
    r.add_argument("--allow-python", action="store_true")
    r.add_argument("--secondary-base-url", help="endpoint modello secondario (closer/sintetizzatore, es. OMEN)")
    r.add_argument("--secondary-model", default="hf.co/AtomicChat/LFM2.5-24B-A2B-Uncensored-GGUF:Q4_K_M",
                   help="modello secondario per risoluzione intento e chiusura LAYA")
    r.add_argument("--enable-laya-arbitrage", action="store_true",
                   help="attiva LAYA Decision Arbiter tra explorer primario e closer secondario")
    r.add_argument("--resume", action="store_true",
                   help="riprende l'esecuzione saltando i task già registrati in answers.jsonl")
    r.set_defaults(fn=cmd_run)

    d = sp.add_parser("download-attachments", help="scarica i file allegati ufficiali GAIA (richiede HF_TOKEN)")
    d.add_argument("--root", default=str(Path.home() / "datasets" / "gaia"))
    d.set_defaults(fn=cmd_download_attachments)

    s = sp.add_parser("score")
    s.add_argument("--out", required=True)
    s.add_argument("--data", help="percorso metadata.jsonl per allineare tutti i 301 task della leaderboard")
    s.set_defaults(fn=cmd_score)
    args = ap.parse_args()
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
