param(
    [string]$AppPath = 'C:\Users\user\Projects\HermesNext\app',
    [string]$HomePath = 'C:\Users\user\AppData\Local\HermesNext\home',
    [string]$WorkspacePath = "H:\Мой диск\Все про меня\07_Hermes_Next"
)

$ErrorActionPreference = 'Stop'

$hermes = Join-Path $AppPath '.venv\Scripts\hermes.exe'
if (-not (Test-Path -LiteralPath $hermes)) {
    throw "Hermes executable not found: $hermes"
}

$workspaceReady = $false
for ($attempt = 1; $attempt -le 60; $attempt++) {
    if (Test-Path -LiteralPath $WorkspacePath) {
        $workspaceReady = $true
        break
    }
    Start-Sleep -Seconds 5
}

if (-not $workspaceReady) {
    throw "Hermes workspace is unavailable after 5 minutes: $WorkspacePath"
}

$env:HERMES_HOME = $HomePath

# The Windows console-script launcher can reach platform discovery before the
# profile dotenv has populated the child environment. Load the Telegram token
# explicitly at the service boundary so a valid profile never starts as an
# unconfigured bot. The value is kept in-process and is never printed.
$envPath = Join-Path $HomePath '.env'
$tokenLine = Get-Content -LiteralPath $envPath -ErrorAction Stop |
    Where-Object { $_ -match '^\s*TELEGRAM_BOT_TOKEN\s*=' } |
    Select-Object -First 1
if (-not $tokenLine) {
    throw "TELEGRAM_BOT_TOKEN is missing from $envPath"
}
    $telegramToken = ($tokenLine -split "=", 2)[1].Trim().Trim([char]34).Trim([char]39)
if ([string]::IsNullOrWhiteSpace($telegramToken)) {
    throw "TELEGRAM_BOT_TOKEN is empty in $envPath"
}
$env:TELEGRAM_BOT_TOKEN = $telegramToken

Set-Location -LiteralPath $WorkspacePath
& $hermes gateway run
exit $LASTEXITCODE
