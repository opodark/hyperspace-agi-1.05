// SPDX-License-Identifier: Apache-2.0
package io.hyperspace.neuropulse.wear

import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt

data class Np01Frame(
    val version: Int = 1,
    val enabled: Boolean,
    val biphasicChargeBalanced: Boolean = true,
    val estopActive: Boolean = false,
    val burstGateOpen: Boolean = true,
    val seq: Int,
    val frequencyHz: Double,
    val pulseWidthUs: Int,
    val currentMa: Double,
    val dutyCycle: Double,
    val crc16: Int = 0
)

object SafetyClamps {
    const val MAX_SAFE_CURRENT_MA = 12.0
    const val MIN_PULSE_WIDTH_US = 50
    const val MAX_PULSE_WIDTH_US = 400
    const val MIN_FREQ_HZ = 0.5
    const val MAX_FREQ_HZ = 100.0
    const val MAX_CHARGE_PER_PHASE_UC = 4.8

    fun enforce(frame: Np01Frame, localEstop: Boolean): Np01Frame {
        if (localEstop || frame.estopActive) {
            return frame.copy(
                enabled = false,
                estopActive = true,
                biphasicChargeBalanced = true,
                currentMa = 0.0
            )
        }
        val safeFreq = max(MIN_FREQ_HZ, min(MAX_FREQ_HZ, frame.frequencyHz))
        val safeWidth = max(MIN_PULSE_WIDTH_US, min(MAX_PULSE_WIDTH_US, frame.pulseWidthUs))
        val chargeCeilingMa = (MAX_CHARGE_PER_PHASE_UC * 1000.0) / safeWidth.toDouble()
        val maxAllowedMa = min(MAX_SAFE_CURRENT_MA, chargeCeilingMa)
        val safeCurrent = max(0.0, min(maxAllowedMa, frame.currentMa))
        return frame.copy(
            biphasicChargeBalanced = true,
            frequencyHz = safeFreq,
            pulseWidthUs = safeWidth,
            currentMa = safeCurrent
        )
    }
}

object Np01Codec {
    private val MAGIC = byteArrayOf(0x4E, 0x50, 0x30, 0x31) // "NP01"

    fun crc16Ccitt(data: ByteArray, length: Int = data.size, init: Int = 0xFFFF): Int {
        var crc = init and 0xFFFF
        for (i in 0 until length) {
            crc = crc xor ((data[i].toInt() and 0xFF) shl 8)
            for (bit in 0 until 8) {
                crc = if ((crc and 0x8000) != 0) {
                    ((crc shl 1) xor 0x1021) and 0xFFFF
                } else {
                    (crc shl 1) and 0xFFFF
                }
            }
        }
        return crc and 0xFFFF
    }

    fun encode(frame: Np01Frame): ByteArray {
        val flags = (if (frame.enabled) 0x01 else 0) or
            (if (frame.biphasicChargeBalanced) 0x02 else 0) or
            (if (frame.estopActive) 0x04 else 0) or
            (if (frame.burstGateOpen) 0x08 else 0)

        val freqCenti = max(0, min(65535, (frame.frequencyHz * 100.0).roundToInt()))
        val widthUs = max(0, min(65535, frame.pulseWidthUs))
        val currentUa = max(0, min(65535, (frame.currentMa * 1000.0).roundToInt()))
        val dutyPermille = max(0, min(1000, (frame.dutyCycle * 1000.0).roundToInt()))

        val out = ByteArray(18)
        MAGIC.copyInto(out, 0)
        out[4] = (frame.version and 0xFF).toByte()
        out[5] = (flags and 0xFF).toByte()
        out[6] = ((frame.seq shr 8) and 0xFF).toByte()
        out[7] = (frame.seq and 0xFF).toByte()
        out[8] = ((freqCenti shr 8) and 0xFF).toByte()
        out[9] = (freqCenti and 0xFF).toByte()
        out[10] = ((widthUs shr 8) and 0xFF).toByte()
        out[11] = (widthUs and 0xFF).toByte()
        out[12] = ((currentUa shr 8) and 0xFF).toByte()
        out[13] = (currentUa and 0xFF).toByte()
        out[14] = ((dutyPermille shr 8) and 0xFF).toByte()
        out[15] = (dutyPermille and 0xFF).toByte()

        val crc = crc16Ccitt(out, 16)
        out[16] = ((crc shr 8) and 0xFF).toByte()
        out[17] = (crc and 0xFF).toByte()
        return out
    }

    fun decode(bytes: ByteArray): Np01Frame {
        require(bytes.size == 18) { "Expected 18-byte NP01 frame, got ${bytes.size}" }
        for (i in 0 until 4) {
            require(bytes[i] == MAGIC[i]) { "Invalid NP01 magic header" }
        }
        val expectedCrc = crc16Ccitt(bytes, 16)
        val actualCrc = ((bytes[16].toInt() and 0xFF) shl 8) or (bytes[17].toInt() and 0xFF)
        require(expectedCrc == actualCrc) {
            "NP01 CRC mismatch: expected 0x${expectedCrc.toString(16)}, got 0x${actualCrc.toString(16)}"
        }

        val flags = bytes[5].toInt() and 0xFF
        val seq = ((bytes[6].toInt() and 0xFF) shl 8) or (bytes[7].toInt() and 0xFF)
        val freqCenti = ((bytes[8].toInt() and 0xFF) shl 8) or (bytes[9].toInt() and 0xFF)
        val widthUs = ((bytes[10].toInt() and 0xFF) shl 8) or (bytes[11].toInt() and 0xFF)
        val currentUa = ((bytes[12].toInt() and 0xFF) shl 8) or (bytes[13].toInt() and 0xFF)
        val dutyPermille = ((bytes[14].toInt() and 0xFF) shl 8) or (bytes[15].toInt() and 0xFF)

        return Np01Frame(
            version = bytes[4].toInt() and 0xFF,
            enabled = (flags and 0x01) != 0,
            biphasicChargeBalanced = (flags and 0x02) != 0,
            estopActive = (flags and 0x04) != 0,
            burstGateOpen = (flags and 0x08) != 0,
            seq = seq,
            frequencyHz = freqCenti / 100.0,
            pulseWidthUs = widthUs,
            currentMa = currentUa / 1000.0,
            dutyCycle = dutyPermille / 1000.0,
            crc16 = actualCrc
        )
    }

    fun fromHex(hexString: String): Np01Frame {
        val clean = hexString.replace(" ", "").trim()
        require(clean.length == 36) { "Expected 36 hex characters for 18-byte NP01 frame" }
        val bytes = ByteArray(18) { i ->
            clean.substring(i * 2, i * 2 + 2).toInt(16).toByte()
        }
        return decode(bytes)
    }
}
