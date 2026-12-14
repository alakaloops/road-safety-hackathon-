package org.firstsignal

import android.Manifest
import android.app.Activity
import android.content.Intent
import android.os.Bundle
import android.widget.*
import org.json.JSONObject
import kotlin.concurrent.thread

/** CON-01: consent screen BEFORE ride mode. Enrols the device, then starts RideService. Draft, not compiled. */
class MainActivity : Activity() {
    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        val box = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(32, 48, 32, 32) }
        box.addView(TextView(this).apply {
            text = "FirstSignal (prototype)\nAll emergency services are SIMULATED. Not for real use.\n\n" +
                "Consent: this app reads your location and motion while you ride, and sends a crash alert (location, speed, impact data) to the server. " +
                "Data is kept only as long as needed."
        })
        val agree = CheckBox(this).apply { text = "I consent (version 1)" }
        val go = Button(this).apply { text = "Start ride mode"; isEnabled = false }
        agree.setOnCheckedChangeListener { _, c -> go.isEnabled = c }
        go.setOnClickListener {
            requestPermissions(arrayOf(Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.RECORD_AUDIO, Manifest.permission.POST_NOTIFICATIONS), 1)
            thread {
                val c = java.net.URL(BuildConfig.SERVER_URL + "/v1/enroll").openConnection() as java.net.HttpURLConnection
                c.requestMethod = "POST"; c.doOutput = true
                c.outputStream.use { it.write("""{"consent_version":"1"}""".toByteArray()) }
                val j = JSONObject(c.inputStream.bufferedReader().readText())
                startForegroundService(Intent(this, RideService::class.java).putExtra("device", j.getString("device_id")).putExtra("secret", j.getString("secret")))
            }
        }
        box.addView(agree); box.addView(go)
        setContentView(box)
    }
}
