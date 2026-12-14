param([Parameter(Mandatory = $true)][ValidateSet("start", "stop")][string]$Action)
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
$root = (Get-Location).Path
$runtime = Join-Path $root ".runtime"
$state = Join-Path $runtime "services.json"

function Stop-OpsGraph {
    if (-not (Test-Path -LiteralPath $state)) { return }
    $entries = ConvertFrom-Json -InputObject (Get-Content -Raw -LiteralPath $state)
    foreach ($entry in $entries) {
        $process = Get-Process -Id $entry.Id -ErrorAction SilentlyContinue
        if ($process -and $process.StartTime.ToFileTimeUtc() -eq $entry.Started) {
            taskkill.exe /PID $entry.Id /T /F | Out-Null
            if ($LASTEXITCODE -and (Get-Process -Id $entry.Id -ErrorAction SilentlyContinue)) {
                throw "Unable to stop OpsGraph process $($entry.Id)."
            }
        }
    }
    Remove-Item -LiteralPath $state
}

if ($Action -eq "stop") { Stop-OpsGraph; exit }
if (-not (Test-Path ".venv312/Scripts/python.exe") -or -not (Test-Path "frontend/node_modules/vite/bin/vite.js")) {
    throw "Run scripts/setup.ps1 before starting OpsGraph."
}
if (Test-Path -LiteralPath $state) { throw "Run stop.bat to clear the previous service session." }
foreach ($port in @(8000, 5173)) {
    if (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue) {
        throw "Port $port is already in use. Free the port first."
    }
}
if (-not (Test-Path "models/selected.joblib")) { Write-Warning "Model file missing. The API will use the fixed threshold." }
New-Item -ItemType Directory -Force -Path $runtime | Out-Null
$services = @(
    @{Name="api"; File=(Resolve-Path ".venv312/Scripts/python.exe"); Args="-m uvicorn backend.main:app --host 127.0.0.1 --port 8000"; Directory=$root; Port=8000; Health="/api/health"},
    @{Name="ui"; File=(Get-Command node.exe).Source; Args="node_modules/vite/bin/vite.js --host 127.0.0.1"; Directory=(Join-Path $root "frontend"); Port=5173; Health="/"}
)
$processes = @()
try {
    foreach ($service in $services) {
        $process = Start-Process -FilePath $service.File -ArgumentList $service.Args -WorkingDirectory $service.Directory -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $runtime "$($service.Name).log") -RedirectStandardError (Join-Path $runtime "$($service.Name)-error.log")
        $processes += @{Id=$process.Id; Started=$process.StartTime.ToFileTimeUtc()}
        ConvertTo-Json -InputObject $processes | Set-Content -LiteralPath $state
        $ready = $false
        for ($attempt = 0; $attempt -lt 40; $attempt++) {
            if ($process.HasExited) { break }
            try {
                Invoke-WebRequest -UseBasicParsing -TimeoutSec 2 "http://127.0.0.1:$($service.Port)$($service.Health)" | Out-Null
                $ready = $true
                break
            } catch { Start-Sleep -Milliseconds 500 }
        }
        if (-not $ready) { throw "Service $($service.Name) did not start. See .runtime/$($service.Name)-error.log." }
    }
} catch {
    Stop-OpsGraph
    throw
}
Write-Output "UI http://127.0.0.1:5173   API http://127.0.0.1:8000/docs"
