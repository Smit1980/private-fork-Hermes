param(
 [ValidateSet('Hermes','Codex')][string]$Product='Hermes',
 [ValidateSet('remote','local')][string]$Target='remote',
 [string]$BackupRepoUrl='', [string]$Branch='main',
 [string]$DestinationRoot='', [int]$RetentionDays=3, [switch]$DryRun
)
$ErrorActionPreference='Stop'
$ScriptRoot=Split-Path -Parent $MyInvocation.MyCommand.Path
$ProjectRoot=Split-Path -Parent $ScriptRoot
$StateFolder=if($Product -eq 'Hermes'){'HermesEncryptedBackupV2'}else{'CodexEncryptedBackup'}; $StateRoot=Join-Path $env:LOCALAPPDATA $StateFolder
$WorkRoot=Join-Path $StateRoot 'work'; $LogRoot=Join-Path $StateRoot 'logs'; $LogPath=Join-Path $LogRoot 'backup.log'
$KeyPath=Join-Path $StateRoot 'backup.key'; $Stamp=Get-Date -Format 'yyyyMMdd-HHmmss'
if(-not $DestinationRoot){$RecoveryFolder=if($Product -eq 'Hermes'){'HermesRecoveryBackups'}else{'CodexRecoveryBackups'}; $googleDriveRoot='H:\Мой диск'; if(-not(Test-Path -LiteralPath $googleDriveRoot)){throw "Google Drive folder is unavailable: $googleDriveRoot"}; $DestinationRoot=Join-Path $googleDriveRoot $RecoveryFolder}
New-Item -ItemType Directory -Force -Path $StateRoot,$WorkRoot,$LogRoot|Out-Null
function Log([string]$m){$line='[{0}] {1}' -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'),$m;Write-Host $line;Add-Content -LiteralPath $LogPath -Value $line -Encoding utf8}
function Remove-Sensitive([string]$p){if($p -and(Test-Path -LiteralPath $p)){Remove-Item -LiteralPath $p -Recurse -Force -ErrorAction SilentlyContinue}}
function Copy-Tree([string]$s,[string]$d){
 if(-not(Test-Path -LiteralPath $s)){Log "Skip missing $s";return}
 if($DryRun){Log "DRY RUN copy $s";return}
 New-Item -ItemType Directory -Force -Path $d|Out-Null
 $safeName=([IO.Path]::GetFileName($s.TrimEnd('\')) -replace '[^A-Za-z0-9._-]','_')
 if(-not $safeName){$safeName='root'}
 $copyLog=Join-Path $LogRoot "robocopy-$safeName.log"
 $copyArgs=@($s,$d,'/MIR','/FFT','/Z','/R:2','/W:3','/XD','cache','tmp','.tmp','node_modules','__pycache__','.sandbox','.sandbox-bin','.sandbox-secrets','mcp-oauth-locks','process_manager',"/LOG:$copyLog",'/NP','/FP')
 for($attempt=1;$attempt -le 2;$attempt++){
  & robocopy @copyArgs|Out-Null
  $copyCode=$LASTEXITCODE
  if($copyCode -le 7){if($attempt -gt 1){Log "robocopy retry succeeded: $s ($copyCode)"};return}
  Log "robocopy attempt $attempt failed: $s ($copyCode); log=$copyLog"
  if($attempt -lt 2){Start-Sleep -Seconds 10}
 }
 Get-Content -LiteralPath $copyLog -Tail 80 -ErrorAction SilentlyContinue|ForEach-Object{Log "robocopy: $_"}
 throw "robocopy failed after retry: $s ($copyCode)"
}
function Copy-One([string]$s,[string]$d){if(Test-Path -LiteralPath $s){if($DryRun){Log "DRY RUN copy $s"}else{New-Item -ItemType Directory -Force -Path (Split-Path -Parent $d)|Out-Null;Copy-Item -LiteralPath $s -Destination $d -Force}}}
function Snapshot-Sqlite([string]$s,[string]$d){if(-not(Test-Path -LiteralPath $s)){return};if($DryRun){Log "DRY RUN sqlite snapshot $s";return};New-Item -ItemType Directory -Force -Path (Split-Path -Parent $d)|Out-Null;$code='import sqlite3,sys; a=sqlite3.connect(sys.argv[1]); b=sqlite3.connect(sys.argv[2]); a.backup(b); b.close(); a.close()';& python -c $code $s $d;if($LASTEXITCODE -ne 0){throw "SQLite snapshot failed: $s"}}
function Get-Key(){if(-not(Test-Path -LiteralPath $KeyPath)){$b=New-Object byte[] 32;[Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($b);[Convert]::ToBase64String($b)|Set-Content -LiteralPath $KeyPath -NoNewline -Encoding ascii;& icacls $KeyPath /inheritance:r /grant:r "$env:USERNAME`:(F)" 'SYSTEM:(F)'|Out-Null};[Convert]::FromBase64String((Get-Content -LiteralPath $KeyPath -Raw).Trim())}
function Git([string[]]$a){$o=& git @a 2>&1;$c=$LASTEXITCODE;foreach($l in @($o)){Log "git $($a -join ' '): $l"};if($c -ne 0){throw "git failed ($c)"}}
. (Join-Path $ScriptRoot 'hermes-backup-crypto.ps1')
$payload=Join-Path $WorkRoot 'payload';$zip=Join-Path $WorkRoot "$($Product.ToLower())-$Stamp.zip";$archive=$null
try{
 Log "Starting $Product $Target backup";Remove-Sensitive $payload;New-Item -ItemType Directory -Force -Path $payload|Out-Null
 if($Product -eq 'Hermes'){
  Copy-Tree $ProjectRoot (Join-Path $payload 'hermes-project');Copy-Tree (Join-Path $env:LOCALAPPDATA 'hermes') (Join-Path $payload 'hermes-runtime');Copy-Tree (Join-Path $env:USERPROFILE '.hermes') (Join-Path $payload 'hermes-home');Copy-Tree (Join-Path $env:USERPROFILE '.codex\skills') (Join-Path $payload 'codex-skills');Copy-Tree (Join-Path $env:USERPROFILE '.codex\plugins') (Join-Path $payload 'codex-plugins')
 }else{
  $codexHome=Join-Path $env:USERPROFILE '.codex';foreach($f in @('AGENTS.md','config.toml','.codex-global-state.json','keybindings.json','session_index.jsonl','transcription-history.jsonl')){Copy-One (Join-Path $codexHome $f) (Join-Path $payload "codex\$f")};foreach($d in @('automations','archived_sessions','attachments','generated_images','memories','plugins','rules','sessions','skills','visualizations')){Copy-Tree (Join-Path $codexHome $d) (Join-Path $payload "codex\$d")};foreach($db in @('goals_1.sqlite','memories_1.sqlite','state_5.sqlite')){Snapshot-Sqlite (Join-Path $codexHome $db) (Join-Path $payload "codex\sqlite\$db")}
 }
 if($DryRun){Log 'DRY RUN complete';return}
 $manifest=[ordered]@{product=$Product;generated_at=(Get-Date).ToString('o');sources='encrypted snapshot; credentials and caches excluded'};$manifest|ConvertTo-Json|Set-Content -LiteralPath (Join-Path $payload 'backup-manifest.json') -Encoding utf8
 New-HermesZipArchive -SourceRoot $payload -DestinationPath $zip
 if($Target -eq 'local'){$archive=Join-Path $DestinationRoot "$($Product.ToLower())-$Stamp.zip.aes";New-Item -ItemType Directory -Force -Path $DestinationRoot|Out-Null;Protect-FileAes $zip $archive (Get-Key);Get-ChildItem -LiteralPath $DestinationRoot -Filter "$($Product.ToLower())-*.zip.aes" -File|Where-Object LastWriteTime -lt (Get-Date).AddDays(-$RetentionDays)|Remove-Item -Force;Log "Encrypted recovery backup completed: $archive"}
 else{if(-not $BackupRepoUrl){throw 'BackupRepoUrl is required for remote backup'};$repo=Join-Path $StateRoot 'repo';if(-not(Test-Path (Join-Path $repo '.git'))){Remove-Sensitive $repo;Git @('clone',$BackupRepoUrl,$repo)};$archive=Join-Path $WorkRoot "$($Product.ToLower())-$Stamp.zip.aes";Protect-FileAes $zip $archive (Get-Key);$snap="snapshot-$Stamp";Git @('-C',$repo,'checkout','--orphan',$snap);& git -C $repo rm -rf . 2>$null;New-Item -ItemType Directory -Force -Path (Join-Path $repo 'archives')|Out-Null;Copy-Item $archive (Join-Path $repo 'archives' (Split-Path -Leaf $archive)) -Force;@{product=$Product;archive=(Split-Path -Leaf $archive);created_at=(Get-Date).ToString('o')}|ConvertTo-Json|Set-Content (Join-Path $repo 'archives\manifest.json') -Encoding utf8;Git @('-C',$repo,'add','-A');Git @('-C',$repo,'commit','-m',"backup: $Product encrypted snapshot $Stamp");Git @('-C',$repo,'push','--force','origin',"$snap`:$Branch");Log 'Remote backup completed'}
}catch{Log ('ERROR: '+$_.Exception.Message);exit 1}finally{Remove-Sensitive $payload;Remove-Sensitive $zip;if($Target -eq 'remote'){Remove-Sensitive $archive}}


