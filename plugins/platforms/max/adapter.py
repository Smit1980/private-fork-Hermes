"""MAX platform adapter for Hermes.

Uses the official MAX Bot API long-polling endpoint.  It is intentionally a
plugin so local deployments can add MAX without changing Hermes core.
"""

import asyncio
import json
import logging
import mimetypes
import os
import re
import ssl
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import certifi
import httpx

from gateway.config import Platform, PlatformConfig
from gateway.platforms.base import BasePlatformAdapter, MessageEvent, MessageType, SendResult
from hermes_cli.config import get_hermes_home

logger = logging.getLogger(__name__)

API_BASE_URL = "https://platform-api2.max.ru"
MAX_MESSAGE_LENGTH = 4000
POLL_TIMEOUT_SECONDS = 30
RECONNECT_DELAYS = (2, 5, 10, 30, 60)
UPDATE_TYPES = "message_created,bot_started"


def _token() -> str:
    return os.getenv("MAX_BOT_TOKEN", "").strip()


def check_requirements() -> bool:
    return bool(_token())


def validate_config(config: PlatformConfig) -> bool:
    return bool(_token() or getattr(config, "token", ""))


def is_connected(config: PlatformConfig) -> bool:
    return validate_config(config)


def _tls_context() -> ssl.SSLContext:
    """Build a normal certifi context extended with the MAX CA chain."""
    context = ssl.create_default_context(cafile=certifi.where())
    cert_dir = Path(__file__).with_name("certs")
    for name in ("russian_trusted_root_ca.cer", "russian_trusted_sub_ca.cer"):
        path = cert_dir / name
        if path.exists():
            context.load_verify_locations(cafile=str(path))
    return context


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": token, "Accept": "application/json"}


def _extract_text(update: dict[str, Any]) -> str:
    message = update.get("message") or update.get("payload") or {}
    body = message.get("body") or update.get("body") or {}
    if isinstance(body, dict):
        return str(body.get("text") or "").strip()
    return str(body or "").strip()


def _extract_message(update: dict[str, Any]) -> dict[str, Any]:
    message = update.get("message") or update.get("payload") or {}
    return message if isinstance(message, dict) else {}

def _format_for_max(content: str) -> str:
    """Keep MAX replies readable when a model produces unsupported Markdown tables."""
    lines: list[str] = []
    for raw_line in content.splitlines():
        line = raw_line.strip()
        if line.startswith("|") and line.endswith("|"):
            cells = [cell.strip() for cell in line.strip("|").split("|")]
            if cells and all(re.fullmatch(r"[-: ]+", cell or "-") for cell in cells):
                continue
            if cells:
                lines.append(" • ".join(cell for cell in cells if cell))
                continue
        lines.append(raw_line.rstrip())
    return "\n".join(lines).strip()

