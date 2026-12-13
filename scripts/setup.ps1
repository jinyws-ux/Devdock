param(
    [switch]$AutoLaunch
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot

Write-Host "[1/3] Checking Python environment..."
$py = Get-Command python.exe -ErrorAction SilentlyContinue
if (-not $py) {
    throw "Python 3.10+ not found in PATH. Please install Python first."
}
& $py.Source --version

Write-Host "[2/3] Installing dependencies from requirements.txt..."
& $py.Source -m pip install -r (Join-Path $ProjectRoot "requirements.txt")
if ($LASTEXITCODE -ne 0) {
    throw "pip install failed with exit code $LASTEXITCODE"
}

Write-Host "[3/3] Creating Desktop shortcut..."
$shortcutScript = Join-Path $PSScriptRoot "create_shortcut.ps1"
if ($AutoLaunch) {
    & $shortcutScript -AutoLaunch
} else {
    & $shortcutScript
}

Write-Host "Setup complete! Double-click 'DevDock' on your Desktop to launch."
