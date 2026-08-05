"""Smith task queue for cross-process dashboard delegation.

Tasks posted via POST /api/smith/delegate are stored in a JSON file and
picked up by the cron-based Smith queue processor.
"""

from __future__ import annotations

import json
import logging
import os
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Callable, Optional

logger = logging.getLogger(__name__)
_STATE_LOCK = threading.Lock()
_WORKER_TOKEN = f"{os.getpid()}:{uuid.uuid4().hex}"


def _queue_file() -> Path:
    base = os.environ.get("HERMES_HOME", os.path.expanduser("~/.hermes"))
    return Path(base) / "smith_queue.json"


def _worker_lock_file() -> Path:
    base = os.environ.get("HERMES_HOME", os.path.expanduser("~/.hermes"))
    return Path(base) / "smith_queue.worker.lock"


def _empty_state() -> dict[str, Any]:
    return {"pending": [], "running": [], "completed": []}


def _read() -> dict[str, Any]:
    path = _queue_file()
    if not path.exists():
        return _empty_state()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return _empty_state()
    if not isinstance(data, dict):
        return _empty_state()
    for key in ("pending", "running", "completed"):
        if not isinstance(data.get(key), list):
            data[key] = []

    # Hermes builds prior to the queue worker used one flat ``tasks`` list.
    # Fold it into the state-machine lists once, preserving every task.
    legacy_tasks = data.get("tasks")
    if isinstance(legacy_tasks, list):
        known_ids = {
            str(task.get("id"))
            for key in ("pending", "running", "completed")
            for task in data[key]
            if isinstance(task, dict)
        }
        for task in legacy_tasks:
            if not isinstance(task, dict) or str(task.get("id")) in known_ids:
                continue
            status = task.get("status")
            target = "pending" if status == "pending" else "running" if status == "running" else "completed"
            data[target].append(task)
            known_ids.add(str(task.get("id")))
        data.pop("tasks", None)
        data.pop("running_task_ids", None)
    return data


def _write(data: dict[str, Any]) -> None:
    path = _queue_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def _with_state_lock(fn: Callable[[dict[str, Any]], Any]) -> Any:
    with _STATE_LOCK:
        data = _read()
        result = fn(data)
        _write(data)
        return result


def enqueue(agent_id: str, agent_name: str, prompt: str, template: str = "") -> dict[str, Any]:
    def _mutate(data: dict[str, Any]) -> dict[str, Any]:
        task = {
            "id": f"smith_{int(time.time() * 1000)}",
            "agent_id": agent_id,
            "agent_name": agent_name,
            "prompt": prompt,
            "template": template,
            "status": "pending",
            "created_at": time.time(),
            "started_at": None,
            "attempts": 0,
            "worker": None,
            "result": None,
        }
        data["pending"].append(task)
        return task

    task = _with_state_lock(_mutate)
    logger.info("Smith: enqueued task %s for agent %s", task["id"], agent_id)
    return task


def attach_kanban_task(task_id: str, kanban_task_id: str | None) -> None:
    """Store the Kanban card id created for a Smith task."""

    def _mutate(data: dict[str, Any]) -> None:
        for bucket in ("pending", "running", "completed"):
            for task in data[bucket]:
                if task.get("id") == task_id:
                    task["kanban_task_id"] = kanban_task_id
                    return

    _with_state_lock(_mutate)


def dequeue() -> Optional[dict[str, Any]]:
    def _mutate(data: dict[str, Any]) -> Optional[dict[str, Any]]:
        if not data["pending"]:
            return None
        task = data["pending"].pop(0)
        task["status"] = "running"
        task["started_at"] = time.time()
        task["attempts"] = int(task.get("attempts") or 0) + 1
        task["worker"] = _WORKER_TOKEN
        data["running"].append(task)
        return task

    return _with_state_lock(_mutate)


def complete(task_id: str, result: str, success: bool = True) -> None:
    def _mutate(data: dict[str, Any]) -> None:
        for task in list(data["running"]):
            if task.get("id") == task_id:
                data["running"].remove(task)
                task["status"] = "done" if success else "failed"
                task["result"] = result
                task["worker"] = None
                task["completed_at"] = time.time()
                data["completed"].append(task)
                data["completed"] = data["completed"][-100:]
                break

    _with_state_lock(_mutate)


