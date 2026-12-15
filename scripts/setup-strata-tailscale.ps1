# SPDX-License-Identifier: Apache-2.0
# Setup Strata per accesso via Tailscale (ASUS e OMEN).
# Espone Strata Desktop (:47831) sulla rete Tailscale: binding su tutte le
# interfacce, STRATA_ALLOWED_HOSTS e regola firewall limitata a 100.64.0.0/10
# (mai su Internet). Esegui questo script su OGNI nodo Windows che deve
# esporre Strata, come Amministratore:
#   powershell -ExecutionPolicy Bypass -File scripts\setup-strata-tailscale.ps1
# Documentazione: docs/strata-tailscale-setup.md

Write-Host "=== Setup Strata Tailscale ===" -ForegroundColor Cyan

# 1. Verifica che Tailscale sia attivo
$tailscaleIP = tailscale ip -4 2>$null
if (-not $tailscaleIP) {
    Write-Host "ERRORE: Tailscale non è attivo o non ha un IP IPv4" -ForegroundColor Red
    exit 1
}
Write-Host "Tailscale IP: $tailscaleIP" -ForegroundColor Green

# 2. Configura Strata per ascoltare su 0.0.0.0 (tutte le interfacce)
# Nota: Strata Desktop usa una variabile d'ambiente o file di config
# Verifica se esiste già una configurazione
$strataConfigPath = "$env:APPDATA\strata\config.json"
if (Test-Path $strataConfigPath) {
    Write-Host "Trovata config Strata in: $strataConfigPath" -ForegroundColor Yellow
    
    # Leggi la config esistente
    $config = Get-Content $strataConfigPath -Raw | ConvertFrom-Json
    
    # Aggiorna il binding address
    if ($config.PSObject.Properties.Name -contains "host") {
        $config.host = "0.0.0.0"
    } else {
        $config | Add-Member -NotePropertyName "host" -NotePropertyValue "0.0.0.0" -Force
    }
    
    if ($config.PSObject.Properties.Name -contains "port") {
        # Mantieni la porta esistente (47831)
    } else {
        $config | Add-Member -NotePropertyName "port" -NotePropertyValue 47831 -Force
    }
    
    # Salva la config
    $config | ConvertTo-Json -Depth 10 | Set-Content $strataConfigPath
    Write-Host "Config aggiornata: host=0.0.0.0, port=47831" -ForegroundColor Green
} else {
    Write-Host "ATTENZIONE: Config Strata non trovata in $strataConfigPath" -ForegroundColor Yellow
    Write-Host "Potrebbe essere in un'altra posizione o usare variabili d'ambiente" -ForegroundColor Yellow
}

# 3. Imposta STRATA_ALLOWED_HOSTS per includere l'IP Tailscale
$currentAllowedHosts = [Environment]::GetEnvironmentVariable("STRATA_ALLOWED_HOSTS", "User")
if (-not $currentAllowedHosts) {
    $currentAllowedHosts = ""
}

# Aggiungi host.docker.internal se non presente
if ($currentAllowedHosts -notlike "*host.docker.internal*") {
    if ($currentAllowedHosts) {
        $currentAllowedHosts += ","
    }
    $currentAllowedHosts += "host.docker.internal"
}

# Aggiungi l'IP Tailscale
if ($currentAllowedHosts -notlike "*$tailscaleIP*") {
    $currentAllowedHosts += ",$tailscaleIP"
}

[Environment]::SetEnvironmentVariable("STRATA_ALLOWED_HOSTS", $currentAllowedHosts, "User")
Write-Host "STRATA_ALLOWED_HOSTS impostato a: $currentAllowedHosts" -ForegroundColor Green

# 4. Apri il firewall per la porta 47831 (solo dalla rete Tailscale)
$ruleName = "Strata Tailscale 47831"
$existingRule = Get-NetFirewallRule -DisplayName $ruleName -ErrorAction SilentlyContinue

if ($existingRule) {
    Write-Host "Regola firewall già esistente: $ruleName" -ForegroundColor Yellow
} else {
    # Crea regola per consentire connessioni dalla rete Tailscale (100.64.0.0/10)
    New-NetFirewallRule -DisplayName $ruleName `
        -Direction Inbound `
        -Action Allow `
        -Protocol TCP `
        -LocalPort 47831 `
        -RemoteAddress "100.64.0.0/10" `
        -Profile Any `
        -Description "Consente accesso Strata dalla rete Tailscale" | Out-Null
    
    Write-Host "Regola firewall creata: $ruleName (porta 47831, solo da 100.64.0.0/10)" -ForegroundColor Green
}

# 5. Verifica che Strata sia in esecuzione
$strataProcess = Get-Process -Name "strata*" -ErrorAction SilentlyContinue
if ($strataProcess) {
    Write-Host "Strata è in esecuzione (PID: $($strataProcess.Id))" -ForegroundColor Green
    Write-Host ""
    Write-Host "ORA RIAGGIorna Strata Desktop per applicare la nuova configurazione" -ForegroundColor Yellow
    Write-Host "Oppure riavvia il processo con:" -ForegroundColor Yellow
    Write-Host "  Stop-Process -Name 'strata*' -Force; Start-Process 'C:\Program Files\Strata\Strata.exe'" -ForegroundColor Cyan
} else {
    Write-Host "ATTENZIONE: Strata non sembra in esecuzione" -ForegroundColor Yellow
    Write-Host "Avvia Strata Desktop manualmente dopo questo setup" -ForegroundColor Yellow
}

Write-Host ""
Write-Host "=== Setup completato ===" -ForegroundColor Cyan
Write-Host "Dopo il riavvio di Strata, verifica con:" -ForegroundColor White
Write-Host "  curl http://$tailscaleIP`:47831/v1/models" -ForegroundColor Gray
Write-Host ""
Write-Host "Se risponde, la mesh può usare Strata su questo nodo." -ForegroundColor Green
