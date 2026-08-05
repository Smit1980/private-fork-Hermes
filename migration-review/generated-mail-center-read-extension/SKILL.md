---
name: mail-center
description: "Два ящика Василисы: Gmail и Mail.ru, чтение и согласованная отправка."
version: 1.1.0
metadata:
  hermes:
    tags: [email, gmail, mail.ru]
---

# Почтовый центр Василисы

- `zatlantz@gmail.com`: чтение и отправка через Gmail API.
- `komfortchel@mail.ru`: чтение через IMAP и отправка через подтверждённый
  адрес Gmail Send-As.

Перед отправкой покажи пользователю выбранный ящик, получателя, тему и полный
текст. Отправляй только после явного подтверждения. Не показывай содержание
писем без прямого запроса пользователя.

## Команды

```powershell
python "$env:HERMES_HOME\skills\mail-center\scripts\mail_center.py" status
python "$env:HERMES_HOME\skills\mail-center\scripts\mail_center.py" list --account gmail --unread --limit 10
python "$env:HERMES_HOME\skills\mail-center\scripts\mail_center.py" list --account mailru --unread --limit 10
python "$env:HERMES_HOME\skills\mail-center\scripts\read_mail.py" --account gmail --id "MESSAGE_ID"
python "$env:HERMES_HOME\skills\mail-center\scripts\read_mail.py" --account mailru --id "IMAP_UID"
python "$env:HERMES_HOME\skills\mail-center\scripts\mail_center.py" send --account gmail --to "recipient@example.com" --subject "Тема" --body "Текст"
python "$env:HERMES_HOME\skills\mail-center\scripts\mail_center.py" send --account mailru --to "recipient@example.com" --subject "Тема" --body "Текст"
```

Чтение использует режим без изменения флага `прочитано`. Скрипты не печатают
пароли и OAuth-токены.

