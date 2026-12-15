param([string]$Python = "")
$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '..')
if (-not $Python) {
    $Python = (Resolve-Path '.venv312/Scripts/python.exe').Path
}
& $Python -c "from dotenv import load_dotenv; import os, sys, uvicorn; load_dotenv('.env.gateway'); sys.exit('Set OPSGRAPH_GATEWAY_KEY in .env.gateway') if len(os.getenv('OPSGRAPH_GATEWAY_KEY', '')) < 32 else uvicorn.run('deploy.gateway:app', host='127.0.0.1', port=19381, access_log=False)"
exit $LASTEXITCODE
