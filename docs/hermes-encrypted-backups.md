# Ночные резервные копии Hermes и Codex

Каждую ночь выполняются четыре независимые задачи:

| Время | Задача | Назначение |
|---|---|---|
| 02:00 | Hermes Full Google Drive Backup | Полный AES-256/HMAC снимок Hermes в `H:\Мой диск\HermesRecoveryBackups` |
| 02:20 | Codex Full Google Drive Backup | Полный AES-256/HMAC снимок Codex в `H:\Мой диск\CodexRecoveryBackups` |
| 02:40 | Hermes GitHub Bootstrap Backup | Развёртываемая копия Hermes в GitHub без секретов |
| 03:00 | Codex GitHub Bootstrap Backup | Развёртываемая копия Codex в GitHub без секретов |

Google Drive хранит три последних полных снимка. В них входят сессии, вложения, изображения, память и SQLite-снимки. Временный открытый payload создаётся только на время работы и удаляется при успехе или ошибке.

GitHub — не архив. Он хранит текущую компактную версию для нового компьютера: исходный Hermes, инструкции, навыки, правила, плагины, автоматизации, безопасные настройки и каталог рабочих проектов Google Drive. Каждый запуск создаёт чистый снимок, без тяжёлой истории и файлов крупнее 90 МБ.

Не попадают в GitHub bootstrap: ключи шифрования, `.env`, `auth.json`, токены, OAuth/browser state, кэши и логи. После восстановления на другом ПК потребуется один раз войти в сервисы и добавить секреты.

Ключи полного бэкапа находятся только локально:

- `%LOCALAPPDATA%\HermesEncryptedBackupV2\backup.key`
- `%LOCALAPPDATA%\CodexEncryptedBackup\backup.key`

Сделайте отдельную защищённую копию этих ключей в менеджере паролей или на зашифрованной флешке. Без ключа архив с Google Drive нельзя восстановить.

Проверка без создания данных:

```powershell
.\scripts\nightly-encrypted-backup.ps1 -Product Hermes -Target local -DryRun
.\scripts\nightly-encrypted-backup.ps1 -Product Codex -Target local -DryRun
.\scripts\nightly-bootstrap-export.ps1 -Product Hermes -BackupRepoUrl 'https://github.com/Smit1980/Hermes---07-07-2026.git' -DryRun
.\scripts\nightly-bootstrap-export.ps1 -Product Codex -BackupRepoUrl 'https://github.com/Smit1980/Codex_BAKUP_12_11_2026.git' -DryRun
```