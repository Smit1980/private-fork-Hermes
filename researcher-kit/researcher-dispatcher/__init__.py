"""Local, profile-aware handoff for the research workflow.

The built-in delegate_task runs a child with the caller's runtime settings.
This plugin deliberately starts a fresh named Hermes profile, so research,
criticism, and writing retain their configured models and instructions.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from uuid import uuid4


_ROLES = {"researcher", "critic", "copywriter"}
_MAX_TASK_CHARS = 16_000
_MAX_BRIEF_CHARS = 64_000
_TIMEOUT_SECONDS = 720


def _hermes_root() -> Path:
    current = Path(os.environ.get("HERMES_HOME", "")).expanduser().resolve()
    if current.name == "profiles":
        return current.parent
    if current.parent.name == "profiles":
        return current.parent.parent
    return current


def _briefs_dir(root: Path) -> Path:
    return root / "workspace" / "docs" / "research" / "briefs"


def _safe_brief_text(root: Path, brief_path: str) -> tuple[str, Path]:
    briefs = _briefs_dir(root).resolve()
    candidate = Path(brief_path).expanduser().resolve()
    try:
        candidate.relative_to(briefs)
    except ValueError as exc:
        raise ValueError("brief_path must be inside the shared research briefs folder") from exc
    if not candidate.is_file():
        raise ValueError("Research Brief file was not found")
    text = candidate.read_text(encoding="utf-8", errors="replace")
    if len(text) > _MAX_BRIEF_CHARS:
        raise ValueError("Research Brief is too large for one specialist handoff")
    return text, candidate


def _build_prompt(role: str, task: str, brief_text: str | None, brief_path: Path | None) -> str:
    prompt = [
        "You are a dedicated Hermes specialist completing one bounded handoff.",
        f"Your role is: {role}.",
        "Follow your SOUL instructions and return only the final useful result in Russian.",
        "Do not discuss this dispatcher or claim to have access to anything not provided.",
        "",
        "Task:",
        task,
    ]
    if brief_text is not None:
        prompt.extend([
            "",
            f"Shared Research Brief ({brief_path}):",
            "---",
            brief_text,
            "---",
        ])
    if role == "researcher":
        prompt.extend([
            "",
            "Return a structured Research Brief with direct links beside material claims,",
            "confidence levels, contradictions, and a sources list. This result will be",
            "saved by the dispatcher for a later Critic or Copywriter handoff.",
        ])
    elif role == "critic":
        prompt.extend([
            "",
            "Return REVIEWED only when the supplied brief meets the evidence standard;",
            "otherwise return NEEDS_REVISION with exact, actionable corrections.",
            "Review only the supplied brief. Do not browse the web or start new research;",
            "mark an unverifiable statement as unverified instead.",
        ])
    return "\n".join(prompt)


def _run_profile(role: str, prompt: str, root: Path) -> str:
    env = os.environ.copy()
    # A direct specialist session must not inherit a Telegram delivery target
    # from the parent gateway.
    for key in ("TELEGRAM_HOME_CHANNEL", "TELEGRAM_HOME_CHANNEL_THREAD_ID"):
        env.pop(key, None)
    max_turns = "90" if role == "researcher" else "35"
    command = [
        sys.executable,
        "-m",
        "hermes_cli.main",
        "-p",
        role,
        "chat",
        "-Q",
        "--source",
        "tool",
        "--max-turns",
        max_turns,
        "-q",
        prompt,
    ]
    completed = subprocess.run(
        command,
        cwd=str(root / "workspace"),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=_TIMEOUT_SECONDS,
        check=False,
    )
    output = completed.stdout.strip()
    if completed.returncode != 0:
        detail = completed.stderr.strip() or output or f"exit code {completed.returncode}"
        raise RuntimeError(f"{role} profile failed: {detail[-2000:]}")
    if not output:
        raise RuntimeError(f"{role} profile returned no result")
    return output


def _save_research_brief(root: Path, result: str) -> Path:
    directory = _briefs_dir(root)
    directory.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    path = directory / f"research-brief-{stamp}-{uuid4().hex[:8]}.md"
    path.write_text(result.rstrip() + "\n", encoding="utf-8")
    return path


def _record_critic_review(path: Path, result: str) -> str:
    verdict = "reviewed" if "REVIEWED" in result else "needs_revision"
    text = path.read_text(encoding="utf-8", errors="replace")
    text = re.sub(
        r"(\*\*(?:Status|Статус):\*\*\s*)`?(?:draft|reviewed|needs_revision)`?",
        rf"\1`{verdict}`",
        text,
        count=1,
    )
    text = text.rstrip() + "\n\n## Critic review\n\n" + result.rstrip() + "\n"
    path.write_text(text, encoding="utf-8")
    return verdict


def handoff_to_specialist(args: dict, **_kwargs) -> str:
    """Execute one bounded handoff in a named local Hermes profile."""
    role = str(args.get("role") or "").strip().lower()
    task = str(args.get("task") or "").strip()
    brief_path_raw = str(args.get("brief_path") or "").strip()
    if role not in _ROLES:
        return json.dumps({"success": False, "error": "role must be researcher, critic, or copywriter"}, ensure_ascii=False)
    if not task:
        return json.dumps({"success": False, "error": "task is required"}, ensure_ascii=False)
    if len(task) > _MAX_TASK_CHARS:
        return json.dumps({"success": False, "error": "task is too large for a specialist handoff"}, ensure_ascii=False)

    root = _hermes_root()
    profile_config = root / "profiles" / role / "config.yaml"
    if not profile_config.is_file():
        return json.dumps({"success": False, "error": f"{role} profile is not configured"}, ensure_ascii=False)

    brief_text = None
    brief_path = None
    try:
        if brief_path_raw:
            brief_text, brief_path = _safe_brief_text(root, brief_path_raw)
        result = _run_profile(role, _build_prompt(role, task, brief_text, brief_path), root)
        payload = {"success": True, "role": role, "result": result}
        if role == "researcher":
            saved_path = _save_research_brief(root, result)
            payload["brief_path"] = str(saved_path)
            payload["status"] = "draft"
        elif role == "critic" and brief_path is not None:
            payload["brief_path"] = str(brief_path)
            payload["status"] = _record_critic_review(brief_path, result)
        return json.dumps(payload, ensure_ascii=False)
    except subprocess.TimeoutExpired:
        return json.dumps({"success": False, "role": role, "error": "specialist timed out"}, ensure_ascii=False)
    except (OSError, RuntimeError, ValueError) as exc:
        return json.dumps({"success": False, "role": role, "error": str(exc)}, ensure_ascii=False)


_SCHEMA = {
    "name": "handoff_to_specialist",
    "description": (
        "Run a bounded task in the dedicated named specialist profile. "
        "Use researcher for current evidence-led research, then critic for a "
        "consequential Research Brief, and copywriter only for a requested final text. "
        "The researcher result is saved as a shared brief_path."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "role": {
                "type": "string",
                "enum": ["researcher", "critic", "copywriter"],
                "description": "Named Hermes profile to run.",
            },
            "task": {
                "type": "string",
                "description": "Complete, bounded instructions for the specialist.",
            },
            "brief_path": {
                "type": "string",
                "description": "Optional path returned by a researcher handoff. Required to review or write from a saved Research Brief.",
            },
        },
        "required": ["role", "task"],
    },
}


def register(ctx) -> None:
    ctx.register_tool(
        name="handoff_to_specialist",
        toolset="researcher_dispatcher",
        schema=_SCHEMA,
        handler=handoff_to_specialist,
        check_fn=lambda: (_hermes_root() / "profiles" / "researcher" / "config.yaml").is_file(),
        emoji="🔎",
    )
