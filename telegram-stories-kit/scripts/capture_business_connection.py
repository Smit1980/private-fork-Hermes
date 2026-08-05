"""Capture and save a Telegram Business connection for the Hermes bot.

Run only while the Hermes Telegram gateway is stopped: Telegram getUpdates
must have a single consumer during this one-time setup.
"""

from __future__ import annotations

import argparse
import sys
import time
from typing import Any

import requests

from hermes_cli.config import get_env_value, set_config_value


def api(method: str, token: str, data: dict[str, Any]) -> Any:
    try:
        response = requests.post(
            f"https://api.telegram.org/bot{token}/{method}", data=data, timeout=(10, 40)
        )
        payload = response.json()
    except requests.RequestException as exc:
        raise RuntimeError(f"Telegram network error: {type(exc).__name__}") from None
    except ValueError:
        raise RuntimeError("Telegram returned a non-JSON response") from None
    if not response.ok or not payload.get("ok"):
        raise RuntimeError(str(payload.get("description", "Telegram request failed"))[:300])
    return payload.get("result")


def verify(token: str, connection_id: str) -> bool:
    connection = api("getBusinessConnection", token, {"business_connection_id": connection_id})
    rights = connection.get("rights") or {}
    return bool(connection.get("is_enabled") and rights.get("can_manage_stories"))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--confirm-gateway-stopped", action="store_true")
    parser.add_argument("--timeout", type=int, default=120)
    parser.add_argument("--business-connection-id")
    args = parser.parse_args()
    if not args.confirm_gateway_stopped:
        parser.error("stop the Hermes gateway, then pass --confirm-gateway-stopped")

    token = get_env_value("TELEGRAM_BOT_TOKEN")
    if not token:
        print("TELEGRAM_BOT_TOKEN is not configured in Hermes .env", file=sys.stderr)
        return 2

    if args.business_connection_id:
        connection_id = args.business_connection_id.strip()
        if not verify(token, connection_id):
            print("Connection is disabled or lacks Manage Stories", file=sys.stderr)
            return 3
        set_config_value("telegram_stories.business_connection_id", connection_id)
        print("Business connection verified and saved.")
        return 0

    print("Waiting for Telegram Business connection (no secrets will be printed)...")
    deadline = time.monotonic() + max(10, args.timeout)
    offset = None
    while time.monotonic() < deadline:
        data = {
            "timeout": 20,
            "allowed_updates": '["business_connection"]',
        }
        if offset is not None:
            data["offset"] = offset
        updates = api("getUpdates", token, data) or []
        for update in updates:
            offset = int(update["update_id"]) + 1
            connection = update.get("business_connection") or {}
            rights = connection.get("rights") or {}
            if connection.get("is_enabled") and rights.get("can_manage_stories"):
                set_config_value(
                    "telegram_stories.business_connection_id", str(connection["id"])
                )
                print("Business connection with Manage Stories verified and saved.")
                return 0
    print("Timed out without a valid Business connection.", file=sys.stderr)
    return 4


if __name__ == "__main__":
    raise SystemExit(main())

