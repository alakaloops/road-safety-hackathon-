package org.firstsignal

/** Mirrors config/thresholds.json (FR-30). Keep in sync; ThresholdsTest guards the main numbers. */
object Thresholds {
    const val ARM_SPEED_KMH = 15.0
    const val ARM_DURATION_MS = 30_000L
    const val DISARM_SPEED_KMH = 15.0
    const val IMPACT_G = 4.0
    const val IMPACT_DURATION_MS = 30L
    const val ROTATION_DPS = 300.0
    const val ROTATION_MIN_G = 2.5
    const val HISTORY_MS = 10_000L
    const val CONFIRM_WINDOW_MS = 10_000L
    const val MIN_PRIOR_SPEED_KMH = 20.0
    const val MAX_STOPPED_SPEED_KMH = 5.0
    const val STOPPED_DURATION_MS = 5_000L
    const val RING_DURATION_MS = 120_000L
    const val HEARTBEAT_INTERVAL_MS = 10_000L
    const val UNRESPONSIVE_REPORT_MS = 60_000L
    const val QUESTION_MIN_MS = 20_000L
    const val QUESTION_MAX_MS = 30_000L
}
