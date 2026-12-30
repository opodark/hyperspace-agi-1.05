# SPDX-License-Identifier: Apache-2.0
"""Renderizza un breve video stickman in stile B9 Whiteboard (1920x1080, 24fps)
che spiega HyperSpace in modo simpatico, usando solo codice locale + ffmpeg
+ cue audio bundled di `vendor/stickman-video-director` ($0 costo API).

Uso:
    .venv/bin/python scripts/missions/render_hyperspace_stickman.py \
        --output data/video/hyperspace_stickman_explainer.mp4
"""

from __future__ import annotations

import argparse
import math
import subprocess
import tempfile
from pathlib import Path
from typing import List, Tuple

from PIL import Image, ImageDraw, ImageFont

W, H = 1920, 1080
FPS = 24

BG = (254, 254, 252)       # #FEFEFC whiteboard
INK = (30, 36, 48)         # dark marker ink
MUTED = (100, 116, 139)    # slate pencil
BLUE = (37, 99, 235)       # cobalt marker
RED = (225, 29, 72)        # coral marker
GREEN = (22, 163, 74)      # emerald marker
AMBER = (217, 119, 6)      # warm amber marker
SOFT_BLUE = (219, 234, 254)
SOFT_RED = (255, 228, 230)
SOFT_GREEN = (220, 252, 231)
SOFT_AMBER = (254, 243, 199)

REPO_ROOT = Path(__file__).resolve().parents[2]
AUDIO_LIB = (
    REPO_ROOT
    / "vendor/stickman-video-director/skills/directing-stickman-videos/assets/b-audio-library/audio"
)
FONT_CANDIDATES = (
    "/System/Library/Fonts/Supplemental/ChalkboardSE.ttc",
    "/System/Library/Fonts/Noteworthy.ttc",
    "/System/Library/Fonts/HelveticaNeue.ttc",
)

SCENES = [
    {
        "id": "chaos",
        "title": "Scena 1 · Il Caos",
        "voice": "Hai cinque agenti I A, tre computer, e zero idea di chi stia facendo cosa?",
        "caption": "5 agenti IA, 3 PC... e il caos totale?",
        "sfx": "record-scratch/160909__raccoonanimator__scratch-speed.wav",
        "sfx_delay": 0.15,
        "sfx_vol": 0.35,
    },
    {
        "id": "hub",
        "title": "Scena 2 · Arriva HyperSpace",
        "voice": "Ecco HyperSpace: un solo Control Plane che mette in riga Mac, Omen e Asus.",
        "caption": "HyperSpace [00]: 1 Control Plane per tutti i nodi",
        "sfx": "artisticdude-swishes/swish-6.wav",
        "sfx_delay": 0.05,
        "sfx_vol": 0.45,
    },
    {
        "id": "gate",
        "title": "Scena 3 · Il Gate Anti-Fuffa",
        "voice": "Se un agente consegna un P D F vuoto urlando fatto, il gate lo rimanda a casa.",
        "caption": "PDF vuoto? PdfCraft dice NO.",
        "sfx": "bf-cartoon-bounce/BounceYoFrankie.flac",
        "sfx_delay": 1.1,
        "sfx_vol": 0.38,
    },
    {
        "id": "sim",
        "title": "Scena 4 · Memoria che Impara",
        "voice": "Con Harness due e la memoria SIM, ogni errore diventa una lezione che non ripeti più.",
        "caption": "Harness2 + SIM: ogni errore diventa una lezione",
        "sfx": "artisticdude-swishes/swish-6.wav",
        "sfx_delay": 0.05,
        "sfx_vol": 0.42,
    },
    {
        "id": "local",
        "title": "Scena 5 · Tutto in Locale",
        "voice": "P D F veri, video stickman e zero abbonamenti assurdi: tutto gira in casa tua.",
        "caption": "Tutto in locale. Zero abbonamenti.",
        "sfx": "kenney-jingles/jingles_STEEL03.ogg",
        "sfx_delay": 0.1,
        "sfx_vol": 0.32,
    },
    {
        "id": "coffee",
        "title": "Scena 6 · Pausa Caffè",
        "voice": "Così i computer lavorano, e tu finalmente ti godi il caffè!",
        "caption": "I nodi lavorano. Tu ti prendi il caffè.",
        "sfx": "kevin-rimshot/bah-dum.wav",
        "sfx_delay": -1.1,  # relative to end of scene (computed below)
        "sfx_vol": 0.45,
    },
]


