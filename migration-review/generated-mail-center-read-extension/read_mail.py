from __future__ import annotations

import argparse
import base64
import email
import imaplib
import json
import os
import sys
from email.header import decode_header, make_header
from pathlib import Path

from google.auth.transport.requests import AuthorizedSession, Request
from google.oauth2.credentials import Credentials


def home() -> Path:
    return Path(os.environ.get("HERMES_HOME", Path.home() / ".hermes"))


def app_password() -> str:
    for line in (home() / ".env").read_text(encoding="utf-8-sig").splitlines():
        if line.startswith("MAIL_RU_SMTP_PASSWORD="):
            return line.split("=", 1)[1].strip()
    raise RuntimeError("Mail.ru app password is missing")


def decoded(value: str | None) -> str:
    return str(make_header(decode_header(value))) if value else ""


def body(msg: email.message.Message) -> str:
    parts = msg.walk() if msg.is_multipart() else [msg]
    for part in parts:
        if part.get_content_type() != "text/plain":
            continue
        payload = part.get_payload(decode=True) or b""
        return payload.decode(part.get_content_charset() or "utf-8", errors="replace")[:20_000]
    return ""


def result(message_id: str, msg: email.message.Message) -> dict[str, str]:
    return {
        "id": message_id,
        "from": decoded(msg.get("From")),
        "subject": decoded(msg.get("Subject")),
        "date": decoded(msg.get("Date")),
        "body": body(msg),
    }


def read_gmail(message_id: str) -> dict[str, str]:
    token = home() / "google_token.json"
    creds = Credentials.from_authorized_user_file(token)
    if not creds.valid and creds.refresh_token:
        creds.refresh(Request())
        token.write_text(creds.to_json(), encoding="utf-8")
    response = AuthorizedSession(creds).get(
        f"https://gmail.googleapis.com/gmail/v1/users/me/messages/{message_id}",
        params={"format": "raw"}, timeout=30,
    )
    response.raise_for_status()
    raw = base64.urlsafe_b64decode(response.json()["raw"] + "===")
    return result(message_id, email.message_from_bytes(raw))


def read_mailru(message_id: str) -> dict[str, str]:
    client = imaplib.IMAP4_SSL("imap.mail.ru", 993, timeout=30)
    client.login("komfortchel@mail.ru", app_password())
    try:
        client.select("INBOX", readonly=True)
        status, payload = client.uid("fetch", message_id.encode("ascii"), "(BODY.PEEK[])")
        if status != "OK" or not payload:
            raise ValueError("Mail.ru message not found")
        raw = next((item[1] for item in payload if isinstance(item, tuple)), None)
        if not raw:
            raise ValueError("Mail.ru message body is empty")
        return result(message_id, email.message_from_bytes(raw))
    finally:
        client.logout()


def main() -> int:
    parser = argparse.ArgumentParser(description="Read a message without marking it read")
    parser.add_argument("--account", choices=["gmail", "mailru"], required=True)
    parser.add_argument("--id", required=True)
    args = parser.parse_args()
    item = read_gmail(args.id) if args.account == "gmail" else read_mailru(args.id)
    print(json.dumps(item, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"Mail read failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise SystemExit(1)
