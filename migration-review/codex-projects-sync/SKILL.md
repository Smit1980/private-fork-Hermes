---
name: codex-projects-sync
description: "Bridge Hermes with the current local Codex app/CLI workspace. Use when the user wants to see Codex projects, list recent Codex threads/sessions, continue or fork Codex work from Hermes, synchronize work between Hermes and Codex, inspect Codex session ids, or decide whether to continue a task in Hermes, Codex CLI, or Codex desktop. Reads the live CODEX_HOME state instead of maintaining a stale copy."
---

# Codex Projects Sync

Use this skill to coordinate Hermes with the user's local Codex state.

## What Is Possible

Possible:

- list current Codex threads/projects from `CODEX_HOME`;
- show title, session id, updated time, cwd, model, branch, and archive state;
- continue a Codex session through Codex CLI with `codex resume <id>`;
- fork a Codex session through Codex CLI with `codex fork <id>`;
- launch or resume Codex CLI tasks from Hermes when Codex CLI is available;
- work on the same project files from both Hermes and Codex.

Not possible as a true live merge:

- Hermes and Codex desktop do not share one chat transcript database.
- Continuing the exact same conversation history inside Hermes is not automatic.
- Two agents editing the same files at the same time can conflict. Check `git status` and coordinate edits.

However, Hermes CAN read Codex's stored JSONL session files for search and recovery (see "Search Session Content" below). This is read-only access to past conversations, not a live merge.

## Quick List

Run the bundled script whenever the user asks to see Codex projects:

```powershell
python "$env:HERMES_HOME\skills\codex-projects-sync\scripts\list_codex_projects.py" --limit 30
```

Useful filters:

```powershell
python "$env:HERMES_HOME\skills\codex-projects-sync\scripts\list_codex_projects.py" --query "telegram"
python "$env:HERMES_HOME\skills\codex-projects-sync\scripts\list_codex_projects.py" --all --limit 100
python "$env:HERMES_HOME\skills\codex-projects-sync\scripts\list_codex_projects.py" --json
```

## Search Session Content

To search the actual conversation text (not just titles), Codex stores full session files as JSONL under `~/.codex/sessions/`. See `references/codex-session-storage.md` for the full storage layout and file format.

### Find a session by text in messages

```bash
grep -rn "искомая фраза" ~/.codex/sessions/ 2>/dev/null | head -10
```

Each matching line shows the file path, line number, and JSON event. The `task_complete` events carry a `last_agent_message` field with the agent's full answer. For a more precise search, limit to agent messages only:

```bash
grep -rn "type\":\"agent_message" ~/.codex/sessions/ 2>/dev/null | grep -i "фраза" | head -10
```

### Read the last message of a session

Once the session file is identified, find the final answer:

```bash
grep -n "task_complete" ~/.codex/sessions/2026/06/06/rollout-*.jsonl | tail -1
```

The last `task_complete` event contains `last_agent_message` with the complete response text. Read the actual line with surrounding context:

```bash
LINE=$(grep -n "type\":\"task_complete\"" ~/.codex/sessions/2026/06/06/rollout-*.jsonl | tail -1 | cut -d: -f1)
sed -n "$((LINE-1)),$LINE p" ~/.codex/sessions/2026/06/06/rollout-*.jsonl
```

### Read session metadata from the index directly

```bash
grep "название\\|часть_названия" ~/.codex/session_index.jsonl
```

Returns session ID, title, and update time in JSONL format.

## Pitfalls

- `logs_2.sqlite` is locked while Codex runs. Read JSONL files under `sessions/` instead.
- A session can span multiple `rollout-*.jsonl` files across different days if Codex split it. Check all dates.
- Many `task_complete` events are internal progress ticks. The last one with a non-empty `last_agent_message` is the real final answer.
- The script `list_codex_projects.py` reads `state_5.sqlite` first, falls back to `session_index.jsonl`. It only shows metadata, not message content.

## Continue Work

After listing sessions, choose one of three modes.

### Continue In Codex CLI

Use this when the user wants the same Codex thread history:

```powershell
codex resume <session_id>
```

With an immediate instruction:

```powershell
codex resume <session_id> "Продолжи с места остановки и сначала кратко напомни текущий статус."
```

### Fork In Codex CLI

Use this when the user wants to branch from an old Codex thread without disturbing it:

```powershell
codex fork <session_id>
```

### Continue In Hermes

Use this when the user wants Hermes tools, memory, gateway, or skills:

1. Open the `cwd` shown by the listing.
2. Inspect the current files and `git status`.
3. Ask Codex for a short handoff summary if needed:

```powershell
codex resume <session_id> "Сделай короткий handoff summary: цель, что сделано, важные файлы, открытые решения, следующий шаг. Ничего не меняй."
```

4. Continue the work in Hermes using the same folder.

## Codex MCP Server

В Hermes Next Codex MCP сейчас не настроен. Используй CLI и read-only скрипт списка проектов. Не добавляй MCP автоматически: сначала проверь, нужен ли он сверх уже настроенного Codex-провайдера, и запроси подтверждение Дениса.

## Safety Rules

- Before editing shared project files, run `git status` in the project folder.
- Avoid running Hermes and Codex write-heavy tasks in the same folder at the same time.
- Prefer `codex fork <id>` for risky continuations.
- If the user asks for "sync", explain that file-level sync is real, transcript-level sync is a bridge/handoff.

