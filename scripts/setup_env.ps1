# VisionTrack AI — Environment Setup (PowerShell)
# Keeps virtual environment and all package/model caches inside the workspace on D:\
# so C:\ disk space is not consumed.
param(
    [switch]$CpuOnly
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$CacheRoot = Join-Path $Root ".cache"
foreach ($dir in @("pip", "torch", "ultralytics", "tmp", "npm", "matplotlib")) {
    New-Item -ItemType Directory -Force -Path (Join-Path $CacheRoot $dir) | Out-Null
}
New-Item -ItemType Directory -Force -Path (Join-Path $Root "models\weights") | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $Root "storage\uploads") | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $Root "storage\outputs") | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $Root "reports\generated") | Out-Null

$env:PIP_CACHE_DIR = Join-Path $CacheRoot "pip"
$env:TORCH_HOME = Join-Path $CacheRoot "torch"
$env:YOLO_CONFIG_DIR = Join-Path $CacheRoot "ultralytics"
$env:MPLCONFIGDIR = Join-Path $CacheRoot "matplotlib"
$env:TEMP = Join-Path $CacheRoot "tmp"
$env:TMP = Join-Path $CacheRoot "tmp"
$env:NPM_CONFIG_CACHE = Join-Path $CacheRoot "npm"

if (-not (Test-Path (Join-Path $Root ".venv\Scripts\python.exe"))) {
    Write-Host "Creating Python 3.12 virtual environment at .venv..."
    py -3.12 -m venv (Join-Path $Root ".venv")
}

$Pip = Join-Path $Root ".venv\Scripts\pip.exe"
$Py = Join-Path $Root ".venv\Scripts\python.exe"

& $Py -m pip install --upgrade pip

if ($CpuOnly) {
    Write-Host "Installing CPU-only PyTorch..."
    & $Pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
} else {
    Write-Host "Installing CUDA 12.8 PyTorch (with automatic CPU fallback at runtime)..."
    & $Pip install torch torchvision --index-url https://download.pytorch.org/whl/cu128
}

Write-Host "Installing VisionTrack AI Python dependencies..."
& $Pip install -r (Join-Path $Root "requirements-dev.txt")

Write-Host "Verifying PyTorch device detection..."
& $Py -c "import torch; print('torch:', torch.__version__, 'cuda_available:', torch.cuda.is_available(), 'device:', torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'cpu')"
