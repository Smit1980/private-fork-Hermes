#!/usr/bin/env python3
"""Send notification to expert chat via Telegram Bot API.
Usage: notify_expert.py <text>

Reads bot token from the Hermes profile .env file.
"""

import sys
import os
import re
import urllib.request
import urllib.parse
import json

ENV_FILE = os.path.expanduser(
    "~/AppData/Local/hermes/profiles/nika-sales/.env"
)
CHAT_ID = "803705194"


def get_token():
    with open(ENV_FILE, "r", encoding="utf-8") as f:
        for line in f:
            m = re.match(r"TELEGRAM_BOT_TOKEN=(.+)", line.strip())
            if m:
                return m.group(1)
    return None


def send_message(token, text):
    data = urllib.parse.urlencode({"chat_id": CHAT_ID, "text": text}).encode()
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/sendMessage", data=data
    )
    try:
        resp = urllib.request.urlopen(req)
        result = json.loads(resp.read().decode())
        if result.get("ok"):
            return True, None
        else:
            return False, str(result)
    except Exception as e:
        return False, str(e)


def main():
    if len(sys.argv) < 2:
        print("Usage: notify_expert.py <text>", file=sys.stderr)
        sys.exit(1)

    text = sys.argv[1]
    token = get_token()

    if not token:
        print("ERROR: Could not read bot token from .env", file=sys.stderr)
        sys.exit(1)

    ok, err = send_message(token, text)
    if ok:
        print("OK: notification sent")
    else:
        print(f"ERROR: {err}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
