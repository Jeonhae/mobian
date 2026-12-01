$ErrorActionPreference = "Stop"
Push-Location (Join-Path $PSScriptRoot "..")
try {
    New-Item -ItemType Directory -Force -Path build | Out-Null

    uv sync --frozen --extra dev
    if ($LASTEXITCODE -ne 0) {
        throw "uv sync failed ($LASTEXITCODE)"
    }

    # --collect-data already includes the assets; keep --add-data as an explicit guarantee.
    # The icon and --add-data sources must be absolute: PyInstaller resolves
    # relative paths against --specpath (build/), not the working directory.
    $icon = (Resolve-Path "src/mobian/assets/mobian.ico").Path
    $assets = (Resolve-Path "src/mobian/assets").Path
    # Defense-in-depth: PIL optionally imports numpy; keep it out even if present in a dev env.
    uv run pyinstaller --noconfirm --clean --onedir --windowed --name mobian `
        --icon "$icon" `
        --add-data "$assets;mobian/assets" `
        --specpath build `
        --paths src `
        --collect-data mobian `
        --exclude-module numpy `
        --collect-all winrt `
        src/mobian/__main__.py
    if ($LASTEXITCODE -ne 0) {
        throw "pyinstaller failed ($LASTEXITCODE)"
    }
} finally {
    Pop-Location
}
Write-Host "Built dist/mobian/mobian.exe"
