param(
    [string]$ProjectRoot = (Split-Path -Parent $PSScriptRoot),
    [string]$Repository = 'Smit1980/telegram-translate-bot-private',
    [string]$Release = 'translator-bot-backups',
    [string]$RecipientFile = 'C:\Users\user\Documents\GitHub\Grant2026\keys\age-recipient.txt'
)

$ErrorActionPreference = 'Stop'
$logDir = Join-Path $ProjectRoot 'logs'
$logPath = Join-Path $logDir 'github-backup.log'
New-Item -ItemType Directory -Force -Path $logDir | Out-Null

function Write-BackupLog([string]$message) {
    Add-Content -LiteralPath $logPath -Value "$(Get-Date -Format o) $message" -Encoding utf8
}

function Invoke-Git([string[]]$Arguments) {
    & git @Arguments
    if ($LASTEXITCODE -ne 0) { throw "git failed: $($Arguments -join ' ')" }
}

try {
    if (-not (Test-Path -LiteralPath (Join-Path $ProjectRoot '.git'))) {
        throw "Git repository is not initialized: $ProjectRoot"
    }
    if (-not (Test-Path -LiteralPath $RecipientFile)) {
        throw "Age recipient file is missing: $RecipientFile"
    }

    Invoke-Git @('-C', $ProjectRoot, 'add', '--', '.')
    & git -C $ProjectRoot diff --cached --quiet
    if ($LASTEXITCODE -eq 1) {
        Invoke-Git @('-C', $ProjectRoot, 'commit', '-m', "backup: translator source $(Get-Date -Format yyyy-MM-dd)")
        Invoke-Git @('-C', $ProjectRoot, 'push', 'origin', 'main')
    } elseif ($LASTEXITCODE -gt 1) {
        throw 'Could not inspect staged source changes'
    }

    $tempRoot = Join-Path $env:TEMP ("translator-backup-" + [guid]::NewGuid().ToString('N'))
    $payload = Join-Path $tempRoot 'payload'
    New-Item -ItemType Directory -Force -Path $payload | Out-Null
    foreach ($name in @('.env', 'bot_users.json', 'bot_state.json')) {
        $source = Join-Path $ProjectRoot $name
        if (Test-Path -LiteralPath $source) {
            Copy-Item -LiteralPath $source -Destination (Join-Path $payload $name) -Force
        }
    }

    $stamp = Get-Date -Format 'yyyy-MM-dd_HHmmss'
    $archive = Join-Path $tempRoot ("daily_$stamp.zip")
    Compress-Archive -Path (Join-Path $payload '*') -DestinationPath $archive -CompressionLevel Optimal
    $encrypted = "$archive.age"
    $recipient = (Get-Content -LiteralPath $RecipientFile -Raw).Trim()
    & age -r $recipient -o $encrypted $archive
    if ($LASTEXITCODE -ne 0) { throw 'age encryption failed' }

    & gh release view $Release --repo $Repository 2>$null
    if ($LASTEXITCODE -ne 0) {
        & gh release create $Release --repo $Repository --title 'Encrypted Telegram translator backups'
        if ($LASTEXITCODE -ne 0) { throw 'Could not create GitHub backup release' }
    }
    & gh release upload $Release $encrypted --clobber --repo $Repository
    if ($LASTEXITCODE -ne 0) { throw 'Could not upload encrypted backup' }
    Write-BackupLog "Backup completed: $([IO.Path]::GetFileName($encrypted))"
} catch {
    Write-BackupLog "ERROR: $($_.Exception.Message)"
    throw
} finally {
    if ($tempRoot -and (Test-Path -LiteralPath $tempRoot)) {
        Remove-Item -LiteralPath $tempRoot -Recurse -Force
    }
}
