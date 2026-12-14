package org.firstsignal

import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest
import java.util.UUID
import javax.crypto.Mac
import javax.crypto.spec.SecretKeySpec

/** HMAC-SHA256 over method, path, timestamp, nonce, body hash. Mirrors server/security.py. */
class SignedClient(private val baseUrl: String, private val deviceId: String, private val secret: String) {
    private fun hex(b: ByteArray) = b.joinToString("") { "%02x".format(it) }

    fun post(path: String, json: String): Pair<Int, String> {
        val body = json.toByteArray()
        val ts = (System.currentTimeMillis() / 1000.0).toString()
        val nonce = UUID.randomUUID().toString().replace("-", "")
        val bodyHash = hex(MessageDigest.getInstance("SHA-256").digest(body))
        val msg = listOf("POST", path, ts, nonce, bodyHash).joinToString("\n")
        val mac = Mac.getInstance("HmacSHA256").apply { init(SecretKeySpec(secret.toByteArray(), "HmacSHA256")) }
        val c = (URL(baseUrl + path).openConnection() as HttpURLConnection).apply {
            requestMethod = "POST"; doOutput = true; connectTimeout = 3000; readTimeout = 3000
            setRequestProperty("X-Device", deviceId); setRequestProperty("X-Timestamp", ts)
            setRequestProperty("X-Nonce", nonce); setRequestProperty("X-Signature", hex(mac.doFinal(msg.toByteArray())))
        }
        c.outputStream.use { it.write(body) }
        val code = c.responseCode
        return code to (if (code < 400) c.inputStream else c.errorStream).bufferedReader().readText()
    }
}
