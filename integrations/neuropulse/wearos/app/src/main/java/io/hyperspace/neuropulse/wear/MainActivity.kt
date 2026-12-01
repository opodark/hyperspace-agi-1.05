// SPDX-License-Identifier: Apache-2.0
package io.hyperspace.neuropulse.wear

import android.Manifest
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.focusable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.scale
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.input.rotary.onRotaryScrollEvent
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.lifecycleScope
import androidx.wear.compose.foundation.lazy.ScalingLazyColumn
import androidx.wear.compose.foundation.lazy.rememberScalingLazyListState
import androidx.wear.compose.material.Button
import androidx.wear.compose.material.ButtonDefaults
import androidx.wear.compose.material.Chip
import androidx.wear.compose.material.ChipDefaults
import androidx.wear.compose.material.CompactChip
import androidx.wear.compose.material.MaterialTheme
import androidx.wear.compose.material.PositionIndicator
import androidx.wear.compose.material.Scaffold
import androidx.wear.compose.material.Text
import androidx.wear.compose.material.TimeText
import androidx.wear.compose.material.ToggleChip
import com.google.android.gms.wearable.MessageClient
import com.google.android.gms.wearable.MessageEvent
import com.google.android.gms.wearable.Wearable
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.tasks.await
import org.json.JSONObject
import kotlin.math.roundToInt

class MainActivity : ComponentActivity(), MessageClient.OnMessageReceivedListener {
    private lateinit var telemetry: SensorTelemetryManager
    private lateinit var actuator: WristPulseActuator
    private lateinit var syncClient: NeuroPulseSyncClient
    private val showControlsState = mutableStateOf(false)

    private val permissionLauncher = registerForActivityResult(
        ActivityResultContracts.RequestMultiplePermissions()
    ) {
        telemetry.start()
        NeuroPulseBiofeedbackService.start(applicationContext)
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.addFlags(android.view.WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)

        telemetry = NeuroPulseRuntime.getTelemetry(applicationContext)
        actuator = NeuroPulseRuntime.getActuator(applicationContext)
        syncClient = NeuroPulseRuntime.getSyncClient(applicationContext)

        onBackPressedDispatcher.addCallback(this, object : androidx.activity.OnBackPressedCallback(true) {
            override fun handleOnBackPressed() {
                if (showControlsState.value) {
                    showControlsState.value = false
                }
                // When in watch face mode: keep biofeedback face on wrist (never close)
            }
        })

        Wearable.getMessageClient(this).addListener(this)

        requestWearPermissions()
        NeuroPulseBiofeedbackService.start(applicationContext)

        setContent {
            MaterialTheme {
                NeuroPulseWearScreen(
                    telemetry = telemetry,
                    actuator = actuator,
                    syncClient = syncClient,
                    showControlsState = showControlsState
                )
            }
        }
    }

    override fun onKeyDown(keyCode: Int, event: android.view.KeyEvent?): Boolean {
        if (keyCode == android.view.KeyEvent.KEYCODE_BACK) {
            if (showControlsState.value) {
                showControlsState.value = false
                return true
            }
            // Consumed: keep chronograph face visible on wrist
            return true
        }
        return super.onKeyDown(keyCode, event)
    }

    override fun onDestroy() {
        Wearable.getMessageClient(this).removeListener(this)
        super.onDestroy()
    }

    override fun onMessageReceived(event: MessageEvent) {
        when (event.path) {
            "/neuropulse/stim/frame" -> {
                val hex = String(event.data, Charsets.UTF_8)
                runCatching { Np01Codec.fromHex(hex) }.onSuccess { frame ->
                    actuator.applyFrame(frame)
                }
            }
            "/neuropulse/cmd/estop" -> {
                val active = String(event.data, Charsets.UTF_8) == "1"
                if (active) actuator.triggerLocalEstop() else actuator.clearLocalEstop()
            }
            "/neuropulse/cmd/preset" -> {
                val preset = String(event.data, Charsets.UTF_8)
                lifecycleScope.launch { syncClient.setPreset(preset) }
            }
            "/neuropulse/cmd/ma" -> {
                val ma = String(event.data, Charsets.UTF_8).toDoubleOrNull()
                if (ma != null) lifecycleScope.launch { syncClient.setTargetCurrentMa(ma) }
            }
            "/neuropulse/cmd/server_url" -> {
                val url = String(event.data, Charsets.UTF_8)
                if (url.isNotBlank()) syncClient.setBaseUrl(url)
            }
        }
    }

    private fun requestWearPermissions() {
        val perms = mutableListOf(Manifest.permission.BODY_SENSORS)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            perms.add(Manifest.permission.BLUETOOTH_CONNECT)
            perms.add(Manifest.permission.BLUETOOTH_SCAN)
        }
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            perms.add(Manifest.permission.POST_NOTIFICATIONS)
        }
        permissionLauncher.launch(perms.toTypedArray())
    }
}

