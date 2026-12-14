param([string]$Python = "python")
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
if (-not (Test-Path ".env")) { Copy-Item ".env.example" ".env" }
if (-not (Test-Path ".venv312/Scripts/python.exe")) {
    & $Python -c "import sys; assert (3, 12) <= sys.version_info[:2] <= (3, 13), 'Use Python 3.12 or 3.13 with -Python'"
    if ($LASTEXITCODE) { throw "Choose a compatible interpreter with -Python C:/path/to/python.exe." }
    & $Python -m venv .venv312
    if ($LASTEXITCODE) { throw "Virtual environment creation failed." }
}
$pythonExe = Resolve-Path ".venv312/Scripts/python.exe"
& $pythonExe -m pip install -r requirements.txt --cache-dir .runtime/pip-cache
if ($LASTEXITCODE) { throw "Python dependency installation failed." }
npm.cmd --prefix frontend ci --cache .runtime/npm-cache
if ($LASTEXITCODE) { throw "Frontend dependency installation failed." }
& $pythonExe -m experiments.dataset
if ($LASTEXITCODE) { throw "Data generation failed." }
if (-not (Test-Path "models/selected.joblib")) {
    & $pythonExe -m experiments.train
    if ($LASTEXITCODE) { throw "Training failed." }
}
Write-Output "Setup complete. Run start.bat to open the local services."
