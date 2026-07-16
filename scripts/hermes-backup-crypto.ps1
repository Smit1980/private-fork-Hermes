function Read-Exactly {
    param([System.IO.Stream]$Stream, [byte[]]$Buffer)
    $offset = 0
    while ($offset -lt $Buffer.Length) {
        $read = $Stream.Read($Buffer, $offset, $Buffer.Length - $offset)
        if ($read -le 0) { throw "Unexpected end of encrypted archive." }
        $offset += $read
    }
}

function Test-ByteArrayEqual {
    param([byte[]]$Left, [byte[]]$Right)
    if ($Left.Length -ne $Right.Length) { return $false }
    $equal = $true
    for ($i = 0; $i -lt $Left.Length; $i++) { $equal = $equal -band ($Left[$i] -eq $Right[$i]) }
    return $equal
}

function Protect-FileAes {
    param([string]$InputPath, [string]$OutputPath, [byte[]]$MasterKey)
    $outputDirectory = Split-Path -Parent $OutputPath
    if ($outputDirectory) {
        New-Item -ItemType Directory -Force -Path $outputDirectory | Out-Null
    }
    $salt = New-Object byte[] 16; $iv = New-Object byte[] 16
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    $rng.GetBytes($salt); $rng.GetBytes($iv); $rng.Dispose()
    $kdf = [System.Security.Cryptography.Rfc2898DeriveBytes]::new($MasterKey, $salt, 200000)
    $encKey = $kdf.GetBytes(32); $macKey = $kdf.GetBytes(32); $kdf.Dispose()
    $cipherPath = "$OutputPath.cipher.tmp"
    $input = $null; $cipherOutput = $null; $crypto = $null; $aes = $null; $hmac = $null; $output = $null; $cipherInput = $null
    try {
        $aes = [System.Security.Cryptography.Aes]::Create()
        $aes.Mode = [System.Security.Cryptography.CipherMode]::CBC
        $aes.Padding = [System.Security.Cryptography.PaddingMode]::PKCS7
        $aes.KeySize = 256; $aes.Key = $encKey; $aes.IV = $iv
        $input = [System.IO.File]::OpenRead($InputPath)
        $cipherOutput = [System.IO.File]::Create($cipherPath)
        $crypto = [System.Security.Cryptography.CryptoStream]::new($cipherOutput, $aes.CreateEncryptor(), [System.Security.Cryptography.CryptoStreamMode]::Write)
        $buffer = New-Object byte[] 1048576
        while (($read = $input.Read($buffer, 0, $buffer.Length)) -gt 0) { $crypto.Write($buffer, 0, $read) }
        $crypto.FlushFinalBlock(); $crypto.Dispose(); $crypto = $null
        $cipherOutput.Dispose(); $cipherOutput = $null
        $input.Dispose(); $input = $null
        $headerMagic = [System.Text.Encoding]::ASCII.GetBytes("HERMESBK1")
        $header = New-Object byte[] ($headerMagic.Length + $salt.Length + $iv.Length)
        [Array]::Copy($headerMagic, 0, $header, 0, $headerMagic.Length)
        [Array]::Copy($salt, 0, $header, $headerMagic.Length, $salt.Length)
        [Array]::Copy($iv, 0, $header, $headerMagic.Length + $salt.Length, $iv.Length)
        $output = [System.IO.File]::Create($OutputPath)
        $hmac = [System.Security.Cryptography.HMACSHA256]::new($macKey)
        $output.Write($header, 0, $header.Length)
        $null = $hmac.TransformBlock($header, 0, $header.Length, $header, 0)
        $cipherInput = [System.IO.File]::OpenRead($cipherPath)
        while (($read = $cipherInput.Read($buffer, 0, $buffer.Length)) -gt 0) {
            $output.Write($buffer, 0, $read)
            $null = $hmac.TransformBlock($buffer, 0, $read, $buffer, 0)
        }
        $null = $hmac.TransformFinalBlock([byte[]]@(), 0, 0)
        $mac = $hmac.Hash
        $output.Write($mac, 0, $mac.Length)
    }
    finally {
        if ($crypto) { $crypto.Dispose() }
        if ($input) { $input.Dispose() }
        if ($cipherOutput) { $cipherOutput.Dispose() }
        if ($cipherInput) { $cipherInput.Dispose() }
        if ($output) { $output.Dispose() }
        if ($hmac) { $hmac.Dispose() }
        if ($aes) { $aes.Dispose() }
        if (Test-Path -LiteralPath $cipherPath) { Remove-Item -LiteralPath $cipherPath -Force }
    }
}

