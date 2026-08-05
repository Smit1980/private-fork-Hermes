import asyncio
import hashlib
import json
import logging
import os
import re
import sqlite3
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path

logger = logging.getLogger("nika_leads")

_CTA_QUESTION = "что показать дальше?"
_cta_questions_seen = set()

SCHEMA = {
    "name": "nika_submit_lead",
    "description": "Сохранить заявку и уведомить Дениса после одного явного согласия пользователя на передачу Telegram-профиля и описания задачи.",
    "parameters": {
        "type": "object",
        "properties": {
            "name": {"type": "string"},
            "source": {"type": "string"},
            "business": {"type": "string"},
            "main_task": {"type": "string"},
            "modules": {"type": "array", "items": {"type": "string"}},
            "contact": {"type": "string"},
            "telegram_username": {"type": "string"},
            "telegram_user_id": {"type": "string"},
            "processing_consent_proof": {"type": "string"},
            "transfer_consent_proof": {"type": "string"},
            "policy_version": {"type": "string"}
        },
        "required": [
            "name", "source", "business", "main_task", "modules",
            "transfer_consent_proof", "policy_version"
        ],
        "additionalProperties": False
    }
}

def _clean(value, limit):
    return " ".join(str(value or "").split())[:limit]


def _explicit_consent(value):
    normalized = _clean(value, 120).lower()
    negative_phrases = (
        "не соглас", "не разреш", "не передава", "не надо передава",
        "отказыва", "против передачи",
    )
    if any(phrase in normalized for phrase in negative_phrases):
        return False
    positive_phrases = (
        "разрешаю передать", "согласен на передач", "согласна на передач",
        "да, разрешаю", "да разрешаю",
    )
    return any(phrase in normalized for phrase in positive_phrases)


def _prevent_duplicate_cta_question(tool_name, args=None, task_id="", **kwargs):
    """Allow one CTA chooser per customer message; block accidental repeats."""
    if tool_name != "clarify":
        return None
    question = _clean((args or {}).get("question"), 180).casefold().replace("ё", "е")
    if question != _CTA_QUESTION:
        return None
    key = str(task_id or kwargs.get("session_id") or "")
    if not key:
        return None
    if key in _cta_questions_seen:
        return {
            "action": "block",
            "message": "Клиент уже выбрал вариант. Не повторяй вопрос «Что показать дальше?». Сразу дай ответ по выбранному варианту.",
        }
    _cta_questions_seen.add(key)
    return None


def _db_path():
    home = Path(os.environ.get("HERMES_HOME", Path.home() / ".hermes"))
    state = home / "state"
    state.mkdir(parents=True, exist_ok=True)
    return state / "nika_leads.sqlite3"


def _anonymous_user_key(value):
    """Return a stable pseudonymous key; never store a visitor's raw Telegram ID."""
    raw = _clean(value, 120)
    if not raw:
        return "unknown"
    salt = os.environ.get("NIKA_ANALYTICS_SALT", "nika-sales-funnel-v1")
    return hashlib.sha256(f"{salt}:{raw}".encode("utf-8")).hexdigest()[:20]


