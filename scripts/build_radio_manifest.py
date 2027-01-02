#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Build `public-site/radio/manifest.json` + covers + audio links for 00MESH Synesthesia WebRadio 24/7."""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Tuple

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SRC_DIRS = [
    ROOT / "data" / "music" / "poetry_hiphop",
    ROOT / "data" / "music" / "ep_gardens_of_loving_circuits",
    ROOT / "data" / "music" / "acid_psychedelic_vol1",
]
DEFAULT_RADIO_DIR = ROOT / "public-site" / "radio"
WEB_NODE_MANIFEST = ROOT / "web-node" / "radio" / "manifest.json"
FFMPEG = "/opt/homebrew/bin/ffmpeg"
FFPROBE = "/opt/homebrew/bin/ffprobe"

EXCLUDED_DIR_PARTS = {"v2_locked", "_karaoke_tmp", "stems"}


def _probe_duration(audio_path: Path) -> float:
    proc = subprocess.run(
        [
            FFPROBE, "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", str(audio_path),
        ],
        capture_output=True, text=True, check=False,
    )
    try:
        return round(float(proc.stdout.strip()), 2)
    except Exception:
        return 0.0


def _infer_genre_and_tags(stem: str, parent_dir: Path, md_hint: str = "") -> Tuple[str, List[str]]:
    s = f"{stem} {parent_dir.name} {md_hint}".lower()
    low_stem = stem.lower()
    p_name = parent_dir.name.lower()
    tags: List[str] = []

    is_acid_dir = "acid_psychedelic" in p_name
    is_reggae_dir = "reggae_dub" in p_name
    is_hazy_dir = "hazy_chill" in p_name
    is_ep_dir = "ep_gardens_of_loving_circuits" in p_name

    is_acid_kw = any(
        k in low_stem
        for k in (
            "synesthesia_blend",
            "acid_blend",
            "acid_",
            "_acid",
            "heroic_dub",
            "electric_heartbeat",
            "psychedelic",
            "psybient",
            "sitar_raga",
            "pink_cosmos",
            "liquid_doors",
            "kraut_motorik",
        )
    )
    is_dub_kw = any(
        k in s
        for k in (
            "dub_reggae",
            "reggae",
            "kingston",
            "black_ark",
            "lovers_rock",
            "steppers",
            "rubadub",
            "melodica",
            "roots_horns",
            "roots_",
            "_dub",
            "dub_",
        )
    )

    if is_acid_dir or is_acid_kw:
        tags.extend(["acid", "psychedelic"])
        if is_dub_kw or "dub" in low_stem:
            tags.extend(["reggae", "dub"])
        return "acid", list(dict.fromkeys(tags))

    if is_reggae_dir or (is_ep_dir and not is_acid_kw) or is_dub_kw:
        tags.extend(["reggae", "dub"])
        if is_hazy_dir:
            tags.append("chill")
        return "reggae", list(dict.fromkeys(tags))

    if is_hazy_dir:
        tags.append("chill")
        if any(k in low_stem for k in ("cloud_trap", "trap", "drill")):
            tags.append("trap")
            return "trap", list(dict.fromkeys(tags))
        if any(k in low_stem for k in ("neo_soul", "velvet", "soul")):
            tags.append("soul")
            return "soul", list(dict.fromkeys(tags))
        if any(k in low_stem for k in ("boombap", "lofi", "jazzhop", "gfunk", "hiphop", "hip_hop", "chillhop")):
            tags.append("hiphop")
            return "hiphop", list(dict.fromkeys(tags))
        if any(k in low_stem for k in ("ambient", "downtempo", "psybient")):
            tags.append("ambient")
            return "ambient", list(dict.fromkeys(tags))
        return "hiphop", list(dict.fromkeys(tags))

    if "trap" in low_stem or "drill" in low_stem:
        return "trap", ["trap"]
    if any(
        k in low_stem
        for k in ("boombap", "hiphop", "hip_hop", "detroit", "gfunk", "jazzhop", "oldschool", "hamlet", "amleto", "shake_")
    ):
        return "hiphop", ["hiphop"]
    if any(k in low_stem for k in ("tekno", "techno", "dubstep", "goa", "house", "idm", "dnb", "synthwave")):
        return "electronic", ["electronic"]
    if "jazz" in low_stem:
        return "jazz", ["jazz"]
    if "rock" in low_stem:
        return "rock", ["rock"]
    if "mashup" in low_stem:
        return "mashup", ["mashup"]
    return "experimental", ["experimental"]


