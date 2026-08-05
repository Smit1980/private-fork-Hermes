$ErrorActionPreference = "Stop"
$repo = "C:\Users\user\AppData\Local\hermes\hermes-agent"
$homeDir = "C:\Users\user\AppData\Local\hermes"
$python = Join-Path $repo "venv\Scripts\python.exe"
$miniApp = Join-Path $repo "scripts\smith_miniapp.py"
$cloudflared = "C:\Program Files (x86)\cloudflared\cloudflared.exe"
$logDir = Join-Path $homeDir "logs"
$launcherLog = Join-Path $logDir "smith-miniapp-launcher.log"
$env:HERMES_HOME = $homeDir

New-Item -ItemType Directory -Path $logDir -Force | Out-Null
function Write-LaunchLog([string]$message) {
    Add-Content -LiteralPath $launcherLog -Value "$(Get-Date -Format s) $message"
}

try {
    $listener = Get-NetTCPConnection -State Listen -LocalPort 9120 -ErrorAction SilentlyContinue
    if (-not $listener) {
        Start-Process -FilePath $python -ArgumentList @($miniApp) -WorkingDirectory $repo -WindowStyle Hidden
        Start-Sleep -Seconds 3
    }

    $health = Invoke-WebRequest -Uri "http://127.0.0.1:9120/health" -UseBasicParsing -TimeoutSec 15
    if ($health.StatusCode -ne 200) { throw "Smith Mini App health check failed" }

    # A Quick Tunnel URL changes every time. Replace any stale tunnel and use
    # only this run's log, so Telegram never receives an old random address.
    $existingTunnels = Get-CimInstance Win32_Process -Filter "Name='cloudflared.exe'" |
        Where-Object { $_.CommandLine -like "*127.0.0.1:9120*" }
    foreach ($tunnel in $existingTunnels) {
        Stop-Process -Id $tunnel.ProcessId -Force -ErrorAction SilentlyContinue
    }
    if ($existingTunnels) { Start-Sleep -Seconds 2 }

    $runId = Get-Date -Format "yyyyMMdd-HHmmss"
    $tunnelLog = "C:\tmp\cloudflared-smith-miniapp-$runId.log"
    $tunnelErr = "C:\tmp\cloudflared-smith-miniapp-$runId.err"
    Start-Process -FilePath $cloudflared -ArgumentList @("tunnel", "--no-autoupdate", "--protocol", "http2", "--url", "http://127.0.0.1:9120") -RedirectStandardOutput $tunnelLog -RedirectStandardError $tunnelErr -WindowStyle Hidden

    $url = $null
    for ($attempt = 0; $attempt -lt 15 -and -not $url; $attempt++) {
        Start-Sleep -Seconds 2
        $url = Select-String -LiteralPath $tunnelLog,$tunnelErr -Pattern "https://[a-z0-9-]+\.trycloudflare\.com" -AllMatches -ErrorAction SilentlyContinue |
            ForEach-Object { $_.Matches.Value } | Select-Object -Last 1
    }
    if (-not $url) { throw "Cloudflare Tunnel URL was not created" }

    $tokenLine = Get-Content -LiteralPath (Join-Path $homeDir ".env") | Where-Object { $_ -match "^TELEGRAM_BOT_TOKEN=" } | Select-Object -First 1
    $token = $tokenLine -replace "^TELEGRAM_BOT_TOKEN=", ""
    if ([string]::IsNullOrWhiteSpace($token)) { throw "Telegram token is not configured" }
    # Use ASCII JSON with Unicode escapes: Windows PowerShell otherwise corrupts
    # the Cyrillic label before it reaches Telegram.
    $payload = '{"menu_button":{"type":"web_app","text":"\u0421\u043c\u0438\u0442","web_app":{"url":"' + $url + '"}}}'
    $payloadBytes = [Text.Encoding]::ASCII.GetBytes($payload)
    $endpoint = "https://api.telegram.org/bot" + $token + "/setChatMenuButton"
    $response = Invoke-RestMethod -Method Post -Uri $endpoint -ContentType "application/json; charset=utf-8" -Body $payloadBytes
    if (-not $response.ok) { throw "Telegram menu button update failed" }

    [IO.File]::WriteAllText((Join-Path $homeDir "smith-miniapp-public-url.txt"), $url + [Environment]::NewLine, [Text.UTF8Encoding]::new($false))
    try {
        $publicHealth = Invoke-WebRequest -Uri ($url.TrimEnd("/") + "/health") -UseBasicParsing -TimeoutSec 25
        if ($publicHealth.StatusCode -ne 200) { throw "HTTP $($publicHealth.StatusCode)" }
        Write-LaunchLog ("ready url=" + $url + " public_check=ok")
    } catch {
        # The VPN's DNS resolver can block trycloudflare domains locally even
        # after the tunnel is connected. Telegram receives the fresh URL above.
        Write-LaunchLog ("ready url=" + $url + " public_check=deferred: " + $_.Exception.Message)
    }
} catch {
    Write-LaunchLog ("error=" + $_.Exception.Message)
    exit 1
}