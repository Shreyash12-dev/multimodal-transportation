<#
.SYNOPSIS
  Load all reference data for one city or all three, in Backend Guide §11 order.
.DESCRIPTION
  0. (-Download) data_download scripts, all in Docker: OSM clip (osmium-tool) and extract / line sheets (pyosmium)
     in a Debian container; D1 GTFS (Transitland, else the build_gtfs_* fallback), D2 templates, D4 fares,
     D5 gazetteer, D7 holidays, D11 auto stands, D12 safety in the api container. Needs the Geofabrik zone file in
     raw/osm (d3_osm.py --pbf downloads it).
  1. OTP graph from GTFS + OSM: scripts/build_otp_graph.ps1 (.\tasks.ps1 otp). Skipped here with a note.
  -  alembic upgrade head
  2. load_gtfs.py          stops + routes (PUN:/MUM:/NSK: ids, stop_type, hi/mr names)
  3. build_headways.py     median gaps per route, stop, hour, day type
  4. load_fares.py         fare_rules
  5. load_gazetteer.py, load_auto_stands.py, load_osm_features.py (per city), load_holidays.py (once)
  6. seed_db.py            demo user u_demo (+ COEP saved as college, default preferences)
  DB steps run in the api container by default (psycopg's libpq is blocked in the Windows venv; see PROGRESS.md
  Known issues). -Local runs them with .venv python instead (Linux/CI or once libpq is on PATH).
.EXAMPLE
  .\scripts\load_all.ps1                       # all three cities, data already downloaded
  .\scripts\load_all.ps1 -Download             # download/build the data first
  .\scripts\load_all.ps1 -City nashik
#>
param(
    [ValidateSet('all', 'pune', 'mumbai', 'nashik')]
    [string]$City = 'all',
    [switch]$Download,
    [switch]$Local
)

$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
Set-Location $repo
$py = Join-Path $repo '.venv\Scripts\python.exe'
$dl = 'ml/TravelAI/04_notebooks/data_download'
$cities = if ($City -eq 'all') { @('pune', 'mumbai', 'nashik') } else { @($City) }

function Invoke-Native([string]$exe, [string[]]$argList) {
    $ErrorActionPreference = 'Continue'
    & $exe @argList
    if ($LASTEXITCODE -ne 0) { throw "failed ($LASTEXITCODE): $exe $($argList -join ' ')" }
}

function Invoke-Api([string[]]$argList) {
    Invoke-Native 'docker' (@('compose', 'run', '--rm', '--no-deps', '-v', "${repo}:/srv", 'api', 'python') + $argList)
}

function Invoke-Db([string[]]$argList) {
    if ($Local) { Invoke-Native $py $argList } else { Invoke-Api $argList }
}

if ($Download) {
    Invoke-Native 'docker' @('compose', 'build', 'api')
    foreach ($c in $cities) {
        Write-Output "== 0. data_download ($c)"
        # osmium-tool + pyosmium from the Debian repository; no double quotes (Windows PowerShell strips them)
        $osm = "set -e; apt-get update -qq >/dev/null; apt-get install -y -qq python3 python3-pyosmium python3-httpx osmium-tool >/dev/null; cd $dl; python3 d3_osm.py --city $c --clip; python3 d3_osm.py --city $c --extract --engine pyosmium; python3 d2b_osm_lines.py --city $c"
        Invoke-Native 'docker' @('run', '--rm', '-v', "${repo}:/srv", '-w', '/srv', 'debian:bookworm-slim', 'sh', '-c', $osm)
        $op = @{ pune = 'pmpml'; mumbai = 'best'; nashik = 'nashik' }[$c]
        Invoke-Api @("$dl/d1_gtfs.py", '--operator', $op)
        Invoke-Api @("$dl/d2_metro_rail.py", '--city', $c)
        Invoke-Api @("$dl/d5_gazetteer.py", '--city', $c)
        Invoke-Api @("$dl/d11_auto_stands.py", '--city', $c)
        Invoke-Api @("$dl/d12_safety.py", '--city', $c)
    }
    Invoke-Api @("$dl/d4_fares.py")
    Invoke-Api @("$dl/d7_holidays.py")
}

Write-Output '== 1. OTP graph: .\tasks.ps1 otp (copies the GTFS zips and OSM extracts into routing/). Skipped.'

if (-not $Local) {
    Invoke-Native 'docker' @('compose', 'up', '-d', '--wait', 'postgres', 'redis')
    Invoke-Native 'docker' @('compose', 'build', 'api')
}
Write-Output '== migrate'
if ($Local) { Invoke-Native $py @('-m', 'alembic', 'upgrade', 'head') } else { Invoke-Db @('-m', 'alembic', 'upgrade', 'head') }

foreach ($c in $cities) {
    Write-Output "== 2. load_gtfs ($c)";        Invoke-Db @('scripts/load_gtfs.py', '--city', $c)
    Write-Output "== 3. build_headways ($c)";   Invoke-Db @('scripts/build_headways.py', '--city', $c)
    Write-Output "== 4. load_fares ($c)";       Invoke-Db @('scripts/load_fares.py', '--city', $c)
    Write-Output "== 5. gazetteer, auto stands, OSM features ($c)"
    Invoke-Db @('scripts/load_gazetteer.py', '--city', $c)
    Invoke-Db @('scripts/load_auto_stands.py', '--city', $c)
    Invoke-Db @('scripts/load_osm_features.py', '--city', $c)
}
Write-Output '== 5. holidays (all cities)';  Invoke-Db @('scripts/load_holidays.py')
Write-Output '== 6. seed_db';                Invoke-Db @('scripts/seed_db.py')
Write-Output "== done: data loaded for $($cities -join ', ')"