def _sync_kanban_completion(task: dict[str, Any], result: str, success: bool) -> None:
    """Reflect a successful Smith result in its linked Kanban card."""
    card_id = task.get("kanban_task_id")
    if not success or not card_id:
        return
    try:
        from hermes_cli import kanban_db
        conn = kanban_db.connect(board="smith")
        try:
            kanban_db.complete_task(conn, str(card_id), result=result)
        finally:
            conn.close()
    except Exception:
        logger.exception("Smith: could not complete linked Kanban task %s", card_id)


def requeue_stale_running(max_age_seconds: int = 300) -> int:
    """Move abandoned running tasks back to pending.

    Smith tasks were previously moved to ``running`` without any live worker to
    finish them. On startup, or after a backend crash, this repair pass returns
    stale entries to the front of the queue so they can execute normally.
    """
    now = time.time()

    def _mutate(data: dict[str, Any]) -> int:
        stale: list[dict[str, Any]] = []

        for task in list(data["running"]):
            started = float(task.get("started_at") or task.get("created_at") or 0)
            if now - started < max_age_seconds:
                continue
            data["running"].remove(task)
            task["status"] = "pending"
            task["worker"] = None
            task["started_at"] = None
            stale.append(task)

        if stale:
            data["pending"] = stale + data["pending"]

        return len(stale)

    repaired = _with_state_lock(_mutate)
    if repaired:
        logger.warning("Smith: requeued %d stale running task(s)", repaired)
    return repaired


def acquire_worker_lock(stale_after_seconds: int = 180) -> bool:
    """Best-effort single-worker lock across dashboard processes."""
    path = _worker_lock_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    now = time.time()

    try:
        existing = path.read_text(encoding="utf-8").strip()
        age = now - path.stat().st_mtime
        if existing == _WORKER_TOKEN:
            path.touch()
            return True
        if age < stale_after_seconds:
            return False
        path.unlink(missing_ok=True)
    except OSError:
        pass

    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        return False

    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(_WORKER_TOKEN)
    return True


def release_worker_lock() -> None:
    path = _worker_lock_file()
    try:
        if path.read_text(encoding="utf-8").strip() == _WORKER_TOKEN:
            path.unlink(missing_ok=True)
    except OSError:
        return


def run_task(task: dict[str, Any]) -> tuple[bool, str]:
    """Execute one Smith task through a focused agent run."""
    from run_agent import AIAgent
    from hermes_cli.runtime_provider import resolve_runtime_provider

    runtime = {}
    try:
        runtime = resolve_runtime_provider(
            requested="deepseek",
            target_model="deepseek-v4-flash",
        )
    except Exception:
        runtime = {}

    agent = AIAgent(
        api_key=(runtime.get("api_key") or None),
        api_mode=(runtime.get("api_mode") or None),
        base_url=(runtime.get("base_url") or None),
        model=(runtime.get("model") or "deepseek-v4-flash"),
        provider=(runtime.get("provider") or "deepseek"),
        quiet_mode=True,
        save_trajectories=False,
        platform="smith",
        session_id=f"smith-{task.get('id', 'task')}",
        skip_context_files=True,
        skip_memory=True,
    )
    result = agent.chat(str(task.get("prompt") or "").strip())
    text = (result or "").strip()
    return True, text or "Empty response"


def process_next_task(task_runner: Optional[Callable[[dict[str, Any]], tuple[bool, str]]] = None) -> bool:
    """Claim and execute a single pending Smith task."""
    task = dequeue()
    if not task:
        return False

    runner = task_runner or run_task
    try:
        success, result = runner(task)
    except Exception as exc:  # noqa: BLE001
        logger.exception("Smith: task %s crashed", task.get("id"))
        success = False
        result = f"{type(exc).__name__}: {exc}"

    complete(str(task.get("id") or ""), result, success=success)
    _sync_kanban_completion(task, result, success)
    return True


def get_stats() -> dict[str, Any]:
    data = _read()
    now = time.time()
    recent = sorted(
        data["pending"] + data["running"] + data["completed"],
        key=lambda task: float(task.get("completed_at") or task.get("started_at") or task.get("created_at") or 0),
        reverse=True,
    )[:6]
    return {
        "pending": len(data["pending"]),
        "running": len(data["running"]),
        "completed_today": sum(
            1
            for task in data["completed"]
            if now - float(task.get("completed_at") or 0) < 86400
        ),
        "recent_tasks": [
            {
                "id": task.get("id", ""),
                "agent_name": task.get("agent_name", ""),
                "template": task.get("template", ""),
                "status": task.get("status", ""),
                "result": (task.get("result") or "")[:600] if task.get("result") else None,
            }
            for task in recent
        ],
    }
