param(
    [int]$GatewayPort = 8766,
    [string]$KnowledgePath = '',
    [ValidateSet('auto', 'install', 'runtime')]
    [string]$Mode = 'auto'
)

$ErrorActionPreference = 'Stop'

function Add-Check([string]$Name, [bool]$Passed, [string]$Detail) {
    [pscustomobject]@{
        Check = $Name
        Status = if ($Passed) { 'OK' } else { 'ACTION_REQUIRED' }
        Detail = $Detail
    }
}

$targetApp = 'C:\Users\user\Projects\HermesNext\app'
$targetHome = 'C:\Users\user\AppData\Local\HermesNext\home'
$appExists = Test-Path -LiteralPath $targetApp
$homeExists = Test-Path -LiteralPath $targetHome
$effectiveMode = if ($Mode -eq 'auto') {
    if ($appExists -and $homeExists) { 'runtime' } else { 'install' }
} else {
    $Mode
}
$checks = @()

$checks += Add-Check 'Mode' $true "Preflight mode: $effectiveMode"
$checks += Add-Check 'Python' ([bool](Get-Command python -ErrorAction SilentlyContinue)) 'Python executable available'
$checks += Add-Check 'Git' ([bool](Get-Command git -ErrorAction SilentlyContinue)) 'Git executable available'
$checks += Add-Check 'Node' ([bool](Get-Command node -ErrorAction SilentlyContinue)) 'Node executable available'
$docker = Get-Command docker -ErrorAction SilentlyContinue
$dockerDetail = if ($docker) { 'Docker available for future server deployment' } else { 'Not installed; optional for the local runtime' }
$checks += Add-Check 'Docker' $true $dockerDetail

if ($effectiveMode -eq 'install') {
    $checks += Add-Check 'Target application directory' (-not $appExists) "Must be created by the clean installer: $targetApp"
    $checks += Add-Check 'Target Hermes home directory' (-not $homeExists) "Must be created by the clean installer: $targetHome"
} else {
    $checks += Add-Check 'Target application directory' $appExists "Installed application: $targetApp"
    $checks += Add-Check 'Target Hermes home directory' $homeExists "Installed home: $targetHome"
    $checks += Add-Check 'Hermes executable' (Test-Path -LiteralPath (Join-Path $targetApp '.venv\Scripts\hermes.exe')) 'Hermes virtual environment is present'
    $checks += Add-Check 'Main configuration' (Test-Path -LiteralPath (Join-Path $targetHome 'config.yaml')) 'Main config.yaml is present'
    $gatewayTask = Get-ScheduledTask -TaskName 'Hermes Next Gateway' -ErrorAction SilentlyContinue
    $gatewayHealthy = $null -ne $gatewayTask -and $gatewayTask.State -in @('Running', 'Ready')
    $gatewayDetail = if ($gatewayTask) { "Scheduled task state: $($gatewayTask.State)" } else { 'Scheduled task is missing' }
    $checks += Add-Check 'Gateway autostart' $gatewayHealthy $gatewayDetail
}

if ([string]::IsNullOrWhiteSpace($KnowledgePath)) {
    $checks += Add-Check 'Knowledge directory' $true 'Use the canonical knowledge path selected during installation'
} else {
    $checks += Add-Check 'Knowledge directory' (Test-Path -LiteralPath $KnowledgePath) "Expected canonical knowledge path: $KnowledgePath"
}

$portBusy = Get-NetTCPConnection -LocalPort $GatewayPort -ErrorAction SilentlyContinue
if ($effectiveMode -eq 'install') {
    $checks += Add-Check "Gateway port $GatewayPort" ($null -eq $portBusy) 'Reserved for Hermes Next gateway'
} else {
    $portDetail = if ($portBusy) { 'In use by the installed runtime' } else { 'Available; Telegram polling does not require a listening port' }
    $checks += Add-Check "Gateway port $GatewayPort" $true $portDetail
}

$checks | Format-Table -AutoSize

if ($checks.Status -contains 'ACTION_REQUIRED') {
    exit 2
}
