#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Generatore deterministico di clip video Talking-Head per Anna & Aurora (.mp4 / .webm alpha).

Converte un testo italiano (o un file WAV esistente) in una clip video animata a 30/60 fps
di `anna-fullbody.mavatar`, `anna.mavatar` o `aurora.mavatar` con lip-sync calcolato
fotogramma per fotogramma sull'ampiezza RMS dell'audio e avanzamento deterministico WebGL
(`manual: true` + `avatar.advance(1/fps, fps)`), pronta per la pubblicazione 9:16 o per
il compositing trasparente nel TikTok / Reel Editor (`integrations/tiktok_editor/app`).

Uso:
  # Clip verticale 9:16 pronta con sfondo cyber e voce Kokoro di Anna:
  .venv/bin/python scripts/anna_talking_reel.py \
    --text "Ciao! Sono Anna in versione figura intera su HyperSpace 00MESH!" \
    --avatar fullbody --out /tmp/anna-reel.mp4

  # Overlay trasparente VP9 alpha (.webm) per il Reel Editor:
  .venv/bin/python scripts/anna_talking_reel.py \
    --text "Benvenuti nel flusso sovrano!" \
    --avatar fullbody --transparent --out /tmp/anna-overlay.webm
"""

from __future__ import annotations

import argparse
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
from typing import List
import wave

ROOT = Path(__file__).resolve().parents[1]
KOKORO_PYTHON = ROOT / "data" / "kokoro-venv" / "bin" / "python"
KOKORO_MODEL = ROOT / "data" / "models" / "kokoro" / "kokoro-v1.0.onnx"
KOKORO_VOICES = ROOT / "data" / "models" / "kokoro" / "voices-v1.0.bin"
STUDIO_DIR = Path.home() / ".local" / "share" / "hyperspace-tools" / "mesh-avatar-studio"

AVATAR_MAP = {
    "bust": "web-node/assets/anna/anna.mavatar",
    "fullbody": "web-node/assets/anna/anna-fullbody.mavatar",
    "aurora": "web-node/assets/anna/aurora.mavatar",
}


def synthesize_speech_wav(text: str, voice: str, out_wav: Path) -> None:
    """Sintetizza un WAV mono 24kHz usando Kokoro ONNX locale (anna/aurora) o fallback macOS say."""
    if KOKORO_PYTHON.exists() and KOKORO_MODEL.exists() and KOKORO_VOICES.exists():
        code = """
import sys, soundfile as sf
from kokoro_onnx import Kokoro
k = Kokoro(sys.argv[1], sys.argv[2])
v_name = sys.argv[3]
text = sys.argv[4]
out_p = sys.argv[5]
if v_name == "aurora":
    style = 0.60 * k.get_voice_style("if_sara") + 0.40 * k.get_voice_style("bf_emma")
    speed = 0.94
else:
    style = 0.65 * k.get_voice_style("if_sara") + 0.35 * k.get_voice_style("af_sky")
    speed = 1.03
samples, sr = k.create(text, voice=style, speed=speed, lang="it")
sf.write(out_p, samples, sr, format="WAV")
"""
        res = subprocess.run(
            [str(KOKORO_PYTHON), "-c", code, str(KOKORO_MODEL), str(KOKORO_VOICES), voice, text, str(out_wav)],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        if res.returncode == 0 and out_wav.exists() and out_wav.stat().st_size > 1000:
            return

    if sys.platform == "darwin":
        with tempfile.NamedTemporaryFile(suffix=".aiff", delete=False) as af:
            aiff_p = af.name
        try:
            subprocess.run(["say", "-v", "Alice", "-o", aiff_p, text], check=True, timeout=30)
            subprocess.run(
                ["ffmpeg", "-y", "-i", aiff_p, "-ac", "1", "-ar", "24000", str(out_wav)],
                capture_output=True,
                check=True,
                timeout=30,
            )
            return
        finally:
            if os.path.exists(aiff_p):
                os.remove(aiff_p)

    raise RuntimeError("Nessun motore TTS locale disponibile per generare il WAV.")


def compute_frame_rms_envelope(wav_path: Path, fps: int, tail_seconds: float = 0.45) -> List[float]:
    """Calcola il livello vocale normalizzato (0..1) per ciascun fotogramma a `fps`."""
    import array

    with wave.open(str(wav_path), "rb") as wf:
        n_channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        framerate = wf.getframerate()
        n_frames = wf.getnframes()
        raw = wf.readframes(n_frames)

    if sampwidth != 2:
        raise ValueError(f"Formato WAV atteso 16-bit PCM, trovato {sampwidth * 8}-bit")

    samples = array.array("h")
    samples.frombytes(raw)
    if n_channels > 1:
        samples = samples[::n_channels]

    duration = len(samples) / float(framerate)
    total_video_frames = max(1, int(math.ceil((duration + tail_seconds) * fps)))
    samples_per_vframe = max(1, int(round(framerate / float(fps))))

    levels: List[float] = []
    for f_idx in range(total_video_frames):
        start = f_idx * samples_per_vframe
        end = min(len(samples), start + samples_per_vframe)
        if start >= len(samples) or end <= start:
            levels.append(0.0)
            continue
        chunk = samples[start:end]
        sum_sq = 0.0
        for s in chunk:
            norm = s / 32768.0
            sum_sq += norm * norm
        rms = math.sqrt(sum_sq / len(chunk))
        level = min(1.0, max(0.0, (rms - 0.012) * 4.4))
        levels.append(round(level, 4))
    return levels


class _SilentRepoHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def log_message(self, format: str, *args) -> None:  # noqa: A002
        return


def render_talking_video(
    avatar_key: str,
    wav_path: Path,
    out_path: Path,
    width: int = 720,
    height: int = 1280,
    fps: int = 30,
    expression: str = "smile",
    transparent: bool = False,
) -> Path:
    """Renderizza i frame WebGL deterministici in Chromium headless e codifica con ffmpeg."""
    if not shutil.which("ffmpeg"):
        raise RuntimeError("ffmpeg non trovato nel PATH.")
    if not (STUDIO_DIR / "node_modules" / "playwright").exists():
        raise RuntimeError(f"Playwright non trovato in {STUDIO_DIR}.")

    levels = compute_frame_rms_envelope(wav_path, fps=fps)
    mavatar_rel = AVATAR_MAP[avatar_key]

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), _SilentRepoHandler)
    port = httpd.server_address[1]
    srv_thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    srv_thread.start()

    tmp_dir = Path(tempfile.mkdtemp(prefix="anna-reel-frames-"))
    try:
        render_mjs = tmp_dir / "render_frames.mjs"
        levels_json = tmp_dir / "levels.json"
        levels_json.write_text(json.dumps(levels), encoding="utf-8")

        pw_entry = STUDIO_DIR / "node_modules" / "playwright" / "index.mjs"
        render_mjs.write_text(
            f"""
