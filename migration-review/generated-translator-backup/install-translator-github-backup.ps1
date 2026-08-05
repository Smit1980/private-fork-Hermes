param(
    [string]$ProjectRoot = (Split-Path -Parent $PSScriptRoot)
)

$ErrorActionPreference = 'Stop'
$script = Join-Path $PSScriptRoot 'backup-translator.ps1'
if (-not (Test-Path -LiteralPath $script)) {
    throw "Backup script is missing: $script"
}

$action = New-ScheduledTaskAction -Execute 'C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe' -Argument ('-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass -File "{0}"' -f $script)
$trigger = New-ScheduledTaskTrigger -Daily -At 2:30AM
$principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit (New-TimeSpan -Minutes 30) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 5) -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName 'TelegramTranslateBotGitHubBackup' -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Description 'Encrypted daily GitHub backup for Telegram Translate Bot.' -Force | Out-Null
Write-Output 'Task TelegramTranslateBotGitHubBackup installed.'
