// SPDX-License-Identifier: Apache-2.0
package io.hyperspace.neuropulse.wear

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import java.io.BufferedReader
import java.io.InputStreamReader
import java.io.OutputStreamWriter
import java.net.HttpURLConnection
import java.net.URL

data class EngineMirrorState(
    val connected: Boolean = false,
    val baseUrl: String = "http://100.81.234.102:8096",
    val activePreset: String = "neupulse_mns_10hz",
    val controlMode: String = "closed_loop_auto",
    val stimArmed: Boolean = true,
    val estopActive: Boolean = false,
    val muEntrainment: Double = 0.0,
    val motorUrgeIndex: Double = 0.0,
    val calmIndex: Double = 0.0,
    val iafHz: Double = 10.0,
    val targetCurrentMa: Double = 6.5,
    val policyReason: String = "Connecting...",
    val isBtRelayActive: Boolean = false,
    val lastError: String? = null
)

class NeuroPulseSyncClient(
    context: android.content.Context,
    private val actuator: WristPulseActuator,
    fallbackUrl: String = "http://100.81.234.102:8096"
) {
    private val prefs = context.getSharedPreferences("neuropulse_wear_prefs", android.content.Context.MODE_PRIVATE)
    private val initialBaseUrl = prefs.getString("server_url", null) ?: fallbackUrl
    private val _engineState = MutableStateFlow(EngineMirrorState(baseUrl = initialBaseUrl))
    val engineState: StateFlow<EngineMirrorState> = _engineState.asStateFlow()

    fun setBtRelayActive(active: Boolean) {
        _engineState.value = _engineState.value.copy(
            isBtRelayActive = active,
            connected = if (active) true else _engineState.value.connected,
            policyReason = if (active) "BT Relay (S24 Ultra)" else _engineState.value.policyReason
        )
    }

    fun setBaseUrl(url: String) {
        val normalized = url.trim().trimEnd('/')
        if (normalized.isBlank()) return
        prefs.edit().putString("server_url", normalized).apply()
        _engineState.value = _engineState.value.copy(baseUrl = normalized)
    }

    fun applyMirrorState(root: JSONObject, source: String = "Bluetooth Relay (Phone)") {
        applySnapshot(root)
        _engineState.value = _engineState.value.copy(
            connected = true,
            lastError = null,
            policyReason = source
        )
    }

    suspend fun syncTick(watchBio: WatchBiometrics) {
        val currentUrl = _engineState.value.baseUrl
        val result = withContext(Dispatchers.IO) {
            runCatching {
                val payload = JSONObject().apply {
                    put("hr_bpm", watchBio.hrBpm)
                    put("eda_us", 1.2 + watchBio.tremorIndex * 4.0)
                    put(
                        "imu",
                        JSONObject().apply {
                            put("acc", JSONArray(watchBio.accelXyz))
                            put("gyro", JSONArray(watchBio.gyroXyz))
                        }
                    )
                    if (watchBio.rrIntervalsMs.isNotEmpty()) {
                        put("rr_ms", JSONArray(watchBio.rrIntervalsMs.takeLast(4)))
                    }
                    if (watchBio.bleHrPacketHex.isNotEmpty()) {
                        put("ble_hr_packet_hex", watchBio.bleHrPacketHex)
                    }
                }
                postJson("$currentUrl/api/webhook/biometrics", payload)
            }
        }

        result.onSuccess { json ->
            applySnapshot(json)
        }.onFailure { err ->
            actuator.checkWatchdog()
            _engineState.value = _engineState.value.copy(
                connected = false,
                lastError = err.message ?: "Connection failed"
            )
        }
    }

    suspend fun setPreset(presetId: String) {
        sendCommand("/api/mode", JSONObject().put("preset", presetId))
    }

    suspend fun setArmed(armed: Boolean) {
        sendCommand("/api/stim/config", JSONObject().put("enabled", armed))
    }

    suspend fun setTargetCurrentMa(targetMa: Double) {
        val clamped = targetMa.coerceIn(0.0, SafetyClamps.MAX_SAFE_CURRENT_MA)
        sendCommand("/api/stim/config", JSONObject().put("target_current_ma", clamped))
    }

    suspend fun triggerEstop() {
        actuator.triggerLocalEstop()
        sendCommand(
            "/api/stim/estop",
            JSONObject().put("active", true).put("reason", "wearos_watch_estop")
        )
    }

    suspend fun clearEstop() {
        actuator.clearLocalEstop()
        sendCommand("/api/stim/estop", JSONObject().put("active", false))
    }

    private suspend fun sendCommand(path: String, body: JSONObject) {
        val currentUrl = _engineState.value.baseUrl
        val result = withContext(Dispatchers.IO) {
            runCatching { postJson("$currentUrl$path", body) }
        }
        result.onSuccess { applySnapshot(it) }
    }

    private fun applySnapshot(root: JSONObject) {
        val feat = root.optJSONObject("eeg_features")
        val stim = root.optJSONObject("stimulator")
        val np01Hex = root.optString("np01_frame_hex", "")

        if (np01Hex.isNotBlank()) {
            runCatching { Np01Codec.fromHex(np01Hex) }
                .onSuccess { frame -> actuator.applyFrame(frame) }
        }

        _engineState.value = _engineState.value.copy(
            connected = true,
            activePreset = root.optString("active_preset", "neupulse_mns_10hz"),
            controlMode = root.optString("control_mode", "closed_loop_auto"),
            stimArmed = root.optBoolean("stim_armed", false),
            estopActive = stim?.optBoolean("estop_active", false) ?: false,
            muEntrainment = feat?.optDouble("mu_alpha_entrainment", 0.0) ?: 0.0,
            motorUrgeIndex = feat?.optDouble("motor_urge_index", 0.0) ?: 0.0,
            calmIndex = feat?.optDouble("calm_index", 0.0) ?: 0.0,
            iafHz = feat?.optDouble("individual_alpha_freq_hz", 10.0) ?: 10.0,
            targetCurrentMa = stim?.optDouble("target_current_ma", 6.5) ?: 6.5,
            policyReason = root.optString("policy_reason", ""),
            lastError = null
        )
    }

    private fun postJson(urlStr: String, body: JSONObject): JSONObject {
        val conn = (URL(urlStr).openConnection() as HttpURLConnection).apply {
            requestMethod = "POST"
            connectTimeout = 1500
            readTimeout = 2000
            doOutput = true
            setRequestProperty("Content-Type", "application/json; charset=utf-8")
        }
        try {
            OutputStreamWriter(conn.outputStream, Charsets.UTF_8).use { writer ->
                writer.write(body.toString())
                writer.flush()
            }
            val code = conn.responseCode
            val stream = if (code in 200..299) conn.inputStream else conn.errorStream
            val text = BufferedReader(InputStreamReader(stream, Charsets.UTF_8)).use { it.readText() }
            if (code !in 200..299) {
                throw IllegalStateException("HTTP $code: $text")
            }
            return JSONObject(text)
        } finally {
            conn.disconnect()
        }
    }
}
