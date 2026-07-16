# Hermes: два ночных зашифрованных бэкапа

Каждую ночь запускаются два независимых задания Windows:

- `Hermes Encrypted GitHub Backup` в 02:00: шифрует архив и отправляет его в `Smit1980/Hermes---07-07-2026`.
- `Hermes Encrypted Recovery Backup` в 02:20: создаёт второй шифрованный архив в `C:\Users\user\AppData\Local\HermesRecoveryBackups`.

В архивы входят проект Hermes, пользовательская конфигурация и данные Hermes, а также локальные навыки и плагины Codex. Временные папки, сборки, кэши, виртуальные окружения и логи исключаются.

Ключ шифрования хранится только на компьютере: `%LOCALAPPDATA%\HermesEncryptedBackup\backup.key`. Он не попадает в GitHub. Сохраните его отдельной копией: без ключа восстановить архив невозможно.

Журналы: `%LOCALAPPDATA%\HermesEncryptedBackup\logs\backup.log` и `%LOCALAPPDATA%\HermesEncryptedBackup\logs\local-backup.log`.

Проверка сценариев:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File H:\??? ????\?????? ???????\Codex\Hermes\scripts\hermes-encrypted-backup.ps1 -DryRun
powershell -NoProfile -ExecutionPolicy Bypass -File H:\??? ????\?????? ???????\Codex\Hermes\scripts\hermes-local-encrypted-backup.ps1 -DryRun
```

Восстановление из локального архива:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File H:\??? ????\?????? ???????\Codex\Hermes\scripts\hermes-restore-encrypted-backup.ps1 -ArchivePath "C:\Users\user\AppData\Local\HermesRecoveryBackups\hermes-local-YYYYMMDD-HHMMSS.zip.aes"
```