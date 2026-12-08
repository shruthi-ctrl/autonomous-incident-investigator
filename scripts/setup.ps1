# One-shot local setup for Windows PowerShell. Makes NO paid API calls.
# Run from the repo root:  powershell -ExecutionPolicy Bypass -File scripts/setup.ps1
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
python -m venv backend\.venv
& backend\.venv\Scripts\pip.exe install -r backend\requirements.txt
Push-Location frontend; npm install; Pop-Location
if (Get-Command docker -ErrorAction SilentlyContinue) { docker build -t acii-sandbox:py sandbox } else { Write-Host "Docker not found: patch validation will report 'unverified'." }
Write-Host "Next: edit .env (LLM_PROVIDER + API key), then:"
Write-Host "  cd backend; ..\backend\.venv\Scripts\python.exe -m pytest -q"
Write-Host '  $env:STORE="memory"; ..\backend\.venv\Scripts\uvicorn.exe app.main:app --reload'
Write-Host "  cd frontend; npm run dev"
