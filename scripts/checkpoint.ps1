param(
    [Parameter(Mandatory = $false)]
    [string]$Message = "chore: checkpoint development progress"
)

$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $repoRoot

$python = Join-Path $repoRoot ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $python)) {
    $python = "python"
}

& $python -m ruff check . --exclude work,outputs,docs
if ($LASTEXITCODE -ne 0) {
    throw "Ruff checks failed; checkpoint was not committed."
}

& $python -m pytest
if ($LASTEXITCODE -ne 0) {
    throw "Tests failed; checkpoint was not committed."
}

git add -A
git diff --cached --quiet
if ($LASTEXITCODE -eq 0) {
    Write-Output "No tracked changes to commit."
    exit 0
}

git commit -m $Message
git status --short --branch