def load_font(size: int) -> ImageFont.FreeTypeFont:
    for path in FONT_CANDIDATES:
        if Path(path).is_file():
            try:
                return ImageFont.truetype(path, size=size)
            except OSError:
                continue
    return ImageFont.load_default()


def wobble(seed: int, amp: float = 2.0) -> Tuple[float, float]:
    """Deterministic gentle marker-boil offset."""
    return (
        math.sin(seed * 12.9898) * amp,
        math.cos(seed * 78.233) * amp,
    )


def draw_wobbly_line(
    draw: ImageDraw.ImageDraw,
    p1: Tuple[float, float],
    p2: Tuple[float, float],
    color=INK,
    width: int = 7,
    seed: int = 0,
    progress: float = 1.0,
) -> None:
    if progress <= 0:
        return
    progress = min(1.0, progress)
    x1, y1 = p1
    x2, y2 = x1 + (p2[0] - x1) * progress, y1 + (p2[1] - y1) * progress
    segs = max(2, int(math.hypot(x2 - x1, y2 - y1) / 36))
    pts = []
    for i in range(segs + 1):
        t = i / segs
        ox, oy = wobble(seed * 31 + i, 1.8)
        if i in (0, segs):
            ox *= 0.4
            oy *= 0.4
        pts.append((x1 + (x2 - x1) * t + ox, y1 + (y2 - y1) * t + oy))
    draw.line(pts, fill=color, width=width, joint="curve")
    # Rounded caps
    r = width / 2
    for px, py in (pts[0], pts[-1]):
        draw.ellipse((px - r, py - r, px + r, py + r), fill=color)


def draw_rounded_card(
    draw: ImageDraw.ImageDraw,
    box: Tuple[int, int, int, int],
    fill,
    outline=INK,
    width: int = 6,
    radius: int = 26,
    label: str = "",
    font=None,
    text_color=INK,
    sublabel: str = "",
    subfont=None,
) -> None:
    x0, y0, x1, y1 = box
    draw.rounded_rectangle((x0 + 8, y0 + 10, x1 + 8, y1 + 10), radius=radius, fill=(226, 232, 240))
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)
    if label and font:
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2 - (18 if sublabel else 0)
        draw.text((cx, cy), label, font=font, fill=text_color, anchor="mm")
    if sublabel and subfont:
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2 + 26
        draw.text((cx, cy), sublabel, font=subfont, fill=MUTED, anchor="mm")


