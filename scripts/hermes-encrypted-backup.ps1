param(
    [string]$BackupRepoUrl = "https://github.com/Smit1980/Hermes---07-07-2026.git",
    [string]$BackupRoot = "$env:LOCALAPPDATA\HermesEncryptedBackup\repo",
    [string]$Branch = "main",
    [string]$KeyPath = "$env:LOCALAPPDATA\HermesEncryptedBackup\backup.key",
    [int]$RetentionDays = 30,
    [int64]$MaxPartBytes = 95MB,
    [string]$ExtraPaths = $env:HERMES_BACKUP_EXTRA_PATHS,
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"

$ScriptRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$ProjectRoot = Split-Path -Parent $ScriptRoot
$StateRoot = Join-Path $env:LOCALAPPDATA "HermesEncryptedBackup"
$WorkRoot = Join-Path $StateRoot "work"
$LogRoot = Join-Path $StateRoot "logs"
$LogPath = Join-Path $LogRoot "backup.log"
$Stamp = Get-Date -Format "yyyyMMdd-HHmmss"
$ArchiveBaseName = "hermes-backup-$Stamp"

New-Item -ItemType Directory -Force -Path $StateRoot, $WorkRoot, $LogRoot | Out-Null

function Write-BackupLog {
    param([string]$Message)
    $line = "[{0}] {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $Message
    Write-Host $line
    Add-Content -LiteralPath $LogPath -Value $line -Encoding UTF8
}

function Invoke-Git {
    param([string[]]$Arguments, [switch]$AllowFailure)
    & git @Arguments
    $code = $LASTEXITCODE
    if ($code -ne 0 -and -not $AllowFailure) {
        throw "git $($Arguments -join ' ') failed with exit code $code"
    }
    return $code
}

function Initialize-BackupKey {
    if (Test-Path -LiteralPath $KeyPath) {
        return
    }

    $keyDir = Split-Path -Parent $KeyPath
    New-Item -ItemType Directory -Force -Path $keyDir | Out-Null

    $bytes = New-Object byte[] 32
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    $rng.GetBytes($bytes)
    $rng.Dispose()

    [Convert]::ToBase64String($bytes) | Set-Content -LiteralPath $KeyPath -NoNewline -Encoding ASCII
    $aclUser = if ($env:USERDOMAIN) { "$($env:USERDOMAIN)\$($env:USERNAME):(F)" } else { "$($env:USERNAME):(F)" }
    & icacls $KeyPath /inheritance:r /grant:r $aclUser "SYSTEM:(F)" | Out-Null
    Write-BackupLog "Created local encryption key at $KeyPath"
}

function Get-BackupKey {
    Initialize-BackupKey
    $raw = (Get-Content -LiteralPath $KeyPath -Raw).Trim()
    $bytes = [Convert]::FromBase64String($raw)
    if ($bytes.Length -lt 32) {
        throw "Backup key is too short: $KeyPath"
    }
    return $bytes
}

function Clear-Directory {
    param([string]$Path)
    if (Test-Path -LiteralPath $Path) {
        Remove-Item -LiteralPath $Path -Recurse -Force
    }
    New-Item -ItemType Directory -Force -Path $Path | Out-Null
}

function Copy-SourceTree {
    param([string]$Source, [string]$Target)

    if (-not (Test-Path -LiteralPath $Source)) {
        Write-BackupLog "Skip missing source: $Source"
        return @{ source = $Source; target = $Target; status = "missing" }
    }

    New-Item -ItemType Directory -Force -Path $Target | Out-Null

    $excludeDirs = @(
        ".git", ".venv", "venv", "node_modules", "__pycache__",
        ".pytest_cache", ".mypy_cache", ".ruff_cache", ".next",
        "build", "dist", "release", "win-unpacked", "cache", "logs",
        "tmp", "temp", "HermesEncryptedBackup"
    )
    $excludeFiles = @("*.pyc", "*.pyo", "*.tmp", "*.log", "*.tgz")

    if ($DryRun) {
        Write-BackupLog "DRY RUN: would copy $Source -> $Target"
        return @{ source = $Source; target = $Target; status = "dry-run" }
    }

    & robocopy $Source $Target /MIR /FFT /Z /XA:H /R:2 /W:3 /XD $excludeDirs /XF $excludeFiles | Out-Null
    $code = $LASTEXITCODE
    if ($code -gt 7) {
        throw "robocopy failed for $Source with exit code $code"
    }

    return @{ source = $Source; target = $Target; status = "copied"; robocopy_exit = $code }
}

function Protect-FileAes {
    param([string]$InputPath, [string]$OutputPath, [byte[]]$MasterKey)

    $plain = [System.IO.File]::ReadAllBytes($InputPath)
    $salt = New-Object byte[] 16
    $iv = New-Object byte[] 16
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    $rng.GetBytes($salt)
    $rng.GetBytes($iv)
    $rng.Dispose()

    $kdf = [System.Security.Cryptography.Rfc2898DeriveBytes]::new($MasterKey, $salt, 200000)
    $encKey = $kdf.GetBytes(32)
    $macKey = $kdf.GetBytes(32)
    $kdf.Dispose()

    $aes = [System.Security.Cryptography.Aes]::Create()
    $aes.Mode = [System.Security.Cryptography.CipherMode]::CBC
    $aes.Padding = [System.Security.Cryptography.PaddingMode]::PKCS7
    $aes.KeySize = 256
    $aes.Key = $encKey
    $aes.IV = $iv
    $encryptor = $aes.CreateEncryptor()
    $cipher = $encryptor.TransformFinalBlock($plain, 0, $plain.Length)
    $encryptor.Dispose()
    $aes.Dispose()

    $magic = [System.Text.Encoding]::ASCII.GetBytes("HERMESBK1")
    $authData = New-Object byte[] ($magic.Length + $salt.Length + $iv.Length + $cipher.Length)
    [Array]::Copy($magic, 0, $authData, 0, $magic.Length)
    [Array]::Copy($salt, 0, $authData, $magic.Length, $salt.Length)
    [Array]::Copy($iv, 0, $authData, $magic.Length + $salt.Length, $iv.Length)
    [Array]::Copy($cipher, 0, $authData, $magic.Length + $salt.Length + $iv.Length, $cipher.Length)

    $hmac = [System.Security.Cryptography.HMACSHA256]::new($macKey)
    $mac = $hmac.ComputeHash($authData)
    $hmac.Dispose()

    $final = New-Object byte[] ($authData.Length + $mac.Length)
    [Array]::Copy($authData, 0, $final, 0, $authData.Length)
    [Array]::Copy($mac, 0, $final, $authData.Length, $mac.Length)
    [System.IO.File]::WriteAllBytes($OutputPath, $final)
}

function Split-LargeFile {
    param([string]$Path, [int64]$PartBytes)

    $file = Get-Item -LiteralPath $Path
    if ($file.Length -le $PartBytes) {
        return @($Path)
    }

    $buffer = New-Object byte[] 1048576
    $parts = New-Object System.Collections.Generic.List[string]
    $input = [System.IO.File]::OpenRead($Path)
    try {
        $partIndex = 1
        while ($input.Position -lt $input.Length) {
            $partPath = "{0}.part{1:D3}" -f $Path, $partIndex
            $parts.Add($partPath)
            $output = [System.IO.File]::Create($partPath)
            try {
                $written = 0L
                while ($written -lt $PartBytes) {
                    $toRead = [Math]::Min($buffer.Length, $PartBytes - $written)
                    $read = $input.Read($buffer, 0, [int]$toRead)
                    if ($read -le 0) { break }
                    $output.Write($buffer, 0, $read)
                    $written += $read
                }
            }
            finally {
                $output.Dispose()
            }
            $partIndex += 1
        }
    }
    finally {
        $input.Dispose()
    }

    Remove-Item -LiteralPath $Path -Force
    return $parts.ToArray()
}

function Ensure-BackupRepo {
    if ($DryRun) {
        New-Item -ItemType Directory -Force -Path $BackupRoot | Out-Null
        Write-BackupLog "DRY RUN: skipping git clone/fetch/pull for $BackupRepoUrl"
        return
    }

    if (Test-Path -LiteralPath (Join-Path $BackupRoot ".git")) {
        Invoke-Git -Arguments @("-C", $BackupRoot, "remote", "set-url", "origin", $BackupRepoUrl) | Out-Null
        Invoke-Git -Arguments @("-C", $BackupRoot, "fetch", "origin", $Branch) -AllowFailure | Out-Null
        Invoke-Git -Arguments @("-C", $BackupRoot, "checkout", $Branch) -AllowFailure | Out-Null
        Invoke-Git -Arguments @("-C", $BackupRoot, "pull", "--ff-only", "origin", $Branch) -AllowFailure | Out-Null
        return
    }

    # Preserve an interrupted clone instead of failing every future backup.
    if (Test-Path -LiteralPath $BackupRoot) {
        $entries = Get-ChildItem -LiteralPath $BackupRoot -Force -ErrorAction SilentlyContinue
        if ($entries) {
            $quarantine = "$BackupRoot.incomplete-$Stamp"
            Move-Item -LiteralPath $BackupRoot -Destination $quarantine
            Write-BackupLog "Moved incomplete backup repository to $quarantine"
        }
    }

    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $BackupRoot) | Out-Null
    Invoke-Git -Arguments @("clone", $BackupRepoUrl, $BackupRoot) | Out-Null
    Invoke-Git -Arguments @("-C", $BackupRoot, "checkout", "-B", $Branch) | Out-Null
}

