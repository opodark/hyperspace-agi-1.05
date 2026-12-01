# Integrazione DockTail con Tailscale per HyperSpace

Guida all'integrazione di **[DockTail](https://github.com/marvinvr/docktail)** per esporre automaticamente i servizi containerizzati di HyperSpace sull'hub (Windows OMEN o server Linux) verso la rete privata Tailnet, eliminando il port-mapping rigido sull'host (`ports:`) e la dipendenza da `TAILSCALE_BIND_IP`.

---

## 1. Perché DockTail in HyperSpace

Nel setup storico ([docs/tailscale-mesh-setup.md](tailscale-mesh-setup.md)), l'accesso ai container dall'esterno della macchina richiedeva di mappare esplicitamente le porte sull'IP Tailscale dell'host (`docker-compose.tailscale.yml`):

```yaml
# Setup precedente:
ports:
  - "${TAILSCALE_BIND_IP}:8088:8088"
  - "${TAILSCALE_BIND_IP}:8081:8081"
```

Questo approccio presenta dei limiti:
- Conflitti di porte se un altro processo sull'host usa le stesse porte.
- Necessità di conoscere e ricordare quale porta corrisponde a quale servizio (`:8088`, `:8080`, `:8790`).
- Obbligo di aggiornare `TAILSCALE_BIND_IP` nel `.env` di ogni macchina.

Con **DockTail**:
1. **Nessun port-mapping sull'host**: I container non pubblicano porte verso l'esterno; DockTail fa da proxy trasparente verso l'IP interno della rete Docker.
2. **Nomi DNS dedicati e HTTPS automatico**: Ogni container ha il proprio sottodominio MagicDNS sul tailnet con certificato TLS valido (es. `https://gateway.tail453db3.ts.net`, `https://chat.tail453db3.ts.net`).
3. **Funnel on-demand**: Esposizione temporanea verso internet con una semplice label (`docktail.service.funnel=true`) senza invocare comandi manuali da shell.

---

## 2. Prerequisiti su Tailscale

### A. ACL Policy (Access Controls)
Nella console di amministrazione Tailscale (**Access Controls**), configurare i tag e le autorizzazioni per consentire l'auto-approvazione dei servizi generati da DockTail:

```json
{
  "tagOwners": {
    "tag:server": ["autogroup:admin"],
    "tag:container": ["tag:server"]
  },
  "autoApprovers": {
    "services": {
      "tag:container": ["tag:server"]
    }
  }
}
```

Assicurarsi che l'host Docker su cui gira DockTail sia registrato con il tag server:
```bash
sudo tailscale up --advertise-tags=tag:server --reset
```

### B. Creazione OAuth Client
1. Accedere a **Tailscale Admin Console** → **Settings** → **OAuth Clients**.
2. Cliccare su **Generate OAuth Client**.
3. Selezionare i seguenti permessi (scopes):
   - `Services: Write`
   - `Devices Core: Write`
4. Copiare il `Client ID` e il `Client Secret`.

---

## 3. Configurazione dell'Ambiente (.env)

Aggiungere le variabili nel file `.env` della macchina che ospita i container Docker (es. Windows o Linux):

```env
# Tailscale OAuth per DockTail
TAILSCALE_OAUTH_CLIENT_ID=tskey-client-...
TAILSCALE_OAUTH_CLIENT_SECRET=tskey-secret-...
```

> [!WARNING]
> Non salvare o committare mai credenziali reali in `.env.example` o nei repository git.

---

## 4. Avvio con Docker Compose

Per avviare lo stack con il supporto DockTail:

### Su Windows (OMEN / Desktop Hub):
```bash
docker compose -f docker-compose.windows.yml -f docker-compose.docktail.yml up -d
```

### Su Linux (Server Ubuntu):
```bash
docker compose -f docker-compose.yml -f docker-compose.docktail.yml up -d
```

---

## 5. Servizi Esposti su Tailscale

Una volta avviato `hyperspace-docktail`, i servizi saranno raggiungibili da qualsiasi dispositivo del Tailnet (Mac, smartphone, altri nodi) ai seguenti indirizzi:

| Servizio | Porta Interna | Indirizzo Tailnet |
| :--- | :---: | :--- |
| **Gateway Mesh API** | `8088` | `https://gateway.<tailnet>.ts.net` |
| **Chat Open WebUI** | `8080` | `https://chat.<tailnet>.ts.net` |
| **Code IDE / Server** | `8080` | `https://ide.<tailnet>.ts.net` |
| **Ricerca SearXNG** | `8080` | `https://search.<tailnet>.ts.net` |
| **Web Node** | `80` | `https://webnode.<tailnet>.ts.net` |

---

## 6. Aggiungere Nuovi Servizi

Per esporre un nuovo container aggiunto a Compose, basta inserire le etichette DockTail nella definizione del servizio:

```yaml
services:
  mio-servizio:
    image: mia-immagine:latest
    labels:
      - "docktail.service.enable=true"
      - "docktail.service.name=miosito"
      - "docktail.service.port=3000"
```
