---
name: zoom-hermes-integration
description: "Настройка Zoom-интеграции для Hermes: Membrane (OAuth-прокси) или нативный MCP. Авто-скачивание записей встреч, ручной доступ к конкретным записям."
compatibility: "Требуется Zoom-аккаунт с правом создания OAuth-приложений (админ или владелец)."
---

# Zoom ↔ Hermes интеграция

## Рабочий режим Hermes Next

В Hermes Next уже настроены два Server-to-Server OAuth аккаунта. Для безопасных
операций чтения сначала используй локальный helper, а не собирай HTTP-запросы
заново:

```powershell
python scripts/zoom_api.py status --account 1
python scripts/zoom_api.py status --account 2
python scripts/zoom_api.py meetings --account 1 --max 20
python scripts/zoom_api.py recordings --account 1 --from-date 2026-07-01 --to-date 2026-08-01
```

Команды создания, изменения и удаления встреч выполняй только после явного
подтверждения Дениса. Никогда не выводи client secret или access token.

Два подхода: через Membrane (проще) и через нативный MCP-сервер (больше контроля).

## Подход А: Membrane (рекомендуемый)

Membrane — OAuth-прокси, сам управляет токенами Zoom. Не нужно хранить client_secret локально.

### Установка и вход
```bash
npm install -g @membranehq/cli@latest
membrane login start --clientName=hermes
# открыть URL в браузере, получить код
membrane login complete <code>
```

### Подключение Zoom
```bash
membrane connection ensure "https://zoom.us" --json
# запомнить connection ID из ответа
```

### OAuth-авторизация Zoom
После создания connection НЕОБХОДИМО создать Zoom OAuth App:

1. Попросить пользователя открыть https://marketplace.zoom.us в своём браузере (не через встроенный Hermes browser — Google OAuth не пройдёт).
2. **Сначала нажать Sign In** — войти через Google (выбрать нужный аккаунт, например zatlantz1@gmail.com).
3. После входа — нажать **Develop** (сверху справа) → **Build App**.
4. На открывшейся странице **Create App** (синяя кнопка).
5. Выбрать тип приложения:
   - **OAuth App** (предпочтительно)
   - Или **General App** (если есть — название могло измениться)
   - Не выбирать: Server-to-Server OAuth, Webhook Only, Chatbot
6. Название: что угодно (например "Hermes Agent")
7. Тип авторизации: **User-managed** (обязательно)
8. Redirect URL: `https://api.getmembrane.com/oauth-callback` (для Membrane) или `http://localhost:3000/oauth/callback` (для локального zoom-exporter)
9. Scopes: `recording:read`, `user:read`, `meeting:read` (минимум). Можно добавить `cloud_recording:read:meeting_transcript` для транскриптов.
10. После создания — скопировать **Client ID** и **Client Secret** и передать агенту.

**Известная проблема (July 2026):** Пользователь сообщил, что на странице Build App нет кнопки "General App". Решения:
- Искать **Create App** → в появившемся диалоге выбирать **OAuth** или **Integration** тип.
- Если кнопка Create App не видна — значит учётная запись не имеет прав разработчика (нужна Zoom Pro/Business лицензия с Admin-ролью).
- В этом случае использовать **zoom-exporter fallback** (Подход Б) — он работает на существующем аккаунте iivobrazovanii@gmail.com.
- Если пользователь видит страницу с фильтрами и поиском приложений вместо создания — он не нажал Develop, а остался на главной маркетплейса.

**Проверка прав разработчика:** Если после входа в Zoom нет кнопки Develop — пользователь не администратор Zoom аккаунта. Только администратор может создавать App. В этом случае — zoom-exporter fallback.

### Прямые запросы к Zoom API
```bash
membrane request <connectionId> /meetings/{meetingId}/recordings --json
membrane request <connectionId> /users/me/recordings --json
```

### Готовые экшены
- `list-cloud-recordings` — все облачные записи
- `get-meeting-recordings` — записи конкретной встречи
- `list-users`, `get-user` — пользователи
- `list-meetings`, `create-meeting`, `update-meeting` — встречи

Поиск: `membrane action list --connectionId=<id> --intent "запрос" --json`
Запуск: `membrane action run <actionId> --connectionId=<id> --input '{"key":"value"}' --json`

## Подход Б: Локальный zoom-exporter (работающая альтернатива Membrane)

Если Membrane не удаётся подключить (CLIENT_ACTION_REQUIRED завис), есть рабочий fallback — Node.js скрипт zoom-exporter.

**Где лежит:** `Documents/Личные задания/zoom-exporter/`

**Состояние (July 2026):**
- OAuth-токены получены и работают
- Аккаунт: `iivobrazovanii@gmail.com` (AI_club)
- Client ID и Client Secret — в `.env`
- `.zoom-tokens.json` — валидный access_token + refresh_token
- Scopes: recording:read, meeting:read, user:read

**Подключение к другому аккаунту (напр. zatlantz1@gmail.com):**
Нужен отдельный Zoom OAuth App:
1. Создать Zoom App (User-managed) на marketplace.zoom.us
2. Redirect URL: `http://localhost:3000/oauth/callback`
3. Scopes: `recording:read`, `user:read`, `meeting:read`
4. Поменять `.env` — новые Client ID и Secret
5. Запустить `node src/zoom-exporter.mjs auth` — OAuth flow
6. После авторизации — `node src/zoom-exporter.mjs list` для проверки

**Проблема:** Zoom Marketplace мог изменить UI. Если нет кнопки "General App" — искать "OAuth App" или просто "App" с User-managed авторизацией. Server-to-Server не подходит.

**Команды:**
- `node src/zoom-exporter.mjs list --from YYYY-MM-DD --to YYYY-MM-DD` — список записей
- `node src/zoom-exporter.mjs export --from --to` — скачать всё
- `node src/zoom-exporter.mjs status` — статус токенов

