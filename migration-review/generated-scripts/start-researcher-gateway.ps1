param(
    [string]$AppPath = 'C:\Users\user\Projects\HermesNext\app',
    [string]$HomePath = 'C:\Users\user\AppData\Local\HermesNext\home\profiles\researcher',
    [string]$WorkspacePath = 'H:\Мой диск\Все про меня\07_Hermes_Next\researcher'
)

$ErrorActionPreference = 'Stop'

$hermes = Join-Path $AppPath '.venv\Scripts\hermes.exe'
if (-not (Test-Path -LiteralPath $hermes)) {
    throw "Hermes executable not found: $hermes"
}

for ($attempt = 1; $attempt -le 60; $attempt++) {
    if (Test-Path -LiteralPath $WorkspacePath) {
        $env:HERMES_HOME = $HomePath
        Set-Location -LiteralPath $WorkspacePath
        & $hermes gateway run
        exit $LASTEXITCODE
    }
    Start-Sleep -Seconds 5
}

throw "Researcher workspace is unavailable after 5 minutes: $WorkspacePath"
