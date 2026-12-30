# VisionTrack AI — Local Development Launcher (PowerShell)
# Starts FastAPI backend (port 8000) and Vite React frontend (port 5173) with D:\ caches.
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$CacheRoot = Join-Path $Root ".cache"
$env:PIP_CACHE_DIR = Join-Path $CacheRoot "pip"
$env:TORCH_HOME = Join-Path $CacheRoot "torch"
$env:YOLO_CONFIG_DIR = Join-Path $CacheRoot "ultralytics"
$env:MPLCONFIGDIR = Join-Path $CacheRoot "matplotlib"
$env:TEMP = Join-Path $CacheRoot "tmp"
$env:TMP = Join-Path $CacheRoot "tmp"
$env:NPM_CONFIG_CACHE = Join-Path $CacheRoot "npm"

$Alembic = Join-Path $Root ".venv\Scripts\alembic.exe"
$Uvicorn = Join-Path $Root ".venv\Scripts\uvicorn.exe"

Write-Host "Running database migrations..."
& $Alembic -c (Join-Path $Root "backend\alembic.ini") upgrade head

Write-Host "Starting backend on http://127.0.0.1:8000 ..."
$backend = Start-Process -FilePath $Uvicorn -ArgumentList "backend.main:app", "--host", "127.0.0.1", "--port", "8000" -WorkingDirectory $Root -PassThru -NoNewWindow

try {
    Write-Host "Starting frontend on http://localhost:5173 ..."
    Set-Location (Join-Path $Root "frontend")
    npm run dev
} finally {
    if ($backend -and -not $backend.HasExited) {
        Write-Host "Stopping backend..."
        Stop-Process -Id $backend.Id -Force
    }
}
