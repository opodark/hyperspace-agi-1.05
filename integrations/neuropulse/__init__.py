# SPDX-License-Identifier: Apache-2.0
"""NeuroPulse: Closed-Loop Bio-Sensing (Muse 2 EEG + Smartwatch) & Modular Neuro-Stimulation."""

from integrations.neuropulse.dsp import BiquadFilter, EEG_BANDS, compute_eeg_features, compute_psd
from integrations.neuropulse.engine import CONTROL_MODES, INPUT_SOURCES, NeuroPulseEngine
from integrations.neuropulse.osc import (
    OscUdpClient,
    OscUdpServer,
    decode_osc_message,
    decode_osc_packet,
    encode_osc_message,
)
from integrations.neuropulse.sensors import (
    BLE_HEART_RATE_MEASUREMENT_UUID,
    BLE_HEART_RATE_SERVICE_UUID,
    MUSE_CHANNELS,
    MUSE_GATT_CTRL,
    MUSE_GATT_EEG,
    MUSE_SERVICE_UUID,
    SIMULATOR_STATES,
    BioSignalSimulator,
    Muse2BleScanner,
    compute_hrv_metrics,
    pack_muse2_eeg_packet,
    parse_ble_heart_rate_packet,
    unpack_muse2_eeg_packet,
)
from integrations.neuropulse.stimulator import (
    STIM_PRESETS,
    PulseTrainSpec,
    SafetySupervisor,
    crc16_ccitt,
    decode_np01_frame,
    encode_np01_frame,
)

__all__ = [
    "BLE_HEART_RATE_MEASUREMENT_UUID",
    "BLE_HEART_RATE_SERVICE_UUID",
    "BiquadFilter",
    "BioSignalSimulator",
    "CONTROL_MODES",
    "EEG_BANDS",
    "INPUT_SOURCES",
    "MUSE_CHANNELS",
    "MUSE_GATT_CTRL",
    "MUSE_GATT_EEG",
    "MUSE_SERVICE_UUID",
    "Muse2BleScanner",
    "NeuroPulseEngine",
    "OscUdpClient",
    "OscUdpServer",
    "PulseTrainSpec",
    "SIMULATOR_STATES",
    "STIM_PRESETS",
    "SafetySupervisor",
    "compute_eeg_features",
    "compute_hrv_metrics",
    "compute_psd",
    "crc16_ccitt",
    "decode_np01_frame",
    "decode_osc_message",
    "decode_osc_packet",
    "encode_np01_frame",
    "encode_osc_message",
    "pack_muse2_eeg_packet",
    "parse_ble_heart_rate_packet",
    "unpack_muse2_eeg_packet",
]
