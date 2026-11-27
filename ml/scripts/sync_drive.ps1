<#
.SYNOPSIS
  Copy the local TravelAI mirror to Google Drive with rclone (Doc 1 §7 "Saving data from an always-on collector").
.DESCRIPTION
  rclone copy (never sync: nothing on Drive is deleted) of
    ml/TravelAI/01_data/processed  -> gdrive:TravelAI/01_data/processed
    ml/TravelAI/03_models          -> gdrive:TravelAI/03_models
    ml/TravelAI/06_serving_bundle  -> gdrive:TravelAI/06_serving_bundle
  Exits 0 silently when rclone is not installed or the remote is not configured (rclone config -> name it gdrive),
  so it is safe in scheduled tasks on machines without Drive access.
.EXAMPLE
  .\ml\scripts\sync_drive.ps1
  .\ml\scripts\sync_drive.ps1 -Remote gdrive -DryRun
#>
param(
    [string]$Remote = 'gdrive',
    [switch]$DryRun
)

$rclone = Get-Command rclone -ErrorAction SilentlyContinue
if (-not $rclone) { exit 0 }
$remotes = & $rclone.Source listremotes 2>$null
if ($LASTEXITCODE -ne 0 -or -not ($remotes -contains "${Remote}:")) { exit 0 }

$base = Join-Path (Split-Path -Parent $PSScriptRoot) 'TravelAI'
$folders = @('01_data/processed', '03_models', '06_serving_bundle')
$extra = @()
if ($DryRun) { $extra += '--dry-run' }
foreach ($f in $folders) {
    $src = Join-Path $base $f
    if (-not (Test-Path $src)) { continue }
    & $rclone.Source copy $src "${Remote}:TravelAI/$f" --exclude '.gitkeep' @extra
    if ($LASTEXITCODE -ne 0) { Write-Error "rclone copy failed for $f"; exit $LASTEXITCODE }
    Write-Output "synced $f -> ${Remote}:TravelAI/$f"
}