import {{ chromium }} from {json.dumps(pw_entry.as_uri())};
import {{ readFileSync, writeFileSync }} from 'node:fs';
import {{ join }} from 'node:path';

const levels = JSON.parse(readFileSync({json.dumps(str(levels_json))}, 'utf8'));
const outDir = {json.dumps(str(tmp_dir))};
const width = {width};
const height = {height};
const fps = {fps};
const transparent = {str(transparent).lower()};

const browser = await chromium.launch({{
  headless: true,
  args: ['--use-gl=angle', '--use-angle=swiftshader']
}});
const page = await browser.newPage({{ viewport: {{ width, height }} }});
const bgCss = transparent
  ? 'transparent'
  : 'radial-gradient(circle at 50% 32%, rgba(168,85,247,0.28), transparent 60%), radial-gradient(circle at 60% 78%, rgba(87,230,217,0.16), transparent 55%), #050814';

await page.goto('http://127.0.0.1:{port}/web-node/anna-live.html?hud=0', {{ waitUntil: 'domcontentloaded' }});
await page.setContent(`<!doctype html><html><head><style>
  * {{ margin:0; padding:0; box-sizing:border-box; }}
  html, body {{ width:${{width}}px; height:${{height}}px; overflow:hidden; background:${{bgCss}}; display:flex; align-items:flex-end; justify-content:center; }}
  canvas {{ width:100%; height:96%; object-fit:contain; }}
</style></head><body><canvas id="c" width="${{width}}" height="${{height}}"></canvas></body></html>`);

await page.evaluate(async ({{ mavatarUrl, expr }}) => {{
  const mod = await import('http://127.0.0.1:{port}/vendor/mesh-avatar/dist/mesh-avatar.js');
  const pkg = await mod.openAvatar(mavatarUrl);
  const canvas = document.getElementById('c');
  const av = await mod.createMeshAvatar(canvas, {{
    rig: pkg.rig,
    assets: pkg.assets,
    lipSync: pkg.manifest?.lipSync,
    expressions: pkg.manifest?.expressions,
    manual: true,
    fit: 'contain',
    padTop: 0.03,
    padSide: 0.04
  }});
  av.setAutoIdle(true);
  av.setExpression(expr);
  av.setOverlays(['cyber_hud']);
  av.setLighting({{
    enabled: true, x: -0.34, y: 0.24, z: 0.52,
    color: 0x57e6d9, ambientColor: 0xa855f7,
    strength: 0.58, intensity: 0.78, ambient: 0.52,
    mode: 'soft', shadow: false, reach: 1.25, softness: 0.5, specular: 0.16, rim: 0.48, detail: 0.35
  }});
  av.setSpeaking(true);
  window.__reelAvatar = av;
}}, {{
  mavatarUrl: 'http://127.0.0.1:{port}/{mavatar_rel}',
  expr: {json.dumps(expression)}
}});

