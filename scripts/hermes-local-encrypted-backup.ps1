param(
    [string]$DestinationRoot = "$env:LOCALAPPDATA\HermesRecoveryBackups",
    [string]$KeyPath = "$env:LOCALAPPDATA\HermesEncryptedBackup\backup.key",
    [int]$RetentionDays = 30,
    [string]$ExtraPaths = $env:HERMES_BACKUP_EXTRA_PATHS,
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"
$ScriptRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$ProjectRoot = Split-Path -Parent $ScriptRoot
$StateRoot = Join-Path $env:LOCALAPPDATA "HermesEncryptedBackup"
$WorkRoot = Join-Path $StateRoot "local-work"
$LogRoot = Join-Path $StateRoot "logs"
$LogPath = Join-Path $LogRoot "local-backup.log"
$Stamp = Get-Date -Format "yyyyMMdd-HHmmss"
New-Item -ItemType Directory -Force -Path $StateRoot, $WorkRoot, $LogRoot | Out-Null

function Write-BackupLog {
    param([string]$Message)
    $line = "[{0}] {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $Message
    Write-Host $line
    Add-Content -LiteralPath $LogPath -Value $line -Encoding UTF8
}

function Initialize-BackupKey {
    if (Test-Path -LiteralPath $KeyPath) { return }
    $keyDir = Split-Path -Parent $KeyPath
    New-Item -ItemType Directory -Force -Path $keyDir | Out-Null
    $bytes = New-Object byte[] 32
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    $rng.GetBytes($bytes); $rng.Dispose()
    [Convert]::ToBase64String($bytes) | Set-Content -LiteralPath $KeyPath -NoNewline -Encoding ASCII
    $aclUser = if ($env:USERDOMAIN) { "$($env:USERDOMAIN)\$($env:USERNAME):(F)" } else { "$($env:USERNAME):(F)" }
    & icacls $KeyPath /inheritance:r /grant:r $aclUser "SYSTEM:(F)" | Out-Null
    Write-BackupLog "Created local encryption key at $KeyPath"
}

function Get-BackupKey {
    Initialize-BackupKey
    $bytes = [Convert]::FromBase64String((Get-Content -LiteralPath $KeyPath -Raw).Trim())
    if ($bytes.Length -lt 32) { throw "Backup key is too short: $KeyPath" }
    return $bytes
}

function Clear-Directory {
    param([string]$Path)
    if (Test-Path -LiteralPath $Path) { Remove-Item -LiteralPath $Path -Recurse -Force }
    New-Item -ItemType Directory -Force -Path $Path | Out-Null
}

function Copy-SourceTree {
    param([string]$Source, [string]$Target)
    if (-not (Test-Path -LiteralPath $Source)) {
        Write-BackupLog "Skip missing source: $Source"
        return @{ source = $Source; status = "missing" }
    }
    New-Item -ItemType Directory -Force -Path $Target | Out-Null
    if ($DryRun) {
        Write-BackupLog "DRY RUN: would copy $Source -> $Target"
        return @{ source = $Source; status = "dry-run" }
    }
    $excludeDirs = @(".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".next", "build", "dist", "release", "win-unpacked", "cache", "logs", "tmp", "temp", "HermesEncryptedBackup")
    $excludeFiles = @("*.pyc", "*.pyo", "*.tmp", "*.log", "*.tgz")
    & robocopy $Source $Target /MIR /FFT /Z /XA:H /R:2 /W:3 /XD $excludeDirs /XF $excludeFiles | Out-Null
    if ($LASTEXITCODE -gt 7) { throw "robocopy failed for $Source with exit code $LASTEXITCODE" }
    return @{ source = $Source; status = "copied" }
}

function Protect-FileAes {
    param([string]$InputPath, [string]$OutputPath, [byte[]]$MasterKey)
    $plain = [System.IO.File]::ReadAllBytes($InputPath)
    $salt = New-Object byte[] 16; $iv = New-Object byte[] 16
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    $rng.GetBytes($salt); $rng.GetBytes($iv); $rng.Dispose()
    $kdf = [System.Security.Cryptography.Rfc2898DeriveBytes]::new($MasterKey, $salt, 200000)
    $encKey = $kdf.GetBytes(32); $macKey = $kdf.GetBytes(32); $kdf.Dispose()
    $aes = [System.Security.Cryptography.Aes]::Create()
    $aes.Mode = [System.Security.Cryptography.CipherMode]::CBC
    $aes.Padding = [System.Security.Cryptography.PaddingMode]::PKCS7
    $aes.KeySize = 256; $aes.Key = $encKey; $aes.IV = $iv
    $encryptor = $aes.CreateEncryptor()
    $cipher = $encryptor.TransformFinalBlock($plain, 0, $plain.Length)
    $encryptor.Dispose(); $aes.Dispose()
    $magic = [System.Text.Encoding]::ASCII.GetBytes("HERMESBK1")
    $authData = New-Object byte[] ($magic.Length + $salt.Length + $iv.Length + $cipher.Length)
    [Array]::Copy($magic, 0, $authData, 0, $magic.Length)
    [Array]::Copy($salt, 0, $authData, $magic.Length, $salt.Length)
    [Array]::Copy($iv, 0, $authData, $magic.Length + $salt.Length, $iv.Length)
    [Array]::Copy($cipher, 0, $authData, $magic.Length + $salt.Length + $iv.Length, $cipher.Length)
    $hmac = [System.Security.Cryptography.HMACSHA256]::new($macKey)
    $mac = $hmac.ComputeHash($authData); $hmac.Dispose()
    $final = New-Object byte[] ($authData.Length + $mac.Length)
    [Array]::Copy($authData, 0, $final, 0, $authData.Length)
    [Array]::Copy($mac, 0, $final, $authData.Length, $mac.Length)
    [System.IO.File]::WriteAllBytes($OutputPath, $final)
}

$CryptoHelperPath = Join-Path $ScriptRoot 'hermes-backup-crypto.ps1'
if (-not (Test-Path -LiteralPath $CryptoHelperPath)) { throw "Missing crypto helper: $CryptoHelperPath" }
. $CryptoHelperPath

$createdNew = $false
$backupMutex = [System.Threading.Mutex]::new($true, "Global\HermesLocalEncryptedBackup-$env:USERNAME", [ref]$createdNew)
if (-not $createdNew) {
    Write-BackupLog "Skipped: another local encrypted backup is already running."
    $backupMutex.Dispose()
    exit 0
}

try {
    Write-BackupLog "Starting local encrypted Hermes backup to $DestinationRoot."
    $payloadRoot = Join-Path $WorkRoot "payload"
    Clear-Directory -Path $payloadRoot
    $sources = @(
        (Copy-SourceTree -Source $ProjectRoot -Target (Join-Path $payloadRoot "hermes-project")),
        (Copy-SourceTree -Source (Join-Path $env:LOCALAPPDATA "hermes") -Target (Join-Path $payloadRoot "hermes-runtime")),
        (Copy-SourceTree -Source (Join-Path $env:USERPROFILE ".hermes") -Target (Join-Path $payloadRoot "hermes-home")),
        (Copy-SourceTree -Source (Join-Path $env:USERPROFILE ".codex\skills") -Target (Join-Path $payloadRoot "codex-skills")),
        (Copy-SourceTree -Source (Join-Path $env:USERPROFILE ".codex\plugins") -Target (Join-Path $payloadRoot "codex-plugins"))
    )
    if ($ExtraPaths) {
        foreach ($item in ($ExtraPaths -split ";")) {
            $path = $item.Trim(); if (-not $path) { continue }
            $safeName = ($path -replace "[:\\\/\s]+", "_").Trim("_")
            $sources += Copy-SourceTree -Source $path -Target (Join-Path $payloadRoot ("extra\" + $safeName))
        }
    }
    if ($DryRun) { Write-BackupLog "DRY RUN complete before archive creation."; exit 0 }
    New-Item -ItemType Directory -Force -Path $DestinationRoot | Out-Null
    $manifest = [ordered]@{ generated_at = (Get-Date).ToString("o"); machine = $env:COMPUTERNAME; sources = $sources; note = "Encrypted local recovery archive." }
    $manifest | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $payloadRoot "backup-manifest.json") -Encoding UTF8
    $zipPath = Join-Path $WorkRoot "hermes-local-$Stamp.zip"
    $encryptedPath = Join-Path $DestinationRoot "hermes-local-$Stamp.zip.aes"
    New-HermesZipArchive -SourceRoot $payloadRoot -DestinationPath $zipPath
    Protect-FileAes -InputPath $zipPath -OutputPath $encryptedPath -MasterKey (Get-BackupKey)
    Remove-Item -LiteralPath $zipPath -Force
    Get-ChildItem -LiteralPath $DestinationRoot -File -Filter "hermes-local-*.zip.aes" | Where-Object { $_.LastWriteTime -lt (Get-Date).AddDays(-$RetentionDays) } | Remove-Item -Force
    Write-BackupLog "Local encrypted Hermes backup completed: $encryptedPath"
}
catch {
    Write-BackupLog ("ERROR: " + $_.Exception.Message)
    exit 1
}
finally {
    if ($backupMutex) {
        $backupMutex.ReleaseMutex()
        $backupMutex.Dispose()
    }
}