def _resolve_md_path(audio_path: Path) -> Path | None:
    candidates: List[Path] = [audio_path.with_suffix(".md")]
    stem = audio_path.stem
    for suffix in ("_mastered", "_synesthesia_blend", "_acid_blend"):
        if stem.endswith(suffix):
            base = stem[: -len(suffix)]
            candidates.append(audio_path.with_name(f"{base}.md"))
    for c in candidates:
        if c.exists():
            return c
    # Prefix fallback for blend/variant files (e.g. 06_electric_heartbeat_synesthesia_blend.mp3 -> 06_electric_heartbeat_in_the_grain.md)
    m = re.match(r"^(\d+_[a-z0-9]+(?:_[a-z0-9]+)?)", stem.lower())
    if m:
        prefix = m.group(1)
        for md in sorted(audio_path.parent.glob(f"{prefix}*.md")):
            return md
    m_num = re.match(r"^(\d{2})_", stem)
    if m_num:
        for md in sorted(audio_path.parent.glob(f"{m_num.group(1)}_*.md")):
            return md
    return None


def _clean_title_and_author(raw_title: str, fallback_author: str) -> Tuple[str, str]:
    title = raw_title.strip()
    author = fallback_author.strip() or "Public Domain"
    # Example: "Hazy Chill #001 — Coleridge — Kubla Khan (dub_reggae_hypnotic)"
    m_hazy = re.match(r"^Hazy Chill #\d+\s*[—–-]\s*([^—–]+?)\s*[—–]\s*(.+)$", title)
    if m_hazy:
        author = m_hazy.group(1).strip()
        title = re.sub(r"\s*\([a-z0-9_]+\)\s*$", "", m_hazy.group(2).strip()).strip()
        return title, author
    # Example: "EP Gardens of Loving Circuits — Track 02: Meadows of Warm Silicon"
    m_ep = re.match(r"^EP Gardens of Loving Circuits\s*[—–-]\s*(Track\s+\d+:\s*.+)$", title)
    if m_ep:
        return m_ep.group(1).strip(), "00MESH · Loving Circuits"
    # Example: "Track 07 — Spring Reverb in Xanadu (Heroic Acid Dub)"
    m_tr = re.match(r"^Track\s+\d+\s*[—–-]\s*(.+)$", title)
    if m_tr:
        return m_tr.group(1).strip(), "00MESH · Acid Lab"
    return title, author


def _parse_md(audio_path: Path) -> Dict[str, Any]:
    md_path = _resolve_md_path(audio_path)
    is_blend = audio_path.stem.endswith("_synesthesia_blend") or audio_path.stem.endswith("_acid_blend")
    default_title = audio_path.stem.replace("_mastered", "").replace("_synesthesia_blend", "").replace("_acid_blend", "").replace("_", " ").title()
    meta: Dict[str, Any] = {
        "title": default_title,
        "author": "00MESH",
        "genre": "",
        "language": "en",
        "bpm": 0,
        "lyrics": "",
        "original_text": "",
        "md_hint": "",
    }
    if md_path and md_path.exists():
        text = md_path.read_text(encoding="utf-8", errors="ignore")
        for ln in text.splitlines():
            s_ln = ln.strip()
            if s_ln.startswith("# "):
                t_raw = s_ln[2:].strip()
                t_clean, a_clean = _clean_title_and_author(t_raw, meta["author"])
                meta["title"] = t_clean
                if a_clean:
                    meta["author"] = a_clean
            if "**Autore**" in s_ln or "**Author**" in s_ln:
                m = re.search(r"\*\*(?:Autore|Author):?\*\*:?\s*`([^`]+)`", s_ln)
                if m:
                    meta["author"] = m.group(1).strip()
            if "**Genere" in s_ln or "**Genre" in s_ln or "**Style" in s_ln:
                m = re.search(r"\*\*(?:Genere|Genre|Style)[^*]*\*\*:?\s*`([^`]+)`", s_ln)
                if m:
                    meta["genre"] = m.group(1).strip().lower()
                    meta["md_hint"] += " " + meta["genre"]
            if "**Lingua" in s_ln or "**Language" in s_ln:
                m = re.search(r"\*\*(?:Lingua|Language):?\*\*:?\s*`([^`]+)`", s_ln)
                if m:
                    meta["language"] = m.group(1).strip().lower()
            if "**BPM" in s_ln:
                mb = re.search(r"\*\*BPM:?\*\*:?\s*`(\d+)`", s_ln)
                if mb:
                    meta["bpm"] = int(mb.group(1))
            if "**Mood" in s_ln or "**Caption" in s_ln:
                meta["md_hint"] += " " + s_ln
        if "## Poesia Originale" in text:
            m_orig = re.search(r"## Poesia Originale[^\n]*\n+```\n(.*?)\n```", text, re.S)
            if m_orig:
                meta["original_text"] = m_orig.group(1).strip()
        for header in ("## Testo Adattato", "## Lyrics", "## Testo"):
            if header in text:
                meta["lyrics"] = text.split(header, 1)[1].strip()
                break

    if is_blend and "[Acid" not in meta["title"]:
        meta["title"] = f"{meta['title']} [Acid Synesthesia Blend]"

    # Normalize genre & tags
    genre, tags = _infer_genre_and_tags(audio_path.stem, audio_path.parent, meta["md_hint"])
    if meta["genre"] in ("acid", "psychedelic", "reggae", "dub", "hiphop", "trap", "electronic", "jazz", "rock", "mashup", "soul", "ambient"):
        if genre == "acid":
            meta["genre"] = "acid"
        elif meta["genre"] == "dub":
            meta["genre"] = "reggae"
            if "dub" not in tags:
                tags.append("dub")
        else:
            meta["genre"] = meta["genre"]
    else:
        meta["genre"] = genre
    meta["tags"] = tags
    return meta