def draw_stickman(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    scale: float = 1.0,
    pose: str = "idle",
    t: float = 0.0,
    seed: int = 1,
    color=INK,
    accent=BLUE,
) -> None:
    """Disegna uno stickman espressivo con contorno morbido stile B9."""
    s = scale
    w = max(5, int(8 * s))
    bob = math.sin(t * 4.5 + seed) * 4 * s
    head_r = 42 * s
    hx, hy = cx, cy - 115 * s + bob

    # Head fill + outline
    draw.ellipse((hx - head_r, hy - head_r, hx + head_r, hy + head_r), fill=BG, outline=color, width=w)
    # Eyes + mouth by pose
    eye_y = hy - 8 * s
    if pose == "panic":
        draw.ellipse((hx - 20 * s, eye_y - 9 * s, hx - 6 * s, eye_y + 9 * s), outline=color, width=4)
        draw.ellipse((hx + 6 * s, eye_y - 9 * s, hx + 20 * s, eye_y + 9 * s), outline=color, width=4)
        draw.ellipse((hx - 10 * s, hy + 10 * s, hx + 10 * s, hy + 28 * s), fill=RED, outline=color, width=3)
    elif pose == "proud":
        draw.arc((hx - 20 * s, eye_y - 6 * s, hx - 4 * s, eye_y + 10 * s), 190, 350, fill=color, width=4)
        draw.arc((hx + 4 * s, eye_y - 6 * s, hx + 20 * s, eye_y + 10 * s), 190, 350, fill=color, width=4)
        draw.arc((hx - 18 * s, hy + 4 * s, hx + 18 * s, hy + 26 * s), 10, 170, fill=color, width=4)
    elif pose == "chill":
        # Sunglasses!
        draw.rounded_rectangle((hx - 30 * s, eye_y - 8 * s, hx - 3 * s, eye_y + 10 * s), radius=4, fill=color)
        draw.rounded_rectangle((hx + 3 * s, eye_y - 8 * s, hx + 30 * s, eye_y + 10 * s), radius=4, fill=color)
        draw.line((hx - 4 * s, eye_y - 1 * s, hx + 4 * s, eye_y - 1 * s), fill=color, width=4)
        draw.arc((hx - 15 * s, hy + 8 * s, hx + 18 * s, hy + 24 * s), 10, 170, fill=color, width=4)
    else:
        draw.ellipse((hx - 17 * s, eye_y - 5 * s, hx - 7 * s, eye_y + 5 * s), fill=color)
        draw.ellipse((hx + 7 * s, eye_y - 5 * s, hx + 17 * s, eye_y + 5 * s), fill=color)
        draw.arc((hx - 14 * s, hy + 5 * s, hx + 14 * s, hy + 22 * s), 10, 170, fill=color, width=4)

    # Tiny scarf / badge accent on chest
    neck = (cx, hy + head_r)
    hip = (cx, cy + 32 * s + bob * 0.4)
    draw_wobbly_line(draw, neck, hip, color=color, width=w, seed=seed + 1)
    draw.ellipse((cx - 10 * s, neck[1] + 18 * s, cx + 10 * s, neck[1] + 38 * s), fill=accent)

    # Arms
    sh = (cx, neck[1] + 22 * s)
    if pose == "panic":
        wave = math.sin(t * 14) * 18 * s
        draw_wobbly_line(draw, sh, (cx - 72 * s, sh[1] - 48 * s + wave), color, w, seed + 2)
        draw_wobbly_line(draw, sh, (cx + 72 * s, sh[1] - 48 * s - wave), color, w, seed + 3)
    elif pose == "point_right":
        draw_wobbly_line(draw, sh, (cx - 52 * s, sh[1] + 32 * s), color, w, seed + 2)
        draw_wobbly_line(draw, sh, (cx + 95 * s, sh[1] - 18 * s + math.sin(t * 5) * 6 * s), color, w, seed + 3)
    elif pose == "cheer":
        lift = math.sin(t * 9) * 12 * s
        draw_wobbly_line(draw, sh, (cx - 66 * s, sh[1] - 62 * s + lift), color, w, seed + 2)
        draw_wobbly_line(draw, sh, (cx + 66 * s, sh[1] - 62 * s - lift), color, w, seed + 3)
    elif pose == "chill":
        draw_wobbly_line(draw, sh, (cx - 56 * s, sh[1] + 28 * s), color, w, seed + 2)
        draw_wobbly_line(draw, sh, (cx + 58 * s, sh[1] + 18 * s), color, w, seed + 3)
        # Coffee mug in right hand
        mx, my = cx + 68 * s, sh[1] + 6 * s
        draw.rounded_rectangle((mx - 14 * s, my - 12 * s, mx + 14 * s, my + 22 * s), radius=5, fill=SOFT_AMBER, outline=INK, width=4)
        for st in (-6, 4):
            sx = mx + st * s + math.sin(t * 5 + st) * 4 * s
            draw.arc((sx - 6 * s, my - 36 * s, sx + 6 * s, my - 16 * s), 180, 360, fill=MUTED, width=3)
    else:
        draw_wobbly_line(draw, sh, (cx - 54 * s, sh[1] + 36 * s), color, w, seed + 2)
        draw_wobbly_line(draw, sh, (cx + 54 * s, sh[1] + 36 * s), color, w, seed + 3)

    # Legs
    if pose == "chill":
        draw_wobbly_line(draw, hip, (cx - 42 * s, cy + 100 * s), color, w, seed + 4)
        draw_wobbly_line(draw, (cx - 42 * s, cy + 100 * s), (cx - 60 * s, cy + 145 * s), color, w, seed + 5)
        draw_wobbly_line(draw, hip, (cx + 52 * s, cy + 88 * s), color, w, seed + 6)
        draw_wobbly_line(draw, (cx + 52 * s, cy + 88 * s), (cx + 82 * s, cy + 122 * s), color, w, seed + 7)
    else:
        stride = math.sin(t * 6) * (10 * s if pose == "cheer" else 3 * s)
        draw_wobbly_line(draw, hip, (cx - 42 * s - stride, cy + 135 * s), color, w, seed + 4)
        draw_wobbly_line(draw, hip, (cx + 42 * s + stride, cy + 135 * s), color, w, seed + 5)


