"""Hermes user plugin for Telegram Business Stories.

The plugin deliberately uses the Bot API business connection instead of a
Telethon user session.  This limits access to the rights granted to the bot and
keeps TELEGRAM_BOT_TOKEN in Hermes' .env file.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import requests
from PIL import Image

from hermes_cli.config import get_env_value, load_config_readonly
from hermes_constants import get_hermes_home


_API_ROOT = "https://api.telegram.org"
_ACTIVE_PERIODS = {21600, 43200, 86400, 172800}

TELEGRAM_STORY_SCHEMA = {
    "name": "telegram_story",
    "description": (
        "Check Telegram Business Stories access, publish a photo/video story, "
        "or delete a story. Publishing and deleting change the user's Telegram "
        "account and require confirm=true. Media must be inside the Hermes "
        "workspace/stories or stories directory."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": ["status", "publish_photo", "publish_video", "delete"],
            },
            "path": {"type": "string", "description": "Local photo/video path."},
            "caption": {"type": "string", "maxLength": 2048},
            "active_period": {
                "type": "integer",
                "enum": [21600, 43200, 86400, 172800],
                "default": 86400,
            },
            "story_id": {"type": "integer", "minimum": 1},
            "post_to_chat_page": {"type": "boolean", "default": False},
            "protect_content": {"type": "boolean", "default": False},
            "confirm": {
                "type": "boolean",
                "description": "Must be true for publish/delete actions.",
                "default": False,
            },
        },
        "required": ["action"],
        "additionalProperties": False,
    },
}


def _result(success: bool, **payload: Any) -> str:
    return json.dumps({"success": success, **payload}, ensure_ascii=False)


def _settings() -> tuple[str | None, str | None]:
    token = get_env_value("TELEGRAM_BOT_TOKEN")
    cfg = load_config_readonly()
    section = cfg.get("telegram_stories", {})
    connection_id = section.get("business_connection_id") if isinstance(section, dict) else None
    if not connection_id:
        try:
            from plugins.platforms.telegram.business import latest_business_connection_record

            latest = latest_business_connection_record() or {}
            connection_id = latest.get("business_connection_id")
        except Exception:
            connection_id = None
    return token, str(connection_id).strip() if connection_id else None


def _available() -> bool:
    token, _ = _settings()
    return bool(token)


def _bot_api(method: str, token: str, *, data: dict[str, Any], files=None) -> dict[str, Any]:
    # Never include this URL or the raw response in errors: the token is in it.
    url = f"{_API_ROOT}/bot{token}/{method}"
    try:
        response = requests.post(url, data=data, files=files, timeout=(10, 90))
        payload = response.json()
    except requests.RequestException as exc:
        raise RuntimeError(f"Telegram network error: {type(exc).__name__}") from None
    except ValueError:
        raise RuntimeError("Telegram returned a non-JSON response") from None
    if not response.ok or not payload.get("ok"):
        description = str(payload.get("description", "request failed"))[:300]
        raise RuntimeError(f"Telegram API error: {description}")
    return payload.get("result", {})


def _connection_status(token: str, connection_id: str) -> dict[str, Any]:
    connection = _bot_api(
        "getBusinessConnection", token, data={"business_connection_id": connection_id}
    )
    rights = connection.get("rights") or {}
    return {
        "enabled": bool(connection.get("is_enabled")),
        "can_manage_stories": bool(rights.get("can_manage_stories")),
    }


def _safe_media_path(raw_path: str) -> Path:
    if not raw_path:
        raise ValueError("path is required")
    path = Path(raw_path).expanduser().resolve()
    home = get_hermes_home().resolve()
    allowed_roots = ((home / "workspace" / "stories").resolve(), (home / "stories").resolve())
    if not any(path == root or root in path.parents for root in allowed_roots):
        raise ValueError(
            "media path is outside allowed directories: "
            f"{allowed_roots[0]} or {allowed_roots[1]}"
        )
    if not path.is_file():
        raise ValueError("media file does not exist")
    return path


def _validate_photo(path: Path) -> None:
    if path.stat().st_size > 10 * 1024 * 1024:
        raise ValueError("photo exceeds Telegram's 10 MB limit")
    with Image.open(path) as image:
        if image.size != (1080, 1920):
            raise ValueError(f"photo must be exactly 1080x1920; got {image.width}x{image.height}")
        if image.format not in {"JPEG", "PNG"}:
            raise ValueError("photo must be JPEG or PNG")


def _validate_video(path: Path) -> None:
    if path.stat().st_size > 30 * 1024 * 1024:
        raise ValueError("video exceeds Telegram's 30 MB limit")
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        raise ValueError("ffprobe is required to validate video stories")
    proc = subprocess.run(
        [
            ffprobe,
            "-v", "error",
            "-select_streams", "v:0",
            "-show_entries", "stream=width,height,codec_name:format=duration",
            "-of", "json",
            str(path),
        ],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    if proc.returncode != 0:
        raise ValueError("ffprobe could not read the video")
    info = json.loads(proc.stdout or "{}")
    stream = (info.get("streams") or [{}])[0]
    duration = float((info.get("format") or {}).get("duration") or 0)
    if (stream.get("width"), stream.get("height")) != (720, 1280):
        raise ValueError("video must be exactly 720x1280")
    if stream.get("codec_name") not in {"hevc", "h265"}:
        raise ValueError("video must use H.265/HEVC")
    if not 0 < duration <= 60:
        raise ValueError("video duration must be between 0 and 60 seconds")


def _require_write_confirmation(args: dict[str, Any]) -> None:
    if args.get("confirm") is not True:
        raise ValueError("external account change refused: set confirm=true explicitly")


def handle_telegram_story(args: dict[str, Any], **_kw) -> str:
    token, connection_id = _settings()
    if not token:
        return _result(False, error="TELEGRAM_BOT_TOKEN is not configured in Hermes .env")
    if not connection_id:
        return _result(
            False,
            configured=False,
            error="telegram_stories.business_connection_id is not configured",
        )

    action = args.get("action")
    try:
        status = _connection_status(token, connection_id)
        if action == "status":
            return _result(True, configured=True, **status)
        if not status["enabled"] or not status["can_manage_stories"]:
            return _result(False, error="business connection lacks active Manage Stories permission", **status)

        _require_write_confirmation(args)
        if action == "delete":
            story_id = int(args.get("story_id") or 0)
            if story_id < 1:
                raise ValueError("story_id must be a positive integer")
            _bot_api(
                "deleteStory",
                token,
                data={"business_connection_id": connection_id, "story_id": story_id},
            )
            return _result(True, action="deleted", story_id=story_id)

        if action not in {"publish_photo", "publish_video"}:
            raise ValueError("unknown action")
        path = _safe_media_path(str(args.get("path") or ""))
        is_photo = action == "publish_photo"
        (_validate_photo if is_photo else _validate_video)(path)
        active_period = int(args.get("active_period", 86400))
        if active_period not in _ACTIVE_PERIODS:
            raise ValueError("unsupported active_period")

        content = {"type": "photo" if is_photo else "video", "photo" if is_photo else "video": "attach://story"}
        data: dict[str, Any] = {
            "business_connection_id": connection_id,
            "content": json.dumps(content),
            "active_period": active_period,
            "post_to_chat_page": json.dumps(bool(args.get("post_to_chat_page", False))),
            "protect_content": json.dumps(bool(args.get("protect_content", False))),
        }
        caption = str(args.get("caption") or "").strip()
        if caption:
            data["caption"] = caption
        mime = "image/jpeg" if is_photo else "video/mp4"
        with path.open("rb") as media:
            story = _bot_api("postStory", token, data=data, files={"story": (path.name, media, mime)})
        return _result(True, action="published", story_id=story.get("id"), active_period=active_period)
    except (ValueError, RuntimeError, OSError, json.JSONDecodeError) as exc:
        return _result(False, error=str(exc))


def register(ctx) -> None:
    ctx.register_tool(
        name="telegram_story",
        toolset="telegram_stories",
        schema=TELEGRAM_STORY_SCHEMA,
        handler=handle_telegram_story,
        check_fn=_available,
        emoji="📖",
    )

