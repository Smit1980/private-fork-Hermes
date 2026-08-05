param(
    [ValidateSet('Hermes','Codex')][string]$Product,
    [Parameter(Mandatory=$true)][string]$BackupRepoUrl,
    [string]$Branch = 'main',
    [switch]$DryRun
)

$ErrorActionPreference = 'Stop'
$ScriptRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$ProjectRoot = Split-Path -Parent $ScriptRoot
$StateName = if ($Product -eq 'Hermes') { 'HermesBootstrapExport' } else { 'CodexBootstrapExport' }
$StateRoot = Join-Path $env:LOCALAPPDATA $StateName
$RepoRoot = Join-Path $StateRoot 'repo'
$StageRoot = Join-Path $StateRoot 'stage'
$LogRoot = Join-Path $StateRoot 'logs'
$LogPath = Join-Path $LogRoot 'export.log'
$CodexHome = Join-Path $env:USERPROFILE '.codex'
$HermesHome = Join-Path $env:USERPROFILE '.hermes'
$HermesRuntime = Join-Path $env:LOCALAPPDATA 'hermes'

New-Item -ItemType Directory -Force -Path $StateRoot,$LogRoot | Out-Null

function Log([string]$Message) {
    $line = '[{0}] {1}' -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $Message
    Write-Host $line
    Add-Content -LiteralPath $LogPath -Value $line -Encoding utf8
}

function Remove-Tree([string]$Path) {
    if (Test-Path -LiteralPath $Path) { Remove-Item -LiteralPath $Path -Recurse -Force }
}

function Invoke-Git([string[]]$Arguments, [switch]$AllowFailure) {
    $previousPreference = $ErrorActionPreference
    try {
        $ErrorActionPreference = 'Continue'
        $output = & git @Arguments 2>&1
        $code = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $previousPreference
    }
    foreach ($line in @($output)) { Log "git $($Arguments -join ' '): $line" }
    if ($code -ne 0 -and -not $AllowFailure) { throw "git failed with exit code $code" }
    return $code
}

function Initialize-Repo {
    if ($DryRun) { Log "DRY RUN: GitHub repository $BackupRepoUrl"; return }
    if (-not (Test-Path -LiteralPath (Join-Path $RepoRoot '.git'))) {
        Remove-Tree $RepoRoot
        New-Item -ItemType Directory -Force -Path $RepoRoot | Out-Null
        Invoke-Git @('init',$RepoRoot)
        Invoke-Git @('-C',$RepoRoot,'remote','add','origin',$BackupRepoUrl)
    }
    Invoke-Git @('-C',$RepoRoot,'remote','set-url','origin',$BackupRepoUrl)
    $name = & git -C $RepoRoot config user.name
    if (-not $name) { Invoke-Git @('-C',$RepoRoot,'config','user.name','Nightly Bootstrap') }
    $email = & git -C $RepoRoot config user.email
    if (-not $email) { Invoke-Git @('-C',$RepoRoot,'config','user.email','backup@local.invalid') }
}

function Copy-SafeTree([string]$Source,[string]$Destination) {
    if (-not (Test-Path -LiteralPath $Source)) { Log "Skip missing: $Source"; return }
    if ($DryRun) { Log "DRY RUN copy: $Source"; return }
    New-Item -ItemType Directory -Force -Path $Destination | Out-Null
    $excludedDirs = @('.git','.venv','venv','node_modules','__pycache__','.pytest_cache','.mypy_cache','.ruff_cache','cache','logs','tmp','.tmp','.sandbox','.sandbox-bin','.sandbox-secrets','mcp-oauth-locks','process_manager','attachments','generated_images','sessions','archived_sessions','visualizations','browser','computer-use','vendor_imports')
    $excludedFiles = @('.env','*.env','auth.json','*.sqlite','*.sqlite-wal','*.sqlite-shm','*.log','*.tmp','*.bak','*.zip','*.aes')
    & robocopy $Source $Destination /MIR /FFT /Z /R:2 /W:3 /XD $excludedDirs /XF $excludedFiles | Out-Null
    if ($LASTEXITCODE -gt 7) { throw "robocopy failed for $Source ($LASTEXITCODE)" }
}

