---
name: grant-monitor-control
description: Safe operational control for Denis's working Grant Monitor Telegram product.
---

# Grant Monitor Control

Grant Monitor is an active separate product, not a Hermes cron job or a planned role.

## Service identity

- Telegram bot: `@Grant_OK_bot`.
- Project: `C:\Users\user\Documents\GitHub\Grant2026`.
- Local panel: `http://127.0.0.1:8081`.
- Purpose: semantic monitoring of grant sources, client workspaces, shared statuses, comments, reminders, and quality reports.

## Allowed operational actions

1. On a request to check the grant bot, verify the local panel first, then inspect only process state and the recent project log.
2. State the result in one short table: service status, monitor status, and one next action.
3. Restart the grant bot only after Denis explicitly says: `перезапусти бот грантов`.
4. Before restarting, state that only Grant Monitor will be restarted and that existing SQLite data is not changed.

## Access and data boundaries

- Do not read, display, copy, or place `.env`, Telegram tokens, API keys, client records, or the SQLite database into Hermes memory or Git.
- Do not start a second polling instance while the product is running.
- Do not modify customer workspaces, selection profiles, sources, subscription limits, invitations, grant statuses, comments, or reminders without an explicit request from the owner of that workspace.
- Do not send newsletters, change sources, or publish any content from this product without explicit approval.

## Escalation

If the local panel is unavailable, report the concise cause from the log. If the service is running but Telegram polling conflicts, do not blindly kill processes outside the Grant2026 project: identify the conflicting process first and ask Denis before stopping it.

## Response format

Use compact Telegram Rich formatting:

# Grant Monitor

| Component | Status | Next step |
| --- | --- | --- |
| Bot | ... | ... |
| Monitoring | ... | ... |
| Panel | ... | ... |
