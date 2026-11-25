$ErrorActionPreference = "Stop"
uv sync --extra dev
uv run pyinstaller --noconfirm --clean --onedir --windowed --name mobian --paths src --collect-data mobian --collect-all PySide6 --collect-all winrt src/mobian/__main__.py
Write-Host "Built dist/mobian/mobian.exe"
