"""Local registry for Telegram Business connections and managed chats."""

from __future__ import annotations

import json
import os
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

_LOCK = threading.RLock()
_REGISTRY_NAME = "telegram_business.json"


def _registry_path() -> Path:
    try:
        from hermes_constants import get_hermes_home

        home = Path(get_hermes_home())
    except Exception:
        raw_home = os.getenv("HERMES_HOME", "").strip()
        home = Path(raw_home).expanduser() if raw_home else Path.home() / ".hermes"
    return home / "platforms" / _REGISTRY_NAME


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _username(value: object) -> str:
    return str(value or "").strip().lstrip("@").lower()


def _read() -> dict[str, Any]:
    path = _registry_path()
    try:
        with path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    data.setdefault("connections", {})
    data.setdefault("chats", {})
    return data


def _write(data: dict[str, Any]) -> None:
    path = _registry_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=str(path.parent), prefix=".telegram_business_", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def record_business_connection(connection: Any) -> Optional[dict[str, Any]]:
    """Persist an active Business connection and its granted reply right."""
    connection_id = str(getattr(connection, "id", "") or "").strip()
    if not connection_id:
        return None
    rights = getattr(connection, "rights", None)
    user = getattr(connection, "user", None)
    record = {
        "business_connection_id": connection_id,
        "user_id": getattr(user, "id", None),
        "username": _username(getattr(user, "username", None)),
        "is_enabled": bool(getattr(connection, "is_enabled", False)),
        "can_reply": bool(getattr(rights, "can_reply", False)),
        "can_manage_stories": bool(getattr(rights, "can_manage_stories", False)),
        "updated_at": _now(),
    }
    with _LOCK:
        data = _read()
        data["connections"][connection_id] = record
        data["updated_at"] = record["updated_at"]
        _write(data)
    return record


def record_business_message(message: Any) -> Optional[dict[str, Any]]:
    """Persist the address and connection associated with a Business chat."""
    connection_id = str(getattr(message, "business_connection_id", "") or "").strip()
    chat = getattr(message, "chat", None)
    chat_id = getattr(chat, "id", None)
    if not connection_id or chat_id is None:
        return None

    with _LOCK:
        data = _read()
        connection = data["connections"].get(connection_id, {})
        sender = getattr(message, "from_user", None)
        sender_id = getattr(sender, "id", None)
        owner_id = connection.get("user_id")
        timestamp = _now()
        record = {
            "chat_id": str(chat_id),
            "business_connection_id": connection_id,
            "username": _username(getattr(chat, "username", None) or getattr(sender, "username", None)),
            "display_name": (
                getattr(chat, "full_name", None)
                or getattr(chat, "title", None)
                or getattr(sender, "full_name", None)
                or ""
            ),
            "last_activity_at": timestamp,
        }
        previous = data["chats"].get(str(chat_id), {})
        if previous.get("last_incoming_at"):
            record["last_incoming_at"] = previous["last_incoming_at"]
        if owner_id is None or sender_id != owner_id:
            record["last_incoming_at"] = timestamp
        data["chats"][str(chat_id)] = record
        data["updated_at"] = timestamp
        _write(data)
    return record


def resolve_business_target(target: object) -> Optional[dict[str, str]]:
    """Resolve a remembered numeric chat id or ``@username`` for Business send."""
    raw_target = str(target or "").strip()
    if not raw_target:
        return None
    normalized_username = _username(raw_target)
    with _LOCK:
        data = _read()
    candidates = []
    if raw_target in data["chats"]:
        candidates.append(data["chats"][raw_target])
    candidates.extend(
        chat for chat in data["chats"].values()
        if normalized_username and _username(chat.get("username")) == normalized_username
    )
    for chat in candidates:
        connection = data["connections"].get(chat.get("business_connection_id"), {})
        if connection.get("is_enabled") and connection.get("can_reply"):
            return {
                "chat_id": str(chat["chat_id"]),
                "business_connection_id": str(chat["business_connection_id"]),
            }
    return None


def business_directory_entries() -> list[dict[str, str]]:
    """Return remembered Business targets for the generic send-message tool."""
    with _LOCK:
        data = _read()
    entries = []
    for chat in data["chats"].values():
        connection = data["connections"].get(chat.get("business_connection_id"), {})
        if not (connection.get("is_enabled") and connection.get("can_reply")):
            continue
        username = _username(chat.get("username"))
        target = f"telegram:@{username}" if username else f"telegram:{chat.get('chat_id')}"
        entries.append({
            "target": target,
            "name": str(chat.get("display_name") or username or chat.get("chat_id")),
            "mode": "business",
        })
    return entries


def latest_business_connection_record() -> dict[str, Any] | None:
    """Return the most recently updated enabled Business connection."""
    with _LOCK:
        connections = list(_read()["connections"].values())
    enabled = [item for item in connections if isinstance(item, dict) and item.get("is_enabled")]
    if not enabled:
        return None
    return max(enabled, key=lambda item: str(item.get("updated_at") or ""))


def business_connection_record(connection_id: object) -> dict[str, Any] | None:
    """Return the persisted connection only when it still grants reply rights."""
    key = str(connection_id or "").strip()
    if not key:
        return None
    with _LOCK:
        connection = _read()["connections"].get(key)
    if not isinstance(connection, dict):
        return None
    return connection if connection.get("is_enabled") and connection.get("can_reply") else None
