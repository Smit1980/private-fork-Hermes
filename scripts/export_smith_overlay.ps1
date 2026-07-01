param(
    [string]$OutputDir = "build/smith-overlay"
)

$ErrorActionPreference = "Stop"

$repoRoot = Split-Path -Parent $PSScriptRoot
$targetRoot = Join-Path $repoRoot $OutputDir

$files = @(
    "gateway/run.py",
    "gateway/slash_commands.py",
    "gateway/platforms/telegram.py",
    "hermes_cli/commands.py",
    "hermes_cli/web_server.py",
    "web/src/App.tsx",
    "web/src/pages/SmithPage.tsx",
    "render.yaml",
    "docs/smith-deploy.md",
    "docs/smith-github-repo.md",
    "design/smith-ui-spec.md",
    "AGENTS_SMITH.md"
)

if (Test-Path $targetRoot) {
    Remove-Item -LiteralPath $targetRoot -Recurse -Force
}

New-Item -ItemType Directory -Path $targetRoot | Out-Null

$manifest = New-Object System.Collections.Generic.List[string]
$manifest.Add("Smith overlay export")
$manifest.Add("Generated: $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')")
$manifest.Add("")

foreach ($relativePath in $files) {
    $sourcePath = Join-Path $repoRoot $relativePath
    if (-not (Test-Path $sourcePath)) {
        $manifest.Add("[missing] $relativePath")
        continue
    }

    $destinationPath = Join-Path $targetRoot $relativePath
    $destinationDir = Split-Path -Parent $destinationPath
    if (-not (Test-Path $destinationDir)) {
        New-Item -ItemType Directory -Path $destinationDir -Force | Out-Null
    }

    Copy-Item -LiteralPath $sourcePath -Destination $destinationPath -Force
    $manifest.Add("[copied] $relativePath")
}

$manifest.Add("")
$manifest.Add("Do not upload secrets, profile archives, Google client JSON files, or real bot tokens.")

Set-Content -LiteralPath (Join-Path $targetRoot "manifest.txt") -Value $manifest -Encoding UTF8

Write-Host "Smith overlay exported to $targetRoot"