**Локальные записи на диске:**
Zoom сохраняет локальные записи в `Documents/Zoom/YYYY-MM-DD HH.MM.SS Название/`
Файлы: `audio*.m4a`, `video*.mp4`, `chat.txt`
Файлы `.m4a` сразу валидные (ISO Media, AAC-LC), можно копировать и использовать.

## Подход В: Нативный MCP-сервер

- `halbert04/zoom-mcp-server` — 24 инструмента (лучший выбор)
- `echelon-ai-labs/zoom-mcp` — под Claude/агентов
- `mattcoatsworth/zoom-mcp-server`

Требуется создать Zoom OAuth App и настроить `mcpServers` в конфиге Hermes.

## Автоматизация скачивания записей

### По дням недели (cron)
Для «только по средам»: `0 23 * * 3`
Экшен: `list-cloud-recordings` → фильтр по дате → скачать M4A.

Zoom API: `recording_files[]` с типами `MP4`, `M4A`, `TRANSCRIPT`, `CHAT`.
`download_url` действителен 24 часа, требует OAuth-токен в заголовке.

### Ручной запрос
«скачай запись встречи X» → `get-meeting-recordings` → M4A → скачать.

## Подход Г: Server-to-Server OAuth (прямой API доступ) — ✅ РАБОТАЕТ

Упрощённый способ без OAuth-редиректов. Работает для Zoom Meeting API (создание, список встреч, управление), записи, пользователи. Используется в Hermes для Дениса.

### Создание приложения

1. Zoom Marketplace -> Build App -> **Server-to-Server OAuth**
2. Название: любое
3. **Account ID** показывается сразу на первой странице после создания
4. Scopes: `meeting:read:admin`, `meeting:write:admin`, `user:read:admin`
5. Client ID и Client Secret генерируются автоматически

### Получение токена

```python
import base64, urllib.parse, urllib.request, json

auth_str = f"{CLIENT_ID}:{CLIENT_SECRET}"
b64_auth = base64.b64encode(auth_str.encode()).decode()

data = urllib.parse.urlencode({
    "grant_type": "account_credentials",
    "account_id": ACCOUNT_ID
}).encode()

req = urllib.request.Request(
    "https://zoom.us/oauth/token",
    data=data,
    headers={
        "Authorization": f"Basic {b64_auth}",
        "Content-Type": "application/x-www-form-urlencoded"
    }
)
resp = urllib.request.urlopen(req)
token = json.loads(resp.read())["access_token"]
```

### Рабочие аккаунты Дениса

**Аккаунт 1 (личный):** zatlantz1@gmail.com (Ведущий, Licensed/Paid)
**Аккаунт 2 (клуб):** iivobrazovanii@gmail.com (AI_club, Licensed/Paid)

Данные хранятся в `.env`: ZOOM_* для аккаунта 1, ZOOM2_* для аккаунта 2.

### Проверенные API запросы

```python
headers = {"Authorization": f"Bearer {token}"}

# Создать встречу
data = {
    "topic": "Название",
    "type": 2,
    "start_time": "2026-07-30T10:00:00",
    "timezone": "Europe/Moscow",
    "duration": 60,
    "settings": {
        "host_video": True,
        "participant_video": True,
        "join_before_host": True,
        "mute_upon_entry": False,
        "waiting_room": False
    }
}
resp = requests.post("https://api.zoom.us/v2/users/me/meetings",
    headers={**headers, "Content-Type": "application/json"},
    data=json.dumps(data))

# Список записей за период
resp = requests.get(
    "https://api.zoom.us/v2/users/me/recordings?from=2026-06-20&to=2026-07-20",
    headers=headers)

# Инфо о пользователе (проверка подключения)
resp = requests.get("https://api.zoom.us/v2/users/me", headers=headers)
# type=2 означает Licensed/Paid
```

### Ошибки и решения

| Ошибка | Причина | Решение |
|--------|---------|---------|
| 400 unsupported_grant_type | Приложение OAuth, не Server-to-Server | Создать новое Server-to-Server приложение |
| 400 "app disabled by developer" | Приложение не активировано | Нажать Activate в Zoom Marketplace |
| recording scope не работает | scope не добавлен в приложение | Добавить recording:read:admin, сохранить |

### Известная ошибка: unsupported_grant_type

Если Zoom возвращает 400 с `{"reason":"The application doesn't support account_credential","error":"unsupported_grant_type"}`, значит приложение создано как OAuth, а не Server-to-Server. Решение: создать новое приложение типа Server-to-Server.

### Сравнение типов приложений

| Тип | Account ID | grant_type | Особенности |
|-----|-----------|------------|-------------|
| OAuth | Нет | authorization_code | Требует redirect URL, ручная авторизация |
| Server-to-Server | Есть | account_credentials | Полностью автоматический, без браузера |

### Что можно делать через Server-to-Server

- Создание и управление встречами
- Список встреч пользователей
- Информация о пользователях
- Получение записей (если аккаунт имеет admin права)

## Подводные камни

1. **Облачный браузер НЕ проходит Google OAuth.** Если Zoom через Google — пользователь создаёт Zoom App вручную.

2. **Membrane connection долго собирается** (BUILDING 1-2 мин). Опрашивать: `membrane connection get <id> --wait --timeout 60 --json`.

3. **Client ID = undefined** = Zoom OAuth App не создан. Создать General App вручную.

4. **Server-to-Server OAuth подходит** для Zoom Meeting API (создание и управление встречами), но НЕ для получения записей других пользователей. Для записей нужен OAuth с авторизацией конкретного пользователя. Если получить 400 unsupported_grant_type — приложение создано как OAuth, а не Server-to-Server.
