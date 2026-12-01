// SPDX-License-Identifier: Apache-2.0
package io.hyperspace.neuropulse.wear

import android.content.Context

/**
 * Shared runtime singleton for NeuroPulse Wear OS components.
 * Coordinates telemetry sensing, haptic pulse actuation, and closed-loop engine sync
 * between [NeuroPulseWatchFaceService] and [MainActivity].
 */
object NeuroPulseRuntime {
    @Volatile
    private var telemetry: SensorTelemetryManager? = null

    @Volatile
    private var actuator: WristPulseActuator? = null

    @Volatile
    private var syncClient: NeuroPulseSyncClient? = null

    fun getTelemetry(context: Context): SensorTelemetryManager {
        return telemetry ?: synchronized(this) {
            telemetry ?: SensorTelemetryManager(context.applicationContext).also {
                telemetry = it
            }
        }
    }

    fun getActuator(context: Context): WristPulseActuator {
        return actuator ?: synchronized(this) {
            actuator ?: WristPulseActuator(context.applicationContext).also {
                actuator = it
            }
        }
    }

    fun getSyncClient(context: Context): NeuroPulseSyncClient {
        return syncClient ?: synchronized(this) {
            val act = getActuator(context)
            syncClient ?: NeuroPulseSyncClient(context.applicationContext, act).also {
                syncClient = it
            }
        }
    }
}
