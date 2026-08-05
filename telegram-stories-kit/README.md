# Telegram Stories for Hermes

This kit publishes stories to the owner's Telegram account through the
official Telegram Business Bot API. It avoids a full-access Telethon user
session and does not modify Hermes core.

## One-time setup

1. Copy `hermes-plugin` to `~/.hermes/plugins/telegram-stories`.
2. Run `hermes plugins enable telegram-stories`.
3. Stop the Hermes Telegram gateway temporarily.
4. Start the capture script with the Hermes virtualenv:

   `python scripts/capture_business_connection.py --confirm-gateway-stopped --timeout 120`

5. While it waits, open Telegram **Settings → Telegram Business → Chatbots**,
   connect the same bot used by Hermes, and grant **Manage Stories**.
6. Restart the Hermes gateway.

The connection identifier is saved under
`telegram_stories.business_connection_id` in `config.yaml`. The bot token stays
in `.env`.

## Use

Place media in `~/.hermes/workspace/stories/inbox` and ask Hermes to call:

- `telegram_story(action="status")`
- `telegram_story(action="publish_photo", path="...", caption="...", confirm=true)`
- `telegram_story(action="delete", story_id=123, confirm=true)`

Photo: JPEG/PNG, exactly 1080×1920, at most 10 MB.

Video: MP4 with H.265/HEVC, exactly 720×1280, at most 60 seconds and 30 MB.

Publishing and deletion are refused unless `confirm=true`.
