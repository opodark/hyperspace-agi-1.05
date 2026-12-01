// SPDX-License-Identifier: Apache-2.0
package io.hyperspace.neuropulse.wear

import android.graphics.Rect
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.drawIntoCanvas
import androidx.compose.ui.graphics.nativeCanvas
import androidx.compose.ui.input.pointer.pointerInput
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import java.time.Instant
import java.time.ZoneId
import java.time.ZonedDateTime

/**
 * Minimalist analog chronograph watch face inspired by the precision tri-compax dial.
 * Composable wrapper delegating rendering directly to [NeuroPulseDialRenderer].
 */
@Composable
fun NeuroPulseChronographFace(
    bio: WatchBiometrics,
    eng: EngineMirrorState,
    act: ActuatorState,
    modifier: Modifier = Modifier,
    onTap: () -> Unit = {},
    onLongPress: () -> Unit = {}
) {
    var currentTimeMs by remember { mutableLongStateOf(System.currentTimeMillis()) }

    LaunchedEffect(Unit) {
        while (isActive) {
            currentTimeMs = System.currentTimeMillis()
            delay(33L) // ~30 fps smooth sweep second hand
        }
    }

    Box(
        modifier = modifier
            .fillMaxSize()
            .background(Color.Black)
            .pointerInput(Unit) {
                detectTapGestures(
                    onTap = { onTap() },
                    onLongPress = { onLongPress() }
                )
            }
    ) {
        Canvas(modifier = Modifier.fillMaxSize()) {
            val bounds = Rect(0, 0, size.width.toInt(), size.height.toInt())
            val zonedDateTime = ZonedDateTime.ofInstant(
                Instant.ofEpochMilli(currentTimeMs),
                ZoneId.systemDefault()
            )

            drawIntoCanvas { composeCanvas ->
                NeuroPulseDialRenderer.drawDial(
                    canvas = composeCanvas.nativeCanvas,
                    bounds = bounds,
                    zonedDateTime = zonedDateTime,
                    bio = bio,
                    eng = eng,
                    act = act,
                    isAmbient = false
                )
            }
        }
    }
}
