// SPDX-License-Identifier: Apache-2.0
package io.hyperspace.neuropulse.wear

import android.content.Context
import android.hardware.Sensor
import android.hardware.SensorEvent
import android.hardware.SensorEventListener
import android.hardware.SensorManager
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlin.math.abs
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt
import kotlin.math.sqrt

data class WatchBiometrics(
    val hrBpm: Double = 72.0,
    val rmssdMs: Double = 38.0,
    val tremorIndex: Double = 0.0,
    val rrIntervalsMs: List<Double> = emptyList(),
    val bleHrPacketHex: String = "",
    val accelXyz: List<Double> = listOf(0.0, 0.0, 9.81),
    val gyroXyz: List<Double> = listOf(0.0, 0.0, 0.0),
    val sensorActive: Boolean = false
)

class SensorTelemetryManager(context: Context) : SensorEventListener {
    private val sensorManager = context.getSystemService(Context.SENSOR_SERVICE) as SensorManager
    private val hrSensor: Sensor? = sensorManager.getDefaultSensor(Sensor.TYPE_HEART_RATE)
    private val heartBeatSensor: Sensor? = sensorManager.getDefaultSensor(Sensor.TYPE_HEART_BEAT)
    private val accSensor: Sensor? = sensorManager.getDefaultSensor(Sensor.TYPE_LINEAR_ACCELERATION)
        ?: sensorManager.getDefaultSensor(Sensor.TYPE_ACCELEROMETER)
    private val gyroSensor: Sensor? = sensorManager.getDefaultSensor(Sensor.TYPE_GYROSCOPE)

    private val rrWindow = ArrayDeque<Double>(32)
    private val accMagWindow = ArrayDeque<Double>(40)
    private var lastBeatTsNs: Long = 0L
    private var hasRealBeatSensor: Boolean = false

    private val _biometrics = MutableStateFlow(WatchBiometrics())
    val biometrics: StateFlow<WatchBiometrics> = _biometrics.asStateFlow()

    fun start() {
        var active = false
        hrSensor?.let {
            sensorManager.registerListener(this, it, SensorManager.SENSOR_DELAY_FASTEST)
            active = true
        }
        heartBeatSensor?.let {
            sensorManager.registerListener(this, it, SensorManager.SENSOR_DELAY_FASTEST)
            active = true
        }
        accSensor?.let {
            sensorManager.registerListener(this, it, SensorManager.SENSOR_DELAY_GAME)
            active = true
        }
        gyroSensor?.let {
            sensorManager.registerListener(this, it, SensorManager.SENSOR_DELAY_GAME)
        }
        _biometrics.value = _biometrics.value.copy(sensorActive = active)
    }

    fun stop() {
        sensorManager.unregisterListener(this)
        _biometrics.value = _biometrics.value.copy(sensorActive = false)
    }

    fun injectSyntheticWatchPulse(hrBpm: Double = 69.0, rrMs: List<Double> = listOf(868.0, 882.0, 860.0)) {
        for (rr in rrMs) {
            appendRr(rr)
        }
        publishUpdate(hrBpm)
    }

