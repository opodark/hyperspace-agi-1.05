# Nota R&D — Agentic Harness Evolution & Self-Harness (`arXiv:2604.21003`, `2604.25850`, `2606.09498`)

- **Data inserimento:** 2027-01-02
- **Fonti:**
  1. **Seong et al. (Sylph.AI)** — [*The Last Harness You'll Ever Build*](https://arxiv.org/abs/2604.21003) (`arXiv:2604.21003`, Apr 2026)
  2. **Lin et al. (Fudan)** — [*Agentic Harness Engineering: Observability-Driven Automatic Evolution of Coding-Agent Harnesses*](https://arxiv.org/abs/2604.25850) (`arXiv:2604.25850`, Apr 2026)
  3. **Zhang et al. (Shanghai AI Lab)** — [*Self-Harness: Harnesses That Improve Themselves*](https://arxiv.org/abs/2606.09498) (`arXiv:2606.09498`, Giu 2026)
- **Stato:** Nota R&D attiva + diagnostica `scripts/diagnostics/weakness_mining_bfcl.py`

---

## 1. Sintesi dei 3 pilastri concettuali

| Paper | Contributo chiave | Meccanismo operativo |
|---|---|---|
| `2604.21003` | Ottimizzazione a **2 livelli** | **Harness Evolution Loop** (singolo dominio) + **Meta-Evolution Loop** (blueprint trasferibile tra domini) |
| `2604.25850` (AHE) | Evoluzione guidata da **3 osservabilità** | **Component** (file espliciti e revertibili), **Experience** (distillazione traiettorie), **Decision** (edit = contratto falsificabile prima/dopo) |
| `2606.09498` | Harness **model-specific** autonomo | Loop a 3 fasi senza teacher esterno: **Weakness Mining → Harness Proposal → Proposal Validation** |

---

## 2. Mappatura diretta sull'architettura HyperSpace

1. **Component Observability (già attiva)**:
   - `shared/epic_research_engine.py` (snapshot atomico + rollback su test rossi)
   - `shared/fleet_tool_router.py` (Schema Gate + Quorum + Active Judge + Falcon-1)
   - `shared/constraint_interlock.py` (`ExecutionGatingInterlock` — `512/512 = 100%` nell'overnight sweep)
2. **Model-Specific Harness (confermato empiricamente)**:
   - `HP OMEN gemma-4-26B`: `SOFT_LEDGER` porta i conflitti da `57% → 100%`.
   - `Mac gemma4:12b`: `SOFT_LEDGER` induce `22` loop → richiede `HYBRID_INTERLOCK`.
   - `HP OMEN Ornith-1.5-35B`: perde sul blocco Live soprattutto per troncamento JSON a `max_tokens=1024`.
3. **Gap da colmare (Weakness Mining + Decision Contract)**:
   - Automatizzare il clustering dei fallimenti dalle tracce reali (`results.jsonl`, `mission.py` receipts, `sim_memory.py`), generare **1 proposta mirata alla volta** e accettarla **solo se supera il regression test A/B** su dataset fissi (`BFCL 212`, `Metacog`).

---

## 3. Primo esperimento collegato

- Script riutilizzabile: `scripts/diagnostics/weakness_mining_bfcl.py`
- Analizza i `18` fail residui di `SmartFleetToolRouter` (`194/212 = 91.51%`) rispetto all'Oracle a 3 nodi (`202/212 = 95.28%`) per separare:
  - errori **recuperabili** (colpa dell'harness/routing, es. `quorum_agree` su risposta sbagliata o `primary_fallback`)
  - errori **hard** (tutti e 3 i nodi falliscono → serve harness/prompt/retry mirato, non solo routing).
