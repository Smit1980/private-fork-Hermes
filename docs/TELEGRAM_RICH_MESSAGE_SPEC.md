# Единый Telegram MessageSpec

Источник формата: Telegram Bot API 10.2, `sendRichMessage`,
`sendRichMessageDraft`, `InputRichMessage.blocks`.

```yaml
title: string
summary: string
sections:
  - heading: string
    body: string
checklist:
  - text: string
    checked: boolean
table:
  headers: [string]
  rows: [[string]]
  caption: string
details: string
quotation: string
media: []
footer: string
actions:
  - text: string
    callback_data: string
    url: string
urgency: critical | high | normal | low
```

Шаблоны: `brief`, `task`, `profi_order`, `buildservice_report`, `research`,
`approval`, `publication`, `error`.

Правила:

1. Программные боты формируют MessageSpec и отправляют настоящие `blocks`.
2. Свободный ответ Hermes использует Rich Markdown через тот же
   `sendRichMessage`; streaming идёт через `sendRichMessageDraft`.
3. Длинный оригинал и технические детали помещаются в `details`.
4. Команды оформляются inline-кнопками, а не текстом внизу сообщения.
5. Если Rich endpoint недоступен, используется HTML fallback.
6. Письмо, публикация в канал и ответ от имени пользователя сначала
   показываются как финальный Rich-preview с кнопками подтверждения.
7. Внешнее действие нельзя выполнять по ранее пересланной кнопке: сервер снова
   проверяет пользователя, версию, allowlist и состояние `/stop`.

Реальный smoke-test 05.08.2026: `sendRichMessage`, message_id `275`.

