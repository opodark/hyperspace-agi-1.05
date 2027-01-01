# Nota R&D — `CliffordNet: All You Need is Geometric Algebra` (`arXiv:2601.06793v2`)

- **Data inserimento:** 2027-01-01
- **Autore / Fonte:** Zhongping Ji — *CliffordNet: All You Need is Geometric Algebra* (`arXiv:2601.06793v2 [cs.CV]`, 15 Feb 2026)
- **Codice ufficiale:** `https://github.com/ParaMind2025/CAN`
- **Stato:** Nota R&D (nessuna integrazione runtime immediata; candidato per esperimento vision/kernel leggero su `HP OMEN` / `ASUS`)

---

## 1. Tesi centrale

Le architetture vision moderne (CNN, ViT, SSM) separano *spatial mixing* (Conv/Attention) e *channel mixing* (FFN/MLP pesanti). **CliffordNet (CAN)** sostituisce entrambi con un'unica interazione algebricamente completa basata sul **Prodotto Geometrico di Clifford** tra stato $H$ e contesto geometrico $\mathcal{C}(H)$:

$$uv = \underbrace{u \cdot v}_{\text{Coerenza (scalare)}} + \underbrace{u \wedge v}_{\text{Struttura (bivettore)}}$$

- **Prodotto interno generalizzato ($H \cdot \mathcal{C}$)**: misura allineamento/energia e agisce come *diffusione anisotropa* (attenua il rumore nelle zone omogenee).
- **Prodotto esterno / Wedge ($H \wedge \mathcal{C}$)**: costruisce bivettori anti-simmetrici su $\mathrm{Gr}(2, D)$ e agisce come *reazione/vorticità geometrica* (esalta bordi, variazioni strutturali e ortogonalità).
- **Proprietà emergente ("No-FFN")**: l'interazione geometrica moltiplicativa è abbastanza densa da rendere **ridondanti gli FFN (`MLP Ratio = 0.0`)**.

---

## 2. Meccanismo efficiente $O(N \cdot D \cdot |\mathcal{S}|)$

Calcolare tutti i bivettori costerebbe $O(D^2)$. CliffordNet usa **Sparse Rolling Interaction** con un piccolo insieme di shift ciclici esponenziali $\mathcal{S} = \{1, 2, 4, \dots\}$ (*sparsità circolante strutturata*):

$$\mathrm{Dot}^{(s)}_{i,c} = \mathrm{SiLU}\!\left(H_{i,c} \cdot \mathcal{C}_{i,(c+s)\%D}\right)$$

$$\mathrm{Wedge}^{(s)}_{i,c} = H_{i,c} \cdot \mathcal{C}_{i,(c+s)\%D} - \mathcal{C}_{i,c} \cdot H_{i,(c+s)\%D}$$

- **Contesto locale differenziale ($\lambda = 1$)**: $\mathcal{C}_{\text{loc}}(H) = \mathrm{Conv}_{3\times 3}(\mathrm{Conv}_{3\times 3}(H)) - H \approx \Delta H$ (Laplaciano discreto, filtro passa-alto geometrico; supera la modalità assoluta $\lambda=0$ di `~+1.4%`).
- **Contesto globale opzionale (`gFFN-G` / `gFFN-H`)**: $\mathcal{C}_{\text{glo}} = \mathrm{GlobalAvgPool}(H)$ sommato per superposizione lineare, sempre in $O(N)$.
- **Gated Geometric Residual (GGR)**: $H_l = H_{l-1} + \gamma \odot (\mathrm{SiLU}(H_{l-1}) + \alpha \odot H_{\text{geo}})$ su architettura **isotropa 2D nativa** (niente flattening/scanning 1D).

---

## 3. Risultati empirici (CIFAR-100 da zero, 200 epoche, no pretraining)

| Modello | Parametri | FFN | Shift | Top-1 Acc (CIFAR-100) |
|---|---:|:---:|---:|---:|
| ShuffleNetV2 1.0× | 1.4M | Sì | — | `74.60%` |
| **CliffordNet-Nano** | **1.4M** | **No** | 2 | **`77.82%`** |
| MobileNetV2 | 2.3M | Sì | — | `70.90%` |
| ViT-Tiny (`mlp_ratio=1.0`) | 2.7M | Sì | — | `65.87%` |
| **CliffordNet-Lite** | **2.6M** | **No** | 5 | **`79.05%`** |
| **CliffordNet-Lite + gFFN-G** | **3.4M** | **gFFN** | 5 | **`79.57%`** |
| ResNet-18 | 11.2M | — | — | `76.75%` |
| ResNet-50 | 23.7M | — | — | `79.14%` |
| DenseNet-121 | 7.0M | — | — | `80.20%` |
| **CliffordNet-32** (`full`) | **4.8M** | **No** | 3 | **`81.42%`** |
| **CliffordNet-64** (`inner`) | **8.6M** | **No** | 5 | **`82.46%`** |

