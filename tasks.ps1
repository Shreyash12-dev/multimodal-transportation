<#
.SYNOPSIS
  Windows task runner with the same targets as the Makefile.
.EXAMPLE
  .\tasks.ps1 test
.EXAMPLE
  .\tasks.ps1 otp                # one routing graph with all three cities, served on OTP_PORT
  .\tasks.ps1 load mumbai        # reference data of one city (default: all)
#>
param(
    [Parameter(Position = 0)]
    [ValidateSet('setup', 'run', 'test', 'lint', 'schemas', 'seed', 'demo', 'demo-wait', 'up', 'down', 'migrate',
                 'test-services', 'load', 'sync-drive', 'ml-train', 'otp', 'help')]
    [string]$Task = 'help',
    # load, otp
    [Parameter(Position = 1)]
    [ValidateSet('all', 'pune', 'mumbai', 'nashik')]
    [string]$City = 'all'
)

$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$py = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
# Host API port (fixed default 8001, see Ports in CLAUDE.md): environment, then .env, then the default.
$apiPort = $env:API_PORT
if (-not $apiPort -and (Test-Path '.env')) {
    $line = Select-String -Path '.env' -Pattern '^\s*API_PORT\s*=\s*(\d+)' | Select-Object -First 1
    if ($line) { $apiPort = $line.Matches[0].Groups[1].Value }
}
if (-not $apiPort) { $apiPort = '8001' }
if (-not (Test-Path $py) -and $Task -notin @('setup', 'demo-wait', 'up', 'down', 'migrate', 'test-services', 'sync-drive', 'otp', 'help')) {
    throw "Missing .venv. Run: .\tasks.ps1 setup"
}

function Invoke-Step([string]$exe, [string[]]$argList) {
    # Native tools (docker) write progress to stderr; judge them by exit code, not by stderr.
    $ErrorActionPreference = 'Continue'
    & $exe @argList
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

switch ($Task) {
    'setup'   {
        if (-not (Test-Path $py)) { Invoke-Step 'py' @('-3.11', '-m', 'venv', '.venv') }
        Invoke-Step $py @('-m', 'pip', 'install', '--upgrade', 'pip')
        Invoke-Step $py @('-m', 'pip', 'install', '-r', 'requirements.txt')
        # Windows Smart App Control blocks unsigned compiled wheels (SQLAlchemy Cython, mypyc):
        # reinstall both as pure Python. See PROGRESS.md "Known issues".
        $env:DISABLE_SQLALCHEMY_CEXT = '1'
        Invoke-Step $py @('-m', 'pip', 'install', '--no-binary', 'sqlalchemy,mypy', '--force-reinstall',
                          '--no-deps', 'sqlalchemy>=2.0,<3', 'mypy>=1.13,<2')
        if (-not (Test-Path '.env')) { Copy-Item '.env.example' '.env' }
    }
    # API from .venv on API_PORT (8001, see Ports in CLAUDE.md); stop the api container first, it uses the same port
    'run'    { Invoke-Step $py @('-m', 'uvicorn', 'app.main:app', '--reload', '--port', $apiPort) }
    'test'    { Invoke-Step $py @('-m', 'pytest', '-q') }
    'lint'    {
        Invoke-Step $py @('-m', 'ruff', 'check', '.')
        Invoke-Step $py @('-m', 'ruff', 'format', '--check', '.')
        Invoke-Step $py @('-m', 'mypy', 'app', 'scripts', 'worker', 'ml/serving', 'ml/scripts', 'ml/training')
    }
    'schemas' { Invoke-Step $py @('scripts/export_schemas.py') }
    'seed'    {
        Invoke-Step 'docker' @('compose', 'up', '-d', '--wait', 'postgres', 'redis')
        Invoke-Step 'docker' @('compose', 'run', '--rm', '--no-deps', '-v', "${PSScriptRoot}:/srv", 'api',
                               'python', 'scripts/seed_db.py')
    }
    'demo'    { Invoke-Step $py @('scripts/run_demo.py') }
    # next-bus "wait" advice with a SIMULATED live delay, in the running api container (rebuild it after a pull)
    'demo-wait' { Invoke-Step 'docker' @('compose', 'exec', '-T', 'api', 'python', 'scripts/demo_next_bus.py') }
    'up'      { Invoke-Step 'docker' @('compose', 'up', '-d', 'postgres', 'redis') }
    'down'    { Invoke-Step 'docker' @('compose', 'down') }
    # DB work runs in the Linux api container (psycopg's libpq is blocked in the Windows venv).
    'migrate' {
        Invoke-Step 'docker' @('compose', 'up', '-d', '--wait', 'postgres', 'redis')
        Invoke-Step 'docker' @('compose', 'run', '--rm', '--build', '--no-deps', 'api', 'alembic', 'upgrade', 'head')
    }
    'test-services' {
        Invoke-Step 'docker' @('compose', '--profile', 'ml', 'up', '-d', '--build', '--wait', 'postgres', 'redis', 'ml-serving')
        Invoke-Step 'docker' @('compose', '--profile', 'test', 'run', '--rm', '--build', '--no-deps',
                               '-v', "${PSScriptRoot}:/srv", '-e', 'ML_SERVING_URL=http://ml-serving:9000',
                               'tests', 'python', '-m', 'pytest', '-q', '-p', 'no:cacheprovider')
    }
    # Reference data (Backend Guide §11 order); add -Download via scripts\load_all.ps1 directly.
    'load'    { & (Join-Path $PSScriptRoot 'scripts\load_all.ps1') -City $City; if (-not $?) { exit 1 } }
    'sync-drive' { & (Join-Path $PSScriptRoot 'ml\scripts\sync_drive.ps1') }
    # ML pipeline (Phase 11): clean -> simulate -> features -> train -> compare; approval stays manual
    'ml-train' { Invoke-Step $py @('-m', 'ml.training.pipeline') }
    # OpenTripPlanner: copy GTFS + OSM into routing/<city|all>, build graph.obj, serve it on OTP_PORT (8081)
    'otp'     { & (Join-Path $PSScriptRoot 'scripts\build_otp_graph.ps1') -City $City; if (-not $?) { exit 1 } }
    'help'    { Write-Output 'Targets: setup, run, test, lint, schemas, seed, demo, demo-wait, up, down, migrate, test-services, load, sync-drive, ml-train, otp' }
}