function Copy-SafeFile([string]$Source,[string]$Destination) {
    if (-not (Test-Path -LiteralPath $Source)) { return }
    if ($DryRun) { Log "DRY RUN copy: $Source"; return }
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Destination) | Out-Null
    Copy-Item -LiteralPath $Source -Destination $Destination -Force
}

function Redact-TextFile([string]$Path) {
    if ($DryRun -or -not (Test-Path -LiteralPath $Path)) { return }
    $text = Get-Content -LiteralPath $Path -Raw -ErrorAction Stop
    $text = [regex]::Replace($text, '(?im)^(\s*[^#=:\r\n]*(?:api[_-]?key|access[_-]?token|client[_-]?secret|secret|password|authorization|cookie|private[_-]?key)[^=:\r\n]*\s*[:=]\s*).*$','$1"<REDACTED>"')
    $text = [regex]::Replace($text, '(?i)(https?://[^/\s:@]+):[^@\s]+@','$1:<REDACTED>@')
    $text = [regex]::Replace($text, '(?i)([?&](?:api[_-]?key|token|secret|password)=)[^&\s"]+', '$1<REDACTED>')
    Set-Content -LiteralPath $Path -Value $text -Encoding utf8 -NoNewline
}

function Redact-Stage {
    if ($DryRun) { return }
    $extensions = @('.toml','.yaml','.yml','.json','.md','.txt','.ps1','.py','.js','.ts','.sh','.ini','.cfg','.patch')
    Get-ChildItem -LiteralPath $StageRoot -File -Recurse | Where-Object { $extensions -contains $_.Extension.ToLowerInvariant() } | ForEach-Object { Redact-TextFile $_.FullName }
}

