#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Incremental FTP sync of `public-site/radio/` (`.htaccess`, `index.html`, `manifest.json`, covers, MP3s) to Aruba."""
from __future__ import annotations

import argparse
import ftplib
import sys
from pathlib import Path
from typing import Dict, List

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from deploy_web_node_aruba import connect_ftp, get_config

RADIO_LOCAL = ROOT / "public-site" / "radio"


def _ensure_remote_dir(ftp: ftplib.FTP, path: str) -> None:
    parts = [p for p in path.strip("/").split("/") if p]
    cur = ""
    for p in parts:
        cur = f"{cur}/{p}" if cur else p
        try:
            ftp.cwd(f"/{cur}")
        except ftplib.error_perm:
            try:
                ftp.mkd(f"/{cur}")
            except ftplib.error_perm:
                pass
            ftp.cwd(f"/{cur}")


def _remote_sizes(ftp: ftplib.FTP, remote_dir: str) -> Dict[str, int]:
    sizes: Dict[str, int] = {}
    try:
        ftp.cwd(f"/{remote_dir}")
    except ftplib.error_perm:
        return sizes
    lines: List[str] = []
    ftp.retrlines("LIST", lines.append)
    for ln in lines:
        parts = ln.split(maxsplit=8)
        if len(parts) >= 9 and not ln.startswith("d"):
            try:
                sizes[parts[8]] = int(parts[4])
            except ValueError:
                pass
    return sizes


def _upload_file(ftp: ftplib.FTP, local_path: Path, remote_name: str) -> None:
    with open(local_path, "rb") as fh:
        ftp.storbinary(f"STOR {remote_name}", fh, blocksize=65536)


def main() -> int:
    parser = argparse.ArgumentParser(description="Sync public-site/radio/ to Aruba FTP")
    parser.add_argument("--core-only", action="store_true", help="Carica solo .htaccess, index.html, manifest.json e cover")
    parser.add_argument("--priority-acid-reggae", action="store_true", help="Carica prima i nuovi brani Acid/EP/Reggae")
    args = parser.parse_args()

    cfg = get_config()
    remote_radio = f"{cfg['remote_dir']}/radio"
    ftp = connect_ftp(cfg)
    try:
        _ensure_remote_dir(ftp, remote_radio)
        # 1. Always upload .htaccess, index.html, vr-engine.js, manifest.json first (unlocks CORS & WebXR immediately!)
        for fname in (".htaccess", "index.html", "vr-engine.js", "manifest.json"):
            lp = RADIO_LOCAL / fname
            if lp.exists():
                print(f"[SYNC] Upload {fname} ({lp.stat().st_size} B)...", flush=True)
                ftp.cwd(f"/{remote_radio}")
                _upload_file(ftp, lp, fname)

        # 2. Sync covers (incremental by size)
        covers_local = RADIO_LOCAL / "covers"
        if covers_local.exists():
            _ensure_remote_dir(ftp, f"{remote_radio}/covers")
            rem_cov = _remote_sizes(ftp, f"{remote_radio}/covers")
            new_cov = 0
            for f in sorted(covers_local.iterdir()):
                if not f.is_file() or f.name.startswith("."):
                    continue
                sz = f.stat().st_size
                if rem_cov.get(f.name) == sz:
                    continue
                ftp.cwd(f"/{remote_radio}/covers")
                _upload_file(ftp, f, f.name)
                new_cov += 1
            print(f"[SYNC] Covers sincronizzate: +{new_cov} nuove", flush=True)

        if args.core_only:
            return 0

        # 3. Sync audio MP3s (incremental by resolved target size, prioritizing newest Acid/EP/Reggae first!)
        audio_local = RADIO_LOCAL / "audio"
        if audio_local.exists():
            _ensure_remote_dir(ftp, f"{remote_radio}/audio")
            rem_aud = _remote_sizes(ftp, f"{remote_radio}/audio")
            files = [f for f in audio_local.iterdir() if f.suffix.lower() == ".mp3" and f.exists()]
            if args.priority_acid_reggae:
                def _prio(p: Path) -> tuple[int, float]:
                    n = p.name.lower()
                    if any(k in n for k in ("acid_", "synesthesia_blend", "heroic_dub", "electric_heartbeat")):
                        return (0, -p.stat().st_mtime)
                    if any(k in n for k in ("reggae_", "kubla", "01_", "02_", "03_", "04_", "05_")):
                        return (1, -p.stat().st_mtime)
                    return (2, -p.stat().st_mtime)
                files.sort(key=_prio)
            else:
                files.sort(key=lambda p: -p.stat().st_mtime)

            missing = [f for f in files if rem_aud.get(f.name) != f.stat().st_size]
            print(f"[SYNC] Audio MP3 da caricare: {len(missing)} / {len(files)} totali", flush=True)
            for idx, f in enumerate(missing, 1):
                real = f.resolve()
                mb = real.stat().st_size / 1e6
                print(f"[SYNC] [{idx}/{len(missing)}] {f.name} ({mb:.1f} MB)...", flush=True)
                ftp.cwd(f"/{remote_radio}/audio")
                _upload_file(ftp, real, f.name)
            print("[SYNC] Tutti gli MP3 sincronizzati su Aruba!", flush=True)
    finally:
        try:
            ftp.quit()
        except Exception:
            pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
