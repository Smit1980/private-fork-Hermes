# Текущее состояние настройки Zoom (17.07.2026)

## Membrane
- CLI установлен: v1.18.1
- Пользователь: Smit (tenant: 6a469806b62f1a3248c5489e)
- Авторизация Membrane: пройдена

## Zoom Connection (Membrane)
- ID: `6a46982301300572d97ff5a5`
- Состояние: `CLIENT_ACTION_REQUIRED` (не завершён)
- Причина: нужно создать Zoom OAuth App
- Проблема: Zoom Marketplace изменил UI — нет кнопки "General App" (июль 2026)
- Redirect URL: `https://api.getmembrane.com/oauth-callback`
- UI для завершения: `https://api.getmembrane.com/screens/connections/ca053123-f8b0-468e-9cd9-ee6f56d9c0f0/6a46982301300572d97ff5a5`

## zoom-exporter (рабочий fallback) — ПРОВЕРЕН
- Проект: `Documents\Личные задания\zoom-exporter\`
- OAuth-токены: ✅ валидны, работают
- Аккаунт: **iivobrazovanii@gmail.com** (AI_club) — НЕ zatlantz1
- Скоупы: recording:read, meeting:read, user:read — полные
- Последний тест: `node src/zoom-exporter.mjs list --from 2026-07-14 --to 2026-07-16` ✅ нашёл «Урок 2» с 4 файлами

### Рабочие команды
```bash
cd /c/Users/user/Documents/Личные\ задания/zoom-exporter
node src/zoom-exporter.mjs status
node src/zoom-exporter.mjs list --from 2026-07-14 --to 2026-07-16
node src/zoom-exporter.mjs export --from YYYY-MM-DD --to YYYY-MM-DD
```

### Для подключения zatlantz1@gmail.com:
Нужен отдельный Zoom OAuth App (User-managed). Попытка 17.07.2026:
- Пользователь зашёл на marketplace.zoom.us, нажал Develop → Build App
- На странице не нашёл кнопки "General App" — вместо неё другие варианты (точное название не определено)
- Настройка прервана — пользователь переключился на другие задачи
- **Что нужно:** пользователь должен найти вариант "OAuth App" или "App" с User-managed авторизацией
- **Если нет кнопки Create App:** учётная запись может не иметь прав разработчика (нужна Zoom Pro/Business лицензия)
- **Проверка:** должна быть кнопка Develop в верхнем меню — если её нет, пользователь не админ Zoom-аккаунта

## Локальные записи
- Папка: `Documents\Zoom\YYYY-MM-DD HH.MM.SS Название\`
- Файлы: `audio*.m4a`, `video*.mp4`, `chat.txt`, `*.zoom`
- `audio*.m4a` — валидные ISO Media, AAC-LC (можно сразу копировать)
- `*.m4a.tmp` — то же самое, достаточно переименовать
- Последняя: `2026-07-15 16.41.26 Урок 2` (спикерская, среда)

### Полный список записей на диске:
- 29.06 — Регулярный Урок (2 аудио + 2 видео)
- 29.06 — AI_club (2 встречи)
- 05.07 — AI_club (2 встречи)
- 06.07 — Регулярный Урок
- 08.07 — Конференция AI_club + админ 08.07
- 13.07 — Регулярный Урок
- 15.07 — 10:13 (10_00), 16:41 (Урок 2, отправлено в Telegram), 19:35 (AI_club)

## Приоритет получения записей
1. **Локальные файлы** (Documents\Zoom\) — самый быстрый, не требует API
2. **zoom-exporter** — облачные записи, работает, проверен
3. **Membrane** — когда OAuth будет завершён (заблокировано изменением UI Zoom Marketplace)

## Цель
- Авто-скачивание записей по средам (cron: `0 23 * * 3`)
- Ручной доступ к конкретным записям по запросу
- Подключение zatlantz1@gmail.com (требуется Zoom OAuth App)
