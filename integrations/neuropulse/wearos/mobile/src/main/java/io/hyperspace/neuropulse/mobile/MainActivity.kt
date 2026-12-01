// SPDX-License-Identifier: Apache-2.0
package io.hyperspace.neuropulse.mobile

import android.content.Intent
import android.net.Uri
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.background
import androidx.compose.foundation.border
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
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Slider
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.lifecycleScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlin.math.roundToInt

class MainActivity : ComponentActivity() {

    private lateinit var bridgeManager: WearableBridgeManager
    private lateinit var engineClient: NeuroPulseEngineClient

    private val permissionLauncher = registerForActivityResult(
        androidx.activity.result.contract.ActivityResultContracts.RequestMultiplePermissions()
    ) {
        if (::bridgeManager.isInitialized) {
            bridgeManager.start()
            bridgeManager.refreshNodes()
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        engineClient = NeuroPulseEngineClient(
            context = applicationContext,
            onStimFrameReceived = { np01Hex ->
                if (::bridgeManager.isInitialized) {
                    bridgeManager.sendStimFrameToWatch(np01Hex)
                }
            }
        )

        bridgeManager = WearableBridgeManager(
            context = applicationContext,
            scope = lifecycleScope,
            onWatchBiometricsReceived = { hr, rmssd, tremor, hex ->
                lifecycleScope.launch {
                    val mirror = engineClient.forwardWatchBiometrics(hr, rmssd, tremor, hex)
                    mirror?.let { bridgeManager.sendEngineMirrorToWatch(it) }
                }
            }
        )

        if (android.os.Build.VERSION.SDK_INT >= android.os.Build.VERSION_CODES.S) {
            permissionLauncher.launch(
                arrayOf(
                    android.Manifest.permission.BLUETOOTH_CONNECT,
                    android.Manifest.permission.BLUETOOTH_SCAN
                )
            )
        } else {
            bridgeManager.start()
        }

        val discovery = LanDiscoveryManager(applicationContext, lifecycleScope) { discoveredUrl ->
            if (engineClient.state.value.baseUrl != discoveredUrl) {
                engineClient.setBaseUrl(discoveredUrl)
                bridgeManager.sendServerUrlToWatch(discoveredUrl)
            }
        }
        discovery.startListening()

        lifecycleScope.launch {
            while (isActive) {
                engineClient.pollStatus()
                delay(400L)
            }
        }

        setContent {
            val darkColors = darkColorScheme(
                primary = Color(0xFF10B981),
                secondary = Color(0xFF06B6D4),
                tertiary = Color(0xFFA855F7),
                background = Color(0xFF090A0C),
                surface = Color(0xFF0F1115),
                surfaceVariant = Color(0xFF14171D),
                onBackground = Color(0xFFE6EDF3),
                onSurface = Color(0xFFE6EDF3)
            )

            MaterialTheme(colorScheme = darkColors) {
                Surface(
                    modifier = Modifier.fillMaxSize(),
                    color = MaterialTheme.colorScheme.background
                ) {
                    CompanionAppScreen(
                        bridgeManager = bridgeManager,
                        engineClient = engineClient
                    )
                }
            }
        }
    }

    override fun onDestroy() {
        super.onDestroy()
        bridgeManager.stop()
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun CompanionAppScreen(
    bridgeManager: WearableBridgeManager,
    engineClient: NeuroPulseEngineClient
) {
    var selectedTab by remember { mutableIntStateOf(0) }
    val engineState by engineClient.state.collectAsState()
    val watchState by bridgeManager.state.collectAsState()
    val scope = rememberCoroutineScope()

    Scaffold(
        topBar = {
            TopAppBar(
                title = {
                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Box(
                            modifier = Modifier
                                .size(10.dp)
                                .background(
                                    if (engineState.estopActive) Color(0xFFEF4444)
                                    else if (engineState.connected) Color(0xFF10B981)
                                    else Color(0xFFF59E0B),
                                    CircleShape
                                )
                        )
                        Text(
                            "NeuroPulse Companion",
                            fontWeight = FontWeight.Bold,
                            fontSize = 16.sp
                        )
                    }
                },
                colors = TopAppBarDefaults.topAppBarColors(
                    containerColor = Color(0xFF0F1115),
                    titleContentColor = Color(0xFFE6EDF3)
                )
            )
        },
        bottomBar = {
            NavigationBar(containerColor = Color(0xFF0F1115)) {
                NavigationBarItem(
                    selected = selectedTab == 0,
                    onClick = { selectedTab = 0 },
                    label = { Text("Cockpit") },
                    icon = { Text("⚡", fontSize = 16.sp) }
                )
                NavigationBarItem(
                    selected = selectedTab == 1,
                    onClick = {
                        selectedTab = 1
                        bridgeManager.refreshNodes()
                    },
                    label = { Text("Watch & Push") },
                    icon = { Text("⌚", fontSize = 16.sp) }
                )
                NavigationBarItem(
                    selected = selectedTab == 2,
                    onClick = { selectedTab = 2 },
                    label = { Text("Settings") },
                    icon = { Text("⚙", fontSize = 16.sp) }
                )
            }
        }
    ) { innerPadding ->
        Box(modifier = Modifier.padding(innerPadding)) {
            when (selectedTab) {
                0 -> CockpitTab(engineState = engineState, watchState = watchState, onCommand = { action ->
                    scope.launch {
                        when (action) {
                            is CockpitAction.ToggleArmed -> engineClient.setArmed(!engineState.stimArmed)
                            is CockpitAction.SetPreset -> {
                                engineClient.setPreset(action.presetId)
                                bridgeManager.sendPresetToWatch(action.presetId)
                            }
                            is CockpitAction.SetMode -> engineClient.setControlMode(action.mode)
                            is CockpitAction.SetMa -> {
                                engineClient.setTargetCurrentMa(action.ma)
                                bridgeManager.sendTargetMaToWatch(action.ma)
                            }
                            is CockpitAction.SetEstop -> {
                                engineClient.setEstop(action.active)
                                bridgeManager.sendEstopToWatch(action.active)
                            }
                        }
                    }
                })
                1 -> WatchDeployTab(watchState = watchState, engineState = engineState, onRefresh = {
                    bridgeManager.refreshNodes()
                }, onTestWatchPulse = {
                    bridgeManager.sendStimFrameToWatch("4e503031010b000103e800c8196403e824cc")
                })
                2 -> SettingsTab(engineState = engineState, onSaveUrl = { newUrl ->
                    engineClient.setBaseUrl(newUrl)
                    bridgeManager.sendServerUrlToWatch(newUrl)
                })
            }
        }
    }
}

sealed class CockpitAction {
    data object ToggleArmed : CockpitAction()
    data class SetPreset(val presetId: String) : CockpitAction()
    data class SetMode(val mode: String) : CockpitAction()
    data class SetMa(val ma: Double) : CockpitAction()
    data class SetEstop(val active: Boolean) : CockpitAction()
}

@Composable
fun CockpitTab(
    engineState: EngineState,
    watchState: WatchBridgeState,
    onCommand: (CockpitAction) -> Unit
) {
    val scroll = rememberScrollState()

    Column(
        modifier = Modifier
            .fillMaxSize()
            .verticalScroll(scroll)
            .padding(14.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp)
    ) {
        // Status Row (Watch + Engine)
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            StatusChip(
                label = if (engineState.connected) "Engine Online (:8096)" else "Engine Offline",
                color = if (engineState.connected) Color(0xFF10B981) else Color(0xFFEF4444),
                modifier = Modifier.weight(1f)
            )
            StatusChip(
                label = watchState.activeNode?.let { "⌚ ${it.name}" } ?: "Watch Offline",
                color = if (watchState.activeNode != null) Color(0xFF06B6D4) else Color(0xFFF59E0B),
                modifier = Modifier.weight(1f)
            )
        }

        // Emergency Stop Bar
        if (engineState.estopActive) {
            Button(
                onClick = { onCommand(CockpitAction.SetEstop(false)) },
                colors = ButtonDefaults.buttonColors(containerColor = Color(0xFF10B981)),
                modifier = Modifier.fillMaxWidth()
            ) {
                Text("RESET EMERGENCY STOP", fontWeight = FontWeight.Bold)
            }
        } else {
            Button(
                onClick = { onCommand(CockpitAction.SetEstop(true)) },
                colors = ButtonDefaults.buttonColors(containerColor = Color(0xFFEF4444)),
                modifier = Modifier.fillMaxWidth()
            ) {
                Text("EMERGENCY STOP (CUT STIM)", fontWeight = FontWeight.ExtraBold)
            }
        }

        // Policy Reason
        Card(
            colors = CardDefaults.cardColors(containerColor = Color(0xFF14171D)),
            shape = RoundedCornerShape(8.dp)
        ) {
            Text(
                text = engineState.policyReason,
                color = if (engineState.estopActive) Color(0xFFEF4444) else Color(0xFF06B6D4),
                fontFamily = FontFamily.Monospace,
                fontSize = 11.sp,
                modifier = Modifier.padding(10.dp)
            )
        }

        // KPI Grid
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxWidth()) {
            MetricCard(
                title = "Mu / Alpha",
                value = "${(engineState.muEntrainment * 100).roundToInt()}%",
                subtitle = String.format("IAF: %.1f Hz", engineState.iafHz),
                color = Color(0xFF10B981),
                modifier = Modifier.weight(1f)
            )
            MetricCard(
                title = "Motor Urge",
                value = "${(engineState.motorUrgeIndex * 100).roundToInt()}%",
                subtitle = "Tremor: ${(watchState.lastWatchTremor * 100).roundToInt()}%",
                color = Color(0xFFF59E0B),
                modifier = Modifier.weight(1f)
            )
        }
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxWidth()) {
            MetricCard(
                title = "Stim Output",
                value = String.format("%.2f mA", engineState.stimCurrentMa),
                subtitle = String.format("%.1f Hz · %d us", engineState.stimFreqHz, engineState.stimWidthUs),
                color = Color(0xFFA855F7),
                modifier = Modifier.weight(1f)
            )
            val effectiveHr = if (watchState.lastWatchHrBpm > 0.0) watchState.lastWatchHrBpm else engineState.hrBpm
            val effectiveRmssd = if (watchState.lastWatchRmssdMs > 0.0) watchState.lastWatchRmssdMs else engineState.rmssdMs
            MetricCard(
                title = "WATCH HR / HRV",
                value = if (effectiveHr > 0.0) "${effectiveHr.roundToInt()} BPM" else "--",
                subtitle = "RMSSD: ${effectiveRmssd.roundToInt()} ms",
                color = Color(0xFF06B6D4),
                modifier = Modifier.weight(1f)
            )
        }

