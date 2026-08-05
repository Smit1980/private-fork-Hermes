from __future__ import annotations

import hashlib
import hmac
import importlib.util
import json
import time
import urllib.parse
from pathlib import Path

from fastapi.testclient import TestClient


def _init_data(token: str, user_id: int) -> str:
    pairs = {
        "auth_date": str(int(time.time())),
        "query_id": "smith-miniapp-test",
        "user": json.dumps({"id": user_id, "first_name": "Test"}, separators=(",", ":")),
    }
    check = "\n".join(f"{key}={pairs[key]}" for key in sorted(pairs))
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    pairs["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    return urllib.parse.urlencode(pairs)


def _load_miniapp(root: Path):
    script = root / "scripts" / "smith_miniapp.py"
    spec = importlib.util.spec_from_file_location("smith_miniapp_isolated", script)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_signed_miniapp_request_creates_queue_and_kanban_card(monkeypatch, tmp_path):
    token = "test-miniapp-token"
    user_id = 777001
    (tmp_path / ".env").write_text(f"TELEGRAM_BOT_TOKEN={token}\n", encoding="utf-8")
    (tmp_path / "config.yaml").write_text(
        f"smith_miniapp:\n  allowed_user_ids:\n    - {user_id}\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))

    root = Path(__file__).resolve().parents[1]
    module = _load_miniapp(root)
    client = TestClient(module.app)
    headers = {"X-Telegram-Init-Data": _init_data(token, user_id)}

    status = client.get("/api/status", headers=headers)
    assert status.status_code == 200
    assert len(status.json()["agents"]) == 4
    assert status.json()["board_total"] == 0

    board = client.get("/api/board", headers=headers)
    assert board.status_code == 200
    assert [column["id"] for column in board.json()["columns"]] == [
        "backlog", "active", "blocked", "done",
    ]

    queued = client.post(
        "/api/delegate",
        headers=headers,
        json={"agent": "researcher", "prompt": "Проверка изолированного Mini App"},
    )
    assert queued.status_code == 200
    body = queued.json()
    assert body["kanban_task_id"]

    board = client.get("/api/board", headers=headers)
    assert board.status_code == 200
    ready = next(column for column in board.json()["columns"] if column["id"] == "backlog")
    assert ready["count"] == 1
    assert ready["tasks"][0]["assignee"] == "researcher"

    from hermes_cli import smith_queue

    assert smith_queue.get_stats()["pending"] == 1