class MaxAdapter(BasePlatformAdapter):
    """Relays MAX Bot API updates to the Hermes gateway."""

    MAX_MESSAGE_LENGTH = MAX_MESSAGE_LENGTH

    def __init__(self, config: PlatformConfig):
        super().__init__(config=config, platform=Platform("max"))
        self._token = _token() or str(config.token or "")
        self._client: Optional[httpx.AsyncClient] = None
        self._poll_task: Optional[asyncio.Task] = None
        self._marker = self._load_marker()

    def _marker_path(self) -> Path:
        return Path(get_hermes_home()) / "state" / "max-long-polling-marker.json"

    def _load_marker(self) -> Optional[int]:
        try:
            data = json.loads(self._marker_path().read_text(encoding="utf-8"))
            value = data.get("marker")
            return int(value) if value is not None else None
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            return None

    def _save_marker(self) -> None:
        if self._marker is None:
            return
        path = self._marker_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps({"marker": self._marker}), encoding="utf-8")
        temporary.replace(path)

    async def connect(self, *, is_reconnect: bool = False) -> bool:
        if not self._token:
            logger.error("[max] MAX_BOT_TOKEN is not configured")
            return False
        self._client = httpx.AsyncClient(
            base_url=API_BASE_URL,
            headers=_headers(self._token),
            verify=_tls_context(),
            timeout=httpx.Timeout(connect=20.0, read=POLL_TIMEOUT_SECONDS + 15.0, write=20.0, pool=20.0),
        )
        try:
            response = await self._client.get("/me")
            response.raise_for_status()
        except (httpx.HTTPError, ssl.SSLError) as exc:
            logger.error("[max] MAX API authentication/connectivity failed: %s", exc)
            await self._client.aclose()
            self._client = None
            return False
        self._poll_task = asyncio.create_task(self._poll_loop(), name="hermes-max-long-polling")
        self._mark_connected()
        logger.info("[max] Connected through long polling")
        return True

    async def disconnect(self) -> None:
        self._running = False
        self._mark_disconnected()
        if self._poll_task:
            self._poll_task.cancel()
            try:
                await self._poll_task
            except asyncio.CancelledError:
                pass
            self._poll_task = None
        if self._client:
            await self._client.aclose()
            self._client = None

    async def _poll_loop(self) -> None:
        delay_index = 0
        while self._running and self._client:
            params: dict[str, Any] = {"timeout": POLL_TIMEOUT_SECONDS, "types": UPDATE_TYPES}
            if self._marker is not None:
                params["marker"] = self._marker
            try:
                response = await self._client.get("/updates", params=params)
                response.raise_for_status()
                payload = response.json()
                marker = payload.get("marker")
                if marker is not None:
                    self._marker = int(marker)
                    self._save_marker()
                for update in payload.get("updates") or []:
                    await self._handle_update(update)
                delay_index = 0
            except asyncio.CancelledError:
                return
            except (httpx.HTTPError, ValueError, OSError) as exc:
                if not self._running:
                    return
                delay = RECONNECT_DELAYS[min(delay_index, len(RECONNECT_DELAYS) - 1)]
                logger.warning("[max] Long polling failed: %s; reconnecting in %ss", exc, delay)
                await asyncio.sleep(delay)
                delay_index += 1

    async def _handle_update(self, update: dict[str, Any]) -> None:
        update_type = str(update.get("update_type") or "")
        if update_type not in {"message_created", "bot_started"}:
            return
        message = _extract_message(update)
        sender = message.get("sender") or update.get("user") or {}
        if not isinstance(sender, dict) or sender.get("is_bot"):
            return
        user_id = str(sender.get("user_id") or "")
        chat_id = str(
            update.get("chat_id")
            or (message.get("recipient") or {}).get("chat_id")
            or (message.get("recipient") or {}).get("user_id")
            or user_id
        )
        if not user_id or not chat_id:
            logger.warning("[max] Skipping update without user or chat ID")
            return
        text = _extract_text(update)
        if update_type == "bot_started":
            payload = str(update.get("payload") or "").strip()
            text = "/start" + (f" {payload}" if payload else "")
        if not text:
            return
        name = " ".join(part for part in (sender.get("first_name"), sender.get("last_name")) if part).strip()
        source = self.build_source(
            chat_id=chat_id,
            chat_name=name or chat_id,
            chat_type="dm" if chat_id == user_id else "group",
            user_id=user_id,
            user_name=name or sender.get("username") or user_id,
        )
        timestamp_raw = update.get("timestamp") or message.get("timestamp")
        try:
            timestamp = datetime.fromtimestamp(int(timestamp_raw) / 1000, tz=timezone.utc) if timestamp_raw else datetime.now(timezone.utc)
        except (TypeError, ValueError, OSError):
            timestamp = datetime.now(timezone.utc)
        event = MessageEvent(
            text=text,
            message_type=MessageType.TEXT,
            source=source,
            message_id=str(message.get("message_id") or update.get("timestamp") or time.time_ns()),
            raw_message=update,
            timestamp=timestamp,
        )
        await self.handle_message(event)

    async def send(self, chat_id: str, content: str, reply_to: Optional[str] = None, metadata: Optional[dict[str, Any]] = None) -> SendResult:
        if not self._client:
            return SendResult(success=False, error="MAX client is not connected")
        result_id: Optional[str] = None
        formatted_content = _format_for_max(content)
        for chunk in self.truncate_message(formatted_content, self.MAX_MESSAGE_LENGTH):
            try:
                response = await self._client.post(
                    "/messages",
                    params={"chat_id": chat_id},
                    json={"text": chunk, "format": "markdown"},
                )
                response.raise_for_status()
                data = response.json()
                result_id = str((data.get("message") or {}).get("message_id") or result_id or "")
            except httpx.HTTPError as exc:
                logger.warning("[max] Send failed: %s", exc)
                return SendResult(success=False, error=str(exc))
        return SendResult(success=True, message_id=result_id)

    async def send_typing(self, chat_id: str, metadata: Optional[dict[str, Any]] = None) -> None:
        if not self._client:
            return
        try:
            response = await self._client.post(
                f"/chats/{chat_id}/actions",
                json={"action": "typing_on"},
            )
            response.raise_for_status()
        except httpx.HTTPError as exc:
            logger.debug("[max] Typing indicator failed: %s", exc)

    async def _send_media(self, chat_id: str, path: str, media_type: str, caption: str = "") -> SendResult:
        if not self._client:
            return SendResult(success=False, error="MAX client is not connected")
        file_path = Path(path)
        if not file_path.is_file():
            return SendResult(success=False, error=f"File not found: {file_path.name}")
        try:
            slot = await self._client.post("/uploads", params={"type": media_type})
            slot.raise_for_status()
            upload_data = slot.json()
            upload_url = upload_data.get("url")
            if not upload_url:
                return SendResult(success=False, error="MAX did not return an upload URL")
            content_type = mimetypes.guess_type(file_path.name)[0] or "application/octet-stream"
            with file_path.open("rb") as handle:
                upload = await self._client.post(upload_url, files={"data": (file_path.name, handle, content_type)})
            upload.raise_for_status()
            attachment_payload = upload.json()
            token = attachment_payload.get("token") or upload_data.get("token")
            if not token:
                return SendResult(success=False, error="MAX did not return a media token")
            for pause in (0, 1, 3):
                if pause:
                    await asyncio.sleep(pause)
                response = await self._client.post(
                    "/messages",
                    params={"chat_id": chat_id},
                    json={
                        "text": caption or None,
                        "format": "markdown" if caption else None,
                        "attachments": [{"type": media_type, "payload": {"token": token}}],
                    },
                )
                if response.status_code < 300:
                    data = response.json()
                    message_id = str((data.get("message") or {}).get("message_id") or "")
                    return SendResult(success=True, message_id=message_id)
                if "attachment.not.ready" not in response.text:
                    return SendResult(success=False, error=f"MAX media send failed: HTTP {response.status_code}")
            return SendResult(success=False, error="MAX attachment is not ready yet")
        except (httpx.HTTPError, OSError, ValueError) as exc:
            logger.warning("[max] Media send failed: %s", exc)
            return SendResult(success=False, error=str(exc))

    async def send_image_file(self, chat_id: str, path: str, caption: str = "") -> SendResult:
        return await self._send_media(chat_id, path, "image", caption)

    async def send_document(self, chat_id: str, path: str, caption: str = "") -> SendResult:
        return await self._send_media(chat_id, path, "file", caption)

    async def get_chat_info(self, chat_id: str) -> dict[str, Any]:
        return {"name": chat_id, "type": "dm", "chat_id": chat_id}


