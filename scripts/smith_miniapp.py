from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import parse_qsl

import yaml
from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

APP_DIR = Path(__file__).resolve().parent.parent / "miniapp" / "smith"
HERMES_HOME = Path(os.environ.get("HERMES_HOME", Path.home() / "AppData" / "Local" / "hermes"))
SMITH_BOARD = "smith"
LOGGER = logging.getLogger(__name__)


def load_env() -> None:
    path = HERMES_HOME / ".env"
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def allowed_user_ids() -> set[int]:
    path = HERMES_HOME / "config.yaml"
    if not path.is_file():
        return set()
    try:
        config = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        ids = config.get("smith_miniapp", {}).get("allowed_user_ids", [])
        return {int(user_id) for user_id in ids}
    except (OSError, TypeError, ValueError, yaml.YAMLError):
        return set()


load_env()
BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
ALLOWED_USER_IDS = allowed_user_ids()


class DelegateBody(BaseModel):
    agent: str = Field(min_length=1, max_length=64)
    prompt: str = Field(min_length=1, max_length=8000)
    template: str = Field(default="", max_length=160)


AGENTS = [
    {"id": "assistant", "name": "Личный помощник", "role": "Операционный центр", "icon": "01"},
    {"id": "researcher", "name": "Исследователь", "role": "Глубокий поиск и проверка", "icon": "02"},
    {"id": "copywriter", "name": "Копирайтер", "role": "Тексты и упаковка", "icon": "03"},
    {"id": "secretary", "name": "Секретарь", "role": "Протоколы и поручения", "icon": "04"},
]

BOARD_COLUMNS = (
    ("backlog", "В очереди", {"triage", "todo", "scheduled", "ready"}),
    ("active", "В работе", {"running", "review"}),
    ("blocked", "Стоп", {"blocked"}),
    ("done", "Готово", {"done"}),
)


def telegram_user(raw: str) -> dict:
    if not BOT_TOKEN:
        raise HTTPException(status_code=503, detail="Токен Telegram-бота не настроен")
    pairs = dict(parse_qsl(raw, keep_blank_values=True))
    supplied_hash = pairs.pop("hash", "")
    auth_date = int(pairs.get("auth_date", "0") or 0)
    if not supplied_hash or not auth_date or abs(time.time() - auth_date) > 86400:
        raise HTTPException(status_code=401, detail="Сессия Telegram истекла. Откройте приложение заново.")
    check = "\n".join(f"{key}={value}" for key, value in sorted(pairs.items()))
    secret = hmac.new(b"WebAppData", BOT_TOKEN.encode(), hashlib.sha256).digest()
    expected = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, supplied_hash):
        raise HTTPException(status_code=401, detail="Не удалось проверить сессию Telegram")
    try:
        user = json.loads(pairs.get("user", "{}"))
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=401, detail="Данные пользователя Telegram повреждены") from exc
    user_id = user.get("id")
    if not ALLOWED_USER_IDS or user_id not in ALLOWED_USER_IDS:
        raise HTTPException(status_code=403, detail="Доступ к Mini App не разрешён для этого аккаунта")
    return user


def principal(init_data: str | None) -> dict:
    if not init_data:
        raise HTTPException(status_code=401, detail="Откройте Mini App из Telegram")
    return telegram_user(init_data)


def ensure_smith_board() -> None:
    from hermes_cli import kanban_db

    kanban_db.create_board(
        SMITH_BOARD,
        name="Смит",
        description="Поручения оркестратору Смиту",
        icon="brain",
        color="#39d98a",
    )


def task_payload(task) -> dict:
    return {
        "id": str(task.id),
        "title": (task.title or "Задача без названия").strip(),
        "assignee": task.assignee or "assistant",
        "status": task.status,
        "priority": int(task.priority or 0),
        "created_at": int(task.created_at or 0),
        "result": (task.result or "").strip()[:1200],
    }


