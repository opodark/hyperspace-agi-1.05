# SPDX-License-Identifier: Apache-2.0
# One-click installer & API server launcher for ACE-Step 1.5 (MIT) on HP OMEN (Windows 11 + RTX 3070 8 GB).
param(
    [string]$InstallDir = "C:\ace-step-1.5",
    [int]$Port = 8001,
    [switch]$InstallOnly
)

$ErrorActionPreference = "Continue"

if (-not (Test-Path $InstallDir)) {
    Write-Host "[ACE-STEP-1.5] Cloning ACE-Music/ACE-Step-1.5 into $InstallDir..." -ForegroundColor Cyan
    git clone https://github.com/ACE-Music/ACE-Step-1.5.git $InstallDir
    if ($LASTEXITCODE -ne 0) { throw "git clone failed" }
}

Set-Location $InstallDir

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Write-Host "[ACE-STEP-1.5] Installing uv..." -ForegroundColor Yellow
    pip install -U uv
}

Write-Host "[ACE-STEP-1.5] Syncing Python environment with uv..." -ForegroundColor Cyan
uv sync
if ($LASTEXITCODE -ne 0) { throw "uv sync failed" }

# Open Windows Firewall port 8001 if running elevated
try {
    $rule = Get-NetFirewallRule -DisplayName "ACE-Step-1.5-$Port" -ErrorAction SilentlyContinue
    if (-not $rule) {
        New-NetFirewallRule -DisplayName "ACE-Step-1.5-$Port" -Direction Inbound -Protocol TCP -LocalPort $Port -Action Allow | Out-Null
        Write-Host "[ACE-STEP-1.5] Firewall rule opened for TCP/$Port." -ForegroundColor Green
    }
} catch {
    Write-Warning "[ACE-STEP-1.5] Run PowerShell as Administrator once to open firewall port $Port."
}

if ($InstallOnly) {
    Write-Host "[ACE-STEP-1.5] Install complete." -ForegroundColor Green
    exit 0
}

Write-Host "[ACE-STEP-1.5] Starting acestep-api on http://0.0.0.0:$Port (offload-safe for 8 GB VRAM)..." -ForegroundColor Green
uv run acestep-api --host 0.0.0.0 --port $Port