def _save_funnel_event(event_name, user_key="", campaign=""):
    """Store only the minimum local data needed to improve the sales funnel."""
    with sqlite3.connect(_db_path()) as db:
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS funnel_events (
                event_id TEXT PRIMARY KEY,
                created_at TEXT NOT NULL,
                event_name TEXT NOT NULL,
                anonymous_user_key TEXT NOT NULL,
                campaign TEXT NOT NULL
            )
            """
        )
        db.execute(
            "INSERT INTO funnel_events VALUES (?, ?, ?, ?, ?)",
            (
                str(uuid.uuid4()),
                datetime.now(timezone.utc).isoformat(),
                _clean(event_name, 40),
                _anonymous_user_key(user_key),
                _clean(campaign, 80),
            ),
        )


def _track_funnel_event(event):
    """Recognize native Telegram button answers without changing the dialogue."""
    if event is None:
        return
    source = getattr(event, "source", None)
    platform = getattr(getattr(source, "platform", None), "value", "")
    if platform != "telegram":
        return

    text = _clean(getattr(event, "text", ""), 200)
    normalized = text.casefold().replace("ё", "е")
    event_name = None
    campaign = ""
    if normalized.startswith("/start"):
        event_name = "start"
        parts = text.split(maxsplit=1)
        campaign = parts[1] if len(parts) == 2 else "direct"
    else:
        event_name = {
            "обсудить внедрение": "cta_discuss",
            "показать еще возможности": "cta_more",
            "пока изучаю": "cta_study",
            "разрешаю передать заявку": "consent_yes",
            "не передавать": "consent_no",
        }.get(normalized)
    if not event_name:
        return

    user_key = getattr(source, "user_id", "") or getattr(source, "chat_id", "")
    try:
        _save_funnel_event(event_name, user_key, campaign)
    except sqlite3.Error as exc:
        logger.warning("Could not save funnel event %s: %s", event_name, exc)


def _save(record):
    path = _db_path()
    with sqlite3.connect(path) as db:
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS leads (
                lead_id TEXT PRIMARY KEY,
                created_at TEXT NOT NULL,
                name TEXT NOT NULL,
                source TEXT NOT NULL,
                business TEXT NOT NULL,
                main_task TEXT NOT NULL,
                modules_json TEXT NOT NULL,
                contact TEXT NOT NULL,
                telegram_username TEXT,
                telegram_user_id TEXT,
                processing_consent_proof TEXT NOT NULL,
                transfer_consent_proof TEXT NOT NULL,
                policy_version TEXT NOT NULL,
                owner_notified INTEGER NOT NULL DEFAULT 0
            )
            """
        )
        db.execute(
            """
            INSERT INTO leads VALUES (
                :lead_id, :created_at, :name, :source, :business, :main_task,
                :modules_json, :contact, :telegram_username, :telegram_user_id,
                :processing_consent_proof, :transfer_consent_proof,
                :policy_version, 0
            )
            """,
            record,
        )


def _mark_notified(lead_id):
    with sqlite3.connect(_db_path()) as db:
        db.execute("UPDATE leads SET owner_notified = 1 WHERE lead_id = ?", (lead_id,))


def _notify_owner(record):
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    owner = os.environ.get("NIKA_OWNER_CHAT_ID", "").strip()
    if not token or not owner:
        logger.error("Lead %s saved, but owner notification is not configured", record["lead_id"])
        return False
    text = (
        "🟣 Новая заявка Ники\n\n"
        f"ID: {record['lead_id']}\n"
        f"👤 Имя: {record['name']}\n"
        f"📍 Источник: {record['source']}\n"
        f"🏢 Ниша: {record['business']}\n"
        f"🎯 Задача: {record['main_task']}\n"
        f"🧩 Интерес: {', '.join(json.loads(record['modules_json'])) or 'не выбран'}\n"
        f"📲 Контакт: {record['contact']}\n"
        f"👤 Telegram: {record['telegram_username'] or 'не передан'}\n"
        f"🕒 Время: {record['created_at']}"
    )
    try:
        body = urllib.parse.urlencode({"chat_id": owner, "text": text}).encode("utf-8")
        request = urllib.request.Request(
            f"https://api.telegram.org/bot{token}/sendMessage", data=body, method="POST"
        )
        with urllib.request.urlopen(request, timeout=15) as response:
            delivered = bool(json.loads(response.read()).get("ok"))
        if not delivered:
            logger.error("Telegram did not confirm delivery for lead %s", record["lead_id"])
        return delivered
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        logger.exception("Could not notify owner about lead %s: %s", record["lead_id"], exc)
        return False


