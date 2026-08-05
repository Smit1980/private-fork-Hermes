"""Send a Bot API 10.2 block-based smoke test using the active Hermes token."""
from __future__ import annotations

import argparse
import asyncio
import os
import sys
from pathlib import Path


def _load_token(env_path: Path) -> str:
    for line in env_path.read_text(encoding="utf-8-sig").splitlines():
        if line.strip().startswith("TELEGRAM_BOT_TOKEN="):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    raise RuntimeError(f"TELEGRAM_BOT_TOKEN is missing from {env_path}")


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--app", type=Path, required=True)
    parser.add_argument("--home", type=Path, required=True)
    parser.add_argument("--chat-id", required=True)
    args = parser.parse_args()

    sys.path.insert(0, str(args.app))
    from telegram import Bot
    from plugins.platforms.telegram.message_spec import (
        ActionSpec,
        ChecklistItem,
        MessageSpec,
        SectionSpec,
        TableSpec,
        render_rich_blocks,
    )

    spec = MessageSpec(
        title="Тест единого Rich-формата",
        summary="Hermes отправил это сообщение настоящими блоками Telegram Bot API 10.2.",
        sections=(
            SectionSpec("Что проверено", "Заголовки, список, таблица, Details и активная ссылка."),
        ),
        checklist=(
            ChecklistItem("MiniMax отвечает", True),
            ChecklistItem("Telegram gateway подключён", True),
            ChecklistItem("Cron доставляет сообщения", True),
        ),
        table=TableSpec(
            headers=("Контур", "Статус"),
            rows=(("Василиса", "Работает"), ("Researcher", "Подключён")),
        ),
        details="Длинные пояснения теперь можно скрывать внутри раскрываемого блока.",
        footer="HermesNext · автоматическая проверка",
        actions=(ActionSpec("Документация Telegram", url="https://core.telegram.org/bots/api#rich-message-formatting-options"),),
        urgency="normal",
    )
    async with Bot(_load_token(args.home / ".env")) as bot:
        result = await bot.do_api_request(
            "sendRichMessage",
            api_kwargs={
                "chat_id": int(args.chat_id),
                "rich_message": render_rich_blocks(spec),
                "reply_markup": {
                    "inline_keyboard": [[{
                        "text": "Документация Telegram",
                        "url": "https://core.telegram.org/bots/api#rich-message-formatting-options",
                    }]],
                },
            },
        )
    message_id = result.get("message_id") if isinstance(result, dict) else None
    print(f"RICH_TEST_OK message_id={message_id or 'unknown'}")


if __name__ == "__main__":
    asyncio.run(main())
