#!/usr/bin/env python3
"""YouTube Combine: fetch metadata + transcript for one YouTube video.

Outputs JSON or Markdown. Uses, in order:
- TranscriptAPI.com if TRANSCRIPTAPI_API_KEY is present
- youtube-transcript-api
- yt-dlp metadata/subtitles fallback
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional

YOUTUBE_RE = re.compile(r"(?:v=|youtu\.be/|shorts/|embed/|live/)([a-zA-Z0-9_-]{11})")


def extract_video_id(value: str) -> str:
    value = value.strip()
    m = YOUTUBE_RE.search(value)
    if m:
        return m.group(1)
    if re.fullmatch(r"[a-zA-Z0-9_-]{11}", value):
        return value
    return value


def fmt_ts(seconds: float) -> str:
    total = int(float(seconds or 0))
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def http_json(url: str, headers: Optional[dict] = None, timeout: int = 30) -> Any:
    request_headers = {"User-Agent": "HermesNext-YouTubeResearch/1.0"}
    request_headers.update(headers or {})
    req = urllib.request.Request(url, headers=request_headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))

def fetch_transcriptapi(video_url: str, timestamps: bool) -> Optional[Dict[str, Any]]:
    key = os.getenv("TRANSCRIPTAPI_API_KEY")
    if not key:
        return None
    params = urllib.parse.urlencode({
        "video_url": video_url,
        "format": "json",
        "include_timestamp": "true" if timestamps else "false",
        "send_metadata": "true",
    })
    url = f"https://transcriptapi.com/api/v2/youtube/transcript?{params}"
    data = http_json(url, headers={"Authorization": f"Bearer {key}"})
    segments = data.get("segments") or data.get("transcript") or []
    norm = []
    for seg in segments:
        if isinstance(seg, dict):
            text = seg.get("text") or seg.get("content") or ""
            start = seg.get("start") or seg.get("timestamp") or seg.get("start_time") or 0
            duration = seg.get("duration") or 0
            norm.append({"text": text, "start": float(start or 0), "duration": float(duration or 0)})
    return {"source": "transcriptapi", "segments": norm, "raw": data}


def fetch_youtube_transcript(video_id: str, languages: Optional[List[str]]) -> Optional[Dict[str, Any]]:
    try:
        from youtube_transcript_api import YouTubeTranscriptApi
    except Exception:
        return None
    try:
        api = YouTubeTranscriptApi()
        result = api.fetch(video_id, languages=languages) if languages else api.fetch(video_id)
        segments = [{"text": s.text, "start": float(s.start), "duration": float(s.duration)} for s in result]
        return {"source": "youtube-transcript-api", "segments": segments}
    except Exception as e:
        return {"source": "youtube-transcript-api", "error": str(e), "segments": []}


def run_yt_dlp(args: List[str]) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-m", "yt_dlp", *args], text=True, capture_output=True, timeout=90)


def fetch_metadata(url_or_id: str) -> Dict[str, Any]:
    url = url_or_id if url_or_id.startswith("http") else f"https://www.youtube.com/watch?v={url_or_id}"
    proc = run_yt_dlp(["--dump-single-json", "--skip-download", "--no-warnings", url])
    if proc.returncode != 0:
        return {"metadata_source": "yt-dlp", "metadata_error": proc.stderr.strip()[:1000]}
    data = json.loads(proc.stdout)
    keys = ["id", "title", "channel", "channel_id", "uploader", "duration", "view_count", "like_count", "comment_count", "upload_date", "webpage_url", "thumbnail", "description"]
    meta = {k: data.get(k) for k in keys if data.get(k) is not None}
    meta["metadata_source"] = "yt-dlp"
    return meta


def fetch_yt_dlp_subtitles(url_or_id: str, languages: Optional[List[str]]) -> Optional[Dict[str, Any]]:
    url = url_or_id if url_or_id.startswith("http") else f"https://www.youtube.com/watch?v={url_or_id}"
    with tempfile.TemporaryDirectory() as td:
        outtmpl = str(Path(td) / "sub.%(ext)s")
        lang = ",".join(languages or ["ru", "en", "en-US", "en-GB"])
        proc = run_yt_dlp(["--skip-download", "--write-auto-subs", "--write-subs", "--sub-langs", lang, "--sub-format", "vtt", "-o", outtmpl, url])
        files = list(Path(td).glob("*.vtt"))
        if not files:
            return {"source": "yt-dlp-subtitles", "error": proc.stderr.strip()[:1000], "segments": []}
        text = files[0].read_text(encoding="utf-8", errors="replace")
        segments = []
        current_start = 0.0
        for block in re.split(r"\n\s*\n", text):
            lines = [x.strip() for x in block.splitlines() if x.strip() and not x.startswith("WEBVTT")]
            if not lines:
                continue
            if "-->" in lines[0]:
                ts = lines.pop(0).split("-->")[0].strip()
                current_start = parse_vtt_ts(ts)
            caption = " ".join(re.sub(r"<[^>]+>", "", x) for x in lines)
            caption = re.sub(r"\s+", " ", caption).strip()
            if caption:
                segments.append({"text": caption, "start": current_start, "duration": 0.0})
        return {"source": "yt-dlp-subtitles", "segments": segments}


def parse_vtt_ts(ts: str) -> float:
    parts = ts.replace(",", ".").split(":")
    try:
        if len(parts) == 3:
            h, m, s = parts
            return int(h) * 3600 + int(m) * 60 + float(s)
        if len(parts) == 2:
            m, s = parts
            return int(m) * 60 + float(s)
    except Exception:
        return 0.0
    return 0.0


def build_text(segments: List[Dict[str, Any]], timestamps: bool) -> str:
    if timestamps:
        return "\n".join(f"{fmt_ts(seg.get('start', 0))} {seg.get('text', '')}" for seg in segments)
    return " ".join(seg.get("text", "") for seg in segments)


def markdown(result: Dict[str, Any]) -> str:
    meta = result.get("metadata", {})
    transcript = result.get("transcript", {})
    lines = []
    lines.append(f"# {meta.get('title') or 'YouTube video'}")
    if meta.get("channel"):
        lines.append(f"Канал: {meta.get('channel')}")
    if meta.get("duration"):
        lines.append(f"Длительность: {fmt_ts(meta.get('duration'))}")
    if meta.get("view_count") is not None:
        lines.append(f"Просмотры: {meta.get('view_count')}")
    if meta.get("webpage_url"):
        lines.append(f"Источник: {meta.get('webpage_url')}")
    lines.append(f"Транскрипт: {transcript.get('source', 'нет')} ({len(transcript.get('segments', []))} сегментов)")
    if transcript.get("error"):
        lines.append(f"Ошибка транскрипта: {transcript.get('error')}")
    lines.append("\n## Transcript")
    text = result.get("timestamped_text") or result.get("full_text") or ""
    limit = int(result.get("preview_chars") or 12000)
    if len(text) > limit:
        text = text[:limit].rstrip() + "\n...[truncated]"
    lines.append(text)
    return "\n".join(lines).strip() + "\n"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("url")
    ap.add_argument("--language", "-l", default=None, help="Comma-separated language codes, e.g. ru,en")
    ap.add_argument("--timestamps", action="store_true")
    ap.add_argument("--format", choices=["json", "markdown", "text"], default="json")
    ap.add_argument("--preview-chars", type=int, default=12000)
    args = ap.parse_args()

    video_id = extract_video_id(args.url)
    url = args.url if args.url.startswith("http") else f"https://www.youtube.com/watch?v={video_id}"
    languages = [x.strip() for x in args.language.split(",") if x.strip()] if args.language else None

    meta = fetch_metadata(url)
    transcript = fetch_transcriptapi(url, args.timestamps) if os.getenv("TRANSCRIPTAPI_API_KEY") else None
    if not transcript or not transcript.get("segments"):
        transcript = fetch_youtube_transcript(video_id, languages)
    if not transcript or not transcript.get("segments"):
        transcript = fetch_yt_dlp_subtitles(url, languages)

    segments = transcript.get("segments", []) if transcript else []
    result = {
        "video_id": video_id,
        "url": url,
        "metadata": meta,
        "transcript": transcript or {"source": "none", "segments": []},
        "full_text": build_text(segments, False),
        "timestamped_text": build_text(segments, True),
        "preview_chars": args.preview_chars,
    }

    if args.format == "json":
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif args.format == "text":
        print(result["timestamped_text"] if args.timestamps else result["full_text"])
    else:
        print(markdown(result))


if __name__ == "__main__":
    main()
