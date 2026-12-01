// SPDX-License-Identifier: Apache-2.0
package io.hyperspace.neuropulse.wear

import android.Manifest
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.content.pm.ServiceInfo
import android.net.wifi.WifiManager
import android.os.Build
import android.os.IBinder
import android.os.PowerManager
import androidx.core.content.ContextCompat
import com.google.android.gms.wearable.MessageClient
import com.google.android.gms.wearable.MessageEvent
import com.google.android.gms.wearable.Wearable
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.tasks.await
import org.json.JSONArray
import org.json.JSONObject

/**
 * Persistent foreground health service keeping Galaxy Watch BioActive PPG / IMU telemetry,
 * Wearable Data Layer relay, and Mac HTTP (:8096) closed-loop synchronization alive
 * while the declarative WFF watch face is active.
 */
class NeuroPulseBiofeedbackService : Service(), MessageClient.OnMessageReceivedListener {

    private val serviceScope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private lateinit var telemetry: SensorTelemetryManager
    private lateinit var actuator: WristPulseActuator
    private lateinit var syncClient: NeuroPulseSyncClient

    private var wakeLock: PowerManager.WakeLock? = null
    private var wifiLock: WifiManager.WifiLock? = null
    private var loopStarted = false

    companion object {
        private const val CHANNEL_ID = "neuropulse_biofeedback"
        private const val NOTIFICATION_ID = 1001
        private const val PATH_STIM_FRAME = "/neuropulse/stim/frame"
        private const val PATH_CMD_ESTOP = "/neuropulse/cmd/estop"
        private const val PATH_CMD_PRESET = "/neuropulse/cmd/preset"
        private const val PATH_CMD_MA = "/neuropulse/cmd/ma"
        private const val PATH_CMD_SERVER_URL = "/neuropulse/cmd/server_url"
        private const val PATH_TELEMETRY_BIO = "/neuropulse/telemetry/biometrics"
        private const val PATH_TELEMETRY_MIRROR = "/neuropulse/telemetry/engine_mirror"

        fun start(context: Context) {
            val appCtx = context.applicationContext
            val hasSensors = ContextCompat.checkSelfPermission(
                appCtx,
                Manifest.permission.BODY_SENSORS
            ) == PackageManager.PERMISSION_GRANTED
            if (!hasSensors) return

            val intent = Intent(appCtx, NeuroPulseBiofeedbackService::class.java)
            runCatching {
                ContextCompat.startForegroundService(appCtx, intent)
            }
        }
    }

    override fun onCreate() {
        super.onCreate()
        telemetry = NeuroPulseRuntime.getTelemetry(applicationContext)
        actuator = NeuroPulseRuntime.getActuator(applicationContext)
        syncClient = NeuroPulseRuntime.getSyncClient(applicationContext)

        createNotificationChannel()
        if (!enterForegroundSafely()) {
            stopSelf()
            return
        }

        acquireLocks()
        Wearable.getMessageClient(this).addListener(this)
        telemetry.start()

        val discovery = LanDiscoveryManager(applicationContext, serviceScope) { discoveredUrl ->
            syncClient.setBaseUrl(discoveredUrl)
        }
        discovery.startListening()

        startTelemetryLoop()
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (!enterForegroundSafely()) {
            stopSelf()
            return START_NOT_STICKY
        }
        telemetry.start()
        startTelemetryLoop()
        return START_STICKY
    }

    override fun onDestroy() {
        serviceScope.cancel()
        Wearable.getMessageClient(this).removeListener(this)
        telemetry.stop()
        actuator.stopAll()
        releaseLocks()
        super.onDestroy()
    }

    override fun onBind(intent: Intent?): IBinder? = null

