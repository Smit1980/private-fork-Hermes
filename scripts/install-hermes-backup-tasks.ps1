param(
 [string]$HermesRepoUrl='https://github.com/Smit1980/Hermes---07-07-2026.git',
 [string]$CodexRepoUrl='https://github.com/Smit1980/Codex_BAKUP_12_11_2026.git',
 [string]$HermesDriveAt='02:00',[string]$CodexDriveAt='02:20',
 [string]$HermesGitHubAt='02:40',[string]$CodexGitHubAt='03:00',
 [int]$GoogleDriveRetentionDays=3
)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $MyInvocation.MyCommand.Path
$runner=Join-Path $root 'nightly-encrypted-backup.ps1'
$bootstrap=Join-Path $root 'nightly-bootstrap-export.ps1'
if(-not(Test-Path -LiteralPath $runner)){throw "Missing runner: $runner"}
if(-not(Test-Path -LiteralPath $bootstrap)){throw "Missing bootstrap exporter: $bootstrap"}
function Register-BackupTask([string]$Name,[string]$At,[string]$TaskArguments){
 $action=New-ScheduledTaskAction -Execute 'powershell.exe' -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$runner`" $TaskArguments"
 if($TaskArguments -like '-File *'){$action=New-ScheduledTaskAction -Execute 'powershell.exe' -Argument "-NoProfile -ExecutionPolicy Bypass $TaskArguments"}
 $trigger=New-ScheduledTaskTrigger -Daily -At ([datetime]::Parse($At))
 $settings=New-ScheduledTaskSettingsSet -StartWhenAvailable -WakeToRun -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 4)
 Register-ScheduledTask -TaskName $Name -Action $action -Trigger $trigger -Settings $settings -Force|Out-Null
}
Register-BackupTask 'Hermes Full Google Drive Backup' $HermesDriveAt "-Product Hermes -Target local -RetentionDays $GoogleDriveRetentionDays"
Register-BackupTask 'Codex Full Google Drive Backup' $CodexDriveAt "-Product Codex -Target local -RetentionDays $GoogleDriveRetentionDays"
Register-BackupTask 'Hermes GitHub Bootstrap Backup' $HermesGitHubAt "-File `"$bootstrap`" -Product Hermes -BackupRepoUrl `"$HermesRepoUrl`""
Register-BackupTask 'Codex GitHub Bootstrap Backup' $CodexGitHubAt "-File `"$bootstrap`" -Product Codex -BackupRepoUrl `"$CodexRepoUrl`""
Unregister-ScheduledTask -TaskName 'Hermes Encrypted GitHub Backup','Hermes Encrypted Recovery Backup','Codex Encrypted GitHub Backup','Codex Encrypted Recovery Backup' -Confirm:$false -ErrorAction SilentlyContinue
Get-ScheduledTask -TaskName 'Hermes Full Google Drive Backup','Codex Full Google Drive Backup','Hermes GitHub Bootstrap Backup','Codex GitHub Bootstrap Backup' | Select-Object TaskName,State