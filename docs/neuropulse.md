# NeuroPulse — Closed-Loop Bio-Sensing & Modular Neuro-Stimulation

NeuroPulse implements a local closed-loop **"Lettura + Scrittura" (Read + Write)** bio-sensing and neuro-modulation stack built in `integrations/neuropulse/` with a Sovereign Cockpit dashboard served by `scripts/neuropulse_service.py`.

## Architecture

```
  [Muse 2 EEG / PPG / IMU] ──(OSC :5000 / BLE GATT 0xFE8D)──┐
  [Smartwatch / Wearable ] ──(BLE 0x180D /0x2A37 / Webhook)──┼─▶ [DSP & Biomarkers]
  [BioSignalSimulator    ] ──(256 Hz responsive model)──────┘          │
                                                                       ▼
  [TouchDesigner / Max   ] ◀─(OSC :9000)──────────────────┐   [Closed-Loop Policy]
  [ESP32 / nRF52 Wrist   ] ◀─(NP01 18-byte CRC16 frame)───┼─◀─[SafetySupervisor  ]
  [Browser Audio/Haptic  ] ◀─(WebAudio / Visual / Vib)────┘
```

### 1. Sensing ("Lettura")
- **Muse 2 BLE GATT (`integrations/neuropulse/sensors.py`)**:
  - Service UUID `0000fe8d-0000-1000-8000-00805f9b34fb`, control `273e0001-...`, channels `TP9, AF7, AF8, TP10, AUX` (`273e0003..0007`).
  - `unpack_muse2_eeg_packet` / `pack_muse2_eeg_packet` decode and encode 20-byte Muse 2 notifications (12 samples × 12-bit big-endian at 256 Hz scaled by `0.48828125 * (raw - 2048)` µV).
  - `Muse2BleScanner` wraps optional `bleak` discovery without making `bleak` a required runtime dependency.
- **Muse 2 / TouchDesigner OSC UDP Server (`integrations/neuropulse/osc.py`)**:
  - Listens on `0.0.0.0:5000` (configurable via `--osc-listen-port`) for `/muse/eeg`, `/muse/elements/horseshoe`, `/muse/elements/blink`, `/muse/elements/jaw_clench`, `/muse/ppg`, `/muse/acc`, `/muse/gyro`.
- **Smartwatch & Wearable Biometrics**:
  - `parse_ble_heart_rate_packet` decodes BLE GATT Heart Rate Measurement (`0x180D / 0x2A37`), extracting 8/16-bit BPM, contact status, energy expended, and RR intervals in $1/1024\,\text{s}$ units.
  - `compute_hrv_metrics` computes `RMSSD`, `SDNN`, `pNN50`, `vagal_tone_index`, and `sympathetic_stress_index`.
  - `POST /api/webhook/biometrics` accepts JSON payloads (`hr_bpm`, `rr_ms`, `ble_hr_packet_hex`, `eda_us`, `skin_temp_c`, `eeg_samples`).
- **Closed-Loop Responsive `BioSignalSimulator`**:
  - Synthesizes 256 Hz 4-channel EEG and RR intervals across six states (`tic_motor_urge`, `stressed_high_beta`, `calm_alpha`, `focused_beta`, `deep_theta`, `drowsy_delta`) and physically models Mu/Alpha neural entrainment when rhythmic stimulation is active.

### 2. DSP & Biomarkers (`integrations/neuropulse/dsp.py`)
- DC offset removal, 50 Hz Biquad IIR notch filter, and Hann-windowed FFT PSD (`numpy` with pure-Python fallback).
- Band powers (`delta` 1–4 Hz, `theta` 4–8 Hz, `alpha_mu` 8–12 Hz, `smr` 12–15 Hz, `beta` 13–30 Hz, `high_beta` 20–30 Hz, `gamma` 30–45 Hz).
- Derived biomarkers: `mu_alpha_entrainment`, `motor_urge_index`, `focus_index`, `calm_index`, `individual_alpha_freq_hz` (IAF with parabolic sub-bin peak estimation), and `frontal_alpha_asymmetry` (`AF8 - AF7`).

