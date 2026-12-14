package org.firstsignal

import android.app.*
import android.content.Context
import android.content.Intent
import android.hardware.*
import android.location.Location
import android.media.AudioManager
import android.media.ToneGenerator
import android.os.IBinder
import android.speech.tts.TextToSpeech
import com.google.android.gms.location.*
import org.json.JSONArray
import org.json.JSONObject
import java.util.Locale
import kotlin.concurrent.thread

/**
 * Foreground service: ride mode, impact detection, first signal, confirmation, alarm, heartbeat, companion.
 * NOT COMPILED OR RUN YET (no Android SDK on the dev machine). Treat as a first draft to build in Android Studio.
 * Credentials arrive via the intent from MainActivity after consent+enrol (TODO: move secret to Android Keystore).
 */
class RideService : Service(), SensorEventListener {
    private val detector = CrashDetector()
    private lateinit var client: SignedClient
    private lateinit var tts: TextToSpeech
    private var gyro = 0.0
    private var incident: String? = null
    @Volatile private var cancelled = false
    private val postSpeeds = mutableListOf<SpeedSample>()
    private var lastImpact: Impact? = null
    private var lastLoc: Location? = null
    private var still = false

    override fun onBind(i: Intent?): IBinder? = null

    override fun onStartCommand(i: Intent?, f: Int, id: Int): Int {
        val nm = getSystemService(NotificationManager::class.java)
        nm.createNotificationChannel(NotificationChannel("ride", "Ride mode", NotificationManager.IMPORTANCE_LOW))
        startForeground(1, Notification.Builder(this, "ride").setContentTitle("FirstSignal ride mode (simulated services)")
            .setSmallIcon(android.R.drawable.ic_dialog_alert).build())
        client = SignedClient(BuildConfig.SERVER_URL, i!!.getStringExtra("device")!!, i.getStringExtra("secret")!!)
        tts = TextToSpeech(this) { it }  // language set per companion
        val sm = getSystemService(Context.SENSOR_SERVICE) as SensorManager
        sm.registerListener(this, sm.getDefaultSensor(Sensor.TYPE_ACCELEROMETER), SensorManager.SENSOR_DELAY_FASTEST)
        sm.registerListener(this, sm.getDefaultSensor(Sensor.TYPE_GYROSCOPE), SensorManager.SENSOR_DELAY_FASTEST)
        val req = LocationRequest.Builder(Priority.PRIORITY_HIGH_ACCURACY, 1000).build()
        LocationServices.getFusedLocationProviderClient(this).requestLocationUpdates(req, { r ->
            val l = r.lastLocation ?: return@requestLocationUpdates
            lastLoc = l
            val kmh = l.speed * 3.6
            detector.onSpeed(System.currentTimeMillis(), kmh)
            lastImpact?.let { postSpeeds += SpeedSample(System.currentTimeMillis() - it.tMs, kmh) }
        }, mainLooper)
        return START_STICKY
    }

    override fun onSensorChanged(e: SensorEvent) {
        val now = System.currentTimeMillis()
        if (e.sensor.type == Sensor.TYPE_GYROSCOPE) {
            gyro = Math.toDegrees(Math.sqrt((e.values[0] * e.values[0] + e.values[1] * e.values[1] + e.values[2] * e.values[2]).toDouble()))
            return
        }
        still = Math.abs(Math.sqrt((e.values[0] * e.values[0] + e.values[1] * e.values[1] + e.values[2] * e.values[2]).toDouble()) - 9.81) < 1.0
        val impact = detector.onMotion(now, e.values[0].toDouble(), e.values[1].toDouble(), e.values[2].toDouble(), gyro) ?: return
        lastImpact = impact; postSpeeds.clear()
        thread { handleImpact(impact) }
    }

    // Step 2: send first signal IMMEDIATELY, before any confirmation (FR-04, FR-05). Queueing on no network: TODO (NFR-03).
    private fun handleImpact(impact: Impact) {
        val l = lastLoc ?: return
        val trace = JSONArray(impact.trace.map { JSONObject().put("t", it.tMs / 1000.0).put("speed_kmh", it.speedKmh) })
        val (code, resp) = client.post("/v1/first-signal", JSONObject().put("lat", l.latitude).put("lon", l.longitude)
            .put("trace", trace).put("peak_g", impact.peakG).put("peak_rot_dps", impact.peakRotDps).toString())
        if (code != 201) return
        incident = JSONObject(resp).getString("incident_id")
        Thread.sleep(Thresholds.CONFIRM_WINDOW_MS - 1000)  // Step 3: confirm within 10 s
        val ok = CrashDetector.confirms(impact, postSpeeds.toList(), still)
        val last = postSpeeds.lastOrNull()?.speedKmh ?: 99.0
        val (c2, r2) = client.post("/v1/confirm", JSONObject().put("incident_id", incident).put("speed_kmh", last)
            .put("stopped_for_s", if (ok) 5.0 else 0.0).put("still_or_tipped", ok).toString())
        if (c2 == 200 && JSONObject(r2).getString("status") != "not_confirmed") runAlarm()
    }

    // Step 5: ring 2 min, heartbeat every 10 s; cancel via button/voice calls cancel(). Companion starts too (Step 8).
    private fun runAlarm() {
        val tone = ToneGenerator(AudioManager.STREAM_ALARM, 100)
        val companion = CompanionScript(Locale.getDefault().language.takeIf { it in FirstAid.steps } ?: "en") {
            incident?.let { client.post("/v1/unresponsive", JSONObject().put("incident_id", it).toString()) }
        }
        val start = System.currentTimeMillis(); companion.start(start)
        while (!cancelled && !companion.stopped) {
            val now = System.currentTimeMillis()
            if (now - start < Thresholds.RING_DURATION_MS) tone.startTone(ToneGenerator.TONE_CDMA_ALERT_CALL_GUARD, 1000)
            val (_, r) = client.post("/v1/heartbeat", JSONObject().put("incident_id", incident).toString())
            if (runCatching { JSONObject(r).getBoolean("stop_companion") }.getOrDefault(false)) companion.stop()  // FR-29
            companion.next(now)?.let { line -> if (FirstAid.speaksAloud.contains(Locale.getDefault().language)) tts.speak(line, TextToSpeech.QUEUE_ADD, null, null) }
            Thread.sleep(Thresholds.HEARTBEAT_INTERVAL_MS)
        }
        tone.release()
    }

    /** Called by the I'm OK button or the speech recogniser (Vosk) on "I'm OK". FR-12. */
    fun cancel(reason: String) { cancelled = true; incident?.let { thread { client.post("/v1/cancel", JSONObject().put("incident_id", it).put("reason", reason).toString()) } } }

    override fun onAccuracyChanged(s: Sensor?, a: Int) {}
}
