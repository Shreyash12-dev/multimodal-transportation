<#
.SYNOPSIS
  Build OpenTripPlanner 2 graphs and serve one (Backend Guide §9 Agent 3, §11 step 1).
.DESCRIPTION
  -City all (default) is the graph the app uses: Pune, Mumbai and Nashik in ONE graph, one server, one port.
  -City pune|mumbai|nashik builds that city alone (to measure it, or to serve it from its own router).
  1. Copies the newest GTFS zip of every feed listed in routing/<name>/build-config.json from
     ml/TravelAI/01_data/raw/gtfs/ (an operator feed <op>_<date>.zip wins over the fallback <op>_built_<date>.zip)
     to routing/<name>/<op>.gtfs.zip, and for every OSM source <city>.osm.pbf the newest clipped extract
     raw/osm/<city>_<date>.osm.pbf.
  2. Runs the official image with --build --save (writes routing/<name>/graph.obj) and prints the container's
     peak memory.
  3. Unless -NoServe: starts the compose service otp on that graph (--load --serve, profile routing) and waits
     until its healthcheck sees the graph's feeds.
  RAM (measured, routing/README.md): the three-city build and serving figures are listed there. Stop other heavy
  containers if a build is killed. The data files and graph.obj are not committed (.gitignore).
.EXAMPLE
  .\scripts\build_otp_graph.ps1                          # all three cities: copy, build, serve on OTP_PORT (8081)
  .\scripts\build_otp_graph.ps1 -City mumbai -NoServe    # Mumbai alone, build only
#>
param(
    [ValidateSet('all', 'pune', 'mumbai', 'nashik')]
    [string]$City = 'all',
    [string]$Image = 'opentripplanner/opentripplanner:2.6.0',
    [string]$BuildHeap = '2g',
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
    $osmCity = $o.source -replace '\.osm\.pbf$', ''
    $pbf = Get-Newest (Join-Path $raw 'osm') "^$osmCity`_\d{4}-\d{2}-\d{2}\.osm\.pbf$"
    if (-not $pbf) { throw "no clipped OSM extract raw/osm/${osmCity}_<date>.osm.pbf (run d3_osm.py --clip)" }
    Copy-Item $pbf.FullName (Join-Path $target $o.source) -Force
    Write-Output ("OSM   {0} ({1:N1} MB) -> routing/{2}/{3}" -f $pbf.Name, ($pbf.Length / 1MB), $City, $o.source)
}

Write-Output "== building graph with $Image (heap $BuildHeap)"
$ErrorActionPreference = 'Continue'
# no double quotes inside: Windows PowerShell 5.1 strips them from native arguments
$build = '/docker-entrypoint.sh --build --save; rc=$?; echo container-peak-memory-bytes=$(cat /sys/fs/cgroup/memory.peak 2>/dev/null); exit $rc'
$started = Get-Date
& docker run --rm -v "${target}:/var/opentripplanner" -e "JAVA_TOOL_OPTIONS=-Xmx$BuildHeap" --entrypoint bash $Image -c $build
if ($LASTEXITCODE -ne 0) { throw "OTP graph build failed ($LASTEXITCODE)" }
$ErrorActionPreference = 'Stop'
$graph = Get-Item (Join-Path $target 'graph.obj')
Write-Output ("graph.obj {0:N1} MB, built in {1:N0} s" -f ($graph.Length / 1MB), ((Get-Date) - $started).TotalSeconds)

if (-not $NoServe) {
    # the compose service reads these (docker-compose.yml); .env can pin them for later `docker compose up`
    $env:OTP_GRAPH = $City
    $env:OTP_HEALTH_FEEDS = ($config.transitFeeds | ForEach-Object { $_.feedId }) -join ' '
    Write-Output "== serving routing/$City : docker compose --profile routing up -d --wait otp"
    Set-Location $repo
    $ErrorActionPreference = 'Continue'
    & docker compose --profile routing up -d --force-recreate --wait otp
    if ($LASTEXITCODE -ne 0) { throw "otp service did not become healthy ($LASTEXITCODE)" }
    Write-Output "OTP is up with routing/$City (GraphQL: /otp/gtfs/v1)"
}
