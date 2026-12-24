# SPDX-License-Identifier: Apache-2.0
<#
.SYNOPSIS
  HyperSpace v1.06 — Migrazione Dockerless completa per nodi Windows (OMEN e ASUS).

.DESCRIPTION
  Configura un nodo Windows 100% nativo (zero Docker Desktop):
  - Crea una regola firewall ristretta alla sola subnet Tailscale (100.64.0.0/10)
    per la porta fissa del router dinamico :8889 (e opzionalmente :8088/:8099/:8085/:8086).
  - Rimuove vecchi portproxy obsoleti su :8889 (evita WinError 10013).
  - Registra uno Scheduled Task all'avvio di Windows per `scripts\node_v1_router.py` v2
    (che scopre automaticamente Strata, Unsloth, llama-server, Ollama, LM Studio).
  - Con -StartHub registra anche l'avvio nativo di Hub/Onboarding (`start-hub-native.ps1`).
  - Modalita' sicura: senza -Apply esegue solo DRY-RUN.

.EXAMPLE
  # Anteprima (non modifica nulla)
  .\scripts\setup-windows-dockerless.ps1

  # Applica su nodo worker (OMEN / ASUS) con auto-start router :8889
  .\scripts\setup-windows-dockerless.ps1 -Apply -RegistryUrl "http://100.x.y.z:8086"

  # Applica includendo anche Onboarding + Hub nativo + arresto Docker Desktop
  .\scripts\setup-windows-dockerless.ps1 -Apply -StartHub -StopDocker
#>
param(
    [int]$RouterPort = 8889,
    [string]$RegistryUrl = "",
    [string]$NodeId = $env:COMPUTERNAME,
    [switch]$StartHub,
    [switch]$StopDocker,
    [switch]$Apply
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Py = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $Py -PathType Leaf)) {
    $Py = (Get-Command python -ErrorAction SilentlyContinue).Source
}
if (-not $Py) { throw "Python non trovato. Installa Python 3.11+ oppure crea .venv." }

$RouterScript = Join-Path $Root "scripts\node_v1_router.py"
$HubScript = Join-Path $Root "scripts\start-hub-native.ps1"
if (-not (Test-Path -LiteralPath $RouterScript -PathType Leaf)) {
    throw "Script mancante: $RouterScript"
}

$PortsToOpen = @($RouterPort)
if ($StartHub) { $PortsToOpen += @(8085, 8086, 8088, 8099) }

Write-Host "=== HyperSpace v1.06 Windows Dockerless Setup ===" -ForegroundColor Cyan
Write-Host "Modalita'    : $(if ($Apply) { 'APPLY' } else { 'DRY-RUN (usa -Apply per applicare)' })"
Write-Host "Node ID      : $NodeId"
Write-Host "Repo Root    : $Root"
Write-Host "Python       : $Py"
Write-Host "Router Port  : $RouterPort (Tailscale-only 100.64.0.0/10)"
Write-Host "Registry URL : $(if ($RegistryUrl) { $RegistryUrl } else { 'disabilitato (locale)' })"
Write-Host "Start Hub    : $StartHub"
Write-Host "Stop Docker  : $StopDocker"

if (-not $Apply) {
    Write-Host "`n[DRY-RUN] Nessuna modifica effettuata. Riesegui in PowerShell Amministratore con -Apply." -ForegroundColor Yellow
    exit 0
}

# 1. Verifica privilegi amministratore
$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
    [Security.Principal.WindowsBuiltInRole]::Administrator
)
if (-not $isAdmin) {
    throw "Esegui PowerShell come Amministratore per firewall e Scheduled Task."
}

# 2. Arresta opzionalmente Docker Desktop per liberare 2-4 GB di RAM (vmmem)
if ($StopDocker) {
    Write-Host "[1/4] Arresto Docker Desktop..." -ForegroundColor Cyan
    Get-Process "Docker Desktop","com.docker.backend","vmmem","vmmemWSL" -ErrorAction SilentlyContinue |
        Stop-Process -Force -ErrorAction SilentlyContinue
}

# 3. Rimuove eventuale vecchio portproxy su RouterPort (evita WinError 10013)
Write-Host "[2/4] Pulizia portproxy obsoleti su :$RouterPort e regole firewall Tailscale..." -ForegroundColor Cyan
netsh interface portproxy delete v4tov4 listenaddress=0.0.0.0 listenport=$RouterPort 2>$null | Out-Null
foreach ($p in $PortsToOpen) {
    $ruleName = "HyperSpace-Tailscale-$p"
    Remove-NetFirewallRule -DisplayName $ruleName -ErrorAction SilentlyContinue
    New-NetFirewallRule -DisplayName $ruleName -Direction Inbound -Protocol TCP `
        -LocalPort $p -RemoteAddress "100.64.0.0/10" -Action Allow | Out-Null
    Write-Host "  [FW] Aperta porta :$p solo per Tailscale (100.64.0.0/10)" -ForegroundColor Green
}

# 4. Scheduled Task: node_v1_router.py v2 (auto-start + restart su crash)
Write-Host "[3/4] Registrazione Scheduled Task 'HyperSpace-Node-Router'..." -ForegroundColor Cyan
$routerArgs = "`"$RouterScript`" --host 0.0.0.0 --port $RouterPort --node-id `"$NodeId`""
if ($RegistryUrl) { $routerArgs += " --registry-url `"$RegistryUrl`"" }

$action = New-ScheduledTaskAction -Execute $Py -Argument $routerArgs -WorkingDirectory $Root
$trigger = New-ScheduledTaskTrigger -AtLogOn
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit (New-TimeSpan -Days 365)
Register-ScheduledTask -TaskName "HyperSpace-Node-Router" -Action $action -Trigger $trigger `
    -Settings $settings -Force | Out-Null
Start-ScheduledTask -TaskName "HyperSpace-Node-Router"
Write-Host "  [OK] Scheduled Task 'HyperSpace-Node-Router' registrato e avviato." -ForegroundColor Green

# 5. Opzionale: avvio Hub nativo dockerless
if ($StartHub -and (Test-Path -LiteralPath $HubScript -PathType Leaf)) {
    Write-Host "[4/4] Avvio Hub nativo dockerless..." -ForegroundColor Cyan
    & powershell -NoProfile -ExecutionPolicy Bypass -File $HubScript -Action start -BindHost "0.0.0.0"
} else {
    Write-Host "[4/4] Skip Hub nativo (passa -StartHub se questo nodo fa anche da Hub)." -ForegroundColor DarkGray
}

Write-Host "`n=== SETUP COMPLETATO ===" -ForegroundColor Green
Write-Host "Verifica da Mac o da locale:"
Write-Host "  curl http://127.0.0.1:$RouterPort/router/status"
Write-Host "  curl http://127.0.0.1:$RouterPort/v1/models"
