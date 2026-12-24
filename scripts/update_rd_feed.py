#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Append/prepend a verified autonomous R&D discovery to `public-site/zerozero-preview/rd-feed.json`."""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

DEFAULT_FEED = Path(__file__).resolve().parent.parent / "public-site" / "zerozero-preview" / "rd-feed.json"


def main() -> int:
    parser = argparse.ArgumentParser(description="Update R&D Live Dispatch JSON feed")
    parser.add_argument("--feed", type=Path, default=DEFAULT_FEED)
    parser.add_argument("--id", required=True, help="Stable unique id (dedup)")
    parser.add_argument("--badge", required=True, help="Short node/model badge")
    parser.add_argument("--title", required=True, help="Discovery title")
    parser.add_argument("--summary", required=True, help="1-2 sentence summary")
    parser.add_argument("--code", required=True, help="Short code snippet")
    parser.add_argument("--max-items", type=int, default=6)
    args = parser.parse_args()

    data = {"updated_at": "", "items": []}
    if args.feed.exists():
        data = json.loads(args.feed.read_text(encoding="utf-8"))
    items = [it for it in (data.get("items") or []) if it.get("id") != args.id]
    items.insert(0, {
        "id": args.id,
        "badge": args.badge,
        "title": args.title,
        "summary": args.summary,
        "code": args.code,
    })
    data["updated_at"] = time.strftime("%Y-%m-%d")
    data["items"] = items[: max(1, args.max_items)]
    args.feed.parent.mkdir(parents=True, exist_ok=True)
    args.feed.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"[OK] Updated {args.feed} ({len(data['items'])} items)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
