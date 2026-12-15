# Strata raggiungibile dalla mesh via Tailscale

## Come funziona davvero Strata Desktop (verificato sul sorgente)

Strata Desktop apre **due listener** (sorgente `Niko1221/Strata`, `app/host/server/index.mjs`):

| Porta | Bind | Cosa serve | Come si attiva |
|---|---|---|---|
| `47831` (porta app, `STRATA_PORT`) | `127.0.0.1` **fisso** | UI dell'app + host API + inference | sempre, in loopback |
| `47832` = porta app **+ 1** (`STRATA_SHARE_PORT`) | `0.0.0.0` | **solo inference**: `/v1/models`, `/v1/chat/completions`, `/v1/messages`, `/v1/responses` | bottone **"Share on local network"** nella schermata Serving |

Punti chiave:

- La porta app `47831` **non si puo' aprire**: l'app desktop forza `STRATA_BIND=127.0.0.1`
  avviando l'host Node (`app/desktop/src-tauri/src/main.rs`, commento "the host listens on
  the loopback address only, whatever the caller's environment says"). Impostare
  `STRATA_BIND=0.0.0.0` nel ambiente utente **non ha effetto** sull'app.
- La porta `47832` e' il listener di sharing (`app/host/server/local-share.mjs`): bind
  `0.0.0.0`, enumera tutti gli interfacce IPv4 non interne (quindi **anche l'IP Tailscale**),
  espone solo endpoint inference (niente UI/API host). La scelta sopravvive ai riavvii
  (`shareOnStart` nello store, `#8065`).
- La porta di sharing e' `PORT + 1` di default (`index.mjs` riga 1144), cambiabile con
  `STRATA_SHARE_PORT`. Verifica sempre con `netstat` che sia `0.0.0.0:47832`.
- **API key opzionale** (Serving → *Set key*): senza key, qualsiasi dispositivo che
  raggiunge l'indirizzo puo' usare il modello. L'app stessa avvisa (`NO_KEY_WARNING`).
  Con la mesh su Tailscale e' una scelta da fare conscious: la key la richiedono i client
  via header `Authorization: Bearer` o `x-api-key`.

## Procedura (su OGNI nodo: ASUS e OMEN)

1. Apri **Strata Desktop** → schermata **Serving** → **Local network** →
   **"Share on local network"**. Il bottone mostra "Shared on local network" quando attivo.
   (Opzionale ma consigliato: **Set key** per proteggere l'API.)
2. Verifica che il listener sia su tutte le interfacce:

   ```powershell
   netstat -ano | findstr :47832   # deve mostrare 0.0.0.0:47832, non 127.0.0.1:47832
   ```

3. Firewall: se Windows ha gia' creato una regola in ingresso per `node.exe` di Strata
   (tipicamente si', dopo il consenso al primo avvio) non serve nulla. Altrimenti, da
   shell **Amministratore**, limited alla sola rete Tailscale:

   ```powershell
   New-NetFirewallRule -DisplayName "Strata Tailscale share 47832" `
       -Direction Inbound -Action Allow -Protocol TCP `
       -LocalPort 47832 -RemoteAddress "100.64.0.0/10" -Profile Any
   ```

4. Verifica dello stesso nodo e degli altri:

   ```powershell
   $tsIP = tailscale ip -4
   curl "http://$tsIP`:47832/v1/models"
   ```

## URL per la mesh

```
OMEN:  http://100.104.238.125:47832/v1
ASUS:  http://100.64.31.18:47832/v1
```

Client OpenAI-compatibili: `base_url = http://<IP-tailscale>:47832/v1`, model = id
restituito da `/v1/models` (es. `qwen4-35b-a3b-ud-iq3_xxs`).

**Non usare la porta 47831 verso l'esterno**: e' loopback-only per design e andra'
sempre in timeout da un altro nodo.

### Rapporto con il `.env` del Control Plane

Il `.env` locale (`STRATA_URL=http://host.docker.internal:47831`) resta valido per il
Control Plane **sullo stesso nodo** (Docker → loopback host via host.docker.internal).
Perconsumatori **su altri nodi** della mesh devono puntare all'IP Tailscale della porta
di sharing (47832), non a 47831.

## Script automatico

```powershell
.\scripts\setup-strata-tailscale.ps1
```

Verifica Tailscale, listener di sharing locale (47832), raggiungibilita' via Tailscale e,
se serve e da Amministratore, crea la regola firewall limitata a `100.64.0.0/10`. Se lo
sharing non e' attivo dice di attivarlo dalla UI dell'app (l'app non espone un toggle
via file di config per la porta app).

## Troubleshooting

| Sintomo | Diagnosi |
|---|---|
| `127.0.0.1:47831` risponde, `100.x.x.x:47831` timeout | **Normale**: la porta app e' loopback-only. Usa 47832. |
| `netstat` mostra `127.0.0.1:47832` | Lo sharing non e' attivo o ha trovato la porta occupata: riattiva da Serving, o fissa `STRATA_SHARE_PORT`. |
| `0.0.0.0:47832` in listen ma timeout via Tailscale | Firewall: crea la regola qui sopra (solo 100.64.0.0/10). |
| 401/403 via Tailscale | E' stata imposta una API key: passala al client (`Authorization: Bearer ...`). |
| La porta di sharing cambia dopo un riavvio | `STRATA_SHARE_PORT` non era fisso e `PORT+1` era occupato: fissala nello stesso ambiente di avvio dell'app, oppure verifica sempre con `netstat`. |

## Stato verificato (2026-12-15, da OMEN)

- `http://127.0.0.1:47831/v1/models` → 200 (OMEN, loopback)
- `http://100.104.238.125:47832/v1/models` → **200** (OMEN, via Tailscale) ✅
- `http://100.64.31.18:47832/v1/models` → **200** (ASUS, via Tailscale) ✅
- Firewall OMEN: regola in ingresso Allow per `node.exe` gia' presente, nessuna modifica necessaria.
- API key: non impostata su OMEN (`apiKey: null`) — valutarne una se la mesh esce dal tailnet di fiducia.
