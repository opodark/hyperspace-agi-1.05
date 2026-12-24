#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Render 13 selected Hamlet Modern MP4s: spinning vinyl + reactive bass/mids/highs spectrum + TOP star badge."""
from __future__ import annotations

import json
import math
import subprocess
import tempfile
import time
from pathlib import Path
from typing import List, Tuple

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT / "data" / "music" / "poetry_hiphop" / "hamlet_modern_endless"
COVER_PATH = ROOT / "data" / "music" / "poetry_hiphop" / "covers" / "hamlet_youtube_cover.png"
OUT_DIR = ROOT / "data" / "music" / "poetry_hiphop" / "hamlet_top13_videos"
FFMPEG = "/opt/homebrew/bin/ffmpeg"
FFPROBE = "/opt/homebrew/bin/ffprobe"

SELECTED: List[Tuple[str, bool]] = [
    ("hamlet_mod_014_045150_boombap_90s_east_mastered.mp3", False),
    ("hamlet_mod_016_050004_cinematic_boombap_92_mastered.mp3", False),
    ("hamlet_mod_017_050413_underground_detroit_96_mastered.mp3", False),
    ("hamlet_mod_046_070354_gospel_soul_hiphop_88_mastered.mp3", False),
    ("hamlet_mod_049_071554_gospel_soul_hiphop_88_mastered.mp3", False),
    ("hamlet_mod_054_073607_boombap_90s_east_mastered.mp3", False),
    ("hamlet_mod_059_075528_boombap_90s_east_mastered.mp3", False),
    ("hamlet_mod_060_075958_cinematic_boombap_92_mastered.mp3", False),
    ("hamlet_mod_063_081155_dark_trap_138_mastered.mp3", False),
    ("hamlet_mod_064_081526_gospel_soul_hiphop_88_mastered.mp3", False),
    ("hamlet_mod_065_082022_cinematic_boombap_92_mastered.mp3", False),
    ("hamlet_mod_072_084920_boombap_90s_east_mastered.mp3", True),
    ("hamlet_mod_083_093559_boombap_90s_east_mastered.mp3", True),
]


def _load_font(size: int) -> ImageFont.FreeTypeFont:
    for candidate in (
        "/System/Library/Fonts/Supplemental/Georgia Bold.ttf",
        "/System/Library/Fonts/HelveticaNeue.ttc",
        "/System/Library/Fonts/SFNS.ttf",
    ):
        if Path(candidate).exists():
            try:
                return ImageFont.truetype(candidate, size=size)
            except Exception:
                continue
    return ImageFont.load_default()


def _draw_star(draw: ImageDraw.ImageDraw, cx: float, cy: float, r_outer: float, r_inner: float, fill, outline) -> None:
    pts = []
    for i in range(10):
        ang = math.radians(-90 + i * 36)
        r = r_outer if i % 2 == 0 else r_inner
        pts.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
    draw.polygon(pts, fill=fill, outline=outline)


