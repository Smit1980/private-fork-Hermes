from types import SimpleNamespace

from gateway.session import Platform, SessionSource
from plugins.platforms.telegram.adapter import TelegramAdapter
from plugins.platforms.telegram.business import (
    latest_business_connection_record,
    record_business_connection,
)


def test_business_connection_survives_session_roundtrip():
    source = SessionSource(
        platform=Platform.TELEGRAM,
        chat_id="123",
        business_connection_id="biz-42",
    )

    restored = SessionSource.from_dict(source.to_dict())

    assert restored.business_connection_id == "biz-42"


def test_business_metadata_disables_draft_streaming():
    adapter = object.__new__(TelegramAdapter)
    adapter._bot = SimpleNamespace(send_message_draft=object())

    assert adapter.supports_draft_streaming(
        "dm", {"telegram_business_connection_id": "biz-42"}
    ) is False


def test_business_auto_reply_respects_enabled_and_allowlist():
    adapter = object.__new__(TelegramAdapter)
    adapter.config = SimpleNamespace(
        extra={
            "business": {
                "enabled": True,
                "auto_reply": True,
                "allow_chat_ids": ["100"],
            }
        }
    )

    assert adapter._business_auto_reply_allowed("100") is True
    assert adapter._business_auto_reply_allowed("200") is False


def test_latest_business_connection_keeps_story_permission(tmp_path, monkeypatch):
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    connection = SimpleNamespace(
        id="biz-42",
        user=SimpleNamespace(id=7, username="owner"),
        is_enabled=True,
        rights=SimpleNamespace(can_reply=True, can_manage_stories=True),
    )

    record_business_connection(connection)
    latest = latest_business_connection_record()

    assert latest is not None
    assert latest["business_connection_id"] == "biz-42"
    assert latest["can_manage_stories"] is True