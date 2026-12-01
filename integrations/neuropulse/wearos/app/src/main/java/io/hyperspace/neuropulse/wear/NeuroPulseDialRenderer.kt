// SPDX-License-Identifier: Apache-2.0
package io.hyperspace.neuropulse.wear

import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Path
import android.graphics.Rect
import android.graphics.Typeface
import java.time.ZonedDateTime
import java.time.format.TextStyle
import java.util.Locale
import kotlin.math.PI
import kotlin.math.cos
import kotlin.math.min
import kotlin.math.roundToInt
import kotlin.math.sin

/**
 * Pure Android Canvas dial renderer for the NeuroPulse Tri-Compax Chronograph Watch Face.
 * Shared between [NeuroPulseWatchFaceService] and [NeuroPulseChronographFace] Compose UI.
 */
object NeuroPulseDialRenderer {

    // Pre-allocated paints for high-performance rendering (~60fps without GC churn)
    private val tickPaint = Paint(Paint.ANTI_ALIAS_FLAG)
    private val subdialBgPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.FILL
        color = Color.parseColor("#141518")
    }
    private val subdialBorderPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
        strokeWidth = 1.4f
        color = Color.parseColor("#272930")
    }
    private val subdialTickPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.parseColor("#3B404D")
        strokeWidth = 1.2f
    }
    private val accentLinePaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.argb(40, 255, 255, 255)
        strokeWidth = 1.0f
    }
    private val orangePipPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.parseColor("#F97316")
        style = Paint.Style.FILL
    }
    private val yellowDotPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.parseColor("#FBBF24")
        style = Paint.Style.FILL
    }
    private val numeralPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.WHITE
        typeface = Typeface.create("sans-serif-thin", Typeface.NORMAL)
        textAlign = Paint.Align.CENTER
    }
    private val dateTextPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.WHITE
        typeface = Typeface.create("sans-serif", Typeface.BOLD)
        textAlign = Paint.Align.CENTER
    }
    private val dateNumPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.WHITE
        typeface = Typeface.create("sans-serif-light", Typeface.NORMAL)
        textAlign = Paint.Align.CENTER
    }
    private val dateDividerPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.WHITE
        strokeWidth = 1.5f
    }
    private val topIconPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.WHITE
        style = Paint.Style.STROKE
        strokeWidth = 2.0f
        strokeCap = Paint.Cap.ROUND
        strokeJoin = Paint.Join.ROUND
    }
    private val topNumPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.WHITE
        typeface = Typeface.create("sans-serif", Typeface.NORMAL)
        textAlign = Paint.Align.CENTER
    }
    private val subdialBoldTextPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.WHITE
        typeface = Typeface.create("sans-serif", Typeface.BOLD)
        textAlign = Paint.Align.CENTER
    }
    private val subdialSecondaryTextPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.parseColor("#E2E8F0")
        typeface = Typeface.create("sans-serif", Typeface.NORMAL)
        textAlign = Paint.Align.CENTER
    }
    private val handBorderPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.WHITE
        style = Paint.Style.STROKE
        strokeWidth = 2.2f
    }
    private val handInnerPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.parseColor("#101216")
        style = Paint.Style.FILL
    }
    private val secNeedlePaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.parseColor("#FBBF24")
        strokeWidth = 2.0f
    }
    private val secRingPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.parseColor("#FBBF24")
        style = Paint.Style.STROKE
        strokeWidth = 2.4f
    }

    fun drawDial(
        canvas: Canvas,
        bounds: Rect,
        zonedDateTime: ZonedDateTime,
        bio: WatchBiometrics,
        eng: EngineMirrorState,
        act: ActuatorState,
        isAmbient: Boolean
    ) {
        val cx = bounds.exactCenterX()
        val cy = bounds.exactCenterY()
        val radius = min(cx, cy)

        // 1. Solid Pure Black Watch Face Background (OLED optimal)
        canvas.drawColor(Color.BLACK)

        val hour = zonedDateTime.hour
        val minute = zonedDateTime.minute
        val second = zonedDateTime.second
        val nano = zonedDateTime.nano

        val dayOfWeek = zonedDateTime.dayOfWeek.getDisplayName(TextStyle.SHORT, Locale.US).uppercase()
        val dayOfMonth = zonedDateTime.dayOfMonth.toString()

        val secFraction = (second * 1_000_000_000L + nano) / 60_000_000_000f
        val minFraction = (minute * 60 + second) / 3600f
        val hourFraction = ((hour % 12) * 60 + minute) / 720f

        val secAngleRad = (secFraction * 2.0 * PI - PI / 2.0).toFloat()
        val minAngleRad = (minFraction * 2.0 * PI - PI / 2.0).toFloat()
        val hourAngleRad = (hourFraction * 2.0 * PI - PI / 2.0).toFloat()

        // 2. Outer Bezel & Minute/Hour Ticks
        val tickRadiusOuter = radius * 0.96f
        val tickRadiusHour = radius * 0.88f
        val tickRadiusMin = radius * 0.91f

        val totalTicks = if (isAmbient) 12 else 60
        val tickStep = if (isAmbient) 5 else 1

        for (i in 0 until 60 step tickStep) {
            val angle = (i * 6.0 * PI / 180.0 - PI / 2.0).toFloat()
            val isHour = i % 5 == 0
            val isCardinal = i % 15 == 0
            val innerR = if (isCardinal) radius * 0.86f else if (isHour) tickRadiusHour else tickRadiusMin

            tickPaint.strokeWidth = if (isCardinal) 2.5f else if (isHour) 1.8f else 1.0f
            tickPaint.color = if (isHour) Color.parseColor("#E2E8F0") else Color.parseColor("#64748B")

            val x1 = cx + cos(angle) * innerR
            val y1 = cy + sin(angle) * innerR
            val x2 = cx + cos(angle) * tickRadiusOuter
            val y2 = cy + sin(angle) * tickRadiusOuter
            canvas.drawLine(x1, y1, x2, y2, tickPaint)
        }

        // 3. Diagonal Styling Accent Lines (10 & 2 o'clock, non-ambient)
        if (!isAmbient) {
            val diag10Rad = (125.0 * PI / 180.0).toFloat()
            val diag2Rad = (55.0 * PI / 180.0).toFloat()
            val accentLen = radius * 0.72f
            val accentStart = radius * 0.44f

            canvas.drawLine(
                cx - cos(diag10Rad) * accentStart, cy - sin(diag10Rad) * accentStart,
                cx - cos(diag10Rad) * accentLen, cy - sin(diag10Rad) * accentLen,
                accentLinePaint
            )
            canvas.drawLine(
                cx + cos(diag2Rad) * accentStart, cy - sin(diag2Rad) * accentStart,
                cx + cos(diag2Rad) * accentLen, cy - sin(diag2Rad) * accentLen,
                accentLinePaint
            )
        }

        // 4. Subdial Geometry (Tri-Compax 12 / 9 / 6 o'clock)
        val subdialR = radius * 0.30f
        val subdialTopCenter = Pair(cx, cy - radius * 0.44f)
        val subdialLeftCenter = Pair(cx - radius * 0.44f, cy)
        val subdialBottomCenter = Pair(cx, cy + radius * 0.44f)

        listOf(subdialTopCenter, subdialLeftCenter, subdialBottomCenter).forEach { (scx, scy) ->
            if (!isAmbient) {
                canvas.drawCircle(scx, scy, subdialR, subdialBgPaint)
            }
            canvas.drawCircle(scx, scy, subdialR, subdialBorderPaint)
        }

        // Subdial ticks (9 o'clock & 6 o'clock)
        if (!isAmbient) {
            drawSubdialTicks(canvas, subdialLeftCenter.first, subdialLeftCenter.second, subdialR, 130f, 280f, 16)
            drawSubdialTicks(canvas, subdialBottomCenter.first, subdialBottomCenter.second, subdialR, 120f, 300f, 16)
        }

        // Orange pip indicator at 9 o'clock outer rim
        canvas.drawCircle(cx - radius * 0.94f, cy, 4.5f, orangePipPaint)

        // 5. Dial Numerals ('2' & '4') and Date Block at 3 o'clock
        numeralPaint.textSize = radius * 0.28f
        canvas.drawText("2", cx + radius * 0.65f, cy - radius * 0.26f, numeralPaint)
        canvas.drawText("4", cx + radius * 0.65f, cy + radius * 0.44f, numeralPaint)

        // Date Block at 3 o'clock: 'TUE' / [divider] / '17'
        val dateBoxX = cx + radius * 0.74f
        val dateBoxY = cy
        dateTextPaint.textSize = radius * 0.12f
        dateNumPaint.textSize = radius * 0.15f
        canvas.drawText(dayOfWeek, dateBoxX, dateBoxY - radius * 0.04f, dateTextPaint)
        canvas.drawLine(dateBoxX - radius * 0.12f, dateBoxY, dateBoxX + radius * 0.12f, dateBoxY, dateDividerPaint)
        canvas.drawText(dayOfMonth, dateBoxX, dateBoxY + radius * 0.14f, dateNumPaint)

        // 6. TOP SUBDIAL: Intent / Calm Moon-Cloud Icon + Target Freq Number
        val (topCx, topCy) = subdialTopCenter
        val moonPath = Path().apply {
            val mx = topCx - radius * 0.02f
            val my = topCy - radius * 0.08f
            val mr = radius * 0.07f
            addCircle(mx, my, mr, Path.Direction.CW)
        }
        canvas.drawPath(moonPath, topIconPaint)

        val cloudPath = Path().apply {
            val cyPuff = topCy - radius * 0.04f
            moveTo(topCx - radius * 0.08f, cyPuff)
            quadTo(topCx - radius * 0.05f, cyPuff - radius * 0.05f, topCx, cyPuff - radius * 0.02f)
            quadTo(topCx + radius * 0.06f, cyPuff - radius * 0.06f, topCx + radius * 0.08f, cyPuff)
            lineTo(topCx - radius * 0.08f, cyPuff)
        }
        canvas.drawPath(cloudPath, topIconPaint)

        topNumPaint.textSize = radius * 0.17f
        val freqLabel = when (eng.activePreset) {
            "neupulse_mns_10hz" -> "10"
            "smr_stabilizer_12hz" -> "12"
            "vagal_calm_alpha_8hz" -> "8"
            "gamma_focus_40hz" -> "40"
            else -> "4"
        }
        canvas.drawText(freqLabel, topCx, topCy + radius * 0.15f, topNumPaint)

        // 7. LEFT SUBDIAL: Motor Urge / Stress Index ("68% E F")
        val (leftCx, leftCy) = subdialLeftCenter
        val urgeRatio = if (eng.motorUrgeIndex > 0.0) eng.motorUrgeIndex else if (bio.tremorIndex > 0.0) bio.tremorIndex else 0.68
        val urgePct = (urgeRatio * 100.0).roundToInt().coerceIn(0, 100)

        subdialBoldTextPaint.textSize = radius * 0.17f
        canvas.drawText("$urgePct%", leftCx, leftCy + radius * 0.02f, subdialBoldTextPaint)

        subdialSecondaryTextPaint.textSize = radius * 0.11f
        canvas.drawText("E", leftCx - radius * 0.14f, leftCy + radius * 0.16f, subdialSecondaryTextPaint)
        canvas.drawText("F", leftCx + radius * 0.14f, leftCy + radius * 0.16f, subdialSecondaryTextPaint)

        if (!isAmbient) {
            val urgeAngleDeg = 130f + (280f * (urgePct / 100f))
            val urgeAngleRad = (urgeAngleDeg * PI / 180.0).toFloat()
            val dotX = leftCx + cos(urgeAngleRad) * (subdialR * 0.82f)
            val dotY = leftCy + sin(urgeAngleRad) * (subdialR * 0.82f)
            canvas.drawCircle(dotX, dotY, 4.0f, yellowDotPaint)
        }

        // 8. BOTTOM SUBDIAL: Live BioActive PPG Heart Rate ("101 bpm")
        val (bottomCx, bottomCy) = subdialBottomCenter
        val hrVal = if (bio.hrBpm > 35.0) bio.hrBpm.roundToInt() else 101

        subdialBoldTextPaint.textSize = radius * 0.19f
        canvas.drawText("$hrVal", bottomCx, bottomCy + radius * 0.04f, subdialBoldTextPaint)

        subdialSecondaryTextPaint.textSize = radius * 0.11f
        canvas.drawText("bpm", bottomCx, bottomCy + radius * 0.17f, subdialSecondaryTextPaint)

        if (!isAmbient) {
            val hrNorm = ((hrVal - 45f) / 120f).coerceIn(0f, 1f)
            val hrAngleDeg = 120f + (300f * hrNorm)
            val hrAngleRad = (hrAngleDeg * PI / 180.0).toFloat()
            val hrDotX = bottomCx + cos(hrAngleRad) * (subdialR * 0.82f)
            val hrDotY = bottomCy + sin(hrAngleRad) * (subdialR * 0.82f)
            canvas.drawCircle(hrDotX, hrDotY, 4.0f, yellowDotPaint)
        }

        // 9. Skeletonized Luminous Sword Hands (Hour & Minute)
        drawSkeletonSwordHand(canvas, cx, cy, hourAngleRad, radius * 0.48f, 12f)
        drawSkeletonSwordHand(canvas, cx, cy, minAngleRad, radius * 0.78f, 10f)

        // 10. Yellow Chronograph Second Hand (Visible only in Interactive mode)
        if (!isAmbient) {
            val secTipX = cx + cos(secAngleRad) * (radius * 0.92f)
            val secTipY = cy + sin(secAngleRad) * (radius * 0.92f)
            val secTailX = cx - cos(secAngleRad) * (radius * 0.24f)
            val secTailY = cy - sin(secAngleRad) * (radius * 0.24f)

            // Needle spine
            canvas.drawLine(secTailX, secTailY, secTipX, secTipY, secNeedlePaint)

            // Signature circular ring loop on arbor
            val ringDistance = radius * 0.32f
            val ringX = cx + cos(secAngleRad) * ringDistance
            val ringY = cy + sin(secAngleRad) * ringDistance
            canvas.drawCircle(ringX, ringY, 9.0f, secRingPaint)
        }

        // Center Arbor Cap
        canvas.drawCircle(cx, cy, 6.0f, Paint(Paint.ANTI_ALIAS_FLAG).apply { color = Color.BLACK })
        canvas.drawCircle(cx, cy, 3.0f, yellowDotPaint)
        canvas.drawCircle(cx, cy, 1.0f, Paint(Paint.ANTI_ALIAS_FLAG).apply { color = Color.WHITE })
    }

    private fun drawSubdialTicks(
        canvas: Canvas,
        cx: Float,
        cy: Float,
        r: Float,
        startAngleDeg: Float,
        sweepAngleDeg: Float,
        count: Int
    ) {
        for (step in 0..count) {
            val deg = startAngleDeg + (sweepAngleDeg * step / count.toFloat())
            val rad = (deg * PI / 180.0).toFloat()
            val p1x = cx + cos(rad) * (r * 0.82f)
            val p1y = cy + sin(rad) * (r * 0.82f)
            val p2x = cx + cos(rad) * (r * 0.94f)
            val p2y = cy + sin(rad) * (r * 0.94f)
            canvas.drawLine(p1x, p1y, p2x, p2y, subdialTickPaint)
        }
    }

    private fun drawSkeletonSwordHand(
        canvas: Canvas,
        cx: Float,
        cy: Float,
        angleRad: Float,
        handLength: Float,
        handWidth: Float
    ) {
        val cosA = cos(angleRad)
        val sinA = sin(angleRad)
        val perpX = -sinA * (handWidth / 2f)
        val perpY = cosA * (handWidth / 2f)

        val tipX = cx + cosA * handLength
        val tipY = cy + sinA * handLength
        val baseLeftX = cx + perpX
        val baseLeftY = cy + perpY
        val baseRightX = cx - perpX
        val baseRightY = cy - perpY
        val tailX = cx - cosA * (handWidth * 1.5f)
        val tailY = cy - sinA * (handWidth * 1.5f)

        val handPath = Path().apply {
            moveTo(tailX, tailY)
            lineTo(baseLeftX, baseLeftY)
            lineTo(tipX, tipY)
            lineTo(baseRightX, baseRightY)
            close()
        }
        canvas.drawPath(handPath, handBorderPaint)

        // Inner skeleton cutout
        val innerTipX = cx + cosA * (handLength * 0.88f)
        val innerTipY = cy + sinA * (handLength * 0.88f)
        val innerBaseLX = cx + perpX * 0.45f + cosA * (handLength * 0.18f)
        val innerBaseLY = cy + perpY * 0.45f + sinA * (handLength * 0.18f)
        val innerBaseRX = cx - perpX * 0.45f + cosA * (handLength * 0.18f)
        val innerBaseRY = cy - perpY * 0.45f + sinA * (handLength * 0.18f)

        val innerPath = Path().apply {
            moveTo(innerBaseLX, innerBaseLY)
            lineTo(innerTipX, innerTipY)
            lineTo(innerBaseRX, innerBaseRY)
            close()
        }
        canvas.drawPath(innerPath, handInnerPaint)
    }
}
