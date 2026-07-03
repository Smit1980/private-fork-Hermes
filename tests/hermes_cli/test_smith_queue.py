import json
import time

from hermes_cli import smith_queue


def test_requeue_stale_running_moves_old_tasks_back_to_pending(monkeypatch, tmp_path):
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    queue_path = tmp_path / "smith_queue.json"
    now = time.time()
    queue_path.write_text(
        json.dumps(
            {
                "pending": [{"id": "fresh", "status": "pending", "created_at": now}],
                "running": [
                    {
                        "id": "stale-1",
                        "status": "running",
                        "created_at": now - 600,
                        "started_at": now - 600,
                        "worker": "dead-worker",
                    },
                    {
                        "id": "stale-2",
                        "status": "running",
                        "created_at": now - 601,
                        "started_at": None,
                        "worker": "dead-worker",
                    },
                ],
                "completed": [],
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    repaired = smith_queue.requeue_stale_running(max_age_seconds=300)
    state = json.loads(queue_path.read_text(encoding="utf-8"))

    assert repaired == 2
    assert state["running"] == []
    assert [task["id"] for task in state["pending"]] == ["stale-1", "stale-2", "fresh"]
    assert all(task["status"] == "pending" for task in state["pending"][:2])
    assert all(task["worker"] is None for task in state["pending"][:2])
    assert all(task["started_at"] is None for task in state["pending"][:2])
