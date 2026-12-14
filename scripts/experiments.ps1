param([switch]$Database)
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
$pythonExe = Resolve-Path ".venv312/Scripts/python.exe"
& $pythonExe -m experiments.dataset
if ($LASTEXITCODE) { throw "Dataset generation failed." }
& $pythonExe -m experiments.train
if ($LASTEXITCODE) { throw "Training failed." }
$comparisons = @("rag", "algorithms", "agent", "performance")
if ($Database) { $comparisons += "database" }
foreach ($comparison in $comparisons) {
    & $pythonExe -m experiments.compare $comparison
    if ($LASTEXITCODE) { throw "Experiment failed ($comparison)." }
}
& $pythonExe -m experiments.report
if ($LASTEXITCODE) { throw "Experiment report generation failed." }
