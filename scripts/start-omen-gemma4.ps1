# SPDX-License-Identifier: Apache-2.0
# One-click keyless launcher for Gemma 4 26B (MoE) via llama-server on Windows (OMEN RTX 3070 8 GB + 32 GB RAM).
param(
    [int]$Port = 8889,
    [int]$Ctx = 16384,
    [int]$Ngl = 16,
    [string]$ModelPattern = "*gemma*26*.gguf"
)

$ErrorActionPreference = "Continue"
$candidates = @(
    "C:\llama\llama-server.exe",
    "$env:USERPROFILE\.unsloth\llama.cpp\build\bin\Release\llama-server.exe"
)
$srv = $candidates | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $srv) {
    $srv = (Get-ChildItem -Path $env:USERPROFILE,$env:LOCALAPPDATA -Recurse -Filter "llama-server.exe" -ErrorAction SilentlyContinue | Where-Object { $_.FullName -notmatch "\\.docker\\" } | Select-Object -First 1).FullName
}
$gguf = (Get-ChildItem -Path $env:USERPROFILE -Recurse -Filter $ModelPattern -ErrorAction SilentlyContinue | Where-Object { $_.Name -notmatch "mmproj|dflash" } | Select-Object -First 1).FullName

if (-not $srv) { throw "llama-server.exe non trovato (escluso .docker)" }
if (-not $gguf) { throw "Nessun GGUF trovato con pattern '$ModelPattern' in $env:USERPROFILE" }

Write-Host "[OMEN-GEMMA4] Server : $srv" -ForegroundColor Cyan
Write-Host "[OMEN-GEMMA4] Model  : $gguf" -ForegroundColor Cyan
Write-Host "[OMEN-GEMMA4] Listen : http://0.0.0.0:$Port (keyless, ctx=$Ctx, ngl=$Ngl, np=1)" -ForegroundColor Green

& $srv -m $gguf --host 0.0.0.0 --port $Port -c $Ctx -ngl $Ngl -np 1 -fa on -ctk q8_0 -ctv q8_0 -t 8 --fit off --reasoning-budget 0
