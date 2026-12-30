param([switch]$Offline)
$ErrorActionPreference = "Stop"
Push-Location (Split-Path -Parent $PSScriptRoot)
try {
    $python = Join-Path (Split-Path -Parent $PSScriptRoot) ".venv/Scripts/python.exe"
    if (!(Test-Path -LiteralPath $python)) {
        python -m venv .venv
        if ($LASTEXITCODE) { throw "Python environment creation failed" }
    }
    if (Get-Command uv -ErrorAction SilentlyContinue) {
        $flags = @(if ($Offline) { "--offline" })
        uv pip install --python $python -r testscript/requirements.txt @flags
    } else {
        $flags = @(if ($Offline) { "--no-index" })
        & $python -m pip install -r testscript/requirements.txt @flags
    }
    if ($LASTEXITCODE) { throw "Python dependency installation failed" }

    # pi-main supplies the source resolver. Only install the locked runtime dependencies.
    $flags = @(if ($Offline) { "--offline" })
    pnpm.cmd --dir testscript install --frozen-lockfile --ignore-scripts --node-linker=hoisted --modules-dir=../pi-main/node_modules @flags
    if ($LASTEXITCODE) { throw "Node dependency installation failed" }
    $source = "pi-main/node_modules/@earendil-works/pi-ai/dist/providers/data"
    $target = "pi-main/packages/ai/src/providers/data"
    New-Item -ItemType Directory -Force -Path $target | Out-Null
    Get-ChildItem -LiteralPath $source -Force -File | Copy-Item -Destination $target -Force
    node pi-main/packages/ai/scripts/check-model-data.ts
    if ($LASTEXITCODE) { throw "Invalid model catalog" }
    if (!(Test-Path -LiteralPath database/.env)) {
        Copy-Item -LiteralPath database/.env.example -Destination database/.env
    }
    & $python -X utf8 testscript/verify.py offline
    if ($LASTEXITCODE) { throw "Offline acceptance failed" }
} finally {
    Pop-Location
}
