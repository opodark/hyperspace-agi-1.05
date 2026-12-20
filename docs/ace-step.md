# ACE-Step 1.5 & ACE Music Integration

HyperSpace integra un client unico dual-backend in `integrations/ace_step/client.py`:

| Motore | Nodo consigliato | Cos'è | Endpoint API |
|---|---|---|---|
| **ACE-Step 1.5** (MIT) | **OMEN** (`100.104.238.125:8001`) | Motore open-source Python/API (`acestep-api`), <4 GB VRAM con offload, fino a 10 min, repainting, stem, LoRA | `POST /release_task`, `POST /query_result`, `GET /v1/audio` |
| **ACE Music V1 Flash** | **ASUS** (`100.64.31.18:23766`) | App desktop Studio UI (MXFP8), ottima per preview interattiva da interfaccia grafica | `POST /api/sessions` (`streaming: true`), `GET /api/sessions/<id>/mp3` |

## Avvio rapido su OMEN (PowerShell come Amministratore)

```powershell
.\integrations\ace_step\start-ace-step-omen.ps1
```

Lo script clona `ACE-Music/ACE-Step-1.5` in `C:\ace-step-1.5`, esegue `uv sync`, apre la porta `8001` nel Firewall di Windows e avvia `acestep-api --host 0.0.0.0 --port 8001`.

## Uso da Python (Mac / Control Plane)

```python
from pathlib import Path
from integrations.ace_step import AceMusicClient, MusicRequest

client = AceMusicClient(base_url="http://100.104.238.125:8001", backend="ace_step_1_5")
res = client.generate_and_download(
    MusicRequest(
        caption="Italian cinematic boom-bap, dusty piano, deep bass",
        lyrics="[Verse 1]\nEssere o non essere...",
        language="it",
        bpm=88,
    ),
    Path("data/music/poetry_hiphop/test_1_5.mp3"),
)
```
