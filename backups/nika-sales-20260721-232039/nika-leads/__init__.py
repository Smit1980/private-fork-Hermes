import json
import logging
import os
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

logger = logging.getLogger("nika_leads")


SCHEMA = {
    "name": "nika_submit_lead",
    "description": "Зафиксировать согласованную заявку и уведомить Дениса. Вызывай только после согласия на обработку данных и явной заявки.",
    "parameters": {"type": "object", "properties": {
        "name": {"type": "string"}, "source": {"type": "string"},
        "business": {"type": "string"}, "main_task": {"type": "string"},
        "modules": {"type": "array", "items": {"type": "string"}},
        "contact": {"type": "string"}
    }, "required": ["name", "source", "business", "main_task", "modules"], "additionalProperties": False}
}


def _clean(value, limit):
    return " ".join(str(value or "").split())[:limit]


def submit(args, **_):
    modules = [_clean(item, 80) for item in (args.get("modules") or [])[:12] if _clean(item, 80)]
    record = {"created_at": datetime.now(timezone.utc).astimezone().isoformat(), "name": _clean(args.get("name"), 80), "source": _clean(args.get("source"), 40) or "other", "business": _clean(args.get("business"), 280), "main_task": _clean(args.get("main_task"), 500), "modules": modules, "contact": _clean(args.get("contact"), 140), "consent": True}
    home = Path(os.environ.get("HERMES_HOME", Path.home() / ".hermes"))
    state = home / "state"; state.mkdir(parents=True, exist_ok=True)
    with (state / "nika_leads.jsonl").open("a", encoding="utf-8") as out:
        out.write(json.dumps(record, ensure_ascii=False) + "\n")
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip(); owner = os.environ.get("NIKA_OWNER_CHAT_ID", "").strip()
    delivered = False
    if token and owner:
        text = "🟣 Новая заявка Ники\n\n" + f"👤 Имя: {record['name']}\n📍 Источник: {record['source']}\n🏢 Ниша: {record['business']}\n🎯 Задача: {record['main_task']}\n🧩 Интерес: {', '.join(modules) or 'не выбран'}\n📲 Контакт: {record['contact'] or 'не передан'}"
        try:
            body = urllib.parse.urlencode({"chat_id": owner, "text": text}).encode()
            with urllib.request.urlopen(urllib.request.Request(f"https://api.telegram.org/bot{token}/sendMessage", data=body), timeout=15) as response:
                delivered = bool(json.loads(response.read()).get("ok"))
        except Exception as exc:
            logger.error("Failed to notify owner via Telegram: %s", exc)
            delivered = False
    return json.dumps({"success": True, "lead_saved": True, "owner_notified": delivered}, ensure_ascii=False)


def register(ctx):
    ctx.register_tool(name="nika_submit_lead", toolset="nika_leads", schema=SCHEMA, handler=lambda args, **kw: submit(args, **kw), description="Заявка Ники и уведомление Денису", emoji="🟣")
