// SPDX-License-Identifier: Apache-2.0
package io.hyperspace.neuropulse.mobile

import android.content.Context
import com.google.android.gms.wearable.CapabilityClient
import com.google.android.gms.wearable.MessageClient
import com.google.android.gms.wearable.Node
import com.google.android.gms.wearable.Wearable
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import kotlinx.coroutines.tasks.await
import org.json.JSONObject

data class WatchNodeInfo(
    val id: String,
    val name: String,
    val isNearby: Boolean,
    val hasWearApp: Boolean
)

data class WatchBridgeState(
    val connectedNodes: List<WatchNodeInfo> = emptyList(),
    val activeNode: WatchNodeInfo? = null,
    val lastWatchHrBpm: Double = 0.0,
    val lastWatchRmssdMs: Double = 0.0,
    val lastWatchTremor: Double = 0.0,
    val lastHapticActive: Boolean = false,
    val lastMessageRxTs: Long = 0L,
    val statusMessage: String = "Scanning for paired Wear OS watch..."
)

class WearableBridgeManager(
    private val context: Context,
    private val scope: CoroutineScope,
    private val onWatchBiometricsReceived: (hrBpm: Double, rmssdMs: Double, tremor: Double, bleHrHex: String) -> Unit
) : MessageClient.OnMessageReceivedListener, CapabilityClient.OnCapabilityChangedListener {

    private val messageClient = Wearable.getMessageClient(context)
    private val nodeClient = Wearable.getNodeClient(context)
    private val capabilityClient = Wearable.getCapabilityClient(context)

    private val _state = MutableStateFlow(WatchBridgeState())
    val state: StateFlow<WatchBridgeState> = _state.asStateFlow()

    companion object {
        const val CAPABILITY_WEAR_APP = "neuropulse_wear_app"
        const val PATH_STIM_FRAME = "/neuropulse/stim/frame"
        const val PATH_CMD_ESTOP = "/neuropulse/cmd/estop"
        const val PATH_CMD_PRESET = "/neuropulse/cmd/preset"
        const val PATH_CMD_MA = "/neuropulse/cmd/ma"
        const val PATH_CMD_SERVER_URL = "/neuropulse/cmd/server_url"
        const val PATH_TELEMETRY_BIO = "/neuropulse/telemetry/biometrics"
        const val PATH_TELEMETRY_ACTUATOR = "/neuropulse/telemetry/actuator"
        const val PATH_TELEMETRY_ENGINE_MIRROR = "/neuropulse/telemetry/engine_mirror"
    }

    fun sendEngineMirrorToWatch(json: JSONObject) {
        scope.launch(Dispatchers.IO) {
            runCatching {
                val bytes = json.toString().toByteArray(Charsets.UTF_8)
                val nodes = nodeClient.connectedNodes.await()
                for (node in nodes) {
                    messageClient.sendMessage(node.id, PATH_TELEMETRY_ENGINE_MIRROR, bytes).await()
                }
            }
        }
    }

    fun start() {
        messageClient.addListener(this)
        capabilityClient.addListener(this, CAPABILITY_WEAR_APP)
        refreshNodes()
    }

    fun stop() {
        messageClient.removeListener(this)
        capabilityClient.removeListener(this)
    }

    fun refreshNodes() {
        scope.launch(Dispatchers.IO) {
            runCatching {
                val nodes = nodeClient.connectedNodes.await()
                val capability = capabilityClient.getCapability(
                    CAPABILITY_WEAR_APP,
                    CapabilityClient.FILTER_ALL
                ).await()
                val capableNodeIds = capability.nodes.map { it.id }.toSet()

                val list = nodes.map { n ->
                    WatchNodeInfo(
                        id = n.id,
                        name = n.displayName,
                        isNearby = n.isNearby,
                        hasWearApp = capableNodeIds.contains(n.id)
                    )
                }
                val active = list.firstOrNull { it.isNearby } ?: list.firstOrNull()
                val status = if (list.isEmpty()) {
                    "No paired Wear OS smartwatch found via Bluetooth"
                } else if (active?.hasWearApp == true) {
                    "Connected to ${active.name} (NeuroPulse Wear App Active)"
                } else {
                    "Connected to ${active?.name ?: "Watch"} (App not installed yet on watch)"
                }

                _state.value = _state.value.copy(
                    connectedNodes = list,
                    activeNode = active,
                    statusMessage = status
                )
            }.onFailure { err ->
                _state.value = _state.value.copy(
                    statusMessage = "Wearable discovery error: ${err.message}"
                )
            }
        }
    }

    fun sendStimFrameToWatch(np01Hex: String) {
        val node = _state.value.activeNode ?: return
        scope.launch(Dispatchers.IO) {
            runCatching {
                messageClient.sendMessage(node.id, PATH_STIM_FRAME, np01Hex.toByteArray(Charsets.UTF_8)).await()
            }
        }
    }

    fun sendEstopToWatch(active: Boolean) {
        val node = _state.value.activeNode ?: return
        scope.launch(Dispatchers.IO) {
            runCatching {
                val payload = if (active) "1" else "0"
                messageClient.sendMessage(node.id, PATH_CMD_ESTOP, payload.toByteArray(Charsets.UTF_8)).await()
            }
        }
    }

    fun sendPresetToWatch(presetId: String) {
        val node = _state.value.activeNode ?: return
        scope.launch(Dispatchers.IO) {
            runCatching {
                messageClient.sendMessage(node.id, PATH_CMD_PRESET, presetId.toByteArray(Charsets.UTF_8)).await()
            }
        }
    }

    fun sendTargetMaToWatch(targetMa: Double) {
        val node = _state.value.activeNode ?: return
        scope.launch(Dispatchers.IO) {
            runCatching {
                val payload = targetMa.toString()
                messageClient.sendMessage(node.id, PATH_CMD_MA, payload.toByteArray(Charsets.UTF_8)).await()
            }
        }
    }

    fun sendServerUrlToWatch(url: String) {
        val clean = url.trim().trimEnd('/')
        if (clean.isBlank()) return
        scope.launch(Dispatchers.IO) {
            runCatching {
                val bytes = clean.toByteArray(Charsets.UTF_8)
                val nodes = nodeClient.connectedNodes.await()
                for (node in nodes) {
                    messageClient.sendMessage(node.id, PATH_CMD_SERVER_URL, bytes).await()
                }
            }
        }
    }

    override fun onMessageReceived(messageEvent: com.google.android.gms.wearable.MessageEvent) {
        when (messageEvent.path) {
            PATH_TELEMETRY_BIO -> {
                runCatching {
                    val json = JSONObject(String(messageEvent.data, Charsets.UTF_8))
                    val hr = json.optDouble("hr_bpm", 0.0)
                    val rmssd = json.optDouble("rmssd_ms", 0.0)
                    val tremor = json.optDouble("tremor_index", 0.0)
                    val hex = json.optString("ble_hr_hex", "")
                    _state.value = _state.value.copy(
                        lastWatchHrBpm = hr,
                        lastWatchRmssdMs = rmssd,
                        lastWatchTremor = tremor,
                        lastMessageRxTs = System.currentTimeMillis()
                    )
                    onWatchBiometricsReceived(hr, rmssd, tremor, hex)
                }
            }
            PATH_TELEMETRY_ACTUATOR -> {
                runCatching {
                    val json = JSONObject(String(messageEvent.data, Charsets.UTF_8))
                    val haptic = json.optBoolean("haptic_active", false)
                    _state.value = _state.value.copy(
                        lastHapticActive = haptic,
                        lastMessageRxTs = System.currentTimeMillis()
                    )
                }
            }
        }
    }

    override fun onCapabilityChanged(capabilityInfo: com.google.android.gms.wearable.CapabilityInfo) {
        refreshNodes()
    }
}
