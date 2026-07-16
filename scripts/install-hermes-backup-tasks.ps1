param(
    [string]$BackupRepoUrl = "https://github.com/Smit1980/Hermes---07-07-2026.git",
    [string]$GithubTaskName = "Hermes Encrypted GitHub Backup",
    [string]$LocalTaskName = "Hermes Encrypted Recovery Backup",
    [string]$GithubAt = "02:00",
    [string]$LocalAt = "02:20",
    [string]$LocalDestinationRoot = "$env:LOCALAPPDATA\HermesRecoveryBackups",
    [string]$GithubToken,
    [switch]$RunDryChecks
)

$ErrorActionPreference = "Stop"
$ScriptRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$GithubScript = Join-Path $ScriptRoot "hermes-encrypted-backup.ps1"
$LocalScript = Join-Path $ScriptRoot "hermes-local-encrypted-backup.ps1"

function Save-GitHubCredential {
    param([string]$Token)
    if (-not $Token) { return }
    $gh = "C:\Program Files\GitHub CLI\gh.exe"
    if (-not (Test-Path -LiteralPath $gh)) { throw "GitHub CLI is required to save the backup credential securely." }
    $psi = [System.Diagnostics.ProcessStartInfo]::new()
    $psi.FileName = $gh
    $psi.Arguments = "auth login --hostname github.com --with-token"
    $psi.UseShellExecute = $false
    $psi.RedirectStandardInput = $true
    $psi.RedirectStandardError = $true
    $process = [System.Diagnostics.Process]::Start($psi)
    $process.StandardInput.WriteLine($Token)
    $process.StandardInput.Close()
    $process.WaitForExit()
    if ($process.ExitCode -ne 0) { throw "Could not save GitHub credential: $($process.StandardError.ReadToEnd())" }
}

function Register-BackupTask {
    param([string]$TaskName, [string]$ScriptPath, [string]$At, [string]$Arguments)
    $actionArgs = "-NoProfile -ExecutionPolicy Bypass -File `"$ScriptPath`" $Arguments"
    $action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument $actionArgs
    $trigger = New-ScheduledTaskTrigger -Daily -At ([datetime]::Parse($At))
    $settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -WakeToRun -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 4)
    Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Settings $settings -Force | Out-Null
}

if (-not (Test-Path -LiteralPath $GithubScript)) { throw "Missing script: $GithubScript" }
if (-not (Test-Path -LiteralPath $LocalScript)) { throw "Missing script: $LocalScript" }
Save-GitHubCredential -Token $GithubToken
Register-BackupTask -TaskName $GithubTaskName -ScriptPath $GithubScript -At $GithubAt -Arguments "-BackupRepoUrl `"$BackupRepoUrl`""
Register-BackupTask -TaskName $LocalTaskName -ScriptPath $LocalScript -At $LocalAt -Arguments "-DestinationRoot `"$LocalDestinationRoot`""

if ($RunDryChecks) {
    & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $GithubScript -BackupRepoUrl $BackupRepoUrl -DryRun
    if ($LASTEXITCODE -ne 0) { throw "GitHub backup dry check failed." }
    & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $LocalScript -DestinationRoot $LocalDestinationRoot -DryRun
    if ($LASTEXITCODE -ne 0) { throw "Local backup dry check failed." }
}

Get-ScheduledTask -TaskName $GithubTaskName, $LocalTaskName | Select-Object TaskName, State
foreach ($taskName in @($GithubTaskName, $LocalTaskName)) {
    Get-ScheduledTask -TaskName $taskName | Select-Object TaskName, State
    Get-ScheduledTaskInfo -TaskName $taskName | Select-Object LastRunTime, LastTaskResult, NextRunTime
}
