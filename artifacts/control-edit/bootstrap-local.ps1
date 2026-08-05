param(
    [string]$AppPath = 'C:\Users\user\Projects\HermesNext\app',
    [string]$HomePath = 'C:\Users\user\AppData\Local\HermesNext\home',
    [string]$WorkspacePath = 'H:\Мой диск\Все про меня\07_Hermes_Next'
)

$ErrorActionPreference = 'Stop'

$hermes = Join-Path $AppPath '.venv\Scripts\hermes.exe'
$python = Join-Path $AppPath '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $hermes)) {
    throw "Hermes executable not found: $hermes"
}
if (-not (Test-Path -LiteralPath $WorkspacePath)) {
    throw "Hermes workspace not found: $WorkspacePath"
}

$uvCommand = Get-Command uv -ErrorAction SilentlyContinue
if (-not $uvCommand) {
    throw 'uv is required to install the local Whisper dependency.'
}

& $uvCommand.Source pip install --python $python openai-whisper
if ($LASTEXITCODE -ne 0) {
    throw 'Failed to install the local Whisper dependency.'
}

New-Item -ItemType Directory -Path $HomePath -Force | Out-Null
$env:HERMES_HOME = $HomePath

$settings = [ordered]@{
    '_config_version'           = '33'
    'model.default'             = 'MiniMax-M3'
    'model.provider'            = 'minimax'
    'model.base_url'            = 'https://api.minimax.io/v1'
    'agent.max_turns'           = '80'
    'agent.api_max_retries'     = '1'
    'terminal.cwd'              = $WorkspacePath
    'max_concurrent_sessions'   = '4'
    'group_sessions_per_user'   = 'true'
    'streaming.enabled'         = 'true'
    'stt.enabled'               = 'true'
    'stt.echo_transcripts'      = 'true'
    'stt.provider'              = 'local-whisper'
    'stt.providers.local-whisper.type' = 'command'
    'stt.providers.local-whisper.command' = "$python $(Join-Path $PSScriptRoot 'local-whisper-stt.py') --input {input_path} --output {output_path} --model {model} --language {language}"
    'stt.providers.local-whisper.model' = 'small'
    'stt.providers.local-whisper.language' = 'ru'
    'stt.providers.local-whisper.format' = 'txt'
    'stt.providers.local-whisper.timeout_seconds' = '300'
}

foreach ($entry in $settings.GetEnumerator()) {
    & $hermes config set --force $entry.Key $entry.Value
    if ($LASTEXITCODE -ne 0) {
        throw "Failed to set Hermes config key: $($entry.Key)"
    }
}

$configPath = Join-Path $HomePath 'config.yaml'
$baselineHelper = Join-Path $PSScriptRoot 'set-baseline.py'
& $python $baselineHelper $configPath
if ($LASTEXITCODE -ne 0) {
    throw 'Failed to write the disabled toolset list.'
}

$envPath = Join-Path $HomePath '.env'
if (-not (Test-Path -LiteralPath $envPath)) {
    New-Item -ItemType File -Path $envPath | Out-Null
}

& $hermes config check
if ($LASTEXITCODE -ne 0) {
    throw 'Hermes config validation failed.'
}

Write-Output "Hermes Next home initialized: $HomePath"
Write-Output 'No Telegram token, OAuth credential, cron job, profile, MCP server, or fallback was imported.'