function Unprotect-FileAes {
    param([string]$InputPath, [string]$OutputPath, [byte[]]$MasterKey)
    $headerLength = 41; $macLength = 32
    $input = [System.IO.File]::OpenRead($InputPath)
    $cipherPath = "$OutputPath.cipher.tmp"
    $hmac = $null; $cipherOutput = $null
    try {
        if ($input.Length -le ($headerLength + $macLength)) { throw "Archive is too small or damaged." }
        $header = New-Object byte[] $headerLength
        Read-Exactly -Stream $input -Buffer $header
        $magic = [System.Text.Encoding]::ASCII.GetBytes("HERMESBK1")
        for ($i = 0; $i -lt $magic.Length; $i++) { if ($header[$i] -ne $magic[$i]) { throw "Archive format is not recognized." } }
        $salt = New-Object byte[] 16; $iv = New-Object byte[] 16
        [Array]::Copy($header, $magic.Length, $salt, 0, 16)
        [Array]::Copy($header, $magic.Length + 16, $iv, 0, 16)
        $cipherLength = $input.Length - $headerLength - $macLength
        $input.Position = $input.Length - $macLength
        $providedMac = New-Object byte[] $macLength
        Read-Exactly -Stream $input -Buffer $providedMac
        $kdf = [System.Security.Cryptography.Rfc2898DeriveBytes]::new($MasterKey, $salt, 200000)
        $encKey = $kdf.GetBytes(32); $macKey = $kdf.GetBytes(32); $kdf.Dispose()
        $hmac = [System.Security.Cryptography.HMACSHA256]::new($macKey)
        $input.Position = 0; $remaining = $headerLength + $cipherLength; $buffer = New-Object byte[] 1048576
        while ($remaining -gt 0) {
            $toRead = [Math]::Min($buffer.Length, $remaining)
            $read = $input.Read($buffer, 0, [int]$toRead)
            if ($read -le 0) { throw "Unexpected end of encrypted archive." }
            $null = $hmac.TransformBlock($buffer, 0, $read, $buffer, 0)
            $remaining -= $read
        }
        $null = $hmac.TransformFinalBlock([byte[]]@(), 0, 0)
        $expectedMac = $hmac.Hash; $hmac.Dispose(); $hmac = $null
        if (-not (Test-ByteArrayEqual -Left $expectedMac -Right $providedMac)) { throw "Archive integrity check failed." }
        $input.Position = $headerLength; $remaining = $cipherLength
        $cipherOutput = [System.IO.File]::Create($cipherPath)
        while ($remaining -gt 0) {
            $toRead = [Math]::Min($buffer.Length, $remaining)
            $read = $input.Read($buffer, 0, [int]$toRead)
            if ($read -le 0) { throw "Unexpected end of encrypted archive." }
            $cipherOutput.Write($buffer, 0, $read)
            $remaining -= $read
        }
        $cipherOutput.Dispose(); $cipherOutput = $null
    }
    finally {
        $input.Dispose()
        if ($hmac) { $hmac.Dispose() }
        if ($cipherOutput) { $cipherOutput.Dispose() }
    }
    $cipherInput = $null; $crypto = $null; $output = $null; $aes = $null
    try {
        $aes = [System.Security.Cryptography.Aes]::Create()
        $aes.Mode = [System.Security.Cryptography.CipherMode]::CBC
        $aes.Padding = [System.Security.Cryptography.PaddingMode]::PKCS7
        $aes.KeySize = 256; $aes.Key = $encKey; $aes.IV = $iv
        $cipherInput = [System.IO.File]::OpenRead($cipherPath)
        $crypto = [System.Security.Cryptography.CryptoStream]::new($cipherInput, $aes.CreateDecryptor(), [System.Security.Cryptography.CryptoStreamMode]::Read)
        $output = [System.IO.File]::Create($OutputPath)
        $buffer = New-Object byte[] 1048576
        while (($read = $crypto.Read($buffer, 0, $buffer.Length)) -gt 0) { $output.Write($buffer, 0, $read) }
    }
    finally {
        if ($crypto) { $crypto.Dispose() }
        if ($cipherInput) { $cipherInput.Dispose() }
        if ($output) { $output.Dispose() }
        if ($aes) { $aes.Dispose() }
        if (Test-Path -LiteralPath $cipherPath) { Remove-Item -LiteralPath $cipherPath -Force }
    }
}
function New-HermesZipArchive {
    param([string]$SourceRoot, [string]$DestinationPath)
    if (Test-Path -LiteralPath $DestinationPath) { Remove-Item -LiteralPath $DestinationPath -Force }
    & tar.exe -a -c -f $DestinationPath -C $SourceRoot .
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $DestinationPath)) { throw "Could not create ZIP archive: $DestinationPath" }
}