def _prepare_assets(tmp_dir: Path, title: str, subtitle: str, is_top: bool) -> Tuple[Path, Path]:
    w, h = 1920, 1080
    cx, cy = w // 2, h // 2 - 20
    disc_r = 340

    cover = Image.open(COVER_PATH).convert("RGB")
    side = max(w, h)
    bg = cover.resize((side, side), Image.Resampling.LANCZOS)
    bg = bg.crop(((side - w) // 2, (side - h) // 2, (side - w) // 2 + w, (side - h) // 2 + h))
    bg = bg.filter(ImageFilter.GaussianBlur(radius=48))
    bg = ImageEnhance.Brightness(bg).enhance(0.22)
    bg = ImageEnhance.Contrast(bg).enhance(1.18)

    vig = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    vd = ImageDraw.Draw(vig)
    for r in range(0, 180, 8):
        alpha = int(155 * (1 - r / 180.0))
        vd.rectangle([r, r, w - r, h - r], outline=(0, 0, 0, alpha), width=8)
    bg = Image.alpha_composite(bg.convert("RGBA"), vig)

    # Soft shadow behind vinyl
    shadow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    sd.ellipse([cx - disc_r - 18, cy - disc_r - 6, cx + disc_r + 18, cy + disc_r + 28], fill=(0, 0, 0, 190))
    bg = Image.alpha_composite(bg, shadow.filter(ImageFilter.GaussianBlur(radius=28)))

    draw = ImageDraw.Draw(bg)
    t_font = _load_font(38)
    s_font = _load_font(24)

    bb = draw.textbbox((0, 0), title, font=t_font)
    tw = bb[2] - bb[0]
    draw.text(((w - tw) // 2 + 2, 54), title, fill=(0, 0, 0, 180), font=t_font)
    draw.text(((w - tw) // 2, 52), title, fill=(247, 206, 122, 248), font=t_font)

    bb2 = draw.textbbox((0, 0), subtitle, font=s_font)
    sw = bb2[2] - bb2[0]
    draw.text(((w - sw) // 2, h - 78), subtitle, fill=(215, 215, 224, 215), font=s_font)

    # Golden TOP star badge in top-right corner
    if is_top:
        bx, by = w - 165, 92
        draw.rounded_rectangle([bx - 110, by - 36, bx + 110, by + 36], radius=36,
                               fill=(247, 198, 102, 240), outline=(255, 232, 168, 255), width=3)
        _draw_star(draw, bx - 58, by, 21, 9.5, fill=(20, 18, 12, 255), outline=(20, 18, 12, 255))
        b_font = _load_font(30)
        draw.text((bx - 22, by - 18), "TOP", fill=(20, 18, 12, 255), font=b_font)

    bg_path = tmp_dir / "bg.png"
    bg.convert("RGB").save(bg_path)

    # Spinning vinyl disc PNG (RGBA, transparent outside disc)
    d = disc_r * 2
    disc = Image.new("RGBA", (d, d), (0, 0, 0, 0))
    dd = ImageDraw.Draw(disc)
    c = disc_r
    dd.ellipse([0, 0, d - 1, d - 1], fill=(16, 16, 19, 255), outline=(72, 72, 82, 255), width=2)
    label_r = int(disc_r * 0.44)
    for r in range(disc_r - 10, label_r + 14, 3):
        tone = 24 + ((r * 7) % 10)
        dd.ellipse([c - r, c - r, c + r, c + r], outline=(tone, tone, tone + 3, 220), width=1)
    lbl_d = label_r * 2
    cov_sq = cover.convert("RGBA").resize((lbl_d, lbl_d), Image.Resampling.LANCZOS)
    mask = Image.new("L", (lbl_d, lbl_d), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, lbl_d - 1, lbl_d - 1], fill=255)
    disc.paste(cov_sq, (c - label_r, c - label_r), mask)
    dd.ellipse([c - label_r, c - label_r, c + label_r, c + label_r], outline=(212, 178, 108, 235), width=3)
    hole_r = max(12, int(disc_r * 0.042))
    dd.ellipse([c - hole_r, c - hole_r, c + hole_r, c + hole_r], fill=(12, 12, 14, 255), outline=(145, 145, 152, 255), width=2)

    disc_path = tmp_dir / "disc.png"
    disc.save(disc_path)
    return bg_path, disc_path


def _nice_label(filename: str) -> Tuple[str, str]:
    # e.g. hamlet_mod_072_084920_boombap_90s_east_mastered.mp3
    stem = filename.replace("_mastered.mp3", "")
    parts = stem.split("_")
    num = parts[2] if len(parts) > 2 else "000"
    style = " ".join(parts[4:]).upper() if len(parts) > 4 else "HIP-HOP"
    return f"HAMLET · TO BE OR NOT TO BE (#{num})", f"{style}  ·  00MESH AI Poetry"


def render_one(filename: str, is_top: bool) -> Path:
    t0 = time.time()
    audio_path = SRC_DIR / filename
    prefix = "TOP_" if is_top else ""
    out_mp4 = OUT_DIR / f"{prefix}{audio_path.stem}_spectrum_1080p.mp4"
    title, subtitle = _nice_label(filename)

    with tempfile.TemporaryDirectory(prefix="hamlet_spec_") as tmp:
        tmp_dir = Path(tmp)
        bg_path, disc_path = _prepare_assets(tmp_dir, title, subtitle, is_top)

        # Reactive spectrum bars behind the spinning vinyl (bass left -> mids center -> highs right)
        fc = (
            "[1:a]asplit=2[a_spec][a_out];"
            "[a_spec]showfreqs=s=1920x420:mode=bar:ascale=log:fscale=log:"
            "colors=#f7c666|#e89b3c|#fff0c4:win_size=2048:averaging=0.6,"
            "format=rgba,colorkey=0x000000:0.10:0.12,colorchannelmixer=aa=0.58[spec];"
            "[0:v][spec]overlay=0:310:format=auto[bg_spec];"
            "[2:v]format=rgba,rotate=t*2*PI/10:ow=760:oh=760:c=none[vdisc];"
            "[bg_spec][vdisc]overlay=(W-w)/2:(H-h)/2-20:format=auto:shortest=1[vout]"
        )

        cmd = [
            FFMPEG, "-y", "-v", "error",
            "-loop", "1", "-framerate", "30", "-i", str(bg_path),
            "-i", str(audio_path),
            "-loop", "1", "-framerate", "30", "-i", str(disc_path),
            "-filter_complex", fc,
            "-map", "[vout]", "-map", "[a_out]",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "19",
            "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "256k",
            "-shortest", "-movflags", "+faststart",
            str(out_mp4),
        ]
        subprocess.run(cmd, check=True)

    # Save YouTube sidecar
    sidecar = out_mp4.with_suffix(".youtube.json")
    sidecar.write_text(
        json.dumps(
            {
                "video_file": str(out_mp4),
                "audio_source": str(audio_path),
                "title": f"{'★ TOP · ' if is_top else ''}{title}",
                "is_top": is_top,
                "description": (
                    "🎧 24/7 AI Poetry Radio: https://www.zerozerocomputer.it/radio/\n"
                    "🌐 ZeroZeroComputer / 00MESH: https://www.zerozerocomputer.it\n"
                ),
                "language": "en",
                "tags": ["zerozerocomputer", "hamlet", "shakespeare", "hip hop", "rap", "ai music", "00mesh"],
                "privacy_status": "unlisted",
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    dt = time.time() - t0
    mb = out_mp4.stat().st_size / 1_000_000
    print(f"[OK] {'★ ' if is_top else ''}{out_mp4.name} ({mb:.1f} MB) in {dt:.1f}s", flush=True)
    return out_mp4


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    only_top_first = "--preview-top" in __import__("sys").argv
    items = [SELECTED[11]] if only_top_first else SELECTED
    for fn, is_top in items:
        render_one(fn, is_top)
    print(f"[DONE] Renderizzati {len(items)} video in {OUT_DIR}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
