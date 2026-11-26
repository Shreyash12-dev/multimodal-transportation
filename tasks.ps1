<#
.SYNOPSIS
  Windows task runner with the same targets as the Makefile.
.EXAMPLE
  .\tasks.ps1 test
#>
param(
    [Parameter(Position = 0)]
    [ValidateSet('setup', 'run', 'test', 'lint', 'schemas', 'seed', 'demo', 'up', 'down', 'help')]
    [string]$Task = 'help'
)

$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$py = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path $py) -and $Task -notin @('setup', 'up', 'down', 'help')) {
    throw "Missing .venv. Run: .\tasks.ps1 setup"
}

function Invoke-Step([string]$exe, [string[]]$argList) {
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
    'run'    { Invoke-Step $py @('-m', 'uvicorn', 'app.main:app', '--reload', '--port', '8000') }
    'test'    { Invoke-Step $py @('-m', 'pytest', '-q') }
    'lint'    {
        Invoke-Step $py @('-m', 'ruff', 'check', '.')
        Invoke-Step $py @('-m', 'ruff', 'format', '--check', '.')
        Invoke-Step $py @('-m', 'mypy', 'app', 'scripts', 'ml/serving', 'ml/scripts')
    }
    'schemas' { Invoke-Step $py @('scripts/export_schemas.py') }
    'seed'    { Invoke-Step $py @('scripts/seed_db.py') }
    'demo'    { Invoke-Step $py @('scripts/run_demo.py') }
    'up'      { Invoke-Step 'docker' @('compose', 'up', '-d', 'postgres', 'redis') }
    'down'    { Invoke-Step 'docker' @('compose', 'down') }
    'help'    { Write-Output 'Targets: setup, run, test, lint, schemas, seed, demo, up, down' }
}