function Ensure-GitIdentity {
    $name = (& git -C $BackupRoot config user.name 2>$null)
    if (-not $name) {
        Invoke-Git -Arguments @("-C", $BackupRoot, "config", "user.name", "Hermes Backup") | Out-Null
    }

    $email = (& git -C $BackupRoot config user.email 2>$null)
    if (-not $email) {
        Invoke-Git -Arguments @("-C", $BackupRoot, "config", "user.email", "hermes-backup@local") | Out-Null
    }
}

$CryptoHelperPath = Join-Path $ScriptRoot 'hermes-backup-crypto.ps1'
if (-not (Test-Path -LiteralPath $CryptoHelperPath)) { throw "Missing crypto helper: $CryptoHelperPath" }
. $CryptoHelperPath

try {
    Write-BackupLog "Starting encrypted Hermes backup."
    Ensure-BackupRepo
    if (-not $DryRun) {
        Ensure-GitIdentity
    }

    $payloadRoot = Join-Path $WorkRoot "payload"
    $archiveRoot = Join-Path $BackupRoot "archives"
    Clear-Directory -Path $payloadRoot
    New-Item -ItemType Directory -Force -Path $archiveRoot | Out-Null

    $sources = New-Object System.Collections.Generic.List[object]
    $sources.Add((Copy-SourceTree -Source $ProjectRoot -Target (Join-Path $payloadRoot "hermes-project")))
    $sources.Add((Copy-SourceTree -Source (Join-Path $env:LOCALAPPDATA "hermes") -Target (Join-Path $payloadRoot "hermes-runtime")))
    $sources.Add((Copy-SourceTree -Source (Join-Path $env:USERPROFILE ".hermes") -Target (Join-Path $payloadRoot "hermes-home")))
    $sources.Add((Copy-SourceTree -Source (Join-Path $env:USERPROFILE ".codex\skills") -Target (Join-Path $payloadRoot "codex-skills")))
    $sources.Add((Copy-SourceTree -Source (Join-Path $env:USERPROFILE ".codex\plugins") -Target (Join-Path $payloadRoot "codex-plugins")))

    if ($ExtraPaths) {
        foreach ($item in ($ExtraPaths -split ";")) {
            $path = $item.Trim()
            if (-not $path) { continue }
            $safeName = ($path -replace "[:\\\/\s]+", "_").Trim("_")
            $sources.Add((Copy-SourceTree -Source $path -Target (Join-Path $payloadRoot ("extra\" + $safeName))))
        }
    }

    $manifest = [ordered]@{
        generated_at = (Get-Date).ToString("o")
        machine = $env:COMPUTERNAME
        user = $env:USERNAME
        backup_repo = $BackupRepoUrl
        sources = $sources.ToArray()
        note = "Archive is encrypted locally. Keep the local backup key outside GitHub."
    }
    $manifestPath = Join-Path $payloadRoot "backup-manifest.json"
    $manifest | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $manifestPath -Encoding UTF8

    $zipPath = Join-Path $WorkRoot "$ArchiveBaseName.zip"
    $encryptedPath = Join-Path $archiveRoot "$ArchiveBaseName.zip.aes"
    if (Test-Path -LiteralPath $zipPath) { Remove-Item -LiteralPath $zipPath -Force }

    if ($DryRun) {
        Write-BackupLog "DRY RUN complete before zip/encrypt/git push."
        exit 0
    }

    New-HermesZipArchive -SourceRoot $payloadRoot -DestinationPath $zipPath
    Protect-FileAes -InputPath $zipPath -OutputPath $encryptedPath -MasterKey (Get-BackupKey)
    Remove-Item -LiteralPath $zipPath -Force
    $parts = Split-LargeFile -Path $encryptedPath -PartBytes $MaxPartBytes

    $repoManifest = [ordered]@{
        generated_at = (Get-Date).ToString("o")
        archive = (Split-Path -Leaf $encryptedPath)
        parts = @($parts | ForEach-Object { Split-Path -Leaf $_ })
        key_hint = "Local key path on source machine: $KeyPath"
        restore = "Run scripts/hermes-restore-encrypted-backup.ps1 from the Hermes repo."
    }
    $repoManifest | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $archiveRoot "$ArchiveBaseName.manifest.json") -Encoding UTF8

    Get-ChildItem -LiteralPath $archiveRoot -File | Where-Object {
        $_.LastWriteTime -lt (Get-Date).AddDays(-$RetentionDays)
    } | Remove-Item -Force

    Invoke-Git -Arguments @("-C", $BackupRoot, "add", "-A") | Out-Null
    $diffCode = Invoke-Git -Arguments @("-C", $BackupRoot, "diff", "--cached", "--quiet") -AllowFailure
    if ($diffCode -eq 0) {
        Write-BackupLog "No backup changes to commit."
        exit 0
    }

    Invoke-Git -Arguments @("-C", $BackupRoot, "commit", "-m", "backup: encrypted Hermes snapshot $Stamp") | Out-Null
    Invoke-Git -Arguments @("-C", $BackupRoot, "push", "origin", $Branch) | Out-Null
    Write-BackupLog "Encrypted Hermes backup completed."
}
catch {
    Write-BackupLog ("ERROR: " + $_.Exception.Message)
    exit 1
}
