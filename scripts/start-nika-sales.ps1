[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'

$hermesHome = 'C:\Users\user\AppData\Local\hermes'
$repo = Join-Path $hermesHome 'hermes-agent'
$pythonw = 'C:\Users\user\AppData\Roaming\uv\python\cpython-3.11-windows-x86_64-none\pythonw.exe'

if (-not (Test-Path -LiteralPath $pythonw)) {
    throw "Hermes Python runtime was not found: $pythonw"
}

# Avoid a duplicate when the task is retried after a slow Windows logon.
$existing = Get-CimInstance Win32_Process | Where-Object {
    $_.CommandLine -match '--profile\s+nika-sales\s+gateway\s+run'
}
if ($existing) {
    exit 0
}

$env:HERMES_HOME = $hermesHome
$env:PYTHONIOENCODING = 'utf-8'
$env:HERMES_GATEWAY_DETACHED = '1'
$env:VIRTUAL_ENV = Join-Path $repo 'venv'
$env:PYTHONPATH = "$repo;$repo\venv\Lib\site-packages"

Start-Process -FilePath $pythonw -WorkingDirectory $repo -WindowStyle Hidden `
    -ArgumentList @('-m', 'hermes_cli.main', '--profile', 'nika-sales', 'gateway', 'run', '--replace')
