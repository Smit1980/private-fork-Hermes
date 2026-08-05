from __future__ import annotations

import sys
from pathlib import Path


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def write(path: Path, text: str) -> None:
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(text.rstrip("\r\n") + "\n")


def replace_once(text: str, old: str, new: str, label: str) -> str:
    count = text.count(old)
    if count != 1:
        raise RuntimeError(f"{label}: expected 1 match, found {count}")
    return text.replace(old, new, 1)


root = Path(sys.argv[1]).resolve()

base_path = root / "gateway" / "platforms" / "base.py"
base = read(base_path)
base = replace_once(
    base,
    '''    if not metadata:
        return None
    if _platform_name(getattr(source, "platform", None)) == "telegram" and getattr(source, "chat_type", None) == "dm":''',
    '''    if _platform_name(getattr(source, "platform", None)) == "telegram":
        connection_id = getattr(source, "business_connection_id", None)
        if connection_id:
            metadata["telegram_business_connection_id"] = str(connection_id)
    if not metadata:
        return None
    if (
        _platform_name(getattr(source, "platform", None)) == "telegram"
        and getattr(source, "chat_type", None) == "dm"
        and thread_id is not None
    ):''',
    "base route metadata",
)
base = replace_once(
    base,
    '''                                    thread_id=getattr(event.source, "thread_id", None),
                                    content=text_content,
                                )''',
    '''                                    thread_id=getattr(event.source, "thread_id", None),
                                    content=text_content,
                                    metadata=_final_thread_metadata,
                                )''',
    "ledger producer metadata",
)
write(base_path, base)

run_path = root / "gateway" / "run.py"
run = read(run_path)
status_gate = "        ) if _progress_thread_id else None"
if run.count(status_gate) != 2:
    raise RuntimeError(f"progress/status metadata gates: expected 2, found {run.count(status_gate)}")
run = run.replace(status_gate, "        )")
run = replace_once(
    run,
    '''            metadata = (
                {"thread_id": row["thread_id"]} if row.get("thread_id") else None
            )''',
    '''            metadata = dict(row.get("metadata") or {})
            if row.get("thread_id") and "thread_id" not in metadata:
                metadata["thread_id"] = row["thread_id"]
            if not metadata:
                metadata = None''',
    "ledger redelivery metadata",
)
write(run_path, run)

ledger_path = root / "gateway" / "delivery_ledger.py"
ledger = read(ledger_path)
ledger = replace_once(
    ledger,
    "            thread_id TEXT,\n            content TEXT NOT NULL,",
    "            thread_id TEXT,\n            metadata_json TEXT,\n            content TEXT NOT NULL,",
    "ledger schema column",
)
ledger = replace_once(
    ledger,
    '''    )


@contextmanager''',
    '''    )
    columns = {
        row[1] for row in conn.execute("PRAGMA table_info(delivery_obligations)")
    }
    if "metadata_json" not in columns:
        conn.execute("ALTER TABLE delivery_obligations ADD COLUMN metadata_json TEXT")


@contextmanager''',
    "ledger schema migration",
)
ledger = replace_once(
    ledger,
    '''    thread_id: Optional[str],
    content: str,
) -> None:''',
    '''    thread_id: Optional[str],
    content: str,
    metadata: Optional[Dict[str, Any]] = None,
) -> None:''',
    "ledger signature",
)
ledger = replace_once(
    ledger,
    '''    now = time.time()
    pid, started = _owner_stamp()
    with _DB_LOCK, _transaction() as conn:''',
    '''    now = time.time()
    pid, started = _owner_stamp()
    try:
        metadata_json = json.dumps(metadata or {}, ensure_ascii=False, sort_keys=True)
    except (TypeError, ValueError):
        metadata_json = "{}"
    with _DB_LOCK, _transaction() as conn:''',
    "ledger metadata serialization",
)
ledger = replace_once(
    ledger,
    '''            """INSERT OR REPLACE INTO delivery_obligations
               (obligation_id, session_key, platform, chat_id, thread_id,
                content, state, attempts, created_at, updated_at,
                owner_pid, owner_started_at)
               VALUES (?, ?, ?, ?, ?, ?, 'pending', 0, ?, ?, ?, ?)""",
            (obligation_id, session_key, platform, str(chat_id),
             str(thread_id) if thread_id else None, content, now, now,
             pid, started),''',
    '''            """INSERT OR REPLACE INTO delivery_obligations
               (obligation_id, session_key, platform, chat_id, thread_id, metadata_json,
                content, state, attempts, created_at, updated_at,
                owner_pid, owner_started_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, 'pending', 0, ?, ?, ?, ?)""",
            (obligation_id, session_key, platform, str(chat_id),
             str(thread_id) if thread_id else None, metadata_json, content, now, now,
             pid, started),''',
    "ledger insert",
)
ledger = replace_once(
    ledger,
    '''            """SELECT obligation_id, session_key, platform, chat_id, thread_id,
                      content, state, attempts, created_at,
                      owner_pid, owner_started_at''',
    '''            """SELECT obligation_id, session_key, platform, chat_id, thread_id,
                      metadata_json, content, state, attempts, created_at,
                      owner_pid, owner_started_at''',
    "ledger sweep select",
)
ledger = replace_once(
    ledger,
    '''        for (oid, session_key, platform, chat_id, thread_id, content, state,
             attempts, created_at, owner_pid, owner_started_at) in rows:''',
    '''        for (oid, session_key, platform, chat_id, thread_id, metadata_json, content, state,
             attempts, created_at, owner_pid, owner_started_at) in rows:''',
    "ledger sweep unpack",
)
ledger = replace_once(
    ledger,
    '''            if cursor.rowcount:
                claimed.append({''',
    '''            if cursor.rowcount:
                try:
                    route_metadata = json.loads(metadata_json) if metadata_json else {}
                except (TypeError, ValueError, json.JSONDecodeError):
                    route_metadata = {}
                if not isinstance(route_metadata, dict):
                    route_metadata = {}
                claimed.append({''',
    "ledger metadata decode",
)
ledger = replace_once(
    ledger,
    '''                    "content": content,
                    # pending''',
    '''                    "content": content,
                    "metadata": route_metadata,
                    # pending''',
    "ledger claimed metadata",
)
write(ledger_path, ledger)