@Composable
fun NeuroPulseWearScreen(
    telemetry: SensorTelemetryManager,
    actuator: WristPulseActuator,
    syncClient: NeuroPulseSyncClient,
    showControlsState: androidx.compose.runtime.MutableState<Boolean>
) {
    val bio by telemetry.biometrics.collectAsState()
    val act by actuator.state.collectAsState()
    val eng by syncClient.engineState.collectAsState()
    val listState = rememberScalingLazyListState()
    val focusRequester = remember { FocusRequester() }
    val scope = rememberCoroutineScope()
    var showControls by showControlsState

    if (!showControls) {
        NeuroPulseChronographFace(
            bio = bio,
            eng = eng,
            act = act,
            onTap = { showControls = true },
            onLongPress = {
                if (act.estopActive || eng.estopActive) {
                    scope.launch { syncClient.clearEstop() }
                } else {
                    scope.launch { syncClient.triggerEstop() }
                }
            }
        )
        return
    }

    val periodMs = (1000.0 / act.appliedFrequencyHz.coerceIn(1.0, 20.0)).roundToInt().coerceAtLeast(80)
    val pulseTransition = rememberInfiniteTransition(label = "mns_phase")
    val ringScale by pulseTransition.animateFloat(
        initialValue = 1.0f,
        targetValue = if (act.hapticActive) 1.18f else 1.02f,
        animationSpec = infiniteRepeatable(
            animation = tween(durationMillis = periodMs / 2),
            repeatMode = RepeatMode.Reverse
        ),
        label = "ring_scale"
    )

    LaunchedEffect(Unit) {
        focusRequester.requestFocus()
    }

    Scaffold(
        timeText = { TimeText() },
        positionIndicator = { PositionIndicator(scalingLazyListState = listState) }
    ) {
        ScalingLazyColumn(
            modifier = Modifier
                .fillMaxSize()
                .background(Color(0xFF090A0C))
                .onRotaryScrollEvent { event ->
                    val delta = if (event.verticalScrollPixels > 0) 0.5 else -0.5
                    scope.launch {
                        syncClient.setTargetCurrentMa(eng.targetCurrentMa + delta)
                    }
                    true
                }
                .focusRequester(focusRequester)
                .focusable(),
            state = listState,
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.spacedBy(6.dp)
        ) {
            item { Spacer(modifier = Modifier.height(14.dp)) }

            item {
                CompactChip(
                    onClick = { showControls = false },
                    label = { Text("← Torna a Watch Face", fontSize = 11.sp, fontWeight = FontWeight.Bold) },
                    colors = ChipDefaults.chipColors(backgroundColor = Color(0xFF272930)),
                    modifier = Modifier.fillMaxWidth(0.88f)
                )
            }

            // Phase Pulse Ring + Connection Badge
            item {
                val ringColor = when {
                    act.estopActive || eng.estopActive -> Color(0xFFEF4444)
                    act.hapticActive -> Color(0xFFA855F7)
                    eng.connected -> Color(0xFF10B981)
                    else -> Color(0xFFF59E0B)
                }
                Box(
                    modifier = Modifier
                        .size(72.dp)
                        .scale(ringScale)
                        .border(width = 3.dp, color = ringColor, shape = CircleShape),
                    contentAlignment = Alignment.Center
                ) {
                    Column(horizontalAlignment = Alignment.CenterHorizontally) {
                        Text(
                            text = String.format("%.1f Hz", act.appliedFrequencyHz),
                            color = ringColor,
                            fontSize = 13.sp,
                            fontWeight = FontWeight.Bold,
                            fontFamily = FontFamily.Monospace
                        )
                        Text(
                            text = String.format("%.1f mA", act.appliedCurrentMa),
                            color = Color.White,
                            fontSize = 11.sp,
                            fontFamily = FontFamily.Monospace
                        )
                    }
                }
            }

            // E-STOP / Reset Button
            item {
                if (act.estopActive || eng.estopActive) {
                    Button(
                        onClick = { scope.launch { syncClient.clearEstop() } },
                        colors = ButtonDefaults.buttonColors(backgroundColor = Color(0xFF10B981)),
                        modifier = Modifier.fillMaxWidth(0.84f)
                    ) {
                        Text("RESET E-STOP", fontWeight = FontWeight.Bold, fontSize = 12.sp)
                    }
                } else {
                    Button(
                        onClick = { scope.launch { syncClient.triggerEstop() } },
                        colors = ButtonDefaults.buttonColors(backgroundColor = Color(0xFFEF4444)),
                        modifier = Modifier.fillMaxWidth(0.84f)
                    ) {
                        Text("E-STOP", fontWeight = FontWeight.ExtraBold, fontSize = 13.sp)
                    }
                }
            }

            // Watch HRV + Muse 2 EEG Biomarkers
            item {
                Column(
                    modifier = Modifier
                        .fillMaxWidth(0.9f)
                        .background(Color(0xFF14171D))
                        .padding(8.dp),
                    horizontalAlignment = Alignment.CenterHorizontally
                ) {
                    Text(
                        text = "HR ${bio.hrBpm.roundToInt()} BPM · RMSSD ${bio.rmssdMs.roundToInt()} ms",
                        color = Color(0xFF06B6D4),
                        fontSize = 11.sp,
                        fontFamily = FontFamily.Monospace
                    )
                    Text(
                        text = "Mu ${(eng.muEntrainment * 100).roundToInt()}% · Urge ${(eng.motorUrgeIndex * 100).roundToInt()}%",
                        color = Color(0xFF10B981),
                        fontSize = 11.sp,
                        fontFamily = FontFamily.Monospace
                    )
                    val statusText = when {
                        eng.connected -> "Online (${eng.policyReason.ifBlank { eng.baseUrl.substringAfter("://").take(16) }})"
                        else -> "Offline · Tap to switch IP\n${eng.baseUrl}"
                    }
                    Text(
                        text = statusText,
                        color = if (eng.connected) Color(0xFF10B981) else Color(0xFFF59E0B),
                        fontSize = 9.sp,
                        textAlign = TextAlign.Center,
                        modifier = Modifier.clickable {
                            val nextUrl = when (eng.baseUrl) {
                                "http://100.81.234.102:8096" -> "http://10.12.130.44:8096"
                                "http://10.12.130.44:8096" -> "http://192.168.1.179:8096"
                                "http://192.168.1.179:8096" -> "http://10.12.161.44:8096"
                                else -> "http://100.81.234.102:8096"
                            }
                            syncClient.setBaseUrl(nextUrl)
                        }
                    )
                }
            }

            // Arm / Disarm Toggle
            item {
                ToggleChip(
                    checked = eng.stimArmed && !eng.estopActive,
                    onCheckedChange = { checked ->
                        scope.launch { syncClient.setArmed(checked) }
                    },
                    label = { Text(if (eng.stimArmed) "Stim Armed" else "Stim Disarmed", fontSize = 12.sp) },
                    toggleControl = {
                        Text(
                            text = if (eng.stimArmed) "ON" else "OFF",
                            color = if (eng.stimArmed) Color(0xFF10B981) else Color(0xFF8B949E),
                            fontFamily = FontFamily.Monospace,
                            fontSize = 11.sp
                        )
                    },
                    modifier = Modifier.fillMaxWidth(0.92f)
                )
            }

            // Intensity +/- Step Controls
            item {
                Row(
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    CompactChip(
                        onClick = { scope.launch { syncClient.setTargetCurrentMa(eng.targetCurrentMa - 0.5) } },
                        label = { Text("-0.5 mA", fontSize = 11.sp) }
                    )
                    Text(
                        text = String.format("%.1f mA", eng.targetCurrentMa),
                        color = Color.White,
                        fontSize = 12.sp,
                        fontFamily = FontFamily.Monospace
                    )
                    CompactChip(
                        onClick = { scope.launch { syncClient.setTargetCurrentMa(eng.targetCurrentMa + 0.5) } },
                        label = { Text("+0.5 mA", fontSize = 11.sp) }
                    )
                }
            }

            // Presets
            val presets = listOf(
                "neupulse_mns_10hz" to "Neupulse MNS 10 Hz",
                "smr_stabilizer_12hz" to "SMR Stabilizer 12.5 Hz",
                "vagal_calm_alpha_8hz" to "Vagal Calm 8.5 Hz",
                "adaptive_iaf_lock" to "Adaptive IAF Lock"
            )
            for ((presetId, title) in presets) {
                item {
                    val selected = eng.activePreset == presetId
                    Chip(
                        onClick = { scope.launch { syncClient.setPreset(presetId) } },
                        label = { Text(title, fontSize = 12.sp) },
                        colors = ChipDefaults.chipColors(
                            backgroundColor = if (selected) Color(0xFF0E4434) else Color(0xFF14171D)
                        ),
                        modifier = Modifier.fillMaxWidth(0.92f)
                    )
                }
            }

            // Quick Endpoint Switcher & Synthetic Pulse Test
            item {
                CompactChip(
                    onClick = { telemetry.injectSyntheticWatchPulse() },
                    label = { Text("Test Watch Pulse", fontSize = 11.sp) }
                )
            }
            item {
                Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    CompactChip(
                        onClick = { syncClient.setBaseUrl("http://10.12.161.44:8096") },
                        label = { Text("Mac LAN", fontSize = 10.sp) }
                    )
                    CompactChip(
                        onClick = { syncClient.setBaseUrl("http://127.0.0.1:8096") },
                        label = { Text("ADB Local", fontSize = 10.sp) }
                    )
                }
            }

            item { Spacer(modifier = Modifier.height(16.dp)) }
        }
    }
}