def _has_synesthesia_map(audio_path: Path) -> bool:
    stem = audio_path.stem
    base = re.sub(r"(_mastered|_synesthesia_blend|_acid_blend)$", "", stem)
    if audio_path.with_name(f"{base}_synesthesia_map.json").exists():
        return True
    m_num = re.match(r"^(\d{2}_[a-z0-9]+_[a-z0-9]+)", stem.lower())
    if m_num and list(audio_path.parent.glob(f"{m_num.group(1)}*_synesthesia_map.json")):
        return True
    return False


def _ensure_shared_covers(covers_out: Path) -> Dict[str, str]:
    """Create crisp 600x600 fallback covers for Reggae/Dub, Acid/Synesthesia, and Hazy Chill."""
    shared: Dict[str, str] = {}
    covers_out.mkdir(parents=True, exist_ok=True)

    sources = {
        "reggae": ROOT / "data" / "music" / "poetry_hiphop" / "covers" / "hazy_001_kubla_khan_dub_cover.jpg",
        "hazy": ROOT / "data" / "music" / "poetry_hiphop" / "covers" / "hazy_004_alice_caterpillar_cloudtrap_cover.jpg",
        "kubla_hires": ROOT / "data" / "music" / "releases" / "01_kubla_khan_kingston_dub" / "cover_3000x3000.jpg",
    }
    for key, src in sources.items():
        if src.exists():
            dest = covers_out / f"shared_{key}.jpg"
            if not dest.exists() or dest.stat().st_size < 2000:
                subprocess.run(
                    [FFMPEG, "-y", "-v", "error", "-i", str(src), "-vf", "scale=600:600:force_original_aspect_ratio=increase,crop=600:600", "-q:v", "3", str(dest)],
                    check=False,
                )
            if dest.exists() and dest.stat().st_size > 2000:
                shared[key] = f"covers/{dest.name}"

    # Create a distinct psychedelic Acid/Synesthesia cover by hue-shifting + enhancing the dub cover via FFmpeg
    acid_dest = covers_out / "shared_acid.jpg"
    acid_src = sources["kubla_hires"] if sources["kubla_hires"].exists() else sources["reggae"]
    if acid_src.exists() and (not acid_dest.exists() or acid_dest.stat().st_size < 2000):
        subprocess.run(
            [
                FFMPEG, "-y", "-v", "error", "-i", str(acid_src),
                "-vf", "scale=600:600:force_original_aspect_ratio=increase,crop=600:600,hue=h=135:s=1.45,eq=contrast=1.18:brightness=0.02",
                "-q:v", "3", str(acid_dest),
            ],
            check=False,
        )
    if acid_dest.exists() and acid_dest.stat().st_size > 2000:
        shared["acid"] = f"covers/{acid_dest.name}"

    return shared


