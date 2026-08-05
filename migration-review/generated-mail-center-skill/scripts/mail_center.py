from __future__ import annotations

import argparse
import base64
import email
import imaplib
import json
import os
import smtplib
import sys
from email.header import decode_header, make_header
from email.message import EmailMessage
from pathlib import Path

from google.auth.transport.requests import AuthorizedSession, Request
from google.oauth2.credentials import Credentials


SKILL_DIR = Path(__file__).resolve().parents[1]
CONFIG = json.loads((SKILL_DIR / "config.json").read_text(encoding="utf-8"))


def hermes_home() -> Path:
    return Path(os.environ.get("HERMES_HOME", Path.home() / ".hermes"))


def secret(name: str) -> str:
    dotenv = hermes_home() / ".env"
    if dotenv.exists():
        for line in dotenv.read_text(encoding="utf-8-sig").splitlines():
            if line.startswith(f"{name}="):
                return line.split("=", 1)[1].strip()
    return os.environ.get(name, "").strip()


def google_session() -> AuthorizedSession:
    token = hermes_home() / "google_token.json"
    creds = Credentials.from_authorized_user_file(token)
    if not creds.valid and creds.refresh_token:
        creds.refresh(Request())
        token.write_text(creds.to_json(), encoding="utf-8")
    return AuthorizedSession(creds)


def mailru_connection() -> imaplib.IMAP4_SSL:
    client = imaplib.IMAP4_SSL(
        CONFIG["mailru_imap_host"], CONFIG["mailru_imap_port"], timeout=30
    )
    client.login(CONFIG["mailru_address"], secret("MAIL_RU_SMTP_PASSWORD"))
    return client


def decoded(value: str | None) -> str:
    return str(make_header(decode_header(value))) if value else ""


def list_gmail(unread: bool, limit: int) -> list[dict[str, str]]:
    session = google_session()
    query = "in:inbox is:unread" if unread else "in:inbox"
    response = session.get(
        "https://gmail.googleapis.com/gmail/v1/users/me/messages",
        params={"q": query, "maxResults": limit}, timeout=30,
    )
    response.raise_for_status()
    rows = []
    for item in response.json().get("messages", []):
        detail = session.get(
            f"https://gmail.googleapis.com/gmail/v1/users/me/messages/{item['id']}",
            params={"format": "metadata", "metadataHeaders": ["From", "Subject", "Date"]},
            timeout=30,
        )
        detail.raise_for_status()
        headers = {
            header["name"].lower(): header["value"]
            for header in detail.json().get("payload", {}).get("headers", [])
        }
        rows.append({
            "id": item["id"], "from": headers.get("from", ""),
            "subject": headers.get("subject", ""), "date": headers.get("date", ""),
        })
    return rows


def list_mailru(unread: bool, limit: int) -> list[dict[str, str]]:
    client = mailru_connection()
    try:
        client.select("INBOX", readonly=True)
        status, data = client.uid("search", None, "UNSEEN" if unread else "ALL")
        if status != "OK" or not data:
            return []
        rows = []
        for uid in data[0].split()[-limit:][::-1]:
            status, payload = client.uid(
                "fetch", uid, "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE)])"
            )
            if status != "OK" or not payload or not isinstance(payload[0], tuple):
                continue
            msg = email.message_from_bytes(payload[0][1])
            rows.append({
                "id": uid.decode("ascii", errors="ignore"),
                "from": decoded(msg.get("From")), "subject": decoded(msg.get("Subject")),
                "date": decoded(msg.get("Date")),
            })
        return rows
    finally:
        client.logout()


def gmail_send(sender: str, recipient: str, subject: str, body: str) -> None:
    message = EmailMessage()
    message["From"], message["To"], message["Subject"] = sender, recipient, subject
    message.set_content(body)
    raw = base64.urlsafe_b64encode(message.as_bytes()).decode("ascii")
    response = google_session().post(
        "https://gmail.googleapis.com/gmail/v1/users/me/messages/send",
        json={"raw": raw}, timeout=30,
    )
    response.raise_for_status()


def direct_mailru_send(recipient: str, subject: str, body: str) -> None:
    message = EmailMessage()
    message["From"] = CONFIG["mailru_address"]
    message["To"], message["Subject"] = recipient, subject
    message.set_content(body)
    with smtplib.SMTP_SSL(CONFIG["smtp_host"], CONFIG["smtp_port"], timeout=15) as client:
        client.login(CONFIG["mailru_address"], secret("MAIL_RU_SMTP_PASSWORD"))
        client.send_message(message)


def status() -> dict[str, str]:
    result = {"gmail_receive": "error", "gmail_send": "ok", "mailru_receive": "error"}
    try:
        response = google_session().get(
            "https://gmail.googleapis.com/gmail/v1/users/me/profile", timeout=20
        )
        result["gmail_receive"] = "ok" if response.ok else f"http-{response.status_code}"
    except Exception as exc:
        result["gmail_receive"] = type(exc).__name__
    try:
        client = mailru_connection()
        client.logout()
        result["mailru_receive"] = "ok"
    except Exception as exc:
        result["mailru_receive"] = type(exc).__name__
    try:
        response = google_session().get(
            "https://gmail.googleapis.com/gmail/v1/users/me/settings/sendAs", timeout=20
        )
        aliases = response.json().get("sendAs", []) if response.ok else []
        verified = any(
            row.get("sendAsEmail") == CONFIG["mailru_address"]
            and row.get("verificationStatus") == "accepted" for row in aliases
        )
        result["mailru_send"] = "ok" if verified else "alias-not-verified"
    except Exception as exc:
        result["mailru_send"] = type(exc).__name__
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="Hermes mail center")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("status")
    listing = sub.add_parser("list")
    listing.add_argument("--account", choices=["gmail", "mailru"], required=True)
    listing.add_argument("--unread", action="store_true")
    listing.add_argument("--limit", type=int, default=10)
    sending = sub.add_parser("send")
    sending.add_argument("--account", choices=["gmail", "mailru"], required=True)
    sending.add_argument("--to", required=True)
    sending.add_argument("--subject", required=True)
    sending.add_argument("--body", required=True)
    args = parser.parse_args()

    if args.command == "status":
        print(json.dumps(status(), ensure_ascii=False))
    elif args.command == "list":
        rows = list_gmail(args.unread, args.limit) if args.account == "gmail" else list_mailru(args.unread, args.limit)
        print(json.dumps(rows, ensure_ascii=False))
    else:
        sender = CONFIG["gmail_address"] if args.account == "gmail" else CONFIG["mailru_address"]
        if args.account == "gmail" or CONFIG.get("mailru_send_mode") == "gmail-send-as":
            gmail_send(sender, args.to, args.subject, args.body)
        else:
            direct_mailru_send(args.to, args.subject, args.body)
        print("Mail sent successfully.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"Mail operation failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise SystemExit(1)