business_test_path = root / "tests" / "gateway" / "test_telegram_business.py"
business_test = read(business_test_path)
business_test = replace_once(
    business_test,
    "from types import SimpleNamespace\n\nfrom gateway.session import Platform, SessionSource",
    "from types import SimpleNamespace\n\nfrom gateway.platforms.base import _thread_metadata_for_source as base_thread_metadata\nfrom gateway.run import GatewayRunner\nfrom gateway.session import Platform, SessionSource",
    "business test imports",
)
business_test = replace_once(
    business_test,
    "def test_business_auto_reply_respects_enabled_and_allowlist():",
    '''def test_business_metadata_survives_unthreaded_final_delivery():
    source = SessionSource(
        platform=Platform.TELEGRAM,
        chat_id="123",
        chat_type="dm",
        business_connection_id="biz-42",
    )

    assert base_thread_metadata(source) == {
        "telegram_business_connection_id": "biz-42"
    }


def test_business_metadata_survives_unthreaded_stream_delivery():
    runner = object.__new__(GatewayRunner)
    source = SessionSource(
        platform=Platform.TELEGRAM,
        chat_id="123",
        chat_type="dm",
        business_connection_id="biz-42",
    )

    assert runner._thread_metadata_for_source(source) == {
        "telegram_business_connection_id": "biz-42"
    }


def test_business_auto_reply_respects_enabled_and_allowlist():''',
    "business route tests",
)
write(business_test_path, business_test)

ledger_test_path = root / "tests" / "gateway" / "test_delivery_ledger.py"
ledger_test = read(ledger_test_path)
ledger_test = replace_once(
    ledger_test,
    '''        content=kw.get("content", "the final answer"),
    )''',
    '''        content=kw.get("content", "the final answer"),
        metadata=kw.get("metadata"),
    )''',
    "ledger test helper",
)
ledger_test = replace_once(
    ledger_test,
    "    def test_dead_owner_attempting_needs_marker(self):",
    '''    def test_route_metadata_survives_claim(self):
        _record(
            platform="telegram",
            chat_id="123",
            thread_id=None,
            metadata={"telegram_business_connection_id": "biz-42"},
        )
        _orphan("ob-1")

        claimed = dl.sweep_recoverable(deliverable_platforms={"telegram"})

        assert claimed[0]["metadata"] == {
            "telegram_business_connection_id": "biz-42"
        }

    def test_dead_owner_attempting_needs_marker(self):''',
    "ledger metadata test",
)
write(ledger_test_path, ledger_test)
