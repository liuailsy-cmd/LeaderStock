$ErrorActionPreference = "Stop"
Push-Location $PSScriptRoot
try {
    $python = $env:LEADER_PYTHON
    if (-not $python) { $python = "$PSScriptRoot\..\.venv\Scripts\python.exe" }
    if (-not (Test-Path -LiteralPath $python)) { $python = "python" }
    & $python -X utf8 leader_providers.py @args
    $status = $LASTEXITCODE
} finally {
    Pop-Location
}
exit $status