def ease_out(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return 1.0 - (1.0 - x) ** 3


def synthesize_voice(text: str, out_wav: Path, voice: str = "Alice") -> float:
    """Genera audio italiano pulito via macOS `say` + conversione a WAV 48kHz mono."""
    aiff = out_wav.with_suffix(".aiff")
    subprocess.run(["say", "-v", voice, "-r", "182", "-o", str(aiff), text], check=True)
    subprocess.run(
        ["ffmpeg", "-y", "-i", str(aiff), "-ar", "48000", "-ac", "1", str(out_wav)],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    aiff.unlink(missing_ok=True)
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(out_wav)],
        capture_output=True,
        text=True,
        check=True,
    )
    return float(probe.stdout.strip())


def draw_scene_frame(
    scene: dict,
    local_t: float,
    dur: float,
    boil_seed: int,
    fonts: dict,
) -> Image.Image:
    img = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(img)

    # Subtle whiteboard paper dots & outer hand-drawn frame
    for gx in range(90, W - 80, 140):
        for gy in range(90, H - 150, 140):
            draw.ellipse((gx - 2, gy - 2, gx + 2, gy + 2), fill=(228, 232, 238))
    draw.rounded_rectangle((46, 40, W - 46, H - 150), radius=34, outline=(203, 213, 225), width=4)

    # Top-left tiny badge + scene label
    draw.rounded_rectangle((84, 68, 174, 122), radius=14, fill=INK)
    draw.text((129, 95), "[00]", font=fonts["badge"], fill=BG, anchor="mm")
    draw.text((196, 95), scene["title"], font=fonts["kicker"], fill=MUTED, anchor="lm")

    sid = scene["id"]
    intro = ease_out(local_t / 0.65)

    if sid == "chaos":
        draw_stickman(draw, 440, 610, scale=1.25, pose="panic", t=local_t, seed=boil_seed, accent=RED)
        # Exploding messy sticky cards
        cards = [
            (780, 220, 1080, 350, "Agente #1", "Dove sei?", SOFT_RED),
            (1160, 190, 1490, 330, "Terminale", "ERRORE 500", SOFT_AMBER),
            (890, 420, 1230, 560, "Tab browser", "47 aperte", SOFT_BLUE),
            (1310, 400, 1650, 540, "Agente #4", "PDF vuoto!", SOFT_RED),
            (990, 620, 1340, 755, "3 Computer", "Non si parlano", SOFT_AMBER),
        ]
        # Draw lines FIRST (behind cards) so text stays crisp
        for idx, (x0, y0, x1, y1, title, sub, fill) in enumerate(cards):
            p = ease_out((local_t - idx * 0.14) / 0.35)
            if p <= 0:
                continue
            jx = math.sin(local_t * 9 + idx * 1.7) * 7
            jy = math.cos(local_t * 8 + idx * 2.3) * 6
            draw_wobbly_line(draw, (590, 510), (x0 + jx, (y0 + y1) / 2 + jy), RED, 5, boil_seed + idx, progress=p)
        for idx, (x0, y0, x1, y1, title, sub, fill) in enumerate(cards):
            p = ease_out((local_t - idx * 0.14) / 0.35)
            if p <= 0:
                continue
            jx = math.sin(local_t * 9 + idx * 1.7) * 7
            jy = math.cos(local_t * 8 + idx * 2.3) * 6
            draw_rounded_card(
                draw,
                (int(x0 + jx), int(y0 + jy), int(x1 + jx), int(y1 + jy)),
                fill=fill,
                label=title,
                sublabel=sub,
                font=fonts["card"],
                subfont=fonts["sub"],
            )

    elif sid == "hub":
        # Central Hub [00] + 3 neat nodes
        cx, cy = 1140, 470
        nodes = [
            (800, 280, "Mac M5", "Control Plane :8085", SOFT_BLUE),
            (1480, 280, "OMEN", "GPU · Tailscale OK", SOFT_GREEN),
            (1480, 660, "ASUS", "Worker · Tailscale OK", SOFT_GREEN),
            (800, 660, "Tray [00]", "App macOS nativa", SOFT_AMBER),
        ]
        for idx, (nx, ny, label, sub, fill) in enumerate(nodes):
            p = ease_out((local_t - 0.15 - idx * 0.12) / 0.45)
            draw_wobbly_line(draw, (cx, cy), (nx, ny), BLUE, 8, boil_seed + idx, progress=p)
            if p > 0.2:
                draw_rounded_card(
                    draw,
                    (nx - 165, ny - 65, nx + 165, ny + 65),
                    fill=fill,
                    outline=BLUE if idx == 0 else INK,
                    label=label,
                    sublabel=sub,
                    font=fonts["card"],
                    subfont=fonts["sub"],
                )
        # Hub circle
        r = int(95 * intro)
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=INK, outline=BLUE, width=8)
        if intro > 0.4:
            draw.text((cx, cy - 10), "[00]", font=fonts["hero_badge"], fill=BG, anchor="mm")
            draw.text((cx, cy + 40), "HUB", font=fonts["sub_light"], fill=(191, 219, 254), anchor="mm")
        draw_stickman(draw, 370, 600, scale=1.22, pose="point_right", t=local_t, seed=boil_seed, accent=BLUE)

    elif sid == "gate":
        draw_stickman(draw, 370, 610, scale=1.18, pose="proud", t=local_t, seed=boil_seed, accent=AMBER)
        draw.text((370, 360), "Agente: 'FATTO!'", font=fonts["card"], fill=INK, anchor="mm")
        # Blank PDF document in the center
        doc_box = (660, 220, 1020, 740)
        draw_rounded_card(draw, doc_box, fill=BG, outline=INK, width=7)
        draw.text((840, 310), "report.pdf", font=fonts["card"], fill=MUTED, anchor="mm")
        draw.text((840, 460), "(bianco totale)", font=fonts["sub"], fill=(148, 163, 184), anchor="mm")
        draw.text((840, 520), "0 caratteri estratti", font=fonts["sub"], fill=RED, anchor="mm")
        # Stamp slam after 1.0s
        if local_t >= 0.85:
            slam = ease_out((local_t - 0.85) / 0.18)
            stamp_y = int(420 + (1 - slam) * -120)
            draw.rounded_rectangle((620, stamp_y - 68, 1060, stamp_y + 68), radius=18, fill=SOFT_RED, outline=RED, width=10)
            draw.text((840, stamp_y), "NO! VUOTO", font=fonts["stamp"], fill=RED, anchor="mm")
        # PdfCraft gatekeeper stickman on the right
        draw_rounded_card(draw, (1240, 260, 1690, 450), fill=SOFT_BLUE, outline=BLUE, width=7, label="PdfCraft Gate", sublabel="controllo indipendente", font=fonts["card"], subfont=fonts["sub"])
        draw_wobbly_line(draw, (1240, 355), (1040, 420), RED, 8, boil_seed + 3, progress=ease_out((local_t - 0.5) / 0.35))
        draw_stickman(draw, 1465, 650, scale=1.08, pose="point_right", t=local_t, seed=boil_seed + 9, accent=GREEN)

    elif sid == "sim":
        # Loop diagram: Error -> Harness2 -> SIM -> Fixed OK!
        draw_stickman(draw, 350, 610, scale=1.18, pose="idle", t=local_t, seed=boil_seed, accent=GREEN)
        steps = [
            (610, 360, "Errore", "manca file.place", SOFT_RED, RED),
            (1030, 360, "Harness2", "Propose · Probe", SOFT_AMBER, AMBER),
            (1450, 360, "SIM", "EXPERIENCE.md", SOFT_BLUE, BLUE),
        ]
        for idx, (sx, sy, title, sub, fill, col) in enumerate(steps):
            p = ease_out((local_t - idx * 0.25) / 0.4)
            if p <= 0:
                continue
            draw_rounded_card(draw, (sx - 150, sy - 90, sx + 150, sy + 90), fill=fill, outline=col, width=7, label=title, sublabel=sub, font=fonts["card"], subfont=fonts["sub"])
            if idx < 2:
                draw_wobbly_line(draw, (sx + 155, sy), (sx + 265, sy), col, 9, boil_seed + idx, progress=p)
                draw.polygon([(sx + 270, sy), (sx + 245, sy - 16), (sx + 245, sy + 16)], fill=col)

        # Green payoff pill
        if local_t > 1.1:
            p_ok = ease_out((local_t - 1.1) / 0.35)
            y_ok = int(660 + (1 - p_ok) * 60)
            draw_rounded_card(draw, (740, y_ok - 80, 1460, y_ok + 80), fill=SOFT_GREEN, outline=GREEN, width=8, label="OK! Stesso errore mai più!", sublabel="idempotente · evidence_sha256", font=fonts["big"], subfont=fonts["sub"])

    elif sid == "local":
        draw_stickman(draw, 350, 610, scale=1.18, pose="cheer", t=local_t, seed=boil_seed, accent=GREEN)
        draw_stickman(draw, 1570, 610, scale=1.18, pose="cheer", t=local_t, seed=boil_seed + 5, accent=BLUE)
        tiles = [
            (610, 230, 930, 390, "DesignCraft", "PDF veri", SOFT_BLUE),
            (990, 230, 1310, 390, "PdfCraft", "verifica reale", SOFT_GREEN),
            (610, 440, 930, 600, "Stickman B9", "video locali", SOFT_AMBER),
            (990, 440, 1310, 600, "Explainer 3D", "Three.js", SOFT_BLUE),
        ]
        for idx, (x0, y0, x1, y1, title, sub, fill) in enumerate(tiles):
            p = ease_out((local_t - idx * 0.14) / 0.35)
            if p <= 0:
                continue
            dy = int((1 - p) * 45)
            draw_rounded_card(draw, (x0, y0 + dy, x1, y1 + dy), fill=fill, label=title, sublabel=sub, font=fonts["card"], subfont=fonts["sub"])
        # Big $0 API badge
        draw.rounded_rectangle((700, 660, 1220, 790), radius=30, fill=GREEN, outline=INK, width=7)
        draw.text((960, 725), "$0 API · Tutto in casa", font=fonts["big"], fill=BG, anchor="mm")

    elif sid == "coffee":
        draw_stickman(draw, 540, 610, scale=1.35, pose="chill", t=local_t, seed=boil_seed, accent=AMBER)
        # Recliner sofa doodle behind him
        draw.rounded_rectangle((380, 560, 690, 740), radius=30, fill=(241, 245, 249), outline=(148, 163, 184), width=5)
        draw_stickman(draw, 540, 610, scale=1.35, pose="chill", t=local_t, seed=boil_seed, accent=AMBER)
        draw_rounded_card(
            draw,
            (880, 250, 1640, 560),
            fill=SOFT_BLUE,
            outline=BLUE,
            width=8,
            label="HyperSpace AGI 1.06",
            sublabel="Mac M5 · OMEN · ASUS · [00]",
            font=fonts["hero"],
            subfont=fonts["card"],
        )
        draw_rounded_card(
            draw,
            (980, 620, 1540, 745),
            fill=SOFT_GREEN,
            outline=GREEN,
            width=7,
            label="Tu: relax e caffè!",
            font=fonts["big"],
        )

    # Bottom single-line rounded handwritten caption bar
    cap_text = scene["caption"]
    cap_box = (180, H - 122, W - 180, H - 36)
    draw.rounded_rectangle(cap_box, radius=24, fill=INK)
    draw.text((W / 2, H - 79), cap_text, font=fonts["caption"], fill=BG, anchor="mm")

    return img


