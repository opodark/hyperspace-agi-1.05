#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Build `public-site/radio/manifest.json` + covers + audio links for 00MESH AI Poetry Radio."""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SRC_DIR = ROOT / "data" / "music" / "poetry_hiphop"
DEFAULT_RADIO_DIR = ROOT / "public-site" / "radio"
FFMPEG = "/opt/homebrew/bin/ffmpeg"
FFPROBE = "/opt/homebrew/bin/ffprobe"


def _probe_duration(audio_path: Path) -> float:
    proc = subprocess.run(
        [FFPROBE, "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(audio_path)],
        capture_output=True, text=True, check=False,
    )
    try:
        return round(float(proc.stdout.strip()), 2)
    except Exception:
        return 0.0


def _infer_genre_from_stem(stem: str) -> str:
    s = stem.lower()
    if "trap" in s or "drill" in s:
        return "trap"
    if any(k in s for k in ("boombap", "hiphop", "hip_hop", "detroit", "gfunk", "jazzhop", "oldschool", "hamlet", "amleto", "shake_")):
        return "hiphop"
    if any(k in s for k in ("tekno", "techno", "dubstep", "goa", "house", "idm", "dnb", "synthwave")):
        return "electronic"
    if "jazz" in s:
        return "jazz"
    if "rock" in s:
        return "rock"
    if "mashup" in s:
        return "mashup"
    return "experimental"


def _parse_md(audio_path: Path) -> Dict[str, Any]:
    md_path = audio_path.with_suffix(".md")
    if not md_path.exists() and audio_path.stem.endswith("_mastered"):
        alt = audio_path.with_name(audio_path.stem[:-9] + ".md")
        if alt.exists():
            md_path = alt
    meta: Dict[str, Any] = {
        "title": audio_path.stem.replace("_mastered", "").replace("_", " ").title(),
        "author": "Public Domain",
        "genre": _infer_genre_from_stem(audio_path.stem),
        "language": "en",
        "bpm": 0,
        "lyrics": "",
        "original_text": "",
    }
    if not md_path.exists():
        return meta
    text = md_path.read_text(encoding="utf-8", errors="ignore")
    for ln in text.splitlines():
        if ln.startswith("# "):
            meta["title"] = ln[2:].strip()
        elif ln.startswith("- **Autore**:"):
            m = re.search(r"`([^`]+)`", ln)
            if m:
                meta["author"] = m.group(1).strip()
        elif ln.startswith("- **Genere"):
            m = re.search(r"`([^`]+)`", ln)
            if m:
                meta["genre"] = m.group(1).strip().lower()
        elif ln.startswith("- **Lingua**:"):
            m = re.search(r"`([^`]+)`", ln)
            if m:
                meta["language"] = m.group(1).strip().lower()
            mb = re.search(r"\*\*BPM\*\*:\s*`(\d+)`", ln)
            if mb:
                meta["bpm"] = int(mb.group(1))
        elif ln.startswith("- **BPM**:"):
            mb = re.search(r"`(\d+)`", ln)
            if mb:
                meta["bpm"] = int(mb.group(1))
            ml = re.search(r"\*\*Lingua\*\*:\s*`([^`]+)`", ln)
            if ml:
                meta["language"] = ml.group(1).strip().lower()
    if "## Poesia Originale" in text:
        m_orig = re.search(r"## Poesia Originale[^\n]*\n+```\n(.*?)\n```", text, re.S)
        if m_orig:
            meta["original_text"] = m_orig.group(1).strip()
    if "## Testo Adattato" in text:
        meta["lyrics"] = text.split("## Testo Adattato", 1)[1].strip()
    elif "## Testo" in text:
        meta["lyrics"] = text.split("## Testo", 1)[1].strip()
    return meta


def _ensure_cover(audio_path: Path, covers_out: Path) -> str:
    covers_out.mkdir(parents=True, exist_ok=True)
    dest = covers_out / f"{audio_path.stem}.jpg"
    if dest.exists() and dest.stat().st_size > 2000:
        return f"covers/{dest.name}"

    covers_src = audio_path.parent / "covers"
    for ext in (".jpg", ".jpeg", ".png", ".webp"):
        cand = covers_src / f"{audio_path.stem}{ext}"
        if cand.exists() and cand.stat().st_size > 2000:
            if ext in (".jpg", ".jpeg"):
                shutil.copy2(cand, dest)
                return f"covers/{dest.name}"
            subprocess.run(
                [FFMPEG, "-y", "-v", "error", "-i", str(cand), "-q:v", "4", str(dest)],
                check=False,
            )
            if dest.exists() and dest.stat().st_size > 2000:
                return f"covers/{dest.name}"

    # Fallback: extract embedded ID3 cover
    subprocess.run(
        [FFMPEG, "-y", "-v", "error", "-i", str(audio_path), "-an", "-vcodec", "copy", str(dest)],
        capture_output=True, check=False,
    )
    if dest.exists() and dest.stat().st_size > 2000:
        return f"covers/{dest.name}"

    # Fallback: shared Hamlet/Shakespeare cover art for Hamlet & Shakespeare tracks
    low = audio_path.stem.lower()
    hamlet_cov = ROOT / "data" / "music" / "poetry_hiphop" / "covers" / "hamlet_youtube_cover.png"
    if any(k in low for k in ("hamlet", "amleto", "shake_")) and hamlet_cov.exists():
        shared = covers_out / "hamlet_default.jpg"
        if not shared.exists():
            subprocess.run([FFMPEG, "-y", "-v", "error", "-i", str(hamlet_cov), "-q:v", "4", str(shared)], check=False)
        if shared.exists():
            return f"covers/{shared.name}"
    return ""


def main() -> int:
    parser = argparse.ArgumentParser(description="Build 00MESH AI Poetry Radio manifest.json")
    parser.add_argument("--src", type=Path, default=DEFAULT_SRC_DIR)
    parser.add_argument("--out", type=Path, default=DEFAULT_RADIO_DIR)
    parser.add_argument("--copy-audio", action="store_true", help="Copia gli MP3 invece di usare symlink")
    args = parser.parse_args()

    audio_out = args.out / "audio"
    covers_out = args.out / "covers"
    audio_out.mkdir(parents=True, exist_ok=True)
    covers_out.mkdir(parents=True, exist_ok=True)

    # Recursively gather MP3s, preferring *_mastered.mp3 over *_raw.mp3
    all_mp3s = sorted(
        [p for p in args.src.rglob("*.mp3") if p.stat().st_size > 100_000],
        key=lambda p: p.stat().st_mtime,
    )
    mastered_stems = {
        p.stem.replace("_mastered", "") for p in all_mp3s if p.stem.endswith("_mastered")
    }
    mp3s: List[Path] = []
    seen_names: set[str] = set()
    for p in all_mp3s:
        if p.stem.endswith("_raw") and p.stem.replace("_raw", "") in mastered_stems:
            continue
        if p.name in seen_names:
            continue
        seen_names.add(p.name)
        mp3s.append(p)

    tracks: List[Dict[str, Any]] = []
    total_dur = 0.0
    for mp3 in mp3s:
        dur = _probe_duration(mp3)
        if dur < 15.0:
            continue
        meta = _parse_md(mp3)
        cover_rel = _ensure_cover(mp3, covers_out)

        audio_link = audio_out / mp3.name
        if args.copy_audio:
            if not audio_link.exists():
                shutil.copy2(mp3, audio_link)
        else:
            if not audio_link.exists() and not audio_link.is_symlink():
                rel_target = os.path.relpath(mp3, audio_out)
                os.symlink(rel_target, audio_link)

        tracks.append({
            "id": mp3.stem,
            "title": meta["title"],
            "author": meta["author"],
            "genre": meta["genre"],
            "language": meta["language"],
            "bpm": meta["bpm"],
            "duration_s": dur,
            "audio_url": f"audio/{mp3.name}",
            "cover_url": cover_rel,
            "lyrics": meta["lyrics"],
            "original_text": meta["original_text"],
        })
        total_dur += dur

    manifest = {
        "station": "00MESH AI Poetry Radio",
        "generated_at": int(os.path.getmtime(mp3s[-1])) if mp3s else 0,
        "track_count": len(tracks),
        "total_duration_s": round(total_dur, 2),
        "tracks": tracks,
    }
    manifest_path = args.out / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[RADIO] {len(tracks)} tracce ({total_dur/60:.1f} min totali) -> {manifest_path}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