        // Stimulation Presets
        Text("NEUROMODULATION PRESET", fontWeight = FontWeight.Bold, fontSize = 12.sp, color = Color.Gray)
        val presets = listOf(
            "neupulse_mns_10hz" to "Neupulse MNS (10 Hz)",
            "smr_stabilizer_12hz" to "SMR Stabilizer (12.5 Hz)",
            "vagal_calm_alpha_8hz" to "Vagal Calm (8.5 Hz)",
            "adaptive_iaf_lock" to "Adaptive IAF Lock"
        )
        Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            presets.take(2).forEach { (id, label) ->
                FilterChip(
                    selected = engineState.activePreset == id,
                    onClick = { onCommand(CockpitAction.SetPreset(id)) },
                    label = { Text(label, fontSize = 11.sp) },
                    modifier = Modifier.weight(1f)
                )
            }
        }
        Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            presets.drop(2).forEach { (id, label) ->
                FilterChip(
                    selected = engineState.activePreset == id,
                    onClick = { onCommand(CockpitAction.SetPreset(id)) },
                    label = { Text(label, fontSize = 11.sp) },
                    modifier = Modifier.weight(1f)
                )
            }
        }

        // Intensity Slider
        Text("TARGET CURRENT: ${String.format("%.1f", engineState.targetCurrentMa)} mA", fontWeight = FontWeight.Bold, fontSize = 12.sp)
        Slider(
            value = engineState.targetCurrentMa.toFloat(),
            onValueChange = { onCommand(CockpitAction.SetMa(it.toDouble())) },
            valueRange = 0f..12f,
            steps = 23
        )

        // NP01 Hex Codec Output
        Card(
            colors = CardDefaults.cardColors(containerColor = Color(0xFF060709)),
            modifier = Modifier.fillMaxWidth()
        ) {
            Column(modifier = Modifier.padding(10.dp)) {
                Text("NP01 HARDWARE FRAME (18B CRC16)", color = Color.Gray, fontSize = 10.sp, fontFamily = FontFamily.Monospace)
                Text(
                    text = engineState.np01Hex,
                    color = Color(0xFF10B981),
                    fontFamily = FontFamily.Monospace,
                    fontSize = 11.sp
                )
            }
        }
    }
}

