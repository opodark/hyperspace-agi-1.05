# SPDX-License-Identifier: Apache-2.0
# scripts/sync-node.ps1
# Allinea un nodo Windows (ASUS / OMEN) a origin/main e ricostruisce CP + Node
# senza conflitti su AGENT-LOG.md / opencode.jsonc e senza dover ricordare i nomi
# dei servizi del compose attivo.
#
# Uso:
#   .\scripts\sync-node.ps1
#   .\scripts\sync-node.ps1 -NoBuild

param(
    [switch]$NoBuild
)

# Su PowerShell 5.1 "$ErrorActionPreference = 'Stop'" trasforma anche i warning
# su stderr di git/docker in NativeCommandError: usiamo "Continue" + $LASTEXITCODE.
$ErrorActionPreference = "Continue"
$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
Set-Location $RepoRoot

Write-Host "[SYNC] Repo: $RepoRoot" -ForegroundColor Cyan

# 1. Backup eventuale opencode.jsonc locale
$OpenCodeBackup = $null
if (Test-Path "opencode.jsonc") {
    $OpenCodeBackup = Join-Path $env:TEMP ("opencode_" + [guid]::NewGuid().ToString("N") + ".jsonc.bak")
    Copy-Item "opencode.jsonc" $OpenCodeBackup -Force
}

# 2. Riallineamento pulito a origin/main (niente conflitti su AGENT-LOG.md / opencode.jsonc)
if (Test-Path ".git\MERGE_HEAD") {
    git merge --abort
}
$prevEap = $ErrorActionPreference
$ErrorActionPreference = "Continue"
git update-index --no-skip-worktree opencode.jsonc AGENT-LOG.md 2>$null | Out-Null
$ErrorActionPreference = $prevEap
git fetch origin
if ($LASTEXITCODE -ne 0) { throw "git fetch origin fallito (exit $LASTEXITCODE)" }
git reset --hard origin/main
if ($LASTEXITCODE -ne 0) { throw "git reset --hard origin/main fallito (exit $LASTEXITCODE)" }

# 3. Ripristina opencode.jsonc locale e nascondilo da git
if ($OpenCodeBackup -and (Test-Path $OpenCodeBackup)) {
    Move-Item $OpenCodeBackup "opencode.jsonc" -Force
    $prevEap = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    git update-index --skip-worktree opencode.jsonc 2>$null | Out-Null
    $ErrorActionPreference = $prevEap
    Write-Host "[SYNC] opencode.jsonc locale preservato (--skip-worktree)." -ForegroundColor DarkGray
}

# 4. Rileva automaticamente i nomi dei servizi del compose attivo su questa macchina
$Services = @(docker compose config --services 2>$null)
$Targets = @()
if ($Services -contains "hyperspace-core") {
    $Targets += "hyperspace-core"
} elseif ($Services -contains "control-plane") {
    $Targets += "control-plane"
}
if ($Services -contains "hyperspace-node-1") {
    $Targets += "hyperspace-node-1"
} elseif ($Services -contains "node-1") {
    $Targets += "node-1"
}

if ($Targets.Count -eq 0) {
    throw "Nessun servizio Control Plane o Node trovato in 'docker compose config --services'."
}

Write-Host "[SYNC] Servizi rilevati: $($Targets -join ', ')" -ForegroundColor Cyan

# 5. Ricostruisci e avvia i container
if ($NoBuild) {
    docker compose up -d @Targets
} else {
    docker compose up -d --build @Targets
}
if ($LASTEXITCODE -ne 0) { throw "docker compose up fallito (exit $LASTEXITCODE)" }

# 6. Verifica rapida /health e /failover/status
Start-Sleep -Seconds 3
try {
    $Health = Invoke-RestMethod -Uri "http://127.0.0.1:8085/health" -TimeoutSec 5
    Write-Host "[SYNC] /health OK -> role=$($Health.cp_role) failover=$($Health.failover_active) nodes=$($Health.nodes_active) memories=$($Health.memories)" -ForegroundColor Green
} catch {
    Write-Warning "[SYNC] /health non ancora pronto: $_"
}