def _env_enablement() -> dict[str, Any] | None:
    if not _token():
        return None
    result: dict[str, Any] = {"token": _token()}
    home = os.getenv("MAX_HOME_CHANNEL", "").strip()
    if home:
        result["home_channel"] = {"chat_id": home, "name": os.getenv("MAX_HOME_CHANNEL_NAME", home)}
    return result


async def _standalone_send(pconfig, chat_id: str, message: str, *, thread_id=None, media_files=None, force_document=False) -> dict[str, Any]:
    token = _token() or str(getattr(pconfig, "token", "") or "")
    if not token:
        return {"error": "MAX_BOT_TOKEN is not configured"}
    try:
        async with httpx.AsyncClient(base_url=API_BASE_URL, headers=_headers(token), verify=_tls_context(), timeout=30.0) as client:
            for chunk in MaxAdapter.truncate_message(message, MAX_MESSAGE_LENGTH):
                response = await client.post("/messages", params={"chat_id": chat_id}, json={"text": chunk, "format": "markdown"})
                response.raise_for_status()
        return {"success": True, "platform": "max", "chat_id": chat_id}
    except httpx.HTTPError as exc:
        return {"error": f"MAX standalone send failed: {exc}"}


def register(ctx) -> None:
    ctx.register_platform(
        name="max",
        label="MAX",
        adapter_factory=lambda cfg: MaxAdapter(cfg),
        check_fn=check_requirements,
        validate_config=validate_config,
        is_connected=is_connected,
        required_env=["MAX_BOT_TOKEN"],
        install_hint="Configure MAX_BOT_TOKEN in ~/.hermes/.env",
        env_enablement_fn=_env_enablement,
        cron_deliver_env_var="MAX_HOME_CHANNEL",
        standalone_sender_fn=_standalone_send,
        allowed_users_env="MAX_ALLOWED_USERS",
        allow_all_env="MAX_ALLOW_ALL_USERS",
        max_message_length=MAX_MESSAGE_LENGTH,
        emoji="M",
        pii_safe=True,
        platform_hint=(
            "You are communicating through MAX. Write in Russian unless the user chooses another language. "
            "Format replies for a polished messenger experience: start with a short conclusion, use **bold** "
            "section labels, 3-7 short bullets, and blank lines between sections. Never use Markdown tables, "
            "ASCII tables, long dense paragraphs, or raw pipe characters. For a daily brief: show only urgent, "
            "today, and next actions; omit empty sections. Keep routine replies under 1,200 characters and offer "
            "to expand only when useful. MAX messages are limited to 4,000 characters."
        ),
    )

