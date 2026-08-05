# Grant Monitor: operating handover to HermesNext

Date: 2026-08-02

Grant Monitor is already an active independent product:

- Telegram bot: `@Grant_OK_bot`;
- project: `C:\Users\user\Documents\GitHub\Grant2026`;
- local web panel: `http://127.0.0.1:8081`;
- local panel health check returned HTTP 200 on handover.

It must remain separate from HermesNext. Vasilisa receives operational supervision through the `grant-monitor-control` skill: health checks, safe diagnostics, and an explicit-command restart. Vasilisa must never run a second polling copy or move Grant Monitor credentials, SQLite data, client records, or prompts into Hermes memory.

The separate product needs a subsequent audit of its Windows autostart: no dedicated `Grant Monitor` scheduled task was found during the handover check.