### 3. Stimulation & Safety ("Scrittura", `integrations/neuropulse/stimulator.py`)
- **Presets (`STIM_PRESETS`)**:
  - `neupulse_mns_10hz`: Neupulse-style 10.0 Hz Median Nerve Stimulation (200 µs biphasic, 100 µs interphase gap, 5.0 s ON / 2.0 s OFF).
  - `smr_stabilizer_12hz`: 12.5 Hz SMR sensorimotor rhythm burst.
  - `vagal_calm_alpha_8hz`: 8.5 Hz sinusoidal relaxation wave.
  - `gamma_focus_40hz`: 40.0 Hz cognitive gamma micro-bursts.
  - `adaptive_iaf_lock`: Tracks live Individual Alpha Frequency (`8.0–12.5 Hz`).
- **SafetySupervisor Invariants**:
  - Mandatory `biphasic_charge_balanced = True` ($Q_{\text{net}} = 0.0\,\mu\text{C}$).
  - Current ceiling `12.0 mA` default (`15.0 mA` absolute hardware limit), pulse width `50–400 µs`, frequency `0.5–100.0 Hz`, charge per phase $\le 4.8\,\mu\text{C}$.
  - Soft-start ramp envelope ($\ge 1.5\,\text{s}$), 10 s watchdog, and instant Emergency Stop (`Spacebar` or `POST /api/stim/estop`).
- **`NP01` 18-Byte Hardware Frame (`>4sBBHHHHHH`)**:
  - Packed binary command (`NP01` magic + version + flags + `seq` + `freq_centihz` + `width_us` + `current_ua` + `duty_permille` + `CRC16-CCITT`) ready for ESP32 / nRF52 BLE or Serial wrist controllers.

### 4. TouchDesigner OSC Map (Default `127.0.0.1:9000`)
| OSC Address | Arguments |
|---|---|
| `/neuropulse/eeg/bands` | `delta, theta, alpha_mu, smr, beta, high_beta, gamma` (relative 0–1) |
| `/neuropulse/eeg/raw` | `TP9, AF7, AF8, TP10` (µV) |
| `/neuropulse/hrv` | `hr_bpm, rmssd_ms, vagal_tone_index, sympathetic_stress_index` |
| `/neuropulse/state` | `mu_alpha_entrainment, motor_urge_index, focus_index, calm_index, iaf_hz` |
| `/neuropulse/stim/pulse` | `enabled (0/1), frequency_hz, current_ma, pulse_width_us, duty_cycle, burst_gate_open (0/1)` |

## Running Locally

```bash
# Start live dashboard & closed-loop engine on http://127.0.0.1:8096
.venv/bin/python scripts/neuropulse_service.py

# Single-step health probe without binding ports
.venv/bin/python scripts/neuropulse_service.py --once --no-osc

# Run test suite
.venv/bin/python -m pytest tests/test_neuropulse.py tests/test_neuropulse_apps.py -q
```

### 5. macOS Apple Silicon App (`integrations/neuropulse/macos/`)
Native SwiftUI + CoreBluetooth `arm64` app (`NeuroPulseMuse.app`) for direct Muse 2 BLE GATT streaming without third-party bridges:
- **CoreBluetooth Driver (`Muse2BluetoothManager.swift`)**: discovers `0xFE8D` / `Muse-*`, writes `h / p21 / s / d` to `273e0001-...`, unpacks 12-bit 256 Hz EEG packets (`TP9, AF7, AF8, TP10, AUX`), and emits `/muse/eeg` + `/muse/elements/horseshoe` UDP OSC packets to `127.0.0.1:5000` (NeuroPulse Engine) and optional `127.0.0.1:9000` (TouchDesigner).
- **Native Cockpit (`NeuroPulseMacApp.swift`)**: 4-channel `Canvas` oscilloscope, Muse horseshoe indicators, Neupulse preset controls, `NP01` frame viewer, and E-Stop synced with `http://127.0.0.1:8096`.