@Composable
fun WatchDeployTab(
    watchState: WatchBridgeState,
    engineState: EngineState,
    onRefresh: () -> Unit,
    onTestWatchPulse: () -> Unit
) {
    val scroll = rememberScrollState()
    val context = LocalContext.current
    val wffCommand = "am broadcast -a com.google.android.wearable.app.DEBUG_SURFACE --es operation set-watchface --es watchFaceId io.hyperspace.neuropulse.watchface"

    Column(
        modifier = Modifier
            .fillMaxSize()
            .verticalScroll(scroll)
            .padding(14.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp)
    ) {
        Text("WEAR OS WATCH MANAGEMENT", fontWeight = FontWeight.Bold, fontSize = 14.sp)

        Card(colors = CardDefaults.cardColors(containerColor = Color(0xFF14171D))) {
            Column(modifier = Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                Text("Bluetooth Paired Watches:", fontWeight = FontWeight.SemiBold, fontSize = 12.sp)
                if (watchState.connectedNodes.isEmpty()) {
                    Text("No Wear OS watch connected via Bluetooth", color = Color(0xFFF59E0B), fontSize = 12.sp)
                } else {
                    watchState.connectedNodes.forEach { node ->
                        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                            Box(modifier = Modifier.size(8.dp).background(if (node.hasWearApp) Color(0xFF10B981) else Color(0xFFF59E0B), CircleShape))
                            Text("${node.name} (${if (node.isNearby) "Nearby" else "Remote"})", fontSize = 12.sp)
                        }
                    }
                }
                Spacer(modifier = Modifier.height(4.dp))
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Button(onClick = onRefresh, modifier = Modifier.weight(1f)) {
                        Text("Refresh Watches", fontSize = 12.sp)
                    }
                    Button(onClick = onTestWatchPulse, modifier = Modifier.weight(1f)) {
                        Text("Test Watch Haptics", fontSize = 12.sp)
                    }
                }
            }
        }

        Text("DEPLOY WATCH FACE (WFF WEAR OS 5)", fontWeight = FontWeight.Bold, fontSize = 13.sp)

        Card(colors = CardDefaults.cardColors(containerColor = Color(0xFF14171D))) {
            Column(modifier = Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text(
                    "Modulo nativo Watch Face Format (hasCode=false, compatibile Wear OS 5 / One UI 6 Watch). Mostra frequenza cardiaca [HEART_RATE], batteria e data; tocca il subdial a ore 12 per aprire NeuroPulse Wear.",
                    fontSize = 11.sp,
                    lineHeight = 16.sp
                )
                Button(
                    onClick = {
                        val base = engineState.baseUrl.trimEnd('/')
                        context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse("$base/download/watchface.apk")))
                    },
                    modifier = Modifier.fillMaxWidth()
                ) {
                    Text("Scarica Watch Face WFF (.apk)", fontSize = 12.sp)
                }
                Text("Installa l'APK scaricato su Galaxy Watch via Bugjaeger, poi attivalo con:", fontSize = 11.sp, color = Color(0xFF06B6D4))
                Text(
                    wffCommand,
                    fontFamily = FontFamily.Monospace,
                    fontSize = 10.sp,
                    color = Color(0xFFE6EDF3),
                    modifier = Modifier.background(Color(0xFF090A0C), RoundedCornerShape(4.dp)).padding(8.dp)
                )
            }
        }

        Text("INSTALLAZIONE SU SMARTWATCH (GUIDA)", fontWeight = FontWeight.Bold, fontSize = 13.sp)

        Card(colors = CardDefaults.cardColors(containerColor = Color(0xFF14171D))) {
            Column(modifier = Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("Metodo A: Direttamente dal Telefono (senza PC)", fontWeight = FontWeight.Bold, color = Color(0xFF06B6D4), fontSize = 12.sp)
                Text(
                    "1. Sul telefono installa l'app gratuita 'Bugjaeger Mobile ADB' dal Play Store.\n" +
                    "2. Sull'orologio: Impostazioni > Sistema > Informazioni > tocca 7 volte 'Numero build'.\n" +
                    "3. Vai in Opzioni sviluppatore > attiva 'Debug ADB' e 'Debug wireless'.\n" +
                    "4. In Bugjaeger inserisci l'IP e la porta dell'orologio e fai 'Pair'.\n" +
                    "5. Seleziona 'app-debug.apk' di NeuroPulse e tocca 'Installa'.",
                    fontSize = 11.sp,
                    lineHeight = 16.sp
                )

                Spacer(modifier = Modifier.height(6.dp))
                Text("Metodo B: Da Terminale Mac (Wi-Fi ADB)", fontWeight = FontWeight.Bold, color = Color(0xFF10B981), fontSize = 12.sp)
                Text(
                    "Sull'orologio in Debug Wireless tocca 'Accoppia nuovo dispositivo', poi sul Mac esegui:\n" +
                    "adb pair <IP-Orologio>:<PortaAccoppiamento>\n" +
                    "adb connect <IP-Orologio>:<PortaConnessione>\n" +
                    "adb install -r integrations/neuropulse/wearos/app/build/outputs/apk/debug/app-debug.apk",
                    fontFamily = FontFamily.Monospace,
                    fontSize = 10.sp,
                    color = Color(0xFFE6EDF3),
                    modifier = Modifier.background(Color(0xFF090A0C), RoundedCornerShape(4.dp)).padding(8.dp)
                )
            }
        }
    }
}

