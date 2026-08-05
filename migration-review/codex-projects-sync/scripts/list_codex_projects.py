#!/usr/bin/env python3
"""List local Codex desktop/CLI threads for Hermes handoff workflows."""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any


try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


@dataclass
class ThreadInfo:
    id: str
    title: str
    updated_at: str
    cwd: str = ""
    model: str = ""
    reasoning_effort: str = ""
    git_branch: str = ""
    git_origin_url: str = ""
    archived: bool = False
    source: str = ""


def codex_home_from_env(value: str | None = None) -> Path:
    raw = value or os.environ.get("CODEX_HOME") or str(Path.home() / ".codex")
    return Path(raw).expanduser()


def clean_path(value: Any) -> str:
    text = str(value or "")
    if text.startswith("\\\\?\\"):
        return text[4:]
    return text


def parse_timestamp(value: Any) -> str:
    if value in (None, ""):
        return ""
    try:
        number = float(value)
        if number > 10_000_000_000:
            number = number / 1000
        return datetime.fromtimestamp(number).strftime("%Y-%m-%d %H:%M")
    except Exception:
        text = str(value)
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        try:
            return datetime.fromisoformat(text).astimezone().strftime("%Y-%m-%d %H:%M")
        except Exception:
            return str(value)


def load_from_sqlite(codex_home: Path) -> list[ThreadInfo]:
    db_path = codex_home / "state_5.sqlite"
    if not db_path.exists():
        return []
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        rows = con.execute(
            """
            select id, title, first_user_message, preview, updated_at_ms, updated_at,
                   cwd, model, reasoning_effort, git_branch, git_origin_url,
                   archived, source
            from threads
            order by coalesce(updated_at_ms, updated_at * 1000) desc
            """
        ).fetchall()
    finally:
        con.close()

    out: list[ThreadInfo] = []
    for row in rows:
        title = (row["title"] or row["preview"] or row["first_user_message"] or "").strip()
        out.append(
            ThreadInfo(
                id=str(row["id"]),
                title=title,
                updated_at=parse_timestamp(row["updated_at_ms"] or row["updated_at"]),
                cwd=clean_path(row["cwd"]),
                model=str(row["model"] or ""),
                reasoning_effort=str(row["reasoning_effort"] or ""),
                git_branch=str(row["git_branch"] or ""),
                git_origin_url=str(row["git_origin_url"] or ""),
                archived=bool(row["archived"]),
                source=str(row["source"] or ""),
            )
        )
    return out


def load_from_jsonl(codex_home: Path) -> list[ThreadInfo]:
    index_path = codex_home / "session_index.jsonl"
    if not index_path.exists():
        return []
    by_id: dict[str, ThreadInfo] = {}
    for line in index_path.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        sid = str(item.get("id") or "")
        if not sid:
            continue
        by_id[sid] = ThreadInfo(
            id=sid,
            title=str(item.get("thread_name") or "").strip(),
            updated_at=parse_timestamp(item.get("updated_at")),
        )
    return list(by_id.values())


def truncate(value: str, width: int) -> str:
    value = value.replace("\n", " ").strip()
    if len(value) <= width:
        return value
    return value[: max(0, width - 1)] + "…"


def filter_rows(rows: list[ThreadInfo], query: str, include_archived: bool) -> list[ThreadInfo]:
    query_l = query.strip().lower()
    out: list[ThreadInfo] = []
    for row in rows:
        if row.archived and not include_archived:
            continue
        haystack = " ".join([row.id, row.title, row.cwd, row.model, row.git_branch]).lower()
        if query_l and query_l not in haystack:
            continue
        out.append(row)
    return out


def print_markdown(rows: list[ThreadInfo], codex_home: Path) -> None:
    print(f"Codex home: `{codex_home}`")
    print()
    if not rows:
        print("No Codex sessions found.")
        return
    print("| # | Updated | Title | ID | CWD | Model | Branch |")
    print("|---:|---|---|---|---|---|---|")
    for idx, row in enumerate(rows, 1):
        print(
            "| {idx} | {updated} | {title} | `{id}` | {cwd} | {model} | {branch} |".format(
                idx=idx,
                updated=row.updated_at,
                title=truncate(row.title, 64).replace("|", "\\|"),
                id=row.id,
                cwd=f"`{truncate(row.cwd, 54)}`" if row.cwd else "",
                model=truncate(row.model, 18),
                branch=truncate(row.git_branch, 24),
            )
        )
    print()
    print("Continue in Codex CLI:")
    print()
    print("```powershell")
    print("codex resume <session_id>")
    print("codex fork <session_id>")
    print("```")


def main() -> int:
    parser = argparse.ArgumentParser(description="List local Codex projects/sessions.")
    parser.add_argument("--codex-home", help="Override CODEX_HOME.")
    parser.add_argument("--limit", type=int, default=30, help="Maximum rows to print.")
    parser.add_argument("--query", default="", help="Filter by title, id, cwd, model, or branch.")
    parser.add_argument("--all", action="store_true", help="Include archived sessions.")
    parser.add_argument("--json", action="store_true", help="Print JSON instead of Markdown.")
    args = parser.parse_args()

    codex_home = codex_home_from_env(args.codex_home)
    rows = load_from_sqlite(codex_home) or load_from_jsonl(codex_home)
    rows = filter_rows(rows, args.query, args.all)
    if args.limit and args.limit > 0:
        rows = rows[: args.limit]

    if args.json:
        print(json.dumps([asdict(row) for row in rows], ensure_ascii=False, indent=2))
    else:
        print_markdown(rows, codex_home)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
