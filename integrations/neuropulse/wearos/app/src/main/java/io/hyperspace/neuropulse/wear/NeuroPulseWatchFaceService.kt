// SPDX-License-Identifier: Apache-2.0
package io.hyperspace.neuropulse.wear

import android.content.Intent
import android.graphics.Canvas
import android.graphics.Rect
import android.view.SurfaceHolder
import androidx.wear.watchface.CanvasType
import androidx.wear.watchface.ComplicationSlot
import androidx.wear.watchface.ComplicationSlotsManager
import androidx.wear.watchface.Renderer
import androidx.wear.watchface.TapEvent
import androidx.wear.watchface.TapType
import androidx.wear.watchface.WatchFace
import androidx.wear.watchface.WatchFaceService
import androidx.wear.watchface.WatchFaceType
import androidx.wear.watchface.WatchState
import androidx.wear.watchface.style.CurrentUserStyleRepository
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import java.time.ZonedDateTime

/**
 * Native Android Wear OS Watch Face Service for NeuroPulse.
 *
 * Provides:
 * 1. Dedicated, uncloseable system watch face (pressing back button returns here).
 * 2. Continuous BioActive PPG telemetry collection and closed-loop engine sync (:8096)
 *    running in background while watch face is active.
 * 3. Minimalist tri-compax analog chronograph dial rendering with smooth interactive sweeping
 *    second hand and ambient low-power mode for OLED battery protection.
 * 4. Tap handling to launch interactive preset/mA controls ([MainActivity]).
 */
class NeuroPulseWatchFaceService : WatchFaceService() {

    private val serviceScope = CoroutineScope(SupervisorJob() + Dispatchers.Default)

    override fun onCreate() {
        super.onCreate()
        val telemetry = NeuroPulseRuntime.getTelemetry(applicationContext)
        val syncClient = NeuroPulseRuntime.getSyncClient(applicationContext)

        telemetry.start()

        serviceScope.launch {
            while (isActive) {
                val bio = telemetry.biometrics.value
                syncClient.syncTick(bio)
                delay(200L) // Continuous background closed-loop sync to Mac Engine (:8096)
            }
        }
    }

    override fun onDestroy() {
        serviceScope.cancel()
        super.onDestroy()
    }

    override suspend fun createWatchFace(
        surfaceHolder: SurfaceHolder,
        watchState: WatchState,
        complicationSlotsManager: ComplicationSlotsManager,
        currentUserStyleRepository: CurrentUserStyleRepository
    ): WatchFace {
        val renderer = NeuroPulseCanvasRenderer(
            context = applicationContext,
            surfaceHolder = surfaceHolder,
            watchState = watchState,
            currentUserStyleRepository = currentUserStyleRepository
        )

        val watchFace = WatchFace(WatchFaceType.ANALOG, renderer)

        // Single tap opens interactive control panel (MainActivity)
        watchFace.setTapListener(object : WatchFace.TapListener {
            override fun onTapEvent(tapType: Int, tapEvent: TapEvent, complicationSlot: ComplicationSlot?) {
                if (tapType == TapType.UP) {
                    val intent = Intent(applicationContext, MainActivity::class.java).apply {
                        flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP
                    }
                    startActivity(intent)
                }
            }
        })

        return watchFace
    }

    private class NeuroPulseCanvasRenderer(
        private val context: android.content.Context,
        surfaceHolder: SurfaceHolder,
        private val watchState: WatchState,
        currentUserStyleRepository: CurrentUserStyleRepository
    ) : Renderer.CanvasRenderer2<Renderer.SharedAssets>(
        surfaceHolder = surfaceHolder,
        currentUserStyleRepository = currentUserStyleRepository,
        watchState = watchState,
        canvasType = CanvasType.HARDWARE,
        interactiveDrawModeUpdateDelayMillis = 33L, // ~30 fps fluid sweep
        clearWithBackgroundTintBeforeRenderingHighlightLayer = false
    ) {
        override suspend fun createSharedAssets(): Renderer.SharedAssets {
            return object : Renderer.SharedAssets {
                override fun onDestroy() {}
            }
        }

        override fun render(
            canvas: Canvas,
            bounds: Rect,
            zonedDateTime: ZonedDateTime,
            sharedAssets: Renderer.SharedAssets
        ) {
            val isAmbient = watchState.isAmbient.value == true
            val telemetry = NeuroPulseRuntime.getTelemetry(context)
            val syncClient = NeuroPulseRuntime.getSyncClient(context)
            val actuator = NeuroPulseRuntime.getActuator(context)

            NeuroPulseDialRenderer.drawDial(
                canvas = canvas,
                bounds = bounds,
                zonedDateTime = zonedDateTime,
                bio = telemetry.biometrics.value,
                eng = syncClient.engineState.value,
                act = actuator.state.value,
                isAmbient = isAmbient
            )
        }

        override fun renderHighlightLayer(
            canvas: Canvas,
            bounds: Rect,
            zonedDateTime: ZonedDateTime,
            sharedAssets: Renderer.SharedAssets
        ) {
            // No highlight layer needed
        }
    }
}