def _ensure_cover(audio_path: Path, covers_out: Path, genre: str, shared: Dict[str, str]) -> str:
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

    # Clean genre/series fallbacks
    low = audio_path.stem.lower()
    if genre == "acid" and "acid" in shared:
        return shared["acid"]
    if (genre == "reggae" or "kubla" in low) and "reggae" in shared:
        return shared["reggae"]
    if "hazy_" in low and "hazy" in shared:
        return shared["hazy"]
    if "ep_gardens" in str(audio_path.parent).lower() and "kubla_hires" in shared:
        return shared["kubla_hires"]

    hamlet_cov = ROOT / "data" / "music" / "poetry_hiphop" / "covers" / "hamlet_youtube_cover.png"
    if any(k in low for k in ("hamlet", "amleto", "shake_")) and hamlet_cov.exists():
        h_dest = covers_out / "hamlet_default.jpg"
        if not h_dest.exists():
            subprocess.run([FFMPEG, "-y", "-v", "error", "-i", str(hamlet_cov), "-q:v", "4", str(h_dest)], check=False)
        if h_dest.exists():
            return f"covers/{h_dest.name}"
    return shared.get("reggae", "")


def main() -> int:
    parser = argparse.ArgumentParser(description="Build 00MESH Synesthesia WebRadio manifest.json")
    parser.add_argument("--src", type=Path, action="append", default=None, help="Directory sorgente MP3 (ripetibile)")
    parser.add_argument("--out", type=Path, default=DEFAULT_RADIO_DIR)
    parser.add_argument("--copy-audio", action="store_true", help="Copia gli MP3 invece di usare symlink")
    parser.add_argument("--no-sync-web-node", action="store_true", help="Non copiare manifest.json in web-node/radio/")
    args = parser.parse_args()

    src_dirs = args.src if args.src else DEFAULT_SRC_DIRS
    audio_out = args.out / "audio"
    covers_out = args.out / "covers"
    audio_out.mkdir(parents=True, exist_ok=True)
    covers_out.mkdir(parents=True, exist_ok=True)

    shared_covers = _ensure_shared_covers(covers_out)

    all_mp3s: List[Path] = []
    for d in src_dirs:
        if not d.exists():
            continue
        for p in d.rglob("*.mp3"):
            if any(part in EXCLUDED_DIR_PARTS for part in p.parts):
                continue
            if p.stat().st_size > 100_000:
                all_mp3s.append(p)
    all_mp3s.sort(key=lambda p: p.stat().st_mtime)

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
    genre_counts: Dict[str, int] = {}
    total_dur = 0.0
    for mp3 in mp3s:
        dur = _probe_duration(mp3)
        if dur < 15.0:
            continue
        meta = _parse_md(mp3)
        cover_rel = _ensure_cover(mp3, covers_out, meta["genre"], shared_covers)

        audio_link = audio_out / mp3.name
        if args.copy_audio:
            if not audio_link.exists():
                shutil.copy2(mp3, audio_link)
        else:
            if not audio_link.exists() and not audio_link.is_symlink():
                rel_target = os.path.relpath(mp3, audio_out)
                os.symlink(rel_target, audio_link)

        has_syn = _has_synesthesia_map(mp3)
        genre_counts[meta["genre"]] = genre_counts.get(meta["genre"], 0) + 1

        entry: Dict[str, Any] = {
            "id": mp3.stem,
            "title": meta["title"],
            "author": meta["author"],
            "genre": meta["genre"],
            "tags": meta["tags"],
            "language": meta["language"],
            "bpm": meta["bpm"],
            "duration_s": dur,
            "audio_url": f"audio/{mp3.name}",
            "cover_url": cover_rel,
            "lyrics": meta["lyrics"],
            "original_text": meta["original_text"],
        }
        if has_syn:
            entry["has_synesthesia_map"] = True
        tracks.append(entry)
        total_dur += dur

    manifest = {
        "station": "00MESH Synesthesia WebRadio 24/7",
        "generated_at": int(os.path.getmtime(mp3s[-1])) if mp3s else 0,
        "track_count": len(tracks),
        "total_duration_s": round(total_dur, 2),
        "genre_counts": dict(sorted(genre_counts.items())),
        "tracks": tracks,
    }
    manifest_text = json.dumps(manifest, indent=2, ensure_ascii=False)
    manifest_path = args.out / "manifest.json"
    manifest_path.write_text(manifest_text, encoding="utf-8")

    if not args.no_sync_web_node:
        WEB_NODE_MANIFEST.parent.mkdir(parents=True, exist_ok=True)
        WEB_NODE_MANIFEST.write_text(manifest_text, encoding="utf-8")

    print(
        f"[RADIO] {len(tracks)} tracce ({total_dur/60:.1f} min totali) | "
        f"generi={json.dumps(manifest['genre_counts'])} -> {manifest_path}",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
