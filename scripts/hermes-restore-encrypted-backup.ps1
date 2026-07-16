param(
    [Parameter(Mandatory = $true)]
    [string]$ArchivePath,
    [string]$OutputPath = "$env:LOCALAPPDATA\HermesEncryptedBackup\restore\$(Get-Date -Format 'yyyyMMdd-HHmmss')",
    [string]$KeyPath = "$env:LOCALAPPDATA\HermesEncryptedBackup\backup.key"
)

$ErrorActionPreference = "Stop"
function Get-BackupKey {
    if (-not (Test-Path -LiteralPath $KeyPath)) { throw "Encryption key was not found: $KeyPath" }
    $bytes = [Convert]::FromBase64String((Get-Content -LiteralPath $KeyPath -Raw).Trim())
    if ($bytes.Length -lt 32) { throw "Backup key is too short: $KeyPath" }
    return $bytes
}
function Join-BackupParts {
    param([string[]]$Parts, [string]$Target)
    $output = [System.IO.File]::Create($Target)
    try { foreach ($part in $Parts) { $input = [System.IO.File]::OpenRead($part); try { $input.CopyTo($output) } finally { $input.Dispose() } } }
    finally { $output.Dispose() }
}
function Resolve-EncryptedArchive {
    param([string]$Path)
    $item = Get-Item -LiteralPath $Path
    if ($item.PSIsContainer) {
        $manifest = Get-ChildItem -LiteralPath $item.FullName -Filter "*.manifest.json" -File | Sort-Object LastWriteTime -Descending | Select-Object -First 1
        if (-not $manifest) { throw "No backup manifest found in $($item.FullName)" }
        $data = Get-Content -LiteralPath $manifest.FullName -Raw | ConvertFrom-Json
        $parts = @($data.parts | ForEach-Object { Join-Path $item.FullName $_ })
        if ($parts.Count -eq 1) { return $parts[0] }
        $combined = Join-Path $env:TEMP ("hermes-restore-" + [Guid]::NewGuid().ToString() + ".zip.aes")
        Join-BackupParts -Parts $parts -Target $combined
        return $combined
    }
    if ($item.Name -match "\.part001$") {
        $base = $item.FullName -replace "\.part001$", ""
        $parts = Get-ChildItem -LiteralPath (Split-Path -Parent $base) -Filter ((Split-Path -Leaf $base) + ".part*") -File | Sort-Object Name | Select-Object -ExpandProperty FullName
        $combined = Join-Path $env:TEMP ("hermes-restore-" + [Guid]::NewGuid().ToString() + ".zip.aes")
        Join-BackupParts -Parts $parts -Target $combined
        return $combined
    }
    return $item.FullName
}
function Unprotect-FileAes {
    param([string]$InputPath, [string]$OutputPath, [byte[]]$MasterKey)
    $all = [System.IO.File]::ReadAllBytes($InputPath)
    $magic = [System.Text.Encoding]::ASCII.GetBytes("HERMESBK1")
    $minLength = $magic.Length + 16 + 16 + 32
    if ($all.Length -le $minLength) { throw "Archive is too small or damaged." }
    for ($i = 0; $i -lt $magic.Length; $i++) { if ($all[$i] -ne $magic[$i]) { throw "Archive format is not recognized." } }
    $salt = New-Object byte[] 16; $iv = New-Object byte[] 16
    [Array]::Copy($all, $magic.Length, $salt, 0, 16)
    [Array]::Copy($all, $magic.Length + 16, $iv, 0, 16)
    $cipherLength = $all.Length - $magic.Length - 16 - 16 - 32
    $cipher = New-Object byte[] $cipherLength
    [Array]::Copy($all, $magic.Length + 32, $cipher, 0, $cipherLength)
    $providedMac = New-Object byte[] 32
    [Array]::Copy($all, $all.Length - 32, $providedMac, 0, 32)
    $authData = New-Object byte[] ($all.Length - 32)
    [Array]::Copy($all, $authData, $authData.Length)
    $kdf = [System.Security.Cryptography.Rfc2898DeriveBytes]::new($MasterKey, $salt, 200000)
    $encKey = $kdf.GetBytes(32); $macKey = $kdf.GetBytes(32); $kdf.Dispose()
    $hmac = [System.Security.Cryptography.HMACSHA256]::new($macKey)
    $expectedMac = $hmac.ComputeHash($authData); $hmac.Dispose()
    $macMatches = $true
    for ($i = 0; $i -lt $expectedMac.Length; $i++) { $macMatches = $macMatches -band ($expectedMac[$i] -eq $providedMac[$i]) }
    if (-not $macMatches) { throw "Archive integrity check failed." }
    $aes = [System.Security.Cryptography.Aes]::Create()
    $aes.Mode = [System.Security.Cryptography.CipherMode]::CBC
    $aes.Padding = [System.Security.Cryptography.PaddingMode]::PKCS7
    $aes.KeySize = 256; $aes.Key = $encKey; $aes.IV = $iv
    $decryptor = $aes.CreateDecryptor()
    $plain = $decryptor.TransformFinalBlock($cipher, 0, $cipher.Length)
    $decryptor.Dispose(); $aes.Dispose()
    [System.IO.File]::WriteAllBytes($OutputPath, $plain)
}

$CryptoHelperPath = Join-Path (Split-Path -Parent $MyInvocation.MyCommand.Path) 'hermes-backup-crypto.ps1'
if (-not (Test-Path -LiteralPath $CryptoHelperPath)) { throw "Missing crypto helper: $CryptoHelperPath" }
. $CryptoHelperPath

$encrypted = Resolve-EncryptedArchive -Path $ArchivePath
$zipPath = Join-Path $env:TEMP ("hermes-restore-" + [Guid]::NewGuid().ToString() + ".zip")
try {
    Unprotect-FileAes -InputPath $encrypted -OutputPath $zipPath -MasterKey (Get-BackupKey)
    New-Item -ItemType Directory -Force -Path $OutputPath | Out-Null
    Expand-Archive -LiteralPath $zipPath -DestinationPath $OutputPath -Force
    Write-Output "Restored encrypted Hermes backup to: $OutputPath"
}
finally {
    if (Test-Path -LiteralPath $zipPath) { Remove-Item -LiteralPath $zipPath -Force }
    if ($encrypted -like "$env:TEMP\hermes-restore-*.zip.aes" -and (Test-Path -LiteralPath $encrypted)) { Remove-Item -LiteralPath $encrypted -Force }
}