@Composable
fun SettingsTab(
    engineState: EngineState,
    onSaveUrl: (String) -> Unit
) {
    var urlText by remember { mutableStateOf(engineState.baseUrl) }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .padding(14.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp)
    ) {
        Text("SETTINGS & CONNECTION", fontWeight = FontWeight.Bold, fontSize = 14.sp)

        Card(colors = CardDefaults.cardColors(containerColor = Color(0xFF14171D))) {
            Column(modifier = Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Text("NeuroPulse Mac Engine URL:", fontWeight = FontWeight.SemiBold, fontSize = 12.sp)
                OutlinedTextField(
                    value = urlText,
                    onValueChange = { urlText = it },
                    label = { Text("Engine Endpoint") },
                    modifier = Modifier.fillMaxWidth(),
                    singleLine = true
                )
                Button(
                    onClick = { onSaveUrl(urlText) },
                    modifier = Modifier.fillMaxWidth()
                ) {
                    Text("Apply & Reconnect")
                }

                Text("Quick 1-Tap Presets:", fontWeight = FontWeight.SemiBold, fontSize = 11.sp, color = Color.Gray)
                Row(horizontalArrangement = Arrangement.spacedBy(6.dp), modifier = Modifier.fillMaxWidth()) {
                    Button(
                        onClick = {
                            urlText = "http://100.81.234.102:8096"
                            onSaveUrl("http://100.81.234.102:8096")
                        },
                        modifier = Modifier.weight(1f)
                    ) {
                        Text("Tailscale", fontSize = 10.sp)
                    }
                    Button(
                        onClick = {
                            urlText = "http://10.12.130.44:8096"
                            onSaveUrl("http://10.12.130.44:8096")
                        },
                        modifier = Modifier.weight(1f)
                    ) {
                        Text("Hotspot", fontSize = 10.sp)
                    }
                    Button(
                        onClick = {
                            urlText = "http://192.168.1.179:8096"
                            onSaveUrl("http://192.168.1.179:8096")
                        },
                        modifier = Modifier.weight(1f)
                    ) {
                        Text("Home", fontSize = 10.sp)
                    }
                }

                Text(
                    "Tailscale IP (Static): http://100.81.234.102:8096\n" +
                    "Current LAN IP: http://10.12.130.44:8096",
                    color = Color.Gray,
                    fontSize = 11.sp
                )
            }
        }
    }
}