```bash
# Build native Apple Silicon .app bundle
bash integrations/neuropulse/macos/build_app.sh

# Headless protocol self-test (Muse 2 12-bit, OSC 1.0, NP01 CRC16)
integrations/neuropulse/macos/build/NeuroPulseMuse.app/Contents/MacOS/NeuroPulseMuse --self-test

# Open GUI app
open integrations/neuropulse/macos/build/NeuroPulseMuse.app
```

### 6. WearOS Smartwatch App (`integrations/neuropulse/wearos/`)
Standalone Wear OS 3.0+ Kotlin / Jetpack Compose app (`io.hyperspace.neuropulse.wear`):
- **Lettura (`SensorTelemetryManager.kt`)**: reads `Sensor.TYPE_HEART_RATE` + PPG beat intervals (`RMSSD`) + wrist accelerometer tremor, encodes BLE `0x2A37` Heart Rate packets, and posts to `POST /api/webhook/biometrics`.
- **Scrittura (`WristPulseActuator.kt` + `Np01Codec.kt`)**: validates CRC16 `NP01` frames, enforces `SafetyClamps` ($\le 12\,\text{mA}$, $50\text{--}400\,\mu\text{s}$, $\le 4.8\,\mu\text{C}$/phase, E-Stop), drives rhythmic LRA haptic Median Nerve entrainment on the watch, and forwards `NP01` packets over BLE GATT (`0000ff10-...`) to a paired external wrist stimulator.
- **Watch UI (`MainActivity.kt`)**: circular Compose UI with animated phase ring, HR/RMSSD & Muse EEG biomarkers, Rotary Crown intensity adjustment, presets, and 1-tap E-Stop.

```bash
# Build both Wear OS Watch APK (:app) and Android Phone Companion APK (:mobile)
bash integrations/neuropulse/wearos/build_apk.sh

# 1. Install Phone Companion App on your Android smartphone
adb -s <phone-serial> install -r integrations/neuropulse/wearos/mobile/build/outputs/apk/debug/mobile-debug.apk

# 2. Install Wear OS Watch App on your smartwatch via Wi-Fi ADB
# Sull'orologio: Opzioni Sviluppatore -> Debug Wireless -> Accoppia nuovo dispositivo
adb pair <watch-ip>:<pairing-port>
adb connect <watch-ip>:<connect-port>
adb install -r integrations/neuropulse/wearos/app/build/outputs/apk/debug/app-debug.apk

# Oppure installa l'APK direttamente dallo smartphone via 'Bugjaeger Mobile ADB'
```

### 7. Android Phone Companion App (`integrations/neuropulse/wearos/mobile/`)
Companion app nativa Android per smartphone (`io.hyperspace.neuropulse.mobile`, Jetpack Compose Material 3):
- **Wearable Data Layer Bridge (`WearableBridgeManager.kt`)**: comunica con lo smartwatch via Bluetooth/Wi-Fi (`play-services-wearable`: `MessageClient`, `CapabilityClient`). Invia frame `NP01` di stimolazione e comandi E-Stop / preset all'orologio senza che questo debba essere sulla stessa Wi-Fi del Mac, e riceve telemetria (HR, RMSSD, tremore) dall'orologio.
- **Gateway HTTP verso il Mac (`NeuroPulseEngineClient.kt`)**: riceve gli aggiornamenti dal server Mac (`:8096`) e inoltra i dati biometrici della watch al Mac (`POST /api/webhook/biometrics`).
- **Dashboard mobile (`MainActivity.kt`)**: schermata completa con KPI biomarcatori, preset Neupulse MNS, slider corrente mA, pulsante E-STOP, tab di gestione smartwatch con stato installazione app su orologio e guida wireless deploy.
