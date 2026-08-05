param([string]$ControlPath='C:\Users\user\Projects\HermesNext\control',[string]$HomePath='C:\Users\user\AppData\Local\HermesNext\home')
$ErrorActionPreference='Stop'
$log=Join-Path $HomePath 'logs\github-backup.log'; New-Item -ItemType Directory -Path (Split-Path $log) -Force | Out-Null
try {
  $python='C:\Users\user\Projects\HermesNext\app\.venv\Scripts\python.exe'
  & $python (Join-Path $ControlPath 'scripts\export-safe-runtime-config.py') (Join-Path $HomePath 'config.yaml') (Join-Path $ControlPath 'config\hermes-next-runtime.yaml')
  if($LASTEXITCODE -ne 0){throw 'Safe config export failed'}
  $secretPattern=('nv'+'api-|s'+'k-[A-Za-z0-9_-]{16,}|[0-9]{8,12}:A'+'A[A-Za-z0-9_-]{20,}')
  $found=git -C $ControlPath grep -n -I -E $secretPattern -- . ':!.env.example'
  if($LASTEXITCODE -eq 0 -and $found){throw 'Potential secret detected'}; if($LASTEXITCODE -gt 1){throw 'Secret scan failed'}
  git -C $ControlPath add -- .env.example COURSE_PROGRESS.md TASK_DELEGATION_MAP.md MIGRATION_MANIFEST.md BACKUP_POLICY.md README.md config profiles scripts overlays
  if($LASTEXITCODE -ne 0){throw 'git add failed'}
  git -C $ControlPath diff --cached --quiet
  if($LASTEXITCODE -eq 0){Add-Content $log "$(Get-Date -Format o) No changes"; exit 0}
  git -C $ControlPath commit -m "backup: Hermes Next control snapshot $(Get-Date -Format yyyy-MM-dd)"
  if($LASTEXITCODE -ne 0){throw 'git commit failed'}
  git -C $ControlPath push origin main
  if($LASTEXITCODE -ne 0){throw 'git push failed'}
  Add-Content $log "$(Get-Date -Format o) Backup pushed"
} catch { Add-Content $log "$(Get-Date -Format o) ERROR: $($_.Exception.Message)"; throw }