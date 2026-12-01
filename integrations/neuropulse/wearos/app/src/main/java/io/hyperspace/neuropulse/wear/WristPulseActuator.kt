// SPDX-License-Identifier: Apache-2.0
package io.hyperspace.neuropulse.wear

import android.annotation.SuppressLint
import android.bluetooth.BluetoothGatt
import android.bluetooth.BluetoothGattCharacteristic
import android.content.Context
import android.os.Build
import android.os.VibrationEffect
import android.os.Vibrator
import android.os.VibratorManager
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import java.util.UUID
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt

data class ActuatorState(
    val hapticActive: Boolean = false,
    val bleBridgeConnected: Boolean = false,
    val estopActive: Boolean = false,
    val appliedFrequencyHz: Double = 10.0,
    val appliedCurrentMa: Double = 0.0,
    val appliedPulseWidthUs: Int = 200,
    val lastNp01Hex: String = "--",
    val watchdogOk: Boolean = true
)

class WristPulseActuator(context: Context) {
    companion object {
        val NP01_BLE_SERVICE_UUID: UUID = UUID.fromString("0000ff10-0000-1000-8000-00805f9b34fb")
        val NP01_BLE_RX_CHAR_UUID: UUID = UUID.fromString("0000ff11-0000-1000-8000-00805f9b34fb")
        const val WATCHDOG_TIMEOUT_MS = 10_000L
    }

    private val vibrator: Vibrator = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
        val mgr = context.getSystemService(Context.VIBRATOR_MANAGER_SERVICE) as VibratorManager
        mgr.defaultVibrator
    } else {
        @Suppress("DEPRECATION")
        context.getSystemService(Context.VIBRATOR_SERVICE) as Vibrator
    }

    private var localEstop: Boolean = false
    private var lastCommandTsMs: Long = System.currentTimeMillis()
    private var lastPatternKey: String = ""
    private var attachedGatt: BluetoothGatt? = null
    private var rxCharacteristic: BluetoothGattCharacteristic? = null

    private val _state = MutableStateFlow(ActuatorState())
    val state: StateFlow<ActuatorState> = _state.asStateFlow()

    fun attachBleWristDevice(gatt: BluetoothGatt?) {
        attachedGatt = gatt
        rxCharacteristic = gatt?.getService(NP01_BLE_SERVICE_UUID)?.getCharacteristic(NP01_BLE_RX_CHAR_UUID)
        _state.value = _state.value.copy(bleBridgeConnected = (rxCharacteristic != null))
    }

    fun triggerLocalEstop() {
        localEstop = true
        vibrator.cancel()
        lastPatternKey = ""
        val zeroFrame = Np01Frame(
            enabled = false,
            biphasicChargeBalanced = true,
            estopActive = true,
            burstGateOpen = false,
            seq = 0,
            frequencyHz = 0.0,
            pulseWidthUs = 200,
            currentMa = 0.0,
            dutyCycle = 0.0
        )
        forwardBleFrame(Np01Codec.encode(zeroFrame))
        _state.value = _state.value.copy(
            hapticActive = false,
            estopActive = true,
            appliedCurrentMa = 0.0,
            lastNp01Hex = Np01Codec.encode(zeroFrame).joinToString(" ") { "%02x".format(it.toInt() and 0xFF) }
        )
    }

    fun clearLocalEstop() {
        localEstop = false
        lastCommandTsMs = System.currentTimeMillis()
        _state.value = _state.value.copy(estopActive = false)
    }

    fun applyFrame(rawFrame: Np01Frame) {
        lastCommandTsMs = System.currentTimeMillis()
        val safe = SafetyClamps.enforce(rawFrame, localEstop = localEstop)
        val encoded = Np01Codec.encode(safe)
        val hex = encoded.joinToString(" ") { "%02x".format(it.toInt() and 0xFF) }

        forwardBleFrame(encoded)

        val shouldPulse = safe.enabled && safe.burstGateOpen && !safe.estopActive && safe.currentMa >= 0.3
        if (!shouldPulse) {
            if (lastPatternKey.isNotEmpty()) {
                vibrator.cancel()
                lastPatternKey = ""
            }
        } else {
            // Rhythmic Median Nerve haptic entrainment on the watch's LRA
            val clampedHz = max(1.0, min(25.0, safe.frequencyHz))
            val periodMs = (1000.0 / clampedHz).roundToInt().toLong()
            val onMs = max(12L, min(42L, (periodMs * 0.35).roundToInt().toLong()))
            val offMs = max(10L, periodMs - onMs)
            val amp = max(45, min(255, ((safe.currentMa / SafetyClamps.MAX_SAFE_CURRENT_MA) * 255.0).roundToInt()))
            val key = "${onMs}:${offMs}:${amp / 15}"
            if (key != lastPatternKey && vibrator.hasVibrator()) {
                lastPatternKey = key
                val effect = VibrationEffect.createWaveform(
                    longArrayOf(0L, onMs, offMs),
                    intArrayOf(0, amp, 0),
                    0
                )
                vibrator.vibrate(effect)
            }
        }

        _state.value = _state.value.copy(
            hapticActive = shouldPulse,
            estopActive = safe.estopActive,
            appliedFrequencyHz = safe.frequencyHz,
            appliedCurrentMa = safe.currentMa,
            appliedPulseWidthUs = safe.pulseWidthUs,
            lastNp01Hex = hex,
            watchdogOk = true
        )
    }

    fun checkWatchdog() {
        val ok = (System.currentTimeMillis() - lastCommandTsMs) <= WATCHDOG_TIMEOUT_MS
        if (!ok && lastPatternKey.isNotEmpty()) {
            vibrator.cancel()
            lastPatternKey = ""
            _state.value = _state.value.copy(hapticActive = false, watchdogOk = false, appliedCurrentMa = 0.0)
        } else {
            _state.value = _state.value.copy(watchdogOk = ok)
        }
    }

    fun stopAll() {
        vibrator.cancel()
        lastPatternKey = ""
        _state.value = _state.value.copy(hapticActive = false)
    }

    @SuppressLint("MissingPermission")
    private fun forwardBleFrame(frameBytes: ByteArray) {
        val gatt = attachedGatt ?: return
        val ch = rxCharacteristic ?: return
        try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                gatt.writeCharacteristic(ch, frameBytes, BluetoothGattCharacteristic.WRITE_TYPE_NO_RESPONSE)
            } else {
                @Suppress("DEPRECATION")
                ch.value = frameBytes
                @Suppress("DEPRECATION")
                gatt.writeCharacteristic(ch)
            }
        } catch (_: SecurityException) {
            // Ignored if BLUETOOTH_CONNECT permission was revoked at runtime
        }
    }
}