@Composable
fun StatusChip(label: String, color: Color, modifier: Modifier = Modifier) {
    Row(
        modifier = modifier
            .background(Color(0xFF14171D), RoundedCornerShape(6.dp))
            .border(1.dp, color.copy(alpha = 0.5f), RoundedCornerShape(6.dp))
            .padding(horizontal = 8.dp, vertical = 6.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(6.dp)
    ) {
        Box(modifier = Modifier.size(6.dp).background(color, CircleShape))
        Text(label, fontSize = 11.sp, fontFamily = FontFamily.Monospace, maxLines = 1)
    }
}

@Composable
fun MetricCard(
    title: String,
    value: String,
    subtitle: String,
    color: Color,
    modifier: Modifier = Modifier
) {
    Card(
        modifier = modifier,
        colors = CardDefaults.cardColors(containerColor = Color(0xFF14171D)),
        shape = RoundedCornerShape(8.dp)
    ) {
        Column(modifier = Modifier.padding(10.dp), verticalArrangement = Arrangement.spacedBy(2.dp)) {
            Text(title.uppercase(), fontSize = 10.sp, color = Color.Gray, fontWeight = FontWeight.SemiBold, fontFamily = FontFamily.Monospace)
            Text(value, fontSize = 18.sp, color = color, fontWeight = FontWeight.Bold, fontFamily = FontFamily.Monospace)
            Text(subtitle, fontSize = 10.sp, color = Color.Gray, fontFamily = FontFamily.Monospace)
        }
    }
}
