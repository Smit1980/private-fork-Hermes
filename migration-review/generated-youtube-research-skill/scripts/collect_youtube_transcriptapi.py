#!/usr/bin/env python3
"""Collect new uploads through TranscriptAPI's free channel-latest endpoint."""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

SKILL_DIR = Path(__file__).resolve().parents[1]
CONFIG_PATH = SKILL_DIR / "channels.json"
STATE_DIR = Path(r"H:\Мой диск\Все про меня\07_Hermes_Next\researcher\youtube-monitor")
STATE_PATH = STATE_DIR / "youtube-transcriptapi-state.json"
API_URL = "https://transcriptapi.com/api/v2/youtube/channel/latest"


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


def latest(handle: str, api_key: str) -> list[dict[str, str]]:
    query = urllib.parse.urlencode({"channel": f"@{handle}"})
    request = urllib.request.Request(
        f"{API_URL}?{query}", headers={"Authorization": f"Bearer {api_key}", "User-Agent": "HermesNext-YouTubeResearch/1.0"}
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        payload = json.loads(response.read().decode("utf-8"))
    raw_items = payload.get("results") or payload.get("latest") or []
    videos: list[dict[str, str]] = []
    for item in raw_items:
        video_id = item.get("videoId") or item.get("video_id")
        title = item.get("title")
        if not video_id or not title:
            continue
        videos.append(
            {
                "id": video_id,
                "channel": handle,
                "title": " ".join(str(title).split()),
                "published": item.get("published", ""),
                "url": item.get("link") or f"https://www.youtube.com/watch?v={video_id}",
                "description": " ".join(str(item.get("description", "")).split())[:1200],
            }
        )
    return videos


def collect(group: str) -> int:
    api_key = os.getenv("TRANSCRIPTAPI_API_KEY", "").strip()
    if not api_key:
        print(json.dumps({"group": group, "videos": [], "errors": [{"error": "TRANSCRIPTAPI_API_KEY is not configured"}]}, ensure_ascii=False))
        return 0
    config = load_json(CONFIG_PATH, {})
    if group not in config:
        raise SystemExit(f"Unknown group: {group}")
    settings = config[group]
    state = load_json(STATE_PATH, {"pending": {}, "processed": []})
    processed = set(state.get("processed", []))
    pending: dict[str, dict[str, str]] = state.setdefault("pending", {})
    videos: list[dict[str, str]] = []
    errors: list[dict[str, str]] = []
    for handle in settings["handles"]:
        try:
            entries = latest(handle, api_key)
        except (urllib.error.URLError, urllib.error.HTTPError, json.JSONDecodeError) as exc:
            errors.append({"channel": handle, "error": str(exc)[:180]})
            continue
        limit = int(settings["max_per_channel"])
        candidates = [entry for entry in entries if entry["id"] not in processed]
        for entry in candidates[:limit]:
            pending[entry["id"]] = entry
        videos.extend(candidates[:limit])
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
    state = load_json(STATE_PATH, {"pending": {}, "processed": []})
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
