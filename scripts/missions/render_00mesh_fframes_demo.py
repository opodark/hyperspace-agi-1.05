# SPDX-License-Identifier: Apache-2.0
"""Demo motion-graphics 1080p/30fps per `00mesh HyperSpace` (stile `fframes` /
signal-lab) renderizzata 100% in locale con supersampling anti-aliasing + ffmpeg.

Nota: usa il nostro stack locale (Pillow + numpy + ffmpeg) senza richiedere
l'installazione di cmake/pkg-config/Skia per il runtime Rust `fframes`.

Uso:
    .venv/bin/python scripts/missions/render_00mesh_fframes_demo.py \
        --output data/video/00mesh_hyperspace_demo.mp4
"""

from __future__ import annotations

import argparse
import math
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H = 1920, 1080
FPS = 30
DUR = 12.0
TOTAL_FRAMES = int(FPS * DUR)

BG = (6, 9, 17)
PANEL = (14, 20, 34)
BORDER = (46, 62, 92)
TEXT = (243, 246, 251)
MUTED = (132, 148, 176)
CYAN = (0, 229, 255)
VIOLET = (157, 107, 255)
GREEN = (0, 230, 138)
AMBER = (255, 176, 32)

REPO_ROOT = Path(__file__).resolve().parents[2]
AUDIO_LIB = (
    REPO_ROOT
    / "vendor/stickman-video-director/skills/directing-stickman-videos/assets/b-audio-library/audio"
)
SANS_CANDIDATES = (
    "/System/Library/Fonts/SFNS.ttf",
    "/System/Library/Fonts/HelveticaNeue.ttc",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
)
MONO_CANDIDATES = (
    "/System/Library/Fonts/SFNSMono.ttf",
    "/System/Library/Fonts/Menlo.ttc",
)


def load_font(candidates, size: int) -> ImageFont.FreeTypeFont:
    for p in candidates:
        if Path(p).is_file():
            try:
                return ImageFont.truetype(p, size=size)
            except OSError:
                continue
    return ImageFont.load_default()


def clamp(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, x))


def ease_out_cubic(x: float) -> float:
    x = clamp(x)
    return 1.0 - (1.0 - x) ** 3


def ease_out_back(x: float) -> float:
    x = clamp(x)
    c1 = 1.70158
    c3 = c1 + 1.0
    return 1.0 + c3 * (x - 1.0) ** 3 + c1 * (x - 1.0) ** 2


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def blend(c1, c2, t: float):
    t = clamp(t)
    return tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(len(c1)))


def draw_glow_circle(overlay: ImageDraw.ImageDraw, cx: float, cy: float, r: float, color, max_alpha: int) -> None:
    steps = 8
    for i in range(steps, 0, -1):
        frac = i / steps
        rr = r * frac
        a = int(max_alpha * (1.0 - frac * 0.85) ** 2 / (steps * 0.38))
        if a <= 0:
            continue
        overlay.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), fill=(*color, min(255, a)))


def draw_grid(draw: ImageDraw.ImageDraw, t: float) -> None:
    step = 90
    ox = int((t * 14) % step)
    oy = int((t * 9) % step)
    for x in range(-step + ox, W + step, step):
        for y in range(-step + oy, H + step, step):
            d = math.hypot(x - W / 2, y - H / 2)
            fade = clamp(1.0 - d / 1120.0)
            if fade <= 0.05:
                continue
            r = 2 if fade < 0.6 else 3
            col = blend(BG, (52, 74, 112), fade * 0.85)
            draw.ellipse((x - r, y - r, x + r, y + r), fill=col)


def draw_node_card(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    w: float,
    h: float,
    title: str,
    subtitle: str,
    accent,
    alpha: float,
    fonts: dict,
) -> None:
    if alpha <= 0.01:
        return
    x0, y0, x1, y1 = cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2
    border_col = blend(BG, accent, alpha * 0.75)
    bg_col = blend(BG, PANEL, alpha)
    txt_col = blend(BG, TEXT, alpha)
    sub_col = blend(BG, MUTED, alpha)
    draw.rounded_rectangle((x0, y0, x1, y1), radius=22, fill=bg_col, outline=border_col, width=3)
    # Status dot
    dx, dy = x0 + 28, y0 + 34
    draw.ellipse((dx - 6, dy - 6, dx + 6, dy + 6), fill=blend(BG, accent, alpha))
    draw.text((x0 + 48, y0 + 34), title, font=fonts["card_title"], fill=txt_col, anchor="lm")
    draw.text((x0 + 28, y0 + 74), subtitle, font=fonts["card_sub"], fill=sub_col, anchor="lm")


