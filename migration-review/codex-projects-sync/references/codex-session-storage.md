# Codex Session Storage Layout

Where Codex CLI stores chat history and how to access it.

## Location

Base path: `~/.codex/` (or `$CODEX_HOME` if set)

## Key Files

| File | Size | Content |
|------|------|---------|
| `session_index.jsonl` | ~30 KB | All sessions: id, thread_name, updated_at |
| `state_5.sqlite` | ~13 MB | Sessions metadata: id, title, cwd, model, branch, archived |
| `logs_2.sqlite` | ~377 MB | Full event log (all messages) — may be locked while Codex is running |
| `sessions/YYYY/MM/DD/rollout-<session-id>.jsonl` | varies | Per-session conversation JSONL (actual messages) |

## Session File Format

Each `rollout-*.jsonl` file contains one JSON object per line:

```json
{"timestamp":"2026-07-16T14:30:47.663Z","type":"event_msg","payload":{"type":"agent_message","message":"...text..."}}
{"timestamp":"2026-07-16T14:30:47.919Z","type":"event_msg","payload":{"type":"task_complete","turn_id":"...","last_agent_message":"...full text..."}}
```

Line types to search for:
- `"type":"agent_message"` — agent's response
- `"type":"user_message"` — user's message
- `"type":"task_complete"` — final answer with `last_agent_message` field containing the complete text

## Finding a Session

### By text content

Search JSONL files across all sessions:

```bash
grep -rn "искомая фраза" ~/.codex/sessions/ 2>/dev/null
```

Returns the exact file path and line number. For Windows paths in git-bash:

```bash
grep -rn "фраза" /c/Users/user/.codex/sessions/ 2>/dev/null | head -10
```

### By session name

Use the existing script or read the index:

```bash
grep "Название сессии" ~/.codex/session_index.jsonl
```

### By session ID

Find the matching file:

```bash
find ~/.codex/sessions/ -name "rollout-*<session-id>.jsonl"
```

## Reading Last Message

Once you have the session file path, the last agent message is typically in the last `task_complete` line:

```bash
grep -n "task_complete" <path>/rollout-*.jsonl | tail -1
```

Or directly from the file — the `last_agent_message` field of the final `task_complete` event.

## Limitations

- `logs_2.sqlite` is locked while Codex is running (WAL mode)
- `session_index.jsonl` may not list recently archived sessions
- File paths use `rollout-` prefix even for interactive sessions
- Session metadata (cwd, model, branch) is only in `state_5.sqlite`, not in JSONL files
- Many `task_complete` events in the JSONL are Codex's internal progress-tracking, not the final answer — look for the LAST `task_complete` with a non-empty `last_agent_message`
