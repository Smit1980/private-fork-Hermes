# Expert Lead Lookup — Real Session Examples

## Source of truth

When the expert asks "найди данные по заявке: Имя", **session_search almost never finds it** — the lead conversation happened inside the gateway (Telegram bot DM), not in the expert's chat session.

**Reliable sources, in order:**
1. `gateway.log` — every inbound message is logged with chat_id + display name + raw text
2. `agent.log` — agent's turn_context logs show what was processed
3. `.lead_monitor_state.json` — tracks which chat_id-message_id pairs were notified
4. Session DB — only catches conversations the expert participated in directly

---

## Commands reference

### 1. Search gateway.log by name (case-insensitive)

```bash
grep -i "алексей" ~/AppData/Local/hermes/profiles/nika-sales/logs/gateway.log | tail -40
```

### 2. Search agent.log by name (broader context — shows agent turn_context entries)

```bash
grep -i "алексей" ~/AppData/Local/hermes/profiles/nika-sales/logs/agent.log | tail -40
```

### 3. Search by partial name (e.g. "Алексей ВО спб" — grep just "алекс")

```bash
grep -i "алекс" ~/AppData/Local/hermes/profiles/nika-sales/logs/gateway.log | tail -40
```

### 4. Search by chat_id (if known from .lead_monitor_state.json)

```bash
grep "379526657" ~/AppData/Local/hermes/profiles/nika-sales/logs/gateway.log
grep "7585816203" ~/AppData/Local/hermes/profiles/nika-sales/logs/agent.log
```

### 5. Check lead monitor state

```
read_file("~/AppData/Local/hermes/profiles/nika-sales/.lead_monitor_state.json")
```

Returns a `notified` array of `{chat_id}-{message_id}` strings and `last_pos`.

### 6. List all leads (grep all gateway log for user=)

```bash
grep "inbound message: platform=telegram user=" ~/AppData/Local/hermes/profiles/nika-sales/logs/gateway.log | grep -oP "user=\K[^ ]+" | sort -u
```

### 7. Get full timeline for a specific chat_id

```bash
grep "chat=379526657" ~/AppData/Local/hermes/profiles/nika-sales/logs/gateway.log
```

---

## Real session: Two users named "Алексей" (21 July 2026)

This session demonstrated a **name collision** — two completely different Telegram accounts, both showing as "Алексей".

### Алексей №1 — "Алексей ВО спб" (chat_id: 7585816203)

Full timeline from logs:

```
20.07 11:09 — /start → Согласен → назвался "АНТОН"
20.07 11:10 — Ниша: WB/Ozon, продажа чемоданов
20.07 11:10 — Задача: Заполнение карточек + Аналитика продаж
20.07 11:12 — "ок, давай пусть посчитает эксперт" ✅ Handoff
21.07 00:08-09:40 — 5+ restarts via /start
                — Names used: Аркадий, Олег 21, Олег 22, Дима К
21.07 09:40 — "Напомни о мне эксперту"
```

**Parsing notes:**
- First `/start` was 20.07 00:30 (missed in snippet), then full funnel 20.07 11:09-11:12
- This user kept restarting the funnel with different names each time
- The "handoff" message ("пусть посчитает эксперт") was at 20.07 11:12 — potential unanswered lead
- The "напомни" message at 09:40 suggests they want attention

### Алексей №2 — "Алексей" (chat_id: 379526657)

Full timeline:

```
21.07 15:20 — /start
21.07 15:21 — Согласен
21.07 15:22 — "Алексей Поиск клиентов" (имя + задача компактно)
21.07 15:22 — "Тг" (источник)
21.07 16:02 — Notification sent to expert 📩
```

**Parsing notes:**
- The qualification answer "Алексей Поиск клиентов" is compact but parsable: name = Алексей, task = поиск клиентов
- Source "Тг" = Telegram
- This is a clean lead with all 3 qualification fields filled

### How to distinguish when both show as "Алексей"

| Signal | Алексей №1 (7585816203) | Алексей №2 (379526657) |
|---|---|---|
| Display name in logs | "Алексей ВО спб" | "Алексей" |
| Chat ID | 7585816203 | 379526657 |
| First contact | 20 July | 21 July 15:20 |
| Niche | WB/Ozon, чемоданы | Поиск клиентов (не указана сфера) |
| Handoff status | Said "пусть эксперт посчитает" (20.07) | Data collected, notified (21.07 16:02) |
| Spoke to expert directly? | No | No (only lead notification) |

---

## Template for presenting findings to expert

Use this structure:

```
## 📌 {Name} №{N} — «{display_name}» (чат_id: {chat_id})

**История взаимодействий:**

| Время | Событие |
|:---|---:|
| {datetime} | {event} |

➡️ **Статус:** {оценка: свежая/требует внимания/повторная}

---

## 📌 {Name} №{N} — «{display_name2}» (чат_id: {chat_id2})

...
```

Then offer actions:
```
Хочешь, чтобы я:
1. Отправил напоминание по {лиду №1}?
2. Сформировал заявку для {лида №2}?
3. Или что-то ещё?
```

---

## Known quirks

1. **Log rotation / file size** — gateway.log and agent.log can be 200K-800K+. Use `tail -40` or grep with `-n` for line numbers, then read_file with offset/limit for specific regions.

2. **Name truncation** — Telegram display names over ~20 chars may be truncated in gateway logs. Search by partial match.

3. **No user_id in log** — Only chat_id is logged, not Telegram user_id. Two accounts with same name but different chat_id = definitely different people.

4. **.lead_monitor_state.json persistence** — This file persists between sessions. `last_pos` tracks the last processed position in the log. A `notified` entry of `"379526657-3"` means "chat 379526657, message_id 3 was notified."
