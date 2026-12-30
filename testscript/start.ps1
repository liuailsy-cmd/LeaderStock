param(
    [ValidateSet("web","cli","market","test")][string]$Mode="web",
    [ValidateRange(1,65535)][int]$Port=8774,
    [Parameter(ValueFromRemainingArguments=$true)][string[]]$Arguments
)
$ErrorActionPreference="Stop"
Push-Location (Split-Path -Parent $PSScriptRoot)
try {
    $python = $env:LEADER_PYTHON
    if (!$python) { $python = Join-Path (Split-Path -Parent $PSScriptRoot) ".venv/Scripts/python.exe" }
    if (!(Test-Path -LiteralPath $python)) { $python = "python" }
    switch ($Mode) {
        web { & $python -X utf8 -m tools.server.main --port $Port }
        cli { & $python -X utf8 -m tools.agent.cli @Arguments }
        market { & $python -X utf8 -m tools.market @Arguments }
        test { & $python -X utf8 testscript/verify.py @Arguments }
    }
    $status = $LASTEXITCODE
} finally {
    Pop-Location
}
exit $status