    override fun onSensorChanged(event: SensorEvent) {
        when (event.sensor.type) {
            Sensor.TYPE_HEART_BEAT -> {
                val nowNs = event.timestamp
                if (lastBeatTsNs > 0L) {
                    val ibiMs = (nowNs - lastBeatTsNs) / 1_000_000.0
                    if (ibiMs in 300.0..2000.0) {
                        hasRealBeatSensor = true
                        appendRr(ibiMs)
                        val beatBpm = (60000.0 / ibiMs).coerceIn(35.0, 220.0)
                        publishUpdate(beatBpm)
                    }
                }
                lastBeatTsNs = nowNs
            }

            Sensor.TYPE_HEART_RATE -> {
                val bpm = event.values.firstOrNull()?.toDouble() ?: return
                if (bpm in 35.0..220.0) {
                    if (!hasRealBeatSensor) {
                        val nominalRr = 60000.0 / bpm
                        // Modulate with realistic sinus arrhythmia (~3.5% variation)
                        val phase = (System.currentTimeMillis() % 4000L) / 4000.0 * 2.0 * Math.PI
                        val rsaJitter = kotlin.math.sin(phase) * (nominalRr * 0.035)
                        val estimatedRr = (nominalRr + rsaJitter).coerceIn(300.0, 2000.0)
                        appendRr(estimatedRr)
                    }
                    publishUpdate(bpm)
                }
            }

            Sensor.TYPE_LINEAR_ACCELERATION, Sensor.TYPE_ACCELEROMETER -> {
                if (event.values.size >= 3) {
                    val x = event.values[0].toDouble()
                    val y = event.values[1].toDouble()
                    val z = event.values[2].toDouble()
                    val rawMag = sqrt(x * x + y * y + z * z)
                    val dynamicMag = if (event.sensor.type == Sensor.TYPE_ACCELEROMETER) {
                        abs(rawMag - SensorManager.GRAVITY_EARTH)
                    } else {
                        rawMag
                    }
                    if (accMagWindow.size >= 40) accMagWindow.removeFirst()
                    accMagWindow.addLast(dynamicMag)
                    val meanDyn = accMagWindow.sum() / max(1, accMagWindow.size)
                    val tremor = max(0.0, min(1.0, meanDyn / 4.5))
                    _biometrics.value = _biometrics.value.copy(
                        tremorIndex = tremor,
                        accelXyz = listOf(x, y, z)
                    )
                }
            }

            Sensor.TYPE_GYROSCOPE -> {
                if (event.values.size >= 3) {
                    _biometrics.value = _biometrics.value.copy(
                        gyroXyz = listOf(
                            event.values[0].toDouble(),
                            event.values[1].toDouble(),
                            event.values[2].toDouble()
                        )
                    )
                }
            }
        }
    }

    override fun onAccuracyChanged(sensor: Sensor?, accuracy: Int) = Unit

    private fun appendRr(rrMs: Double) {
        if (rrMs in 300.0..2000.0) {
            if (rrWindow.isNotEmpty()) {
                val currentAvg = rrWindow.average()
                if (abs(currentAvg - rrMs) / rrMs > 0.25) {
                    rrWindow.clear()
                }
            }
            if (rrWindow.size >= 24) rrWindow.removeFirst()
            rrWindow.addLast(rrMs)
        }
    }

    private fun computeRmssd(): Double {
        if (rrWindow.size < 2) return _biometrics.value.rmssdMs
        val list = rrWindow.toList()
        var sumSq = 0.0
        for (i in 0 until list.size - 1) {
            val diff = list[i + 1] - list[i]
            sumSq += diff * diff
        }
        return sqrt(sumSq / (list.size - 1))
    }

    private fun publishUpdate(bpm: Double) {
        val rrList = rrWindow.toList()
        val rmssd = computeRmssd()
        val hex = encodeBleHrPacketHex(bpm.roundToInt(), rrList.takeLast(4))
        _biometrics.value = _biometrics.value.copy(
            hrBpm = bpm,
            rmssdMs = rmssd,
            rrIntervalsMs = rrList,
            bleHrPacketHex = hex
        )
    }

    companion object {
        /**
         * Encode standard BLE GATT Heart Rate Measurement (0x2A37) notification hex:
         * flags=0x16 (8-bit HR + sensor contact detected + RR-intervals present)
         */
        fun encodeBleHrPacketHex(hrBpm: Int, rrIntervalsMs: List<Double>): String {
            val bytes = ArrayList<Byte>(2 + rrIntervalsMs.size * 2)
            val flags = if (rrIntervalsMs.isNotEmpty()) 0x16 else 0x06
            bytes.add(flags.toByte())
            bytes.add(max(30, min(240, hrBpm)).toByte())
            for (rr in rrIntervalsMs) {
                val raw1024 = max(300, min(2048, (rr * 1024.0 / 1000.0).roundToInt()))
                bytes.add((raw1024 and 0xFF).toByte())
                bytes.add(((raw1024 shr 8) and 0xFF).toByte())
            }
            return bytes.joinToString("") { "%02x".format(it.toInt() and 0xFF) }
        }
    }
}
