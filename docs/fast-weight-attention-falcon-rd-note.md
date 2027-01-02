# Nota R&D Prioritaria — *Fast Weight Attention for Continual Learning* (`Falcon-1/2/3`, ByteDance Seed 2026)

- **Data inserimento:** 2027-01-01
- **Priorità:** **ALTA (prossima sessione di lavoro)**
- **Autori / Fonte:** Yifan Zhang et al. (ByteDance Seed, Princeton, Tsinghua, UCLA, Hyperbolic Labs), 9 marzo 2026
- **Codice ufficiale:** `https://github.com/yifanzhang-pro/fast-weight-attention`
- **Stato:** Nota R&D prioritaria pronta per prototipazione su `shared/sim_memory.py` / `shared/fleet_tool_router.py`

---

## 1. Principio matematico chiave

In un'architettura ricorrente a *fast weights*, lo stato $S_t \in \mathbb{R}^{d_x \times d_v}$ è un predittore lineare online aggiornato dentro la forward pass.

1. **Allineamento Read-After-Write (RAW) corretto**:
   - Invece di associare lo stesso step $(\phi(k_t), v_t)$, la coppia causale rivelata al passo $t$ è:
     $$(x_t, y_t) = (\phi(k_{t-1}), v_t)$$
   - La predizione interna pre-update è $\hat{y}_t = S_{t-1}^\top x_t$, con **residuo (sorpresa)** $r_t = v_t - \hat{y}_t$.
2. **Famiglia Falcon (Regressione NLMS + Ridge Decay $\lambda_t$)**:
   - **Falcon-1** (plasticità scalare):
     $$S_t = (1 - \eta_t \lambda_t) S_{t-1} + \eta_t x_t r_t^\top, \qquad \eta_t = \frac{\beta_t}{\|x_t\|_2^2 + \lambda_t + \varepsilon}, \quad \beta_t \in (0, 2)$$
   - **Falcon-2** (plasticità per-canale $\eta_t \in \mathbb{R}^{d_v}$):
     $$S_t = S_{t-1}(I_{d_v} - \lambda_t \operatorname{Diag}(\eta_t)) + x_t (\eta_t \odot r_t)^\top$$
   - **Falcon-3** (sliding-window mini-batch su finestra FIFO $\mathcal{I}_t$ di dimensione $B$, compatibile con `ParallelFlow` / `tensorInv`):
     $$S_t = (1 - \eta_t \lambda_t) S_{t-1} + \frac{\eta_t}{B_t}\sum_{j \in \mathcal{I}_t} x_j (v_j - S_{t-1}^\top x_j)^\top, \qquad \eta_t = \frac{\beta_t}{\mu_t^{(B)} + \lambda_t + \varepsilon}$$
     dove $\mu_t^{(B)} = \lambda_{\max}(X_t^\top X_t) / B_t$ è la norma spettrale della covarianza sulla finestra.
3. **Varianti Inner-Product (`Falcon-1A / 2A / 3A`)**: sostituiscono la scrittura del residuo con scrittura diretta $x_t y_t^\top$ (come Mamba-2 / Linear Attention) ma mantenendo l'allineamento RAW e la normalizzazione energetica $E_t = \|x_t\|_2^2$.
4. **Stabilità numerica & Scala**:
   - **`QK-RMSNorm`** batte `QK-L2-norm` perché mantiene le coordinate $\Theta(1)$ in mixed precision.
   - **Rinormalizzazione log-space chunk-local**: evita underflow dei decadimenti cumulativi $\prod \gamma_r$ su contesti lunghi.

---

## 2. Risultati chiave dal paper (`124M–130M`, 50B token `FineWeb-Edu`)

- **Validation Perplexity (`FineWeb-Edu`)**: `Falcon-1.3` = **`17.10`** vs `Gated DeltaNet` `17.32`, `Transformer` `17.38`, `Mamba-2` `17.70`.
- **1-shot downstream average (8 task)**: `Falcon-1.3` = **`49.54`** (miglior ricorrente; `Transformer` `49.67`).
- **Length extrapolation (addizione 33–48 cifre, train 1–32)**: `Falcon-3A.3` = **`87.2%`** (`69.0%` a 48 cifre) vs `Transformer` `65.8%`, `Mamba-2` `75.2%`, `RetNet` `82.9%`.

---

## 3. Piano di lavoro prioritario per domani mattina su HyperSpace

1. **Prototipo `FastWeightAssociativeMemory` (Falcon-1 / Falcon-3 in pure NumPy/PyTorch)** in `shared/`:
   - Accoppia **stato pre-azione** $x_t = \text{embed}(\text{contesto}_{t-1})$ all'**esito osservato** $v_t = \text{embed}(\text{risultato}_t)$ (allineamento RAW).
   - Calcola il **residuo di sorpresa** $\|r_t\|_2 = \|v_t - S_{t-1}^\top x_t\|_2$ normalizzato NLMS (`beta / (||x||^2 + lambda + eps)`) + finestra FIFO `B=4..8` (stile `Falcon-3`) per evitare dimenticanza catastrofica.
2. **Test comparativo su due cantieri già attivi**:
   - **A. `SelfImprovementMemory` (`shared/sim_memory.py`)**: usare il residuo NLMS come segnale quantitativo di *novità/errore di previsione* su una serie di tentativi (`AttemptRecord`) rispetto al solo lookup statico.
   - **B. `SmartFleetToolRouter` (`shared/fleet_tool_router.py`)**: verificare se un micro-stato `Falcon-1/3` online per sessione/categoria (costo `<0.1 ms`) riesce a **predire** `hp_omen` vs `mac_m5` sui 212 item BFCL v4 prima di dover chiamare entrambi i nodi in parallelo!
