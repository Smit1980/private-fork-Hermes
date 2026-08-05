[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
$repo = 'C:\Users\user\Projects\HermesNext\app'
$control = 'C:\Users\user\Projects\HermesNext\control'
$hermesHome = 'C:\Users\user\AppData\Local\HermesNext\home'
$logs = Join-Path $hermesHome 'logs'
$logPath = Join-Path $logs "auto-update-$(Get-Date -Format 'yyyy-MM-dd').log"
$gatewayTasks = @('Hermes Next Gateway', 'Hermes Next Researcher Gateway')
$toolPaths = @('C:\Users\user\AppData\Local\hermes\bin', 'C:\Users\user\AppData\Local\hermes\node', 'C:\Users\user\AppData\Local\hermes\git\cmd')
$env:PATH = (($toolPaths + @($env:PATH)) -join ';')
$uv = (Get-Command uv -ErrorAction Stop).Source
$python = Join-Path $repo '.venv\Scripts\python.exe'
$hermes = Join-Path $repo '.venv\Scripts\hermes.exe'
$desktop = Join-Path $repo 'apps\desktop'
$oldHead = $null
$merged = $false
$tasksStopped = $false
$desktopWasRunning = $false

New-Item -ItemType Directory -Force -Path $logs | Out-Null
$env:HERMES_HOME = $hermesHome

function Write-UpdateLog([string]$Message) {
    Add-Content -LiteralPath $logPath -Encoding UTF8 -Value "[$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')] $Message"
}

function Send-UpdateNotice([string]$Message) {
    try {
        $tokenLine = Get-Content -LiteralPath (Join-Path $hermesHome '.env') -Encoding UTF8 |
            Where-Object { $_ -match '^\s*TELEGRAM_BOT_TOKEN\s*=' } |
            Select-Object -First 1
        if (-not $tokenLine) { return }
        $token = ($tokenLine -split '=', 2)[1].Trim().Trim('"').Trim("'")
        $payload = @{ chat_id = '803705194'; text = $Message } | ConvertTo-Json -Compress
        Invoke-RestMethod -Uri "https://api.telegram.org/bot$token/sendMessage" -Method Post -ContentType 'application/json; charset=utf-8' -Body $payload | Out-Null
    } catch {
        Write-UpdateLog "Telegram notice failed: $($_.Exception.Message)"
    }
}

function Stop-HermesGateways {
    foreach ($taskName in $gatewayTasks) {
        $task = Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
        if ($task -and $task.State -eq 'Running') {
            Stop-ScheduledTask -TaskName $taskName
        }
    }
    Start-Sleep -Seconds 4
}

function Start-HermesGateways {
    foreach ($taskName in $gatewayTasks) {
        if (Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue) {
            Start-ScheduledTask -TaskName $taskName
        }
    }
    Start-Sleep -Seconds 10
    foreach ($taskName in $gatewayTasks) {
        $task = Get-ScheduledTask -TaskName $taskName -ErrorAction Stop
        if ($task.State -ne 'Running') {
            throw "$taskName did not reach Running state (state: $($task.State))."
        }
    }
}

function Stop-HermesDesktop {
    $desktopProcesses = Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
        Where-Object {
            $_.CommandLine -and $_.CommandLine -like "*$repo*" -and
            ($_.Name -in @('electron.exe', 'node.exe', 'cmd.exe'))
        }
    if (-not $desktopProcesses) { return $false }
    foreach ($process in $desktopProcesses | Sort-Object ProcessId -Descending) {
        Stop-Process -Id $process.ProcessId -Force -ErrorAction SilentlyContinue
    }
    Start-Sleep -Seconds 3
    return $true
}

function Start-HermesDesktop {
    $npm = (Get-Command npm.cmd -ErrorAction Stop).Source
    Start-Process -FilePath $npm -ArgumentList @('--prefix', $desktop, 'start') `
        -WorkingDirectory $repo -WindowStyle Hidden | Out-Null
}

function Sync-And-Verify {
    & $uv sync --project $repo --locked
    if ($LASTEXITCODE -ne 0) { throw 'uv sync failed.' }
    & $uv pip install --python $python openai-whisper
    if ($LASTEXITCODE -ne 0) { throw 'Local Whisper restore failed.' }
    & npm ci --prefix $repo --no-fund --no-audit --progress=false
    if ($LASTEXITCODE -ne 0) { throw 'npm ci failed.' }
    & $uv run --project $repo --with pytest --with pytest-asyncio pytest -q `
        (Join-Path $repo 'tests\gateway\test_delivery_ledger.py') `
        (Join-Path $repo 'tests\gateway\test_telegram_business.py') `
        (Join-Path $repo 'tests\tools\test_web_extract_availability.py')
    if ($LASTEXITCODE -ne 0) { throw 'Critical Python tests failed.' }
    & npm --prefix $desktop run typecheck
    if ($LASTEXITCODE -ne 0) { throw 'Desktop typecheck failed.' }
    & npm --prefix $desktop run build
    if ($LASTEXITCODE -ne 0) { throw 'Desktop build failed.' }
    & $hermes config check
    if ($LASTEXITCODE -ne 0) { throw 'Hermes config check failed.' }
}

try {
    Write-UpdateLog 'Daily update started.'
    $dirty = (& git -C $repo status --porcelain | Out-String).Trim()
    if ($dirty) {
        Write-UpdateLog 'Skipped: application worktree has uncommitted changes.'
        Send-UpdateNotice "Hermes auto-update skipped because the application worktree has uncommitted changes. The working version is unchanged."
        exit 0
    }

    & powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $control 'scripts\backup-control.ps1')
    if ($LASTEXITCODE -ne 0) { throw 'Control backup failed.' }

    & git -C $repo fetch origin main
    if ($LASTEXITCODE -ne 0) { throw 'git fetch failed.' }
    $oldHead = (& git -C $repo rev-parse HEAD).Trim()
    $upstreamHead = (& git -C $repo rev-parse origin/main).Trim()
    & git -C $repo merge-base --is-ancestor origin/main HEAD
    $isUpstreamAlreadyIncluded = $LASTEXITCODE -eq 0
    if ($oldHead -eq $upstreamHead -or $isUpstreamAlreadyIncluded) {
        Write-UpdateLog "No update available. Current: $oldHead"
        exit 0
    }

    $checkpoint = "codex/auto-update-backup-$(Get-Date -Format 'yyyyMMdd-HHmmss')"
    & git -C $repo branch $checkpoint $oldHead
    if ($LASTEXITCODE -ne 0) { throw 'Could not create the pre-update checkpoint branch.' }

    & git -C $repo merge --no-edit origin/main
    if ($LASTEXITCODE -ne 0) {
        & git -C $repo merge --abort 2>$null
        Write-UpdateLog "Merge conflict. Preserved $oldHead as $checkpoint."
        Send-UpdateNotice "Hermes auto-update was postponed because upstream conflicts with local extensions. The working version is unchanged."
        exit 0
    }
    $merged = $true

    Stop-HermesGateways
    $tasksStopped = $true
    $desktopWasRunning = Stop-HermesDesktop
    Sync-And-Verify
    Start-HermesGateways
    $tasksStopped = $false
    if ($desktopWasRunning) { Start-HermesDesktop }

    $newHead = (& git -C $repo rev-parse HEAD).Trim()
    Write-UpdateLog "Update completed: $oldHead -> $newHead"
    Send-UpdateNotice "Hermes was updated and verified automatically. Telegram gateways are running again."
} catch {
    $failure = $_.Exception.Message
    Write-UpdateLog "ERROR: $failure"
    if ($merged -and $oldHead) {
        & git -C $repo reset --hard $oldHead
        try {
            Stop-HermesGateways
            $tasksStopped = $true
            & $uv sync --project $repo --locked
            & $uv pip install --python $python openai-whisper
            & npm ci --prefix $repo --no-fund --no-audit --progress=false
            & npm --prefix $desktop run build
            Start-HermesGateways
            $tasksStopped = $false
            if ($desktopWasRunning) { Start-HermesDesktop }
            Write-UpdateLog "Rollback completed to $oldHead"
        } catch {
            Write-UpdateLog "ROLLBACK ERROR: $($_.Exception.Message)"
        }
    } elseif ($tasksStopped) {
        try { Start-HermesGateways } catch { Write-UpdateLog "RESTART ERROR: $($_.Exception.Message)" }
    }
    Send-UpdateNotice "Hermes update was not installed because verification failed. The updater attempted to restore the previous working version; details are in the log."
    exit 1
}