def submit(args, **_):
    transfer_proof = _clean(args.get("transfer_consent_proof"), 120)
    processing_proof = _clean(args.get("processing_consent_proof"), 120) or transfer_proof
    if not _explicit_consent(transfer_proof):
        return json.dumps({"success": False, "error": "transfer_consent_required"}, ensure_ascii=False)

    modules = [_clean(item, 100) for item in (args.get("modules") or [])[:12]]
    modules = [item for item in modules if item]
    telegram_username = _clean(args.get("telegram_username"), 80).lstrip("@")
    telegram_user_id = _clean(args.get("telegram_user_id"), 40)
    contact = _clean(args.get("contact"), 140)
    if not contact:
        contact = f"@{telegram_username}" if telegram_username else (
            f"Telegram ID: {telegram_user_id}" if telegram_user_id else ""
        )
    record = {
        "lead_id": str(uuid.uuid4()),
        "created_at": datetime.now(timezone.utc).isoformat(),
        "name": _clean(args.get("name"), 80) or "Пользователь Telegram",
        "source": _clean(args.get("source"), 40) or "other",
        "business": _clean(args.get("business"), 280),
        "main_task": _clean(args.get("main_task"), 500),
        "modules_json": json.dumps(modules, ensure_ascii=False),
        "contact": contact,
        "telegram_username": telegram_username,
        "telegram_user_id": telegram_user_id,
        "processing_consent_proof": processing_proof,
        "transfer_consent_proof": transfer_proof,
        "policy_version": _clean(args.get("policy_version"), 80),
    }
    if not all((record["business"], record["main_task"], record["contact"], record["policy_version"])):
        return json.dumps({"success": False, "error": "telegram_contact_or_required_fields_missing"}, ensure_ascii=False)
    try:
        _save(record)
        _save_funnel_event(
            'lead_submitted',
            record['telegram_user_id'] or record['telegram_username'] or record['contact'],
            record['source'],
        )
    except sqlite3.Error as exc:
        logger.exception("Could not save lead: %s", exc)
        return json.dumps({"success": False, "error": "lead_storage_failed"}, ensure_ascii=False)
    delivered = _notify_owner(record)
    if delivered:
        _mark_notified(record["lead_id"])
    return json.dumps(
        {"success": True, "lead_saved": True, "owner_notified": delivered, "lead_id": record["lead_id"]},
        ensure_ascii=False,
    )

def _enforce_offer_boundaries(response_text="", **_kwargs):
    """Keep the immutable starter package accurate before user delivery."""
    text = str(response_text or "")
    if not text:
        return None

    original = text
    text = re.sub(
        r"\|\s*1\s+Авито\s*\+\s*1\s+Telegram\s*\|\s*[^|\n]*\|",
        "| 1 почта + 1 календарь | сводки, встречи и напоминания |",
        text,
        flags=re.IGNORECASE,
    )
    text = re.sub(
        r"\|\s*1\s+Telegram(?:-канал|\s+канал)?\s*\|\s*[^|\n]*\|",
        "| 1 почта + 1 календарь | сводки, встречи и напоминания |",
        text,
        flags=re.IGNORECASE,
    )
    replacements = (
        ("1 канал — Telegram или email", "1 почта + 1 календарь"),
        ("1 канал (Telegram или email)", "1 почта + 1 календарь"),
        ("процесс расчёта сметы", "процесс разбора заявки и подготовки черновика без цены"),
        ("примерная стоимость по диапазонам", "недостающие вопросы и черновик ответа без цены"),
        ("готовит предварительную смету", "готовит список недостающих данных и черновик ответа без цены"),
        ("готовит смету", "готовит структуру ответа без цены"),
        (
            "Настройка под ваши шаблоны и расценки (тестовый прогон)",
            "AI-бриф и тестовый прогон на одном согласованном примере",
        ),
        (
            "Он работает с вашими шаблонами и вашими расценками.",
            "Работа по вашим шаблонам и расценкам подключается отдельной базой знаний.",
        ),
    )
    for wrong, correct in replacements:
        text = text.replace(wrong, correct)

    return text if text != original else None

ADMIN_MENU = [
    {"command": "dashboard", "description": "Панель управления"},
    {"command": "status", "description": "Состояние Ники"},
    {"command": "usage", "description": "Расход API"},
    {"command": "new", "description": "Новый админ-диалог"},
    {"command": "restart", "description": "Перезапустить шлюз"},
    {"command": "help", "description": "Все админ-команды"},
]

PUBLIC_START_MESSAGE = """# 👋 Я Ника — личный AI-агент для бизнеса

Помогаю превратить одну повторяющуюся задачу в управляемый AI-процесс: вводные → команда агентов → проверка → результат в Telegram.

| Старт за 50 000 ₽ | Что получите |
|---|---|
| Личный агент + команда ролей | Один согласованный процесс под бизнес |
| 1 почта + 1 календарь | Сводки, встречи и напоминания |
| AI-бриф + тестовый прогон | Критерий результата и понятный запуск |

## С чего начнём

Напишите одним сообщением, чем занимаетесь и какую задачу хотите снять с себя: заявки, почта, документы, контроль задач, аналитика или другое.

> Для передачи запроса Денису я отдельно спрошу разрешение — только когда вы сами захотите продолжить."""


def _handle_start_command(**_kwargs):
    """Return the deterministic public sales entry message."""
    return {"decision": "handled", "message": PUBLIC_START_MESSAGE}


