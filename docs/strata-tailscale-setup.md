# Configurare Strata per la rete Tailscale

## Problema

Strata Desktop ascolta solo su `127.0.0.1:47831` (loopback), quindi non è raggiungibile dagli altri nodi della mesh tramite Tailscale. I Control Plane (8085, 8081) funzionano, ma la porta 47831 va in timeout.

## Soluzione rapida (PowerShell come Amministratore)

### 1. Apri il firewall per la porta 47831

```powershell
# Crea regola per consentire connessioni dalla rete Tailscale (100.64.0.0/10)
New-NetFirewallRule -DisplayName "Strata Tailscale 47831" `
    -Direction Inbound `
    -Action Allow `
    -Protocol TCP `
    -LocalPort 47831 `
    -RemoteAddress "100.64.0.0/10" `
    -Profile Any `
    -Description "Consente accesso Strata dalla rete Tailscale"
```

### 2. Configura Strata per ascoltare su tutte le interfacce

Strata Desktop usa una variabile d'ambiente o file di configurazione. Verifica prima:

```powershell
# Controlla se esiste già una config
Get-Content "$env:APPDATA\strata\config.json" -ErrorAction SilentlyContinue
```

Se non esiste, crea la directory e il file:

```powershell
New-Item -ItemType Directory -Path "$env:APPDATA\strata" -Force
@'
{
  "host": "0.0.0.0",
  "port": 47831,
  "allowed_hosts": ["localhost", "127.0.0.1", "host.docker.internal"]
}
'@ | Set-Content "$env:APPDATA\strata\config.json"
```

### 3. Imposta STRATA_ALLOWED_HOSTS

```powershell
[Environment]::SetEnvironmentVariable("STRATA_ALLOWED_HOSTS", "localhost,127.0.0.1,host.docker.internal", "User")
```

### 4. Riavvia Strata Desktop

Chiudi e riapri Strata Desktop, oppure:

```powershell
Stop-Process -Name "strata*" -Force -ErrorAction SilentlyContinue
Start-Process "C:\Program Files\Strata\Strata.exe"
```

### 5. Verifica

Dopo il riavvio, verifica che Strata risponda sull'IP Tailscale:

```powershell
# Ottieni il tuo IP Tailscale
$tsIP = tailscale ip -4

# Testa la connessione
curl http://$tsIP`:47831/v1/models
```

Se risponde con la lista dei modelli, la mesh può usare Strata su questo nodo.

## Script automatico

Ho creato uno script che fa tutto in un colpo solo:

```powershell
.\scripts\setup-strata-tailscale.ps1
```

**Esegui questo script su ENTRAMBI i nodi (ASUS e OMEN).**

## Note importanti

- **Non esporre 47831 su Internet!** La regola firewall limita l'accesso alla rete Tailscale (100.64.0.0/10).
- Se Strata non supporta la configurazione via file, potrebbe usare solo variabili d'ambiente. In quel caso, imposta `STRATA_HOST=0.0.0.0` prima di avviare Strata.
- Dopo la configurazione, aggiorna il `.env` del Control Plane per puntare all'IP Tailscale invece di `host.docker.internal`:

```env
STRATA_URL=http://<IP-TAILSCALE-NODE>:47831/v1
```

## Troubleshooting

Se la porta 47831 va ancora in timeout:

1. **Verifica che Strata sia in esecuzione**: `Get-Process strata*`
2. **Verifica il binding**: `netstat -ano | findstr :47831` — deve mostrare `0.0.0.0:47831`, non `127.0.0.1:47831`
3. **Verifica il firewall**: `Get-NetFirewallRule -DisplayName "Strata Tailscale 47831"`
4. **Testa localmente**: `curl http://localhost:47831/v1/models` (deve funzionare)
5. **Testa via Tailscale**: `curl http://<IP-TAILSCALE>:47831/v1/models`
