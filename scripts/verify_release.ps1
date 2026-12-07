param(
    [switch]$IncludeDockerConfig
)

$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $repoRoot
$env:TMP = Join-Path $repoRoot "tmp"
$env:TEMP = $env:TMP
$env:npm_config_cache = Join-Path $repoRoot "cache\npm"
$env:PIP_CACHE_DIR = Join-Path $repoRoot "cache\pip"

& .\.venv\Scripts\python.exe -m ruff check . `
    --exclude work,outputs,docs,web/node_modules,web/dist
if ($LASTEXITCODE -ne 0) { throw "Ruff failed" }

& .\.venv\Scripts\python.exe -m pytest
if ($LASTEXITCODE -ne 0) { throw "Tests failed" }

npm run build --prefix web
if ($LASTEXITCODE -ne 0) { throw "Frontend build failed" }

if ($IncludeDockerConfig) {
    docker compose config -q
    if ($LASTEXITCODE -ne 0) { throw "Docker Compose config failed" }
}

git status --short --branch
Write-Output "Release verification complete."
