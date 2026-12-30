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

- **Ambienti**: `torch 2.4.0+cu121`, MSVC BuildTools 2019 (`vcvars64.bat`), `nvcc`/`cuobjdump` CUDA `12.8`; `gemma-4-26B-A4B-it-GGUF` già residente (`6.043 / 8.192 MiB`).
- **Fix Windows cross-platform** in `lop3_net/compiler.py`: auto-rilevamento `nvcc.exe`/`cuobjdump.exe`, wrapper temp `.bat` con `vcvars64.bat`, macro `LOP3_EXPORT` (`__declspec(dllexport)`), `.dll` + `os.add_dll_directory`, rimozione `-fPIC`.
- **Training `fashion_mnist` (180 epoche, `279.4s`)**: `soft = 85.31%` · **`discrete = 85.19%`** · `gap = +0.12%` (**`+0.56%` sopra** il risultato `84.63%` riportato dall'autore).
- **Censimento SASS `sm_86` (`cuobjdump -sass`)**:
  - **`7.312` istruzioni SASS** (`114.25 KiB / 128.0 KiB` L1 I-cache → **`fits_l1_icache = True`**)
  - **`6.494` `LOP3.LUT` (`88.81%`)**
  - **`weight_ldg_count = 0`** · **`weight_vram_bytes = 0`** · `cmem_user = 0 B` · `gmem = 0 B`
  - `registers/thread = 255` · spill `96 B / 100 B` · `input_ldg = 723`
- **Verifica bit-exact & velocità standalone** (10.000 immagini Fashion-MNIST):
  - **Voti bit-exact**: **`100.000 / 100.000` (`100.0000%`)**
  - **Predizioni bit-exact**: **`10.000 / 10.000` (`100.0000%`)**, accuratezza GPU **`85.19%`**
  - **Latenza kernel**: `fast = 22.27 µs / 10k` (**`449.04 M inf/s`**) · `u8 = 22.66 µs / 10k`
- **Duello live di co-esecuzione con `gemma-4-26B-A4B`**:
  - LLM solo: **`25.98 tok/s`** (`24.91`, `27.05`)
  - LLM + flood continuo `LOP3.LUT` su stream CUDA dedicato: **`21.02 tok/s`** (`20.86`, `21.18` → **`80.91%` mantenuto**)
  - Inferenze sidecar eseguite *durante* la generazione LLM: **`6.810.000.000` (`6,81 miliardi`)**
- **Report**: [`data/research/lop3_omen_sm86/report.json`](../data/research/lop3_omen_sm86/report.json).