- **Ablazione chiave (`1.63M`, 5 shift)**: `Inner-Only` `78.17%` vs `Wedge-Only` `77.76%` *(pur scartando tutta l'energia diagonale $u \wedge u = 0$!)* vs completo `79.05%`.

---

## 4. Limiti onesti da ricordare

1. **Solo CIFAR-100 finora**: mancano ancora validazioni su ImageNet-1K/21K, dense prediction e sequenze testuali/LLM.
2. **Overhead `torch.roll` in PyTorch stock**: l'algoritmo è $O(N)$ ma gli shift in PyTorch sono memory-bound; il paper riporta che con kernel CUDA/Triton fusi il tempo di training tra Nano (2 shift) e Lite (5 shift) si livella (`57.64 min` vs `58.27 min`).

---

## 5. Rilevanza per HyperSpace (prossimi esperimenti possibili)

1. **Backbone vision ultra-leggero on-prem (`1.4M–4.8M`)**: candidato interessante per task visivi ad alta frequenza e basso footprint VRAM (es. `scene_vision` / `person_layers` del Reel Editor, o classificazione screenshot/frame per computer-use) senza dipendere da ViT pesanti.
2. **Sinergia con il nostro filone CUDA custom (`HP OMEN sm_86` / `ASUS sm_120`)**: il blocco `Roll + Dot + Wedge` in registri è un candidato perfetto per un micro-benchmark **Triton / CUDA fuso** (stesso spirito del lavoro `LOP3-Net`).
3. **Spunto di lungo periodo (Sez. 6)**: *Cross-Modal Bivectors* ($H_{\text{img}} \wedge \mathcal{C}_{\text{text}}$) e *Symplectic CliffordNets* per dinamica fisica/video.

---

## 6. Esperimento A/B su Memoria Condivisa (`2027-01-01`, `ollama/all-minilm` 384D)

Verifica sperimentale della proposta *Geometric Semantic Layer* (confronto `Cosine` vs `NLI [u*v, |u-v|]` vs `Clifford Dot_s + Wedge_s` su 96 coppie train / 64 coppie test in **8 domini disgiunti**, zero leakage lessicale; script [exp_clifford_geometric_memory_ab.py](../scripts/exp_clifford_geometric_memory_ab.py), dati [clifford_geometric_memory_ab_2027-01-01.json](../data/rd_experiments/clifford_geometric_memory_ab_2027-01-01.json)):

- **Cosine media held-out per classe**: `coherent = 0.7858`, `contradictory = 0.6883`, `complementary = 0.5357`, `unrelated = 0.1147`.
- **Risultati held-out (`weight_decay = 0.01`, media 3 seed)**:
  - `Cos + |Wedge_s1| + |u-v|` (**3D scalare**): **`70.31%`** (`Coh vs Contra: 68.75%`)
  - `Cosine Only` (**1D**): **`64.06%`** (`62.50%`)
  - `NLI Baseline [u*v, |u-v|]` (**768D**): `58.85%` (`45.83%`) — con `wd=2.0` sale a `68.23%` (`50.00%`)
  - `Clifford Full s=(1,2)` (**1536D**): **`40.62%`** (`40.62%`)
  - `Clifford Full s=(1,)` (**768D, parità**): **`34.38%`** (`25.00%`)

### Conclusione tecnica onesta
1. **Il rolling ciclico ad alta dimensione (`768D–3072D`) NON funziona out-of-the-box su embedding testuali congelati**: a differenza di CliffordNet 2D (dove i canali adiacenti co-evolvono con le convoluzioni), in un embedding `all-minilm` congelato gli assi `c` e `c+s` non hanno topologia ad anello, quindi il probe lineare sovradatta sui domini di training.
2. **Cosa invece funziona davvero**: aggiungere alla `cosine` le **norme scalari compatte** (`|Wedge_s1|` e `|u-v|`, **3D** totali) porta la precisione da `64.06%` a **`70.31%`** senza overfitting (`+6.25` punti) — ma per risolvere contraddizioni sottili (*"operativo"* vs *"offline"*) a `>90%` serve comunque un cross-encoder NLI o un verificatore LLM/Active Judge, **non** la sola algebra di Clifford su embedding congelati.

