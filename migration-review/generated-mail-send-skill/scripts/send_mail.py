from __future__ import annotations

import argparse
import json
import os
import smtplib
import sys
from email.message import EmailMessage
from pathlib import Path


SKILL_DIR = Path(__file__).resolve().parents[1]
CONFIG = json.loads((SKILL_DIR / "config.json").read_text(encoding="utf-8"))


def env_value(name: str) -> str:
    home = Path(os.environ.get("HERMES_HOME", Path.home() / ".hermes"))
    dotenv = home / ".env"
    if dotenv.exists():
        for line in dotenv.read_text(encoding="utf-8").splitlines():
            if line.startswith(f"{name}="):
                return line.split("=", 1)[1].strip()
    return os.environ.get(name, "").strip()


def main() -> int:
    parser = argparse.ArgumentParser(description="Send mail through configured Mail.ru SMTP.")
    parser.add_argument("--to", required=True)
    parser.add_argument("--subject", required=True)
    parser.add_argument("--body", required=True)
    args = parser.parse_args()

    password = env_value("MAIL_RU_SMTP_PASSWORD")
    if not password:
        print("Mail.ru SMTP is not configured: app password is missing.", file=sys.stderr)
        return 2

    message = EmailMessage()
    message["From"] = CONFIG["sender"]
    message["To"] = args.to
    message["Subject"] = args.subject
    message.set_content(args.body)

    with smtplib.SMTP_SSL(CONFIG["smtp_host"], CONFIG["smtp_port"], timeout=30) as client:
        client.login(CONFIG["sender"], password)
        client.send_message(message)
    print("Mail sent successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
