# Operazioni Cluster 3-Nodi (`mesh_cluster_ctl.py`)

Strumento CLI riutilizzabile (Regola 6 `AGENTS.md`) per interrogare in parallelo il cluster HyperSpace (`mac-m5`, `hpomen`, `asus`) tramite HTTP locale/Tailscale e OpenSSH passwordless (ED25519).

- **Script**: [`scripts/diagnostics/mesh_cluster_ctl.py`](../scripts/diagnostics/mesh_cluster_ctl.py)
- **Test**: [`tests/test_mesh_cluster_ctl.py`](../tests/test_mesh_cluster_ctl.py)
- **Skill Forge (draft inerte)**: `mesh-cluster-diagnostics`

## Nodi gestiti

| Nodo | Trasporto | Ruolo | Endpoint |
|---|---|---|---|
| `mac-m5` | Locale | Control Plane + Ollama | `:8085` · `:11434` |
| `hpomen` | `opoda@100.104.238.125` | GPU Worker (`RTX 3070 8 GB`) | Router `:8889` · Engine `:8888` |
| `asus` | `opoda@100.64.31.18` | GPU Worker (`RTX 5060 8 GB`) | Router `:8889` · Strata `:47832` |

## Comandi (sola lettura di default)

```bash
# Stato completo parallelo dei 3 nodi
.venv/bin/python scripts/diagnostics/mesh_cluster_ctl.py status
.venv/bin/python scripts/diagnostics/mesh_cluster_ctl.py status --json

# Sonde SSH in allowlist (gpu | router | disk | git)
.venv/bin/python scripts/diagnostics/mesh_cluster_ctl.py probe --node hpomen --kind gpu --json
.venv/bin/python scripts/diagnostics/mesh_cluster_ctl.py probe --node asus --kind git --json

# Riavvio router (dry-run senza --apply)
.venv/bin/python scripts/diagnostics/mesh_cluster_ctl.py restart-router --node hpomen
.venv/bin/python scripts/diagnostics/mesh_cluster_ctl.py restart-router --node all --apply
```

## Guardrail di sicurezza

- **Nessun segreto**: lo script non legge né stampa file `.env`, variabili d'ambiente o token.
- **Allowlist stretta**: `probe` rifiuta qualsiasi `--node` o `--kind` fuori catalogo (nessuna interpolazione shell di input utente).
- **Mutazione esplicita**: `restart-router` non modifica nulla senza `--apply`.
- **Chiave SSH su macOS**: `ssh-add --apple-use-keychain ~/.ssh/id_ed25519`.
