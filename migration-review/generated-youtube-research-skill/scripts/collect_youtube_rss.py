#!/usr/bin/env python3
"""Collect only new public YouTube uploads for a Hermes research run.

The script intentionally has no API key and does not download video/audio.
It resolves a channel handle once, reads its public RSS feed, and keeps a
pending queue until the research agent acknowledges each video ID.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]
CONFIG_PATH = SKILL_DIR / "channels.json"
STATE_DIR = Path(r"H:\Мой диск\Все про меня\07_Hermes_Next\researcher\youtube-monitor")
STATE_PATH = STATE_DIR / "youtube-rss-state.json"
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) HermesResearch/1.0"
ATOM = "http://www.w3.org/2005/Atom"
YT = "http://www.youtube.com/xml/schemas/2015"


def fetch(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=25) as response:
        return response.read()


def load_json(path: Path, fallback: dict) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return fallback


def save_state(state: dict) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(
        json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def resolve_channel_id(handle: str, state: dict) -> str:
    cached = state.setdefault("channel_ids", {}).get(handle)
    if cached:
        return cached
    html = fetch(f"https://www.youtube.com/@{handle}").decode("utf-8", "replace")
    match = re.search(r'"channelId":"(UC[\w-]+)"', html)
    if not match:
        raise RuntimeError("не удалось определить ID канала")
    channel_id = match.group(1)
    state["channel_ids"][handle] = channel_id
    return channel_id


def latest_entries(handle: str, channel_id: str) -> list[dict[str, str]]:
    xml = fetch(f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}")
    root = ET.fromstring(xml)
    items: list[dict[str, str]] = []
    for entry in root.findall(f"{{{ATOM}}}entry"):
        video_id = entry.findtext(f"{{{YT}}}videoId")
        title = entry.findtext(f"{{{ATOM}}}title")
        published = entry.findtext(f"{{{ATOM}}}published")
        link = entry.find(f"{{{ATOM}}}link")
        if not video_id or not title:
            continue
        items.append(
            {
                "id": video_id,
                "channel": handle,
                "title": " ".join(title.split()),
                "published": published or "",
                "url": (link.attrib.get("href") if link is not None else f"https://www.youtube.com/watch?v={video_id}"),
            }
        )
    return items


def collect(group: str) -> int:
    config = load_json(CONFIG_PATH, {})
    if group not in config:
        raise SystemExit(f"Unknown group: {group}")
    settings = config[group]
    state = load_json(STATE_PATH, {"channel_ids": {}, "pending": {}, "processed": []})
    processed = set(state.get("processed", []))
    pending: dict[str, dict[str, str]] = state.setdefault("pending", {})
    videos: list[dict[str, str]] = []
    errors: list[dict[str, str]] = []
    for handle in settings["handles"]:
        try:
            channel_id = resolve_channel_id(handle, state)
            entries = latest_entries(handle, channel_id)
        except (urllib.error.URLError, urllib.error.HTTPError, RuntimeError, ET.ParseError) as exc:
            errors.append({"channel": handle, "error": str(exc)[:180]})
            continue
        limit = int(settings["max_per_channel"])
        candidates = [entry for entry in entries if entry["id"] not in processed]
        for entry in candidates[:limit]:
            pending[entry["id"]] = entry
        videos.extend(entry for entry in candidates[:limit] if entry["id"] in pending)
    save_state(state)
    payload = {
        "group": group,
        "label": settings["label"],
        "collected_at": datetime.now(UTC).isoformat(),
        "videos": videos,
        "errors": errors,
        "ack_command": f'python "{Path(__file__).resolve()}" --ack <video_id ...>',
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


def acknowledge(video_ids: list[str]) -> int:
    state = load_json(STATE_PATH, {"channel_ids": {}, "pending": {}, "processed": []})
    pending: dict[str, dict[str, str]] = state.setdefault("pending", {})
    processed = list(state.setdefault("processed", []))
    for video_id in video_ids:
        pending.pop(video_id, None)
        if video_id not in processed:
            processed.append(video_id)
    state["processed"] = processed[-1000:]
    save_state(state)
    print(json.dumps({"acknowledged": video_ids}, ensure_ascii=False))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--group", choices=("news", "practice", "analytics"))
    parser.add_argument("--ack", nargs="+")
    args = parser.parse_args()
    if args.ack:
        return acknowledge(args.ack)
    if not args.group:
        parser.error("--group is required unless --ack is used")
    return collect(args.group)


if __name__ == "__main__":
    sys.exit(main())
