#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Batch Spinning-Vinyl YouTube Video Generator (1080p 16:9 or 9:16 Shorts).

Prende uno o più file audio (.mp3/.flac/.wav) con la loro immagine di copertina
(estratta automaticamente dal tag ID3 embedded o dalla cartella covers/) e genera:
  1. Video MP4 Full HD con disco in vinile che gira in modo fluido (loop 360° lossless-copy,
     ~3-4 secondi per canzone su Apple Silicon con VideoToolbox!).
  2. Sidecar JSON `<slug>.youtube.json` pronto per lo script di pubblicazione YouTube
     (titolo, descrizione con crediti poeta + testo, tag, lingua, path MP4 e copertina).

Uso:
  # Renderizza i prossimi 5 brani della cartella vol2 non ancora convertiti
  .venv/bin/python scripts/render_vinyl_youtube_batch.py --limit 5

  # Renderizza un singolo brano
  .venv/bin/python scripts/render_vinyl_youtube_batch.py --input data/music/.../track.mp3

  # Renderizza in formato verticale 9:16 (YouTube Shorts / TikTok)
  .venv/bin/python scripts/render_vinyl_youtube_batch.py --limit 3 --vertical
"""
from __future__ import annotations

import argparse
import json
import math
import re
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_INPUT_DIR = ROOT / "data" / "music" / "poetry_hiphop" / "vol2_aesthetic_biomimesis"
DEFAULT_OUT_DIR = ROOT / "data" / "music" / "poetry_hiphop" / "youtube_videos"
FFMPEG = "/opt/homebrew/bin/ffmpeg"
FFPROBE = "/opt/homebrew/bin/ffprobe"


def _load_font(size: int) -> ImageFont.FreeTypeFont:
    for candidate in (
        "/System/Library/Fonts/Supplemental/Georgia Bold.ttf",
        "/System/Library/Fonts/Supplemental/Georgia.ttf",
        "/System/Library/Fonts/HelveticaNeue.ttc",
        "/System/Library/Fonts/SFNS.ttf",
    ):
        if Path(candidate).exists():
            try:
                return ImageFont.truetype(candidate, size=size)
            except Exception:
                continue
    return ImageFont.load_default()


def _probe_duration(audio_path: Path) -> float:
    proc = subprocess.run(
        [FFPROBE, "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(audio_path)],
        capture_output=True, text=True, check=False,
    )
    try:
        return float(proc.stdout.strip())
    except Exception:
        return 0.0


def _extract_cover(audio_path: Path, tmp_dir: Path) -> Optional[Path]:
    """Find cover art: 1) sibling covers/<stem>.png|.jpg, 2) embedded ID3 attached_pic."""
    covers_dir = audio_path.parent / "covers"
    for ext in (".png", ".jpg", ".jpeg", ".webp"):
        cand = covers_dir / f"{audio_path.stem}{ext}"
        if cand.exists() and cand.stat().st_size > 2000:
            return cand
        cand2 = audio_path.with_suffix(ext)
        if cand2.exists() and cand2.stat().st_size > 2000:
            return cand2

    # Extract embedded ID3 cover art via ffmpeg
    extracted = tmp_dir / f"{audio_path.stem}_embedded.jpg"
    proc = subprocess.run(
        [FFMPEG, "-y", "-v", "error", "-i", str(audio_path),
         "-an", "-vcodec", "copy", str(extracted)],
        capture_output=True, check=False,
    )
    if proc.returncode == 0 and extracted.exists() and extracted.stat().st_size > 2000:
        return extracted
    return None


def _make_fallback_cover(title: str, size: int = 768) -> Image.Image:
    """Elegant dark-gold procedural label if a track has no cover yet."""
    img = Image.new("RGB", (size, size), (18, 20, 28))
    draw = ImageDraw.Draw(img)
    for r in range(size // 2, 0, -6):
        c = int(18 + 26 * (1 - r / (size / 2)))
        draw.ellipse([size // 2 - r, size // 2 - r, size // 2 + r, size // 2 + r],
                     fill=(c, int(c * 0.9), int(c * 1.15)))
    draw.ellipse([48, 48, size - 48, size - 48], outline=(215, 175, 95), width=6)
    font = _load_font(42)
    short = (title[:28] + "…") if len(title) > 29 else title
    bb = draw.textbbox((0, 0), short, font=font)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    draw.text(((size - tw) // 2, (size - th) // 2 - 20), short, fill=(245, 222, 165), font=font)
    return img


def _parse_companion_md(audio_path: Path) -> Dict[str, Any]:
    """Read title, author, genre, language, bpm, and adapted lyrics from sibling .md."""
    md_path = audio_path.with_suffix(".md")
    meta: Dict[str, Any] = {
        "title": audio_path.stem.replace("_", " ").title(),
        "author": "Public Domain Poetry",
        "genre": "Experimental",
        "language": "en",
        "bpm": "",
        "lyrics": "",
    }
    if not md_path.exists():
        return meta

    text = md_path.read_text(encoding="utf-8", errors="ignore")
    for ln in text.splitlines():
        if ln.startswith("# ") and meta["title"] == audio_path.stem.replace("_", " ").title():
            meta["title"] = ln[2:].strip()
        elif ln.startswith("- **Autore**:"):
            m = re.search(r"`([^`]+)`", ln)
            if m:
                meta["author"] = m.group(1).strip()
        elif ln.startswith("- **Genere"):
            m = re.search(r"`([^`]+)`", ln)
            if m:
                meta["genre"] = m.group(1).strip()
        elif ln.startswith("- **Lingua**:"):
            m = re.search(r"`([^`]+)`", ln)
            if m:
                meta["language"] = m.group(1).strip()
            mb = re.search(r"\*\*BPM\*\*:\s*`([^`]+)`", ln)
            if mb:
                meta["bpm"] = mb.group(1).strip()

    if "## Testo Adattato" in text:
        meta["lyrics"] = text.split("## Testo Adattato", 1)[1].strip()
    return meta


def _build_background(cover: Image.Image, w: int, h: int, cx: int, cy: int, disc_r: int) -> Image.Image:
    side = max(w, h)
    resized = cover.resize((side, side), Image.Resampling.LANCZOS)
    x0 = (side - w) // 2
    y0 = (side - h) // 2
    bg = resized.crop((x0, y0, x0 + w, y0 + h))
    bg = bg.filter(ImageFilter.GaussianBlur(radius=46))
    bg = ImageEnhance.Brightness(bg).enhance(0.24)
    bg = ImageEnhance.Contrast(bg).enhance(1.15)

    vig = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    vd = ImageDraw.Draw(vig)
    for r in range(0, 180, 8):
        alpha = int(155 * (1 - r / 180.0))
        vd.rectangle([r, r, w - r, h - r], outline=(0, 0, 0, alpha), width=8)
    bg = Image.alpha_composite(bg.convert("RGBA"), vig)

    # Soft drop shadow under the vinyl disc
    shadow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    sd.ellipse([cx - disc_r - 18, cy - disc_r - 6, cx + disc_r + 18, cy + disc_r + 30], fill=(0, 0, 0, 185))
    shadow = shadow.filter(ImageFilter.GaussianBlur(radius=28))
    return Image.alpha_composite(bg, shadow)


def _build_vinyl_disc(cover: Image.Image, disc_r: int) -> Tuple[Image.Image, Image.Image]:
    """Return (rotatable_disc_rgba, static_specular_overlay_rgba)."""
    d = disc_r * 2
    disc = Image.new("RGBA", (d, d), (0, 0, 0, 0))
    dd = ImageDraw.Draw(disc)
    c = disc_r

    # Outer black vinyl body + subtle rim
    dd.ellipse([0, 0, d - 1, d - 1], fill=(16, 16, 19, 255), outline=(65, 65, 72, 255), width=2)
    # Micro-grooves
    label_r = int(disc_r * 0.44)
    for r in range(disc_r - 10, label_r + 14, 3):
        tone = 24 + ((r * 7) % 10)
        dd.ellipse([c - r, c - r, c + r, c + r], outline=(tone, tone, tone + 3, 210), width=1)

    # Circular cover art label in the center
    lbl_d = label_r * 2
    cov_sq = cover.convert("RGBA").resize((lbl_d, lbl_d), Image.Resampling.LANCZOS)
    mask = Image.new("L", (lbl_d, lbl_d), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, lbl_d - 1, lbl_d - 1], fill=255)
    disc.paste(cov_sq, (c - label_r, c - label_r), mask)

    # Gold ring around label + spindle hole
    dd.ellipse([c - label_r, c - label_r, c + label_r, c + label_r], outline=(212, 178, 108, 220), width=3)
    hole_r = max(12, int(disc_r * 0.042))
    dd.ellipse([c - hole_r, c - hole_r, c + hole_r, c + hole_r], fill=(12, 12, 14, 255), outline=(145, 145, 152, 255), width=2)

    # Static studio specular light sheen across vinyl grooves
    sheen = Image.new("RGBA", (d, d), (0, 0, 0, 0))
    shd = ImageDraw.Draw(sheen)
    for deg_center in (38, 218):
        for offset in range(-18, 19, 2):
            alpha = int(34 * (1 - abs(offset) / 19.0))
            a0 = math.radians(deg_center + offset)
            x1 = c + int((label_r + 12) * math.cos(a0))
            y1 = c + int((label_r + 12) * math.sin(a0))
            x2 = c + int((disc_r - 6) * math.cos(a0))
            y2 = c + int((disc_r - 6) * math.sin(a0))
            shd.line([x1, y1, x2, y2], fill=(255, 255, 255, alpha), width=6)
    sheen = sheen.filter(ImageFilter.GaussianBlur(radius=14))
    return disc, sheen


def _draw_header_footer(bg: Image.Image, title: str, subtitle: str, *, vertical: bool) -> Image.Image:
    w, h = bg.size
    canvas = bg.copy()
    draw = ImageDraw.Draw(canvas)
    title_font = _load_font(42 if vertical else 38)
    sub_font = _load_font(26 if vertical else 24)

    clean_title = title.upper()
    if len(clean_title) > (34 if vertical else 58):
        clean_title = clean_title[: (33 if vertical else 57)].rstrip() + "…"

    bb = draw.textbbox((0, 0), clean_title, font=title_font)
    tw = bb[2] - bb[0]
    y_title = 155 if vertical else 58
    draw.text(((w - tw) // 2 + 2, y_title + 2), clean_title, fill=(0, 0, 0, 180), font=title_font)
    draw.text(((w - tw) // 2, y_title), clean_title, fill=(247, 206, 122, 245), font=title_font)

    if subtitle:
        bb2 = draw.textbbox((0, 0), subtitle, font=sub_font)
        sw = bb2[2] - bb2[0]
        y_sub = (h - 210) if vertical else (h - 86)
        draw.text(((w - sw) // 2, y_sub), subtitle, fill=(215, 215, 224, 215), font=sub_font)

    return canvas


def render_track_video(
    audio_path: Path,
    out_mp4: Path,
    *,
    vertical: bool = False,
    fps: int = 30,
    rev_seconds: int = 10,
) -> Dict[str, Any]:
    """Render 1 seamless 360° vinyl loop and mux it to full audio duration via stream_loop."""
    t_start = time.time()
    w, h = (1080, 1920) if vertical else (1920, 1080)
    cx, cy = (w // 2, h // 2 - 40) if vertical else (w // 2, h // 2 + 12)
    disc_r = 390 if vertical else 365

    meta = _parse_companion_md(audio_path)
    duration = _probe_duration(audio_path)

    with tempfile.TemporaryDirectory(prefix="vinyl_yt_") as tmp:
        tmp_dir = Path(tmp)
        cover_path = _extract_cover(audio_path, tmp_dir)
        cover_img = Image.open(cover_path).convert("RGB") if cover_path else _make_fallback_cover(meta["title"])

        bg = _build_background(cover_img, w, h, cx, cy, disc_r)
        subtitle = f"{meta['author']}  ·  {meta['genre'].upper()}  ·  00MESH AI Poetry Radio"
        bg = _draw_header_footer(bg, meta["title"], subtitle, vertical=vertical)
        disc_rgba, sheen_rgba = _build_vinyl_disc(cover_img, disc_r)

        # 1. Encode a single seamless 360° rotation loop (fps * rev_seconds frames)
        loop_mp4 = tmp_dir / "vinyl_loop.mp4"
        n_frames = fps * rev_seconds
        cmd_loop = [
            FFMPEG, "-y", "-v", "error",
            "-f", "rawvideo", "-vcodec", "rawvideo",
            "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(fps),
            "-i", "-",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-g", str(fps),
            "-pix_fmt", "yuv420p",
            str(loop_mp4),
        ]
        proc = subprocess.Popen(cmd_loop, stdin=subprocess.PIPE)
        assert proc.stdin is not None
        px, py = cx - disc_r, cy - disc_r
        for i in range(n_frames):
            angle = -(360.0 * i / n_frames)
            rot = disc_rgba.rotate(angle, resample=Image.Resampling.BICUBIC)
            frame = bg.copy()
            frame.alpha_composite(rot, (px, py))
            frame.alpha_composite(sheen_rgba, (px, py))
            proc.stdin.write(frame.convert("RGB").tobytes())
        proc.stdin.close()
        if proc.wait() != 0:
            raise RuntimeError(f"ffmpeg loop encode failed for {audio_path.name}")

        # 2. Loop video losslessly (-c:v copy) to exact audio duration
        out_mp4.parent.mkdir(parents=True, exist_ok=True)
        cmd_mux = [
            FFMPEG, "-y", "-v", "error",
            "-stream_loop", "-1", "-i", str(loop_mp4),
            "-i", str(audio_path),
            "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "copy",
            "-c:a", "aac", "-b:a", "256k",
            "-shortest",
            "-movflags", "+faststart",
            str(out_mp4),
        ]
        subprocess.run(cmd_mux, check=True)

    # 3. Write YouTube upload metadata sidecar (.youtube.json)
    yt_meta = {
        "video_file": str(out_mp4),
        "audio_source": str(audio_path),
        "format": "shorts_9x16" if vertical else "youtube_16x9",
        "duration_s": round(duration, 2),
        "title": f"{meta['title']} [{meta['genre'].title()}] — 00MESH AI Poetry",
        "description": (
            f"🎧 Listen 24/7 & explore 00MESH / HyperSpace: https://www.zerozerocomputer.it/radio/\n"
            f"🌐 Main site: https://www.zerozerocomputer.it\n\n"
            f"Original Poem: {meta['title']}\n"
            f"Poet: {meta['author']} (Public Domain)\n"
            f"Style: {meta['genre']} | Language: {meta['language'].upper()}"
            + (f" | {meta['bpm']} BPM" if meta["bpm"] else "")
            + "\n\nProduced autonomously by HyperSpace / 00MESH Aesthetic Biomimesis Lab — zerozerocomputer.it\n\n"
            + (f"--- Lyrics ---\n{meta['lyrics']}\n" if meta["lyrics"] else "")
        ),
        "tags": [
            "zerozerocomputer", "poetry", "music", "ai music", meta["genre"], meta["author"],
            meta["language"], "vinyl", "00mesh", "hyperspace",
        ],
        "language": meta["language"],
        "privacy_status": "unlisted",
    }
    sidecar = out_mp4.with_suffix(".youtube.json")
    sidecar.write_text(json.dumps(yt_meta, indent=2, ensure_ascii=False), encoding="utf-8")

    elapsed = time.time() - t_start
    mb = out_mp4.stat().st_size / 1_000_000
    print(f"[OK] {out_mp4.name} ({mb:.1f} MB, {duration:.0f}s audio) in {elapsed:.1f}s -> {sidecar.name}", flush=True)
    return yt_meta


def main() -> int:
    parser = argparse.ArgumentParser(description="Batch Spinning-Vinyl YouTube MP4 Generator")
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT_DIR, help="File audio o cartella sorgente")
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR, help="Cartella output MP4 + .youtube.json")
    parser.add_argument("--limit", type=int, default=0, help="Max brani da renderizzare (0 = tutti)")
    parser.add_argument("--vertical", action="store_true", help="Formato verticale 9:16 (Shorts/TikTok)")
    parser.add_argument("--overwrite", action="store_true", help="Rigenera anche MP4 già esistenti")
    args = parser.parse_args()

    if args.input.is_file():
        audio_files = [args.input]
    else:
        audio_files = sorted(
            [p for p in args.input.iterdir() if p.suffix.lower() in {".mp3", ".flac", ".wav"} and p.stat().st_size > 100_000],
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )

    suffix = "_9x16.mp4" if args.vertical else "_1080p.mp4"
    rendered = 0
    for af in audio_files:
        out_mp4 = args.out_dir / f"{af.stem}{suffix}"
        if out_mp4.exists() and out_mp4.stat().st_size > 100_000 and not args.overwrite:
            continue
        render_track_video(af, out_mp4, vertical=args.vertical)
        rendered += 1
        if args.limit and rendered >= args.limit:
            break

    print(f"[DONE] Renderizzati {rendered} video in {args.out_dir}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
