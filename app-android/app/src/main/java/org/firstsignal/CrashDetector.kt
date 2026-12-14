package org.firstsignal

import kotlin.math.sqrt

data class SpeedSample(val tMs: Long, val speedKmh: Double)
data class Impact(val tMs: Long, val peakG: Double, val peakRotDps: Double, val trace: List<SpeedSample>)

/**
 * Pure-Kotlin detection logic, no Android imports, so it runs in JVM unit tests.
 * FR-01..FR-05 (ride mode + impact) and FR-06 (confirmation).
 * Impact force = accelerometer magnitude INCLUDING gravity (PRD decision 7).
 */
class CrashDetector {
    var armed = false; private set
    private val speeds = ArrayDeque<SpeedSample>()
    private var aboveSince: Long? = null

    // filtered force: 3-sample moving average; impact needs >= 4 g continuously for 30 ms
    private val window = ArrayDeque<Double>()
    private var overSince: Long? = null
    private var peakG = 0.0
    private var peakRot = 0.0

    /** GPS speed update (about 1 Hz). FR-01, FR-02. */
    fun onSpeed(tMs: Long, kmh: Double) {
        speeds.addLast(SpeedSample(tMs, kmh))
        while (speeds.first().tMs < tMs - Thresholds.HISTORY_MS - 1) speeds.removeFirst()
        if (kmh <= Thresholds.DISARM_SPEED_KMH) { armed = false; aboveSince = null; return }
        if (aboveSince == null) aboveSince = tMs
        if (!armed && tMs - aboveSince!! >= Thresholds.ARM_DURATION_MS) armed = true
    }

    /** Accelerometer (m/s^2) plus gyro magnitude (deg/s). Returns an Impact once, FR-03/FR-04. */
    fun onMotion(tMs: Long, ax: Double, ay: Double, az: Double, gyroDps: Double): Impact? {
        if (!armed) return null
        val g = sqrt(ax * ax + ay * ay + az * az) / 9.80665
        window.addLast(g); if (window.size > 3) window.removeFirst()
        val filtered = window.average()
        peakG = maxOf(peakG, g); peakRot = maxOf(peakRot, gyroDps)
        val rotation = gyroDps > Thresholds.ROTATION_DPS && g >= Thresholds.ROTATION_MIN_G
        if (filtered >= Thresholds.IMPACT_G) { if (overSince == null) overSince = tMs } else overSince = null
        val force = overSince != null && tMs - overSince!! >= Thresholds.IMPACT_DURATION_MS
        if (!force && !rotation) return null
        val impact = Impact(tMs, peakG, peakRot, speeds.toList().map { SpeedSample(it.tMs - tMs, it.speedKmh) })
        armed = false; overSince = null; peakG = 0.0; peakRot = 0.0; window.clear()
        return impact
    }

    companion object {
        /** FR-06: confirm only if all three hold. [recent] = speed samples AFTER impact. */
        fun confirms(impact: Impact, recent: List<SpeedSample>, stillOrTipped: Boolean): Boolean {
            val priorMax = impact.trace.maxOfOrNull { it.speedKmh } ?: 0.0
            if (priorMax < Thresholds.MIN_PRIOR_SPEED_KMH) return false
            if (!stillOrTipped) return false
            val last = recent.lastOrNull() ?: return false
            var stoppedSince = last.tMs
            for (s in recent.asReversed()) { if (s.speedKmh > Thresholds.MAX_STOPPED_SPEED_KMH) break; stoppedSince = s.tMs }
            return last.speedKmh <= Thresholds.MAX_STOPPED_SPEED_KMH && last.tMs - stoppedSince >= Thresholds.STOPPED_DURATION_MS
        }
    }
}
