[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'

$hermesHome = 'C:\Users\user\AppData\Local\hermes'
$repo = Join-Path $hermesHome 'hermes-agent'
$python = Join-Path $repo 'venv\Scripts\python.exe'
$logs = Join-Path $hermesHome 'logs'

if (-not (Test-Path -LiteralPath $python)) {
    throw "Hermes Python runtime was not found: $python"
}

New-Item -ItemType Directory -Force -Path $logs | Out-Null
$env:PATH = "$env:PATH;C:\Program Files\Git\cmd"
$output = (& $python -m hermes_cli.main update --check 2>&1 | Out-String).Trim()
$timestamp = Get-Date -Format 'yyyy-MM-dd HH:mm:ss'
$logPath = Join-Path $logs "update-check-$(Get-Date -Format 'yyyy-MM-dd').log"
[System.IO.File]::WriteAllText(
    $logPath,
    "[$timestamp]`r`n$output`r`n",
    [System.Text.UTF8Encoding]::new($false)
)

# The check command never installs anything. Notify only when it confirms an update.
if ($output -notmatch '(?im)^.*Update available') {
    exit 0
}

$tokenLine = Get-Content -LiteralPath (Join-Path $hermesHome '.env') |
    Where-Object { $_ -match '^\s*TELEGRAM_BOT_TOKEN\s*=' } |
    Select-Object -First 1
if (-not $tokenLine) {
    throw 'Telegram bot token is not configured.'
}

$token = ($tokenLine -split '=', 2)[1].Trim().Trim('"').Trim("'")
$message = "Доступно обновление Hermes.`n`n$output"
$payload = @{ chat_id = '803705194'; text = $message } | ConvertTo-Json -Compress
Invoke-RestMethod -Uri "https://api.telegram.org/bot$token/sendMessage" -Method Post `
    -ContentType 'application/json; charset=utf-8' -Body $payload | Out-Null
