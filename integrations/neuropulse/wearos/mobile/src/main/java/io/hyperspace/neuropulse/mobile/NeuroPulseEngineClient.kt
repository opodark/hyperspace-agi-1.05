// SPDX-License-Identifier: Apache-2.0
package io.hyperspace.neuropulse.mobile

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

data class EngineState(
    val connected: Boolean = false,
    val baseUrl: String = "http://100.81.234.102:8096",
    val activePreset: String = "neupulse_mns_10hz",
    val controlMode: String = "closed_loop_auto",
    val stimArmed: Boolean = true,
    val estopActive: Boolean = false,
    val muEntrainment: Double = 0.0,
    val motorUrgeIndex: Double = 0.0,
    val calmIndex: Double = 0.0,
    val focusIndex: Double = 0.0,
    val iafHz: Double = 10.0,
    val stimFreqHz: Double = 10.0,
    val stimWidthUs: Int = 200,
    val stimCurrentMa: Double = 0.0,
    val targetCurrentMa: Double = 6.5,
    val hrBpm: Double = 0.0,
    val rmssdMs: Double = 0.0,
    val burstGateOpen: Boolean = false,
    val np01Hex: String = "--",
    val policyReason: String = "Connecting to NeuroPulse Engine...",
    val lastError: String? = null
)

class NeuroPulseEngineClient(
    context: android.content.Context,
    private val onStimFrameReceived: (np01Hex: String) -> Unit
) {
    private val prefs = context.getSharedPreferences("neuropulse_mobile_prefs", android.content.Context.MODE_PRIVATE)
    private val initialBaseUrl = prefs.getString("server_url", null) ?: "http://100.81.234.102:8096"
    private val _state = MutableStateFlow(EngineState(baseUrl = initialBaseUrl))
    val state: StateFlow<EngineState> = _state.asStateFlow()

    fun setBaseUrl(url: String) {
        val clean = url.trim().trimEnd('/')
        if (clean.isBlank()) return
        prefs.edit().putString("server_url", clean).apply()
        _state.value = _state.value.copy(baseUrl = clean)
    }

    suspend fun pollStatus() {
        val url = _state.value.baseUrl
        val result = withContext(Dispatchers.IO) {
            runCatching {
                val conn = (URL("$url/api/status").openConnection() as HttpURLConnection).apply {
                    requestMethod = "GET"
                    connectTimeout = 1500
                    readTimeout = 2000
                }
                try {
                    val stream = if (conn.responseCode in 200..299) conn.inputStream else conn.errorStream
                    val text = BufferedReader(InputStreamReader(stream, Charsets.UTF_8)).use { it.readText() }
                    JSONObject(text)
                } finally {
                    conn.disconnect()
                }
            }
        }
        result.onSuccess { json ->
            applySnapshot(json)
        }.onFailure { err ->
            _state.value = _state.value.copy(
                connected = false,
                lastError = err.message ?: "Failed to connect to engine"
            )
        }
    }

    suspend fun forwardWatchBiometrics(hrBpm: Double, rmssdMs: Double, tremor: Double, bleHrHex: String): JSONObject? {
        val url = _state.value.baseUrl
        val result = withContext(Dispatchers.IO) {
            runCatching {
                val body = JSONObject().apply {
                    put("hr_bpm", hrBpm)
                    if (bleHrHex.isNotBlank()) put("ble_hr_packet_hex", bleHrHex)
                    put("eda_us", 1.2 + tremor * 4.0)
                }
                postJson("$url/api/webhook/biometrics", body)
            }
        }
        return result.getOrNull()?.also { applySnapshot(it) }
    }

    suspend fun setPreset(presetId: String) {
        postCommand("/api/mode", JSONObject().put("preset", presetId))
    }

    suspend fun setControlMode(mode: String) {
        postCommand("/api/mode", JSONObject().put("control_mode", mode))
    }

    suspend fun setArmed(armed: Boolean) {
        postCommand("/api/stim/config", JSONObject().put("enabled", armed))
    }

    suspend fun setTargetCurrentMa(targetMa: Double) {
        val clamped = targetMa.coerceIn(0.0, 12.0)
        postCommand("/api/stim/config", JSONObject().put("target_current_ma", clamped))
    }

    suspend fun setEstop(active: Boolean) {
        postCommand(
            "/api/stim/estop",
            JSONObject().put("active", active).put("reason", "android_companion_estop")
        )
    }

    private suspend fun postCommand(path: String, body: JSONObject) {
        val url = _state.value.baseUrl
        val result = withContext(Dispatchers.IO) {
            runCatching { postJson("$url$path", body) }
        }
        result.onSuccess { applySnapshot(it) }
    }

    private fun applySnapshot(root: JSONObject) {
        val feat = root.optJSONObject("eeg_features")
        val stim = root.optJSONObject("stimulator")
        val hrv = root.optJSONObject("hrv")
        val bio = root.optJSONObject("biometrics")
        val np01 = root.optString("np01_frame_hex", "--")

        if (np01.isNotBlank() && np01 != "--" && np01 != _state.value.np01Hex) {
            onStimFrameReceived(np01)
        }

        val rawHrvHr = hrv?.optDouble("hr_bpm", 0.0) ?: 0.0
        val finalHr = if (rawHrvHr > 0.0) rawHrvHr else (bio?.optDouble("hr_bpm", 0.0) ?: 0.0)

        _state.value = _state.value.copy(
            connected = true,
            activePreset = root.optString("active_preset", "neupulse_mns_10hz"),
            controlMode = root.optString("control_mode", "closed_loop_auto"),
            stimArmed = root.optBoolean("stim_armed", false),
            estopActive = stim?.optBoolean("estop_active", false) ?: false,
            muEntrainment = feat?.optDouble("mu_alpha_entrainment", 0.0) ?: 0.0,
            motorUrgeIndex = feat?.optDouble("motor_urge_index", 0.0) ?: 0.0,
            calmIndex = feat?.optDouble("calm_index", 0.0) ?: 0.0,
            focusIndex = feat?.optDouble("focus_index", 0.0) ?: 0.0,
            iafHz = feat?.optDouble("individual_alpha_freq_hz", 10.0) ?: 10.0,
            stimFreqHz = stim?.optDouble("frequency_hz", 10.0) ?: 10.0,
            stimWidthUs = stim?.optInt("pulse_width_us", 200) ?: 200,
            stimCurrentMa = stim?.optDouble("current_ma", 0.0) ?: 0.0,
            targetCurrentMa = stim?.optDouble("target_current_ma", 6.5) ?: 6.5,
            hrBpm = finalHr,
            rmssdMs = hrv?.optDouble("rmssd_ms", 0.0) ?: 0.0,
            burstGateOpen = stim?.optBoolean("burst_gate_open", false) ?: false,
            np01Hex = np01,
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
            if (code !in 200..299) throw IllegalStateException("HTTP $code: $text")
            return JSONObject(text)
        } finally {
            conn.disconnect()
        }
    }
}
