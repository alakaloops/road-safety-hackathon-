package org.firstsignal

import org.junit.Assert.*
import org.junit.Test

class CrashDetectorTest {
    private fun armed(): CrashDetector {
        val d = CrashDetector()
        for (s in 0..31) d.onSpeed(s * 1000L, 40.0)
        return d
    }
    private val G = 9.80665

    @Test fun armsOnlyAfter30sAbove15() {  // FR-01
        val d = CrashDetector()
        for (s in 0..29) d.onSpeed(s * 1000L, 40.0)
        assertFalse(d.armed)
        d.onSpeed(30_000, 40.0); assertTrue(d.armed)
    }
    @Test fun disarmsAt15OrBelow() { val d = armed(); d.onSpeed(40_000, 15.0); assertFalse(d.armed) }  // FR-02
    @Test fun noImpactWhenNotArmed() { assertNull(CrashDetector().onMotion(0, 0.0, 0.0, 9 * G, 0.0)) }
    @Test fun forceImpactNeeds30ms() {  // FR-03
        val d = armed()
        assertNull(d.onMotion(100_000, 0.0, 0.0, 5 * G, 0.0))           // first sample, filter not yet >= 4g for 30 ms
        assertNull(d.onMotion(100_010, 0.0, 0.0, 5 * G, 0.0))
        assertNotNull(d.onMotion(100_035, 0.0, 0.0, 5 * G, 0.0))
    }
    @Test fun potholeSpikeShorterThan30msIgnored() {
        val d = armed()
        assertNull(d.onMotion(100_000, 0.0, 0.0, 6 * G, 0.0))
        assertNull(d.onMotion(100_010, 0.0, 0.0, 1 * G, 0.0))
    }
    @Test fun rotationRuleNeeds2_5g() {
        val d = armed()
        assertNull(d.onMotion(100_000, 0.0, 0.0, 2.0 * G, 400.0))
        assertNotNull(d.onMotion(100_100, 0.0, 0.0, 2.6 * G, 400.0))
    }
    @Test fun impactCarriesLast10sTrace() {  // FR-04
        val d = armed()
        d.onMotion(100_000, 0.0, 0.0, 9 * G, 0.0); val i = d.onMotion(100_040, 0.0, 0.0, 9 * G, 0.0)!!
        assertTrue(i.trace.isNotEmpty() && i.peakG >= 9.0)
    }
    private fun impact() = Impact(0, 9.0, 100.0, listOf(SpeedSample(-5000, 50.0)))
    @Test fun confirmsWhenStoppedStillAfterFastRide() {  // FR-06
        val r = (0..6).map { SpeedSample(it * 1000L, 0.0) }
        assertTrue(CrashDetector.confirms(impact(), r, true))
    }
    @Test fun rejectsWhenStillMoving() { assertFalse(CrashDetector.confirms(impact(), (0..6).map { SpeedSample(it * 1000L, 30.0) }, true)) }
    @Test fun rejectsWhenStoppedOnly3s() { assertFalse(CrashDetector.confirms(impact(), (0..3).map { SpeedSample(it * 1000L, 0.0) }, true)) }
    @Test fun rejectsWhenPriorSpeedUnder20() {
        val slow = Impact(0, 9.0, 100.0, listOf(SpeedSample(-5000, 18.0)))
        assertFalse(CrashDetector.confirms(slow, (0..6).map { SpeedSample(it * 1000L, 0.0) }, true))
    }
    @Test fun rejectsWhenPhoneNotStill() { assertFalse(CrashDetector.confirms(impact(), (0..6).map { SpeedSample(it * 1000L, 0.0) }, false)) }
}
