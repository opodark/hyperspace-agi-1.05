#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Produttore della serie di Reel verticali 9:16 «Dentro HyperSpace · Spiegato da Anna».

Legge il piano editoriale strutturato in `data/anna-hyperspace-reel-episodes.json`
e genera per ciascuna puntata un video 9:16 pronto alla pubblicazione con:
- Voce neurale italiana Kokoro (`anna` e `aurora`, con pause naturali tra le scene)
- Avatar Mesh 2D a figura intera rilassata (`anna-fullbody.mavatar`) + cammeo `aurora.mavatar`
- Coreografia corporea conversazionale organica (contrapposto fianchi/gambe, cenni d'assenso,
  inclinazioni curiose della testa, sopracciglia espressive sul parlato)
- Regia multicamera automatica (`full` -> `bust` -> `closeup`)
- Badge concettuale HUD e sottotitoli dinamici sincronizzati nella safe-zone TikTok/Reels.

Uso:
  .venv/bin/python scripts/serie_reel_hyperspace_anna.py --list
  .venv/bin/python scripts/serie_reel_hyperspace_anna.py --episode 1
  .venv/bin/python scripts/serie_reel_hyperspace_anna.py --all --fps 24
"""

from __future__ import annotations

import argparse
import array
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
from typing import Any, Dict, List
import wave

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.anna_talking_reel import (  # noqa: E402
    AVATAR_MAP,
    ROOT,
    STUDIO_DIR,
    compute_frame_rms_envelope,
    synthesize_speech_wav,
)

DEFAULT_MANIFEST = ROOT / "data" / "anna-hyperspace-reel-episodes.json"
DEFAULT_OUT_DIR = ROOT / "data" / "reel-preview"


def split_caption_chunks(text: str, max_words: int = 7) -> List[str]:
    """Spezza una battuta in blocchi brevi leggibili per sottotitoli Reel 9:16."""
    words = text.strip().split()
    if not words:
        return []
    chunks: List[str] = []
    for i in range(0, len(words), max_words):
        chunks.append(" ".join(words[i : i + max_words]))
    return chunks


def concat_wavs_with_pause(wav_paths: List[Path], out_wav: Path, pause_sec: float = 0.32) -> List[float]:
    """Unisce i WAV delle scene inserendo una pausa naturale; restituisce le durate effettive per scena."""
    sample_rate = 24000
    all_samples = array.array("h")
    scene_durations: List[float] = []

    for idx, wp in enumerate(wav_paths):
        with wave.open(str(wp), "rb") as wf:
            sr = wf.getframerate()
            n_ch = wf.getnchannels()
            raw = wf.readframes(wf.getnframes())
        sample_rate = sr
        arr = array.array("h")
        arr.frombytes(raw)
        if n_ch > 1:
            arr = arr[::n_ch]

        pause_samples = int(sr * (pause_sec if idx < len(wav_paths) - 1 else 0.45))
        arr.extend([0] * pause_samples)
        all_samples.extend(arr)
        scene_durations.append(len(arr) / float(sr))

    with wave.open(str(out_wav), "wb") as out_wf:
        out_wf.setnchannels(1)
        out_wf.setsampwidth(2)
        out_wf.setframerate(sample_rate)
        out_wf.writeframes(all_samples.tobytes())

    return scene_durations


class _QuietHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def log_message(self, format: str, *args) -> None:  # noqa: A002
        return


def load_episodes(manifest_path: Path = DEFAULT_MANIFEST) -> Dict[str, Any]:
    return json.loads(manifest_path.read_text(encoding="utf-8"))


def render_episode(
    ep_data: Dict[str, Any],
    series_title: str,
    out_dir: Path = DEFAULT_OUT_DIR,
    width: int = 720,
    height: int = 1280,
    fps: int = 24,
) -> Path:
    """Sintetizza audio multi-scena e renderizza l'intera puntata 9:16 in MP4."""
    if not shutil.which("ffmpeg"):
        raise RuntimeError("ffmpeg richiesto per codificare il Reel.")
    pw_entry = STUDIO_DIR / "node_modules" / "playwright" / "index.mjs"
    if not pw_entry.exists():
        raise RuntimeError(f"Playwright non trovato in {pw_entry}")

    scenes = ep_data["scenes"]
    tmp_dir = Path(tempfile.mkdtemp(prefix=f"hyperspace-ep{ep_data['episode']:02d}-"))

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), _QuietHandler)
    port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()

    try:
        scene_wavs: List[Path] = []
        for idx, sc in enumerate(scenes):
            w_p = tmp_dir / f"scene_{idx:02d}.wav"
            voice = "aurora" if sc.get("speaker") == "aurora" else "anna"
            synthesize_speech_wav(sc["text"], voice=voice, out_wav=w_p)
            scene_wavs.append(w_p)

        master_wav = tmp_dir / "master.wav"
        durations = concat_wavs_with_pause(scene_wavs, master_wav, pause_sec=0.32)
        levels = compute_frame_rms_envelope(master_wav, fps=fps, tail_seconds=0.05)

        # Costruisci timeline frame per frame
        timeline: List[Dict[str, Any]] = []
        elapsed_acc = 0.0
        scene_bounds = []
        for sc, dur in zip(scenes, durations):
            chunks = split_caption_chunks(sc["text"], max_words=7)
            scene_bounds.append((elapsed_acc, elapsed_acc + dur, sc, chunks))
            elapsed_acc += dur

        for f_idx, lv in enumerate(levels):
            t_sec = f_idx / float(fps)
            chosen_sc = scenes[-1]
            caption = ""
            for t0, t1, sc, chunks in scene_bounds:
                if t_sec <= t1 or sc is scenes[-1]:
                    chosen_sc = sc
                    if chunks:
                        rel = max(0.0, min(0.999, (t_sec - t0) / max(0.1, (t1 - t0 - 0.25))))
                        c_idx = min(len(chunks) - 1, int(rel * len(chunks)))
                        caption = chunks[c_idx]
                    break
            timeline.append(
                {
                    "lv": lv,
                    "avatar": chosen_sc.get("avatar", "fullbody"),
                    "speaker": chosen_sc.get("speaker", "anna"),
                    "camera": chosen_sc.get("camera", "full"),
                    "expression": chosen_sc.get("expression", "smile"),
                    "badge": chosen_sc.get("badge", ""),
                    "caption": caption,
                }
            )

        timeline_path = tmp_dir / "timeline.json"
        timeline_path.write_text(json.dumps(timeline, ensure_ascii=False), encoding="utf-8")

        ep_num = int(ep_data["episode"])
        ep_title = ep_data["title"]
        used_avatars = sorted({sc.get("avatar", "fullbody") for sc in scenes})
        avatar_urls = {k: f"http://127.0.0.1:{port}/{AVATAR_MAP[k]}" for k in used_avatars}

        render_mjs = tmp_dir / "render_episode.mjs"
        render_mjs.write_text(
            f"""
import {{ chromium }} from {json.dumps(pw_entry.as_uri())};
import {{ readFileSync }} from 'node:fs';
import {{ join }} from 'node:path';

const timeline = JSON.parse(readFileSync({json.dumps(str(timeline_path))}, 'utf8'));
const avatarUrls = {json.dumps(avatar_urls)};
const outDir = {json.dumps(str(tmp_dir))};
const width = {width};
const height = {height};
const fps = {fps};

const browser = await chromium.launch({{
  headless: true,
  args: ['--use-gl=angle', '--use-angle=swiftshader']
}});
const page = await browser.newPage({{ viewport: {{ width, height }} }});

await page.goto('http://127.0.0.1:{port}/web-node/anna-live.html?hud=0', {{ waitUntil: 'domcontentloaded' }});
await page.setContent(`<!doctype html><html lang="it"><head><meta charset="utf-8"><style>
  * {{ margin:0; padding:0; box-sizing:border-box; font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif; }}
  html, body {{
    width:${{width}}px; height:${{height}}px; overflow:hidden; position:relative;
    background:
      radial-gradient(circle at 50% 28%, rgba(168,85,247,0.30), transparent 58%),
      radial-gradient(circle at 75% 78%, rgba(87,230,217,0.18), transparent 52%),
      linear-gradient(180deg, #050816 0%, #090e24 60%, #050814 100%);
    color:#f8fafc;
  }}
  .top-header {{
    position:absolute; top:46px; left:36px; right:36px; z-index:20;
    display:flex; flex-direction:column; gap:8px;
  }}
  .series-kicker {{
    display:inline-flex; align-self:flex-start; align-items:center; gap:8px;
    background:rgba(11,17,36,0.88); border:1px solid rgba(87,230,217,0.5);
    padding:6px 14px; border-radius:999px; font-size:13px; font-weight:800;
    letter-spacing:0.08em; color:#57e6d9; text-transform:uppercase;
  }}
  .ep-title {{
    font-size:28px; font-weight:900; line-height:1.18; color:#ffffff;
    text-shadow:0 4px 20px rgba(0,0,0,0.75);
  }}
  .concept-badge {{
    position:absolute; top:168px; left:36px; z-index:20;
    background:linear-gradient(135deg, rgba(79,70,229,0.88), rgba(147,51,234,0.88));
    border:1px solid rgba(216,180,254,0.65);
    padding:7px 15px; border-radius:10px; font-size:13.5px; font-weight:800;
    font-family:monospace; color:#fff; box-shadow:0 8px 24px rgba(0,0,0,0.45);
  }}
  .avatar-stage {{
    position:absolute; inset:0; display:flex; align-items:flex-end; justify-content:center;
    z-index:10; overflow:hidden;
  }}
  canvas.av-canvas {{
    width:100%; height:88%; object-fit:contain; display:none;
    transform-origin:50% 20%;
    filter:drop-shadow(0 18px 36px rgba(0,0,0,0.8));
  }}
  .caption-card {{
    position:absolute; left:34px; right:34px; bottom:88px; z-index:30;
    background:rgba(7,11,24,0.92);
    border:1.5px solid rgba(87,230,217,0.55);
    border-radius:18px; padding:18px 22px;
    box-shadow:0 14px 36px rgba(0,0,0,0.78), 0 0 24px rgba(87,230,217,0.16);
    text-align:center;
  }}
  .speaker-pill {{
    font-size:11px; font-weight:800; letter-spacing:0.1em; text-transform:uppercase;
    color:#a855f7; margin-bottom:6px; font-family:monospace;
  }}
  .speaker-pill.aurora {{ color:#57e6d9; }}
  .caption-text {{
    font-size:23px; font-weight:800; line-height:1.36; color:#ffffff;
  }}
</style></head><body>
  <div class="top-header">
    <div class="series-kicker">00MESH · {series_title} · EP.{ep_num:02d}</div>
    <div class="ep-title">{ep_title}</div>
  </div>
  <div id="badgeEl" class="concept-badge"></div>
  <div id="stageEl" class="avatar-stage"></div>
  <div class="caption-card">
    <div id="speakerEl" class="speaker-pill">ANNA · CO-PILOTA MESH</div>
    <div id="captionEl" class="caption-text"></div>
  </div>
</body></html>`);

await page.evaluate(async (urls) => {{
  const mod = await import('http://127.0.0.1:{port}/vendor/mesh-avatar/dist/mesh-avatar.js');
  const stageEl = document.getElementById('stageEl');
  window.__instances = {{}};
  for (const [key, url] of Object.entries(urls)) {{
    const c = document.createElement('canvas');
    c.width = {width};
    c.height = {height};
    c.className = 'av-canvas';
    stageEl.appendChild(c);
    const pkg = await mod.openAvatar(url);
    const av = await mod.createMeshAvatar(c, {{
      rig: pkg.rig,
      assets: pkg.assets,
      lipSync: pkg.manifest?.lipSync,
      expressions: pkg.manifest?.expressions,
      manual: true,
      fit: 'contain',
      padTop: 0.04,
      padSide: 0.04
    }});
    av.setAutoIdle(true);
    av.setOverlays(['cyber_hud']);
    av.setLighting({{
      enabled: true, x: -0.34, y: 0.24, z: 0.52,
      color: 0x57e6d9, ambientColor: 0xa855f7,
      strength: 0.58, intensity: 0.78, ambient: 0.52,
      mode: 'soft', shadow: false, reach: 1.25, softness: 0.5, specular: 0.16, rim: 0.48, detail: 0.35
    }});
    window.__instances[key] = {{ av, canvas: c, lastExpr: '' }};
  }}
}}, avatarUrls);

const CAM_MAP = {{
  full: 'translateY(0%) scale(1.0)',
  bust: 'translateY(21%) scale(1.68)',
  closeup: 'translateY(31%) scale(2.22)'
}};

let smoothV = 0;
for (let i = 0; i < timeline.length; i++) {{
  const step = timeline[i];
  smoothV += (step.lv - smoothV) * 0.36;
  const t = i / fps;

  await page.evaluate(({{ step, smoothV, t, dt, fpsVal, camCss }}) => {{
    for (const [k, obj] of Object.entries(window.__instances)) {{
      const active = k === step.avatar;
      obj.canvas.style.display = active ? 'block' : 'none';
      if (active) {{
        obj.canvas.style.transform = camCss;
        if (obj.lastExpr !== step.expression) {{
          obj.av.setExpression(step.expression);
          obj.lastExpr = step.expression;
        }}
        const ws = Math.sin(t * 0.82) * 0.48 + Math.sin(t * 0.35 + 1.1) * 0.22;
        obj.av.setParameters({{
          angleX: Math.sin(t * 2.3 + 0.4) * smoothV * 4.4 + Math.sin(t * 0.43) * 2.0,
          angleY: smoothV * (-3.8 + Math.sin(t * 5.6) * 2.9) + Math.cos(t * 0.55) * 1.3,
          angleZ: Math.sin(t * 0.49 + 0.4) * 2.8 + Math.cos(t * 1.85) * smoothV * 2.7,
          bodyAngleX: Math.sin(t * 0.61 + 0.6) * 2.5 - ws * 2.2,
          bodyAngleZ: -ws * 2.2 + Math.sin(t * 0.42) * 1.1,
          weightShift: ws,
          browY: Math.min(1, smoothV * 0.40),
          eyeSmile: smoothV > 0.12 ? Math.min(0.45, smoothV * 0.25) : 0
        }}, 0.80);
        obj.av.setVoiceLevel(step.lv);
        obj.av.setSpeaking(step.lv > 0.005);
        obj.av.advance(dt, fpsVal);
      }}
    }}
    document.getElementById('badgeEl').textContent = step.badge;
    const spEl = document.getElementById('speakerEl');
    spEl.textContent = step.speaker === 'aurora' ? '🌙 AURORA · SORELLA MAGGIORE' : '⚡ ANNA · CO-PILOTA 00MESH';
    spEl.classList.toggle('aurora', step.speaker === 'aurora');
    document.getElementById('captionEl').textContent = step.caption;
  }}, {{
    step,
    smoothV,
    t,
    dt: 1 / fps,
    fpsVal: fps,
    camCss: CAM_MAP[step.camera] || CAM_MAP.full
  }});

  const frameName = `frame_${{String(i).padStart(5, '0')}}.jpg`;
  await page.screenshot({{ path: join(outDir, frameName), type: 'jpeg', quality: 92 }});
}}
await browser.close();
""",
            encoding="utf-8",
        )

        subprocess.run(["node", str(render_mjs)], cwd=str(STUDIO_DIR), check=True, timeout=600)

        out_dir.mkdir(parents=True, exist_ok=True)
        out_mp4 = out_dir / f"dentro-hyperspace-{ep_data['slug']}.mp4"
        subprocess.run(
            [
                "ffmpeg", "-y",
                "-framerate", str(fps),
                "-i", str(tmp_dir / "frame_%05d.jpg"),
                "-i", str(master_wav),
                "-c:v", "libx264",
                "-pix_fmt", "yuv420p",
                "-crf", "20",
                "-preset", "fast",
                "-c:a", "aac",
                "-b:a", "160k",
                "-movflags", "+faststart",
                "-shortest",
                str(out_mp4),
            ],
            capture_output=True,
            check=True,
            timeout=240,
        )
        return out_mp4
    finally:
        httpd.shutdown()
        shutil.rmtree(tmp_dir, ignore_errors=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="Produttore Serie Reel 9:16 «Dentro HyperSpace con Anna»")
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument("--list", action="store_true", help="Elenca le puntate disponibili nel manifest")
    parser.add_argument("--episode", type=int, default=0, help="Numero della puntata da renderizzare (1..N)")
    parser.add_argument("--all", action="store_true", help="Renderizza tutte le puntate in sequenza")
    parser.add_argument("--width", type=int, default=720)
    parser.add_argument("--height", type=int, default=1280)
    parser.add_argument("--fps", type=int, default=24)
    args = parser.parse_args()

    data = load_episodes(args.manifest)
    episodes = data.get("episodes", [])

    if args.list:
        for ep in episodes:
            print(f"Ep.{ep['episode']:02d} [{ep['slug']}] — {ep['title']} ({len(ep['scenes'])} scene)")
        return 0

    targets = episodes if args.all else [ep for ep in episodes if int(ep["episode"]) == args.episode]
    if not targets:
        parser.error("Specifica --list, --episode <N> oppure --all.")

    results = []
    for ep in targets:
        out_p = render_episode(
            ep_data=ep,
            series_title=data.get("title", "Dentro HyperSpace"),
            out_dir=args.out_dir,
            width=args.width,
            height=args.height,
            fps=args.fps,
        )
        results.append({"episode": ep["episode"], "output": str(out_p), "bytes": out_p.stat().st_size})
        print(json.dumps(results[-1], ensure_ascii=False))

    return 0


if __name__ == "__main__":
    sys.exit(main())
