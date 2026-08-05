# Настраиваем сервер через Codex: подключение и защита

- Source: https://app.airoom.club/courses/hermes-agent-dlya-novichkov-v2/lessons/05-ai-vps-bootstrap
- Extracted from local Hermes session: `20260727_142247_09676a`
- Format: accessible page-text snapshot; video was not downloaded.

## Lesson content

- complementary
  - link "AI Room" [ref=e2]
  - navigation
    - link "Главная" [ref=e5]
    - link "Старт" [ref=e6]
    - link "Материалы" [ref=e7]
    - link "Избранное" [ref=e8]
    - link "Профиль" [ref=e9]
  - button "Тёмная тема" [ref=e3]
  - link "Денис I Системное внедрение Ai Подписка активна" [ref=e4]
- main
  - article
    - link "Hermes Agent для новичков: собери своего AI-агента с нуля" [ref=e10]
    - sectionheader
      - heading "Настраиваем сервер через Codex: подключение и защита" [level=1, ref=e14]
    - textbox [ref=e11]: Сервер куплен — подключаемся и наводим порядок
Осталось два шага: подключиться к нему и навести порядок с безопасностью. Раньше это была та ещё боль — десятки команд в терминале, одна опечатка и ловишь ошибки. У нас будет по-другому: всё это сделает Codex.
Твой сервер — это отдельный компьютер в интернете. Чтобы им управлять, к нему надо подключиться. Способ, которым это делают, называется SSH — это безопасный «телефон» до сервера: защищённая линия, по которой ты (а точнее — Codex) отдаёшь серверу команды, а он отвечает.
Сначала о безопасности: доступы — это секреты
Почему так. Переписка — не сейф: она сохраняется, видна на экране, её легко случайно переслать или скопировать не туда. А файл с доступами лежит только у тебя, и Codex достаёт из него нужное сам, не показывая пароль в чате.
Проверь, что подключение работает, и скажи: получилось или нет.
ВАЖНО: тут у меня не получилось подключиться в режиме АВТОПОДТВЕРЖДЕНИЯ в Кодексе, поэтому выбираем первый режим ЗАПРАШИВАТЬ РАЗРЕШЕНИЯ и по ходу дела разрешаем выполнять команды. После успешного подключения можно вернуть АВТОПОДТВЕРЖДЕНИЕ.
Шаг 1. Вход по ключу вместо пароля. Пароль можно подсмотреть или подобрать. Есть способ надёжнее — вход по ключу: это как особый электронный ключ, который есть только у тебя, и подделать его практически нереально. Попроси Codex настроить это:
Файрвол здесь — это охранник на входе: он решает, через какие двери в сервер вообще можно постучаться, и захлопывает все лишние.
если что-то смущает — не подтверждай вслепую, спроси у него же: «объясни простыми словами, чем это грозит».
Отдельно про отключение пароля: сначала убедись, что вход по ключу правда работает, и только потом закрывай пароль. Если засомневался — попроси Codex сделать резервный способ входа, прежде чем что-то закрывать. Последнее слово всегда за тобой.
Если что-то из списка не сошлось — просто скажи об этом Codex: «проверь ещё раз вход по ключу» или «кажется, файрвол не включился, посмотри». Он доведёт до конца.

      - heading "Сервер куплен — подключаемся и наводим порядок" [level=2, ref=e15]
      - paragraph
      - paragraph
      - paragraph
      - paragraph
        - StaticText " подключиться к нему и навести порядок с безопасностью. Раньше это была та ещё боль — десятки команд в терминале, одна опечатка и ловишь ошибки. У нас будет по-другому: всё это сделает Codex."
      - paragraph
      - image "img-05-setup.webp"
      - paragraph
      - paragraph
      - heading "Что значит «подключиться к серверу»" [level=2, ref=e16]
      - paragraph
      - paragraph
        - StaticText " — это безопасный «телефон» до сервера: защищённая линия, по которой ты (а точнее — Codex) отдаёшь серверу команды, а он отвечает."
      - paragraph
      - paragraph
      - paragraph
      - StaticText "•"
      - paragraph
      - StaticText "•"
      - paragraph
      - StaticText "•"
      - paragraph
      - paragraph
      - paragraph
      - paragraph
      - paragraph
      - heading "Сначала о безопасности: доступы — это секреты" [level=2, ref=e17]
      - paragraph
      - generic [ref=e18] clickable [cursor:pointer]
      - paragraph
      - paragraph
      - paragraph
      - paragraph
      - paragraph
      - StaticText "•"
      - paragraph
      - StaticText "•"
      - paragraph
      - paragraph
      - paragraph
        - StaticText " Переписка — не сейф: она сохраняется, видна на экране, её легко случайно переслать или скопировать не туда. А файл с доступами лежит только у тебя, и Codex достаёт из него нужное сам, не показывая пароль в чате."
      - paragraph
      - paragraph
      - paragraph
      - code
      - paragraph
      - paragraph
      - paragraph
      - paragraph
      - heading "Подключаемся к серверу через Codex" [level=2, ref=e19]
      - paragraph
      - generic [ref=e20] clickable [cursor:pointer]
      - paragraph
      - paragraph
      - paragraph
      - code
        - StaticText "Подключись к моему серверу по SSH, используя данные из файла с доступами.\nПроверь, что подключение работает, и скажи: получилось или нет.\nЕсли сервер спросит подтверждение при первом входе — объясни мне, что это значит."
      - paragraph
      - blockquote
      - paragraph
      - blockquote
      - paragraph
      - paragraph
      - paragraph
      - paragraph
      - paragraph
      - paragraph
      - heading "Настраиваем сервер через Codex" [level=2, ref=e21]
      - paragraph
      - generic [ref=e22] clickable [cursor:pointer]
      - paragraph
      - paragraph
      - paragraph
      - paragraph
        - StaticText ": это как особый электронный ключ, который есть только у тебя, и подделать его практически нереально. Попроси Codex настроить это:"
      - paragraph
      - code
      - paragraph
      - paragraph
      - paragraph
      - code
      - paragraph
      - paragraph
      - paragraph
      - code
      - paragraph
      - paragraph
        - StaticText "Файрвол здесь — это охранник на входе: он решает, через какие двери в сервер вообще можно постучаться, и захлопывает все лишние."
      - paragraph
      - paragraph
      - paragraph
      - code
        - link "AGENTS.md" [ref=e26]
      - paragraph
      - paragraph
      - heading "Читай и подтверждай осознанно" [level=2, ref=e23]
      - paragraph
      - paragraph
      - paragraph
      - paragraph
      - paragraph
      - StaticText "•"
      - paragraph
      - StaticText "•"
      - paragraph
      - StaticText "•"
      - paragraph
        - StaticText "если что-то смущает — не подтверждай вслепую, спроси у него же: «объясни простыми словами, чем это грозит»."
      - paragraph
      - paragraph
      - paragraph
      - paragraph
      - heading "Что должно получиться" [level=2, ref=e24]
      - paragraph
      - paragraph
      - paragraph
      - StaticText "•"
      - paragraph
      - StaticText "•"
      - paragraph
      - StaticText "•"
      - paragraph
      - StaticText "•"
      - paragraph
      - StaticText "•"
      - paragraph
      - paragraph
      - paragraph
        - StaticText "Если что-то из списка не сошлось — просто скажи об этом Codex: «проверь ещё раз вход по ключу» или «кажется, файрвол не включился, посмотри». Он доведёт до конца."
      - heading "Что дальше" [level=2, ref=e25]
    - button "Дальше" [ref=e12]
    - link "Предыдущий урок" [ref=e13]
- region "Notifications alt+T" [ref=e1]
