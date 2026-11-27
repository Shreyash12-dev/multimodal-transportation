<#
.SYNOPSIS
  Build the OpenTripPlanner 2 graph for one city and serve it (Backend Guide §9 Agent 3, §11 step 1).
.DESCRIPTION
  1. Copies the newest GTFS zip of every feed listed in routing/<city>/build-config.json from
     ml/TravelAI/01_data/raw/gtfs/ (an operator feed <op>_<date>.zip wins over the fallback <op>_built_<date>.zip)
     to routing/<city>/<op>.gtfs.zip, and the newest clipped OSM extract raw/osm/<city>_<date>.osm.pbf to
     routing/<city>/<city>.osm.pbf.
  2. Runs the official image with --build --save (writes routing/<city>/graph.obj).
  3. Unless -NoServe: starts the compose service otp (--load --serve, profile routing) and waits for health.
  RAM: the Pune graph build peaks at about 2.5 GB of Java heap (-Xmx3g by default) and serving needs about
  1.5-2 GB (compose: -Xmx2g, mem_limit 3g). Docker Desktop needs at least 4 GB; 6-8 GB is comfortable.
  The data files and graph.obj are not committed (.gitignore).
.EXAMPLE
  .\scripts\build_otp_graph.ps1                     # Pune: copy, build, serve on OTP_HOST_PORT (default 8080)
  .\scripts\build_otp_graph.ps1 -NoServe
#>
param(
    [ValidateSet('pune', 'mumbai', 'nashik')]
    [string]$City = 'pune',
    [string]$Image = 'opentripplanner/opentripplanner:2.6.0',
    [string]$BuildHeap = '3g',
    [switch]$NoServe
)

$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
$raw = Join-Path $repo 'ml\TravelAI\01_data\raw'
$target = Join-Path $repo "routing\$City"
$buildConfig = Join-Path $target 'build-config.json'
if (-not (Test-Path $buildConfig)) { throw "missing $buildConfig" }

function Get-Newest([string]$folder, [string]$pattern) {
    # <name>_<YYYY-MM-DD>.<ext>: newest date wins
    Get-ChildItem -Path $folder -File -ErrorAction SilentlyContinue |
        Where-Object { $_.Name -match $pattern } |
        Sort-Object { [regex]::Match($_.Name, '\d{4}-\d{2}-\d{2}').Value } -Descending |
        Select-Object -First 1
}

$config = Get-Content $buildConfig -Raw | ConvertFrom-Json
foreach ($feed in $config.transitFeeds) {
    $op = $feed.source -replace '\.gtfs\.zip$', ''
    $real = Get-Newest (Join-Path $raw 'gtfs') "^$op`_\d{4}-\d{2}-\d{2}\.zip$"
    $built = Get-Newest (Join-Path $raw 'gtfs') "^$op`_built_\d{4}-\d{2}-\d{2}\.zip$"
    $src = if ($real) { $real } else { $built }
    if (-not $src) { throw "no GTFS zip for feed $op in raw/gtfs (run data_download/d1_gtfs.py)" }
    Copy-Item $src.FullName (Join-Path $target $feed.source) -Force
    $kind = if ($real) { 'operator feed' } else { 'built from published data' }
    Write-Output "GTFS  $($feed.feedId): $($src.Name) -> routing/$City/$($feed.source) ($kind)"
}
foreach ($o in $config.osm) {
    $pbf = Get-Newest (Join-Path $raw 'osm') "^$City`_\d{4}-\d{2}-\d{2}\.osm\.pbf$"
    if (-not $pbf) { throw "no clipped OSM extract raw/osm/${City}_<date>.osm.pbf (run d3_osm.py --clip)" }
    Copy-Item $pbf.FullName (Join-Path $target $o.source) -Force
    Write-Output ("OSM   {0} ({1:N1} MB) -> routing/{2}/{3}" -f $pbf.Name, ($pbf.Length / 1MB), $City, $o.source)
}

Write-Output "== building graph with $Image (heap $BuildHeap)"
$ErrorActionPreference = 'Continue'
& docker run --rm -v "${target}:/var/opentripplanner" -e "JAVA_TOOL_OPTIONS=-Xmx$BuildHeap" $Image --build --save
if ($LASTEXITCODE -ne 0) { throw "OTP graph build failed ($LASTEXITCODE)" }
$ErrorActionPreference = 'Stop'
$graph = Get-Item (Join-Path $target 'graph.obj')
Write-Output ("graph.obj {0:N1} MB" -f ($graph.Length / 1MB))

if (-not $NoServe) {
    Write-Output '== serving: docker compose --profile routing up -d --wait otp'
    Set-Location $repo
    $ErrorActionPreference = 'Continue'
    & docker compose --profile routing up -d --force-recreate --wait otp
    if ($LASTEXITCODE -ne 0) { throw "otp service did not become healthy ($LASTEXITCODE)" }
    Write-Output 'OTP is up (GraphQL: /otp/gtfs/v1)'
}
