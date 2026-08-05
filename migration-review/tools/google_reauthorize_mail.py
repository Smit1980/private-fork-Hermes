from __future__ import annotations

from pathlib import Path

from google_auth_oauthlib.flow import InstalledAppFlow


HERMES_HOME = Path(r"C:\Users\user\AppData\Local\HermesNext\home")
CLIENT_SECRET = HERMES_HOME / "google_client_secret.json"
TOKEN = HERMES_HOME / "google_token.json"
SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.send",
    "https://www.googleapis.com/auth/gmail.modify",
    "https://www.googleapis.com/auth/gmail.settings.basic",
    "https://www.googleapis.com/auth/calendar",
]


def main() -> None:
    if not CLIENT_SECRET.exists():
        raise SystemExit(f"Google client secret is missing: {CLIENT_SECRET}")

    flow = InstalledAppFlow.from_client_secrets_file(str(CLIENT_SECRET), SCOPES)
    credentials = flow.run_local_server(
        host="localhost",
        port=8087,
        open_browser=True,
        authorization_prompt_message="Open this URL in a browser to authorize Google:\n{url}",
        success_message="Authorization complete. You may close this browser tab.",
    )
    backup = TOKEN.with_suffix(".json.before-mail-settings")
    if TOKEN.exists():
        backup.write_bytes(TOKEN.read_bytes())
    TOKEN.write_text(credentials.to_json(), encoding="utf-8")
    print("Google mail authorization saved for HermesNext.")


if __name__ == "__main__":
    main()