    private fun enterForegroundSafely(): Boolean {
        val hasSensors = ContextCompat.checkSelfPermission(
            this,
            Manifest.permission.BODY_SENSORS
        ) == PackageManager.PERMISSION_GRANTED
        if (!hasSensors) return false

        val notification = buildNotification()
        return try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
                startForeground(
                    NOTIFICATION_ID,
                    notification,
                    ServiceInfo.FOREGROUND_SERVICE_TYPE_HEALTH
                )
            } else {
                startForeground(NOTIFICATION_ID, notification)
            }
            true
        } catch (_: SecurityException) {
            false
        }
    }

    private fun createNotificationChannel() {
        val mgr = getSystemService(NotificationManager::class.java) ?: return
        val channel = NotificationChannel(
            CHANNEL_ID,
            "NeuroPulse Biofeedback",
            NotificationManager.IMPORTANCE_LOW
        ).apply {
            description = "Keeps continuous BioActive PPG telemetry and closed-loop sync active."
            setShowBadge(false)
        }
        mgr.createNotificationChannel(channel)
    }

    private fun buildNotification(): Notification {
        val launchIntent = Intent(this, MainActivity::class.java).apply {
            flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP
        }
        val pi = PendingIntent.getActivity(
            this,
            0,
            launchIntent,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        )
        return Notification.Builder(this, CHANNEL_ID)
            .setContentTitle("NeuroPulse Biofeedback")
            .setContentText("Live PPG & closed-loop sync active")
            .setSmallIcon(android.R.drawable.ic_menu_compass)
            .setOngoing(true)
            .setContentIntent(pi)
            .build()
    }

    private fun acquireLocks() {
        runCatching {
            val pm = getSystemService(PowerManager::class.java)
            if (wakeLock == null && pm != null) {
                wakeLock = pm.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "NeuroPulse::WatchBioWakeLock").apply {
                    setReferenceCounted(false)
                    acquire()
                }
            }
        }
        runCatching {
            val wm = applicationContext.getSystemService(WifiManager::class.java)
            if (wifiLock == null && wm != null) {
                @Suppress("DEPRECATION")
                val mode = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                    WifiManager.WIFI_MODE_FULL_LOW_LATENCY
                } else {
                    WifiManager.WIFI_MODE_FULL_HIGH_PERF
                }
                wifiLock = wm.createWifiLock(mode, "NeuroPulse::WatchBioWifiLock").apply {
                    setReferenceCounted(false)
                    acquire()
                }
            }
        }
    }

    private fun releaseLocks() {
        runCatching { wakeLock?.let { if (it.isHeld) it.release() } }
        runCatching { wifiLock?.let { if (it.isHeld) it.release() } }
        wakeLock = null
        wifiLock = null
    }

    private fun startTelemetryLoop() {
        if (loopStarted) return
        loopStarted = true

        serviceScope.launch {
            while (isActive) {
                val bio = telemetry.biometrics.value

                // 1. Check connected Bluetooth nodes (paired phone)
                val nodes = runCatching {
                    Wearable.getNodeClient(this@NeuroPulseBiofeedbackService).connectedNodes.await()
                }.getOrNull().orEmpty()

                val hasBtRelay = nodes.isNotEmpty()
                syncClient.setBtRelayActive(hasBtRelay)

                if (hasBtRelay) {
                    // Send to phone via Bluetooth (low-power relay, Wi-Fi can stay off!)
                    runCatching {
                        val json = JSONObject().apply {
                            put("hr_bpm", bio.hrBpm)
                            put("rmssd_ms", bio.rmssdMs)
                            put("tremor_index", bio.tremorIndex)
                            put("ble_hr_hex", bio.bleHrPacketHex)
                            if (bio.rrIntervalsMs.isNotEmpty()) {
                                put("rr_ms", JSONArray(bio.rrIntervalsMs.takeLast(4)))
                            }
                        }
                        val bytes = json.toString().toByteArray(Charsets.UTF_8)
                        for (node in nodes) {
                            Wearable.getMessageClient(this@NeuroPulseBiofeedbackService).sendMessage(
                                node.id,
                                PATH_TELEMETRY_BIO,
                                bytes
                            )
                        }
                    }
                } else {
                    // Standalone on Wi-Fi (no paired phone nearby): sync directly via HTTP
                    runCatching { syncClient.syncTick(bio) }
                }

                delay(300L)
            }
        }
    }

    override fun onMessageReceived(event: MessageEvent) {
        when (event.path) {
            PATH_STIM_FRAME -> {
                val hex = String(event.data, Charsets.UTF_8)
                runCatching { Np01Codec.fromHex(hex) }.onSuccess { frame ->
                    actuator.applyFrame(frame)
                }
            }
            PATH_CMD_ESTOP -> {
                val active = String(event.data, Charsets.UTF_8) == "1"
                if (active) actuator.triggerLocalEstop() else actuator.clearLocalEstop()
            }
            PATH_CMD_PRESET -> {
                val preset = String(event.data, Charsets.UTF_8)
                serviceScope.launch { syncClient.setPreset(preset) }
            }
            PATH_CMD_MA -> {
                val ma = String(event.data, Charsets.UTF_8).toDoubleOrNull()
                if (ma != null) serviceScope.launch { syncClient.setTargetCurrentMa(ma) }
            }
            PATH_CMD_SERVER_URL -> {
                val url = String(event.data, Charsets.UTF_8).trim()
                if (url.isNotBlank()) syncClient.setBaseUrl(url)
            }
            PATH_TELEMETRY_MIRROR -> {
                runCatching {
                    val json = JSONObject(String(event.data, Charsets.UTF_8))
                    syncClient.applyMirrorState(json, "BT Relay (Phone)")
                }
            }
        }
    }
}

class NeuroPulseBootReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        when (intent.action) {
            Intent.ACTION_BOOT_COMPLETED,
            Intent.ACTION_MY_PACKAGE_REPLACED -> NeuroPulseBiofeedbackService.start(context)
        }
    }
}
