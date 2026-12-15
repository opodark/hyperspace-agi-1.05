# SPDX-License-Identifier: Apache-2.0
# Verifica/setup Strata per accesso via Tailscale (ASUS e OMEN).
#
# Come funziona Strata Desktop (verificato sul sorgente, Niko1221/Strata 0.2.x):
# - La porta dell'app (default 47831) ascolta SOLO su 127.0.0.1: l'app desktop
#   forza STRATA_BIND=127.0.0.1 avviando l'host Node (src-tauri/src/main.rs),
#   quindi NON si puo' widenare da ambiente o file di config.
# - L'accesso dagli altri dispositivi passa dal listener "Share on local
#   network" (schermata Serving dell'app): bind 0.0.0.0 sulla porta PORT+1
#   (default 47832, variabile STRATA_SHARE_PORT; app/host/server/index.mjs
#   riga 1144), servono solo /v1/models, /v1/chat/completions, /v1/messages,
#   /v1/responses. La scelta survive ai riavvii (shareOnStart).
# - Il firewall deve allowing in ingresso TCP verso la porta di sharing dalla
#   sola rete Tailscale (100.64.0.0/10), mai su Internet.
#
# Uso (su OGNI nodo Windows):
#   powershell -ExecutionPolicy Bypass -File scripts\setup-strata-tailscale.ps1
#   (la verifica funziona anche senza admin; la regola firewall richiede admin)
# Documentazione: docs/strata-tailscale-setup.md

[CmdletBinding()]
param(
    [int]$SharePort = 47832   # porta di sharing Strata = porta app (47831) + 1
)

Write-Host "=== Strata via Tailscale: verifica ===" -ForegroundColor Cyan

# 1. Tailscale attivo?
$tailscaleIP = (tailscale ip -4 2>$null | Select-Object -First 1)
if (-not $tailscaleIP) {
    Write-Host "ERRORE: Tailscale non e' attivo o non ha un IP IPv4" -ForegroundColor Red
    exit 1
}
Write-Host "Tailscale IP di questo nodo: $tailscaleIP" -ForegroundColor Green

# 2. Il listener di sharing risponde in locale? (0.0.0.0:SharePort)
$localOk = $false
try {
    $r = Invoke-WebRequest -Uri "http://127.0.0.1:$SharePort/v1/models" -TimeoutSec 6 -UseBasicParsing -ErrorAction Stop
    $localOk = ($r.StatusCode -eq 200)
} catch { }

if (-not $localOk) {
    Write-Host ""
    Write-Host "Il listener di sharing NON risponde su 127.0.0.1:$SharePort." -ForegroundColor Yellow
    Write-Host "Attivalo da Strata Desktop: schermata Serving -> bottone"
    Write-Host "\"Share on local network\" (la scelta viene ricordata ai riavvii)." -ForegroundColor Yellow
    Write-Host "Poi ri-esegui questo script." -ForegroundColor Yellow
    exit 2
}
Write-Host "Sharing Strata attivo in locale su 0.0.0.0:$SharePort" -ForegroundColor Green

# 3. Raggiungibile via Tailscale?
$tsOk = $false
try {
    $r = Invoke-WebRequest -Uri "http://${tailscaleIP}:$SharePort/v1/models" -TimeoutSec 6 -UseBasicParsing -ErrorAction Stop
    $tsOk = ($r.StatusCode -eq 200)
} catch { }

if (-not $tsOk) {
    Write-Host ""
    Write-Host "Il listener risponde in locale ma NON via Tailscale: probabile firewall." -ForegroundColor Yellow
    $isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
    if ($isAdmin) {
        $ruleName = "Strata Tailscale share $SharePort"
        if (-not (Get-NetFirewallRule -DisplayName $ruleName -ErrorAction SilentlyContinue)) {
            New-NetFirewallRule -DisplayName $ruleName `
                -Direction Inbound -Action Allow -Protocol TCP `
                -LocalPort $SharePort -RemoteAddress "100.64.0.0/10" -Profile Any `
                -Description "Strata share API: solo rete Tailscale, mai Internet" | Out-Null
            Write-Host "Regola firewall creata: $ruleName (TCP $SharePort, solo 100.64.0.0/10)" -ForegroundColor Green
        } else {
            Write-Host "Regola gia' presente: $ruleName" -ForegroundColor Yellow
        }
        try {
            $r = Invoke-WebRequest -Uri "http://${tailscaleIP}:$SharePort/v1/models" -TimeoutSec 6 -UseBasicParsing -ErrorAction Stop
            $tsOk = ($r.StatusCode -eq 200)
        } catch { }
    } else {
        Write-Host "Serve una shell da Amministratore per la regola firewall:" -ForegroundColor Yellow
        Write-Host "  New-NetFirewallRule -DisplayName 'Strata Tailscale share $SharePort' -Direction Inbound -Action Allow -Protocol TCP -LocalPort $SharePort -RemoteAddress '100.64.0.0/10' -Profile Any" -ForegroundColor Gray
    }
}

# 4. Esito
Write-Host ""
if ($tsOk) {
    Write-Host "=== OK: Strata raggiungibile dalla mesh ===" -ForegroundColor Green
    Write-Host "URL per gli altri nodi: http://${tailscaleIP}:$SharePort/v1" -ForegroundColor White
    Write-Host "Endpoint: /v1/models, /v1/chat/completions, /v1/messages, /v1/responses" -ForegroundColor Gray
    Write-Host "Nota: senza API key (Serving -> Set key) qualsiasi dispositivo del" -ForegroundColor DarkYellow
    Write-Host "tailnet puo' usare il modello. La porta $(( $SharePort - 1 )) (porta app) resta loopback-only per design." -ForegroundColor DarkYellow
} else {
    Write-Host "=== NON ancora raggiungibile via Tailscale ===" -ForegroundColor Red
    Write-Host "Verifica: Get-NetTCPConnection -State Listen -LocalPort $SharePort (deve mostrare 0.0.0.0)" -ForegroundColor Gray
    exit 3
}
