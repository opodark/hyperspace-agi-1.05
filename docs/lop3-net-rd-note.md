# Nota R&D — `weird-silicon/03-lop3-net` (Sidecar CUDA `0 byte` VRAM)

- **Data valutazione**: 2026-12-28
- **Repository**: <https://github.com/nining/weird-silicon/tree/main/03-lop3-net>
- **Stato upstream**: 0 ⭐, sperimentale, `cuobjdump -sass` e benchmark inclusi. Badge `MIT` (verificare `LICENSE` — GitHub segna `NOASSERTION`).
- **Decisione**: **Solo R&D / test isolato su `OMEN`** (RTX 3070 `sm_86`, 8 GB VRAM) appena i nodi Windows tornano online.

## Cosa fa

- Compila reti booleane 3-input (`LUT-3`, stile `difflogic`) direttamente in istruzioni NVIDIA `LOP3.LUT` (`imm8`):
  - **`0 byte` weight VRAM**, **`0` load `LDG`**, **`0` register spill**, residente in **`128 KiB` L1 I-cache** (`114.2 KiB`).
  - **Bit-exact** vs PyTorch discreto (`100.000 / 100.000`).
  - **`0.0%` DRAM bandwidth**: in co-esecuzione con decode LLM (`256 MB` stream), mantiene **`98.8%–100.3%`** della banda dell'LLM.

## Follow-up quando `OMEN` e `ASUS` saranno accesi

- Verificare toolchain CUDA (`nvcc -arch=sm_86`) su `OMEN` (RTX 3070).
- Provare `train.py` + `benchmark_and_profile.py` in ambiente isolato per valutare un eventuale **micro-router / filtro sidecar a zero contesa** affiancato a Ollama/`Resin`.


## Risultato reale `HPOMEN` RTX 3070 (`sm_86`, CUDA `12.8`, 2026-12-30)

- **`torch 2.4.0+cu121`** · `gemma-4-26B-A4B` già residente (`6.043 / 8.192 MiB`).
- **Training `fashion_mnist` (180 epoche, `279.4s`)**: `soft = 85.31%` · **`discrete = 85.19%`** · `gap = +0.12%` (**`+0.56%` sopra** il risultato `84.63%` riportato dall'autore!).
- Unico intoppo post-training: `compiler.py:815` (`WinError 2` su Windows nel lancio `subprocess` di `nvcc`/`cuobjdump`); modello e `.cu` già pronti in `runs\fashion_mnist_omen\compiled\` per la compilazione diretta `sm_86` senza ri-addestrare.