def draw_packet(draw: ImageDraw.ImageDraw, p0, p1, phase: float, color) -> None:
    u = phase % 1.0
    px = lerp(p0[0], p1[0], u)
    py = lerp(p0[1], p1[1], u)
    tx = lerp(p0[0], p1[0], max(0.0, u - 0.14))
    ty = lerp(p0[1], p1[1], max(0.0, u - 0.14))
    draw.line((tx, ty, px, py), fill=color, width=5)
    draw.ellipse((px - 7, py - 7, px + 7, py + 7), fill=TEXT, outline=color, width=3)


def render_frame(frame_idx: int, fonts: dict) -> Image.Image:
    t = frame_idx / FPS
    img = Image.new("RGBA", (W, H), (*BG, 255))
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow)

    # Ambient moving glow orbs
    gx1 = W * 0.25 + math.sin(t * 0.55) * 140
    gy1 = H * 0.28 + math.cos(t * 0.42) * 70
    gx2 = W * 0.78 + math.cos(t * 0.48) * 120
    gy2 = H * 0.72 + math.sin(t * 0.37) * 65
    draw_glow_circle(gdraw, gx1, gy1, 460, CYAN, 58)
    draw_glow_circle(gdraw, gx2, gy2, 480, VIOLET, 52)
    img = Image.alpha_composite(img, glow)
    draw = ImageDraw.Draw(img)

    # Subtle drifting dot grid
    draw_grid(draw, t)

    # Outer sleek frame + top-right live telemetry tag
    draw.rounded_rectangle((48, 42, W - 48, H - 56), radius=28, outline=(28, 38, 58), width=2)
    draw.text((88, 78), "HYPERSPACE · 00MESH", font=fonts["mono_sm"], fill=MUTED, anchor="lm")
    draw.text((W - 88, 78), f"FRAME {frame_idx:03d}/{TOTAL_FRAMES}  ·  {t:05.2f}s", font=fonts["mono_sm"], fill=CYAN, anchor="rm")

    # ── ACT 1: 0.0 - 3.2s — Boot [00] ─────────────────────────────────────────
    if t < 3.4:
        p_in = ease_out_back(t / 0.75)
        fade_out = 1.0 - ease_out_cubic((t - 2.7) / 0.65)
        a = clamp(fade_out)
        cx, cy = W / 2, H / 2 - 40

        # Expanding sonar rings
        for ring in range(3):
            rp = ((t * 0.85) + ring * 0.33) % 1.0
            rr = 95 + rp * 340
            ra = blend(BG, CYAN, (1.0 - rp) * 0.55 * a)
            draw.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), outline=ra, width=3)

        # Central [00] badge
        bw = 190 * p_in
        bh = 128 * p_in
        draw.rounded_rectangle(
            (cx - bw / 2, cy - bh / 2, cx + bw / 2, cy + bh / 2),
            radius=int(28 * max(0.3, p_in)),
            fill=blend(BG, PANEL, a),
            outline=blend(BG, CYAN, a),
            width=5,
        )
        draw.text((cx, cy - 2), "[00]", font=fonts["badge_xl"], fill=blend(BG, TEXT, a), anchor="mm")

        # Headline reveal
        p_txt = ease_out_cubic((t - 0.35) / 0.55)
        ty = cy + 165 + (1.0 - p_txt) * 32
        draw.text((cx, ty), "00mesh", font=fonts["hero"], fill=blend(BG, TEXT, p_txt * a), anchor="mm")
        p_sub = ease_out_cubic((t - 0.7) / 0.55)
        draw.text(
            (cx, ty + 78),
            "Local AI mesh · Mac M5 · OMEN · ASUS",
            font=fonts["sub"],
            fill=blend(BG, MUTED, p_sub * a),
            anchor="mm",
        )

    # ── ACT 2: 3.0 - 8.2s — Live Mesh Topology ────────────────────────────────
    if 2.95 <= t < 8.4:
        mt = t - 2.95
        fade_in = ease_out_cubic(mt / 0.5)
        fade_out = 1.0 - ease_out_cubic((t - 7.75) / 0.6)
        a = clamp(fade_in * fade_out)

        # Title header
        draw.text((W / 2, 165), "Un solo Control Plane per tutti i nodi", font=fonts["h2"], fill=blend(BG, TEXT, a), anchor="mm")
        draw.text((W / 2, 218), "Trasporto privato Tailscale · zero cloud obbligatorio", font=fonts["sub_sm"], fill=blend(BG, MUTED, a), anchor="mm")

        cx, cy = W / 2, H / 2 + 25
        satellites = [
            (cx - 520, cy - 170, "Mac M5 · Hub", "Control Plane :8085 · 16 GB", CYAN),
            (cx + 520, cy - 170, "OMEN · GPU", "RTX 3070 · 8 GB · CUDA sm_86", GREEN),
            (cx + 520, cy + 170, "ASUS · Worker", "Tailscale SSH · Batch & AI", VIOLET),
            (cx - 520, cy + 170, "Tray [00]", "App macOS nativa · Swift", AMBER),
        ]

        # Draw edges first
        for idx, (nx, ny, _title, _sub, col) in enumerate(satellites):
            ep = ease_out_cubic((mt - 0.15 - idx * 0.1) / 0.45)
            ex = lerp(cx, nx, ep)
            ey = lerp(cy, ny, ep)
            draw.line((cx, cy, ex, ey), fill=blend(BG, col, 0.45 * a), width=4)
            if ep > 0.85 and a > 0.25:
                draw_packet(draw, (cx, cy), (nx, ny), (t * 0.8 + idx * 0.25), blend(BG, col, a))
                draw_packet(draw, (nx, ny), (cx, cy), (t * 0.62 + idx * 0.4 + 0.5), blend(BG, TEXT, a * 0.8))

        # Central hub emblem
        hr = 98 + math.sin(t * 4.0) * 4
        draw.ellipse((cx - hr, cy - hr, cx + hr, cy + hr), fill=blend(BG, PANEL, a), outline=blend(BG, CYAN, a), width=6)
        draw.text((cx, cy - 12), "[00]", font=fonts["badge_lg"], fill=blend(BG, TEXT, a), anchor="mm")
        draw.text((cx, cy + 38), "MESH HUB", font=fonts["mono_xs"], fill=blend(BG, CYAN, a), anchor="mm")

        # Node cards
        for idx, (nx, ny, title, sub, col) in enumerate(satellites):
            cp = ease_out_cubic((mt - 0.25 - idx * 0.12) / 0.45)
            off_y = (1.0 - cp) * 28
            draw_node_card(draw, nx, ny + off_y, 380, 112, title, sub, col, cp * a, fonts)

        # Bottom feature pills
        pills = ["SIM + Harness²", "PdfCraft Gate", "LSC · FusedSearch", "applied: false"]
        pill_w = 270
        gap = 26
        total_w = len(pills) * pill_w + (len(pills) - 1) * gap
        start_x = (W - total_w) / 2
        for idx, label in enumerate(pills):
            pp = ease_out_cubic((mt - 0.9 - idx * 0.1) / 0.4)
            px = start_x + idx * (pill_w + gap)
            py = H - 172 + (1.0 - pp) * 18
            draw.rounded_rectangle(
                (px, py, px + pill_w, py + 52),
                radius=999,
                fill=blend(BG, PANEL, pp * a),
                outline=blend(BG, BORDER, pp * a),
                width=2,
            )
            draw.text((px + pill_w / 2, py + 26), label, font=fonts["mono_sm"], fill=blend(BG, CYAN if idx == 0 else TEXT, pp * a), anchor="mm")

    # ── ACT 3: 7.9 - 12.0s — Outro Lockup ─────────────────────────────────────
    if t >= 7.9:
        ot = t - 7.9
        p_in = ease_out_cubic(ot / 0.65)
        cx, cy = W / 2, H / 2 - 20

        # Subtle rotating orbital ring behind text
        for ring_r, speed, col in ((260, 0.9, CYAN), (330, -0.55, VIOLET)):
            draw.ellipse((cx - ring_r, cy - ring_r, cx + ring_r, cy + ring_r), outline=blend(BG, col, 0.25 * p_in), width=2)
            ang = ot * speed
            ox = cx + math.cos(ang) * ring_r
            oy = cy + math.sin(ang) * ring_r
            draw.ellipse((ox - 9, oy - 9, ox + 9, oy + 9), fill=blend(BG, col, p_in))

        draw.rounded_rectangle(
            (cx - 88, cy - 170, cx + 88, cy - 82),
            radius=22,
            fill=blend(BG, PANEL, p_in),
            outline=blend(BG, CYAN, p_in),
            width=4,
        )
        draw.text((cx, cy - 126), "[00]", font=fonts["badge_lg"], fill=blend(BG, TEXT, p_in), anchor="mm")
        draw.text((cx, cy - 10), "One Mesh. Zero Cloud Tax.", font=fonts["hero_sm"], fill=blend(BG, TEXT, p_in), anchor="mm")
        p_sub = ease_out_cubic((ot - 0.35) / 0.55)
        draw.text(
            (cx, cy + 72),
            "Local AI  ·  Verified Artifacts  ·  Human-Approved",
            font=fonts["sub"],
            fill=blend(BG, GREEN, p_sub),
            anchor="mm",
        )
        draw.text(
            (cx, cy + 148),
            "HyperSpace AGI 1.06  ·  http://127.0.0.1:8085/missions.html",
            font=fonts["mono_sm"],
            fill=blend(BG, MUTED, p_sub),
            anchor="mm",
        )

    # Bottom sleek timeline progress bar
    prog = clamp(t / DUR)
    bx0, bx1, by = 88, W - 88, H - 82
    draw.rounded_rectangle((bx0, by, bx1, by + 5), radius=3, fill=(28, 38, 58))
    draw.rounded_rectangle((bx0, by, bx0 + (bx1 - bx0) * prog, by + 5), radius=3, fill=CYAN)

    return img.convert("RGB")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("data/video/00mesh_hyperspace_demo.mp4"))
    args = parser.parse_args()
    out = args.output.resolve()
    out.parent.mkdir(parents=True, exist_ok=True)

    fonts = {
        "hero": load_font(SANS_CANDIDATES, 108),
        "hero_sm": load_font(SANS_CANDIDATES, 76),
        "h2": load_font(SANS_CANDIDATES, 54),
        "sub": load_font(SANS_CANDIDATES, 32),
        "sub_sm": load_font(SANS_CANDIDATES, 26),
        "badge_xl": load_font(MONO_CANDIDATES, 62),
        "badge_lg": load_font(MONO_CANDIDATES, 46),
        "card_title": load_font(SANS_CANDIDATES, 30),
        "card_sub": load_font(MONO_CANDIDATES, 20),
        "mono_sm": load_font(MONO_CANDIDATES, 21),
        "mono_xs": load_font(MONO_CANDIDATES, 17),
    }

    with tempfile.TemporaryDirectory(prefix="hs_00mesh_") as tmp:
        frames_dir = Path(tmp) / "frames"
        frames_dir.mkdir()
        for i in range(TOTAL_FRAMES):
            render_frame(i, fonts).save(frames_dir / f"f_{i:04d}.png", compress_level=1)

        swish = AUDIO_LIB / "artisticdude-swishes/swish-6.wav"
        stinger = AUDIO_LIB / "kenney-jingles/jingles_STEEL03.ogg"
        inputs = ["-framerate", str(FPS), "-i", str(frames_dir / "f_%04d.png")]
        filter_parts = []
        mix_labels = []
        idx = 1
        # Crisp synthetic ambient pad
        inputs.extend(["-f", "lavfi", "-t", f"{DUR:.2f}", "-i", "sine=frequency=55:sample_rate=48000"])
        filter_parts.append(
            f"[{idx}:a]volume=0.055,afade=t=in:st=0:d=1.0,afade=t=out:st={DUR-1.6:.2f}:d=1.5[pad]"
        )
        mix_labels.append("[pad]")
        idx += 1
        for path, delay_ms, vol, lbl in (
            (swish, 150, 0.40, "s0"),
            (swish, 2950, 0.45, "s1"),
            (swish, 7900, 0.42, "s2"),
            (stinger, 8250, 0.34, "st"),
        ):
            if path.is_file():
                inputs.extend(["-i", str(path)])
                filter_parts.append(f"[{idx}:a]atrim=0:2.2,adelay={delay_ms}|{delay_ms},volume={vol}[{lbl}]")
                mix_labels.append(f"[{lbl}]")
                idx += 1

        filter_parts.append(
            f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=longest:normalize=0,"
            f"loudnorm=I=-14:TP=-1.5:LRA=11[aout]"
        )
        subprocess.run(
            [
                "ffmpeg", "-y", *inputs,
                "-filter_complex", ";".join(filter_parts),
                "-map", "0:v", "-map", "[aout]",
                "-c:v", "libx264", "-preset", "medium", "-crf", "18",
                "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
                "-movflags", "+faststart", "-t", f"{DUR:.2f}",
                str(out),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration,size", "-of", "default=noprint_wrappers=1", str(out)],
        capture_output=True, text=True, check=True,
    )
    print(f"Video creato: {out}\n{probe.stdout.strip()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
