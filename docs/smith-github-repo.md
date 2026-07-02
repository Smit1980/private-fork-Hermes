# Smith GitHub Repo

Этот проект лучше публиковать не как "совсем новый код с нуля", а как
отдельный форк Hermes с поверхностным слоем Смита.

## Почему так

- Смит уже опирается на внутренние механики Hermes:
  - gateway
  - dashboard
  - slash-команды
  - session store
  - cron
  - web UI
- Значит, отдельный repo под Смита должен быть либо:
  - private fork Hermes
  - либо репозиторий-слой поверх конкретной версии Hermes

Для твоего случая рекомендую **private fork**.

## Файлы, которые сейчас формируют слой Смита

- `gateway/run.py`
- `gateway/slash_commands.py`
- `gateway/platforms/telegram.py`
- `hermes_cli/commands.py`
- `hermes_cli/web_server.py`
- `web/src/App.tsx`
- `web/src/pages/SmithPage.tsx`
- `render.yaml`
- `docs/smith-deploy.md`

Дополнительно можно хранить рядом:

- `design/smith-ui-spec.md`
- `AGENTS_SMITH.md`

## Что не должно попадать в GitHub

- `google.json`
- `client_secret*.json`
- архивы профиля
- локальные дампы
- временные tunnel URL
- реальные токены и ключи

## Рекомендуемая структура работы

1. создать private fork Hermes;
2. перенести в него Smith-изменения;
3. добавить `render.yaml`;
4. задеплоить fork на Render;
5. уже после этого развивать:
   - мобильный UI
   - ежедневник
   - напоминания
   - реальные цепочки субагентов

## Локальный экспорт

В проект добавлен скрипт:

- `scripts/export_smith_overlay.ps1`

Он собирает отдельную папку `build/smith-overlay/` c файлами Смита, чтобы:

- быстро проверить состав релиза;
- перенести только нужные изменения в private fork;
- не копаться вручную по всему репозиторию.

## Что делать дальше

После запуска скрипта:

1. открыть `build/smith-overlay/manifest.txt`;
2. проверить состав;
3. создать private fork;
4. перенести изменения в fork;
5. подключить fork к Render.