const ext = transparent ? 'png' : 'jpg';
let smoothV = 0;
for (let i = 0; i < levels.length; i++) {{
  const lv = levels[i];
  smoothV += (lv - smoothV) * 0.35;
  const t = i / fps;
  await page.evaluate(({{ lv, smoothV, t, dt, fpsVal }}) => {{
    const ws = Math.sin(t * 0.78) * 0.46 + Math.sin(t * 0.33 + 1.2) * 0.22;
    window.__reelAvatar.setParameters({{
      angleX: Math.sin(t * 2.4 + 0.5) * smoothV * 4.2 + Math.sin(t * 0.41) * 1.8,
      angleY: smoothV * (-3.6 + Math.sin(t * 5.8) * 2.8) + Math.cos(t * 0.57) * 1.2,
      angleZ: Math.sin(t * 0.51 + 0.4) * 2.6 + Math.cos(t * 1.9) * smoothV * 2.6,
      bodyAngleX: Math.sin(t * 0.63 + 0.7) * 2.4 - ws * 2.2,
      bodyAngleZ: -ws * 2.1 + Math.sin(t * 0.44) * 1.0,
      weightShift: ws,
      browY: Math.min(1, smoothV * 0.38),
      eyeSmile: smoothV > 0.12 ? Math.min(0.42, smoothV * 0.24) : 0
    }}, 0.78);
    window.__reelAvatar.setVoiceLevel(lv);
    if (lv <= 0.005) window.__reelAvatar.setSpeaking(false);
    else window.__reelAvatar.setSpeaking(true);
    window.__reelAvatar.advance(dt, fpsVal);
  }}, {{ lv, smoothV, t, dt: 1 / fps, fpsVal: fps }});

  const name = `frame_${{String(i).padStart(5, '0')}}.${{ext}}`;
  await page.screenshot({{
    path: join(outDir, name),
    type: transparent ? 'png' : 'jpeg',
    quality: transparent ? undefined : 92,
    omitBackground: transparent
  }});
}}
await browser.close();
""",
            encoding="utf-8",
        )

        subprocess.run(
            ["node", str(render_mjs)],
            cwd=str(STUDIO_DIR),
            check=True,
            timeout=300,
        )

        out_path.parent.mkdir(parents=True, exist_ok=True)
        ext = "png" if transparent else "jpg"
        pattern = str(tmp_dir / f"frame_%05d.{ext}")

        if transparent or out_path.suffix.lower() == ".webm":
            ffmpeg_cmd = [
                "ffmpeg", "-y",
                "-framerate", str(fps),
                "-i", pattern,
                "-i", str(wav_path),
                "-c:v", "libvpx-vp9",
                "-pix_fmt", "yuva420p",
                "-b:v", "2M",
                "-c:a", "libopus",
                "-shortest",
                str(out_path),
            ]
        else:
            ffmpeg_cmd = [
                "ffmpeg", "-y",
                "-framerate", str(fps),
                "-i", pattern,
                "-i", str(wav_path),
                "-c:v", "libx264",
                "-pix_fmt", "yuv420p",
                "-crf", "20",
                "-preset", "fast",
                "-c:a", "aac",
                "-b:a", "160k",
                "-movflags", "+faststart",
                "-shortest",
                str(out_path),
            ]

        subprocess.run(ffmpeg_cmd, capture_output=True, check=True, timeout=180)
        return out_path
    finally:
        httpd.shutdown()
        shutil.rmtree(tmp_dir, ignore_errors=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="Generatore video Talking-Head per Reel di Anna & Aurora")
    parser.add_argument("--text", type=str, default="", help="Testo italiano da far pronunciare all'avatar")
    parser.add_argument("--audio", type=Path, default=None, help="File WAV 16-bit mono/stereo opzionale già pronto")
    parser.add_argument("--avatar", choices=("fullbody", "bust", "aurora"), default="fullbody")
    parser.add_argument("--expression", default="smile", choices=("neutral", "smile", "shy", "surprise", "halfLidded", "wink"))
    parser.add_argument("--width", type=int, default=720)
    parser.add_argument("--height", type=int, default=1280)
    parser.add_argument("--fps", type=int, default=30)
    parser.add_argument("--transparent", action="store_true", help="Esporta .webm VP9 con canale alpha trasparente")
    parser.add_argument("--out", type=Path, required=True, help="Percorso video di output (.mp4 o .webm)")
    args = parser.parse_args()

    if not args.text and not args.audio:
        parser.error("Specifica almeno --text oppure --audio.")

    cleanup_wav = False
    wav_path = args.audio
    if wav_path is None:
        fd, tmp_wav = tempfile.mkstemp(suffix=".wav", prefix="anna-tts-")
        os.close(fd)
        wav_path = Path(tmp_wav)
        cleanup_wav = True
        voice = "aurora" if args.avatar == "aurora" else "anna"
        synthesize_speech_wav(args.text, voice=voice, out_wav=wav_path)

    try:
        out = render_talking_video(
            avatar_key=args.avatar,
            wav_path=wav_path,
            out_path=args.out.resolve(),
            width=args.width,
            height=args.height,
            fps=args.fps,
            expression=args.expression,
            transparent=args.transparent or args.out.suffix.lower() == ".webm",
        )
        print(json.dumps({"status": "ok", "output": str(out), "bytes": out.stat().st_size, "avatar": args.avatar}))
        return 0
    finally:
        if cleanup_wav and wav_path and wav_path.exists():
            wav_path.unlink(missing_ok=True)


if __name__ == "__main__":
    sys.exit(main())