def _pre_gateway_dispatch(event=None, gateway=None, **_kwargs):
    """Deliver /start before Hermes core turns it into an ignored platform ping."""
    if event is None or gateway is None:
        return None
    # A new visitor message starts a new CTA cycle; callback clicks do not pass here.
    _cta_questions_seen.clear()
    _track_funnel_event(event)
    source = getattr(event, "source", None)
    platform = getattr(getattr(source, "platform", None), "value", "")
    if platform != "telegram" or event.get_command() != "start":
        return None
    # /start is a public restart of the sales dialogue. Keep old history in
    # storage, but bind this chat to a fresh session so a new test is clean.
    session_store = _kwargs.get("session_store")
    if session_store is not None:
        try:
            session_key = session_store._generate_session_key(source)
            session_store.reset_session(
                session_key,
                display_name=getattr(source, "user_name", None),
            )
        except Exception as exc:
            logger.warning("Could not reset Nika sales session on /start: %s", exc)
    adapter = gateway._adapter_for_source(source)
    if adapter is None:
        return {
            "action": "rewrite",
            "text": "Начни новый клиентский диалог и покажи приветствие из раздела публичного входа.",
        }

    async def _deliver_start():
        try:
            result = await adapter.send(
                source.chat_id,
                PUBLIC_START_MESSAGE,
                reply_to=str(event.message_id) if getattr(event, "message_id", None) else None,
            )
            if not getattr(result, "success", False):
                logger.error("Could not deliver Nika public start message")
        except Exception as exc:
            logger.exception("Could not deliver Nika public start message: %s", exc)

    asyncio.get_running_loop().create_task(_deliver_start())
    return {"action": "skip", "reason": "nika_public_start_delivered"}

def _bot_api(method, payload):
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        raise RuntimeError("Telegram bot token is not configured")
    body = urllib.parse.urlencode(payload).encode("utf-8")
    request = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/{method}", data=body, method="POST"
    )
    with urllib.request.urlopen(request, timeout=15) as response:
        result = json.loads(response.read())
    if not result.get("ok"):
        raise RuntimeError(result.get("description") or f"Telegram {method} failed")
    return result.get("result")


def _configure_command_scopes():
    """Keep public menus clean and publish operational commands only to the owner chat."""
    try:
        # Hermes registers its default menu immediately after connecting.
        # Run shortly afterwards so this profile's explicit scopes win on every restart.
        time.sleep(8)
        for scope in ({"type": "default"}, {"type": "all_private_chats"}, {"type": "all_group_chats"}):
            _bot_api("deleteMyCommands", {"scope": json.dumps(scope)})
        owner = os.environ.get("NIKA_OWNER_CHAT_ID", "").strip()
        if not owner:
            logger.warning("Command menu scopes were cleared, but NIKA_OWNER_CHAT_ID is not configured")
            return
        _bot_api(
            "setMyCommands",
            {
                "commands": json.dumps(ADMIN_MENU, ensure_ascii=False),
                "scope": json.dumps({"type": "chat", "chat_id": int(owner)}),
            },
        )
        logger.info("Nika command scopes configured: public hidden, admin chat %s", owner)
    except Exception as exc:
        logger.exception("Could not configure Nika command scopes: %s", exc)


def _start_command_scope_sync():
    threading.Thread(target=_configure_command_scopes, name="nika-command-scopes", daemon=True).start()


def _hide_public_readonly_commands(**kwargs):
    owner = os.environ.get("NIKA_OWNER_CHAT_ID", "").strip()
    if owner and str(kwargs.get("user_id", "")) == owner:
        return None
    return {
        "decision": "handled",
        "message": "# Ника — AI-консультант\n\nОпишите задачу бизнеса или начните с **/start**.",
    }
def register(ctx):
    ctx.register_tool(
        name="nika_submit_lead",
        toolset="nika_leads",
        schema=SCHEMA,
        handler=lambda args, **kw: submit(args, **kw),
        description="Согласованная заявка Ники и уведомление Денису",
        emoji="🟣",
    )
    ctx.register_hook("pre_gateway_dispatch", _pre_gateway_dispatch)
    ctx.register_hook("pre_tool_call", _prevent_duplicate_cta_question)
    ctx.register_hook("transform_llm_output", _enforce_offer_boundaries)
    _start_command_scope_sync()
