param([switch]$TearDown, [string]$OllamaModel, [switch]$AnswersOnly)
$ErrorActionPreference = "Stop"
if ($AnswersOnly -and -not $OllamaModel) { throw "Specify -OllamaModel when using -AnswersOnly." }
Set-Location (Join-Path $PSScriptRoot "..")

# These credentials are scoped to disposable local benchmark containers.
$env:POSTGRES_PASSWORD = [guid]::NewGuid().ToString("N")
$env:NEO4J_PASSWORD = [guid]::NewGuid().ToString("N")
$env:POSTGRES_DSN = "postgresql://opsgraph:$($env:POSTGRES_PASSWORD)@127.0.0.1:5433/opsgraph"
$env:NEO4J_URI = "bolt://127.0.0.1:7687"
$project = "opsgraph-bench-" + [guid]::NewGuid().ToString("N").Substring(0, 8)
$pythonExe = Resolve-Path ".venv312/Scripts/python.exe"
try {
    docker compose -p $project up -d --wait --wait-timeout 180
    if ($LASTEXITCODE) { throw "Docker Compose could not start the benchmark databases." }
    & $pythonExe -m backend.knowledge
    if ($LASTEXITCODE) { throw "Neo4j knowledge seeding failed." }
    if (-not $AnswersOnly) {
        & $pythonExe -m pytest -q -p no:cacheprovider tests/test_database.py
        if ($LASTEXITCODE) { throw "Database integration tests failed." }
        & $pythonExe -m experiments.compare database
        if ($LASTEXITCODE) { throw "Database benchmark failed." }
        & $pythonExe -m experiments.compare rag
        if ($LASTEXITCODE) { throw "Neo4j retrieval benchmark failed." }
    }
    if ($OllamaModel) {
        & $pythonExe -m experiments.rag_answers --model $OllamaModel
        if ($LASTEXITCODE) { throw "RAG answer benchmark failed." }
    }
    & $pythonExe -m experiments.report
    if ($LASTEXITCODE) { throw "Report generation failed." }
} finally {
    if ($TearDown) {
        docker compose -p $project down --volumes
    } else {
        Write-Output "Compose project $project is available until you run docker compose -p $project --env-file .env down."
    }
}
