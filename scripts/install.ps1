# Sado o'rnatish skripti (Windows). Hamma narsa loyiha papkasi ichiga o'rnatiladi:
#   .tools\python  - Python 3.11
#   .tools\uv-cache - paketlar keshi
#   .venv          - virtual muhit
# Ishga tushirish:  powershell -ExecutionPolicy Bypass -File scripts\install.ps1
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$env:UV_PYTHON_INSTALL_DIR = "$root\.tools\python"
$env:UV_CACHE_DIR = "$root\.tools\uv-cache"
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) { winget install --id astral-sh.uv -e }
uv python install 3.11
if (-not (Test-Path "$root\.venv")) { uv venv "$root\.venv" --python 3.11 }
uv pip install --python "$root\.venv\Scripts\python.exe" -r "$root\requirements.lock"
# torch faqat PyTorch indeksidan, xesh tekshiruvi bilan, bog'liqliklarsiz (ular yuqorida PyPI dan) —
# indekslar aralashmaydi (dependency confusion yo'q)
uv pip install --python "$root\.venv\Scripts\python.exe" -r "$root\requirements-torch.lock" `
    --index-url https://download.pytorch.org/whl/cu132 --require-hashes --no-deps
& "$root\.venv\Scripts\python.exe" "$root\scripts\download_models.py"
& "$root\.venv\Scripts\python.exe" "$root\scripts\make_icon.py"
& "$root\scripts\make_shortcut.ps1"
Write-Host "Tayyor. Ish stolidagi 'Sado' yorlig'ini bosing."
