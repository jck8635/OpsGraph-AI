param([switch]$E2E)
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
$pythonExe = Resolve-Path ".venv312/Scripts/python.exe"
$testTemp = ".runtime/pytest-" + [guid]::NewGuid().ToString("N")
& $pythonExe -m pytest -q -p no:cacheprovider --basetemp $testTemp
if ($LASTEXITCODE) { throw "Backend tests failed." }
npm.cmd --prefix frontend run build
if ($LASTEXITCODE) { throw "Frontend build failed." }
if ($E2E) {
    $env:OPSGRAPH_PYTHON = "$pythonExe"
    npm.cmd --prefix frontend run test:e2e
    if ($LASTEXITCODE) { throw "E2E tests failed." }
}