def board_snapshot() -> dict:
    try:
        from hermes_cli import kanban_db

        ensure_smith_board()
        conn = kanban_db.connect(board=SMITH_BOARD)
        try:
            tasks = kanban_db.list_tasks(conn, include_archived=False, limit=80)
        finally:
            conn.close()
    except Exception:
        LOGGER.exception("Smith Mini App: cannot load Kanban board")
        return {"columns": [], "counts": {}, "total": 0}

    columns = []
    counts: dict[str, int] = {}
    for column_id, title, statuses in BOARD_COLUMNS:
        cards = [task_payload(task) for task in tasks if task.status in statuses]
        columns.append({"id": column_id, "title": title, "count": len(cards), "tasks": cards})
        counts[column_id] = len(cards)
    return {"columns": columns, "counts": counts, "total": len(tasks)}


def mirror_to_kanban(task: dict, agent: dict, prompt: str, template: str) -> str | None:
    from hermes_cli import kanban_db

    ensure_smith_board()
    conn = kanban_db.connect(board=SMITH_BOARD)
    try:
        return kanban_db.create_task(
            conn,
            title=template or prompt[:120],
            body=task["prompt"],
            assignee=agent["id"],
            created_by="smith-miniapp",
            workspace_kind="scratch",
            triage=False,
            idempotency_key=f"smith:{task['id']}",
            skills=[agent["id"]],
            board=SMITH_BOARD,
        )
    finally:
        conn.close()


def run_queue_worker(stop_event: threading.Event, interval: float = 2.0) -> None:
    """Run Mini App work only when no Dashboard worker already owns the queue."""
    from hermes_cli import smith_queue

    while not stop_event.is_set():
        if not smith_queue.acquire_worker_lock():
            stop_event.wait(interval)
            continue
        try:
            while not stop_event.is_set():
                smith_queue.acquire_worker_lock()
                smith_queue.requeue_stale_running()
                if not smith_queue.process_next_task():
                    stop_event.wait(interval)
        except Exception:
            LOGGER.exception("Smith Mini App: queue worker failed")
            stop_event.wait(interval)
        finally:
            smith_queue.release_worker_lock()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    stop_event = threading.Event()
    worker = threading.Thread(
        target=run_queue_worker,
        args=(stop_event,),
        daemon=True,
        name="smith-miniapp-worker",
    )
    worker.start()
    try:
        yield
    finally:
        stop_event.set()
        worker.join(timeout=3)


app = FastAPI(title="Smith Mini App", docs_url=None, redoc_url=None, lifespan=lifespan)


@app.get("/health")
async def health():
    return {"ok": True, "access_configured": bool(ALLOWED_USER_IDS)}


@app.get("/api/status")
async def status(x_telegram_init_data: str | None = Header(default=None)):
    user = principal(x_telegram_init_data)
    from hermes_cli.smith_queue import get_stats

    board = board_snapshot()
    return {
        "user": {"name": user.get("first_name") or "Пользователь"},
        "agents": AGENTS,
        "queue": get_stats(),
        "kanban": board["counts"],
        "board_total": board["total"],
    }


@app.get("/api/board")
async def board(x_telegram_init_data: str | None = Header(default=None)):
    principal(x_telegram_init_data)
    return board_snapshot()


@app.post("/api/delegate")
async def delegate(body: DelegateBody, x_telegram_init_data: str | None = Header(default=None)):
    principal(x_telegram_init_data)
    agent = next((item for item in AGENTS if item["id"] == body.agent), None)
    prompt = body.prompt.strip()
    if not agent or not prompt:
        raise HTTPException(status_code=400, detail="Выберите агента и опишите задачу")
    from hermes_cli.smith_queue import attach_kanban_task, enqueue

    full_prompt = (
        f"Ты - {agent['name']} ({agent['role']}).\n\n"
        f"Задача: {prompt}\n\n"
        "Ответь по-русски, кратко и по делу."
    )
    task = enqueue(agent["id"], agent["name"], full_prompt, body.template.strip())
    card_id = mirror_to_kanban(task, agent, prompt, body.template.strip())
    attach_kanban_task(task["id"], card_id)
    return {
        "ok": True,
        "message": f"Задача передана агенту «{agent['name']}».",
        "task_id": task["id"],
        "kanban_task_id": card_id,
    }


@app.get("/")
async def index():
    return FileResponse(
        APP_DIR / "index.html",
        media_type="text/html; charset=utf-8",
        headers={"Cache-Control": "no-store"},
    )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=9120, log_level="warning")