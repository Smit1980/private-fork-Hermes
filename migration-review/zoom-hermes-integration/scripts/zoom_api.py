#!/usr/bin/env python3
"""Read-only Zoom Server-to-Server API helper for Hermes Next."""
from __future__ import annotations

import argparse
import base64
import json
import os
import urllib.parse
import urllib.request
from datetime import date, timedelta
from pathlib import Path
from typing import Any


def load_profile_env() -> None:
    """Load missing credentials from the active Hermes profile without logging them."""
    raw_home = os.getenv("HERMES_HOME", "").strip()
    candidates = []
    if raw_home:
        candidates.append(Path(raw_home).expanduser() / ".env")
    candidates.append(Path.home() / "AppData/Local/HermesNext/home/.env")
    for path in candidates:
        if not path.is_file():
            continue
        for raw_line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            if key and key not in os.environ:
                os.environ[key] = value.strip().strip('"').strip("'")
        return

def credentials(account: int) -> tuple[str, str, str]:
    prefix = "ZOOM_" if account == 1 else "ZOOM2_"
    values = tuple(os.getenv(prefix + suffix, "").strip() for suffix in ("ACCOUNT_ID", "CLIENT_ID", "CLIENT_SECRET"))
    if not all(values):
        raise SystemExit(f"{prefix} credentials are not configured")
    return values  # type: ignore[return-value]


def request_json(url: str, *, headers: dict[str, str] | None = None, data: bytes | None = None) -> dict[str, Any]:
    merged = {"User-Agent": "HermesNext-Zoom/1.0"}
    merged.update(headers or {})
    request = urllib.request.Request(url, headers=merged, data=data)
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8", errors="replace"))


def access_token(account: int) -> str:
    account_id, client_id, client_secret = credentials(account)
    basic = base64.b64encode(f"{client_id}:{client_secret}".encode()).decode()
    data = urllib.parse.urlencode({"grant_type": "account_credentials", "account_id": account_id}).encode()
    payload = request_json(
        "https://zoom.us/oauth/token",
        headers={"Authorization": f"Basic {basic}", "Content-Type": "application/x-www-form-urlencoded"},
        data=data,
    )
    return str(payload["access_token"])


def api(account: int, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    query = "?" + urllib.parse.urlencode(params) if params else ""
    return request_json(
        f"https://api.zoom.us/v2/{path.lstrip('/')}{query}",
        headers={"Authorization": f"Bearer {access_token(account)}"},
    )


def users(account: int) -> list[dict[str, Any]]:
    return list(api(account, "users", {"page_size": 100}).get("users") or [])


def main() -> None:
    load_profile_env()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("status", "meetings", "recordings"))
    parser.add_argument("--account", type=int, choices=(1, 2), default=1)
    parser.add_argument("--max", type=int, default=20)
    parser.add_argument("--from-date", default=str(date.today() - timedelta(days=30)))
    parser.add_argument("--to-date", default=str(date.today()))
    args = parser.parse_args()

    account_users = users(args.account)
    if args.command == "status":
        print(json.dumps({"account": args.account, "oauth": "ok", "users": len(account_users)}, ensure_ascii=False))
        return

    key = "meetings"
    output: list[dict[str, Any]] = []
    for user in account_users:
        user_id = str(user.get("id") or "")
        if not user_id:
            continue
        if args.command == "meetings":
            payload = api(args.account, f"users/{urllib.parse.quote(user_id)}/meetings", {"type": "upcoming", "page_size": min(args.max, 100)})
        else:
            key = "meetings"
            payload = api(
                args.account,
                f"users/{urllib.parse.quote(user_id)}/recordings",
                {"from": args.from_date, "to": args.to_date, "page_size": min(args.max, 100)},
            )
        output.extend(payload.get(key) or [])
        if len(output) >= args.max:
            break
    print(json.dumps({"account": args.account, "command": args.command, "items": output[: args.max]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