def render_video(output_path: Path, voice: str = "Alice") -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fonts = {
        "badge": load_font(34),
        "hero_badge": load_font(62),
        "kicker": load_font(34),
        "card": load_font(40),
        "sub": load_font(28),
        "sub_light": load_font(26),
        "big": load_font(46),
        "hero": load_font(56),
        "stamp": load_font(62),
        "caption": load_font(42),
    }

    with tempfile.TemporaryDirectory(prefix="hs_stickman_") as tmp:
        tmp_dir = Path(tmp)
        frames_dir = tmp_dir / "frames"
        frames_dir.mkdir()

        # 1. Synthesize Italian voiceover per scene and build timeline
        scene_meta = []
        cursor = 0.0
        for idx, scene in enumerate(SCENES):
            wav = tmp_dir / f"voice_{idx}.wav"
            v_dur = synthesize_voice(scene["voice"], wav, voice=voice)
            # Small breathing room + punchline pause on last scene
            pad = 0.9 if idx == len(SCENES) - 1 else 0.45
            s_dur = max(3.0, v_dur + pad)
            scene_meta.append((scene, wav, cursor, s_dur))
            cursor += s_dur
        total_dur = cursor

        # 2. Render frames (boil seed changes every 4 frames -> authentic hand-drawn feel)
        frame_idx = 0
        for scene, _wav, _start, s_dur in scene_meta:
            n_frames = int(round(s_dur * FPS))
            for f in range(n_frames):
                local_t = f / FPS
                boil_seed = f // 4
                img = draw_scene_frame(scene, local_t, s_dur, boil_seed, fonts)
                img.save(frames_dir / f"frame_{frame_idx:05d}.png", compress_level=1)
                frame_idx += 1

        # 3. Mix voiceover + background music + bundled SFX via ffmpeg filter_complex
        bgm = AUDIO_LIB / "music/bgm-fluffing-a-duck.mp3"
        inputs = ["-framerate", str(FPS), "-i", str(frames_dir / "frame_%05d.png")]
        filter_parts: List[str] = []
        mix_labels: List[str] = []

        # Voice tracks
        in_idx = 1
        for i, (scene, wav, start, s_dur) in enumerate(scene_meta):
            inputs.extend(["-i", str(wav)])
            delay_ms = int(round((start + 0.12) * 1000))
            label = f"v{i}"
            filter_parts.append(f"[{in_idx}:a]adelay={delay_ms}|{delay_ms},volume=1.0[{label}]")
            mix_labels.append(f"[{label}]")
            in_idx += 1

        # BGM track
        if bgm.is_file():
            inputs.extend(["-stream_loop", "-1", "-i", str(bgm)])
            fade_out = max(0.0, total_dur - 1.5)
            filter_parts.append(
                f"[{in_idx}:a]atrim=0:{total_dur:.3f},volume=0.11,"
                f"afade=t=in:st=0:d=0.6,afade=t=out:st={fade_out:.3f}:d=1.4[bgm]"
            )
            mix_labels.append("[bgm]")
            in_idx += 1

        # SFX cues
        for i, (scene, _wav, start, s_dur) in enumerate(scene_meta):
            sfx_path = AUDIO_LIB / scene["sfx"]
            if not sfx_path.is_file():
                continue
            inputs.extend(["-i", str(sfx_path)])
            delay = scene["sfx_delay"]
            abs_t = start + (s_dur + delay if delay < 0 else delay)
            delay_ms = max(0, int(round(abs_t * 1000)))
            vol = scene["sfx_vol"]
            label = f"s{i}"
            filter_parts.append(f"[{in_idx}:a]atrim=0:2.0,adelay={delay_ms}|{delay_ms},volume={vol}[{label}]")
            mix_labels.append(f"[{label}]")
            in_idx += 1

        n_mix = len(mix_labels)
        filter_parts.append(
            f"{''.join(mix_labels)}amix=inputs={n_mix}:duration=longest:dropout_transition=0:normalize=0,"
            f"loudnorm=I=-14:TP=-1.5:LRA=11[aout]"
        )
        filter_complex = ";".join(filter_parts)

        cmd = [
            "ffmpeg",
            "-y",
            *inputs,
            "-filter_complex",
            filter_complex,
            "-map",
            "0:v",
            "-map",
            "[aout]",
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "20",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-movflags",
            "+faststart",
            "-t",
            f"{total_dur:.3f}",
            str(output_path),
        ]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    return output_path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("data/video/hyperspace_stickman_explainer.mp4"))
    parser.add_argument("--voice", default="Alice")
    args = parser.parse_args()
    out = render_video(args.output.resolve(), voice=args.voice)
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration,size", "-of", "default=noprint_wrappers=1", str(out)],
        capture_output=True,
        text=True,
        check=True,
    )
    print(f"Video creato: {out}\n{probe.stdout.strip()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
