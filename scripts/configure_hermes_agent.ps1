# SPDX-License-Identifier: Apache-2.0
<#
.SYNOPSIS
  Configura Hermes Agent (%LOCALAPPDATA%\hermes) per collegarsi a HyperSpace (/v1 + /mcp).

.DESCRIPTION
  Perimetro:
  - In modalita' predefinita (senza -Apply) esegue un DRY-RUN: controlla i percorsi,
    verifica la raggiungibilita' di Control Plane /v1 e /mcp/status e mostra cosa verrebbe scritto.
  - Con -Apply:
      1. Genera un token MCP casuale da 64 caratteri esadecimali (se non presente).
      2. Aggiorna MCP_ENABLED, MCP_CLIENTS (aggiungendo/aggiornando solo il client "hermes")
         e MCP_CLIENT_TOOLS (profilo sicuro predefinito) nel file .env del repository.
      3. Scrive %LOCALAPPDATA%\hermes\config.yaml (con backup .bak se esiste) e
         HYPERSPACE_MCP_TOKEN in %LOCALAPPDATA%\hermes\.env senza mai stampare il segreto.

.EXAMPLE
  .\scripts\configure_hermes_agent.ps1
  .\scripts\configure_hermes_agent.ps1 -Apply
  .\scripts\configure_hermes_agent.ps1 -Apply -DirectOmen
#>
param(
    [string]$ControlPlaneUrl = "http://127.0.0.1:8085",
    [string]$OmenUrl = "http://100.104.238.125:8889",
    [string]$ModelName = "gemma-4-26B-A4B-it-UD-Q4_K_XL",
    [string]$ToolsAllowlist = "omega_query,omega_store,get_mesh_status,web_search,web_fetch",
    [string]$HermesHome = $(if ($env:HERMES_HOME) { $env:HERMES_HOME } else { Join-Path $env:LOCALAPPDATA "hermes" }),
    [switch]$DirectOmen,
    [switch]$Apply
)

$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $PSScriptRoot
$repoEnvPath = Join-Path $repoRoot ".env"
$hermesConfigPath = Join-Path $HermesHome "config.yaml"
$hermesEnvPath = Join-Path $HermesHome ".env"
$cpBase = $ControlPlaneUrl.TrimEnd("/")
$modelBaseUrl = if ($DirectOmen) { "$($OmenUrl.TrimEnd('/'))/v1" } else { "$cpBase/v1" }
$mcpUrl = "$cpBase/mcp"