function Test-SafeUntrackedPath([string]$RelativePath) {
    $normalized = $RelativePath.Replace('/','\')
    $leaf = Split-Path -Leaf $normalized
    if ($leaf -match '(?i)^(\.env(?:\..*)?|auth\.json|credentials?\.json)$') { return $false }
    if ($leaf -match '(?i)\.(sqlite(?:-wal|-shm)?|log|tmp|bak|zip|aes)$') { return $false }
    if ($normalized -match '(?i)(^|\\)(sessions|archived_sessions|attachments|generated_images|visualizations|browser|mcp-oauth-locks|\.sandbox-secrets)(\\|$)') { return $false }
    return $true
}
function Write-RestoreGuide {
    $guide = @"
# $Product bootstrap repository

This repository recreates the non-secret Hermes/Codex working environment.

1. Install Google Drive for desktop and sign in. Your working projects are restored from the Google Drive projects folder.
2. Clone this repository and copy its folders to the paths shown in `bootstrap-manifest.json`.
3. Install Hermes from the pinned upstream commit (Hermes repository) or install Codex, then restore the copied skills, plugins, rules and sanitized settings.
4. Add API keys, bot tokens and OAuth logins again. They are deliberately not stored here.
5. For sessions, attachments, images and SQLite state, restore the encrypted Google Drive snapshot with its local recovery key.
"@
    Set-Content -LiteralPath (Join-Path $StageRoot 'RESTORE.md') -Value $guide -Encoding utf8
}

function Export-HermesLocalChanges {
    $target = Join-Path $StageRoot 'hermes-local-overrides'
    if ($DryRun) { Log "DRY RUN export local Hermes changes"; return }
    New-Item -ItemType Directory -Force -Path $target | Out-Null
    $patchPath = Join-Path $StageRoot 'hermes-local.patch'
    & git -C $ProjectRoot diff --binary HEAD | Set-Content -LiteralPath $patchPath -Encoding utf8
    if ($LASTEXITCODE -ne 0) { throw 'Could not export Hermes local changes' }
    $untracked = & git -C $ProjectRoot -c core.quotepath=false ls-files --others --exclude-standard
    if ($LASTEXITCODE -ne 0) { throw 'Could not list untracked Hermes files' }
    foreach ($relative in @($untracked)) {
        if (-not $relative) { continue }
        if (-not (Test-SafeUntrackedPath $relative)) {
            Log "Skip secret or runtime-only untracked file: $relative"
            continue
        }
        $source = Join-Path $ProjectRoot $relative
        if ((Test-Path -LiteralPath $source -PathType Leaf) -and ((Get-Item -LiteralPath $source).Length -le 10MB)) {
            Copy-SafeFile $source (Join-Path $target $relative)
        } else {
            Log "Skip untracked file above 10 MB or missing: $relative"
        }
    }
}

try {
    Log "Starting $Product bootstrap export"
    Remove-Tree $StageRoot
    New-Item -ItemType Directory -Force -Path $StageRoot | Out-Null
    if ($Product -eq 'Hermes') {
        Export-HermesLocalChanges
        Copy-SafeTree (Join-Path $HermesHome 'skills') (Join-Path $StageRoot 'hermes-home\skills')
        Copy-SafeTree (Join-Path $HermesHome 'plugins') (Join-Path $StageRoot 'hermes-home\plugins')
        Copy-SafeFile (Join-Path $HermesHome 'config.yaml') (Join-Path $StageRoot 'hermes-home\config.yaml')
        Copy-SafeFile (Join-Path $HermesRuntime 'config.yaml') (Join-Path $StageRoot 'hermes-runtime\config.yaml')
        $manifest = [ordered]@{ product='Hermes'; generated_at=(Get-Date).ToString('o'); upstream='https://github.com/NousResearch/hermes-agent.git'; pinned_commit=(& git -C $ProjectRoot rev-parse HEAD).Trim(); restore_targets=@{ 'hermes-home'=(Join-Path $env:USERPROFILE '.hermes'); 'hermes-runtime'=$HermesRuntime }; source_restore='Clone the upstream repository at pinned_commit, then apply hermes-local.patch and copy hermes-local-overrides.'; excluded='Secrets, OAuth sessions, caches, logs and runtime data are excluded.' }
    } else {
        foreach ($file in @('AGENTS.md','config.toml','keybindings.json')) { Copy-SafeFile (Join-Path $CodexHome $file) (Join-Path $StageRoot "codex\$file") }
        foreach ($dir in @('automations','plugins','rules','skills')) { Copy-SafeTree (Join-Path $CodexHome $dir) (Join-Path $StageRoot "codex\$dir") }
        $projectRoot = Split-Path -Parent (Split-Path -Parent $ProjectRoot)
        $catalog = if (Test-Path -LiteralPath $projectRoot) { Get-ChildItem -LiteralPath $projectRoot -Directory | ForEach-Object { [ordered]@{name=$_.Name; google_drive_path=$_.FullName} } } else { @() }
        $catalog | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath (Join-Path $StageRoot 'google-drive-project-catalog.json') -Encoding utf8
        $manifest = [ordered]@{ product='Codex'; generated_at=(Get-Date).ToString('o'); restore_targets=@{ 'codex'=$CodexHome; 'projects'=$projectRoot }; excluded='auth.json, browser and OAuth state, session history, attachments, images, caches, logs and SQLite state are in the encrypted Google Drive backup only.' }
    }
    $manifest | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath (Join-Path $StageRoot 'bootstrap-manifest.json') -Encoding utf8
    Write-RestoreGuide
    Redact-Stage
    if ($DryRun) { Log 'DRY RUN complete'; return }
    Initialize-Repo
    Get-ChildItem -LiteralPath $RepoRoot -Force | Where-Object { $_.Name -ne '.git' } | Remove-Item -Recurse -Force
    Copy-SafeTree $StageRoot $RepoRoot
    $large = Get-ChildItem -LiteralPath $RepoRoot -File -Recurse | Where-Object { $_.Length -gt 90MB }
    if ($large) { throw ('Files too large for regular Git: ' + (($large | ForEach-Object Name) -join ', ')) }
    $snapshotBranch = "bootstrap-$(Get-Date -Format 'yyyyMMdd-HHmmss')"
    Invoke-Git @('-C',$RepoRoot,'checkout','--orphan',$snapshotBranch)
    Invoke-Git @('-C',$RepoRoot,'rm','-rf','.') -AllowFailure | Out-Null
    Copy-SafeTree $StageRoot $RepoRoot
    Invoke-Git @('-C',$RepoRoot,'add','-A')
    Invoke-Git @('-C',$RepoRoot,'commit','-m',"backup: $Product bootstrap $(Get-Date -Format 'yyyy-MM-dd')")
    Invoke-Git @('-C',$RepoRoot,'push','--force','origin',"$snapshotBranch`:$Branch")
    Log "$Product bootstrap export completed"
} catch {
    Log ('ERROR: ' + $_.Exception.Message)
    exit 1
} finally {
    Remove-Tree $StageRoot
}
