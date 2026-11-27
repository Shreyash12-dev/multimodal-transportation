<#
.SYNOPSIS
  Load all reference data for one city in Backend Guide §11 order.
.DESCRIPTION
  0. (-Download) data_download scripts: D1 GTFS (Transitland, else build_gtfs_pune fallback), D2 templates, D3 OSM
     extract, D4 fares, D5 gazetteer, D7 holidays, D11 auto stands, D12 safety (run on the host, .venv python).
  1. OTP graph from GTFS + OSM: Phase 5 (routing/). Skipped here with a note.
  -  alembic upgrade head
  2. load_gtfs.py          stops + routes (PUN:/MUM:/NSK: ids, stop_type, hi/mr names)
  3. build_headways.py     median gaps per route, stop, hour, day type
  4. load_fares.py         fare_rules
  5. load_gazetteer.py, load_auto_stands.py, load_holidays.py, load_osm_features.py
  6. seed_db.py            demo user u_demo (+ COEP saved as college, default preferences)
  DB steps run in the api container by default (psycopg's libpq is blocked in the Windows venv; see PROGRESS.md
  Known issues). -Local runs them with .venv python instead (Linux/CI or once libpq is on PATH).
.EXAMPLE
  .\scripts\load_all.ps1                    # Pune, data already downloaded
  .\scripts\load_all.ps1 -Download          # download/build Pune data first
  .\scripts\load_all.ps1 -City pune -Local
#>
param(
    [ValidateSet('pune', 'mumbai', 'nashik')]
    [string]$City = 'pune',
    [switch]$Download,
    [switch]$Local
)

$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
Set-Location $repo
$py = Join-Path $repo '.venv\Scripts\python.exe'
$dl = 'ml/TravelAI/04_notebooks/data_download'

function Invoke-Native([string]$exe, [string[]]$argList) {
    $ErrorActionPreference = 'Continue'
    & $exe @argList
    if ($LASTEXITCODE -ne 0) { throw "failed ($LASTEXITCODE): $exe $($argList -join ' ')" }
}

function Invoke-Db([string[]]$argList) {
    if ($Local) {
        Invoke-Native $py $argList
    } else {
        Invoke-Native 'docker' (@('compose', 'run', '--rm', '--no-deps', '-v', "${repo}:/srv", 'api', 'python') + $argList)
    }
}

if ($Download) {
    Write-Output "== 0. data_download ($City)"
    $env:PYTHONIOENCODING = 'utf-8'
    $op = @{ pune = 'pmpml'; mumbai = 'best'; nashik = 'nashik' }[$City]
    Invoke-Native $py @("$dl/d1_gtfs.py", '--operator', $op)
    Invoke-Native $py @("$dl/d2_metro_rail.py", '--city', $City)
    Invoke-Native $py @("$dl/d3_osm.py", '--city', $City, '--extract')
    Invoke-Native $py @("$dl/d4_fares.py")
    Invoke-Native $py @("$dl/d5_gazetteer.py", '--city', $City)
    Invoke-Native $py @("$dl/d7_holidays.py")
    Invoke-Native $py @("$dl/d11_auto_stands.py", '--city', $City)
    Invoke-Native $py @("$dl/d12_safety.py", '--city', $City)
}

Write-Output '== 1. OTP graph: built in Phase 5 (copy interim/gtfs/*.zip + the city .osm.pbf into routing/). Skipped.'

if (-not $Local) {
    Invoke-Native 'docker' @('compose', 'up', '-d', '--wait', 'postgres', 'redis')
    Invoke-Native 'docker' @('compose', 'build', 'api')
}
Write-Output '== migrate'
if ($Local) { Invoke-Native $py @('-m', 'alembic', 'upgrade', 'head') } else { Invoke-Db @('-m', 'alembic', 'upgrade', 'head') }

Write-Output "== 2. load_gtfs ($City)";        Invoke-Db @('scripts/load_gtfs.py', '--city', $City)
Write-Output "== 3. build_headways ($City)";   Invoke-Db @('scripts/build_headways.py', '--city', $City)
Write-Output "== 4. load_fares ($City)";       Invoke-Db @('scripts/load_fares.py', '--city', $City)
Write-Output "== 5. gazetteer, auto stands, holidays, OSM features ($City)"
Invoke-Db @('scripts/load_gazetteer.py', '--city', $City)
Invoke-Db @('scripts/load_auto_stands.py', '--city', $City)
Invoke-Db @('scripts/load_holidays.py')
Invoke-Db @('scripts/load_osm_features.py', '--city', $City)
Write-Output '== 6. seed_db';                   Invoke-Db @('scripts/seed_db.py')
Write-Output "== done: $City data loaded"