function New-HexToken {
    $bytes = New-Object byte[] 32
    [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    return (-join ($bytes | ForEach-Object { "{0:x2}" -f $_ }))
}

function Get-EnvValue([string]$Path, [string]$Key) {
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { return $null }
    foreach ($line in (Get-Content -LiteralPath $Path -Encoding UTF8)) {
        if ($line -match "^\s*$([regex]::Escape($Key))\s*=\s*(.*)$") {
            return $Matches[1].Trim().Trim('"').Trim("'")
        }
    }
    return $null
}

function Set-EnvLine([string]$Path, [string]$Key, [string]$Value, [switch]$Quote) {
    $formatted = if ($Quote) { "$Key=`"$Value`"" } else { "$Key=$Value" }
    $lines = if (Test-Path -LiteralPath $Path -PathType Leaf) {
        @(Get-Content -LiteralPath $Path -Encoding UTF8)
    } else {
        @()
    }
    $updated = $false
    for ($i = 0; $i -lt $lines.Count; $i++) {
        if ($lines[$i] -match "^\s*$([regex]::Escape($Key))\s*=") {
            $lines[$i] = $formatted
            $updated = $true
            break
        }
    }
    if (-not $updated) {
        $lines += $formatted
    }
    $parent = Split-Path -Parent $Path
    if ($parent -and -not (Test-Path -LiteralPath $parent)) {
        New-Item -ItemType Directory -Path $parent -Force | Out-Null
    }
    Set-Content -LiteralPath $Path -Value $lines -Encoding UTF8
}

function Merge-SemicolonEntry([string]$Existing, [string]$ClientName, [string]$ClientValue) {
    $entries = [System.Collections.Generic.List[string]]::new()
    $found = $false
    if ($Existing) {
        foreach ($part in ($Existing -split ";")) {
            $trimmed = $part.Trim()
            if (-not $trimmed) { continue }
            if ($trimmed -match "^$([regex]::Escape($ClientName))=") {
                $entries.Add("$ClientName=$ClientValue")
                $found = $true
            } else {
                $entries.Add($trimmed)
            }
        }
    }
    if (-not $found) {
        $entries.Add("$ClientName=$ClientValue")
    }
    return ($entries -join ";")
}

Write-Host "[hermes-setup] Modalita': $(if ($Apply) { 'APPLY (scrittura attiva)' } else { 'DRY-RUN (usa -Apply per scrivere)' })" -ForegroundColor Cyan
Write-Host "[hermes-setup] HERMES_HOME : $HermesHome"
Write-Host "[hermes-setup] Model URL   : $modelBaseUrl ($ModelName)"
Write-Host "[hermes-setup] MCP URL     : $mcpUrl"
Write-Host "[hermes-setup] MCP Tools   : $ToolsAllowlist"

# Verifica non bloccante degli endpoint locali
try {
    $mcpStatus = Invoke-RestMethod -Uri "$cpBase/mcp/status" -Method Get -TimeoutSec 3
    Write-Host "[hermes-setup] /mcp/status raggiungibile (enabled=$($mcpStatus.enabled))" -ForegroundColor Green
} catch {
    Write-Host "[hermes-setup] Avviso: $cpBase/mcp/status non raggiungibile ora (avvia/riavvia il Control Plane dopo -Apply)." -ForegroundColor Yellow
}

if (-not $Apply) {
    Write-Host "[hermes-setup] Nessun file modificato. Riesegui con -Apply per applicare la configurazione." -ForegroundColor Yellow
    exit 0
}

# Riutilizza il token gia' presente in %LOCALAPPDATA%\hermes\.env se valido (>= 32 char), altrimenti genera
$existingToken = Get-EnvValue -Path $hermesEnvPath -Key "HYPERSPACE_MCP_TOKEN"
$token = if ($existingToken -and $existingToken.Length -ge 32) { $existingToken } else { New-HexToken }

# 1. Aggiorna .env del Control Plane senza rimuovere altri client MCP
$existingClients = Get-EnvValue -Path $repoEnvPath -Key "MCP_CLIENTS"
$existingTools = Get-EnvValue -Path $repoEnvPath -Key "MCP_CLIENT_TOOLS"
$mergedClients = Merge-SemicolonEntry -Existing $existingClients -ClientName "hermes" -ClientValue $token
$mergedTools = Merge-SemicolonEntry -Existing $existingTools -ClientName "hermes" -ClientValue $ToolsAllowlist

Set-EnvLine -Path $repoEnvPath -Key "MCP_ENABLED" -Value "true"
Set-EnvLine -Path $repoEnvPath -Key "MCP_CLIENTS" -Value $mergedClients -Quote
Set-EnvLine -Path $repoEnvPath -Key "MCP_CLIENT_TOOLS" -Value $mergedTools -Quote
Write-Host "[hermes-setup] Aggiornato $repoEnvPath (MCP_ENABLED + client 'hermes' in MCP_CLIENTS/MCP_CLIENT_TOOLS)." -ForegroundColor Green

# 2. Scrive token in %LOCALAPPDATA%\hermes\.env (mai stampato)
if (-not (Test-Path -LiteralPath $HermesHome)) {
    New-Item -ItemType Directory -Path $HermesHome -Force | Out-Null
}
Set-EnvLine -Path $hermesEnvPath -Key "HYPERSPACE_MCP_TOKEN" -Value $token
Write-Host "[hermes-setup] Token MCP scritto in $hermesEnvPath (redatto)." -ForegroundColor Green

# 3. Backup + scrittura %LOCALAPPDATA%\hermes\config.yaml
if (Test-Path -LiteralPath $hermesConfigPath -PathType Leaf) {
    $backupPath = "$hermesConfigPath.bak.$(Get-Date -Format 'yyyyMMdd-HHmmss')"
    Copy-Item -LiteralPath $hermesConfigPath -Destination $backupPath
    Write-Host "[hermes-setup] Backup config precedente: $backupPath" -ForegroundColor DarkGray
}

$yamlContent = @"
# Generato da scripts/configure_hermes_agent.ps1 (nessun segreto in chiaro)
model:
  provider: "custom"
  base_url: "$modelBaseUrl"
  default: "$ModelName"
  api_key: "hyperspace-local"
  context_length: 32768

mcp_servers:
  hyperspace:
    url: "$mcpUrl"
    headers:
      Authorization: "Bearer `${HYPERSPACE_MCP_TOKEN}"
"@
Set-Content -LiteralPath $hermesConfigPath -Value $yamlContent -Encoding UTF8
Write-Host "[hermes-setup] Scritto $hermesConfigPath." -ForegroundColor Green

Write-Host ""
Write-Host "Prossimi passi:" -ForegroundColor Cyan
Write-Host "  1. Riavvia il Control Plane per ricaricare .env (es. docker compose -f docker-compose.windows.yml up -d control-plane)"
Write-Host "  2. Verifica la connessione:"
Write-Host "       python scripts\diagnostics\hermes_mcp_probe.py --base-url $cpBase"
Write-Host "       hermes mcp test hyperspace"
